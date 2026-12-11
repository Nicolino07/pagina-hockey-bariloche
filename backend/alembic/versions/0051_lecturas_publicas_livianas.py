"""Lecturas públicas livianas: JIT apagado, vista resumen y un solo marcador

La portada tardaba ~2 s en producción. `EXPLAIN (ANALYZE)` de la consulta de
`/partidos/recientes` en el VPS (dic 2026):

  - con JIT (como estaba): 898 ms compilando 406 funciones, 2 044 ms en total;
  - con `SET jit = off`:    87 ms.

`vw_partidos_detallados` (más `vw_penales_partido`, que el modelo engancha) tiene
13 subconsultas por fila. Su costo estimado (~147 000) supera `jit_above_cost`
(100 000) y Postgres la compila a código nativo antes de correrla. En una base
de este tamaño el JIT nunca compensa.

Cambia:
  - `jit = off` para la base. Vale para las conexiones nuevas: después de
    aplicarla hay que reiniciar la API para renovar el pool.
  - `vw_resultado_partido` suma al final `marcador_local` / `marcador_visitante`:
    el marcador que se MUESTRA. En Sub 12 se juegan 3 cuartos y la planilla carga
    los cuartos ganados en `goles_*_manual`; eso es lo que ve el público, pero la
    tabla de posiciones lo ignora a propósito y sigue usando `goles_local` /
    `goles_visitante`, que no cambian. Así el conteo de goles vive en un solo
    lugar y la diferencia entre "marcador" y "goles para la tabla" queda escrita.
    Además agrupa solo por `p.id_partido` (la PK): mismos valores, pero Postgres
    puede probar que hay una fila por partido.
  - `vw_partidos_detallados` toma el marcador de ahí en vez de volver a contar
    los goles con dos subconsultas propias. Mismas columnas, mismos valores.
  - `vw_partidos_resumen`: una fila por partido con lo que muestran las listas
    (portada, Resultados, panel de partidos), sin planteles, goles ni tarjetas.
    Mismos JOIN que la detallada, así que salen las mismas filas. Los penales se
    cuentan con el criterio de `vw_partidos_detallados`/`vw_penales_partido`
    (`penal_definicion.id_inscripcion`).

No agrega índices: con ~600 partidos no cambian los tiempos medidos.

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-11
"""
from alembic import op

revision = '0051'
down_revision = '0050'
branch_labels = None
depends_on = None


# Regla del marcador mostrado: el resultado manual (Sub 12, cuartos ganados) si
# lo hay, más los goles por defecto; si no, los goles contados más los por
# defecto, que es lo mismo que usa la tabla.
_RESULTADO_CON_MARCADOR = """
CREATE OR REPLACE VIEW vw_resultado_partido AS
SELECT
    p.id_partido,
    p.id_torneo,
    p.id_inscripcion_local,
    p.id_inscripcion_visitante,
    COALESCE(SUM(
        CASE
            WHEN (it.id_inscripcion = p.id_inscripcion_local AND NOT g.es_autogol)
              OR (it.id_inscripcion = p.id_inscripcion_visitante AND g.es_autogol)
            THEN 1 ELSE 0
        END), 0) + COALESCE(p.goles_por_defecto_local, 0) AS goles_local,
    COALESCE(SUM(
        CASE
            WHEN (it.id_inscripcion = p.id_inscripcion_visitante AND NOT g.es_autogol)
              OR (it.id_inscripcion = p.id_inscripcion_local AND g.es_autogol)
            THEN 1 ELSE 0
        END), 0) + COALESCE(p.goles_por_defecto_visitante, 0) AS goles_visitante,
    COALESCE(p.goles_local_manual::bigint, SUM(
        CASE
            WHEN (it.id_inscripcion = p.id_inscripcion_local AND NOT g.es_autogol)
              OR (it.id_inscripcion = p.id_inscripcion_visitante AND g.es_autogol)
            THEN 1 ELSE 0
        END), 0) + COALESCE(p.goles_por_defecto_local, 0) AS marcador_local,
    COALESCE(p.goles_visitante_manual::bigint, SUM(
        CASE
            WHEN (it.id_inscripcion = p.id_inscripcion_visitante AND NOT g.es_autogol)
              OR (it.id_inscripcion = p.id_inscripcion_local AND g.es_autogol)
            THEN 1 ELSE 0
        END), 0) + COALESCE(p.goles_por_defecto_visitante, 0) AS marcador_visitante
FROM partido p
LEFT JOIN gol g                ON g.id_partido = p.id_partido
LEFT JOIN participan_partido pp ON pp.id_participante_partido = g.id_participante_partido
LEFT JOIN plantel_integrante pi ON pi.id_plantel_integrante = pp.id_plantel_integrante
LEFT JOIN plantel pl           ON pl.id_plantel = pi.id_plantel
LEFT JOIN inscripcion_torneo it ON it.id_equipo = pl.id_equipo
-- Solo por la PK: el resto de las columnas de partido dependen de ella. Así
-- Postgres sabe que hay una fila por partido y puede descartar el join cuando
-- una consulta no usa el marcador (ej. DISTINCT id_torneo sobre las vistas).
GROUP BY p.id_partido;
"""

