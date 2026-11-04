"""Goles y tarjetas de las finales cuentan con su torneo base

Las finales (torneos con `torneo_base_id`) no son un torneo aparte: son la
misma competencia con otro nombre, que se cargó como torneo porque no había
otra forma de crearlas. Hasta ahora las vistas de goleadores y tarjetas
agrupaban por el torneo del partido, así que los goles y tarjetas de las
finales quedaban en un torneo separado y no se sumaban a los de la liga.

Ahora agrupan por competencia: `id_torneo` es el del torneo base (igual que
`vw_jugadores_participaron_torneo` y los planteles). En el detalle de
tarjetas se agregan al final `id_torneo_partido` / `torneo_partido` con el
torneo real del partido. Las suspensiones cumplidas se agrupan igual.

La tabla de posiciones y la valla no cambian: son de la fase regular.

Revision ID: 0049
Revises: 0048
Create Date: 2026-11-04
"""
from alembic import op

revision = '0049'
down_revision = '0048'
branch_labels = None
depends_on = None


TARJETAS_DETALLE = """
CREATE OR REPLACE VIEW vw_tarjetas_detalle_torneo AS
SELECT
    -- Torneo
    -- Competencia: las tarjetas de una final cuentan con su torneo base
    -- (son el mismo torneo con otro nombre).
    COALESCE(tor.torneo_base_id, tor.id_torneo) AS id_torneo,
    tb.nombre               AS torneo,

    -- Partido
    p.id_partido,
    p.fecha                 AS fecha_partido,
    p.numero_fecha,

    -- Persona
    per.id_persona,
    per.nombre              AS nombre_persona,
    per.apellido            AS apellido_persona,

    -- Rol / plantel
    pi.id_plantel_integrante,
    pi.rol_en_plantel,
    pi.numero_camiseta,

    -- Equipo
    e.id_equipo,
    e.nombre                AS equipo,

    -- Tarjeta
    t.id_tarjeta,
    t.tipo                  AS tipo_tarjeta,
    t.minuto,
    t.cuarto,
    t.observaciones,
    t.estado_tarjeta,

    -- Flags útiles
    CASE WHEN t.tipo = 'VERDE' THEN 1 ELSE 0 END AS verdes,
    CASE WHEN t.tipo = 'AMARILLA' THEN 1 ELSE 0 END AS amarillas,
    CASE WHEN t.tipo = 'ROJA' THEN 1 ELSE 0 END AS rojas,

    -- Torneo real del partido (la final, si la tarjeta fue en una final)
    tor.id_torneo           AS id_torneo_partido,
    tor.nombre              AS torneo_partido

FROM tarjeta t
JOIN participan_partido pp
    ON pp.id_participante_partido = t.id_participante_partido
JOIN plantel_integrante pi
    ON pi.id_plantel_integrante = pp.id_plantel_integrante
JOIN persona per
    ON per.id_persona = pi.id_persona
JOIN plantel pl
    ON pl.id_plantel = pi.id_plantel
JOIN equipo e
    ON e.id_equipo = pl.id_equipo
JOIN partido p
    ON p.id_partido = t.id_partido
JOIN torneo tor
    ON tor.id_torneo = p.id_torneo
JOIN torneo tb
    ON tb.id_torneo = COALESCE(tor.torneo_base_id, tor.id_torneo)
WHERE t.estado_tarjeta = 'VALIDA';
"""

