from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database import get_db
from app.models import Barbero, Usuario

bearer_scheme = HTTPBearer(auto_error=True)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    """Extrae y valida el usuario autenticado a partir del Bearer JWT."""
    token = credentials.credentials
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id_raw = payload.get("sub")
        if user_id_raw is None:
            raise credentials_error
        user_id = int(user_id_raw)
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise credentials_error

    usuario = db.query(Usuario).filter(Usuario.id == user_id).first()
    if usuario is None or not usuario.activo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario no encontrado o inactivo",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return usuario


def require_roles(*allowed_roles: str) -> Callable[..., Usuario]:
    """Genera una dependencia que exige uno de los roles permitidos (RN01/RN07)."""

    def _checker(current_user: Usuario = Depends(get_current_user)) -> Usuario:
        if current_user.rol not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permisos para acceder a este recurso",
            )
        return current_user

    return _checker


def get_current_barbero(
    current_user: Usuario = Depends(require_roles("BARBERO")),
    db: Session = Depends(get_db),
) -> Barbero:
    """Obtiene el perfil de Barbero vinculado al usuario autenticado (RN01)."""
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
    return barbero
