from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings

ALLOWED_MIME_TO_EXT = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def _has_valid_magic_bytes(data: bytes, mime_type: str) -> bool:
    """Valida firma binaria básica para evitar archivos renombrados maliciosos."""
    if mime_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if mime_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if mime_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


async def save_comprobante_image(
    file: UploadFile,
    *,
    barbero_id: int,
    cita_id: int,
) -> str:
    """Valida y guarda el comprobante en /uploads/comprobantes/{barbero_id}/{yyyy-mm}/ (RN06)."""
    content_type = (file.content_type or "").lower().strip()
    if content_type not in ALLOWED_MIME_TO_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato no permitido. Solo se admiten imágenes JPG, PNG o WEBP.",
        )

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"La imagen supera el tamaño máximo permitido de {settings.MAX_UPLOAD_MB} MB.",
        )
    if not data or not _has_valid_magic_bytes(data, content_type):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo no corresponde a una imagen JPG, PNG o WEBP válida.",
        )

    now = datetime.now(timezone.utc)
    month_dir = now.strftime("%Y-%m")
    timestamp = int(now.timestamp())
    ext = ALLOWED_MIME_TO_EXT[content_type]

    relative_path = Path(str(barbero_id)) / month_dir / f"cita_{cita_id}_{timestamp}{ext}"
    base_dir = Path(settings.UPLOAD_DIR).resolve()
    target_path = (base_dir / relative_path).resolve()
    target_path.relative_to(base_dir)  # Protección contra path traversal

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(data)

    return relative_path.as_posix()


def delete_comprobante_file(relative_path: str | None) -> None:
    """Elimina de disco un comprobante previo si existe (reemplazo o limpieza RN06)."""
    if not relative_path:
        return
    base_dir = Path(settings.UPLOAD_DIR).resolve()
    target_path = (base_dir / relative_path).resolve()
    try:
        target_path.relative_to(base_dir)
    except ValueError:
        return
    if target_path.is_file():
        target_path.unlink(missing_ok=True)


def resolve_comprobante_path(relative_path: str) -> Path:
    """Devuelve la ruta física segura de un comprobante validando que esté dentro de UPLOAD_DIR."""
    base_dir = Path(settings.UPLOAD_DIR).resolve()
    target_path = (base_dir / relative_path).resolve()
    try:
        target_path.relative_to(base_dir)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ruta de comprobante inválida",
        )
    if not target_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Archivo de comprobante no encontrado en el servidor",
        )
    return target_path
