"""
Fotos de noticias.

- ``POST /media``: sube una foto (multipart, campo ``archivo``). Queda suelta
  hasta que se guarda la noticia que la usa.
- ``GET /media/uso``: cuánto de la cuota de la página está usado.
- ``DELETE /media/{id}``: descarta una foto suelta (el editor la sacó del
  formulario antes de guardar).

Los archivos los sirve nginx directo desde la carpeta de fotos, no esta API.
Permisos: los mismos que para gestionar noticias.
"""
import uuid

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.dependencies.permissions import require_noticias
from app.models.usuario import Usuario
from app.schemas.media import FotoOut, UsoMediaOut
from app.services import media_services

router = APIRouter(prefix="/media", tags=["Fotos de noticias"])


# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.post("", response_model=FotoOut, status_code=status.HTTP_201_CREATED)
def subir_foto(
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_noticias),
):
    """
    Sube una foto y devuelve sus versiones ya optimizadas.

    Es síncrono a propósito: el editor recibe la foto lista (o el motivo del
    rechazo) en la misma respuesta. El procesamiento pasa por una cola, así que
    varias subidas a la vez esperan su turno en vez de competir por la CPU.
    """
    # Un byte de más alcanza para saber que se pasó del límite sin leer todo.
    contenido = archivo.file.read(settings.media_max_subida_bytes + 1)
    return media_services.subir_foto(db, contenido, current_user)


# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.get("/uso", response_model=UsoMediaOut)
def uso_de_la_cuota(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_noticias),
):
    """Espacio usado por las fotos de esta página, para el indicador del panel."""
    return media_services.uso(db)


# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.delete("/{id_media}", status_code=status.HTTP_204_NO_CONTENT)
def descartar_foto(
    id_media: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_noticias),
):
    """Descarta una foto que todavía no está en ninguna noticia."""
    media_services.descartar_foto(db, id_media)
