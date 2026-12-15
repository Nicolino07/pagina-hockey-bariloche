"""
Servicios de noticias.

Sin borrado lógico: una noticia mal cargada se borra en forma definitiva, con
sus fotos. Las fotos (tabla `media`) son la única tabla que la referencia, y el
trigger `trg_noticia_marca_media` las marca para borrar al borrar la noticia
(migración 0052).

Fijada en portada (migración 0053): una sola a la vez; va primera en la portada
y en el listado hasta que vence o se desfija.
"""
from datetime import date, datetime
from typing import List, Optional, Tuple
import uuid

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.core.fechas import hoy_local
from app.models.noticia import Noticia
from app.schemas.noticia import NoticiaCreate, NoticiaUpdate
from app.services import media_services


# Clave del lock de Postgres que serializa fijar noticias: dos editores que
# fijan a la vez no chocan con el índice de una sola fijada; queda la última.
_LOCK_FIJADA = 410043


def listar_noticias_publicas(db: Session, limit: int, offset: int = 0) -> Tuple[List[Noticia], bool]:
    """
    Una página del listado: primero la fijada (si hay y no venció), después de
    la más nueva a la más vieja (`creado_en`, y el id desempata). Devuelve las
    noticias y si quedan más después.

    Pide una de más para saber si hay otra página sin contar toda la tabla.
    """
    noticias = (
        db.query(Noticia)
        .order_by(
            case((Noticia.fijada, 0), else_=1),
            Noticia.creado_en.desc(),
            Noticia.id_noticia.desc(),
        )
        .offset(offset)
        .limit(limit + 1)
        .all()
    )
    return noticias[:limit], len(noticias) > limit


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


def _fijar(db: Session, noticia: Noticia, fijada: bool, hasta: Optional[date]) -> None:
    """
    Fija la noticia hasta el día `hasta` inclusive (None = sin vencimiento) y
    desfija la que estuviera fijada, o la desfija si `fijada` es False.

    Si ya estaba fijada, conserva desde cuándo y solo cambia el vencimiento.
    """
    if not fijada:
        noticia.fijada_en = None
        noticia.fijada_hasta = None
        return
    if hasta is not None and hasta < hoy_local():
        raise ValidationError("La fecha hasta la que queda fijada ya pasó.")

    db.execute(select(func.pg_advisory_xact_lock(_LOCK_FIJADA)))
    # También las vencidas: siguen ocupando el lugar de la única fijada.
    (
        db.query(Noticia)
        .filter(Noticia.fijada_en.isnot(None), Noticia.id_noticia != noticia.id_noticia)
        .update({Noticia.fijada_en: None, Noticia.fijada_hasta: None}, synchronize_session=False)
    )
    if not noticia.fijada:
        noticia.fijada_en = datetime.now()
    noticia.fijada_hasta = hasta


def crear_noticia(db: Session, data: NoticiaCreate) -> Noticia:
    """Crea la noticia, le vincula las fotos (si vienen) y la fija si se pidió."""
    noticia = Noticia(**data.model_dump(exclude={"fotos", "fijada", "fijada_hasta"}))
    db.add(noticia)
    db.flush()
    if data.fotos is not None:
        _asignar_fotos(db, noticia, data.fotos)
    if data.fijada:
        _fijar(db, noticia, True, data.fijada_hasta)
    return noticia


def actualizar_noticia(db: Session, id_noticia: int, data: NoticiaUpdate) -> Noticia:
    """
    Cambia los campos enviados. Si viene `fotos`, la noticia queda exactamente
    con esas fotos y en ese orden; si no viene, las fotos no se tocan. Igual
    con `fijada` (y su `fijada_hasta`).
    """
    noticia = obtener_noticia(db, id_noticia)
    update_data = data.model_dump(exclude_unset=True, exclude={"fotos", "fijada", "fijada_hasta"})
    # destacada es NOT NULL: un null explícito se ignora.
    if update_data.get("destacada", False) is None:
        del update_data["destacada"]
    update_data["actualizado_en"] = datetime.now()
    for campo, valor in update_data.items():
        setattr(noticia, campo, valor)
    if data.fotos is not None:
        _asignar_fotos(db, noticia, data.fotos)
    if data.fijada is not None:
        _fijar(db, noticia, data.fijada, data.fijada_hasta)
    return noticia


def eliminar_noticia(db: Session, id_noticia: int) -> None:
    """Borra la noticia en forma definitiva; el trigger marca sus fotos."""
    noticia = obtener_noticia(db, id_noticia)
    db.delete(noticia)
    db.flush()
