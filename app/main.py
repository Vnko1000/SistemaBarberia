import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.routers import auth, barbero, citas, comprobantes, publico, reportes, servicios


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Garantiza que exista la carpeta privada de comprobantes (RN06)."""
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="SistemaBarberia API", version="0.1.0", lifespan=lifespan)

# Configuracion CORS para el frontend ligero / futura app movil
_raw_origins = os.getenv("CORS_ORIGINS", "")
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins or ["*"],
    allow_credentials=bool(_allowed_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Sistema"])
def health_check():
    return {"status": "ok", "service": "SistemaBarberia"}


@app.get("/health/db", tags=["Sistema"])
def db_health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


# Fase 1 - Auth unificado (RN01, RN07)
app.include_router(auth.router)

# Fase 2 - Catalogo publico y servicios (RN01, RN02)
app.include_router(publico.router)
app.include_router(servicios.router)

# Fase 3 - Citas y turnos walk-in (RN03, RN04, RN07)
app.include_router(citas.router)
app.include_router(barbero.router)

# Fase 4 - Comprobantes privados y reportes (RN05, RN06)
app.include_router(comprobantes.router)
app.include_router(reportes.router)

# Frontend estatico ligero (descomentar cuando las vistas esten listas):
# NOTA DE SEGURIDAD (RN06): /uploads NUNCA se monta como archivos estaticos publicos.
# app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
