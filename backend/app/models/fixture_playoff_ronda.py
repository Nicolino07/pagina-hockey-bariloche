from datetime import datetime
from typing import Optional
from sqlalchemy import Integer, String, Boolean, TIMESTAMP, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class FixturePlayoffRonda(Base):
    __tablename__ = "fixture_playoff_ronda"

    id_fixture_playoff_ronda: Mapped[int] = mapped_column(primary_key=True)
    id_torneo: Mapped[int] = mapped_column(
        ForeignKey("torneo.id_torneo", ondelete="CASCADE"), nullable=False
    )
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    orden: Mapped[int] = mapped_column(Integer, nullable=False)
    ida_y_vuelta: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    es_tercer_puesto: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # De qué ronda salen los equipos de esta ronda. Con `toma_perdedor` se
    # toman los perdedores de esa ronda (partido por el 3er puesto).
    id_ronda_origen: Mapped[Optional[int]] = mapped_column(
        ForeignKey("fixture_playoff_ronda.id_fixture_playoff_ronda", ondelete="SET NULL"),
        nullable=True,
    )
    toma_perdedor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    creado_en: Mapped[datetime] = mapped_column(TIMESTAMP, default=datetime.utcnow)
    creado_por: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    torneo = relationship("Torneo", backref="playoff_rondas")
