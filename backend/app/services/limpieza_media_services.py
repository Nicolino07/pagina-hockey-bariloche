"""
Limpieza nocturna de las fotos de noticias.

Corre antes del backup (``backups/backup_diario.sh``), así lo que se borra acá
desaparece también de Drive esa misma noche.

1. **Fotos abandonadas:** las sueltas (subidas y nunca guardadas en una
   noticia) con más de ``HORAS_ABANDONO`` horas quedan marcadas para borrar.
2. **Marcadas:** se borran sus archivos del disco y después la fila. Una por
   una: si algo se corta a mitad, lo hecho queda hecho y lo demás se retoma
   la noche siguiente.
3. **Conciliación disco ↔ base:**
   - archivos de fotos sin fila en la base → se borran. Pasa si una subida
     guardó los archivos y la base no llegó a confirmar;
   - temporales ``.subiendo-*`` → se borran;
   - fotos vigentes a las que les falta un archivo → se informan: hay que
     restaurarlas del backup;
   - cualquier otro archivo → se informa y no se toca.
   Los archivos de menos de ``MINUTOS_GRACIA`` minutos no se tocan: pueden ser
   de una subida en curso.
4. **Índice** (``indice-fotos.csv``, solo con --aplicar): qué foto es de qué
   noticia y en qué orden, escrito junto a las fotos para que viaje con ellas
   al backup. Es una copia de lo que ya dice la base: sirve si alguna vez se
   pierde el backup de la base (por ejemplo, la passphrase de los dumps) y
   quedan las fotos, que de otro modo serían archivos sin dueño.
5. **Caché de Cloudflare:** si están ``CF_API_TOKEN`` y ``CF_ZONE_ID``, se
   purgan las URLs de lo borrado, con y sin www. Si no, Cloudflare puede
   seguir sirviendo una foto borrada hasta que la descarte (las URLs son UUID,
   nadie las adivina).
"""
import csv
import io
import logging
import os
import tempfile
import re
import time
from dataclasses import dataclass, field

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.fechas import hoy_local
from app.services.media_storage import get_almacenamiento, validar_ruta

logger = logging.getLogger(__name__)

HORAS_ABANDONO = 24
MINUTOS_GRACIA = 60
ARCHIVO_TESTIGO = ".media-raiz"
ARCHIVO_INDICE = "indice-fotos.csv"
_PREFIJO_TEMPORAL = ".subiendo-"
_UUID_EN_RUTA = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})-\d+\.webp$")
# Lote máximo de URLs por pedido de purga que acepta Cloudflare.
_LOTE_PURGA = 30
# Dominio público, el mismo que usa el sitemap.
_SITE_URL = os.getenv("SITE_URL", "https://hockeybariloche.com.ar").rstrip("/")


@dataclass
class ResumenLimpieza:
    abandonadas: int = 0
    fotos_borradas: int = 0
    archivos_borrados: int = 0
    bytes_liberados: int = 0
    huerfanos_borrados: list[str] = field(default_factory=list)
    temporales_borrados: list[str] = field(default_factory=list)
    faltantes: list[str] = field(default_factory=list)
    desconocidos: list[str] = field(default_factory=list)
    urls_borradas: list[str] = field(default_factory=list)
    purga_cloudflare: str = "sin configurar"
    fotos_en_indice: int = 0

    @property
    def hay_problemas(self) -> bool:
        """Lo que requiere que alguien mire: fotos vigentes con archivos faltantes."""
        return bool(self.faltantes)


def _antiguedad_minutos(ruta_absoluta: str) -> float:
    return (time.time() - os.path.getmtime(ruta_absoluta)) / 60


def _marcar_abandonadas(db: Session, aplicar: bool) -> int:
    condicion = (
        "id_noticia IS NULL AND borrado_en IS NULL "
        f"AND creado_en < now() - interval '{HORAS_ABANDONO} hours'"
    )
    if not aplicar:
        return db.execute(text(f"SELECT count(*) FROM media WHERE {condicion}")).scalar_one()
    filas = db.execute(
        text(f"UPDATE media SET borrado_en = now() WHERE {condicion} RETURNING id_media")
    ).all()
    db.commit()
    return len(filas)


