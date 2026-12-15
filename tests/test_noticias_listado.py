"""
Listado público de noticias (GET /api/noticias/): paginado con `limit` y
`offset`, primero la fijada y después de la más nueva a la más vieja, con
`hay_mas` para saber si quedan. Fijar y destacar: test_noticias_fijada.py.

Crea noticias propias y las borra al terminar. Recorre el listado entero, así
que también vale con las noticias que ya haya en la base.
"""
from datetime import datetime

import pytest

from app.models.noticia import Noticia

from tests.conftest import TestingSessionLocal

CANTIDAD = 7


@pytest.fixture()
def noticias_creadas():
    """Siete noticias nuevas, cada una en su propia transacción (creado_en distinto)."""
    session = TestingSessionLocal()
    ids = []
    try:
        for i in range(CANTIDAD):
            noticia = Noticia(titulo=f"Listado {i}", texto="x")
            session.add(noticia)
            session.commit()
            ids.append(noticia.id_noticia)
        yield ids
    finally:
        session.rollback()
        session.query(Noticia).filter(Noticia.id_noticia.in_(ids)).delete(synchronize_session=False)
        session.commit()
        session.close()


def _recorrer(client, limit):
    """Todas las noticias, pidiendo de a `limit` como el sitio."""
    todas, offset = [], 0
    while True:
        r = client.get("/api/noticias/", params={"limit": limit, "offset": offset})
        assert r.status_code == 200, r.text
        pagina = r.json()
        assert len(pagina["items"]) <= limit
        todas.extend(pagina["items"])
        if not pagina["hay_mas"]:
            return todas
        assert len(pagina["items"]) == limit, "con hay_mas la página tiene que venir llena"
        offset += limit


def test_paginar_trae_todas_sin_repetir_y_en_orden(client_publico, noticias_creadas):
    todas = _recorrer(client_publico, limit=3)
    ids = [n["id_noticia"] for n in todas]

    assert len(ids) == len(set(ids)), "una noticia aparece en dos páginas"
    assert set(noticias_creadas) <= set(ids), "falta alguna noticia"

    claves = [(n["fijada"], datetime.fromisoformat(n["creado_en"]), n["id_noticia"]) for n in todas]
    assert claves == sorted(claves, reverse=True), "no van la fijada y después de la más nueva a la más vieja"

    # Las recién creadas son las más nuevas: abren el listado (después de la
    # fijada, si hay), la última primero.
    sin_fijada = [n["id_noticia"] for n in todas if not n["fijada"]]
    assert sin_fijada[:CANTIDAD] == list(reversed(noticias_creadas))


def test_el_home_recibe_solo_las_que_pide(client_publico, noticias_creadas):
    r = client_publico.get("/api/noticias/", params={"limit": 3})
    assert r.status_code == 200, r.text
    pagina = r.json()
    assert len(pagina["items"]) == 3
    sin_fijada = [n["id_noticia"] for n in pagina["items"] if not n["fijada"]]
    assert sin_fijada == list(reversed(noticias_creadas))[:len(sin_fijada)]
    assert pagina["hay_mas"] is True


def test_ultima_pagina_sin_hay_mas(client_publico, noticias_creadas):
    total = len(_recorrer(client_publico, limit=50))
    r = client_publico.get("/api/noticias/", params={"limit": 50, "offset": total - 1})
    assert r.status_code == 200, r.text
    assert len(r.json()["items"]) == 1
    assert r.json()["hay_mas"] is False

    r = client_publico.get("/api/noticias/", params={"offset": total})
    assert r.json() == {"items": [], "hay_mas": False}


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 51}, {"limit": 1000000}, {"offset": -1}])
def test_limit_y_offset_fuera_de_rango(client_publico, params):
    assert client_publico.get("/api/noticias/", params=params).status_code == 422
