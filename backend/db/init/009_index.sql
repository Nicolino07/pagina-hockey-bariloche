

-- =====================================================
-- 009_indexes.sql
-- Índices del sistema (performance + reglas de negocio)
-- =====================================================

BEGIN;

-- =====================================================
-- CLUB
-- =====================================================
-- Búsquedas por ubicación
CREATE INDEX idx_club_provincia
ON club (provincia);

CREATE INDEX idx_club_ciudad
ON club (ciudad);

-- =====================================================
-- EQUIPO
-- =====================================================
CREATE INDEX idx_equipo_club
ON equipo (id_club);

CREATE INDEX idx_equipo_categoria_genero
ON equipo (categoria, genero);

-- =====================================================
-- PERSONA
-- =====================================================
CREATE INDEX idx_persona_apellido_nombre
ON persona (apellido, nombre);

CREATE INDEX idx_persona_documento
ON persona (documento);

-- =====================================================
-- PERSONA_ROL
-- =====================================================
CREATE INDEX idx_persona_rol_persona
ON persona_rol (id_persona);

CREATE INDEX idx_persona_rol_rol
ON persona_rol (rol);

-- Roles vigentes
CREATE INDEX idx_persona_rol_activo
ON persona_rol (id_persona, rol)
WHERE fecha_hasta IS NULL;

-- =====================================================
-- FICHAJE_ROL
-- =====================================================
-- FK lookups
CREATE INDEX idx_fichaje_persona
ON fichaje_rol (id_persona);

CREATE INDEX idx_fichaje_club
ON fichaje_rol (id_club);

CREATE INDEX idx_fichaje_rol
ON fichaje_rol (rol);

-- Fichajes activos (consultas más comunes)
CREATE INDEX idx_fichaje_activo
ON fichaje_rol (id_persona, id_club, rol)
WHERE activo = TRUE AND fecha_fin IS NULL;

-- =====================================================
-- PLANTEL
-- =====================================================
CREATE INDEX idx_plantel_equipo
ON plantel (id_equipo);

CREATE INDEX idx_plantel_activo
ON plantel (id_equipo)
WHERE activo = TRUE;

-- =====================================================
-- PLANTEL_INTEGRANTE
-- =====================================================
CREATE INDEX idx_plantel_integrante_plantel
ON plantel_integrante (id_plantel);

CREATE INDEX idx_plantel_integrante_persona
ON plantel_integrante (id_persona);

-- =====================================================
-- INSCRIPCION_TORNEO
-- =====================================================
CREATE INDEX idx_inscripcion_torneo
ON inscripcion_torneo (id_torneo);

CREATE INDEX idx_inscripcion_equipo
ON inscripcion_torneo (id_equipo);

-- =====================================================
-- FASE
-- =====================================================
CREATE INDEX idx_fase_torneo
ON fase (id_torneo);

CREATE INDEX idx_fase_orden
ON fase (id_torneo, orden);

-- =====================================================
-- PARTIDO
-- =====================================================
CREATE INDEX idx_partido_torneo_fecha
ON partido (id_torneo, fecha);

CREATE INDEX idx_partido_fase
ON partido (id_fase);

CREATE INDEX idx_partido_estado
ON partido (estado_partido);

-- =====================================================
-- PARTICIPAN_PARTIDO
-- =====================================================
CREATE INDEX idx_participan_partido
ON participan_partido (id_partido);

CREATE INDEX idx_participan_jugador
ON participan_partido (id_plantel_integrante);

-- =====================================================
-- GOL
-- =====================================================
CREATE INDEX idx_gol_partido
ON gol (id_partido);

CREATE INDEX idx_gol_participante
ON gol (id_participante_partido);

-- =====================================================
-- TARJETA
-- =====================================================
CREATE INDEX idx_tarjeta_partido
ON tarjeta (id_partido);

CREATE INDEX idx_tarjeta_participante
ON tarjeta (id_participante_partido);

