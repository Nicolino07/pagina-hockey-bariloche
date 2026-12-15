-- =====================================================
-- 003_tables_extra.sql
-- Tablas de seguridad, auditoría y fixture (CORREGIDA)
-- =====================================================

BEGIN;


-- ================================================
-- USUARIO
-- ================================================

CREATE TABLE IF NOT EXISTS usuario (
    id_usuario        INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username          VARCHAR(50) NOT NULL UNIQUE CHECK (username <> ''),
    email             VARCHAR(100) NOT NULL UNIQUE 
        CHECK (email ~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}$'),
    password_hash     TEXT NOT NULL CHECK (password_hash <> ''),
    tipo               tipo_usuario NOT NULL DEFAULT 'LECTOR',
    activo            BOOLEAN NOT NULL DEFAULT TRUE,

    intentos_fallidos INT NOT NULL DEFAULT 0 CHECK (intentos_fallidos >= 0),
    bloqueado_hasta   TIMESTAMP,
    ultimo_login      TIMESTAMP,

    creado_en         TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en    TIMESTAMP DEFAULT NULL,
    borrado_en        TIMESTAMP DEFAULT NULL,
    creado_por        VARCHAR(100),
    actualizado_por   VARCHAR(100),

    CONSTRAINT chk_usuario_bloqueo CHECK (
        bloqueado_hasta IS NULL OR bloqueado_hasta > creado_en
    )
);


-- ================================================
-- REFRESH TOKEN
-- ================================================

CREATE TABLE IF NOT EXISTS refresh_token (
    id_refresh_token INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario       INT NOT NULL
        REFERENCES usuario(id_usuario) ON DELETE CASCADE,
    token_hash       TEXT NOT NULL CHECK (token_hash <> ''),
    expires_at       TIMESTAMP NOT NULL,
    revoked          BOOLEAN NOT NULL DEFAULT FALSE,
    revoked_at       TIMESTAMP,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    -- Login original: se arrastra en cada rotación para medir el tope
    -- absoluto de sesión (ver session_max_hours) desde el login real.
    session_started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by_ip    INET,
    user_agent       TEXT,

    CONSTRAINT chk_expires_future CHECK (expires_at > created_at)
);

-- ================================================
-- FIXTURE_FECHA
-- ================================================

CREATE TABLE IF NOT EXISTS fixture_fecha (
    id_fixture_fecha INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_torneo        INT NOT NULL
        REFERENCES torneo(id_torneo) ON DELETE CASCADE,
    numero_fecha     INT NOT NULL CHECK (numero_fecha > 0),
    rueda            VARCHAR(10) NOT NULL DEFAULT 'ida' CHECK (rueda IN ('ida', 'vuelta')),
    fecha_programada DATE,

    id_equipo_descansa INT REFERENCES equipo(id_equipo) ON DELETE SET NULL,

    creado_en        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    creado_por       VARCHAR(100),
    actualizado_en   TIMESTAMP DEFAULT NULL,
    actualizado_por  VARCHAR(100),

    CONSTRAINT unq_fixture_fecha UNIQUE (id_torneo, rueda, numero_fecha)
);


-- ================================================
-- FIXTURE_PLAYOFF_RONDA
-- Copas o formato eliminicion
-- ================================================

CREATE TABLE IF NOT EXISTS fixture_playoff_ronda (
    id_fixture_playoff_ronda INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_torneo                INT NOT NULL REFERENCES torneo(id_torneo) ON DELETE CASCADE,
    nombre                   VARCHAR(100) NOT NULL,
    orden                    INT NOT NULL,
    ida_y_vuelta             BOOLEAN NOT NULL DEFAULT FALSE,
    es_tercer_puesto         BOOLEAN NOT NULL DEFAULT FALSE,
    -- De qué ronda salen los equipos de esta ronda; con toma_perdedor, los
    -- perdedores en vez de los ganadores (3er puesto).
    id_ronda_origen          INT REFERENCES fixture_playoff_ronda(id_fixture_playoff_ronda) ON DELETE SET NULL,
    toma_perdedor            BOOLEAN NOT NULL DEFAULT FALSE,

    creado_en                TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    creado_por               VARCHAR(100),

    CONSTRAINT unq_playoff_ronda UNIQUE (id_torneo, orden)
);

-- ================================================
-- FIXTURE (agrupación del calendario)
-- El "partido programado" es un `partido` (tabla única); acá quedan solo las
-- estructuras de agrupación (fixture_fecha, fixture_playoff_ronda).
-- ================================================

-- Unificación partido/fixture: FK de agrupación en partido hacia el calendario.
-- Se agregan acá porque fixture_fecha / fixture_playoff_ronda se crean en este archivo.
ALTER TABLE partido
    ADD CONSTRAINT fk_partido_fixture_fecha
        FOREIGN KEY (id_fixture_fecha)
        REFERENCES fixture_fecha(id_fixture_fecha) ON DELETE SET NULL,
    ADD CONSTRAINT fk_partido_fixture_playoff_ronda
        FOREIGN KEY (id_fixture_playoff_ronda)
        REFERENCES fixture_playoff_ronda(id_fixture_playoff_ronda) ON DELETE SET NULL;

