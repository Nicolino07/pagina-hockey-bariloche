"""Tarjetas acumuladas: una sola fila por persona y competencia

Una persona puede estar en dos equipos del mismo torneo (ej. asistente de la A
y de la B). La vista agrupaba por persona y equipo, así que mostraba una fila
por equipo con totales parciales, mientras que las suspensiones automáticas
cuentan las tarjetas de la persona en toda la competencia (una amarilla con la
A y otra con la B suman 2). La tabla confundía el criterio.

Ahora hay una fila por persona y competencia:
- `equipo`: todos los equipos con los que la persona figuró en planilla en la
  competencia, separados por " / ".
- `ids_equipo`: los mismos equipos como array (para filtrar por equipo).
- totales y suspensiones cumplidas: de la persona en toda la competencia.

Se pierde la columna `id_equipo`, por eso la vista se recrea en vez de
reemplazarse.

Revision ID: 0050
Revises: 0049
Create Date: 2026-11-04
"""
from alembic import op

revision = '0050'
down_revision = '0049'
branch_labels = None
depends_on = None


TARJETAS_ACUMULADAS = """
CREATE VIEW vw_tarjetas_acumuladas_torneo AS
WITH
-- Tarjetas válidas de la persona en la competencia, sin importar el equipo.
totales AS (
    SELECT
        v.id_torneo,
        v.torneo,
        v.id_persona,
        v.nombre_persona,
        v.apellido_persona,
        COUNT(*)         AS total_tarjetas,
        SUM(v.verdes)    AS total_verdes,
        SUM(v.amarillas) AS total_amarillas,
        SUM(v.rojas)     AS total_rojas
    FROM vw_tarjetas_detalle_torneo v
    GROUP BY v.id_torneo, v.torneo, v.id_persona, v.nombre_persona, v.apellido_persona
),
-- Equipos con los que la persona figuró en planilla en la competencia (las
-- finales cuentan con su torneo base).
equipos AS (
    SELECT
        COALESCE(tor.torneo_base_id, tor.id_torneo)          AS id_torneo,
        pi.id_persona,
        array_agg(DISTINCT e.id_equipo ORDER BY e.id_equipo) AS ids_equipo,
        string_agg(DISTINCT e.nombre, ' / ' ORDER BY e.nombre) AS equipo
    FROM participan_partido pp
    JOIN plantel_integrante pi
        ON pi.id_plantel_integrante = pp.id_plantel_integrante
    JOIN plantel pl
        ON pl.id_plantel = pi.id_plantel
    JOIN equipo e
        ON e.id_equipo = pl.id_equipo
    JOIN partido p
        ON p.id_partido = pp.id_partido
    JOIN torneo tor
        ON tor.id_torneo = p.id_torneo
    GROUP BY COALESCE(tor.torneo_base_id, tor.id_torneo), pi.id_persona
),
-- Suspensiones automáticas ya cumplidas de la persona en la competencia.
cumplidas AS (
    SELECT
        s.id_persona,
        COALESCE(ts.torneo_base_id, s.id_torneo) AS id_torneo,
        COUNT(*) FILTER (WHERE s.origen = 'AUTOMATICA_AMARILLAS') AS cumplidas_amarillas,
        COUNT(*) FILTER (WHERE s.origen = 'AUTOMATICA_ROJA')      AS cumplidas_rojas
    FROM suspension s
    JOIN torneo ts ON ts.id_torneo = s.id_torneo
    WHERE s.estado_suspension = 'CUMPLIDA'
    GROUP BY s.id_persona, COALESCE(ts.torneo_base_id, s.id_torneo)
)
SELECT
    t.id_torneo,
    t.torneo,
    t.id_persona,
    t.nombre_persona,
    t.apellido_persona,
    COALESCE(eq.ids_equipo, ARRAY[]::integer[]) AS ids_equipo,
    COALESCE(eq.equipo, '')                     AS equipo,
    t.total_tarjetas,
    t.total_verdes,
    t.total_amarillas,
    t.total_rojas,
    COALESCE(c.cumplidas_amarillas, 0) AS suspensiones_cumplidas_amarillas,
    COALESCE(c.cumplidas_rojas, 0)     AS suspensiones_cumplidas_rojas
FROM totales t
LEFT JOIN equipos eq
    ON eq.id_torneo = t.id_torneo
   AND eq.id_persona = t.id_persona
LEFT JOIN cumplidas c
    ON c.id_torneo = t.id_torneo
   AND c.id_persona = t.id_persona;
"""

