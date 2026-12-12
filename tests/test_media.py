"""
Fotos de noticias (migración 0052).

- Procesamiento: valida el contenido real, aplica la orientación EXIF, saca los
  metadatos, convierte a WebP sin agrandar y rechaza lo que no es una foto.
- Subida y cuota: el tope de tamaño, la cuota de la página y la cola.
- Vínculo con la noticia: orden, reemplazo, una foto en una sola noticia, y
  que borrar la noticia (borrado definitivo) marque sus fotos.
- Vista previa de notas externas: sin direcciones internas (SSRF) y con la
  foto de la nota guardada como foto propia.

Escriben en la base: SOLO corren contra una base descartable cuyo nombre
contenga "test" (TEST_DATABASE_URL, ver tests/README.md). Las fotos se
escriben en una carpeta temporal, nunca en la real.
"""
import io
import os
import threading
import uuid
from urllib.parse import urlparse

import pytest

_URL = os.environ.get("TEST_DATABASE_URL", "")
if "test" not in urlparse(_URL).path.lstrip("/"):
    pytest.skip(
        "test_media.py necesita TEST_DATABASE_URL apuntando a una base descartable "
        "(con 'test' en el nombre). Ver tests/README.md.",
        allow_module_level=True,
    )

from PIL import Image  # noqa: E402

from app.core.exceptions import FormatoNoSoportadoError, ImagenInvalidaError  # noqa: E402
from app.services.imagenes_services import procesar_foto  # noqa: E402


# ─── Imágenes de prueba ──────────────────────────────────────────────────────

def _jpeg(ancho=3000, alto=2000, orientacion=None, color=(200, 30, 30)) -> bytes:
    img = Image.new("RGB", (ancho, alto), color)
    exif = Image.Exif()
    exif[0x010F] = "Camara de prueba"  # Make
    if orientacion:
        exif[0x0112] = orientacion
    buffer = io.BytesIO()
    img.save(buffer, "JPEG", exif=exif.tobytes(), quality=90)
    return buffer.getvalue()


def _png(ancho=1000, alto=800, alfa=128) -> bytes:
    img = Image.new("RGBA", (ancho, alto), (0, 120, 200, alfa))
    buffer = io.BytesIO()
    img.save(buffer, "PNG")
    return buffer.getvalue()


def _abrir(contenido: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(contenido))
    img.load()
    return img


# ─── Procesamiento ───────────────────────────────────────────────────────────

def test_genera_tres_versiones_webp_sin_metadatos():
    foto = procesar_foto(_jpeg(3000, 2000))
    assert (foto.ancho, foto.alto) == (3000, 2000)
    assert [v.ancho for v in foto.versiones] == [800, 1600, 2560]
    for version in foto.versiones:
        img = _abrir(version.contenido)
        assert img.format == "WEBP"
        assert img.size == (version.ancho, version.alto)
        assert not img.getexif(), "la versión no debe llevar EXIF"
        assert "icc_profile" not in img.info
    assert foto.bytes_total == sum(len(v.contenido) for v in foto.versiones)


def test_aplica_la_orientacion_exif_antes_de_descartarla():
    # Orientación 6 = la cámara la guardó acostada; hay que girarla 90°.
    foto = procesar_foto(_jpeg(3000, 2000, orientacion=6))
    assert (foto.ancho, foto.alto) == (2000, 3000)
    assert [v.ancho for v in foto.versiones] == [800, 1600, 2000]


def test_no_agranda_fotos_chicas():
    foto = procesar_foto(_jpeg(500, 300))
    assert [(v.ancho, v.alto) for v in foto.versiones] == [(500, 300)]


def test_png_conserva_la_transparencia_solo_si_la_tiene():
    con_alfa = procesar_foto(_png(alfa=128))
    assert _abrir(con_alfa.versiones[0].contenido).mode == "RGBA"
    opaca = procesar_foto(_png(alfa=255))
    assert _abrir(opaca.versiones[0].contenido).mode == "RGB"