-- Una llave (y su vuelta) por posición dentro de cada ronda de playoff.
CREATE UNIQUE INDEX unq_partido_llave_playoff
    ON partido (id_fixture_playoff_ronda, numero_llave, es_vuelta)
    WHERE id_fixture_playoff_ronda IS NOT NULL AND numero_llave IS NOT NULL;


CREATE TABLE noticias (
    id_noticia      INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    titulo          VARCHAR(255) NOT NULL,
    imagen_url      TEXT,
    epigrafe        VARCHAR(255),
    texto           TEXT NOT NULL,
    url_externa     TEXT,

    -- Destacada: tarjeta de 2 columnas en el listado. Fijada: primera en la
    -- portada y el listado; fijada_hasta = último día (hora de Argentina),
    -- NULL = sin vencimiento. Una sola fijada (uq_noticias_una_fijada). 0053.
    destacada       BOOLEAN NOT NULL DEFAULT false,
    fijada_en       TIMESTAMP,
    fijada_hasta    DATE,
    CONSTRAINT ck_noticias_vencimiento_de_fijada
        CHECK (fijada_hasta IS NULL OR fijada_en IS NOT NULL),

    -- Auditoría. Sin borrado lógico: borrar una noticia es definitivo y marca
    -- sus fotos para borrar (migración 0052, trg_noticia_marca_media).
    creado_en       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en  TIMESTAMP DEFAULT NULL,
    creado_por      VARCHAR(100),
    actualizado_por VARCHAR(100)
);

-- =====================================================
-- LOGIN_INTENTO (bloqueo temporal de login por cuenta, migración 0046)
-- Sin trigger de auditoría: cada intento de login es una escritura.
-- =====================================================
CREATE TABLE IF NOT EXISTS login_intento (
    email            VARCHAR(255) PRIMARY KEY,
    intentos         INT NOT NULL DEFAULT 0,
    ultimo_intento   TIMESTAMP NOT NULL,
    bloqueado_hasta  TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_login_intento_ultimo_intento
    ON login_intento (ultimo_intento);

-- =====================================================
-- PENAL_DEFINICION (tanda de penales, migración 0044)
-- Va aparte de `gol`: un penal de la tanda no suma al marcador, solo decide
-- quién pasa de ronda. El lado se toma por inscripción, nunca por club (dos
-- equipos del mismo club enfrentados contarían doble).
-- =====================================================
CREATE TABLE IF NOT EXISTS penal_definicion (
    id_penal_definicion     INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_partido              INTEGER NOT NULL
        REFERENCES partido(id_partido) ON DELETE CASCADE,
    -- El ejecutante, a través de la convocatoria de ESTE partido.
    id_participante_partido INTEGER NOT NULL
        REFERENCES participan_partido(id_participante_partido) ON DELETE CASCADE,
    id_inscripcion          INTEGER NOT NULL
        REFERENCES inscripcion_torneo(id_inscripcion) ON DELETE CASCADE,
    -- Orden de ejecución dentro de la serie (1, 2, 3...).
    orden                   INTEGER,
    convertido              BOOLEAN NOT NULL DEFAULT FALSE,

    creado_en               TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    actualizado_en          TIMESTAMP,
    creado_por              VARCHAR(100),
    actualizado_por         VARCHAR(100),

    CONSTRAINT chk_penal_orden_positivo CHECK (orden IS NULL OR orden > 0)
);

-- =====================================================
-- MEDIA (fotos de noticias subidas al servidor, migración 0052)
-- Cada foto pertenece a una sola noticia, hasta 4 por noticia (orden 1..4,
-- la 1 es la principal). Recién subida no tiene noticia: se vincula al
-- guardarla. borrado_en = marcada para borrar: deja de mostrarse y de contar
-- para la cuota; la limpieza nocturna borra los archivos y después la fila.
-- Borrar la noticia marca sus fotos (trg_noticia_marca_media).
-- =====================================================
CREATE TABLE IF NOT EXISTS media (
    id_media     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    id_noticia   INT REFERENCES noticias(id_noticia),
    orden        SMALLINT,
    ancho        INT NOT NULL,
    alto         INT NOT NULL,
    bytes_total  BIGINT NOT NULL,
    variantes    JSONB NOT NULL,
    creado_por   INT REFERENCES usuario(id_usuario) ON DELETE SET NULL,
    creado_en    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    borrado_en   TIMESTAMP,

    CONSTRAINT chk_media_dimensiones CHECK (ancho > 0 AND alto > 0),
    CONSTRAINT chk_media_bytes CHECK (bytes_total > 0),
    CONSTRAINT chk_media_variantes CHECK (
        jsonb_typeof(variantes) = 'array' AND jsonb_array_length(variantes) > 0
    ),
    CONSTRAINT chk_media_orden CHECK (orden BETWEEN 1 AND 4),
    CONSTRAINT chk_media_orden_con_noticia CHECK ((id_noticia IS NULL) = (orden IS NULL)),
    CONSTRAINT chk_media_borrada_sin_noticia CHECK (borrado_en IS NULL OR id_noticia IS NULL),
    CONSTRAINT uq_media_noticia_orden UNIQUE (id_noticia, orden) DEFERRABLE INITIALLY DEFERRED
);

COMMIT;
