-- =====================================================
-- 002_tables.sql
-- Creación de tablas base del sistema 
-- =====================================================

BEGIN;

-- ======================
-- CLUB
-- ======================

CREATE TABLE IF NOT EXISTS club (
    id_club        INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre         VARCHAR(100) NOT NULL CHECK (nombre <> ''),
    provincia      VARCHAR(100) NOT NULL CHECK (provincia <> ''),
    ciudad         VARCHAR(100) NOT NULL CHECK (ciudad <> ''),
    direccion      VARCHAR(200),
    telefono       VARCHAR(20),
    email          VARCHAR(100),

    creado_en       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en  TIMESTAMP DEFAULT NULL,
    borrado_en      TIMESTAMP DEFAULT NULL,
    creado_por      VARCHAR(100),
    actualizado_por VARCHAR(100),

    CONSTRAINT club_unq_nombre_ciudad UNIQUE (nombre, ciudad)
);

-- ======================
-- EQUIPO
-- ======================

CREATE TABLE IF NOT EXISTS equipo (
    id_equipo      INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre         VARCHAR(100) NOT NULL CHECK (nombre <> ''),
    id_club        INT NOT NULL 
        REFERENCES club(id_club) ON UPDATE CASCADE ON DELETE RESTRICT,
    categoria      tipo_categoria NOT NULL,
    division       VARCHAR(30) DEFAULT NULL,
    genero         tipo_genero NOT NULL,

    creado_en      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP DEFAULT NULL,
    borrado_en      TIMESTAMP DEFAULT NULL,
    creado_por     VARCHAR(100),
    actualizado_por VARCHAR(100),

    CONSTRAINT equipo_unq_club_categoria UNIQUE (id_club, nombre, categoria, division, genero)
);

-- ======================
-- PERSONA
-- ======================

CREATE TABLE IF NOT EXISTS persona (
    id_persona       INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    documento        INT UNIQUE CHECK (documento > 0),
    nombre           VARCHAR(100) NOT NULL CHECK (nombre <> ''),
    apellido         VARCHAR(100) NOT NULL CHECK (apellido <> ''),
    fecha_nacimiento DATE,
    genero           tipo_genero NOT NULL,
    telefono         VARCHAR(20),
    email            VARCHAR(100),
    direccion        VARCHAR(200),

    creado_en        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en   TIMESTAMP DEFAULT NULL,
    borrado_en       TIMESTAMP DEFAULT NULL,
    creado_por       VARCHAR(100),
    actualizado_por  VARCHAR(100)
);

-- ======================
-- PERSONA_ROL
-- ======================

CREATE TABLE IF NOT EXISTS persona_rol (
    id_persona_rol INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_persona     INT NOT NULL
        REFERENCES persona(id_persona) ON UPDATE CASCADE ON DELETE CASCADE,
    rol            tipo_rol_persona NOT NULL,
    fecha_desde    DATE NOT NULL DEFAULT CURRENT_DATE,
    fecha_hasta    DATE,

    creado_en      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP DEFAULT NULL,
    creado_por     VARCHAR(100),
    actualizado_por VARCHAR(100),

    CHECK (fecha_hasta IS NULL OR fecha_hasta > fecha_desde)
);

-- ======================
-- FICHAJE_ROL
-- ======================
CREATE TABLE IF NOT EXISTS fichaje_rol (
    id_fichaje_rol INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    
    id_persona INT NOT NULL 
        REFERENCES persona(id_persona) ON UPDATE CASCADE ON DELETE CASCADE,
    id_club INT NOT NULL 
        REFERENCES club(id_club) ON UPDATE CASCADE ON DELETE RESTRICT,

    id_persona_rol INT NOT NULL
        REFERENCES persona_rol(id_persona_rol) ON UPDATE CASCADE ON DELETE RESTRICT,

    rol tipo_rol_persona NOT NULL,
    
    fecha_inicio DATE NOT NULL DEFAULT CURRENT_DATE,
    fecha_fin DATE,
    
    activo BOOLEAN DEFAULT TRUE,
    
    creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP DEFAULT NULL,
    borrado_en TIMESTAMP DEFAULT NULL,
    creado_por VARCHAR(100),
    actualizado_por VARCHAR(100),
    
    CONSTRAINT chk_fichaje_fechas_validas
        CHECK (fecha_fin IS NULL OR fecha_fin >= fecha_inicio),

    CONSTRAINT chk_fichaje_activo_fecha_fin
        CHECK (
            (activo = TRUE AND fecha_fin IS NULL)
            OR
            (activo = FALSE AND fecha_fin IS NOT NULL)
        )

);


    -- Una persona NO puede tener el mismo rol activo en dos clubes distintos.
    -- Excepción: el cuerpo técnico (DT, ARBITRO, ASISTENTE, MEDICO,
    -- PREPARADOR_FISICO) puede estar fichado en varios clubes a la vez.