# Versión de la 0049 (una fila por persona y equipo), para el downgrade.
TARJETAS_ACUMULADAS_ANTERIOR = """
CREATE VIEW vw_tarjetas_acumuladas_torneo AS
SELECT
    v.id_torneo,
    v.torneo,
    v.id_persona,
    v.nombre_persona,
    v.apellido_persona,
    v.id_equipo,
    v.equipo,
    COUNT(*)                       AS total_tarjetas,
    SUM(v.verdes)                  AS total_verdes,
    SUM(v.amarillas)               AS total_amarillas,
    SUM(v.rojas)                   AS total_rojas,
    COALESCE(sc.cumplidas_amarillas, 0) AS suspensiones_cumplidas_amarillas,
    COALESCE(sc.cumplidas_rojas, 0)     AS suspensiones_cumplidas_rojas
FROM vw_tarjetas_detalle_torneo v
LEFT JOIN (
    SELECT
        s.id_persona,
        COALESCE(ts.torneo_base_id, s.id_torneo) AS id_torneo,
        eq.id_equipo,
        COUNT(*) FILTER (WHERE s.origen = 'AUTOMATICA_AMARILLAS') AS cumplidas_amarillas,
        COUNT(*) FILTER (WHERE s.origen = 'AUTOMATICA_ROJA')      AS cumplidas_rojas
    FROM suspension s
    JOIN torneo ts ON ts.id_torneo = s.id_torneo
    JOIN LATERAL (
        SELECT pl.id_equipo
        FROM participan_partido pp
        JOIN plantel_integrante pi
            ON pi.id_plantel_integrante = pp.id_plantel_integrante
        JOIN plantel pl
            ON pl.id_plantel = pi.id_plantel
        WHERE pp.id_partido = s.id_partido_origen
          AND pi.id_persona = s.id_persona
        LIMIT 1
    ) eq ON TRUE
    WHERE s.estado_suspension = 'CUMPLIDA'
    GROUP BY s.id_persona, COALESCE(ts.torneo_base_id, s.id_torneo), eq.id_equipo
) sc
    ON sc.id_persona = v.id_persona
   AND sc.id_torneo = v.id_torneo
   AND sc.id_equipo = v.id_equipo
GROUP BY
    v.id_torneo,
    v.torneo,
    v.id_persona,
    v.nombre_persona,
    v.apellido_persona,
    v.id_equipo,
    v.equipo,
    sc.cumplidas_amarillas,
    sc.cumplidas_rojas;
"""


def _grant_lectura(objeto: str) -> None:
    """Aplica los grants de lectura del proyecto, si los roles existen."""
    op.execute(f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hockey_app') THEN
                GRANT SELECT ON {objeto} TO hockey_app;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hockey_readonly') THEN
                GRANT SELECT ON {objeto} TO hockey_readonly;
            END IF;
        END $$;
    """)


def upgrade() -> None:
    op.execute("DROP VIEW IF EXISTS vw_tarjetas_acumuladas_torneo")
    op.execute(TARJETAS_ACUMULADAS)
    _grant_lectura("vw_tarjetas_acumuladas_torneo")


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS vw_tarjetas_acumuladas_torneo")
    op.execute(TARJETAS_ACUMULADAS_ANTERIOR)
    _grant_lectura("vw_tarjetas_acumuladas_torneo")