# La de la 0025, para el downgrade (sin las columnas de marcador).
_RESULTADO_0025 = """
CREATE VIEW vw_resultado_partido AS
SELECT
    p.id_partido,
    p.id_torneo,
    p.id_inscripcion_local,
    p.id_inscripcion_visitante,
    COALESCE(SUM(
        CASE
            WHEN (it.id_inscripcion = p.id_inscripcion_local AND NOT g.es_autogol)
              OR (it.id_inscripcion = p.id_inscripcion_visitante AND g.es_autogol)
            THEN 1 ELSE 0
        END), 0) + COALESCE(p.goles_por_defecto_local, 0) AS goles_local,
    COALESCE(SUM(
        CASE
            WHEN (it.id_inscripcion = p.id_inscripcion_visitante AND NOT g.es_autogol)
              OR (it.id_inscripcion = p.id_inscripcion_local AND g.es_autogol)
            THEN 1 ELSE 0
        END), 0) + COALESCE(p.goles_por_defecto_visitante, 0) AS goles_visitante
FROM partido p
LEFT JOIN gol g                ON g.id_partido = p.id_partido
LEFT JOIN participan_partido pp ON pp.id_participante_partido = g.id_participante_partido
LEFT JOIN plantel_integrante pi ON pi.id_plantel_integrante = pp.id_plantel_integrante
LEFT JOIN plantel pl           ON pl.id_plantel = pi.id_plantel
LEFT JOIN inscripcion_torneo it ON it.id_equipo = pl.id_equipo
GROUP BY
    p.id_partido,
    p.id_torneo,
    p.id_inscripcion_local,
    p.id_inscripcion_visitante,
    p.goles_por_defecto_local,
    p.goles_por_defecto_visitante;
"""