CREATE UNIQUE INDEX unq_persona_rol_activo_uniclub
ON fichaje_rol (id_persona, rol)
WHERE activo = TRUE
  AND fecha_fin IS NULL
  AND rol NOT IN ('DT', 'ARBITRO', 'ASISTENTE', 'MEDICO', 'PREPARADOR_FISICO');

-- Una persona NO puede repetir el mismo rol activo en el mismo club
CREATE UNIQUE INDEX unq_persona_club_rol_activo
ON fichaje_rol (id_persona, id_club, rol)
WHERE activo = TRUE;

COMMENT ON INDEX unq_persona_rol_activo_uniclub IS
'Evita que una persona tenga el mismo rol activo en más de un club (no aplica al cuerpo técnico)';

COMMENT ON INDEX unq_persona_club_rol_activo IS
'Evita duplicar rol activo para una persona dentro del mismo club';

-- ======================
-- PLANTEL
-- ======================

CREATE TABLE IF NOT EXISTS plantel (
    id_plantel      INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_equipo       INT NOT NULL
        REFERENCES equipo(id_equipo) ON UPDATE CASCADE ON DELETE RESTRICT,

    -- Torneo de la nómina. NULL = plantel histórico anterior a la migración
    -- 0033 (se sigue usando como fallback, ver app/services/plantel_resolver.py).
    -- El FK se agrega más abajo con un ALTER, porque `torneo` se crea después
    -- que esta tabla.
    id_torneo       INT,

    -- IDENTIFICACIÓN
    nombre          VARCHAR(100) NOT NULL CHECK (nombre <> ''),
    -- '2024' o '2024-2025'. Se deriva del torneo cuando hay id_torneo, así que
    -- en la práctica solo la llevan los planteles históricos.
    temporada       VARCHAR(10),

    -- DESCRIPCIÓN (OPCIONAL)
    descripcion     TEXT,

    -- TEMPORALIDAD
    fecha_apertura  DATE DEFAULT CURRENT_DATE NOT NULL,
    fecha_cierre    DATE,

    -- ESTADO Y JERARQUÍA
    activo          BOOLEAN DEFAULT TRUE NOT NULL,

    creado_en       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en  TIMESTAMP DEFAULT NULL,
    borrado_en      TIMESTAMP DEFAULT NULL,
    creado_por      VARCHAR(100),
    actualizado_por VARCHAR(100),

    -- CONSTRAINTS
    CONSTRAINT chk_plantel_temporada_formato
        CHECK (temporada IS NULL OR temporada ~ '^[0-9]{4}(-[0-9]{4})?$'),

    CONSTRAINT chk_plantel_fechas_validas
        CHECK (fecha_cierre IS NULL OR fecha_cierre >= fecha_apertura),

    CONSTRAINT chk_plantel_cierre_si_inactivo
        CHECK (activo = TRUE OR fecha_cierre IS NOT NULL)
);

CREATE INDEX ix_plantel_id_torneo ON plantel (id_torneo);

-- Un plantel por (equipo, torneo). Un equipo puede tener N planteles activos
-- simultáneos, uno por cada torneo que juega.
CREATE UNIQUE INDEX uq_plantel_equipo_torneo
ON plantel (id_equipo, id_torneo)
WHERE id_torneo IS NOT NULL AND borrado_en IS NULL;

-- El bucket histórico conserva las reglas viejas: una temporada por equipo...
CREATE UNIQUE INDEX uq_plantel_legacy_equipo_temporada
ON plantel (id_equipo, temporada)
WHERE id_torneo IS NULL AND borrado_en IS NULL;

-- ...y un solo activo por equipo, lo que hace determinista el fallback.
CREATE UNIQUE INDEX uq_plantel_legacy_activo
ON plantel (id_equipo)
WHERE id_torneo IS NULL AND activo = true AND borrado_en IS NULL;

-- ======================
-- PLANTEL_INTEGRANTE
-- ======================

