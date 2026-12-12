from sqlalchemy import Column, Integer, String, Text, TIMESTAMP, func
from sqlalchemy.orm import relationship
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

    # Auditoría
    creado_en = Column(TIMESTAMP, server_default=func.now())
    actualizado_en = Column(TIMESTAMP, onupdate=func.now(), nullable=True)
    creado_por = Column(String(100), nullable=True)
    actualizado_por = Column(String(100), nullable=True)

    # Fotos subidas, en orden (la 1 es la principal). Se cambian solo con
    # `media_services.vincular_fotos`. Las marcadas para borrar ya no tienen
    # id_noticia, así que nunca aparecen acá.
    fotos = relationship("Media", order_by="Media.orden", lazy="selectin", viewonly=True)