TARJETAS_ACUMULADAS = """
CREATE OR REPLACE VIEW vw_tarjetas_acumuladas_torneo AS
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
    -- Cada suspensión cuenta para el equipo con el que la persona figuró en
    -- el partido de origen (alguien puede estar en dos equipos del torneo).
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

GOLEADORES = """
CREATE OR REPLACE VIEW v_goleadores_torneo AS
WITH
-- Goles válidos por jugador y competencia: los de una final cuentan con su
-- torneo base (son el mismo torneo con otro nombre).
goles_por_torneo AS (
    SELECT
        p.id_persona,
        p.nombre,
        p.apellido,
        p.documento,
        tb.id_torneo,
        tb.nombre AS nombre_torneo,
        tb.categoria,
        tb.genero,
        tb.fecha_inicio,
        tb.fecha_fin,
        c.id_club,
        c.nombre AS nombre_club,
        eq.id_equipo,
        eq.nombre AS nombre_equipo,
        COUNT(g.id_gol) AS goles_en_torneo,
        COUNT(g.id_gol) FILTER (WHERE g.es_autogol = TRUE) AS autogoles_en_torneo,
        COUNT(g.id_gol) FILTER (WHERE g.es_autogol = FALSE) AS goles_netos_en_torneo
    FROM gol g
    INNER JOIN participan_partido pp ON g.id_participante_partido = pp.id_participante_partido
    INNER JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
    INNER JOIN persona p ON pi.id_persona = p.id_persona
    INNER JOIN plantel pl ON pi.id_plantel = pl.id_plantel
    INNER JOIN equipo eq ON pl.id_equipo = eq.id_equipo
    INNER JOIN club c ON eq.id_club = c.id_club
    INNER JOIN partido pa ON g.id_partido = pa.id_partido
    INNER JOIN torneo t ON pa.id_torneo = t.id_torneo
    INNER JOIN torneo tb ON tb.id_torneo = COALESCE(t.torneo_base_id, t.id_torneo)
    WHERE g.estado_gol = 'VALIDO'
      AND (pi.fecha_baja IS NULL OR pi.fecha_baja > pa.fecha)
      AND (t.borrado_en IS NULL)
    GROUP BY p.id_persona, p.nombre, p.apellido, p.documento,
             tb.id_torneo, tb.nombre, tb.categoria, tb.genero, tb.fecha_inicio, tb.fecha_fin,
             c.id_club, c.nombre, eq.id_equipo, eq.nombre
),
-- Partidos jugados por persona en cada torneo (apariciones en participan_partido)
partidos_jugados_torneo AS (
    SELECT
        pi.id_persona,
        COALESCE(t.torneo_base_id, t.id_torneo) AS id_torneo,
        COUNT(DISTINCT pa.id_partido) AS partidos_jugados
    FROM participan_partido pp
    INNER JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
    INNER JOIN partido pa ON pp.id_partido = pa.id_partido
    INNER JOIN torneo t ON pa.id_torneo = t.id_torneo
    WHERE t.borrado_en IS NULL
      AND pa.estado_partido = 'TERMINADO'
    GROUP BY pi.id_persona, COALESCE(t.torneo_base_id, t.id_torneo)
),
-- Goles totales en la carrera del jugador (válidos)
goles_carrera AS (
    SELECT
        p.id_persona,
        COUNT(g.id_gol) AS goles_totales_carrera,
        COUNT(g.id_gol) FILTER (WHERE g.es_autogol = TRUE) AS autogoles_totales_carrera,
        COUNT(DISTINCT COALESCE(t.torneo_base_id, t.id_torneo)) AS torneos_disputados
    FROM persona p
    LEFT JOIN plantel_integrante pi ON p.id_persona = pi.id_persona
    LEFT JOIN participan_partido pp ON pi.id_plantel_integrante = pp.id_plantel_integrante
    LEFT JOIN gol g ON pp.id_participante_partido = g.id_participante_partido
        AND g.estado_gol = 'VALIDO'
    LEFT JOIN partido pa ON g.id_partido = pa.id_partido
    LEFT JOIN torneo t ON pa.id_torneo = t.id_torneo AND t.borrado_en IS NULL
    WHERE p.borrado_en IS NULL
    GROUP BY p.id_persona
)
SELECT
    gt.id_persona,
    gt.nombre,
    gt.apellido,
    gt.documento,
    gt.id_torneo,
    gt.nombre_torneo,
    gt.categoria,
    gt.genero,
    gt.fecha_inicio,
    gt.fecha_fin,
    gt.id_club,
    gt.nombre_club,
    gt.id_equipo,
    gt.nombre_equipo,
    gt.goles_en_torneo,
    gt.autogoles_en_torneo,
    gt.goles_netos_en_torneo,
    COALESCE(pj.partidos_jugados, 0) AS partidos_jugados,
    CASE
        WHEN COALESCE(pj.partidos_jugados, 0) > 0
        THEN ROUND(gt.goles_netos_en_torneo::numeric / pj.partidos_jugados, 2)
        ELSE NULL
    END AS promedio_goles,
    COALESCE(gc.goles_totales_carrera, 0) AS goles_totales_carrera,
    COALESCE(gc.autogoles_totales_carrera, 0) AS autogoles_totales_carrera,
    COALESCE(gc.torneos_disputados, 0) AS torneos_disputados,
    -- Ranking en el torneo actual
    RANK() OVER (PARTITION BY gt.id_torneo ORDER BY gt.goles_netos_en_torneo DESC) AS ranking_en_torneo