def _borrar_marcadas(db: Session, aplicar: bool, resumen: ResumenLimpieza) -> None:
    almacenamiento = get_almacenamiento()
    marcadas = db.execute(
        text("SELECT id_media, bytes_total, variantes FROM media WHERE borrado_en IS NOT NULL ORDER BY borrado_en")
    ).all()
    for id_media, bytes_total, variantes in marcadas:
        resumen.fotos_borradas += 1
        resumen.bytes_liberados += bytes_total
        for variante in variantes:
            resumen.archivos_borrados += 1
            resumen.urls_borradas.append(almacenamiento.obtener_url(variante["ruta"]))
            if aplicar:
                almacenamiento.borrar(variante["ruta"])
        if aplicar:
            # Primero los archivos, después la fila: si se corta en el medio,
            # la fila sigue marcada y la noche siguiente se reintenta.
            db.execute(text("DELETE FROM media WHERE id_media = :id"), {"id": id_media})
            db.commit()


def _conciliar(db: Session, aplicar: bool, resumen: ResumenLimpieza, minutos_gracia: float) -> None:
    carpeta = settings.media_dir
    ids_en_base = {str(fila[0]) for fila in db.execute(text("SELECT id_media FROM media")).all()}

    for raiz, _dirs, archivos in os.walk(carpeta):
        for nombre in archivos:
            absoluta = os.path.join(raiz, nombre)
            relativa = os.path.relpath(absoluta, carpeta)
            if relativa in (ARCHIVO_TESTIGO, ARCHIVO_INDICE):
                continue
            reciente = _antiguedad_minutos(absoluta) < minutos_gracia
            if nombre.startswith(_PREFIJO_TEMPORAL):
                if not reciente:
                    resumen.temporales_borrados.append(relativa)
                    if aplicar:
                        os.remove(absoluta)
                continue
            try:
                validar_ruta(relativa)
            except ValueError:
                resumen.desconocidos.append(relativa)
                continue
            uuid = uuid_de_archivo(nombre)
            if uuid not in ids_en_base and not reciente:
                resumen.huerfanos_borrados.append(relativa)
                if aplicar:
                    os.remove(absoluta)

    vigentes = db.execute(text("SELECT variantes FROM media WHERE borrado_en IS NULL")).all()
    for (variantes,) in vigentes:
        for variante in variantes:
            if not os.path.isfile(os.path.join(carpeta, variante["ruta"])):
                resumen.faltantes.append(variante["ruta"])


def _borrar_carpetas_vacias() -> None:
    """
    Borra las carpetas de año/mes que quedaron vacías después de borrar fotos.

    No son un problema, pero rclone no copia carpetas vacías y la prueba de
    restauración (``diff -r``) las marcaría como diferencia. La del mes en
    curso no se toca: es donde se están escribiendo las fotos que se suben.
    """
    carpeta = settings.media_dir
    mes_en_curso = os.path.join(carpeta, f"{hoy_local():%Y/%m}")
    for raiz, _dirs, _archivos in os.walk(carpeta, topdown=False):
        if raiz == carpeta or mes_en_curso.startswith(raiz.rstrip(os.sep) + os.sep) or raiz == mes_en_curso:
            continue
        try:
            os.rmdir(raiz)  # solo borra si está vacía
        except OSError:
            pass


