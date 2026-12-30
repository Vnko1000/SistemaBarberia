from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.core.config import BASE_DIR 
app = FastAPI(title="SistemaBarberia API", version="0.1.0")


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "SistemaBarberia"}


@app.get("/health/db")
def db_health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


# Aquí iremos incluyendo los routers en el siguiente paso:
# from app.routers import auth, publico, citas, barbero, servicios, comprobantes, reportes
# app.include_router(auth.router)
# ...

# Servir el frontend ligero estático desde /
app.mount("/", StaticFiles(directory=BASE_DIR/ "frontend", html=True), name="frontend")