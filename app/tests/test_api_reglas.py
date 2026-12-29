import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Permite ejecutar: pytest tests/test_api_reglas.py desde SistemaBarberia/app
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import settings
from app.core.security import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import Barbero, Cita, Servicio, Usuario
from app.routers import auth as auth_router

# PNG mínimo válido de 1x1 píxel (cumple firma binaria / magic bytes)
VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(client: TestClient, email: str, password: str) -> dict:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture
def env_prueba(monkeypatch):
    """Crea usuarios/barberos/servicios aislados y los limpia al finalizar."""
    tag = uuid.uuid4().hex[:8]
    captured_tokens: dict[str, str] = {}

    monkeypatch.setattr(
        auth_router,
        "send_verification_email",
        lambda to_email, _nombre, raw_token: captured_tokens.__setitem__(
            f"verify:{to_email}", raw_token
        ),
    )
    monkeypatch.setattr(
        auth_router,
        "send_password_reset_email",
        lambda to_email, _nombre, raw_token: captured_tokens.__setitem__(
            f"reset:{to_email}", raw_token
        ),
    )

    db = SessionLocal()
    created_user_ids: list[int] = []
    created_barbero_ids: list[int] = []
    uploaded_rel_paths: list[str] = []

    try:
        u_admin = Usuario(
            nombre="Admin Test",
            telefono="3000000001",
            email=f"admin_{tag}@example.com",
            password_hash=hash_password("Pass1234!"),
            rol="ADMIN",
            email_verificado=True,
            activo=True,
        )
        u_b1 = Usuario(
            nombre="Barbero Uno Test",
            telefono="3000000002",
            email=f"b1_{tag}@example.com",
            password_hash=hash_password("Pass1234!"),
            rol="BARBERO",
            email_verificado=True,
            activo=True,
        )
        u_b2 = Usuario(
            nombre="Barbero Dos Test",
            telefono="3000000003",
            email=f"b2_{tag}@example.com",
            password_hash=hash_password("Pass1234!"),
            rol="BARBERO",
            email_verificado=True,
            activo=True,
        )
        db.add_all([u_admin, u_b1, u_b2])
        db.flush()
        created_user_ids.extend([u_admin.id, u_b1.id, u_b2.id])

        b1 = Barbero(
            usuario_id=u_b1.id,
            nombre_artistico=f"Barber1 {tag}",
            datos_transferencia="Nequi 3000000002",
            domicilio_activo=False,  # Inicia desactivado para probar RN02
            activo=True,
        )
        b2 = Barbero(
            usuario_id=u_b2.id,
            nombre_artistico=f"Barber2 {tag}",
            datos_transferencia="Daviplata 3000000003",
            domicilio_activo=True,
            activo=True,
        )
        db.add_all([b1, b2])
        db.flush()
        created_barbero_ids.extend([b1.id, b2.id])

        s1 = Servicio(
            barbero_id=b1.id,
            nombre="Corte B1",
            precio=Decimal("20000.00"),
            duracion_min=30,
            activo=True,
        )
        s2 = Servicio(
            barbero_id=b2.id,
            nombre="Corte B2",
            precio=Decimal("25000.00"),
            duracion_min=30,
            activo=True,
        )
        db.add_all([s1, s2])
        db.commit()

        data = {
            "tag": tag,
            "client": TestClient(app),
            "captured_tokens": captured_tokens,
            "uploaded_rel_paths": uploaded_rel_paths,
            "admin_email": u_admin.email,
            "b1_email": u_b1.email,
            "b2_email": u_b2.email,
            "b1_id": b1.id,
            "b2_id": b2.id,
            "s1_id": s1.id,
            "s2_id": s2.id,
            "password": "Pass1234!",
            "created_user_ids": created_user_ids,
        }
        yield data
    finally:
        # Limpiar citas primero (FK RESTRICT con barberos/servicios)
        if created_barbero_ids:
            db.query(Cita).filter(Cita.barbero_id.in_(created_barbero_ids)).delete(
                synchronize_session=False
            )
            db.query(Servicio).filter(
                Servicio.barbero_id.in_(created_barbero_ids)
            ).delete(synchronize_session=False)
            db.query(Barbero).filter(Barbero.id.in_(created_barbero_ids)).delete(
                synchronize_session=False
            )
        if created_user_ids:
            db.query(Usuario).filter(Usuario.id.in_(created_user_ids)).delete(
                synchronize_session=False
            )
        db.commit()
        db.close()

        # Limpiar comprobantes de prueba en disco
        base_dir = Path(settings.UPLOAD_DIR).resolve()
        for rel in uploaded_rel_paths:
            path = (base_dir / rel).resolve()
            if path.is_file():
                path.unlink(missing_ok=True)


