"""
Dónde viven los archivos de las fotos.

El resto del sistema solo conoce la interfaz ``AlmacenamientoMedia`` y una
**ruta relativa** por archivo (``2026/12/<uuid>-1600.webp``), que es lo que se
guarda en ``media.variantes``. Mañana se puede agregar una implementación para
S3 o Cloudflare R2 sin tocar la base ni el frontend: las rutas siguen siendo
las mismas y solo cambia ``obtener_url``.

Hoy la única implementación es el disco local: la carpeta ``MEDIA_DIR`` del
contenedor, montada desde ``/srv/media/<pagina>`` del VPS. Nginx la sirve
directo; la API solo escribe y borra.
"""
import os
import re
import tempfile
from functools import lru_cache
from typing import Protocol

from app.core.config import settings

# Única forma de ruta que el sistema escribe. Se valida en cada operación para
# que un valor mal formado (o malicioso) nunca salga de la carpeta de fotos.
_RUTA_VALIDA = re.compile(
    r"^\d{4}/\d{2}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}-\d{1,5}\.webp$"
)


def validar_ruta(ruta: str) -> str:
    """Devuelve la ruta si tiene la forma esperada; si no, corta con ValueError."""
    if not _RUTA_VALIDA.match(ruta):
        raise ValueError(f"Ruta de foto inválida: {ruta!r}")
    return ruta


class AlmacenamientoMedia(Protocol):
    """Operaciones que el sistema necesita sobre los archivos de las fotos."""

    def guardar(self, ruta: str, contenido: bytes) -> None:
        """Guarda el archivo en ``ruta``. Si existe, lo reemplaza."""
        ...

    def obtener_url(self, ruta: str) -> str:
        """URL pública con la que el navegador pide el archivo."""
        ...

    def borrar(self, ruta: str) -> None:
        """Borra el archivo. Si no existe, no hace nada."""
        ...


class AlmacenamientoLocal:
    """Fotos en una carpeta del disco, servidas por nginx."""

    def __init__(self, carpeta: str, url_base: str) -> None:
        self.carpeta = carpeta
        self.url_base = url_base.rstrip("/")

    def _absoluta(self, ruta: str) -> str:
        return os.path.join(self.carpeta, validar_ruta(ruta))

    def guardar(self, ruta: str, contenido: bytes) -> None:
        """
        Escribe primero un temporal en la misma carpeta y después lo renombra.

        El renombre es atómico: nginx (o el backup) nunca ve un archivo a
        medias, ni siquiera si el proceso muere en el medio.
        """
        destino = self._absoluta(ruta)
        carpeta = os.path.dirname(destino)
        os.makedirs(carpeta, exist_ok=True)
        fd, temporal = tempfile.mkstemp(dir=carpeta, prefix=".subiendo-")
        try:
            with os.fdopen(fd, "wb") as archivo:
                archivo.write(contenido)
                archivo.flush()
                os.fsync(archivo.fileno())
            # mkstemp crea con 0600: nginx corre con otro usuario y no podría leerla.
            os.chmod(temporal, 0o644)
            os.replace(temporal, destino)
        except BaseException:
            if os.path.exists(temporal):
                os.remove(temporal)
            raise

    def obtener_url(self, ruta: str) -> str:
        return f"{self.url_base}/{validar_ruta(ruta)}"

    def borrar(self, ruta: str) -> None:
        try:
            os.remove(self._absoluta(ruta))
        except FileNotFoundError:
            pass


@lru_cache
def get_almacenamiento() -> AlmacenamientoMedia:
    """El almacenamiento configurado. Hoy, siempre el disco local."""
    return AlmacenamientoLocal(settings.media_dir, settings.media_url_base)
