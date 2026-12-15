from sqlalchemy import Boolean, Column, Date, Integer, String, Text, TIMESTAMP, and_, false, func, or_
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import relationship
from sqlalchemy.sql.elements import ColumnElement

from app.core.fechas import hoy_local
from app.models.base import Base


class Noticia(Base):
    """
    Noticia del sitio.

    Sin borrado lógico: borrar una noticia es definitivo, y el trigger
    `trg_noticia_marca_media` marca sus fotos para borrar (migración 0052).
    """
    __tablename__ = "noticias"

    id_noticia = Column(Integer, primary_key=True, index=True)
    titulo = Column(String(255), nullable=False)
    # Enlace a una foto de otro sitio, de antes de que existieran las fotos
    # subidas. Solo queda para las noticias viejas; las nuevas usan `fotos`.
    imagen_url = Column(Text, nullable=True)
    epigrafe = Column(String(255), nullable=True)
    texto = Column(Text, nullable=False)
    url_externa = Column(Text, nullable=True)

    # Tarjeta de 2 columnas en el listado público.
    destacada = Column(Boolean, nullable=False, default=False, server_default=false())
    # Fijada: primera en la portada y en el listado. `fijada_en` NULL = no está
    # fijada; `fijada_hasta` = último día (hora de Argentina), NULL = sin
    # vencimiento. Una sola a la vez (índice único, migración 0053). Para saber
    # si está fijada hoy, usar `fijada`.
    fijada_en = Column(TIMESTAMP, nullable=True)
    fijada_hasta = Column(Date, nullable=True)

    # Auditoría
    creado_en = Column(TIMESTAMP, server_default=func.now())
    actualizado_en = Column(TIMESTAMP, onupdate=func.now(), nullable=True)
    creado_por = Column(String(100), nullable=True)
    actualizado_por = Column(String(100), nullable=True)

    # Fotos subidas, en orden (la 1 es la principal). Se cambian solo con
    # `media_services.vincular_fotos`. Las marcadas para borrar ya no tienen
    # id_noticia, así que nunca aparecen acá.
    fotos = relationship("Media", order_by="Media.orden", lazy="selectin", viewonly=True)

    @hybrid_property
    def fijada(self) -> bool:
        """Si hoy está fijada: se fijó y no venció (el último día todavía cuenta)."""
        return self.fijada_en is not None and (
            self.fijada_hasta is None or self.fijada_hasta >= hoy_local()
        )

    @fijada.inplace.expression
    @classmethod
    def _fijada_expression(cls) -> ColumnElement[bool]:
        """Lo mismo en SQL, para ordenar: el día de hoy se calcula acá, no en la base (UTC)."""
        return and_(
            cls.fijada_en.isnot(None),
            or_(cls.fijada_hasta.is_(None), cls.fijada_hasta >= hoy_local()),
        )