# Marcador de la detallada: antes, dos subconsultas propias; ahora, de
# vw_resultado_partido. El resto de la vista queda igual.
_MARCADOR_ANTERIOR = {
    "goles_local": """COALESCE(p.goles_local_manual::bigint, ( SELECT count(*) AS count
           FROM gol g
             JOIN participan_partido pp ON g.id_participante_partido = pp.id_participante_partido
             JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
             JOIN plantel pl ON pi.id_plantel = pl.id_plantel
          WHERE g.id_partido = p.id_partido AND (pl.id_equipo = itl.id_equipo AND NOT g.es_autogol OR pl.id_equipo = itv.id_equipo AND g.es_autogol))) + COALESCE(p.goles_por_defecto_local, 0)""",
    "goles_visitante": """COALESCE(p.goles_visitante_manual::bigint, ( SELECT count(*) AS count
           FROM gol g
             JOIN participan_partido pp ON g.id_participante_partido = pp.id_participante_partido
             JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
             JOIN plantel pl ON pi.id_plantel = pl.id_plantel
          WHERE g.id_partido = p.id_partido AND (pl.id_equipo = itv.id_equipo AND NOT g.es_autogol OR pl.id_equipo = itl.id_equipo AND g.es_autogol))) + COALESCE(p.goles_por_defecto_visitante, 0)""",
    "join_marcador": "",
}
_MARCADOR_NUEVO = {
    "goles_local": "r.marcador_local",
    "goles_visitante": "r.marcador_visitante",
    "join_marcador": """
     LEFT JOIN LATERAL ( SELECT r_1.marcador_local, r_1.marcador_visitante
           FROM vw_resultado_partido r_1
          WHERE r_1.id_partido = p.id_partido) r ON true""",
}

