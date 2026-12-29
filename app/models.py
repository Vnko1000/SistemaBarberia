from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint(
            "rol IN ('CLIENTE', 'BARBERO', 'ADMIN')", name="chk_usuarios_rol"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    telefono: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[str] = mapped_column(String(20), nullable=False)
    email_verificado: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    barbero: Mapped["Barbero | None"] = relationship(
        back_populates="usuario", uselist=False
    )
    citas_cliente: Mapped[list["Cita"]] = relationship(
        back_populates="cliente_usuario"
    )
    tokens: Mapped[list["TokenVerificacion"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan"
    )


class Barbero(Base):
    __tablename__ = "barberos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    nombre_artistico: Mapped[str] = mapped_column(String(100), nullable=False)
    datos_transferencia: Mapped[str | None] = mapped_column(Text)
    domicilio_activo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    usuario: Mapped["Usuario"] = relationship(back_populates="barbero")
    servicios: Mapped[list["Servicio"]] = relationship(
        back_populates="barbero", cascade="all, delete-orphan"
    )
    citas: Mapped[list["Cita"]] = relationship(back_populates="barbero")


class Servicio(Base):
    __tablename__ = "servicios"
    __table_args__ = (
        CheckConstraint("precio >= 0", name="chk_servicios_precio"),
        CheckConstraint("duracion_min > 0", name="chk_servicios_duracion"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    barbero_id: Mapped[int] = mapped_column(
        ForeignKey("barberos.id", ondelete="CASCADE"), nullable=False
    )
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    duracion_min: Mapped[int] = mapped_column(Integer, nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    barbero: Mapped["Barbero"] = relationship(back_populates="servicios")
    citas: Mapped[list["Cita"]] = relationship(back_populates="servicio")


class Cita(Base):
    __tablename__ = "citas"
    __table_args__ = (
        CheckConstraint("precio >= 0", name="chk_citas_precio"),
        CheckConstraint(
            "estado IN ('CONFIRMADA', 'COMPLETADA', 'CANCELADA')",
            name="chk_citas_estado",
        ),
        CheckConstraint(
            "metodo_pago IN ('EFECTIVO', 'TRANSFERENCIA') OR metodo_pago IS NULL",
            name="chk_citas_metodo_pago",
        ),
        CheckConstraint(
            "cliente_usuario_id IS NOT NULL OR nombre_invitado IS NOT NULL",
            name="chk_cliente_o_invitado",
        ),
        CheckConstraint(
            "es_domicilio = FALSE OR (direccion IS NOT NULL AND TRIM(direccion) <> '')",
            name="chk_direccion_domicilio",
        ),
        CheckConstraint("fecha_hora_fin > fecha_hora", name="chk_rango_horario"),
        Index(
            "ux_cita_activa",
            "barbero_id",
            "fecha_hora",
            unique=True,
            postgresql_where=text("estado <> 'CANCELADA'"),
        ),
        Index("idx_citas_barbero_fecha", "barbero_id", "fecha_hora"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    barbero_id: Mapped[int] = mapped_column(
        ForeignKey("barberos.id", ondelete="RESTRICT"), nullable=False
    )
    cliente_usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL")
    )
    nombre_invitado: Mapped[str | None] = mapped_column(String(150))
    telefono_invitado: Mapped[str | None] = mapped_column(String(20))
    servicio_id: Mapped[int] = mapped_column(
        ForeignKey("servicios.id", ondelete="RESTRICT"), nullable=False
    )
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    fecha_hora_fin: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    es_domicilio: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    direccion: Mapped[str | None] = mapped_column(String(255))
    estado: Mapped[str] = mapped_column(
        String(20), nullable=False, default="CONFIRMADA"
    )
    metodo_pago: Mapped[str | None] = mapped_column(String(20))
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    barbero: Mapped["Barbero"] = relationship(back_populates="citas")
    cliente_usuario: Mapped["Usuario | None"] = relationship(
        back_populates="citas_cliente"
    )
    servicio: Mapped["Servicio"] = relationship(back_populates="citas")
    comprobante: Mapped["ComprobanteTransferencia | None"] = relationship(
        back_populates="cita", uselist=False, cascade="all, delete-orphan"
    )


class TokenVerificacion(Base):
    __tablename__ = "tokens_verificacion"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('VERIFICACION_EMAIL', 'RESET_PASSWORD')",
            name="chk_tokens_tipo",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True
    )
    tipo: Mapped[str] = mapped_column(String(30), nullable=False)
    expira_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    usado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="tokens")


class ComprobanteTransferencia(Base):
    __tablename__ = "comprobantes_transferencia"
    __table_args__ = (
        CheckConstraint("monto >= 0", name="chk_comprobantes_monto"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    cita_id: Mapped[int] = mapped_column(
        ForeignKey("citas.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    ruta_imagen: Mapped[str] = mapped_column(String(255), nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    subido_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    cita: Mapped["Cita"] = relationship(back_populates="comprobante")