def test_acepta_heic():
    pillow_heif = pytest.importorskip("pillow_heif")
    img = Image.new("RGB", (1200, 900), (10, 150, 60))
    buffer = io.BytesIO()
    try:
        img.save(buffer, "HEIF", quality=80)
    except (KeyError, OSError) as error:  # wheel sin codificador HEVC
        pytest.skip(f"no se puede generar HEIC de prueba: {error}")
    foto = procesar_foto(buffer.getvalue())
    assert [v.ancho for v in foto.versiones] == [800, 1200]
    assert pillow_heif  # el import registra el formato


@pytest.mark.parametrize("contenido", [
    b"esto es texto con extension .jpg",
    b"%PDF-1.4 un pdf",
    b"",
])
def test_rechaza_lo_que_no_es_imagen(contenido):
    with pytest.raises(FormatoNoSoportadoError):
        procesar_foto(contenido)


def test_rechaza_formatos_no_aceptados():
    buffer = io.BytesIO()
    Image.new("RGB", (100, 100)).save(buffer, "GIF")
    with pytest.raises(FormatoNoSoportadoError):
        procesar_foto(buffer.getvalue())


def test_rechaza_jpeg_cortado():
    contenido = _jpeg(1200, 800)
    with pytest.raises(ImagenInvalidaError):
        procesar_foto(contenido[: len(contenido) // 2])


def test_rechaza_bomba_de_descompresion():
    # 10.000 x 10.000 en blanco y negro pesa unos KB y ocupa 100 MP al abrirse.
    buffer = io.BytesIO()
    Image.new("1", (10_000, 10_000)).save(buffer, "PNG")
    assert len(buffer.getvalue()) < 1_000_000
    with pytest.raises(ImagenInvalidaError):
        procesar_foto(buffer.getvalue())


# ─── Cliente y usuarios ──────────────────────────────────────────────────────

def _con_ip_de_cliente(app):
    """
    El TestClient informa como IP del cliente el texto "testclient", y la
    auditoría lo guarda en una columna INET: cualquier escritura autenticada
    fallaría al registrarse. Se le pone una IP válida antes de entrar a la app.
    """
    async def asgi(scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            scope = {**scope, "client": ("127.0.0.1", 50000)}
        await app(scope, receive, send)

    return asgi


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from app.main import app

    # Los fixtures de conftest pisan los permisos con usuarios falsos; acá se
    # prueba la autorización real, con tokens de usuarios de la base.
    app.dependency_overrides.clear()
    with TestClient(_con_ip_de_cliente(app)) as c:
        yield c


@pytest.fixture(scope="module")
def auth():
    """
    Un usuario por rol, con el header Authorization listo para usar. Los tokens
    se firman directo (sin pasar por /auth/login, que tiene rate limit): lo que
    se prueba acá es la autorización, no el login.
    """
    from sqlalchemy import text
    from app.auth.security import create_access_token
    from app.database import engine

    sufijo = uuid.uuid4().hex[:8]
    roles = {
        "superusuario": "SUPERUSUARIO",
        "admin": "ADMIN",
        "editor": "EDITOR",
        "lector": "LECTOR",
        "admin_arbitros": "ADMIN_ARBITROS",
    }
    headers = {}
    with engine.begin() as conn:
        for clave, tipo in roles.items():
            id_usuario = conn.execute(
                text(
                    """
                    INSERT INTO usuario (username, email, password_hash, tipo, creado_por)
                    VALUES (:username, :email, 'sin-login', :tipo, 'tests')
                    RETURNING id_usuario
                    """
                ),
                {"username": f"{clave}_{sufijo}", "email": f"{clave}_{sufijo}@example.com", "tipo": tipo},
            ).scalar_one()
            token = create_access_token({"sub": str(id_usuario)})
            headers[clave] = {"Authorization": f"Bearer {token}"}
    return headers


# ─── Endpoints ───────────────────────────────────────────────────────────────

@pytest.fixture
def carpeta_fotos(tmp_path, monkeypatch):
    """Las fotos de los tests van a una carpeta temporal."""
    from app.core.config import settings
    from app.services.media_storage import get_almacenamiento

    monkeypatch.setattr(settings, "media_dir", str(tmp_path))
    get_almacenamiento.cache_clear()
    yield tmp_path
    get_almacenamiento.cache_clear()


def _subir(client, headers, contenido=None, nombre="foto.jpg"):
    contenido = contenido if contenido is not None else _jpeg(1800, 1200)
    return client.post(
        "/api/media",
        files={"archivo": (nombre, contenido, "image/jpeg")},
        headers=headers,
    )


def _estado_media(id_media):
    from sqlalchemy import text
    from app.database import engine

    with engine.connect() as conn:
        return conn.execute(
            text("SELECT id_noticia, orden, borrado_en FROM media WHERE id_media = :id"),
            {"id": id_media},
        ).one()


def test_subida_guarda_las_versiones_en_disco(client, auth, carpeta_fotos):
    r = _subir(client, auth["editor"])
    assert r.status_code == 201, r.text
    foto = r.json()
    assert [v["ancho"] for v in foto["variantes"]] == [800, 1600, 1800]
    assert foto["url"].endswith("-1600.webp")
    for variante in foto["variantes"]:
        assert variante["url"].startswith("/media/")
        assert "ruta" not in variante
        archivo = carpeta_fotos / variante["url"].removeprefix("/media/")
        assert archivo.is_file()
        assert _abrir(archivo.read_bytes()).format == "WEBP"
    # Ni el nombre original ni nada del cliente llega a la ruta.
    assert "foto" not in foto["url"]


@pytest.mark.parametrize("rol", ["editor", "admin", "superusuario"])
def test_pueden_subir_los_que_gestionan_noticias(client, auth, carpeta_fotos, rol):
    assert _subir(client, auth[rol]).status_code == 201
    assert client.get("/api/media/uso", headers=auth[rol]).status_code == 200


@pytest.mark.parametrize("rol", ["lector", "admin_arbitros"])
def test_los_demas_roles_no_pueden(client, auth, carpeta_fotos, rol):
    assert _subir(client, auth[rol]).status_code == 403
    assert client.get("/api/media/uso", headers=auth[rol]).status_code == 403
    r = client.post("/api/noticias/", json={"titulo": "x", "texto": "x"}, headers=auth[rol])
    assert r.status_code == 403
    r = client.post("/api/noticias/preview-url", json={"url": "https://example.com"}, headers=auth[rol])
    assert r.status_code == 403


def test_sin_sesion_no_se_sube(client, carpeta_fotos):
    assert _subir(client, {}).status_code == 401


def test_rechaza_archivo_que_no_es_imagen(client, auth, carpeta_fotos):
    r = _subir(client, auth["editor"], b"<?php echo 'hola'; ?>", nombre="foto.jpg")
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "FORMATO_NO_SOPORTADO"
    assert not any(carpeta_fotos.rglob("*.webp"))


def test_rechaza_archivo_muy_grande(client, auth, carpeta_fotos, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "media_max_subida_bytes", 1000)
    r = _subir(client, auth["editor"])
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "ARCHIVO_MUY_GRANDE"


def test_cuota_de_la_pagina(client, auth, carpeta_fotos, monkeypatch):
    from app.core.config import settings
    from app.services import media_services

    uso = client.get("/api/media/uso", headers=auth["editor"]).json()
    assert uso["limite_bytes"] == settings.media_cuota_bytes
    assert uso["texto"].endswith(f"de {media_services.formatear_bytes(settings.media_cuota_bytes)}")

    # Queda lugar para algo más chico que una foto: se procesa y se rechaza.
    monkeypatch.setattr(settings, "media_cuota_bytes", uso["usado_bytes"] + 1000)
    r = _subir(client, auth["editor"])
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "CUOTA_EXCEDIDA"
    assert "esta foto ocupa" in r.json()["error"]["message"]
    assert not any(carpeta_fotos.rglob("*.webp")), "rechazada: no deben quedar archivos"

    # Ya sin lugar: se rechaza sin procesar, y el panel avisa.
    monkeypatch.setattr(settings, "media_cuota_bytes", max(uso["usado_bytes"], 1))
    assert _subir(client, auth["editor"]).status_code == 409
    assert client.get("/api/media/uso", headers=auth["editor"]).json()["aviso"] is True


def test_cola_ocupada(client, auth, carpeta_fotos, monkeypatch):
    from app.core.config import settings
    from app.services import media_services

    cola = threading.BoundedSemaphore(1)
    cola.acquire()  # otra foto ocupa el único lugar
    monkeypatch.setattr(media_services, "_cola", cola)
    monkeypatch.setattr(settings, "media_espera_cola_segundos", 0.1)
    r = _subir(client, auth["editor"])
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "COLA_OCUPADA"


def test_ciclo_de_las_fotos_en_una_noticia(client, auth, carpeta_fotos):
    h = auth["editor"]
    ids = [_subir(client, h).json()["id_media"] for _ in range(3)]

    r = client.post("/api/noticias/", json={"titulo": "Con fotos", "texto": "x", "fotos": ids[:2]}, headers=h)
    assert r.status_code == 201, r.text
    noticia = r.json()
    id_noticia = noticia["id_noticia"]
    assert [f["id_media"] for f in noticia["fotos"]] == ids[:2]
    assert noticia["imagen_url"] == noticia["fotos"][0]["url"]

    # Lo público trae las fotos con sus versiones.
    publica = client.get(f"/api/noticias/{id_noticia}").json()
    assert [f["id_media"] for f in publica["fotos"]] == ids[:2]

    # Reordenar y cambiar una: la que sale queda marcada para borrar.
    r = client.put(f"/api/noticias/{id_noticia}", json={"fotos": [ids[2], ids[0]]}, headers=h)
    assert r.status_code == 200, r.text
    assert [f["id_media"] for f in r.json()["fotos"]] == [ids[2], ids[0]]
    id_n, orden, borrado = _estado_media(ids[1])
    assert (id_n, orden) == (None, None) and borrado is not None

    # Editar otros campos no toca las fotos.
    r = client.put(f"/api/noticias/{id_noticia}", json={"titulo": "Otro título"}, headers=h)
    assert [f["id_media"] for f in r.json()["fotos"]] == [ids[2], ids[0]]
    assert r.json()["actualizado_en"] is not None

    # Una foto marcada no se puede volver a usar.
    r = client.put(f"/api/noticias/{id_noticia}", json={"fotos": [ids[1]]}, headers=h)
    assert r.status_code == 422

    # Borrar la noticia es definitivo y marca sus fotos.
    assert client.delete(f"/api/noticias/{id_noticia}", headers=h).status_code == 204
    assert client.get(f"/api/noticias/{id_noticia}").status_code == 404
    for id_media in (ids[2], ids[0]):
        id_n, orden, borrado = _estado_media(id_media)
        assert id_n is None and borrado is not None


def test_una_foto_no_pasa_de_una_noticia_a_otra(client, auth, carpeta_fotos):
    h = auth["editor"]
    id_media = _subir(client, h).json()["id_media"]
    r = client.post("/api/noticias/", json={"titulo": "A", "texto": "x", "fotos": [id_media]}, headers=h)
    assert r.status_code == 201
    r = client.post("/api/noticias/", json={"titulo": "B", "texto": "x", "fotos": [id_media]}, headers=h)
    assert r.status_code == 409


def test_maximo_cuatro_fotos_y_sin_repetir(client, auth, carpeta_fotos):
    h = auth["editor"]
    ids = [str(uuid.uuid4()) for _ in range(5)]
    r = client.post("/api/noticias/", json={"titulo": "A", "texto": "x", "fotos": ids}, headers=h)
    assert r.status_code == 422
    id_media = _subir(client, h).json()["id_media"]
    r = client.post("/api/noticias/", json={"titulo": "A", "texto": "x", "fotos": [id_media, id_media]}, headers=h)
    assert r.status_code == 422


def test_descartar_foto_suelta(client, auth, carpeta_fotos):
    h = auth["editor"]
    suelta = _subir(client, h).json()["id_media"]
    assert client.delete(f"/api/media/{suelta}", headers=h).status_code == 204
    assert _estado_media(suelta)[2] is not None
    assert client.delete(f"/api/media/{suelta}", headers=h).status_code == 404

    en_noticia = _subir(client, h).json()["id_media"]
    client.post("/api/noticias/", json={"titulo": "A", "texto": "x", "fotos": [en_noticia]}, headers=h)
    assert client.delete(f"/api/media/{en_noticia}", headers=h).status_code == 409


def test_noticia_vieja_con_foto_enlazada_sigue_funcionando(client, auth, carpeta_fotos):
    """Las noticias de antes tienen la foto enlazada de otro sitio en imagen_url."""
    from sqlalchemy import text
    from app.database import engine

    h = auth["editor"]
    enlace = "https://diario.example/fotos/vieja.jpg"
    with engine.begin() as conn:
        id_noticia = conn.execute(
            text("INSERT INTO noticias (titulo, texto, imagen_url) VALUES ('Vieja', 'x', :u) RETURNING id_noticia"),
            {"u": enlace},
        ).scalar_one()
    noticia = client.get(f"/api/noticias/{id_noticia}").json()
    assert noticia["fotos"] == [] and noticia["imagen_url"] == enlace

    # Editar los textos no la pierde.
    r = client.put(f"/api/noticias/{id_noticia}", json={"titulo": "Vieja editada"}, headers=h)
    assert r.json()["imagen_url"] == enlace

    # Al subirle fotos propias, el enlace se deja de usar.
    id_media = _subir(client, h).json()["id_media"]
    r = client.put(f"/api/noticias/{id_noticia}", json={"fotos": [id_media]}, headers=h)
    assert r.json()["imagen_url"].startswith("/media/")


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,hola", "www.diario.com/nota"])
def test_url_externa_solo_http(client, auth, url):
    r = client.post("/api/noticias/", json={"titulo": "A", "texto": "x", "url_externa": url}, headers=auth["editor"])
    assert r.status_code == 422


def test_url_externa_vacia_es_sin_enlace(client, auth):
    r = client.post("/api/noticias/", json={"titulo": "A", "texto": "x", "url_externa": "  "}, headers=auth["editor"])
    assert r.status_code == 201 and r.json()["url_externa"] is None


# ─── Vista previa de notas externas ──────────────────────────────────────────

@pytest.mark.parametrize("url", [
    "http://127.0.0.1/",
    "http://localhost:8000/api/",
    "http://10.0.0.5/",
    "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/",  # metadatos de nube
    "http://[::1]/",
    "http://[::ffff:127.0.0.1]/",
    "ftp://example.com/archivo",
    "file:///etc/passwd",
    "javascript:alert(1)",
])
def test_no_descarga_direcciones_internas(url):
    from app.utils.descarga_segura import DescargaNoPermitidaError, validar_destino

    with pytest.raises(DescargaNoPermitidaError):
        validar_destino(url)


def test_preview_rechaza_direccion_interna(client, auth):
    # El nombre de otro contenedor de la red de Docker.
    r = client.post("/api/noticias/preview-url", json={"url": "http://hockey_db:5432/"}, headers=auth["editor"])
    assert r.status_code == 422


def _simular_internet(monkeypatch, paginas: dict):
    """Reemplaza la descarga por respuestas fijas: {url: bytes}."""
    from app.routers import noticias as router_noticias
    from app.utils.descarga_segura import Descarga, DescargaNoPermitidaError

    def falso(url, max_bytes):
        if url not in paginas:
            raise DescargaNoPermitidaError("No se pudo acceder al enlace.")
        return Descarga(contenido=paginas[url], tipo="", url_final=url)

    monkeypatch.setattr(router_noticias, "descargar", falso)


def test_preview_descarga_la_foto_de_la_nota(client, auth, carpeta_fotos, monkeypatch):
    html = b"""<html><head>
        <meta property="og:title" content="Gran final de hockey">
        <meta property="og:description" content="Resumen del partido">
        <meta property="og:image" content="/fotos/final.jpg">
    </head></html>"""
    _simular_internet(monkeypatch, {
        "https://diario.example/nota": html,
        "https://diario.example/fotos/final.jpg": _jpeg(2000, 1200),
    })
    r = client.post("/api/noticias/preview-url", json={"url": "https://diario.example/nota"}, headers=auth["editor"])
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["titulo"] == "Gran final de hockey"
    assert datos["descripcion"] == "Resumen del partido"
    assert datos["aviso_foto"] is None
    assert [v["ancho"] for v in datos["foto"]["variantes"]] == [800, 1600, 2000]
    # Queda suelta, lista para guardarse con la noticia.
    assert _estado_media(datos["foto"]["id_media"])[0] is None


def test_preview_sin_foto_avisa_que_hay_que_subirla(client, auth, carpeta_fotos, monkeypatch):
    _simular_internet(monkeypatch, {
        "https://diario.example/sin-foto": b"<html><head><title>Nota</title></head></html>",
    })
    r = client.post("/api/noticias/preview-url", json={"url": "https://diario.example/sin-foto"}, headers=auth["editor"])
    assert r.status_code == 200
    assert r.json()["foto"] is None
    assert "subila a mano" in r.json()["aviso_foto"]


def test_preview_con_foto_que_no_es_imagen(client, auth, carpeta_fotos, monkeypatch):
    _simular_internet(monkeypatch, {
        "https://diario.example/nota": b'<meta property="og:image" content="https://diario.example/x.jpg">',
        "https://diario.example/x.jpg": b"<html>no soy una foto</html>",
    })
    r = client.post("/api/noticias/preview-url", json={"url": "https://diario.example/nota"}, headers=auth["editor"])
    assert r.status_code == 200
    assert r.json()["foto"] is None
    assert "no se pudo usar" in r.json()["aviso_foto"]


# ─── Limpieza nocturna ───────────────────────────────────────────────────────

def _envejecer(ruta, horas):
    import os
    import time

    momento = time.time() - horas * 3600
    os.utime(ruta, (momento, momento))


def _ejecutar_sql(sql, **params):
    from sqlalchemy import text
    from app.database import engine

    with engine.begin() as conn:
        conn.execute(text(sql), params)


def _existe_fila(id_media):
    from sqlalchemy import text
    from app.database import engine

    with engine.connect() as conn:
        return conn.execute(text("SELECT 1 FROM media WHERE id_media = :id"), {"id": id_media}).first() is not None


def _archivos(carpeta, foto):
    return [carpeta / v["url"].removeprefix("/media/") for v in foto["variantes"]]


def test_limpieza_nocturna(client, auth, carpeta_fotos):
    from app.database import SessionLocal
    from app.services.limpieza_media_services import limpiar

    h = auth["editor"]
    (carpeta_fotos / ".media-raiz").touch()

    suelta_nueva = _subir(client, h).json()
    suelta_vieja = _subir(client, h).json()
    en_noticia = _subir(client, h).json()
    quitada = _subir(client, h).json()
    r = client.post("/api/noticias/", json={
        "titulo": "Limpieza", "texto": "x", "fotos": [en_noticia["id_media"], quitada["id_media"]],
    }, headers=h)
    id_noticia = r.json()["id_noticia"]
    client.put(f"/api/noticias/{id_noticia}", json={"fotos": [en_noticia["id_media"]]}, headers=h)
    _ejecutar_sql(
        "UPDATE media SET creado_en = now() - interval '25 hours' WHERE id_media = :id",
        id=suelta_vieja["id_media"],
    )

    carpeta_mes = _archivos(carpeta_fotos, en_noticia)[0].parent
    huerfano_viejo = carpeta_mes / f"{uuid.uuid4()}-800.webp"
    huerfano_nuevo = carpeta_mes / f"{uuid.uuid4()}-800.webp"
    temporal = carpeta_mes / ".subiendo-abc123"
    desconocido = carpeta_fotos / "notas.txt"
    for archivo in (huerfano_viejo, huerfano_nuevo, temporal, desconocido):
        archivo.write_bytes(b"x")
    _envejecer(huerfano_viejo, 2)
    _envejecer(temporal, 2)

    # Simulación: informa, no toca nada.
    db = SessionLocal()
    try:
        simulado = limpiar(db, aplicar=False)
    finally:
        db.close()
    assert simulado.abandonadas >= 1
    assert all(a.exists() for a in _archivos(carpeta_fotos, quitada))
    assert huerfano_viejo.exists() and temporal.exists()

    db = SessionLocal()
    try:
        resumen = limpiar(db, aplicar=True)
    finally:
        db.close()

    # La quitada de la noticia y la suelta vieja: sin archivos y sin fila.
    for foto in (quitada, suelta_vieja):
        assert not any(a.exists() for a in _archivos(carpeta_fotos, foto))
        assert not _existe_fila(foto["id_media"])
    # Las vigentes quedan intactas.
    for foto in (suelta_nueva, en_noticia):
        assert all(a.exists() for a in _archivos(carpeta_fotos, foto))
        assert _existe_fila(foto["id_media"])
    # Huérfanos y temporales viejos se borran; lo reciente y lo ajeno, no.
    assert not huerfano_viejo.exists() and not temporal.exists()
    assert huerfano_nuevo.exists() and desconocido.exists()
    assert "notas.txt" in resumen.desconocidos
    assert any(u.endswith(_archivos(carpeta_fotos, quitada)[0].name) for u in resumen.urls_borradas)
    assert resumen.purga_cloudflare == "sin configurar"

    # El índice dice qué foto es de qué noticia, en orden, con sus archivos.
    indice = (carpeta_fotos / "indice-fotos.csv").read_text(encoding="utf-8-sig").splitlines()
    assert indice[0] == "id_noticia;titulo;publicada;orden;id_foto;archivos"
    fila = next(linea for linea in indice if en_noticia["id_media"] in linea).split(";")
    assert fila[:2] == [str(id_noticia), "Limpieza"] and fila[3] == "1"
    assert fila[5].split() == [v["url"].removeprefix("/media/") for v in en_noticia["variantes"]]
    assert not any(quitada["id_media"] in linea for linea in indice), "lo borrado no va al índice"
    assert not any(suelta_nueva["id_media"] in linea for linea in indice), "lo suelto no va al índice"
    assert "indice-fotos.csv" not in resumen.desconocidos

    # Una foto vigente sin su archivo es un problema a restaurar.
    faltante = _archivos(carpeta_fotos, en_noticia)[1]
    faltante.unlink()
    db = SessionLocal()
    try:
        resumen = limpiar(db, aplicar=False)
    finally:
        db.close()
    assert resumen.hay_problemas
    assert str(faltante.relative_to(carpeta_fotos)) in resumen.faltantes


def test_limpieza_no_corre_sin_testigo(carpeta_fotos):
    from app.database import SessionLocal
    from app.services.limpieza_media_services import limpiar

    db = SessionLocal()
    try:
        with pytest.raises(RuntimeError, match="no parece montada"):
            limpiar(db, aplicar=True)
    finally:
        db.close()


def test_limpieza_borra_carpetas_vacias_menos_la_del_mes(carpeta_fotos):
    from app.core.fechas import hoy_local
    from app.database import SessionLocal
    from app.services.limpieza_media_services import limpiar

    (carpeta_fotos / ".media-raiz").touch()
    vieja = carpeta_fotos / "2020" / "01"
    vieja.mkdir(parents=True)
    actual = carpeta_fotos / f"{hoy_local():%Y}" / f"{hoy_local():%m}"
    actual.mkdir(parents=True, exist_ok=True)

    db = SessionLocal()
    try:
        limpiar(db, aplicar=True)
    finally:
        db.close()
    assert not (carpeta_fotos / "2020").exists()
    assert actual.is_dir()
    assert (carpeta_fotos / ".media-raiz").exists()


def test_purga_de_cloudflare_con_y_sin_www(monkeypatch):
    from app.services import limpieza_media_services as limpieza

    monkeypatch.setattr(limpieza, "_SITE_URL", "https://hockeybariloche.com.ar")
    assert limpieza._bases_publicas() == ["https://hockeybariloche.com.ar", "https://www.hockeybariloche.com.ar"]
    monkeypatch.setattr(limpieza, "_SITE_URL", "https://www.hockeybariloche.com.ar")
    assert limpieza._bases_publicas() == ["https://hockeybariloche.com.ar", "https://www.hockeybariloche.com.ar"]