FROM goles_por_torneo gt
LEFT JOIN partidos_jugados_torneo pj
       ON pj.id_persona = gt.id_persona AND pj.id_torneo = gt.id_torneo
LEFT JOIN goles_carrera gc ON gt.id_persona = gc.id_persona;
"""

TARJETAS_DETALLE_ANTERIOR = """
CREATE OR REPLACE VIEW vw_tarjetas_detalle_torneo AS
SELECT
    -- Torneo
    tor.id_torneo,
    tor.nombre              AS torneo,

    -- Partido
    p.id_partido,
    p.fecha                 AS fecha_partido,
    p.numero_fecha,

    -- Persona
    per.id_persona,
    per.nombre              AS nombre_persona,
    per.apellido            AS apellido_persona,

    -- Rol / plantel
    pi.id_plantel_integrante,
    pi.rol_en_plantel,
    pi.numero_camiseta,

    -- Equipo
    e.id_equipo,
    e.nombre                AS equipo,

    -- Tarjeta
    t.id_tarjeta,
    t.tipo                  AS tipo_tarjeta,
    t.minuto,
    t.cuarto,
    t.observaciones,
    t.estado_tarjeta,

    -- Flags útiles
    CASE WHEN t.tipo = 'VERDE' THEN 1 ELSE 0 END AS verdes,
    CASE WHEN t.tipo = 'AMARILLA' THEN 1 ELSE 0 END AS amarillas,
    CASE WHEN t.tipo = 'ROJA' THEN 1 ELSE 0 END AS rojas

FROM tarjeta t
JOIN participan_partido pp
    ON pp.id_participante_partido = t.id_participante_partido
JOIN plantel_integrante pi
    ON pi.id_plantel_integrante = pp.id_plantel_integrante
JOIN persona per
    ON per.id_persona = pi.id_persona
JOIN plantel pl
    ON pl.id_plantel = pi.id_plantel
JOIN equipo e
    ON e.id_equipo = pl.id_equipo
JOIN partido p
    ON p.id_partido = t.id_partido
JOIN torneo tor
    ON tor.id_torneo = p.id_torneo
WHERE t.estado_tarjeta = 'VALIDA';
"""

TARJETAS_ACUMULADAS_ANTERIOR = """
CREATE OR REPLACE VIEW vw_tarjetas_acumuladas_torneo AS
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
        s.id_torneo,
        eq.id_equipo,
        COUNT(*) FILTER (WHERE s.origen = 'AUTOMATICA_AMARILLAS') AS cumplidas_amarillas,
        COUNT(*) FILTER (WHERE s.origen = 'AUTOMATICA_ROJA')      AS cumplidas_rojas
    FROM suspension s
    -- Cada suspensión cuenta para el equipo con el que la persona figuró en
    -- el partido de origen (alguien puede estar en dos equipos del torneo).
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
    GROUP BY s.id_persona, s.id_torneo, eq.id_equipo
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