CREATE TABLE IF NOT EXISTS plantel_integrante (
    id_plantel_integrante INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_plantel            INT NOT NULL 
        REFERENCES plantel(id_plantel) ON UPDATE CASCADE ON DELETE RESTRICT,
    id_persona            INT NOT NULL 
        REFERENCES persona(id_persona) ON UPDATE CASCADE ON DELETE RESTRICT,
    id_fichaje_rol INT 
        REFERENCES fichaje_rol(id_fichaje_rol) ON UPDATE CASCADE ON DELETE SET NULL,
    rol_en_plantel        tipo_rol_persona NOT NULL,
    numero_camiseta       INT CHECK (numero_camiseta > 0),
    fecha_alta            DATE NOT NULL DEFAULT CURRENT_DATE,
    fecha_baja            DATE,

    creado_en             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en        TIMESTAMP DEFAULT NULL,
    creado_por            VARCHAR(100),
    actualizado_por       VARCHAR(100),


    
    CONSTRAINT unq_plantel_jugador UNIQUE (id_plantel, id_persona)
);

-- ======================
-- TEMPORADA
-- ======================

CREATE TABLE IF NOT EXISTS temporada (
    id_temporada    INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre          VARCHAR(100) NOT NULL CHECK (nombre <> ''),
    anio            INT NOT NULL CHECK (anio BETWEEN 1900 AND 2200),
    categoria       tipo_categoria NOT NULL,
    division        VARCHAR(30) DEFAULT NULL,
    genero          tipo_genero NOT NULL,
    activa          BOOLEAN NOT NULL DEFAULT TRUE,

    creado_en       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en  TIMESTAMP DEFAULT NULL,
    borrado_en      TIMESTAMP DEFAULT NULL,
    creado_por      VARCHAR(100),
    actualizado_por VARCHAR(100)
);


-- ======================
-- TORNEO
-- ======================

CREATE TABLE IF NOT EXISTS torneo (
    id_torneo       INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre          VARCHAR(100) NOT NULL CHECK (nombre <> ''),
    categoria       tipo_categoria NOT NULL,
    division        VARCHAR(30) DEFAULT NULL,
    genero          tipo_genero NOT NULL,
    tipo            tipo_torneo NOT NULL DEFAULT 'LIGA',
    fecha_inicio    DATE DEFAULT CURRENT_DATE,
    fecha_fin       DATE CHECK (fecha_fin IS NULL OR fecha_fin >= fecha_inicio),
    activo          BOOLEAN DEFAULT TRUE,

    -- Marca si el torneo aplica la Regla 1 de designación de árbitros
    -- (bloquea árbitros con rol activo en un club del partido).
    es_competitiva  BOOLEAN NOT NULL DEFAULT TRUE,

    -- Vincula un playoff/copa con su torneo base (liga regular)
    torneo_base_id  INT DEFAULT NULL
        REFERENCES torneo(id_torneo) ON DELETE SET NULL,

    -- Agrupacion anual (apertura + clausura). Eje separado de torneo_base_id:
    -- ese vincula un playoff con la liga de la que hereda nomina; este dice a
    -- que anio pertenece el torneo y si suma a la tabla anual.
    id_temporada    INT DEFAULT NULL
        REFERENCES temporada(id_temporada) ON DELETE SET NULL,
    rol_en_temporada rol_torneo_temporada DEFAULT NULL,
    CONSTRAINT chk_torneo_rol_requiere_temporada
        CHECK (rol_en_temporada IS NULL OR id_temporada IS NOT NULL),

    creado_en       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en  TIMESTAMP DEFAULT NULL,
    borrado_en      TIMESTAMP DEFAULT NULL,
    creado_por      VARCHAR(100),
    actualizado_por VARCHAR(100),

    CONSTRAINT torneo_unq_nombre_categoria UNIQUE (nombre, categoria, genero)
);

-- FK de plantel hacia torneo. Va acá y no en la definición de `plantel` porque
-- esa tabla se crea antes que `torneo`.
ALTER TABLE plantel
    ADD CONSTRAINT fk_plantel_torneo
        FOREIGN KEY (id_torneo) REFERENCES torneo(id_torneo)
        ON UPDATE CASCADE ON DELETE RESTRICT;

-- ======================
-- INSCRIPCION_TORNEO
-- ======================

