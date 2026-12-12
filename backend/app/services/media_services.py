"""
Fotos de noticias: subida, cuota y vínculo con la noticia.

Ciclo de vida de una foto (ver migración 0052):

1. El editor la sube: se procesa, se guardan sus versiones y queda **suelta**
   (sin noticia).
2. Al guardar la noticia, sus fotos se **vinculan** en el orden elegido.
3. Si se quita de la noticia, se descarta antes de guardar, o se borra la
   noticia (eso lo hace un trigger), queda **marcada para borrar**: deja de
   mostrarse y de contar para la cuota en ese momento.
4. La limpieza nocturna borra los archivos de las marcadas, y de las sueltas
   con más de 24 h, y después la fila.

La cuota es por página porque cada página tiene su base: lo usado es la suma de
``bytes_total`` de las fotos no marcadas de esta base.
"""
import threading
import uuid
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import (
    ArchivoMuyGrandeError,
    ColaOcupadaError,
    ConflictError,
    CuotaExcedidaError,
    NotFoundError,
    ValidationError,
)
from app.core.fechas import hoy_local
from app.models.media import Media
from app.models.usuario import Usuario
from app.services.imagenes_services import procesar_foto
from app.services.media_storage import get_almacenamiento

MAX_FOTOS_POR_NOTICIA = 4

# Porcentaje de uso desde el que el panel avisa.
UMBRAL_AVISO = 80

# Cola de procesamiento: cuántas fotos se procesan a la vez en este proceso.
# Las demás esperan su turno hasta `media_espera_cola_segundos`.
_cola = threading.BoundedSemaphore(settings.media_concurrencia)

# Clave del lock de Postgres que serializa el control de cuota: dos subidas
# simultáneas no pueden pasar las dos con el último espacio libre.
_LOCK_CUOTA = 410041


def formatear_bytes(cantidad: int) -> str:
    """Tamaño legible en castellano: '1,2 GB', '850 MB', '95 KB'."""
    valor = float(cantidad)
    for unidad in ("B", "KB", "MB", "GB"):
        if valor < 1024 or unidad == "GB":
            break
        valor /= 1024
    if unidad == "B":
        return f"{int(valor)} B"
    texto = f"{valor:.1f}".rstrip("0").rstrip(".")
    return f"{texto.replace('.', ',')} {unidad}"


def bytes_usados(db: Session) -> int:
    """Lo que ocupan las fotos vigentes de esta página."""
    return int(
        db.execute(
            select(func.coalesce(func.sum(Media.bytes_total), 0)).where(Media.borrado_en.is_(None))
        ).scalar_one()
    )


def uso(db: Session) -> dict:
    """Uso de la cuota para el indicador del panel."""
    usado = bytes_usados(db)
    limite = settings.media_cuota_bytes
    porcentaje = round(usado * 100 / limite, 1) if limite else 100.0
    return {
        "usado_bytes": usado,
        "limite_bytes": limite,
        "porcentaje": porcentaje,
        "aviso": porcentaje >= UMBRAL_AVISO,
        "texto": f"{formatear_bytes(usado)} de {formatear_bytes(limite)}",
    }


def _mensaje_sin_espacio(usado: int, necesario: Optional[int] = None) -> str:
    limite = settings.media_cuota_bytes
    base = f"No queda espacio para fotos: la página usa {formatear_bytes(usado)} de {formatear_bytes(limite)}"
    if necesario is not None:
        base += f" y esta foto ocupa {formatear_bytes(necesario)}"
    return base + ". Borrá noticias viejas o pedí que amplíen el límite."


