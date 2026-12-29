from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ServicioCreate(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=100)
    precio: Decimal = Field(..., ge=0)
    duracion_min: int = Field(..., gt=0, le=480)
    activo: bool = True
    barbero_id: int | None = None

    @field_validator("nombre")
    @classmethod
    def strip_nombre(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El nombre del servicio no puede estar vacío")
        return cleaned


class ServicioUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=100)
    precio: Decimal | None = Field(default=None, ge=0)
    duracion_min: int | None = Field(default=None, gt=0, le=480)
    activo: bool | None = None

    @field_validator("nombre")
    @classmethod
    def strip_nombre(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El nombre del servicio no puede estar vacío")
        return cleaned


class ServicioResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    barbero_id: int
    nombre: str
    precio: Decimal
    duracion_min: int
    activo: bool


class BarberoPublicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre_artistico: str
    domicilio_activo: bool


class BarberoDomicilioUpdate(BaseModel):
    domicilio_activo: bool
    barbero_id: int | None = None


class BarberoDomicilioResponse(BaseModel):
    barbero_id: int
    domicilio_activo: bool


class DisponibilidadSlot(BaseModel):
    inicio: datetime
    fin: datetime
    hora: str


class DisponibilidadResponse(BaseModel):
    barbero_id: int
    servicio_id: int
    duracion_min: int
    fecha: date
    domicilio_activo: bool
    slots: list[DisponibilidadSlot]