_DETALLADA = """
CREATE OR REPLACE VIEW vw_partidos_detallados AS
 SELECT p.id_partido,
    p.id_torneo,
    t.categoria AS categoria_torneo,
    t.genero AS genero_torneo,
    t.division AS division_torneo,
    itl.id_equipo AS id_equipo_local,
    itv.id_equipo AS id_equipo_visitante,
    el.id_club AS id_club_local,
    ev.id_club AS id_club_visitante,
    t.nombre AS nombre_torneo,
    p.fecha,
    p.horario,
    p.ubicacion,
    p.numero_fecha,
    p.observaciones,
    p.juez_mesa_local,
    p.juez_mesa_visitante,
    p.creado_por,
    p.creado_en,
    el.nombre AS equipo_local_nombre,
    ev.nombre AS equipo_visitante_nombre,
    TRIM(BOTH FROM (per_a1.apellido::text || ' '::text) || per_a1.nombre::text) AS nombre_arbitro1,
    TRIM(BOTH FROM (per_a2.apellido::text || ' '::text) || per_a2.nombre::text) AS nombre_arbitro2,
    concat_ws('; '::text, TRIM(BOTH FROM (per_a1.apellido::text || ' '::text) || per_a1.nombre::text), TRIM(BOTH FROM (per_a2.apellido::text || ' '::text) || per_a2.nombre::text)) AS arbitros,
    {goles_local} AS goles_local,
    {goles_visitante} AS goles_visitante,
    ( SELECT string_agg((((((((per.apellido::text || '|'::text) || per.nombre::text) || '|'::text) || COALESCE(pp.numero_camiseta::text, ''::text)) || '|'::text) || pi.rol_en_plantel) || '|'::text) || COALESCE((pi.id_plantel_integrante = p.id_capitan_local)::text, 'false'::text), '; '::text ORDER BY pi.rol_en_plantel DESC, pp.numero_camiseta) AS string_agg
           FROM participan_partido pp
             JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
             JOIN persona per ON pi.id_persona = per.id_persona
             JOIN plantel pl ON pi.id_plantel = pl.id_plantel
          WHERE pp.id_partido = p.id_partido AND pl.id_equipo = itl.id_equipo) AS lista_jugadores_local,
    ( SELECT string_agg((((((((per.apellido::text || '|'::text) || per.nombre::text) || '|'::text) || COALESCE(pp.numero_camiseta::text, ''::text)) || '|'::text) || pi.rol_en_plantel) || '|'::text) || COALESCE((pi.id_plantel_integrante = p.id_capitan_visitante)::text, 'false'::text), '; '::text ORDER BY pi.rol_en_plantel DESC, pp.numero_camiseta) AS string_agg
           FROM participan_partido pp
             JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
             JOIN persona per ON pi.id_persona = per.id_persona
             JOIN plantel pl ON pi.id_plantel = pl.id_plantel
          WHERE pp.id_partido = p.id_partido AND pl.id_equipo = itv.id_equipo) AS lista_jugadores_visitante,
    ( SELECT string_agg((((((((per.apellido::text || '|'::text) || per.nombre::text) || '|'::text) || g.minuto) || '|'::text) || COALESCE(g.cuarto::text, ''::text)) || '|'::text) || g.es_autogol::text, '; '::text) AS string_agg
           FROM gol g
             JOIN participan_partido pp ON g.id_participante_partido = pp.id_participante_partido
             JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
             JOIN persona per ON pi.id_persona = per.id_persona
             JOIN plantel pl ON pi.id_plantel = pl.id_plantel
          WHERE g.id_partido = p.id_partido AND (pl.id_equipo = itl.id_equipo AND NOT g.es_autogol OR pl.id_equipo = itv.id_equipo AND g.es_autogol)) AS lista_goles_local,
    ( SELECT string_agg((((((((per.apellido::text || '|'::text) || per.nombre::text) || '|'::text) || tj.minuto) || '|'::text) || COALESCE(tj.cuarto::text, ''::text)) || '|'::text) || tj.tipo::text, '; '::text) AS string_agg
           FROM tarjeta tj
             JOIN participan_partido pp ON tj.id_participante_partido = pp.id_participante_partido
             JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
             JOIN persona per ON pi.id_persona = per.id_persona
             JOIN plantel pl ON pi.id_plantel = pl.id_plantel
          WHERE tj.id_partido = p.id_partido AND pl.id_equipo = itl.id_equipo) AS lista_tarjetas_local,
    ( SELECT string_agg((((((((per.apellido::text || '|'::text) || per.nombre::text) || '|'::text) || g.minuto) || '|'::text) || COALESCE(g.cuarto::text, ''::text)) || '|'::text) || g.es_autogol::text, '; '::text) AS string_agg
           FROM gol g
             JOIN participan_partido pp ON g.id_participante_partido = pp.id_participante_partido
             JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
             JOIN persona per ON pi.id_persona = per.id_persona
             JOIN plantel pl ON pi.id_plantel = pl.id_plantel
          WHERE g.id_partido = p.id_partido AND (pl.id_equipo = itv.id_equipo AND NOT g.es_autogol OR pl.id_equipo = itl.id_equipo AND g.es_autogol)) AS lista_goles_visitante,
    ( SELECT string_agg((((((((per.apellido::text || '|'::text) || per.nombre::text) || '|'::text) || tj.minuto) || '|'::text) || COALESCE(tj.cuarto::text, ''::text)) || '|'::text) || tj.tipo::text, '; '::text) AS string_agg
           FROM tarjeta tj
             JOIN participan_partido pp ON tj.id_participante_partido = pp.id_participante_partido
             JOIN plantel_integrante pi ON pp.id_plantel_integrante = pi.id_plantel_integrante
             JOIN persona per ON pi.id_persona = per.id_persona
             JOIN plantel pl ON pi.id_plantel = pl.id_plantel
          WHERE tj.id_partido = p.id_partido AND pl.id_equipo = itv.id_equipo) AS lista_tarjetas_visitante
   FROM partido p
     JOIN torneo t ON p.id_torneo = t.id_torneo
     JOIN inscripcion_torneo itl ON p.id_inscripcion_local = itl.id_inscripcion
     JOIN equipo el ON itl.id_equipo = el.id_equipo
     JOIN inscripcion_torneo itv ON p.id_inscripcion_visitante = itv.id_inscripcion
     JOIN equipo ev ON itv.id_equipo = ev.id_equipo
     LEFT JOIN persona per_a1 ON p.id_arbitro1 = per_a1.id_persona
     LEFT JOIN persona per_a2 ON p.id_arbitro2 = per_a2.id_persona{join_marcador};
"""