CREATE INDEX idx_tarjeta_tipo
ON tarjeta (tipo);

-- =====================================================
-- SUSPENSION
-- =====================================================
CREATE INDEX idx_suspension_persona
ON suspension (id_persona);

CREATE INDEX idx_suspension_torneo
ON suspension (id_torneo);

CREATE INDEX idx_suspension_estado
ON suspension (estado_suspension);

CREATE INDEX idx_suspension_partido_a_cumplir
ON suspension (id_partido_a_cumplir);

-- =====================================================
-- POSICION
-- =====================================================
CREATE INDEX idx_posicion_torneo
ON posicion (id_torneo);

-- =====================================================
-- USUARIO
-- =====================================================
CREATE INDEX idx_usuario_activo
ON usuario (activo);

-- =====================================================
-- REFRESH_TOKEN
-- =====================================================

CREATE INDEX idx_refresh_token_hash
ON refresh_token (token_hash);

CREATE INDEX idx_refresh_token_usuario
ON refresh_token (id_usuario);

CREATE INDEX idx_refresh_token_expires
ON refresh_token (expires_at);

-- =====================================================
-- FIXTURE
-- =====================================================
CREATE INDEX idx_fixture_fecha_torneo
ON fixture_fecha (id_torneo);

-- =====================================================
-- TEMPORADA
-- =====================================================
-- division es nullable y dos NULL no colisionan en un UNIQUE plano: con
-- COALESCE la unicidad vale tambien para las categorias sin division.
CREATE UNIQUE INDEX uq_temporada_anio_categoria
ON temporada (anio, categoria, genero, COALESCE(division, ''))
WHERE borrado_en IS NULL;

CREATE INDEX ix_torneo_id_temporada
ON torneo (id_temporada);

CREATE INDEX ix_torneo_temporada_rol
ON torneo (id_temporada, rol_en_temporada)
WHERE id_temporada IS NOT NULL;

-- =====================================================
-- PENALES Y ENTREGA DE PUNTOS (migraciones 0044 y 0045)
-- =====================================================
CREATE INDEX IF NOT EXISTS idx_penal_definicion_partido
    ON penal_definicion (id_partido);
CREATE INDEX IF NOT EXISTS idx_penal_definicion_inscripcion
    ON penal_definicion (id_inscripcion);
CREATE INDEX IF NOT EXISTS idx_penal_definicion_participante
    ON penal_definicion (id_participante_partido);
CREATE INDEX IF NOT EXISTS idx_partido_motivo_puntos
    ON partido (motivo_puntos) WHERE motivo_puntos IS NOT NULL;

-- =====================================================
-- JIT apagado (migración 0051)
-- vw_partidos_detallados supera jit_above_cost y en producción Postgres
-- pasaba más tiempo compilándola (0,9 s) que ejecutándola (87 ms). En una
-- base de este tamaño el JIT nunca compensa.
-- =====================================================
DO $$
BEGIN
    EXECUTE format('ALTER DATABASE %I SET jit = off', current_database());
END $$;

-- =====================================================
-- Fotos de noticias (migración 0052)
-- La limpieza nocturna busca las marcadas para borrar y las subidas que nunca
-- se vincularon a una noticia.
-- =====================================================
CREATE INDEX IF NOT EXISTS idx_media_marcada ON media (borrado_en) WHERE borrado_en IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_media_sin_noticia ON media (creado_en)
    WHERE id_noticia IS NULL AND borrado_en IS NULL;

-- =====================================================
-- Noticia fijada en portada (migración 0053): una sola a la vez. Una vencida
-- ocupa el lugar hasta que se fija otra (fijar desfija las demás).
-- =====================================================
CREATE UNIQUE INDEX IF NOT EXISTS uq_noticias_una_fijada
    ON noticias ((true)) WHERE fijada_en IS NOT NULL;

COMMIT;
