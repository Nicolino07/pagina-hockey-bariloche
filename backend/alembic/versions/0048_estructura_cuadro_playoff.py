"""Estructura explícita del cuadro de playoff

Hasta ahora el cuadro se sostenía con texto: el partido de la ronda siguiente
tenía un placeholder "Ganador Cuartos de final 2", y al avanzar el ganador se
reemplazaba el texto por el equipo y se borraba. Desde ese momento el cuadro ya
no sabía de dónde venía cada equipo, así que no había forma de recalcularlo si
alguien corregía un resultado. Además el número de llave salía del orden de los
`id_partido`: borrar y recrear un partido corría toda la numeración.

Esta migración guarda la estructura:

- `fixture_playoff_ronda.id_ronda_origen`: de qué ronda salen los equipos de
  esta ronda (la anterior; para el 3er puesto, la semifinal).
- `fixture_playoff_ronda.toma_perdedor`: la ronda se llena con los perdedores
  de su ronda origen (3er puesto) en vez de con los ganadores.
- `partido.numero_llave` / `partido.es_vuelta`: posición fija del partido en su
  ronda (en ida y vuelta, los dos partidos de una serie comparten llave).
- `partido.origen_local_llave` / `partido.origen_visitante_llave`: de qué llave
  de la ronda origen sale cada lado. NULL = equipo fijo (primera ronda o bye).

Backfill de los playoffs existentes, con la misma semántica que se usaba hasta
ahora: la llave sale del orden por id, el origen sale del placeholder
pendiente y, si el lugar ya tiene equipo, de la llave de la ronda origen en la
que jugó ese equipo.

Revision ID: 0048
Revises: 0047
Create Date: 2026-11-04
"""
import re

import sqlalchemy as sa
from alembic import op

revision = '0048'
down_revision = '0047'
branch_labels = None
depends_on = None


_RE_PLACEHOLDER = re.compile(r"^(Ganador|Perdedor) .+ (\d+)$")


def _backfill(conn) -> None:
    """Completa la estructura de los cuadros ya generados."""
    torneos = conn.execute(
        sa.text("SELECT DISTINCT id_torneo FROM fixture_playoff_ronda")
    ).scalars().all()

    for id_torneo in torneos:
        rondas = conn.execute(
            sa.text(
                """
                SELECT id_fixture_playoff_ronda AS id, orden, ida_y_vuelta, es_tercer_puesto
                FROM fixture_playoff_ronda
                WHERE id_torneo = :t
                ORDER BY orden
                """
            ),
            {"t": id_torneo},
        ).mappings().all()

        principales = [r for r in rondas if not r["es_tercer_puesto"]]
        origen_de: dict[int, tuple[int, bool]] = {}
        for i in range(1, len(principales)):
            origen_de[principales[i]["id"]] = (principales[i - 1]["id"], False)
        if len(principales) >= 2:
            semifinal = principales[-2]
            for r in rondas:
                if r["es_tercer_puesto"]:
                    origen_de[r["id"]] = (semifinal["id"], True)

        # Llave de cada partido y en qué llave jugó cada equipo, por ronda.
        llave_de_equipo: dict[int, dict[int, int]] = {}
        partidos_por_ronda: dict[int, list] = {}
        for r in rondas:
            partidos = conn.execute(
                sa.text(
                    """
                    SELECT id_partido, id_equipo_local, id_equipo_visitante,
                           placeholder_local, placeholder_visitante
                    FROM partido
                    WHERE id_fixture_playoff_ronda = :r
                    ORDER BY id_partido
                    """
                ),
                {"r": r["id"]},
            ).mappings().all()
            partidos_por_ronda[r["id"]] = partidos
            llave_de_equipo[r["id"]] = {}
            for idx, p in enumerate(partidos):
                llave = idx // 2 + 1 if r["ida_y_vuelta"] else idx + 1
                es_vuelta = bool(r["ida_y_vuelta"] and idx % 2 == 1)
                conn.execute(
                    sa.text(
                        "UPDATE partido SET numero_llave = :l, es_vuelta = :v "
                        "WHERE id_partido = :p"
                    ),
                    {"l": llave, "v": es_vuelta, "p": p["id_partido"]},
                )
                for eq in (p["id_equipo_local"], p["id_equipo_visitante"]):
                    if eq is not None:
                        llave_de_equipo[r["id"]][eq] = llave

        for r in rondas:
            if r["id"] not in origen_de:
                continue
            id_origen, toma_perdedor = origen_de[r["id"]]
            conn.execute(
                sa.text(
                    "UPDATE fixture_playoff_ronda "
                    "SET id_ronda_origen = :o, toma_perdedor = :tp "
                    "WHERE id_fixture_playoff_ronda = :r"
                ),
                {"o": id_origen, "tp": toma_perdedor, "r": r["id"]},
            )
            for p in partidos_por_ronda[r["id"]]:
                origenes = {}
                for lado in ("local", "visitante"):
                    origen = None
                    ph = p[f"placeholder_{lado}"]
                    m = _RE_PLACEHOLDER.match(ph) if ph else None
                    if m:
                        origen = int(m.group(2))
                    elif p[f"id_equipo_{lado}"] is not None:
                        origen = llave_de_equipo[id_origen].get(p[f"id_equipo_{lado}"])
                    origenes[lado] = origen
                conn.execute(
                    sa.text(
                        "UPDATE partido SET origen_local_llave = :ol, "
                        "origen_visitante_llave = :ov WHERE id_partido = :p"
                    ),
                    {"ol": origenes["local"], "ov": origenes["visitante"], "p": p["id_partido"]},
                )


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE fixture_playoff_ronda
            ADD COLUMN id_ronda_origen INT
                REFERENCES fixture_playoff_ronda(id_fixture_playoff_ronda) ON DELETE SET NULL,
            ADD COLUMN toma_perdedor BOOLEAN NOT NULL DEFAULT FALSE;

        ALTER TABLE partido
            ADD COLUMN numero_llave SMALLINT,
            ADD COLUMN es_vuelta BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN origen_local_llave SMALLINT,
            ADD COLUMN origen_visitante_llave SMALLINT;
        """
    )

    _backfill(op.get_bind())

    op.execute(
        """
        CREATE UNIQUE INDEX unq_partido_llave_playoff
            ON partido (id_fixture_playoff_ronda, numero_llave, es_vuelta)
            WHERE id_fixture_playoff_ronda IS NOT NULL AND numero_llave IS NOT NULL;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS unq_partido_llave_playoff;

        ALTER TABLE partido
            DROP COLUMN IF EXISTS origen_visitante_llave,
            DROP COLUMN IF EXISTS origen_local_llave,
            DROP COLUMN IF EXISTS es_vuelta,
            DROP COLUMN IF EXISTS numero_llave;

        ALTER TABLE fixture_playoff_ronda
            DROP COLUMN IF EXISTS toma_perdedor,
            DROP COLUMN IF EXISTS id_ronda_origen;
        """
    )