def escribir_indice(db: Session) -> int:
    """
    Escribe ``indice-fotos.csv`` en la carpeta de fotos: una fila por foto
    vigente de una noticia, con sus archivos. Separado por ``;`` y con BOM para
    que Excel y LibreOffice lo abran bien. Se escribe en un temporal y se
    renombra, así el backup nunca sube uno a medias. Devuelve cuántas fotos tiene.
    """
    filas = db.execute(text("""
        SELECT n.id_noticia, n.titulo, n.creado_en, m.orden, m.id_media, m.variantes
          FROM media m
          JOIN noticias n ON n.id_noticia = m.id_noticia
         WHERE m.borrado_en IS NULL
         ORDER BY n.id_noticia, m.orden
    """)).all()

    buffer = io.StringIO()
    escritor = csv.writer(buffer, delimiter=";", lineterminator="\n")
    escritor.writerow(["id_noticia", "titulo", "publicada", "orden", "id_foto", "archivos"])
    for id_noticia, titulo, creado_en, orden, id_media, variantes in filas:
        archivos = " ".join(v["ruta"] for v in sorted(variantes, key=lambda v: v["ancho"]))
        publicada = creado_en.strftime("%Y-%m-%d") if creado_en else ""
        escritor.writerow([id_noticia, titulo, publicada, orden, id_media, archivos])

    carpeta = settings.media_dir
    fd, temporal = tempfile.mkstemp(dir=carpeta, prefix=".subiendo-indice-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as archivo:
            archivo.write(buffer.getvalue())
        os.chmod(temporal, 0o644)
        os.replace(temporal, os.path.join(carpeta, ARCHIVO_INDICE))
    except BaseException:
        if os.path.exists(temporal):
            os.remove(temporal)
        raise
    return len(filas)


def _purgar_cloudflare(urls: list[str]) -> str:
    """Saca de la caché de Cloudflare las fotos borradas. Devuelve un estado legible."""
    token = os.getenv("CF_API_TOKEN")
    zona = os.getenv("CF_ZONE_ID")
    if not token or not zona:
        return "sin configurar"
    if not urls:
        return "nada que purgar"
    absolutas = [f"{base}{url}" for base in _bases_publicas() for url in urls]
    try:
        with httpx.Client(timeout=20) as cliente:
            for i in range(0, len(absolutas), _LOTE_PURGA):
                respuesta = cliente.post(
                    f"https://api.cloudflare.com/client/v4/zones/{zona}/purge_cache",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"files": absolutas[i:i + _LOTE_PURGA]},
                )
                if respuesta.status_code != 200 or not respuesta.json().get("success"):
                    return f"falló (HTTP {respuesta.status_code})"
    except httpx.HTTPError as error:
        return f"falló ({error.__class__.__name__})"
    return f"{len(absolutas)} URLs purgadas"


def _bases_publicas() -> list[str]:
    """
    El dominio con y sin www: el sitio responde en los dos y Cloudflare guarda
    cada uno por separado en su caché.
    """
    esquema, _, host = _SITE_URL.partition("://")
    sin_www = host.removeprefix("www.")
    return [f"{esquema}://{sin_www}", f"{esquema}://www.{sin_www}"]


def leer_indice() -> dict[str, dict]:
    """
    Lee ``indice-fotos.csv`` de la carpeta de fotos: {id_foto: {id_noticia, titulo, publicada}}.
    Vacío si no está o no se puede leer (es un resguardo, no un requisito).
    """
    ruta = os.path.join(settings.media_dir, ARCHIVO_INDICE)
    try:
        with open(ruta, encoding="utf-8-sig", newline="") as archivo:
            return {
                fila["id_foto"]: {
                    "id_noticia": fila["id_noticia"],
                    "titulo": fila["titulo"],
                    "publicada": fila["publicada"],
                }
                for fila in csv.DictReader(archivo, delimiter=";")
            }
    except (OSError, csv.Error, KeyError):
        return {}


def uuid_de_archivo(relativa: str) -> str:
    """El id de la foto a la que pertenece un archivo (``AAAA/MM/<uuid>-<ancho>.webp``)."""
    return _UUID_EN_RUTA.search(relativa).group(1)


def limpiar(db: Session, aplicar: bool, minutos_gracia: float = MINUTOS_GRACIA) -> ResumenLimpieza:
    """
    Corre la limpieza completa. Sin ``aplicar`` solo informa qué haría.

    ``minutos_gracia``: los archivos más nuevos que esto no se tocan (pueden ser
    de una subida en curso). La revisión posterior a una restauración usa 0,
    solo para informar.
    """
    testigo = os.path.join(settings.media_dir, ARCHIVO_TESTIGO)
    if not os.path.isfile(testigo):
        # Sin el testigo no hay garantía de estar mirando la carpeta de fotos
        # (por ejemplo, el volumen no se montó): mejor no decidir nada.
        raise RuntimeError(
            f"No está {testigo}: la carpeta de fotos no parece montada. "
            f"Si es la correcta, crearlo con: touch {testigo}"
        )
    resumen = ResumenLimpieza()
    # Una sola limpieza a la vez (el lock se suelta al cerrar la sesión).
    db.execute(text("SELECT pg_advisory_lock(410042)"))
    try:
        resumen.abandonadas = _marcar_abandonadas(db, aplicar)
        _borrar_marcadas(db, aplicar, resumen)
        _conciliar(db, aplicar, resumen, minutos_gracia)
        if aplicar:
            _borrar_carpetas_vacias()
            resumen.fotos_en_indice = escribir_indice(db)
        if aplicar:
            resumen.purga_cloudflare = _purgar_cloudflare(resumen.urls_borradas)
    finally:
        db.execute(text("SELECT pg_advisory_unlock(410042)"))
        db.commit()
    return resumen