CREATE TABLE IF NOT EXISTS inscripcion_torneo (
    id_inscripcion  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_equipo       INT NOT NULL 
        REFERENCES equipo(id_equipo) ON UPDATE CASCADE ON DELETE RESTRICT,
    id_torneo       INT NOT NULL 
        REFERENCES torneo(id_torneo) ON UPDATE CASCADE ON DELETE RESTRICT,
    fecha_inscripcion DATE DEFAULT CURRENT_DATE,
    fecha_baja      TIMESTAMP DEFAULT NULL,


    creado_en       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en  TIMESTAMP DEFAULT NULL,
    creado_por      VARCHAR(100),
    actualizado_por VARCHAR(100),

    CONSTRAINT unq_equipo_torneo UNIQUE (id_equipo, id_torneo)
);


-- ======================
-- FASE
-- ======================

CREATE TABLE IF NOT EXISTS fase (
    id_fase       INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_torneo     INT NOT NULL 
        REFERENCES torneo(id_torneo) ON UPDATE CASCADE ON DELETE CASCADE,
    nombre        VARCHAR(50) NOT NULL CHECK (nombre <> ''),
    tipo          tipo_fase NOT NULL,
    orden         INT,
    fecha_inicio  DATE,
    fecha_fin     DATE,

    creado_en     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en TIMESTAMP DEFAULT NULL,
    borrado_en      TIMESTAMP DEFAULT NULL,
    creado_por    VARCHAR(100),
    actualizado_por VARCHAR(100)
);

-- ======================
-- PARTIDO 
-- ======================

CREATE TABLE IF NOT EXISTS partido (
    id_partido     INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_torneo      INT NOT NULL 
        REFERENCES torneo(id_torneo) ON UPDATE CASCADE ON DELETE CASCADE,
    id_fase        INT 
        REFERENCES fase(id_fase) ON UPDATE CASCADE ON DELETE SET NULL,
    
    fecha          DATE DEFAULT CURRENT_DATE,
    horario        TIME,

    -- Inscripción: opcional. Se deriva de equipo + torneo cuando hace falta.
    -- (Unificación partido/fixture: los programados y placeholders no la tienen.)
    id_inscripcion_local INT
        REFERENCES inscripcion_torneo(id_inscripcion) ON DELETE RESTRICT,
    id_inscripcion_visitante INT
        REFERENCES inscripcion_torneo(id_inscripcion) ON DELETE RESTRICT,

    -- Equipos (referencia directa; nullable para placeholders de playoff)
    id_equipo_local     INT REFERENCES equipo(id_equipo) ON DELETE RESTRICT,
    id_equipo_visitante INT REFERENCES equipo(id_equipo) ON DELETE RESTRICT,
    placeholder_local     VARCHAR(100),
    placeholder_visitante VARCHAR(100),

    -- Agrupación del calendario (jornada / ronda de playoff).
    -- Los FK se agregan en 003_tables_extra.sql (esas tablas se crean después).
    id_fixture_fecha INT,
    id_fixture_playoff_ronda INT,

    -- Estructura del cuadro de playoff (ver migración 0048). La llave es la
    -- posición fija del partido en su ronda (ida y vuelta comparten llave); el
    -- origen de cada lado es la llave de la ronda origen de la que sale ese
    -- equipo. NULL = equipo fijo (primera ronda o bye).
    numero_llave           SMALLINT,
    es_vuelta              BOOLEAN NOT NULL DEFAULT FALSE,
    origen_local_llave     SMALLINT,
    origen_visitante_llave SMALLINT,

    -- Arbitraje
    id_arbitro1    INT REFERENCES persona(id_persona) ON DELETE SET NULL,
    id_arbitro2    INT REFERENCES persona(id_persona) ON DELETE SET NULL,
    
    -- Capitanes
    id_capitan_local INT REFERENCES plantel_integrante(id_plantel_integrante) ON DELETE SET NULL,
    id_capitan_visitante INT REFERENCES plantel_integrante(id_plantel_integrante) ON DELETE SET NULL,
    
    -- Jueces de mesa
    juez_mesa_local     VARCHAR(100),
    juez_mesa_visitante VARCHAR(100),
    
    -- Ubicación y observaciones
    ubicacion      VARCHAR(200),
    observaciones  VARCHAR(1000),
    numero_fecha   INT DEFAULT NULL,

    estado_partido tipo_estado_partido DEFAULT 'BORRADOR',

    -- Resultado manual (solo para categorías sin desglose de goles, ej. SUB_12)
    goles_local_manual      INT DEFAULT NULL CHECK (goles_local_manual >= 0),
    goles_visitante_manual  INT DEFAULT NULL CHECK (goles_visitante_manual >= 0),

    -- Goles por defecto (walkover / partido perdido administrativamente)
    goles_por_defecto_local     INT DEFAULT NULL,
    goles_por_defecto_visitante INT DEFAULT NULL,

    -- Entrega de puntos (migración 0045): el motivo se publica, la descripción
    -- es interna. sin_puntos = ninguno de los dos suma (no se presentaron).
    motivo_puntos      tipo_motivo_puntos,
    descripcion_puntos VARCHAR(500),
    sin_puntos         BOOLEAN NOT NULL DEFAULT FALSE,

    -- Auditoría
    creado_en       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en  TIMESTAMP DEFAULT NULL,
    creado_por      VARCHAR(100),
    actualizado_por VARCHAR(100),

    -- Constraints

    CONSTRAINT chk_arbitros_distintos CHECK (
        id_arbitro1 IS NULL
        OR id_arbitro2 IS NULL
        OR id_arbitro1 <> id_arbitro2
    ),
    CONSTRAINT chk_capitanes_distintos CHECK (
        id_capitan_local IS NULL
        OR id_capitan_visitante IS NULL
        OR id_capitan_local <> id_capitan_visitante
    ),
    CONSTRAINT chk_goles_defecto_local_no_negativo CHECK (
        goles_por_defecto_local IS NULL OR goles_por_defecto_local >= 0
    ),
    CONSTRAINT chk_goles_defecto_visitante_no_negativo CHECK (
        goles_por_defecto_visitante IS NULL OR goles_por_defecto_visitante >= 0
    ),
    -- sin_puntos solo tiene sentido dentro de una entrega de puntos.
    CONSTRAINT chk_partido_sin_puntos_con_motivo CHECK (
        NOT sin_puntos OR motivo_puntos IS NOT NULL
    )

);

