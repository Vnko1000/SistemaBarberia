import sys
from decimal import Decimal
from pathlib import Path

# Permite ejecutar: python scripts/seed.py desde SistemaBarberia/app
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import Barbero, Servicio, Usuario


def get_or_create_usuario(
    db,
    *,
    nombre: str,
    telefono: str,
    email: str,
    password: str,
    rol: str,
    email_verificado: bool = True,
) -> Usuario:
    usuario = db.query(Usuario).filter(Usuario.email == email).first()
    if usuario is not None:
        return usuario
    usuario = Usuario(
        nombre=nombre,
        telefono=telefono,
        email=email,
        password_hash=hash_password(password),
        rol=rol,
        email_verificado=email_verificado,
        activo=True,
    )
    db.add(usuario)
    db.flush()
    return usuario


def get_or_create_barbero(
    db,
    *,
    usuario: Usuario,
    nombre_artistico: str,
    datos_transferencia: str,
    domicilio_activo: bool,
) -> Barbero:
    barbero = db.query(Barbero).filter(Barbero.usuario_id == usuario.id).first()
    if barbero is not None:
        return barbero
    barbero = Barbero(
        usuario_id=usuario.id,
        nombre_artistico=nombre_artistico,
        datos_transferencia=datos_transferencia,
        domicilio_activo=domicilio_activo,
        activo=True,
    )
    db.add(barbero)
    db.flush()
    return barbero


def get_or_create_servicio(
    db,
    *,
    barbero_id: int,
    nombre: str,
    precio: str,
    duracion_min: int,
) -> Servicio:
    servicio = (
        db.query(Servicio)
        .filter(Servicio.barbero_id == barbero_id, Servicio.nombre == nombre)
        .first()
    )
    if servicio is not None:
        return servicio
    servicio = Servicio(
        barbero_id=barbero_id,
        nombre=nombre,
        precio=Decimal(precio),
        duracion_min=duracion_min,
        activo=True,
    )
    db.add(servicio)
    db.flush()
    return servicio


def run_seed() -> None:
    db = SessionLocal()
    try:
        # 1. Admin
        get_or_create_usuario(
            db,
            nombre="Administrador Principal",
            telefono="3000000000",
            email="admin@barberia.local",
            password="Admin1234!",
            rol="ADMIN",
        )

        # 2. Barbero 1 (con domicilio activo)
        u_b1 = get_or_create_usuario(
            db,
            nombre="Julián Vera",
            telefono="3001112233",
            email="barbero1@barberia.local",
            password="Barbero1234!",
            rol="BARBERO",
        )
        b1 = get_or_create_barbero(
            db,
            usuario=u_b1,
            nombre_artistico="JD Barber",
            datos_transferencia="Nequi / Bancolombia: 3001112233",
            domicilio_activo=True,
        )
        for nombre, precio, duracion in [
            ("Corte clásico", "18000.00", 30),
            ("Corte + barba", "28000.00", 45),
            ("Perfilado de barba", "12000.00", 20),
        ]:
            get_or_create_servicio(
                db,
                barbero_id=b1.id,
                nombre=nombre,
                precio=precio,
                duracion_min=duracion,
            )

        # 3. Barbero 2 (sin domicilio activo, para probar RN01 y RN02)
        u_b2 = get_or_create_usuario(
            db,
            nombre="Carlos Gómez",
            telefono="3004445566",
            email="barbero2@barberia.local",
            password="Barbero1234!",
            rol="BARBERO",
        )
        b2 = get_or_create_barbero(
            db,
            usuario=u_b2,
            nombre_artistico="Carlos Cuts",
            datos_transferencia="Daviplata: 3004445566",
            domicilio_activo=False,
        )
        for nombre, precio, duracion in [
            ("Fade degradado", "20000.00", 35),
            ("Corte niño", "14000.00", 25),
        ]:
            get_or_create_servicio(
                db,
                barbero_id=b2.id,
                nombre=nombre,
                precio=precio,
                duracion_min=duracion,
            )

        # 4. Cliente global verificado
        get_or_create_usuario(
            db,
            nombre="Andrés Pérez",
            telefono="3007778899",
            email="cliente@barberia.local",
            password="Cliente1234!",
            rol="CLIENTE",
        )

        db.commit()
        print("Seed completado correctamente.")
        print("Cuentas de prueba:")
        print("  ADMIN    -> admin@barberia.local    / Admin1234!")
        print("  BARBERO1 -> barbero1@barberia.local / Barbero1234! (domicilio_activo=True)")
        print("  BARBERO2 -> barbero2@barberia.local / Barbero1234! (domicilio_activo=False)")
        print("  CLIENTE  -> cliente@barberia.local  / Cliente1234!")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()