GOLEADORES_ANTERIOR = """
CREATE OR REPLACE VIEW v_goleadores_torneo AS
WITH
-- Goles válidos por jugador y torneo
goles_por_torneo AS (
    SELECT
        p.id_persona,
        p.nombre,
        p.apellido,
        p.documento,
        t.id_torneo,
        t.nombre AS nombre_torneo,
        t.categoria,
        t.genero,
        t.fecha_inicio,
        t.fecha_fin,
        c.id_club,
        c.nombre AS nombre_club,
        eq.id_equipo,
        eq.nombre AS nombre_equipo,
        COUNT(g.id_gol) AS goles_en_torneo,
        COUNT(g.id_gol) FILTER (WHERE g.es_autogol = TRUE) AS autogoles_en_torneo,
        COUNT(g.id_gol) FILTER (WHERE g.es_autogol = FALSE) AS goles_netos_en_torneo
    FROM gol g
    INNER JOIN participan_partido pp ON g.id_participante_partido = pp.id_participante_partido
    INNER JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
    INNER JOIN persona p ON pi.id_persona = p.id_persona
    INNER JOIN plantel pl ON pi.id_plantel = pl.id_plantel
    INNER JOIN equipo eq ON pl.id_equipo = eq.id_equipo
    INNER JOIN club c ON eq.id_club = c.id_club
    INNER JOIN partido pa ON g.id_partido = pa.id_partido
    INNER JOIN torneo t ON pa.id_torneo = t.id_torneo
    WHERE g.estado_gol = 'VALIDO'
      AND (pi.fecha_baja IS NULL OR pi.fecha_baja > pa.fecha)
      AND (t.borrado_en IS NULL)
    GROUP BY p.id_persona, p.nombre, p.apellido, p.documento,
             t.id_torneo, t.nombre, t.categoria, t.genero, t.fecha_inicio, t.fecha_fin,
             c.id_club, c.nombre, eq.id_equipo, eq.nombre
),
-- Partidos jugados por persona en cada torneo (apariciones en participan_partido)
partidos_jugados_torneo AS (
    SELECT
        pi.id_persona,
        pa.id_torneo,
        COUNT(DISTINCT pa.id_partido) AS partidos_jugados
    FROM participan_partido pp
    INNER JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
    INNER JOIN partido pa ON pp.id_partido = pa.id_partido
    INNER JOIN torneo t ON pa.id_torneo = t.id_torneo
    WHERE t.borrado_en IS NULL
      AND pa.estado_partido = 'TERMINADO'
    GROUP BY pi.id_persona, pa.id_torneo
),
-- Goles totales en la carrera del jugador (válidos)
goles_carrera AS (
    SELECT
        p.id_persona,
        COUNT(g.id_gol) AS goles_totales_carrera,
        COUNT(g.id_gol) FILTER (WHERE g.es_autogol = TRUE) AS autogoles_totales_carrera,
        COUNT(DISTINCT t.id_torneo) AS torneos_disputados
    FROM persona p
    LEFT JOIN plantel_integrante pi ON p.id_persona = pi.id_persona
    LEFT JOIN participan_partido pp ON pi.id_plantel_integrante = pp.id_plantel_integrante
    LEFT JOIN gol g ON pp.id_participante_partido = g.id_participante_partido
        AND g.estado_gol = 'VALIDO'
    LEFT JOIN partido pa ON g.id_partido = pa.id_partido
    LEFT JOIN torneo t ON pa.id_torneo = t.id_torneo AND t.borrado_en IS NULL
    WHERE p.borrado_en IS NULL
    GROUP BY p.id_persona
)
SELECT
    gt.id_persona,
    gt.nombre,
    gt.apellido,
    gt.documento,
    gt.id_torneo,
    gt.nombre_torneo,
    gt.categoria,
    gt.genero,
    gt.fecha_inicio,
    gt.fecha_fin,
    gt.id_club,
    gt.nombre_club,
    gt.id_equipo,
    gt.nombre_equipo,
    gt.goles_en_torneo,
    gt.autogoles_en_torneo,
    gt.goles_netos_en_torneo,
    COALESCE(pj.partidos_jugados, 0) AS partidos_jugados,
    CASE
        WHEN COALESCE(pj.partidos_jugados, 0) > 0
        THEN ROUND(gt.goles_netos_en_torneo::numeric / pj.partidos_jugados, 2)
        ELSE NULL
    END AS promedio_goles,
    COALESCE(gc.goles_totales_carrera, 0) AS goles_totales_carrera,
    COALESCE(gc.autogoles_totales_carrera, 0) AS autogoles_totales_carrera,
    COALESCE(gc.torneos_disputados, 0) AS torneos_disputados,
    -- Ranking en el torneo actual
    RANK() OVER (PARTITION BY gt.id_torneo ORDER BY gt.goles_netos_en_torneo DESC) AS ranking_en_torneo
FROM goles_por_torneo gt
LEFT JOIN partidos_jugados_torneo pj
       ON pj.id_persona = gt.id_persona AND pj.id_torneo = gt.id_torneo
LEFT JOIN goles_carrera gc ON gt.id_persona = gc.id_persona;
"""


def upgrade() -> None:
    op.execute(TARJETAS_DETALLE)
    op.execute(TARJETAS_ACUMULADAS)
    op.execute(GOLEADORES)


def downgrade() -> None:
    # La vista de detalle ganó columnas al final: hay que recrearla (y la
    # acumulada, que depende de ella) en vez de reemplazarla.
    op.execute("DROP VIEW IF EXISTS vw_tarjetas_acumuladas_torneo")
    op.execute("DROP VIEW IF EXISTS vw_tarjetas_detalle_torneo")
    op.execute(TARJETAS_DETALLE_ANTERIOR)
    op.execute(TARJETAS_ACUMULADAS_ANTERIOR)
    op.execute(GOLEADORES_ANTERIOR)
