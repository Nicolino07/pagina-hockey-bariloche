"""Schemas de las fotos de noticias."""
import uuid
from typing import Any, List

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.media_storage import get_almacenamiento

# Versión que se usa como `url` por defecto: alcanza para el detalle de la nota
# y para compartir en redes, sin mandar la de 2560 a quien no la necesita.
ANCHO_POR_DEFECTO = 1600


class VarianteOut(BaseModel):
    """Una versión WebP de la foto, para armar el `srcset`."""
    ancho: int
    alto: int
    url: str
    # La ruta interna no se publica: la URL es lo único que necesita el navegador.
    ruta: str = Field(exclude=True)

    @model_validator(mode="before")
    @classmethod
    def _armar_url(cls, datos: Any) -> Any:
        if isinstance(datos, dict) and "url" not in datos and "ruta" in datos:
            datos = {**datos, "url": get_almacenamiento().obtener_url(datos["ruta"])}
        return datos


class FotoOut(BaseModel):
    """Una foto subida, con sus versiones de menor a mayor."""
    model_config = ConfigDict(from_attributes=True)

    id_media: uuid.UUID
    ancho: int
    alto: int
    variantes: List[VarianteOut]
    url: str = ""

    @model_validator(mode="after")
    def _url_por_defecto(self) -> "FotoOut":
        self.variantes = sorted(self.variantes, key=lambda v: v.ancho)
        hasta_1600 = [v for v in self.variantes if v.ancho <= ANCHO_POR_DEFECTO]
        self.url = (hasta_1600[-1] if hasta_1600 else self.variantes[0]).url
        return self


class UsoMediaOut(BaseModel):
    """Uso de la cuota de fotos de esta página."""
    usado_bytes: int
    limite_bytes: int
    porcentaje: float
    # True desde el 80 %: el panel muestra el aviso.
    aviso: bool
    # Listo para mostrar: "1,2 GB de 5 GB".
    texto: str
