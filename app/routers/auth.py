from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models import Barbero, TokenVerificacion, Usuario
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserResponse,
    VerifyEmailRequest,
)
from app.services.email_service import (
    generate_token_pair,
    hash_token,
    send_password_reset_email,
    send_verification_email,
)

router = APIRouter(prefix="/auth", tags=["Auth"])

VERIFICATION_TOKEN_HOURS = 24
RESET_TOKEN_HOURS = 1


def _resolve_redirect(rol: str) -> str:
    if rol == "CLIENTE":
        return "/cliente/agendar.html"
    return "/panel/agenda.html"


def _build_user_response(usuario: Usuario, barbero_id: int | None) -> UserResponse:
    return UserResponse(
        id=usuario.id,
        nombre=usuario.nombre,
        telefono=usuario.telefono,
        email=usuario.email,
        rol=usuario.rol,
        email_verificado=usuario.email_verificado,
        activo=usuario.activo,
        barbero_id=barbero_id,
    )


@router.post(
    "/register",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Registra una cuenta global de cliente y envía token de verificación (RN07)."""
    existing = db.query(Usuario).filter(Usuario.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta registrada con ese correo electrónico",
        )

    usuario = Usuario(
        nombre=payload.nombre,
        telefono=payload.telefono,
        email=payload.email,
        password_hash=hash_password(payload.password),
        rol="CLIENTE",
        email_verificado=False,
        activo=True,
    )
    db.add(usuario)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta registrada con ese correo electrónico",
        )

    raw_token, token_hash = generate_token_pair()
    token_record = TokenVerificacion(
        usuario_id=usuario.id,
        token_hash=token_hash,
        tipo="VERIFICACION_EMAIL",
        expira_en=datetime.now(timezone.utc)
        + timedelta(hours=VERIFICATION_TOKEN_HOURS),
        usado=False,
    )
    db.add(token_record)
    db.commit()

    send_verification_email(usuario.email, usuario.nombre, raw_token)
    return MessageResponse(
        message="Cuenta creada. Revisa tu correo para verificar tu dirección."
    )


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    """Valida el token de verificación y marca email_verificado = true (RN07)."""
    token_hash = hash_token(payload.token.strip())
    record = (
        db.query(TokenVerificacion)
        .filter(
            TokenVerificacion.token_hash == token_hash,
            TokenVerificacion.tipo == "VERIFICACION_EMAIL",
        )
        .first()
    )
    if record is None or record.usado:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token de verificación inválido o ya utilizado",
        )

    now = datetime.now(timezone.utc)
    expira_en = record.expira_en
    if expira_en.tzinfo is None:
        expira_en = expira_en.replace(tzinfo=timezone.utc)
    if expira_en < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El token de verificación ha expirado",
        )

    usuario = db.query(Usuario).filter(Usuario.id == record.usuario_id).first()
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario asociado no encontrado",
        )

    usuario.email_verificado = True
    record.usado = True
    db.commit()
    return MessageResponse(message="Correo verificado correctamente.")


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Login unificado para CLIENTE, BARBERO y ADMIN con redirección por rol (RN07)."""
    usuario = db.query(Usuario).filter(Usuario.email == payload.email).first()
    if usuario is None or not verify_password(payload.password, usuario.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos",
        )
    if not usuario.activo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tu cuenta se encuentra inactiva",
        )

    barbero_id: int | None = None
    if usuario.rol == "BARBERO":
        barbero = (
            db.query(Barbero)
            .filter(Barbero.usuario_id == usuario.id, Barbero.activo.is_(True))
            .first()
        )
        barbero_id = barbero.id if barbero else None

    access_token = create_access_token(
        subject=usuario.id,
        rol=usuario.rol,
        barbero_id=barbero_id,
    )
    return TokenResponse(
        access_token=access_token,
        rol=usuario.rol,
        barbero_id=barbero_id,
        redirect_to=_resolve_redirect(usuario.rol),
        usuario=_build_user_response(usuario, barbero_id),
    )


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Envía token temporal solo si el correo existe, está activo y verificado (RN07)."""
    usuario = db.query(Usuario).filter(Usuario.email == payload.email).first()
    if usuario and usuario.activo and usuario.email_verificado:
        # Invalidar tokens previos de reset no usados
        (
            db.query(TokenVerificacion)
            .filter(
                TokenVerificacion.usuario_id == usuario.id,
                TokenVerificacion.tipo == "RESET_PASSWORD",
                TokenVerificacion.usado.is_(False),
            )
            .update({"usado": True})
        )
        raw_token, token_hash = generate_token_pair()
        token_record = TokenVerificacion(
            usuario_id=usuario.id,
            token_hash=token_hash,
            tipo="RESET_PASSWORD",
            expira_en=datetime.now(timezone.utc)
            + timedelta(hours=RESET_TOKEN_HOURS),
            usado=False,
        )
        db.add(token_record)
        db.commit()
        send_password_reset_email(usuario.email, usuario.nombre, raw_token)

    return MessageResponse(
        message="Si el correo existe y está verificado, recibirás instrucciones para restablecer tu contraseña."
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Restablece la contraseña validando el token temporal de recuperación (RN07)."""
    token_hash = hash_token(payload.token.strip())
    record = (
        db.query(TokenVerificacion)
        .filter(
            TokenVerificacion.token_hash == token_hash,
            TokenVerificacion.tipo == "RESET_PASSWORD",
        )
        .first()
    )
    if record is None or record.usado:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token de recuperación inválido o ya utilizado",
        )

    now = datetime.now(timezone.utc)
    expira_en = record.expira_en
    if expira_en.tzinfo is None:
        expira_en = expira_en.replace(tzinfo=timezone.utc)
    if expira_en < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El token de recuperación ha expirado",
        )

    usuario = db.query(Usuario).filter(Usuario.id == record.usuario_id).first()
    if usuario is None or not usuario.activo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado o inactivo",
        )

    usuario.password_hash = hash_password(payload.new_password)
    record.usado = True
    db.commit()
    return MessageResponse(message="Contraseña actualizada correctamente.")


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Devuelve el perfil del usuario autenticado."""
    barbero_id: int | None = None
    if current_user.rol == "BARBERO":
        barbero = (
            db.query(Barbero)
            .filter(Barbero.usuario_id == current_user.id, Barbero.activo.is_(True))
            .first()
        )
        barbero_id = barbero.id if barbero else None
    return _build_user_response(current_user, barbero_id)