-- Restriccion partido unico. 
CREATE UNIQUE INDEX partido_unq_equipo_fecha
ON partido (
    id_torneo,
    fecha,
    LEAST(id_inscripcion_local, id_inscripcion_visitante),
    GREATEST(id_inscripcion_local, id_inscripcion_visitante)
);


-- ======================
-- PARTICIPAN_PARTIDO
-- ======================

CREATE TABLE IF NOT EXISTS participan_partido (
    id_participante_partido INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_partido              INT NOT NULL 
        REFERENCES partido(id_partido) ON DELETE CASCADE,
    id_plantel_integrante   INT NOT NULL 
        REFERENCES plantel_integrante(id_plantel_integrante) ON DELETE CASCADE,
    numero_camiseta         INT CHECK (numero_camiseta > 0),
    -- Auditoría
    creado_en               TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en          TIMESTAMP DEFAULT NULL,
    creado_por              VARCHAR(100),
    actualizado_por         VARCHAR(100),

    CONSTRAINT unq_jugador_partido UNIQUE (id_partido, id_plantel_integrante)
);

-- ======================
-- GOL
-- ======================

CREATE TABLE IF NOT EXISTS gol (
    id_gol                  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_partido              INT NOT NULL 
        REFERENCES partido(id_partido) ON DELETE CASCADE,
    id_participante_partido INT NOT NULL 
        REFERENCES participan_partido(id_participante_partido) ON DELETE CASCADE,
    
    minuto                  INT CHECK (minuto >= 0),
    cuarto                  INT CHECK (cuarto BETWEEN 1 AND 4),
    referencia_gol          tipo_gol,
    es_autogol              BOOLEAN DEFAULT FALSE,
    
    -- Anulación (ej: por VAR)
    estado_gol             tipo_estado_gol NOT NULL DEFAULT 'VALIDO',
    motivo_anulacion        VARCHAR(500),

    creado_en               TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en          TIMESTAMP DEFAULT NULL,
    creado_por              VARCHAR(100),
    actualizado_por         VARCHAR(100)
);

-- ======================
-- TARJETA
-- ======================