VISTA_RESUMEN = """
CREATE OR REPLACE VIEW vw_partidos_resumen AS
SELECT
    p.id_partido,
    p.id_torneo,
    p.estado_partido::text AS estado_partido,
    t.nombre    AS nombre_torneo,
    t.categoria AS categoria_torneo,
    t.genero    AS genero_torneo,
    t.division  AS division_torneo,
    p.fecha,
    p.horario,
    p.numero_fecha,
    itl.id_equipo AS id_equipo_local,
    itv.id_equipo AS id_equipo_visitante,
    el.nombre     AS equipo_local_nombre,
    ev.nombre     AS equipo_visitante_nombre,
    el.id_club    AS id_club_local,
    ev.id_club    AS id_club_visitante,
    r.marcador_local     AS goles_local,
    r.marcador_visitante AS goles_visitante,
    pen.penales_local,
    pen.penales_visitante,
    pen.total_penales > 0 AS hubo_definicion_por_penales,
    p.motivo_puntos::text AS motivo_puntos,
    p.sin_puntos,
    p.id_fixture_playoff_ronda,
    fpr.nombre AS nombre_ronda_playoff
FROM partido p
JOIN torneo t               ON t.id_torneo = p.id_torneo
JOIN inscripcion_torneo itl ON itl.id_inscripcion = p.id_inscripcion_local
JOIN equipo el              ON el.id_equipo = itl.id_equipo
JOIN inscripcion_torneo itv ON itv.id_inscripcion = p.id_inscripcion_visitante
JOIN equipo ev              ON ev.id_equipo = itv.id_equipo
LEFT JOIN LATERAL (
    SELECT r.marcador_local, r.marcador_visitante
    FROM vw_resultado_partido r
    WHERE r.id_partido = p.id_partido
) r ON TRUE
-- Tanda de penales: aparte del marcador. El lado sale de la inscripción, igual
-- que en vw_penales_partido.
LEFT JOIN LATERAL (
    SELECT
        (count(*) FILTER (WHERE pd.convertido AND pd.id_inscripcion = p.id_inscripcion_local))::integer     AS penales_local,
        (count(*) FILTER (WHERE pd.convertido AND pd.id_inscripcion = p.id_inscripcion_visitante))::integer AS penales_visitante,
        count(*)::integer AS total_penales
    FROM penal_definicion pd
    WHERE pd.id_partido = p.id_partido
) pen ON TRUE
LEFT JOIN fixture_playoff_ronda fpr ON fpr.id_fixture_playoff_ronda = p.id_fixture_playoff_ronda;
"""


def upgrade() -> None:
    # ALTER DATABASE necesita el nombre literal: se arma con la base actual para
    # que valga igual en local y en el VPS.
    op.execute("""
        DO $$
        BEGIN
            EXECUTE format('ALTER DATABASE %I SET jit = off', current_database());
        END $$;
    """)

    op.execute(_RESULTADO_CON_MARCADOR)
    op.execute(_DETALLADA.format(**_MARCADOR_NUEVO))
    op.execute(VISTA_RESUMEN)
    _grant_lectura("vw_partidos_resumen")


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS vw_partidos_resumen;")
    # La detallada vuelve a contar los goles sola y deja de depender de
    # vw_resultado_partido, que así se puede recrear sin las columnas nuevas
    # (CREATE OR REPLACE no permite quitar columnas).
    op.execute(_DETALLADA.format(**_MARCADOR_ANTERIOR))
    op.execute("DROP VIEW vw_resultado_partido;")
    op.execute(_RESULTADO_0025)
    _grant_lectura("vw_resultado_partido")
    op.execute("""
        DO $$
        BEGIN
            EXECUTE format('ALTER DATABASE %I RESET jit', current_database());
        END $$;
    """)


def _grant_lectura(vista: str) -> None:
    """Da lectura sobre la vista a los roles del proyecto, si existen en esta instancia."""
    op.execute(f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hockey_app') THEN
                GRANT SELECT ON {vista} TO hockey_app;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'hockey_readonly') THEN
                GRANT SELECT ON {vista} TO hockey_readonly;
            END IF;
        END $$;
    """)