def test_rn01_a_rn07_flujo_completo(env_prueba):
    client: TestClient = env_prueba["client"]
    tokens = env_prueba["captured_tokens"]
    tag = env_prueba["tag"]
    b1_id = env_prueba["b1_id"]
    b2_id = env_prueba["b2_id"]
    s1_id = env_prueba["s1_id"]
    s2_id = env_prueba["s2_id"]
    pw = env_prueba["password"]

    # ==========================================================
    # RN07: Registro global, verificación, login y reset password
    # ==========================================================
    cli_email = f"cli_{tag}@example.com"
    r = client.post(
        "/auth/register",
        json={
            "nombre": "Cliente Test",
            "telefono": "3009998877",
            "email": cli_email,
            "password": pw,
            "confirm_password": pw,
        },
    )
    assert r.status_code == 201, r.text

    # Registrar el usuario creado para limpieza automática
    db = SessionLocal()
    u_cli = db.query(Usuario).filter(Usuario.email == cli_email).first()
    assert u_cli is not None and u_cli.email_verificado is False
    env_prueba["created_user_ids"].append(u_cli.id)
    db.close()

    # Email duplicado -> 409
    r_dup = client.post(
        "/auth/register",
        json={
            "nombre": "Dup",
            "telefono": "3009998877",
            "email": cli_email,
            "password": pw,
            "confirm_password": pw,
        },
    )
    assert r_dup.status_code == 409

    # Forgot password antes de verificar correo -> NO genera token
    r_fp_unver = client.post("/auth/forgot-password", json={"email": cli_email})
    assert r_fp_unver.status_code == 200
    assert f"reset:{cli_email}" not in tokens

    # Verificar correo con token capturado
    verify_token = tokens[f"verify:{cli_email}"]
    r_ver = client.post("/auth/verify-email", json={"token": verify_token})
    assert r_ver.status_code == 200, r_ver.text

    # Forgot + Reset password con correo ya verificado
    r_fp = client.post("/auth/forgot-password", json={"email": cli_email})
    assert r_fp.status_code == 200
    reset_token = tokens[f"reset:{cli_email}"]
    new_pw = "NewPass1234!"
    r_rst = client.post(
        "/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": new_pw,
            "confirm_password": new_pw,
        },
    )
    assert r_rst.status_code == 200, r_rst.text

    # Login unificado por rol + redirección
    cli_login = _login(client, cli_email, new_pw)
    b1_login = _login(client, env_prueba["b1_email"], pw)
    b2_login = _login(client, env_prueba["b2_email"], pw)
    admin_login = _login(client, env_prueba["admin_email"], pw)

    assert cli_login["redirect_to"] == "/cliente/agendar.html"
    assert b1_login["redirect_to"] == "/panel/agenda.html"
    assert admin_login["redirect_to"] == "/panel/agenda.html"

    cli_h = _auth_headers(cli_login["access_token"])
    b1_h = _auth_headers(b1_login["access_token"])
    b2_h = _auth_headers(b2_login["access_token"])
    admin_h = _auth_headers(admin_login["access_token"])

    # Fecha futura en UTC-5 (evita choques con "ahora")
    fecha_base = (datetime.now(timezone.utc) + timedelta(days=2)).date()
    slot_10 = f"{fecha_base.isoformat()}T10:00:00-05:00"
    slot_10_15 = f"{fecha_base.isoformat()}T10:15:00-05:00"
    slot_11 = f"{fecha_base.isoformat()}T11:00:00-05:00"
    slot_12 = f"{fecha_base.isoformat()}T12:00:00-05:00"

    # ==========================================================
    # RN02: Interruptor dinámico de domicilio
    # ==========================================================
    # b1 tiene domicilio_activo=False -> debe rechazar domicilio
    r_dom_off = client.post(
        "/citas",
        headers=cli_h,
        json={
            "barbero_id": b1_id,
            "servicio_id": s1_id,
            "fecha_hora": slot_10,
            "es_domicilio": True,
            "direccion": "Calle 10 # 5-20",
        },
    )
    assert r_dom_off.status_code == 400

    # Sin dirección cuando es_domicilio=True -> 422
    r_sin_dir = client.post(
        "/citas",
        headers=cli_h,
        json={
            "barbero_id": b2_id,
            "servicio_id": s2_id,
            "fecha_hora": slot_10,
            "es_domicilio": True,
        },
    )
    assert r_sin_dir.status_code == 422

    # Activar domicilio para b1
    r_toggle = client.patch(
        "/barbero/domicilio",
        headers=b1_h,
        json={"domicilio_activo": True},
    )
    assert r_toggle.status_code == 200
    assert r_toggle.json()["domicilio_activo"] is True

    # ==========================================================
    # RN03 & RN04: Cita CONFIRMADA, cruces, cancelación y re-agenda
    # ==========================================================
    r_c1 = client.post(
        "/citas",
        headers=cli_h,
        json={
            "barbero_id": b1_id,
            "servicio_id": s1_id,
            "fecha_hora": slot_10,
            "es_domicilio": True,
            "direccion": "Calle 10 # 5-20",
        },
    )
    assert r_c1.status_code == 201, r_c1.text
    c1 = r_c1.json()
    assert c1["estado"] == "CONFIRMADA"
    assert c1["metodo_pago"] is None
    assert Decimal(str(c1["precio"])) == Decimal("20000.00")

    # Mismo horario -> 409
    r_exact = client.post(
        "/citas",
        headers=cli_h,
        json={
            "barbero_id": b1_id,
            "servicio_id": s1_id,
            "fecha_hora": slot_10,
            "es_domicilio": False,
        },
    )
    assert r_exact.status_code == 409

    # Solapamiento parcial (+15 min dentro de corte de 30 min) -> 409
    r_overlap = client.post(
        "/citas",
        headers=cli_h,
        json={
            "barbero_id": b1_id,
            "servicio_id": s1_id,
            "fecha_hora": slot_10_15,
            "es_domicilio": False,
        },
    )
    assert r_overlap.status_code == 409

    # Cancelar libera el horario y permite volver a reservar (prueba índice parcial)
    r_cancel = client.patch(f"/citas/{c1['id']}/cancelar", headers=cli_h)
    assert r_cancel.status_code == 200
    assert r_cancel.json()["estado"] == "CANCELADA"

    r_rebook = client.post(
        "/citas",
        headers=cli_h,
        json={
            "barbero_id": b1_id,
            "servicio_id": s1_id,
            "fecha_hora": slot_10,
            "es_domicilio": False,
        },
    )
    assert r_rebook.status_code == 201, r_rebook.text
    c1_activa = r_rebook.json()

    # Cambiar precio del servicio después NO debe alterar el precio fijado en la cita (RN05)
    r_upd_serv = client.put(
        f"/servicios/{s1_id}",
        headers=b1_h,
        json={"precio": 30000},
    )
    assert r_upd_serv.status_code == 200

    # RN07: Turno presencial walk-in sin email ni contraseña
    r_walk = client.post(
        "/barbero/citas/manual",
        headers=b1_h,
        json={
            "servicio_id": s1_id,
            "fecha_hora": slot_11,
            "nombre_invitado": "Invitado Presencial",
            "telefono_invitado": "3112223344",
            "es_domicilio": False,
        },
    )
    assert r_walk.status_code == 201, r_walk.text
    c_walk = r_walk.json()
    assert c_walk["cliente_usuario_id"] is None
    assert Decimal(str(c_walk["precio"])) == Decimal("30000.00")

    # Cita confirmada extra (no debe sumar en ingresos)
    r_pend = client.post(
        "/citas",
        headers=cli_h,
        json={
            "barbero_id": b1_id,
            "servicio_id": s1_id,
            "fecha_hora": slot_12,
            "es_domicilio": False,
        },
    )
    assert r_pend.status_code == 201

    # Completar sin metodo_pago -> 422 (RN04)
    r_sin_pago = client.patch(
        f"/citas/{c1_activa['id']}/estado",
        headers=b1_h,
        json={"estado": "COMPLETADA"},
    )
    assert r_sin_pago.status_code == 422

    # Completar cita 1 por TRANSFERENCIA y walk-in por EFECTIVO
    r_ok1 = client.patch(
        f"/citas/{c1_activa['id']}/estado",
        headers=b1_h,
        json={"estado": "COMPLETADA", "metodo_pago": "TRANSFERENCIA"},
    )
    assert r_ok1.status_code == 200

    r_ok2 = client.patch(
        f"/citas/{c_walk['id']}/estado",
        headers=b1_h,
        json={"estado": "COMPLETADA", "metodo_pago": "EFECTIVO"},
    )
    assert r_ok2.status_code == 200

    # ==========================================================
    # RN01: Aislamiento estricto por barbero_id
    # ==========================================================
    assert client.put(
        f"/servicios/{s2_id}", headers=b1_h, json={"precio": 1000}
    ).status_code == 403
    assert client.patch(
        f"/citas/{c1_activa['id']}/estado",
        headers=b2_h,
        json={"estado": "CANCELADA"},
    ).status_code == 403

    b2_citas = client.get("/citas", headers=b2_h).json()
    assert all(c["barbero_id"] == b2_id for c in b2_citas)

    admin_citas = client.get(f"/citas?barbero_id={b1_id}", headers=admin_h).json()
    assert len(admin_citas) >= 3

    # ==========================================================
    # RN05: Reporte financiero solo COMPLETADA
    # ==========================================================
    r_rep = client.get(
        f"/reportes/ingresos?fecha_inicio={fecha_base}&fecha_fin={fecha_base}",
        headers=b1_h,
    )
    assert r_rep.status_code == 200, r_rep.text
    rep = r_rep.json()
    # 20000 (precio congelado antes de subir el servicio) + 30000 = 50000
    assert Decimal(str(rep["total_ingresos"])) == Decimal("50000.00")
    assert rep["numero_cortes"] == 2
    assert Decimal(str(rep["ticket_promedio"])) == Decimal("25000.00")

    # ==========================================================
    # RN06: Almacenamiento privado y validación de comprobantes
    # ==========================================================
    # MIME inválido -> 400
    r_bad_mime = client.post(
        "/comprobantes",
        headers=b1_h,
        data={"cita_id": str(c1_activa["id"])},
        files={"file": ("nota.txt", b"hola", "text/plain")},
    )
    assert r_bad_mime.status_code == 400

    # PNG con magic bytes falsos -> 400
    r_bad_bytes = client.post(
        "/comprobantes",
        headers=b1_h,
        data={"cita_id": str(c1_activa["id"])},
        files={"file": ("falso.png", b"no es un png real", "image/png")},
    )
    assert r_bad_bytes.status_code == 400

    # Archivo mayor a 2 MB -> 413
    r_too_big = client.post(
        "/comprobantes",
        headers=b1_h,
        data={"cita_id": str(c1_activa["id"])},
        files={"file": ("grande.png", VALID_PNG + b"0" * (2 * 1024 * 1024 + 10), "image/png")},
    )
    assert r_too_big.status_code == 413

    # Subida válida
    r_up1 = client.post(
        "/comprobantes",
        headers=b1_h,
        data={"cita_id": str(c1_activa["id"])},
        files={"file": ("pago.png", VALID_PNG, "image/png")},
    )
    assert r_up1.status_code == 201, r_up1.text
    comp1 = r_up1.json()
    env_prueba["uploaded_rel_paths"].append(comp1["ruta_imagen"])

    # Acceso permitido solo a dueño y ADMIN; bloqueado a otro barbero y cliente
    assert (
        client.get(f"/comprobantes/{comp1['id']}/imagen", headers=b1_h).status_code == 200
    )
    assert (
        client.get(f"/comprobantes/{comp1['id']}/imagen", headers=admin_h).status_code
        == 200
    )
    assert (
        client.get(f"/comprobantes/{comp1['id']}/imagen", headers=b2_h).status_code == 403
    )
    assert (
        client.get(f"/comprobantes/{comp1['id']}/imagen", headers=cli_h).status_code
        == 403
    )