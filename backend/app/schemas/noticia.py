import uuid
from datetime import date, datetime
from typing import List, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.media import FotoOut
from app.services.media_services import MAX_FOTOS_POR_NOTICIA


def _validar_url_externa(valor: Optional[str]) -> Optional[str]:
    """
    Solo admite enlaces http(s) a un sitio.

    El sitio público abre esta URL (`window.open`, un `href`): un
    `javascript:` o `data:` se ejecutaría en el navegador de quien abre la
    noticia, con su sesión. Vacío equivale a no tener enlace.
    """
    if valor is None:
        return None
    valor = valor.strip()
    if not valor:
        return None
    partes = urlparse(valor)
    if partes.scheme.lower() not in ("http", "https") or not partes.netloc:
        raise ValueError("El enlace externo tiene que empezar con http:// o https://.")
    return valor


# Esquema base con los campos comunes
class NoticiaBase(BaseModel):
    titulo: str
    # Enlace a una foto de otro sitio: solo lo tienen las noticias de antes de
    # las fotos subidas. Al salir, es la URL de la foto principal (ver NoticiaOut).
    imagen_url: Optional[str] = None
    epigrafe: Optional[str] = None
    texto: str
    url_externa: Optional[str] = None


# Lo que recibimos del panel al crear
class NoticiaCreate(BaseModel):
    titulo: str
    epigrafe: Optional[str] = None
    texto: str
    url_externa: Optional[str] = None
    creado_por: Optional[str] = None
    # Ids de las fotos subidas con POST /media, en orden (la primera es la principal).
    fotos: Optional[List[uuid.UUID]] = Field(default=None, max_length=MAX_FOTOS_POR_NOTICIA)
    # Tarjeta de 2 columnas en el listado público.
    destacada: bool = False
    # Primera en la portada y el listado; desfija la que estuviera fijada.
    fijada: bool = False
    # Último día que queda fijada (hora de Argentina); None = sin vencimiento.
    # Solo cuenta con `fijada`.
    fijada_hasta: Optional[date] = None

    _url_externa = field_validator("url_externa")(_validar_url_externa)


# Lo que recibimos al actualizar
class NoticiaUpdate(BaseModel):
    titulo: Optional[str] = None
    epigrafe: Optional[str] = None
    texto: Optional[str] = None
    url_externa: Optional[str] = None
    actualizado_por: Optional[str] = None
    # Si viene, la noticia queda exactamente con estas fotos y en este orden: las
    # que tenía y no vienen se borran. Si no viene, las fotos no se tocan.
    fotos: Optional[List[uuid.UUID]] = Field(default=None, max_length=MAX_FOTOS_POR_NOTICIA)
    destacada: Optional[bool] = None
    # Si viene: True la fija (hasta `fijada_hasta`; None = sin vencimiento) y
    # desfija la que estuviera fijada; False la desfija. Si no viene, no cambia.
    fijada: Optional[bool] = None
    fijada_hasta: Optional[date] = None

    _url_externa = field_validator("url_externa")(_validar_url_externa)


class PreviewUrlOut(BaseModel):
    """Lo que se pudo leer de una nota de otro sitio."""
    titulo: Optional[str] = None
    descripcion: Optional[str] = None
    # La foto de la nota, ya descargada y guardada como foto suelta.
    foto: Optional[FotoOut] = None
    # Por qué no hay foto (la nota no trae, no se pudo descargar, sin espacio...).
    aviso_foto: Optional[str] = None


# Lo que devolvemos a la web (Home / Detalle)
class NoticiaOut(NoticiaBase):
    model_config = ConfigDict(from_attributes=True)

    id_noticia: int
    creado_en: datetime
    actualizado_en: Optional[datetime] = None
    creado_por: Optional[str] = None
    # Fotos subidas, en orden, con sus versiones para armar el `srcset`.
    fotos: List[FotoOut] = []
    destacada: bool = False
    # Si hoy está fijada (se fijó y no venció). Una vencida sale como no fijada.
    fijada: bool = False
    # Último día que queda fijada; None = sin vencimiento. Solo vale con `fijada`.
    fijada_hasta: Optional[date] = None

    @model_validator(mode="after")
    def _foto_principal(self) -> "NoticiaOut":
        """
        `imagen_url` sale como la foto principal: la primera subida o, en las
        noticias viejas que todavía no tienen fotos, el enlace de antes. Así lo
        que solo necesita una imagen (miniaturas, og:image) la lee de un lugar.
        """
        if self.fotos:
            self.imagen_url = self.fotos[0].url
        return self


class NoticiasPagina(BaseModel):
    """Una página del listado de noticias (GET /noticias/)."""
    items: List[NoticiaOut]
    # Si quedan noticias más viejas para pedir con el siguiente `offset`.
    hay_mas: bool
