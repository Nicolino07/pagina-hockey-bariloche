"""
Noticias destacadas y noticia fijada en portada (migración 0053).

- Fijada: va primera en la portada y en el listado; una sola a la vez (fijar
  otra desfija la anterior); vence al terminar el día `fijada_hasta` (hora de
  Argentina) o nunca, si no tiene fecha.
- Destacada: solo una marca para el sitio (tarjeta de 2 columnas).

Cambian cuál es la noticia fijada de toda la base: SOLO corren contra una base
descartable cuyo nombre contenga "test" (TEST_DATABASE_URL, ver
tests/README.md).
"""
import os
from datetime import timedelta
from urllib.parse import urlparse

import pytest

_URL = os.environ.get("TEST_DATABASE_URL", "")
if "test" not in urlparse(_URL).path.lstrip("/"):
    pytest.skip(
        "test_noticias_fijada.py necesita TEST_DATABASE_URL apuntando a una base descartable "
        "(con 'test' en el nombre). Ver tests/README.md.",
        allow_module_level=True,
    )

from app.core.fechas import hoy_local  # noqa: E402
from app.models.noticia import Noticia  # noqa: E402

from tests.conftest import TestingSessionLocal  # noqa: E402


@pytest.fixture()
def crear(client_editor):
    """Crea noticias por la API y las borra al terminar."""
    creadas = []

    def _crear(**campos):
        r = client_editor.post("/api/noticias/", json={"titulo": "Fijada", "texto": "x", **campos})
        assert r.status_code == 201, r.text
        creadas.append(r.json()["id_noticia"])
        return r.json()

    yield _crear
    for id_noticia in creadas:
        client_editor.delete(f"/api/noticias/{id_noticia}")


def _detalle(client, id_noticia):
    r = client.get(f"/api/noticias/{id_noticia}")
    assert r.status_code == 200, r.text
    return r.json()


def _portada(client, limit=3):
    r = client.get("/api/noticias/", params={"limit": limit})
    assert r.status_code == 200, r.text
    return [n["id_noticia"] for n in r.json()["items"]]


def _cantidad_con_fijada_en():
    session = TestingSessionLocal()
    try:
        return session.query(Noticia).filter(Noticia.fijada_en.isnot(None)).count()
    finally:
        session.close()


def test_fijar_una_vieja_la_pone_primera(client_editor, crear):
    vieja = crear()
    nueva = crear()
    assert _portada(client_editor)[:2] == [nueva["id_noticia"], vieja["id_noticia"]]

    hasta = hoy_local() + timedelta(days=30)
    r = client_editor.put(f"/api/noticias/{vieja['id_noticia']}", json={"fijada": True, "fijada_hasta": hasta.isoformat()})
    assert r.status_code == 200, r.text
    assert r.json()["fijada"] is True
    assert r.json()["fijada_hasta"] == hasta.isoformat()

    # Primera en la portada y en el listado (mismo orden), sin repetirse.
    assert _portada(client_editor)[:2] == [vieja["id_noticia"], nueva["id_noticia"]]
    assert _portada(client_editor, limit=50).count(vieja["id_noticia"]) == 1


def test_una_sola_fijada(client_editor, crear):
    a = crear(fijada=True)
    b = crear(fijada=True)
    assert _detalle(client_editor, a["id_noticia"])["fijada"] is False
    assert _detalle(client_editor, b["id_noticia"])["fijada"] is True
    assert _cantidad_con_fijada_en() == 1
    assert _portada(client_editor)[0] == b["id_noticia"]


def test_sin_vencimiento(client_editor, crear):
    n = crear(fijada=True)
    assert n["fijada"] is True
    assert n["fijada_hasta"] is None


def test_el_ultimo_dia_sigue_fijada_y_despues_vence(client_editor, crear):
    vieja = crear(fijada=True, fijada_hasta=hoy_local().isoformat())
    nueva = crear()
    assert _detalle(client_editor, vieja["id_noticia"])["fijada"] is True
    assert _portada(client_editor)[0] == vieja["id_noticia"]

    # Pasa el día: se simula moviendo el vencimiento a ayer.
    session = TestingSessionLocal()
    session.query(Noticia).filter(Noticia.id_noticia == vieja["id_noticia"]).update(
        {Noticia.fijada_hasta: hoy_local() - timedelta(days=1)}
    )
    session.commit()
    session.close()

    assert _detalle(client_editor, vieja["id_noticia"])["fijada"] is False
    assert _portada(client_editor)[:2] == [nueva["id_noticia"], vieja["id_noticia"]]

    # La vencida no impide fijar otra.
    r = client_editor.put(f"/api/noticias/{nueva['id_noticia']}", json={"fijada": True})
    assert r.status_code == 200, r.text
    assert _cantidad_con_fijada_en() == 1


def test_fecha_pasada_rechazada(client_editor, crear):
    ayer = (hoy_local() - timedelta(days=1)).isoformat()
    r = client_editor.post("/api/noticias/", json={"titulo": "x", "texto": "x", "fijada": True, "fijada_hasta": ayer})
    assert r.status_code == 422, r.text

    n = crear()
    r = client_editor.put(f"/api/noticias/{n['id_noticia']}", json={"fijada": True, "fijada_hasta": ayer})
    assert r.status_code == 422, r.text


def test_desfijar(client_editor, crear):
    n = crear(fijada=True, fijada_hasta=(hoy_local() + timedelta(days=5)).isoformat())
    r = client_editor.put(f"/api/noticias/{n['id_noticia']}", json={"fijada": False})
    assert r.status_code == 200, r.text
    assert r.json()["fijada"] is False
    assert r.json()["fijada_hasta"] is None


def test_editar_otros_campos_no_la_desfija(client_editor, crear):
    hasta = (hoy_local() + timedelta(days=5)).isoformat()
    n = crear(fijada=True, fijada_hasta=hasta)
    r = client_editor.put(f"/api/noticias/{n['id_noticia']}", json={"titulo": "Otro título"})
    assert r.status_code == 200, r.text
    assert r.json()["fijada"] is True
    assert r.json()["fijada_hasta"] == hasta


def test_cambiar_el_vencimiento_conserva_desde_cuando(client_editor, crear):
    n = crear(fijada=True)
    session = TestingSessionLocal()
    desde = session.get(Noticia, n["id_noticia"]).fijada_en
    session.close()

    hasta = (hoy_local() + timedelta(days=10)).isoformat()
    r = client_editor.put(f"/api/noticias/{n['id_noticia']}", json={"fijada": True, "fijada_hasta": hasta})
    assert r.status_code == 200, r.text

    session = TestingSessionLocal()
    assert session.get(Noticia, n["id_noticia"]).fijada_en == desde
    session.close()


def test_destacada(client_editor, crear):
    n = crear(destacada=True)
    assert n["destacada"] is True
    assert crear()["destacada"] is False

    r = client_editor.put(f"/api/noticias/{n['id_noticia']}", json={"destacada": False})
    assert r.status_code == 200, r.text
    assert r.json()["destacada"] is False

    # Un null explícito no rompe ni la cambia.
    r = client_editor.put(f"/api/noticias/{n['id_noticia']}", json={"destacada": None})
    assert r.status_code == 200, r.text
    assert r.json()["destacada"] is False
