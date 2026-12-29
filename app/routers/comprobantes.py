from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.core.deps import require_roles
from app.database import get_db
from app.models import Barbero, Cita, ComprobanteTransferencia, Usuario
from app.schemas.cita import ComprobanteResponse
from app.services.upload_service import (
    delete_comprobante_file,
    resolve_comprobante_path,
    save_comprobante_image,
)

router = APIRouter(prefix="/comprobantes", tags=["Comprobantes"])


def _verify_barbero_access(db: Session, current_user: Usuario, barbero_id: int) -> None:
    if current_user.rol == "ADMIN":
        return
    barbero = (
        db.query(Barbero)
        .filter(Barbero.usuario_id == current_user.id, Barbero.activo.is_(True))
        .first()
    )
    if barbero is None or barbero.id != barbero_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a los comprobantes de otro barbero",
        )


@router.post("", response_model=ComprobanteResponse, status_code=status.HTTP_201_CREATED)
async def subir_comprobante(
    cita_id: int = Form(..., gt=0),
    monto: Decimal | None = Form(default=None, ge=0),
    file: UploadFile = File(...),
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Adjunta o reemplaza el comprobante de transferencia de una cita (RN04, RN06)."""
    cita = (
        db.query(Cita)
        .options(joinedload(Cita.comprobante))
        .filter(Cita.id == cita_id)
        .first()
    )
    if cita is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cita no encontrada",
        )

    _verify_barbero_access(db, current_user, cita.barbero_id)

    if cita.estado != "COMPLETADA" or cita.metodo_pago != "TRANSFERENCIA":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se adjuntan comprobantes a citas COMPLETADAS pagadas por TRANSFERENCIA",
        )

    nueva_ruta = await save_comprobante_image(
        file,
        barbero_id=cita.barbero_id,
        cita_id=cita.id,
    )
    monto_final = monto if monto is not None else cita.precio

    if cita.comprobante is not None:
        ruta_anterior = cita.comprobante.ruta_imagen
        cita.comprobante.ruta_imagen = nueva_ruta
        cita.comprobante.monto = monto_final
        db.commit()
        db.refresh(cita.comprobante)
        delete_comprobante_file(ruta_anterior)
        return cita.comprobante

    comprobante = ComprobanteTransferencia(
        cita_id=cita.id,
        ruta_imagen=nueva_ruta,
        monto=monto_final,
    )
    db.add(comprobante)
    db.commit()
    db.refresh(comprobante)
    return comprobante


@router.get("/{comprobante_id}/imagen")
def obtener_imagen_comprobante(
    comprobante_id: int,
    current_user: Usuario = Depends(require_roles("BARBERO", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Sirve la imagen del comprobante únicamente al barbero dueño o ADMIN (RN06)."""
    comprobante = (
        db.query(ComprobanteTransferencia)
        .options(joinedload(ComprobanteTransferencia.cita))
        .filter(ComprobanteTransferencia.id == comprobante_id)
        .first()
    )
    if comprobante is None or comprobante.cita is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comprobante no encontrado",
        )

    _verify_barbero_access(db, current_user, comprobante.cita.barbero_id)
    file_path = resolve_comprobante_path(comprobante.ruta_imagen)
    return FileResponse(path=file_path)
