import hashlib
import logging
import secrets
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


def generate_token_pair() -> tuple[str, str]:
    """Genera un token en texto plano (para enviar por correo) y su hash SHA-256 (para BD)."""
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    return raw_token, token_hash


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _send_email(to_email: str, subject: str, body: str) -> None:
    """Envía un correo vía SMTP ligero; en desarrollo sin credenciales registra el contenido."""
    if not settings.SMTP_USER or not settings.SMTP_PASS:
        logger.warning(
            "[SMTP DEV MODE] Correo no enviado (sin credenciales SMTP). "
            "Para: %s | Asunto: %s | Contenido:\n%s",
            to_email,
            subject,
            body,
        )
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_USER
    msg["To"] = to_email
    msg.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
        server.starttls()
        server.login(settings.SMTP_USER, settings.SMTP_PASS)
        server.send_message(msg)


def send_verification_email(to_email: str, nombre: str, raw_token: str) -> None:
    subject = "Verifica tu correo - SistemaBarberia"
    body = (
        f"Hola {nombre},\n\n"
        "Gracias por registrarte en SistemaBarberia.\n"
        "Usa el siguiente token para verificar tu correo electrónico:\n\n"
        f"{raw_token}\n\n"
        "Este token expira en 24 horas.\n"
        "Si no creaste esta cuenta, puedes ignorar este mensaje."
    )
    _send_email(to_email, subject, body)


def send_password_reset_email(to_email: str, nombre: str, raw_token: str) -> None:
    subject = "Recuperación de contraseña - SistemaBarberia"
    body = (
        f"Hola {nombre},\n\n"
        "Recibimos una solicitud para restablecer tu contraseña en SistemaBarberia.\n"
        "Usa el siguiente token temporal para crear una nueva contraseña:\n\n"
        f"{raw_token}\n\n"
        "Este token expira en 1 hora.\n"
        "Si no realizaste esta solicitud, ignora este mensaje."
    )
    _send_email(to_email, subject, body)
