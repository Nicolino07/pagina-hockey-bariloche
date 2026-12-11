-- =====================================================
-- 001_enums.sql
-- Tipos ENUM normalizados del sistema
-- Convención: UPPER_SNAKE_CASE
-- =====================================================

BEGIN;

-- =====================================================
-- Género de persona
-- =====================================================
CREATE TYPE tipo_genero AS ENUM (
  'MASCULINO',
  'FEMENINO',
  'MIXTO'
);


-- =====================================================
-- Categoría deportiva
-- =====================================================
CREATE TYPE tipo_categoria AS ENUM (
  'MAYORES',
  'SUB_19',
  'SUB_16',
  'SUB_14',
  'SUB_12'
);

-- =====================================================
-- Rol de una persona
-- (puede tener varios en general, en equipo solo uno)
-- =====================================================
CREATE TYPE tipo_rol_persona AS ENUM (
  'JUGADOR',
  'DT',
  'ARBITRO',
  'ASISTENTE',
  'MEDICO',
  'PREPARADOR_FISICO',
  'DELEGADO'
);

-- ===============================================
-- Estado de un partido
-- ===============================================

CREATE TYPE tipo_estado_partido AS ENUM (
  'BORRADOR',
  'PENDIENTE',
  'TERMINADO',
  'SUSPENDIDO',
  'ANULADO',
  'REPROGRAMADO'
);

-- =====================================================
-- Tipo de tarjeta
-- =====================================================
CREATE TYPE tipo_tarjeta AS ENUM (
  'VERDE',
  'AMARILLA',
  'ROJA'
);

-- =====================================================
-- Estado de tarjeta
-- =====================================================
CREATE TYPE tipo_estado_tarjeta AS ENUM (
  'VALIDA',
  'ANULADA',
  'CORREGIDA'
);

-- =====================================================
-- Tipo de suspensión
-- =====================================================
CREATE TYPE tipo_suspension AS ENUM (
  'POR_PARTIDOS',
  'POR_FECHA'
);

-- =====================================================
-- Estado de suspensión
-- =====================================================

CREATE TYPE tipo_estado_suspension AS ENUM (
    'ACTIVA',
    'CUMPLIDA',
    'ANULADA'
);

-- =====================================================
-- Origen de la suspensión
-- =====================================================

CREATE TYPE tipo_origen_suspension AS ENUM (
    'AUTOMATICA_AMARILLAS',
    'AUTOMATICA_ROJA',
    'MANUAL'
);


-- =====================================================
-- Tipo de gol
-- =====================================================
CREATE TYPE tipo_gol AS ENUM (
  'GJ', -- Gol de jugada
  'GC', -- Gol de córner
  'GP', -- Gol de penal
  'DP'  -- Desvío penal
);

-- =====================================================
-- Estado de gol
-- =====================================================
CREATE TYPE tipo_estado_gol AS ENUM (
  'VALIDO',
  'ANULADO',
  'CORREGIDO'
);

-- =====================================================
-- Tipo de torneo
-- =====================================================
CREATE TYPE tipo_torneo AS ENUM (
  'LIGA',
  'PLAYOFF',
  'COPA'
);

-- =====================================================
-- Tipo de fase de competencia
-- =====================================================
CREATE TYPE tipo_fase AS ENUM (
  'LIGA',
  'ELIMINACION',
  'GRUPOS'
);

-- =====================================================
-- Tipo de usuario del sistema
-- =====================================================
CREATE TYPE tipo_usuario AS ENUM (
  'SUPERUSUARIO',
  'ADMIN',
  'EDITOR',
  'LECTOR',
  'ADMIN_ARBITROS'
);

-- =====================================================
-- Rol de un torneo dentro de su temporada anual
-- =====================================================
CREATE TYPE rol_torneo_temporada AS ENUM (
  'REGULAR',      -- suma a la tabla anual (Apertura, Clausura)
  'NO_COMPUTA',   -- pertenece a la temporada pero no suma (copas, relampagos)
  'FINAL_ANUAL'   -- playoff por el campeon del anio, se siembra desde la anual
);

-- =====================================================
-- Motivo de una entrega de puntos (walkover), migración 0045
-- =====================================================
CREATE TYPE tipo_motivo_puntos AS ENUM (
  'NO_PRESENTO_LOCAL',
  'NO_PRESENTO_VISITANTE',
  'NO_PRESENTARON_AMBOS',
  'DESCALIFICADO_LOCAL',
  'DESCALIFICADO_VISITANTE',
  'OTRO'
);

COMMIT;
