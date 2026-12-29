from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class CitaClienteCreate(BaseModel):
    barbero_id: int = Field(..., gt=0)
    servicio_id: int = Field(..., gt=0)
    fecha_hora: datetime
    es_domicilio: bool = False
    direccion: str | None = Field(default=None, max_length=255)

    @field_validator("direccion")
    @classmethod
    def strip_direccion(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_domicilio(self) -> "CitaClienteCreate":
        if self.es_domicilio and not self.direccion:
            raise ValueError(
                "La dirección es obligatoria cuando la cita es a domicilio"
            )
        if not self.es_domicilio:
            self.direccion = None
        return self


class CitaManualCreate(BaseModel):
    servicio_id: int = Field(..., gt=0)
    fecha_hora: datetime
    nombre_invitado: str = Field(..., min_length=2, max_length=150)
    telefono_invitado: str = Field(..., min_length=7, max_length=20)
    es_domicilio: bool = False
    direccion: str | None = Field(default=None, max_length=255)
    barbero_id: int | None = Field(default=None, gt=0)

    @field_validator("nombre_invitado", "telefono_invitado")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El campo no puede estar vacío")
        return cleaned

    @field_validator("direccion")
    @classmethod
    def strip_direccion(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_domicilio(self) -> "CitaManualCreate":
        if self.es_domicilio and not self.direccion:
            raise ValueError(
                "La dirección es obligatoria cuando la cita es a domicilio"
            )
        if not self.es_domicilio:
            self.direccion = None
        return self


class CitaEstadoUpdate(BaseModel):
    estado: Literal["COMPLETADA", "CANCELADA"]
    metodo_pago: Literal["EFECTIVO", "TRANSFERENCIA"] | None = None

    @model_validator(mode="after")
    def validate_metodo_pago(self) -> "CitaEstadoUpdate":
        if self.estado == "COMPLETADA" and self.metodo_pago is None:
            raise ValueError(
                "Debes indicar metodo_pago (EFECTIVO o TRANSFERENCIA) al completar la cita"
            )
        if self.estado == "CANCELADA":
            self.metodo_pago = None
        return self


class CitaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    barbero_id: int
    barbero_nombre: str | None = None
    cliente_usuario_id: int | None = None
    cliente_nombre: str | None = None
    cliente_telefono: str | None = None
    nombre_invitado: str | None = None
    telefono_invitado: str | None = None
    servicio_id: int
    servicio_nombre: str | None = None
    fecha_hora: datetime
    fecha_hora_fin: datetime
    precio: Decimal
    es_domicilio: bool
    direccion: str | None = None
    estado: str
    metodo_pago: str | None = None
    tiene_comprobante: bool = False
    comprobante_id: int | None = None
    creado_en: datetime


class ComprobanteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cita_id: int
    ruta_imagen: str
    monto: Decimal
    subido_en: datetime


class DesglosePago(BaseModel):
    metodo_pago: str
    cantidad: int
    total: Decimal


class ReporteIngresosResponse(BaseModel):
    barbero_id: int | None = None
    fecha_inicio: date
    fecha_fin: date
    total_ingresos: Decimal
    numero_cortes: int
    ticket_promedio: Decimal
    desglose_metodo_pago: list[DesglosePago]
