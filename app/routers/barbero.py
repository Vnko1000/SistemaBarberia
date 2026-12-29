from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.database import get_db
from app.models import Barbero, Usuario
from app.schemas.cita import CitaManualCreate, CitaResponse
from app.schemas.servicio import BarberoDomicilioResponse, BarberoDomicilioUpdate
from app.services.cita_service import create_cita_transactional, serialize_cita

router = APIRouter(prefix="/barbero", tags=["Barbero"])


def _resolve_barbero(
    db: Session,
    current_user: Usuario,
    requested_barbero_id: int | None = None,
) -> Barbero:
    if current_user.rol == "BARBERO":
        barbero = (
            db.query(Barbero)
            .filter(Barbero.usuario_id == current_user.id, Barbero.activo.is_(True))
            .first()
        )
        if barbero is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Perfil de barbero no encontrado o inactivo",
            )
        return barbero

    if requested_barbero_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Como ADMIN debes especificar barbero_id",
        )
    barbero = (
        db.query(Barbero)
        .filter(Barbero.id == requested_barbero_id, Barbero.activo.is_(True))
        .first()
    )
    if barbero is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Barbero no encontrado o inactivo",
        )
    return barbero


@router.patch("/domicilio", response_model=BarberoDomicilioResponse)
def toggle_domicilio(
    payload: BarberoDomicilioUpdate,
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Alterna en tiempo real domicilio_activo para el barbero autenticado (RN02)."""
    barbero = _resolve_barbero(db, current_user, payload.barbero_id)
    barbero.domicilio_activo = payload.domicilio_activo
    db.commit()
    db.refresh(barbero)
    return BarberoDomicilioResponse(
        barbero_id=barbero.id,
        domicilio_activo=barbero.domicilio_activo,
    )


@router.post(
    "/citas/manual",
    response_model=CitaResponse,
    status_code=status.HTTP_201_CREATED,
)
def crear_cita_manual(
    payload: CitaManualCreate,
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Registra un turno presencial (walk-in) sin exigir correo ni contraseña (RN07)."""
    barbero = _resolve_barbero(db, current_user, payload.barbero_id)
    cita = create_cita_transactional(
        db,
        barbero_id=barbero.id,
        servicio_id=payload.servicio_id,
        fecha_hora=payload.fecha_hora,
        es_domicilio=payload.es_domicilio,
        direccion=payload.direccion,
        cliente_usuario_id=None,
        nombre_invitado=payload.nombre_invitado,
        telefono_invitado=payload.telefono_invitado,
    )
    return serialize_cita(cita)
