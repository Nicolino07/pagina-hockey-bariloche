"""
Fotos de noticias subidas al servidor (ver migración 0052).

Cada foto pertenece a una sola noticia, hasta 4 por noticia (``orden`` 1..4, la
1 es la principal). Recién subida no tiene noticia: se vincula al guardarla.
``borrado_en`` es la marca de "para borrar": la foto deja de mostrarse y de
contar para la cuota en ese momento, y la limpieza nocturna borra los archivos
del disco y después la fila. Borrar la noticia marca sus fotos desde la base
(``trg_noticia_marca_media``).
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Integer,
    SmallInteger,
    TIMESTAMP,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Media(Base):
    __tablename__ = "media"

    __table_args__ = (
        CheckConstraint("ancho > 0 AND alto > 0", name="chk_media_dimensiones"),
        CheckConstraint("bytes_total > 0", name="chk_media_bytes"),
        CheckConstraint(
            "jsonb_typeof(variantes) = 'array' AND jsonb_array_length(variantes) > 0",
            name="chk_media_variantes",
        ),
        CheckConstraint("orden BETWEEN 1 AND 4", name="chk_media_orden"),
        CheckConstraint("(id_noticia IS NULL) = (orden IS NULL)", name="chk_media_orden_con_noticia"),
        CheckConstraint("borrado_en IS NULL OR id_noticia IS NULL", name="chk_media_borrada_sin_noticia"),
        UniqueConstraint(
            "id_noticia", "orden",
            name="uq_media_noticia_orden",
            deferrable=True, initially="DEFERRED",
        ),
    )

    id_media: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    id_noticia: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("noticias.id_noticia"), nullable=True
    )
    orden: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    ancho: Mapped[int] = mapped_column(Integer, nullable=False)
    alto: Mapped[int] = mapped_column(Integer, nullable=False)
    # Suma de las tres versiones: es lo que se descuenta de la cuota.
    bytes_total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # [{"ancho": 800, "alto": 533, "bytes": 91234, "ruta": "2026/12/<uuid>-800.webp"}, ...]
    variantes: Mapped[list] = mapped_column(JSONB, nullable=False)
    creado_por: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("usuario.id_usuario", ondelete="SET NULL"), nullable=True
    )
    creado_en: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now()
    )
    borrado_en: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP, nullable=True)
