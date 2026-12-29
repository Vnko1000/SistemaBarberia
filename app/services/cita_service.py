from datetime import date, datetime, time, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Barbero, Cita, Servicio
from app.schemas.cita import CitaResponse
from app.schemas.servicio import DisponibilidadSlot

# Zona horaria operativa (Colombia UTC-5) y jornada por defecto
TZ_LOCAL = timezone(timedelta(hours=-5))
HORA_APERTURA = time(8, 0)
HORA_CIERRE = time(20, 0)
INTERVALO_SLOT_MIN = 30


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ_LOCAL).astimezone(timezone.utc)
    return dt.astimezone(timezone.utc)


def serialize_cita(cita: Cita) -> CitaResponse:
    cliente_nombre = (
        cita.cliente_usuario.nombre
        if cita.cliente_usuario is not None
        else cita.nombre_invitado
    )
    cliente_telefono = (
        cita.cliente_usuario.telefono
        if cita.cliente_usuario is not None
        else cita.telefono_invitado
    )
    return CitaResponse(
        id=cita.id,
        barbero_id=cita.barbero_id,
        barbero_nombre=cita.barbero.nombre_artistico if cita.barbero else None,
        cliente_usuario_id=cita.cliente_usuario_id,
        cliente_nombre=cliente_nombre,
        cliente_telefono=cliente_telefono,
        nombre_invitado=cita.nombre_invitado,
        telefono_invitado=cita.telefono_invitado,
        servicio_id=cita.servicio_id,
        servicio_nombre=cita.servicio.nombre if cita.servicio else None,
        fecha_hora=cita.fecha_hora,
        fecha_hora_fin=cita.fecha_hora_fin,
        precio=cita.precio,
        es_domicilio=cita.es_domicilio,
        direccion=cita.direccion,
        estado=cita.estado,
        metodo_pago=cita.metodo_pago,
        tiene_comprobante=cita.comprobante is not None,
        comprobante_id=cita.comprobante.id if cita.comprobante else None,
        creado_en=cita.creado_en,
    )


def create_cita_transactional(
    db: Session,
    *,
    barbero_id: int,
    servicio_id: int,
    fecha_hora: datetime,
    es_domicilio: bool,
    direccion: str | None,
    cliente_usuario_id: int | None = None,
    nombre_invitado: str | None = None,
    telefono_invitado: str | None = None,
) -> Cita:
    """Crea una cita CONFIRMADA garantizando RN02, RN03 y RN04 en una sola transacción."""
    inicio_utc = _ensure_utc(fecha_hora)

    # En SQLite legacy, asegurar bloqueo de escritura inmediato (RN03)
    dialect_name = db.get_bind().dialect.name
    if dialect_name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))

    barbero_query = db.query(Barbero).filter(
        Barbero.id == barbero_id,
        Barbero.activo.is_(True),
    )
    if dialect_name == "postgresql":
        barbero_query = barbero_query.with_for_update()

    barbero = barbero_query.first()
    if barbero is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Barbero no encontrado o inactivo",
        )

    # RN02: verificar interruptor dinámico de domicilio en tiempo real
    if es_domicilio and not barbero.domicilio_activo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este barbero no tiene activo el servicio a domicilio en este momento",
        )

    # RN01: el servicio debe pertenecer estrictamente al barbero seleccionado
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

    fin_utc = inicio_utc + timedelta(minutes=servicio.duracion_min)

    # RN03: validar cruce de intervalos contra citas activas (CONFIRMADA o COMPLETADA)
    cruce = (
        db.query(Cita.id)
        .filter(
            Cita.barbero_id == barbero_id,
            Cita.estado != "CANCELADA",
            Cita.fecha_hora < fin_utc,
            Cita.fecha_hora_fin > inicio_utc,
        )
        .first()
    )
    if cruce is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El barbero ya tiene una cita en ese horario",
        )

    # RN04 & RN05: la cita nace CONFIRMADA con precio fijado desde el servicio
    cita = Cita(
        barbero_id=barbero_id,
        cliente_usuario_id=cliente_usuario_id,
        nombre_invitado=nombre_invitado,
        telefono_invitado=telefono_invitado,
        servicio_id=servicio.id,
        fecha_hora=inicio_utc,
        fecha_hora_fin=fin_utc,
        precio=servicio.precio,
        es_domicilio=es_domicilio,
        direccion=direccion if es_domicilio else None,
        estado="CONFIRMADA",
        metodo_pago=None,
    )
    db.add(cita)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El horario acaba de ser reservado por otra persona",
        )

    db.refresh(cita)
    return cita


def get_available_slots(
    db: Session,
    *,
    barbero: Barbero,
    servicio: Servicio,
    fecha: date,
) -> list[DisponibilidadSlot]:
    """Calcula bloques horarios libres para un barbero, servicio y fecha (RN03)."""
    day_start_local = datetime.combine(fecha, HORA_APERTURA, tzinfo=TZ_LOCAL)
    day_end_local = datetime.combine(fecha, HORA_CIERRE, tzinfo=TZ_LOCAL)

    day_start_utc = day_start_local.astimezone(timezone.utc)
    day_end_utc = day_end_local.astimezone(timezone.utc)

    citas_activas = (
        db.query(Cita.fecha_hora, Cita.fecha_hora_fin)
        .filter(
            Cita.barbero_id == barbero.id,
            Cita.estado != "CANCELADA",
            Cita.fecha_hora < day_end_utc,
            Cita.fecha_hora_fin > day_start_utc,
        )
        .all()
    )

    now_utc = datetime.now(timezone.utc)
    duracion = timedelta(minutes=servicio.duracion_min)
    step = timedelta(minutes=INTERVALO_SLOT_MIN)

    slots: list[DisponibilidadSlot] = []
    cursor = day_start_local
    while cursor + duracion <= day_end_local:
        slot_start_utc = cursor.astimezone(timezone.utc)
        slot_end_utc = (cursor + duracion).astimezone(timezone.utc)

        if slot_start_utc > now_utc:
            hay_cruce = any(
                _ensure_utc(c_ini) < slot_end_utc
                and _ensure_utc(c_fin) > slot_start_utc
                for c_ini, c_fin in citas_activas
            )
            if not hay_cruce:
                slots.append(
                    DisponibilidadSlot(
                        inicio=cursor,
                        fin=cursor + duracion,
                        hora=cursor.strftime("%H:%M"),
                    )
                )
        cursor += step

    return slots
