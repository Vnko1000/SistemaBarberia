from datetime import date, datetime, time
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import require_roles
from app.database import get_db
from app.models import Barbero, Cita, Usuario
from app.schemas.cita import DesglosePago, ReporteIngresosResponse
from app.services.cita_service import TZ_LOCAL, _ensure_utc

router = APIRouter(prefix="/reportes", tags=["Reportes"])


@router.get("/ingresos", response_model=ReporteIngresosResponse)
def reporte_ingresos(
    fecha_inicio: date = Query(..., description="Fecha inicial YYYY-MM-DD"),
    fecha_fin: date = Query(..., description="Fecha final YYYY-MM-DD"),
    barbero_id: int | None = Query(default=None, gt=0),
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Calcula ingresos reales, cortes y ticket promedio solo de citas COMPLETADAS (RN01, RN05)."""
    if fecha_fin < fecha_inicio:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="fecha_fin no puede ser menor que fecha_inicio",
        )

    scoped_barbero_id: int | None = barbero_id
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
        scoped_barbero_id = barbero.id

    start_utc = _ensure_utc(datetime.combine(fecha_inicio, time.min, tzinfo=TZ_LOCAL))
    end_utc = _ensure_utc(datetime.combine(fecha_fin, time.max, tzinfo=TZ_LOCAL))

    base_filter = [
        Cita.estado == "COMPLETADA",
        Cita.fecha_hora >= start_utc,
        Cita.fecha_hora <= end_utc,
    ]
    if scoped_barbero_id is not None:
        base_filter.append(Cita.barbero_id == scoped_barbero_id)

    total_ingresos, numero_cortes = (
        db.query(
            func.coalesce(func.sum(Cita.precio), 0),
            func.count(Cita.id),
        )
        .filter(*base_filter)
        .one()
    )

    total_decimal = Decimal(str(total_ingresos))
    cortes_int = int(numero_cortes)
    ticket_promedio = (
        (total_decimal / Decimal(cortes_int)).quantize(Decimal("0.01"))
        if cortes_int > 0
        else Decimal("0.00")
    )

    desglose_rows = (
        db.query(
            Cita.metodo_pago,
            func.count(Cita.id),
            func.coalesce(func.sum(Cita.precio), 0),
        )
        .filter(*base_filter)
        .group_by(Cita.metodo_pago)
        .all()
    )
    desglose = [
        DesglosePago(
            metodo_pago=str(metodo or "NO_ESPECIFICADO"),
            cantidad=int(cantidad),
            total=Decimal(str(subtotal)),
        )
        for metodo, cantidad, subtotal in desglose_rows
    ]

    return ReporteIngresosResponse(
        barbero_id=scoped_barbero_id,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        total_ingresos=total_decimal,
        numero_cortes=cortes_int,
        ticket_promedio=ticket_promedio,
        desglose_metodo_pago=desglose,
    )