def subir_foto(db: Session, contenido: bytes, usuario: Usuario) -> Media:
    """
    Procesa la foto, controla la cuota y la guarda suelta (sin noticia).

    El control de cuota se hace dos veces: uno rápido antes de procesar (para
    no gastar CPU si ya no hay lugar) y el definitivo con el tamaño real de las
    versiones, bajo un lock de Postgres.
    """
    if len(contenido) > settings.media_max_subida_bytes:
        raise ArchivoMuyGrandeError(
            f"La foto pesa más de {formatear_bytes(settings.media_max_subida_bytes)}."
        )
    if not contenido:
        raise ValidationError("El archivo está vacío.")

    usado = bytes_usados(db)
    if usado >= settings.media_cuota_bytes:
        raise CuotaExcedidaError(_mensaje_sin_espacio(usado))

    if not _cola.acquire(timeout=settings.media_espera_cola_segundos):
        raise ColaOcupadaError()
    try:
        foto = procesar_foto(contenido)
    finally:
        _cola.release()

    db.execute(select(func.pg_advisory_xact_lock(_LOCK_CUOTA)))
    usado = bytes_usados(db)
    if usado + foto.bytes_total > settings.media_cuota_bytes:
        raise CuotaExcedidaError(_mensaje_sin_espacio(usado, foto.bytes_total))

    id_media = uuid.uuid4()
    prefijo = f"{hoy_local():%Y/%m}/{id_media}"
    almacenamiento = get_almacenamiento()
    guardadas: list[str] = []
    try:
        variantes = []
        for version in foto.versiones:
            ruta = f"{prefijo}-{version.ancho}.webp"
            almacenamiento.guardar(ruta, version.contenido)
            guardadas.append(ruta)
            variantes.append({
                "ancho": version.ancho,
                "alto": version.alto,
                "bytes": len(version.contenido),
                "ruta": ruta,
            })
        media = Media(
            id_media=id_media,
            ancho=foto.ancho,
            alto=foto.alto,
            bytes_total=foto.bytes_total,
            variantes=variantes,
            creado_por=usuario.id_usuario,
        )
        db.add(media)
        db.flush()
    except BaseException:
        # Si la fila no llega a la base, los archivos no deben quedar.
        for ruta in guardadas:
            almacenamiento.borrar(ruta)
        raise
    return media


def _marcar_borrada(media: Media) -> None:
    media.borrado_en = func.now()
    media.id_noticia = None
    media.orden = None


def descartar_foto(db: Session, id_media: uuid.UUID) -> None:
    """
    Descarta una foto suelta (subida pero todavía no guardada en una noticia).

    Una foto que ya está en una noticia se quita editando la noticia: así no
    queda una noticia publicada con un hueco sin que nadie la haya guardado.
    """
    media = db.get(Media, id_media, with_for_update=True)
    if media is None or media.borrado_en is not None:
        raise NotFoundError("Foto no encontrada.")
    if media.id_noticia is not None:
        raise ConflictError("La foto está en una noticia: sacala desde la noticia y guardá.")
    _marcar_borrada(media)
    db.flush()


def vincular_fotos(db: Session, id_noticia: int, ids: Iterable[uuid.UUID]) -> None:
    """
    Deja a la noticia exactamente con estas fotos, en este orden.

    Las que tenía y no vienen quedan marcadas para borrar. Las que vienen
    tienen que estar sueltas o ser ya de esta noticia: una foto nunca pasa de
    una noticia a otra.
    """
    ids = list(ids)
    if len(ids) > MAX_FOTOS_POR_NOTICIA:
        raise ValidationError(f"Se admiten hasta {MAX_FOTOS_POR_NOTICIA} fotos por noticia.")
    if len(set(ids)) != len(ids):
        raise ValidationError("La misma foto figura dos veces.")

    actuales = db.execute(
        select(Media).where(Media.id_noticia == id_noticia).with_for_update()
    ).scalars().all()
    pedidas = {
        m.id_media: m
        for m in db.execute(
            select(Media).where(Media.id_media.in_(ids)).with_for_update()
        ).scalars().all()
    } if ids else {}

    for id_media in ids:
        media = pedidas.get(id_media)
        if media is None or media.borrado_en is not None:
            raise ValidationError("Una de las fotos ya no existe. Volvé a subirla.")
        if media.id_noticia not in (None, id_noticia):
            raise ConflictError("Una de las fotos pertenece a otra noticia.")

    for media in actuales:
        if media.id_media not in pedidas:
            _marcar_borrada(media)
    for orden, id_media in enumerate(ids, start=1):
        pedidas[id_media].id_noticia = id_noticia
        pedidas[id_media].orden = orden
    db.flush()
