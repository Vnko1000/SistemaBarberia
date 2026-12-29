from datetime import date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_current_user, require_roles
from app.database import get_db
from app.models import Barbero, Cita, Usuario
from app.schemas.cita import CitaClienteCreate, CitaEstadoUpdate, CitaResponse
from app.services.cita_service import (
    TZ_LOCAL,
    _ensure_utc,
    create_cita_transactional,
    serialize_cita,
)

router = APIRouter(tags=["Citas"])


@router.post(
    "/citas",
    response_model=CitaResponse,
    status_code=status.HTTP_201_CREATED,
)
def agendar_cita_cliente(
    payload: CitaClienteCreate,
    current_user: Usuario = Depends(require_roles("CLIENTE")),
    db: Session = Depends(get_db),
):
    """Crea una cita CONFIRMADA vinculada al cliente autenticado (RN02, RN03, RN04)."""
    cita = create_cita_transactional(
        db,
        barbero_id=payload.barbero_id,
        servicio_id=payload.servicio_id,
        fecha_hora=payload.fecha_hora,
        es_domicilio=payload.es_domicilio,
        direccion=payload.direccion,
        cliente_usuario_id=current_user.id,
    )
    return serialize_cita(cita)


@router.get("/mis-citas", response_model=list[CitaResponse])
def listar_mis_citas(
    current_user: Usuario = Depends(require_roles("CLIENTE")),
    db: Session = Depends(get_db),
):
    """Historial y próximas citas del cliente autenticado."""
    citas = (
        db.query(Cita)
        .options(
            joinedload(Cita.barbero),
            joinedload(Cita.cliente_usuario),
            joinedload(Cita.servicio),
            joinedload(Cita.comprobante),
        )
        .filter(Cita.cliente_usuario_id == current_user.id)
        .order_by(Cita.fecha_hora.desc())
        .all()
    )
    return [serialize_cita(c) for c in citas]


@router.patch("/citas/{cita_id}/cancelar", response_model=CitaResponse)
def cancelar_cita_cliente(
    cita_id: int,
    current_user: Usuario = Depends(require_roles("CLIENTE")),
    db: Session = Depends(get_db),
):
    """Permite al cliente cancelar únicamente su propia cita."""
    cita = (
        db.query(Cita)
        .options(
            joinedload(Cita.barbero),
            joinedload(Cita.cliente_usuario),
            joinedload(Cita.servicio),
            joinedload(Cita.comprobante),
        )
        .filter(Cita.id == cita_id)
        .first()
    )
    if cita is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cita no encontrada",
        )
    if cita.cliente_usuario_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes cancelar la cita de otro cliente",
        )
    if cita.estado != "CONFIRMADA":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Solo se pueden cancelar citas CONFIRMADAS (estado actual: {cita.estado})",
        )

    cita.estado = "CANCELADA"
    cita.metodo_pago = None
    db.commit()
    db.refresh(cita)
    return serialize_cita(cita)


@router.get("/citas", response_model=list[CitaResponse])
def listar_citas_barbero(
    barbero_id: int | None = Query(default=None, gt=0),
    estado: str | None = Query(default=None),
    fecha_inicio: date | None = Query(default=None),
    fecha_fin: date | None = Query(default=None),
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Agenda de citas aislada por barbero_id (ADMIN puede ver todas o filtrar)."""
    query = db.query(Cita).options(
        joinedload(Cita.barbero),
        joinedload(Cita.cliente_usuario),
        joinedload(Cita.servicio),
        joinedload(Cita.comprobante),
    )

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
        query = query.filter(Cita.barbero_id == barbero.id)
    elif barbero_id is not None:
        query = query.filter(Cita.barbero_id == barbero_id)

    if estado:
        estado_norm = estado.strip().upper()
        if estado_norm not in {"CONFIRMADA", "COMPLETADA", "CANCELADA"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Estado inválido. Usa CONFIRMADA, COMPLETADA o CANCELADA",
            )
        query = query.filter(Cita.estado == estado_norm)

    if fecha_inicio is not None:
        start_utc = _ensure_utc(datetime.combine(fecha_inicio, time.min, tzinfo=TZ_LOCAL))
        query = query.filter(Cita.fecha_hora >= start_utc)
    if fecha_fin is not None:
        end_utc = _ensure_utc(datetime.combine(fecha_fin, time.max, tzinfo=TZ_LOCAL))
        query = query.filter(Cita.fecha_hora <= end_utc)

    citas = query.order_by(Cita.fecha_hora.asc()).all()
    return [serialize_cita(c) for c in citas]


@router.patch("/citas/{cita_id}/estado", response_model=CitaResponse)
def actualizar_estado_cita(
    cita_id: int,
    payload: CitaEstadoUpdate,
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Marca la cita como COMPLETADA (con metodo_pago) o CANCELADA (RN01, RN04)."""
    cita = (
        db.query(Cita)
        .options(
            joinedload(Cita.barbero),
            joinedload(Cita.cliente_usuario),
            joinedload(Cita.servicio),
            joinedload(Cita.comprobante),
        )
        .filter(Cita.id == cita_id)
        .first()
    )
    if cita is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cita no encontrada",
        )

    if current_user.rol == "BARBERO":
        barbero = (
            db.query(Barbero)
            .filter(Barbero.usuario_id == current_user.id, Barbero.activo.is_(True))
            .first()
        )
        if barbero is None or cita.barbero_id != barbero.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No puedes modificar citas de otro barbero",
            )

    if cita.estado != "CONFIRMADA":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Solo se pueden actualizar citas CONFIRMADAS (estado actual: {cita.estado})",
        )

    cita.estado = payload.estado
    cita.metodo_pago = payload.metodo_pago
    db.commit()
    db.refresh(cita)
    return serialize_cita(cita)
