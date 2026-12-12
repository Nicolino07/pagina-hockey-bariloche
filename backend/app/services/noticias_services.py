"""
Servicios de noticias.

Sin borrado lógico: una noticia mal cargada se borra en forma definitiva, con
sus fotos. Las fotos (tabla `media`) son la única tabla que la referencia, y el
trigger `trg_noticia_marca_media` las marca para borrar al borrar la noticia
(migración 0052).
"""
from datetime import datetime
from typing import List
import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.noticia import Noticia
from app.schemas.noticia import NoticiaCreate, NoticiaUpdate
from app.services import media_services


def listar_noticias_publicas(db: Session, limit: int = 5) -> List[Noticia]:
    """Las últimas `limit` noticias, de la más nueva a la más vieja."""
    return (
        db.query(Noticia)
        .order_by(Noticia.creado_en.desc(), Noticia.id_noticia.desc())
        .limit(limit)
        .all()
    )


def obtener_noticia(db: Session, id_noticia: int) -> Noticia:
    """La noticia, o NotFoundError si no existe."""
    noticia = db.get(Noticia, id_noticia)
    if not noticia:
        raise NotFoundError("Noticia no encontrada")
    return noticia


def _asignar_fotos(db: Session, noticia: Noticia, fotos: List[uuid.UUID]) -> None:
    """
    Deja la noticia con estas fotos subidas. Con fotos propias, el enlace viejo
    a la foto de otro sitio (si lo tenía) ya no se usa y se limpia.
    """
    media_services.vincular_fotos(db, noticia.id_noticia, fotos)
    if fotos:
        noticia.imagen_url = None
    # La relación pudo quedar cargada antes de vincular: se recarga al leerla.
    db.expire(noticia, ["fotos"])


def crear_noticia(db: Session, data: NoticiaCreate) -> Noticia:
    """Crea la noticia y le vincula las fotos, si vienen."""
    noticia = Noticia(**data.model_dump(exclude={"fotos"}))
    db.add(noticia)
    db.flush()
    if data.fotos is not None:
        _asignar_fotos(db, noticia, data.fotos)
    return noticia


def actualizar_noticia(db: Session, id_noticia: int, data: NoticiaUpdate) -> Noticia:
    """
    Cambia los campos enviados. Si viene `fotos`, la noticia queda exactamente
    con esas fotos y en ese orden; si no viene, las fotos no se tocan.
    """
    noticia = obtener_noticia(db, id_noticia)
    update_data = data.model_dump(exclude_unset=True, exclude={"fotos"})
    update_data["actualizado_en"] = datetime.now()
    for campo, valor in update_data.items():
        setattr(noticia, campo, valor)
    if data.fotos is not None:
        _asignar_fotos(db, noticia, data.fotos)
    return noticia


def eliminar_noticia(db: Session, id_noticia: int) -> None:
    """Borra la noticia en forma definitiva; el trigger marca sus fotos."""
    noticia = obtener_noticia(db, id_noticia)
    db.delete(noticia)
    db.flush()