CREATE TABLE IF NOT EXISTS tarjeta (
    id_tarjeta              INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_partido              INT NOT NULL 
        REFERENCES partido(id_partido) ON DELETE CASCADE,
    id_participante_partido INT NOT NULL 
        REFERENCES participan_partido(id_participante_partido) ON DELETE CASCADE,
    
    tipo                    tipo_tarjeta NOT NULL,
    minuto                  INT,
    cuarto                  INT CHECK (cuarto BETWEEN 1 AND 4),
    observaciones           VARCHAR(500),
    
    -- Revisión/apelación

    estado_tarjeta          tipo_estado_tarjeta NOT NULL DEFAULT 'VALIDA',

    revisada                BOOLEAN DEFAULT FALSE,
    revisada_por            VARCHAR(100),
    revisada_en             TIMESTAMP,
    decision_revision       VARCHAR(200),

    creado_en               TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en          TIMESTAMP DEFAULT NULL,
    creado_por              VARCHAR(100),
    actualizado_por         VARCHAR(100)
);

-- ======================
-- SUSPENSION
-- ======================

CREATE TABLE IF NOT EXISTS suspension (
    id_suspension           INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_persona              INT NOT NULL
        REFERENCES persona(id_persona),
    -- Opcional: una suspensión manual puede no tener torneo de origen
    -- (ej. sanción disciplinaria general de la persona, no ligada a una competencia).
    id_torneo               INT
        REFERENCES torneo(id_torneo),
    -- Alcance por rol: solo tiene sentido cuando id_torneo es NULL (global).
    -- NULL = todos los roles; array explícito = restringe a esos roles.
    roles_afectados         tipo_rol_persona[],
    id_partido_origen       INT
        REFERENCES partido(id_partido),
    id_partido_a_cumplir    INT
        REFERENCES partido(id_partido) ON DELETE SET NULL,

    origen                  tipo_origen_suspension NOT NULL DEFAULT 'MANUAL',
    tipo_suspension         tipo_suspension NOT NULL,
    motivo                  VARCHAR(500) NOT NULL CHECK (motivo <> ''),

    fechas_suspension       INT CHECK (fechas_suspension > 0),
    fecha_fin_suspension    DATE,

    cumplidas               INT NOT NULL DEFAULT 0 CHECK (cumplidas >= 0),
    -- ID de los partidos cumplidos como suspension
    partidos_cumplidos      INT[],

    estado_suspension       tipo_estado_suspension NOT NULL DEFAULT 'ACTIVA',
    anulada_en              TIMESTAMP,
    anulada_por             VARCHAR(100),
    motivo_anulacion        VARCHAR(500),

    creado_en               TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en          TIMESTAMP DEFAULT NULL,
    creado_por              VARCHAR(100),
    actualizado_por         VARCHAR(100),

    -- Validaciones
    CHECK (
        (tipo_suspension = 'POR_PARTIDOS' AND fechas_suspension IS NOT NULL)
        OR
        (tipo_suspension = 'POR_FECHA' AND fecha_fin_suspension IS NOT NULL)
    ),
    CHECK (cumplidas <= COALESCE(fechas_suspension, 0)),
    CONSTRAINT chk_suspension_roles_solo_global
        CHECK (roles_afectados IS NULL OR id_torneo IS NULL)
);

-- ======================
-- POSICION
-- ======================

CREATE TABLE IF NOT EXISTS posicion (
    id_posicion          INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_torneo            INT NOT NULL 
        REFERENCES torneo(id_torneo),
    id_equipo            INT NOT NULL 
        REFERENCES equipo(id_equipo),
    
    -- Estadísticas
    puntos               INT DEFAULT 0 CHECK (puntos >= 0),
    partidos_jugados     INT DEFAULT 0 CHECK (partidos_jugados >= 0),
    ganados              INT DEFAULT 0 CHECK (ganados >= 0),
    empatados            INT DEFAULT 0 CHECK (empatados >= 0),
    perdidos             INT DEFAULT 0 CHECK (perdidos >= 0),
    goles_a_favor        INT DEFAULT 0 CHECK (goles_a_favor >= 0),
    goles_en_contra      INT DEFAULT 0 CHECK (goles_en_contra >= 0),
    
    -- Campo calculado
    diferencia_gol       INT GENERATED ALWAYS AS (goles_a_favor - goles_en_contra) STORED,

    -- Auditoría
    creado_en            TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en       TIMESTAMP DEFAULT NULL,
    creado_por           VARCHAR(100),
    actualizado_por      VARCHAR(100),

    CONSTRAINT posicion_unq_torneo_equipo UNIQUE (id_torneo, id_equipo)
);

COMMIT;
