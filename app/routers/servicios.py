from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.database import get_db
from app.models import Barbero, Servicio, Usuario
from app.schemas.servicio import ServicioCreate, ServicioResponse, ServicioUpdate

router = APIRouter(prefix="/servicios", tags=["Servicios"])


def _resolve_barbero_scope(
    db: Session,
    current_user: Usuario,
    requested_barbero_id: int | None = None,
) -> int:
    """Fuerza aislamiento estricto por barbero_id para rol BARBERO (RN01)."""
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
        return barbero.id

    if requested_barbero_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Como ADMIN debes especificar barbero_id",
        )
    barbero = db.query(Barbero).filter(Barbero.id == requested_barbero_id).first()
    if barbero is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Barbero no encontrado",
        )
    return barbero.id


@router.get("", response_model=list[ServicioResponse])
def listar_servicios(
    barbero_id: int | None = Query(default=None, gt=0),
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Lista los servicios del barbero autenticado (ADMIN puede filtrar o ver todos)."""
    query = db.query(Servicio)
    if current_user.rol == "BARBERO":
        scoped_id = _resolve_barbero_scope(db, current_user)
        query = query.filter(Servicio.barbero_id == scoped_id)
    elif barbero_id is not None:
        query = query.filter(Servicio.barbero_id == barbero_id)

    return query.order_by(Servicio.barbero_id.asc(), Servicio.nombre.asc()).all()


@router.post("", response_model=ServicioResponse, status_code=status.HTTP_201_CREATED)
def crear_servicio(
    payload: ServicioCreate,
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Crea un servicio aislado al barbero_id correspondiente (RN01)."""
    barbero_id = _resolve_barbero_scope(db, current_user, payload.barbero_id)
    servicio = Servicio(
        barbero_id=barbero_id,
        nombre=payload.nombre,
        precio=payload.precio,
        duracion_min=payload.duracion_min,
        activo=payload.activo,
    )
    db.add(servicio)
    db.commit()
    db.refresh(servicio)
    return servicio


@router.put("/{servicio_id}", response_model=ServicioResponse)
def actualizar_servicio(
    servicio_id: int,
    payload: ServicioUpdate,
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Edita o desactiva un servicio respetando el aislamiento por barbero_id (RN01)."""
    servicio = db.query(Servicio).filter(Servicio.id == servicio_id).first()
    if servicio is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Servicio no encontrado",
        )

    if current_user.rol == "BARBERO":
        scoped_id = _resolve_barbero_scope(db, current_user)
        if servicio.barbero_id != scoped_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No puedes modificar servicios de otro barbero",
            )

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(servicio, field, value)

    db.commit()
    db.refresh(servicio)
    return servicio
