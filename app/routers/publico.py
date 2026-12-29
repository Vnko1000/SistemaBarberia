from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Barbero, Servicio
from app.schemas.servicio import (
    BarberoPublicResponse,
    DisponibilidadResponse,
    ServicioResponse,
)
from app.services.cita_service import get_available_slots

router = APIRouter(prefix="/publico", tags=["Público"])


@router.get("/barberos", response_model=list[BarberoPublicResponse])
def listar_barberos_publico(db: Session = Depends(get_db)):
    """Lista barberos activos y si atienden a domicilio (RN02)."""
    return (
        db.query(Barbero)
        .filter(Barbero.activo.is_(True))
        .order_by(Barbero.nombre_artistico.asc())
        .all()
    )


@router.get(
    "/barberos/{barbero_id}/servicios",
    response_model=list[ServicioResponse],
)
def listar_servicios_barbero_publico(
    barbero_id: int,
    db: Session = Depends(get_db),
):
    """Catálogo activo de servicios de un barbero específico (RN01)."""
    barbero = (
        db.query(Barbero)
        .filter(Barbero.id == barbero_id, Barbero.activo.is_(True))
        .first()
    )
    if barbero is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Barbero no encontrado o inactivo",
        )
    return (
        db.query(Servicio)
        .filter(Servicio.barbero_id == barbero_id, Servicio.activo.is_(True))
        .order_by(Servicio.nombre.asc())
        .all()
    )


@router.get(
    "/barberos/{barbero_id}/disponibilidad",
    response_model=DisponibilidadResponse,
)
def consultar_disponibilidad(
    barbero_id: int,
    fecha: date = Query(..., description="Fecha en formato YYYY-MM-DD"),
    servicio_id: int = Query(..., gt=0, description="ID del servicio"),
    db: Session = Depends(get_db),
):
    """Consulta bloques horarios libres para un barbero, servicio y fecha (RN03)."""
    barbero = (
        db.query(Barbero)
        .filter(Barbero.id == barbero_id, Barbero.activo.is_(True))
        .first()
    )
    if barbero is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Barbero no encontrado o inactivo",
        )

    servicio = (
        db.query(Servicio)
        .filter(
            Servicio.id == servicio_id,
            Servicio.barbero_id == barbero_id,
            Servicio.activo.is_(True),
        )
        .first()
    )
    if servicio is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Servicio no encontrado o inactivo para este barbero",
        )

    slots = get_available_slots(db, barbero=barbero, servicio=servicio, fecha=fecha)
    return DisponibilidadResponse(
        barbero_id=barbero.id,
        servicio_id=servicio.id,
        duracion_min=servicio.duracion_min,
        fecha=fecha,
        domicilio_activo=barbero.domicilio_activo,
        slots=slots,
    )
