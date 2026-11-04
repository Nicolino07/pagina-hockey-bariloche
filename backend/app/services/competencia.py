"""
Competencia: un torneo junto con sus finales.

Las finales (torneos con `torneo_base_id`) no son un torneo aparte: son la
misma competencia con otro nombre, que se carga como torneo porque no había
otra forma de crearlas. Por eso goles, tarjetas, acumulación de amarillas y
cumplimiento de suspensiones se cuentan sobre toda la competencia.

La tabla de posiciones (y la valla, que sale de ella) no: es de la fase
regular, y las finales se definen por cruces.

Es la misma regla que ya usan los planteles (`fn_plantel_de_equipo_en_torneo`)
y la vista de jugadores que participaron.
"""
from sqlalchemy.orm import Session

from app.models.torneo import Torneo


def id_competencia(db: Session, id_torneo: int | None) -> int | None:
    """Torneo base de la competencia de `id_torneo` (él mismo si no es una final)."""
    if id_torneo is None:
        return None
    torneo = db.get(Torneo, id_torneo)
    if torneo is not None and torneo.torneo_base_id:
        return torneo.torneo_base_id
    return id_torneo


def torneos_de_competencia(db: Session, id_torneo: int | None) -> list[int]:
    """Ids de todos los torneos de la competencia de `id_torneo`: el base y sus finales."""
    base = id_competencia(db, id_torneo)
    if base is None:
        return []
    finales = [
        t for (t,) in db.query(Torneo.id_torneo).filter(Torneo.torneo_base_id == base)
    ]
    return [base, *finales]
