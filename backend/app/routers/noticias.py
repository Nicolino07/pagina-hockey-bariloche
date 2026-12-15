"""
Rutas para la gestión de noticias del sitio.
- Lectura: acceso público.
- Creación, edición, vista previa de notas externas y eliminación: roles que
  gestionan noticias (EDITOR, ADMIN, SUPERUSUARIO; ver `require_noticias`).
- Eliminación: definitiva, con sus fotos.
- Las fotos se suben aparte (routers/media.py) y se pasan por id.
"""
from typing import Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import (
    AppError,
    FormatoNoSoportadoError,
    ImagenInvalidaError,
    ValidationError,
)
from app.database import get_db
from app.dependencies.permissions import require_noticias
from app.models.usuario import Usuario
from app.schemas.media import FotoOut
from app.schemas.noticia import (
    NoticiaCreate,
    NoticiaOut,
    NoticiasPagina,
    NoticiaUpdate,
    PreviewUrlOut,
)
from app.services import media_services, noticias_services
from app.utils.descarga_segura import DescargaNoPermitidaError, descargar

router = APIRouter(prefix="/noticias", tags=["Noticias"])

# --- RUTAS PÚBLICAS ---

# Tope de noticias por pedido: cada una viaja con su texto completo y sus fotos.
MAX_NOTICIAS_POR_PAGINA = 50


@router.get("/", response_model=NoticiasPagina)
def obtener_noticias_publicas(
    limit: int = Query(12, ge=1, le=MAX_NOTICIAS_POR_PAGINA),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> NoticiasPagina:
    """
    Una página del listado, de la más nueva a la más vieja.

    El home pide solo las que muestra; el listado público y el panel piden de
    a tandas con `offset` mientras `hay_mas` sea verdadero.
    """
    noticias, hay_mas = noticias_services.listar_noticias_publicas(db, limit, offset)
    return NoticiasPagina(items=[NoticiaOut.model_validate(n) for n in noticias], hay_mas=hay_mas)


@router.get("/{id_noticia}", response_model=NoticiaOut)
def obtener_detalle_noticia(id_noticia: int, db: Session = Depends(get_db)):
    """Obtiene una noticia específica por su ID."""
    return noticias_services.obtener_noticia(db, id_noticia)


# --- VISTA PREVIA DE UNA NOTA EXTERNA ---

class PreviewUrlRequest(BaseModel):
    url: str


# Tope para la página HTML de la nota (las imágenes tienen el suyo).
MAX_BYTES_PAGINA = 5 * 1024 * 1024


def _imagen_de_la_pagina(soup: BeautifulSoup, url_pagina: str) -> Optional[str]:
    """La foto de la nota: la de Open Graph o, si no hay, la primera imagen grande."""
    for propiedad in ("og:image:secure_url", "og:image", "twitter:image"):
        etiqueta = soup.find("meta", property=propiedad) or soup.find("meta", attrs={"name": propiedad})
        if etiqueta and etiqueta.get("content"):
            return urljoin(url_pagina, str(etiqueta["content"]).strip())
    for img in soup.find_all("img", src=True):
        src = str(img["src"])
        if any(ext in src.lower() for ext in (".jpg", ".jpeg", ".png", ".webp")):
            return urljoin(url_pagina, src)
    return None


# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.post("/preview-url", response_model=PreviewUrlOut)
def preview_url_externa(
    body: PreviewUrlRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_noticias),
):
    """
    Lee la nota de otro sitio (título, descripción y foto) para compartirla.

    La URL la elige el usuario, así que se descarga con `descarga_segura`
    (solo sitios públicos, también en cada redirección, con timeout y tope).

    Si la nota trae foto, se descarga y se guarda como una foto subida más
    (mismo procesamiento y misma cuota), en vez de enlazar la del otro sitio:
    los diarios las cambian o bloquean, y las de Instagram y Facebook vencen.
    Si no trae foto, o no se puede usar, `aviso_foto` explica por qué y el
    editor la sube a mano.
    """
    try:
        pagina = descargar(body.url.strip(), MAX_BYTES_PAGINA)
    except DescargaNoPermitidaError as error:
        raise ValidationError(str(error))

    soup = BeautifulSoup(pagina.contenido, "html.parser")

    def meta(propiedad: str) -> Optional[str]:
        etiqueta = soup.find("meta", property=propiedad) or soup.find("meta", attrs={"name": propiedad})
        if etiqueta and etiqueta.get("content"):
            return str(etiqueta["content"]).strip()
        return None

    titulo = meta("og:title") or (soup.title.string.strip() if soup.title and soup.title.string else None)
    descripcion = meta("og:description") or meta("description")

    foto = None
    aviso_foto = None
    url_imagen = _imagen_de_la_pagina(soup, pagina.url_final)
    if not url_imagen:
        aviso_foto = "La nota no trae foto: subila a mano."
    else:
        try:
            imagen = descargar(url_imagen, settings.media_max_subida_bytes)
            foto = FotoOut.model_validate(media_services.subir_foto(db, imagen.contenido, current_user))
        except DescargaNoPermitidaError:
            aviso_foto = "No se pudo descargar la foto de la nota: subila a mano."
        except (FormatoNoSoportadoError, ImagenInvalidaError):
            aviso_foto = "La foto de la nota no se pudo usar: subila a mano."
        except AppError as error:
            # Sin espacio, cola ocupada: el motivo tal cual.
            aviso_foto = error.message

    return PreviewUrlOut(titulo=titulo, descripcion=descripcion, foto=foto, aviso_foto=aviso_foto)


# --- RUTAS ADMINISTRATIVAS ---

# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.post("/", response_model=NoticiaOut, status_code=status.HTTP_201_CREATED)
def crear_nueva_noticia(
    noticia: NoticiaCreate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_noticias),
):
    """Crea una noticia desde el panel, con sus fotos ya subidas."""
    return noticias_services.crear_noticia(db, noticia)


# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.put("/{id_noticia}", response_model=NoticiaOut)
def actualizar_una_noticia(
    id_noticia: int,
    noticia_update: NoticiaUpdate,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_noticias),
):
    """Actualiza una noticia existente (textos y, si vienen, sus fotos)."""
    return noticias_services.actualizar_noticia(db, id_noticia, noticia_update)


# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.delete("/{id_noticia}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_noticia(
    id_noticia: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_noticias),
):
    """
    Elimina la noticia en forma definitiva. Sus fotos quedan marcadas para
    borrar (trigger trg_noticia_marca_media) y la limpieza nocturna borra los
    archivos.
    """
    noticias_services.eliminar_noticia(db, id_noticia)
    return None
