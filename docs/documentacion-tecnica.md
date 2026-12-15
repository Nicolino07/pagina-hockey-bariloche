# Documentación Técnica — Sistema de Gestión Hockey Pista Bariloche

## Índice

1. [Descripción general](#descripción-general)
2. [Stack tecnológico](#stack-tecnológico)
3. [Arquitectura del sistema](#arquitectura-del-sistema)
4. [Estructura del repositorio](#estructura-del-repositorio)
5. [Configuración del entorno](#configuración-del-entorno)
6. [Levantar el proyecto](#levantar-el-proyecto)
7. [Base de datos](#base-de-datos)
8. [Backend — API REST](#backend--api-rest)
9. [Frontend — React](#frontend--react)
10. [Autenticación y seguridad](#autenticación-y-seguridad)
11. [Migraciones](#migraciones)
12. [Backups](#backups)
13. [Fotos de noticias](#fotos-de-noticias)
14. [Deploy en producción](#deploy-en-producción)

---

## Descripción general

Sistema web de gestión de torneos de hockey sobre pista. Incluye:

- Gestión de clubes, equipos, personas y planteles
- Carga de planillas de partidos (goles, tarjetas, participantes)
- Fixture y tabla de posiciones automática
- Estadísticas: goleadores, valla menos vencida, tarjetas acumuladas
- Sección de noticias
- Sistema de usuarios con roles y permisos
- Auditoría completa de cambios
- Sitio público sin autenticación + panel administrativo

---

## Stack tecnológico

| Capa | Tecnología | Versión |
|------|-----------|---------|
| Backend | Python + FastAPI | 3.x / 0.104.1 |
| ORM | SQLAlchemy | 2.0.23 |
| Validación | Pydantic v2 | 2.5.0 |
| Migraciones | Alembic | 1.12.1 |
| Base de datos | PostgreSQL | 15 |
| Frontend | React + TypeScript | 19.x / ~5.9 |
| Bundler | Vite | 7.x |
| Router | React Router DOM | 7.x |
| HTTP client | Axios | 1.x |
| PDF | jsPDF + autotable | 2.5 / 3.8 |
| Proxy | Nginx | alpine |
| Contenedores | Docker + Compose | - |
| Autenticación | JWT (python-jose) + bcrypt/argon2 | - |
| Email | Resend | - |
| Rate limiting | SlowAPI | 0.1.9 |

---

## Arquitectura del sistema

```
                        ┌─────────────────────┐
                        │     Nginx (80)       │
                        └────────┬────────────┘
                                 │
               ┌─────────────────┴─────────────────┐
               │                                   │
     ┌─────────▼──────────┐             ┌──────────▼──────────┐
     │  Frontend React    │             │   API FastAPI        │
     │  (puerto 5173/80)  │             │   (puerto 8000)      │
     └────────────────────┘             └──────────┬──────────┘
                                                   │
                                        ┌──────────▼──────────┐
                                        │  PostgreSQL 15       │
                                        │  (puerto 5434)       │
                                        └─────────────────────┘
```

Los cuatro servicios corren en la red interna `hockey-network` vía Docker Compose. Solo Nginx expone puertos al exterior. La base de datos solo acepta conexiones desde `127.0.0.1:5434` en el host (no expuesta públicamente).

**Flujo de una request:**
1. El navegador hace una request a `hockeybariloche.com.ar`
2. Nginx enruta: `/api/*` → FastAPI, todo lo demás → React
3. React consulta la API bajo `/api/`
4. FastAPI valida JWT, aplica permisos por rol y responde

---

## Estructura del repositorio

```
/
├── backend/
│   ├── app/
│   │   ├── auth/          # Autenticación: login, JWT, invitaciones, recuperación
│   │   ├── core/          # Config, excepciones, email, middleware, auditoría
│   │   ├── dependencies/  # Dependencias FastAPI: auth y permisos
│   │   ├── models/        # Modelos SQLAlchemy (una tabla = un archivo)
│   │   ├── routers/       # Endpoints REST (uno por entidad)
│   │   ├── schemas/       # Schemas Pydantic (request/response)
│   │   ├── services/      # Lógica de negocio (separada de los routers)
│   │   ├── utils/         # Helpers (db session, etc.)
│   │   ├── database.py    # Configuración de la sesión SQLAlchemy
│   │   └── main.py        # Punto de entrada FastAPI
│   ├── db/
│   │   ├── init/          # Scripts SQL de inicialización (ejecutan en orden)
│   │   └── seed/          # Datos de prueba para desarrollo
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/           # Funciones de llamada a la API (por entidad)
│   │   ├── pages/
│   │   │   ├── public/    # Páginas sin autenticación
│   │   │   └── admin/     # Páginas del panel administrativo
│   │   └── components/    # Componentes reutilizables
│   └── package.json
├── backups/               # Scripts de backup y restauración
├── docs/                  # Documentación
├── nginx.conf             # Config Nginx producción
├── nginx.local.conf       # Config Nginx desarrollo local
├── docker-compose.yml     # Compose base
└── docker-compose.override.yml  # Overrides para desarrollo
```

---

## Configuración del entorno

El proyecto usa un archivo `.env` en la raíz. Crear a partir del siguiente template:

```env
# Base de datos
POSTGRES_DB=hockey
POSTGRES_USER=hockey_user
POSTGRES_PASSWORD=<contraseña-segura>
DATABASE_URL=postgresql://hockey_user:<contraseña>@db:5432/hockey

# JWT
JWT_SECRET=<string-aleatorio-largo>
JWT_ALGORITHM=HS256

# Tokens
ACCESS_TOKEN_EXPIRE_MINUTES=1440
REFRESH_TOKEN_EXPIRE_DAYS=30

# Email (Resend)
RESEND_API_KEY=<api-key-de-resend>
FRONTEND_URL=https://hockeybariloche.com.ar

# Cookies
COOKIE_SECURE=True           # False en desarrollo local
COOKIE_SAMESITE=strict

# App
ENVIRONMENT=production       # o "development"
ENABLE_SWAGGER=False         # True para habilitar /api/docs

# Frontend
VITE_API_URL=https://hockeybariloche.com.ar
FRONTEND_TARGET=production   # o "development"

# Nginx
HOST_PORT=80

# CORS
CORS_ALLOW_ORIGINS=https://hockeybariloche.com.ar

# Fotos de noticias (ver "Fotos de noticias")
# Carpeta del host con las fotos de ESTA página, fuera del repo.
# Crearla antes del primer deploy:  mkdir -p /srv/media/hockey && touch /srv/media/hockey/.media-raiz
MEDIA_HOST_DIR=/srv/media/hockey      # en local: ./media_local (el default)
# Espacio para fotos de esta página, en bytes (5 GB = 5368709120).
# Para ampliarlo: cambiar este valor y `docker compose up -d api` (restart no relee el .env).
MEDIA_CUOTA_BYTES=5368709120
# Opcional: purgar de la caché de Cloudflare las fotos que borra la limpieza
# nocturna. Token con permiso "Zone > Cache Purge" solo para esta zona.
CF_API_TOKEN=
CF_ZONE_ID=
```

> **Importante:** nunca subir el `.env` al repositorio. Está en `.gitignore`.

---

## Levantar el proyecto

### Requisitos previos

- Docker y Docker Compose instalados
- Archivo `.env` configurado en la raíz

### Desarrollo local

En desarrollo, Docker Compose carga automáticamente `docker-compose.yml` **y** `docker-compose.override.yml`. El override aplica las siguientes diferencias respecto a producción:

| Servicio | Cambio en desarrollo |
|----------|----------------------|
| `nginx` | Usa `nginx.local.conf` en lugar de `nginx.conf` |
| `frontend` | Expone el puerto `5173` al host |
| `nginx` | Expone el proxy en el `HOST_PORT` del `.env` (8080 por defecto) |

> El `docker-compose.override.yml` no está versionado: cada máquina tiene el suyo. Antes
> esta tabla decía que el override monta `tests/` y corre `entrypoint.sh`; el override
> actual no lo hace. Cómo correr los tests: `tests/README.md`.

```bash
# Primera vez (construye imágenes y levanta)
docker compose up --build

# Veces siguientes
docker compose up

# Detener
docker compose down

# Detener y eliminar volúmenes (limpia la base de datos)
docker compose down -v
```

El frontend queda disponible en `http://localhost:5173` y la API en `http://localhost:8000/api/`.

> En producción el override **no existe**, así que Docker solo usa `docker-compose.yml`. Los puertos de la API y el frontend no se exponen al exterior; todo el tráfico pasa por Nginx.

### Con Swagger habilitado (desarrollo)

Agregar en `.env`:
```env
ENABLE_SWAGGER=True
```
Luego acceder a `http://localhost:8000/api/docs`.

### Seed de datos de prueba

Los scripts en `backend/db/seed/` se ejecutan automáticamente al iniciar el contenedor si la base de datos está vacía. Incluyen clubes, equipos, personas, torneos, usuarios y más.

---

## Base de datos

### Inicialización

Los scripts en `backend/db/init/` se ejecutan en orden al crear el contenedor por primera vez:

| Archivo | Contenido |
|---------|-----------|
| `001_enums.sql` | Tipos enumerados (roles, categorías, géneros, estados) |
| `002_tables.sql` | Tablas base: club, equipo, persona, fichaje, planteles, torneos, posiciones |
| `003_tables_extra.sql` | Tablas adicionales: usuario, refresh_token, fixture, noticias |
| `004_functions.sql` | Funciones PL/pgSQL auxiliares |
| `005_triggers.sql` | Triggers (ej: actualización automática de timestamps) |
| `006_views.sql` | Vistas: posiciones, estadísticas |
| `007_grants.sql` | Permisos por usuario de base de datos |
| `008_auditoria.sql` | Tabla y triggers de auditoría |
| `009_index.sql` | Índices para performance |

---

### Convenciones de tablas

- **Soft delete**: las entidades principales tienen `borrado_en TIMESTAMP`. Un registro con `borrado_en IS NOT NULL` está eliminado lógicamente pero se conserva en la base.
- **Auditoría**: todos los modelos tienen `creado_en`, `actualizado_en`, `creado_por`, `actualizado_por`.
- **IDs**: `INT GENERATED ALWAYS AS IDENTITY` (autoincremental nativo de PostgreSQL).

---

### Tipos enumerados (ENUMs)

| Enum | Valores |
|------|---------|
| `tipo_genero` | `MASCULINO`, `FEMENINO`, `MIXTO` |
| `tipo_categoria` | `MAYORES`, `SUB_19`, `SUB_16`, `SUB_14`, `SUB_12` |
| `tipo_rol_persona` | `JUGADOR`, `DT`, `ARBITRO`, `ASISTENTE`, `MEDICO`, `PREPARADOR_FISICO`, `DELEGADO` |
| `tipo_estado_partido` | `BORRADOR`, `PENDIENTE`, `TERMINADO`, `SUSPENDIDO`, `ANULADO`, `REPROGRAMADO` |
| `tipo_tarjeta` | `VERDE`, `AMARILLA`, `ROJA` |
| `tipo_estado_tarjeta` | `VALIDA`, `ANULADA`, `CORREGIDA` |
| `tipo_gol` | `GJ` (jugada), `GC` (córner), `GP` (penal), `DP` (desvío penal) |
| `tipo_estado_gol` | `VALIDO`, `ANULADO`, `CORREGIDO` |
| `tipo_suspension` | `POR_PARTIDOS`, `POR_FECHA` |
| `tipo_estado_suspension` | `ACTIVA`, `CUMPLIDA`, `ANULADA` |
| `tipo_fase` | `LIGA`, `ELIMINACION`, `GRUPOS` |
| `tipo_torneo` | `LIGA`, `PLAYOFF`, `COPA` |
| `tipo_usuario` | `SUPERUSUARIO`, `ADMIN`, `EDITOR`, `LECTOR` |

---

### Entidades y relaciones

#### Diagrama general

```
club ──────────────────< equipo
 │                          │
 └──< fichaje_rol           └──< plantel ──< plantel_integrante
        │                                         │
persona ┤                                    persona │
 │      └── persona_rol                             │
 └──< persona_rol                        fichaje_rol (opcional)


torneo ──< inscripcion_torneo >── equipo
   │
   ├──< fase
   │
   └──< partido
            ├── inscripcion_torneo (local)
            ├── inscripcion_torneo (visitante)
            ├──< participan_partido ──< plantel_integrante
            │         ├──< gol
            │         └──< tarjeta
            └──< suspension (via persona_rol)


fixture_fecha ──> torneo
              ──> equipo (descansa, opcional — cuando el número de equipos es impar)

fixture_playoff_ronda ──> torneo

fixture_partido ──> torneo
                ──> equipo (local y visitante, nullable en playoff)
                ──> fixture_fecha (agrupación por jornada, NULL en playoff)
                ──> fixture_playoff_ronda (NULL en fixture de liga)
                ──> partido (cuando se carga la planilla real)

usuario (independiente)
refresh_token ──> usuario
noticias (independiente)
posicion ──> torneo, equipo
```

---

#### Descripción de cada tabla

**`club`**
Organización deportiva. Raíz de la jerarquía.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_club` | INT PK | Identificador |
| `nombre` | VARCHAR(100) | Nombre del club |
| `provincia` | VARCHAR(100) | Provincia |
| `ciudad` | VARCHAR(100) | Ciudad |
| `direccion` | VARCHAR(200) | Dirección (opcional) |
| `telefono` | VARCHAR(20) | Teléfono (opcional) |
| `email` | VARCHAR(100) | Email (opcional) |

Restricción: `(nombre, ciudad)` únicos.

---

**`equipo`**
Equipo competitivo de un club en una categoría y género específicos.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_equipo` | INT PK | Identificador |
| `nombre` | VARCHAR(100) | Nombre del equipo |
| `id_club` | INT FK → club | Club al que pertenece |
| `categoria` | tipo_categoria | Categoría (MAYORES, SUB_19, etc.) |
| `division` | VARCHAR(30) | División (opcional) |
| `genero` | tipo_genero | Género del equipo |

Restricción: `(id_club, nombre, categoria, division, genero)` únicos.

---

**`persona`**
Individuo del sistema (jugador, árbitro, DT, delegado, etc.).

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_persona` | INT PK | Identificador |
| `documento` | INT UNIQUE | DNI (opcional, único si presente) |
| `nombre` | VARCHAR(100) | Nombre |
| `apellido` | VARCHAR(100) | Apellido |
| `fecha_nacimiento` | DATE | Fecha de nacimiento (opcional) |
| `genero` | tipo_genero | Género |
| `telefono` | VARCHAR(20) | Teléfono (opcional) |
| `email` | VARCHAR(100) | Email (opcional) |

---

**`persona_rol`**
Roles que tiene una persona (puede tener múltiples a lo largo del tiempo).

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_persona_rol` | INT PK | Identificador |
| `id_persona` | INT FK → persona | Persona |
| `rol` | tipo_rol_persona | Rol (JUGADOR, ARBITRO, etc.) |
| `fecha_desde` | DATE | Inicio del rol |
| `fecha_hasta` | DATE | Fin del rol (NULL = activo) |

---

**`fichaje_rol`**
Vinculación de una persona (en un rol específico) con un club por un período.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_fichaje_rol` | INT PK | Identificador |
| `id_persona` | INT FK → persona | Persona fichada |
| `id_club` | INT FK → club | Club al que se ficha |
| `id_persona_rol` | INT FK → persona_rol | Rol habilitante |
| `rol` | tipo_rol_persona | Rol en este fichaje |
| `fecha_inicio` | DATE | Inicio del fichaje |
| `fecha_fin` | DATE | Fin del fichaje (NULL = activo) |
| `activo` | BOOLEAN | Estado del fichaje |

Restricciones: una persona no puede tener el mismo rol activo en dos clubes distintos, ni duplicar el mismo rol activo en el mismo club.

---

**`plantel`**
Grupo de integrantes de un equipo en una temporada. Solo puede haber un plantel activo por equipo a la vez.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_plantel` | INT PK | Identificador |
| `id_equipo` | INT FK → equipo | Equipo |
| `nombre` | VARCHAR(100) | Nombre del plantel |
| `temporada` | VARCHAR(10) | Ej: `2024` o `2024-2025` |
| `fecha_apertura` | DATE | Fecha de apertura |
| `fecha_cierre` | DATE | Fecha de cierre (NULL = abierto) |
| `activo` | BOOLEAN | Estado del plantel |

Restricción: solo un plantel activo por equipo (índice parcial).

---

**`plantel_integrante`**
Vincula a una persona con un plantel en un rol y número de camiseta.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_plantel_integrante` | INT PK | Identificador |
| `id_plantel` | INT FK → plantel | Plantel |
| `id_persona` | INT FK → persona | Persona |
| `id_fichaje_rol` | INT FK → fichaje_rol | Fichaje que habilita (opcional) |
| `rol_en_plantel` | tipo_rol_persona | Rol dentro del plantel |
| `numero_camiseta` | INT | Número de camiseta (opcional) |
| `fecha_alta` | DATE | Ingreso al plantel |
| `fecha_baja` | DATE | Baja del plantel (NULL = activo) |

Restricción: `(id_plantel, id_persona)` únicos.

---

**`torneo`**
Competencia oficial en la que participan equipos.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_torneo` | INT PK | Identificador |
| `nombre` | VARCHAR(100) | Nombre del torneo |
| `categoria` | tipo_categoria | Categoría |
| `division` | VARCHAR(30) | División (opcional) |
| `genero` | tipo_genero | Género |
| `tipo` | tipo_torneo | Tipo de competencia: `LIGA`, `PLAYOFF`, `COPA` (default: `LIGA`) |
| `fecha_inicio` | DATE | Inicio del torneo |
| `fecha_fin` | DATE | Fin del torneo (opcional) |
| `activo` | BOOLEAN | Si el torneo está en curso |

---

**`inscripcion_torneo`**
Inscripción de un equipo en un torneo. Es la tabla de unión entre ambos y se usa como referencia en los partidos (en lugar de referenciar directamente al equipo).

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_inscripcion` | INT PK | Identificador |
| `id_equipo` | INT FK → equipo | Equipo inscripto |
| `id_torneo` | INT FK → torneo | Torneo |
| `fecha_inscripcion` | DATE | Fecha de inscripción |
| `fecha_baja` | TIMESTAMP | Baja de la inscripción (NULL = activa) |

Restricción: `(id_equipo, id_torneo)` únicos.

---

**`fase`**
Etapa dentro de un torneo (liga, grupos, eliminación).

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_fase` | INT PK | Identificador |
| `id_torneo` | INT FK → torneo | Torneo |
| `nombre` | VARCHAR(50) | Nombre de la fase |
| `tipo` | tipo_fase | Tipo (LIGA, GRUPOS, ELIMINACION) |
| `orden` | INT | Orden de la fase en el torneo |
| `fecha_inicio` | DATE | Inicio (opcional) |
| `fecha_fin` | DATE | Fin (opcional) |

---

**`partido`**
Registro de un partido jugado entre dos equipos inscriptos en un torneo.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_partido` | INT PK | Identificador |
| `id_torneo` | INT FK → torneo | Torneo |
| `id_fase` | INT FK → fase | Fase (opcional) |
| `fecha` | DATE | Fecha del partido |
| `horario` | TIME | Horario (opcional) |
| `id_inscripcion_local` | INT FK → inscripcion_torneo | Equipo local |
| `id_inscripcion_visitante` | INT FK → inscripcion_torneo | Equipo visitante |
| `id_arbitro1` | INT FK → persona | Árbitro principal (opcional) |
| `id_arbitro2` | INT FK → persona | Árbitro secundario (opcional) |
| `id_capitan_local` | INT FK → plantel_integrante | Capitán local (opcional) |
| `id_capitan_visitante` | INT FK → plantel_integrante | Capitán visitante (opcional) |
| `ubicacion` | VARCHAR(200) | Cancha (opcional) |
| `numero_fecha` | INT | Número de jornada (opcional) |
| `estado_partido` | tipo_estado_partido | Estado del partido |
| `goles_local_manual` | INT | Resultado manual (para categorías sin desglose) |
| `goles_visitante_manual` | INT | Resultado manual |

Restricción: no puede haber dos partidos entre los mismos equipos en la misma fecha y torneo (índice único sobre `LEAST`/`GREATEST` de inscripciones).

---

**`participan_partido`**
Jugadores y participantes que estuvieron en un partido.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_participante_partido` | INT PK | Identificador |
| `id_partido` | INT FK → partido | Partido |
| `id_plantel_integrante` | INT FK → plantel_integrante | Integrante del plantel |
| `numero_camiseta` | INT | Número de camiseta usado en este partido |

Restricción: `(id_partido, id_plantel_integrante)` únicos.

---

**`gol`**
Gol registrado en un partido, ligado al participante que lo convirtió.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_gol` | INT PK | Identificador |
| `id_partido` | INT FK → partido | Partido |
| `id_participante_partido` | INT FK → participan_partido | Jugador que convirtió |
| `minuto` | INT | Minuto (opcional) |
| `cuarto` | INT (1-4) | Cuarto de juego (opcional) |
| `referencia_gol` | tipo_gol | Tipo: GJ, GC, GP, DP |
| `es_autogol` | BOOLEAN | Si fue autogol |
| `estado_gol` | tipo_estado_gol | VALIDO, ANULADO, CORREGIDO |
| `motivo_anulacion` | VARCHAR(500) | Motivo si fue anulado |

---

**`tarjeta`**
Tarjeta disciplinaria recibida por un participante en un partido.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_tarjeta` | INT PK | Identificador |
| `id_partido` | INT FK → partido | Partido |
| `id_participante_partido` | INT FK → participan_partido | Jugador sancionado |
| `tipo` | tipo_tarjeta | VERDE, AMARILLA, ROJA |
| `minuto` | INT | Minuto (opcional) |
| `cuarto` | INT (1-4) | Cuarto (opcional) |
| `estado_tarjeta` | tipo_estado_tarjeta | VALIDA, ANULADA, CORREGIDA |
| `revisada` | BOOLEAN | Si fue revisada/apelada |

---

**`suspension`**
Sanción que impide a una persona participar en partidos futuros.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_suspension` | INT PK | Identificador |
| `id_persona_rol` | INT FK → persona_rol | Persona y rol sancionado |
| `id_torneo` | INT FK → torneo | Torneo donde aplica |
| `id_partido_origen` | INT FK → partido | Partido que originó la sanción |
| `tipo_suspension` | tipo_suspension | POR_PARTIDOS o POR_FECHA |
| `motivo` | VARCHAR(500) | Motivo de la sanción |
| `fechas_suspension` | INT | Cantidad de partidos (si es POR_PARTIDOS) |
| `fecha_fin_suspension` | DATE | Fecha límite (si es POR_FECHA) |
| `cumplidas` | INT | Partidos cumplidos |
| `partidos_cumplidos` | INT[] | Array con IDs de partidos cumplidos |
| `estado_suspension` | tipo_estado_suspension | ACTIVA, CUMPLIDA, ANULADA |

---

**`posicion`**
Estadísticas de un equipo en un torneo (tabla de posiciones). Se actualiza al cargar planillas.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_posicion` | INT PK | Identificador |
| `id_torneo` | INT FK → torneo | Torneo |
| `id_equipo` | INT FK → equipo | Equipo |
| `puntos` | INT | Puntos acumulados |
| `partidos_jugados` | INT | PJ |
| `ganados` | INT | Ganados |
| `empatados` | INT | Empatados |
| `perdidos` | INT | Perdidos |
| `goles_a_favor` | INT | GF |
| `goles_en_contra` | INT | GC |
| `diferencia_gol` | INT (generado) | GF - GC (columna calculada en la BD) |

---

**`fixture_fecha`**
Agrupación lógica de jornadas dentro de un torneo. Almacena el número de fecha y, si hay número impar de equipos, qué equipo descansa en esa jornada.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_fixture_fecha` | INT PK | Identificador |
| `id_torneo` | INT FK → torneo | Torneo |
| `numero_fecha` | INT | Número de la jornada |
| `rueda` | VARCHAR(20) | Rueda: `ida` o `vuelta` |
| `id_equipo_descansa` | INT FK → equipo | Equipo que descansa (NULL si número par de equipos) |
| `creado_en` | TIMESTAMP | Fecha de creación |
| `creado_por` | VARCHAR(100) | Usuario que creó |
| `actualizado_en` | TIMESTAMP | Última actualización |
| `actualizado_por` | VARCHAR(100) | Usuario que actualizó |

---

**`fixture_playoff_ronda`**
Ronda de un bracket de playoff (Final, Semifinal, Cuartos, etc.). Agrupa los partidos de cada eliminatoria.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_fixture_playoff_ronda` | INT PK | Identificador |
| `id_torneo` | INT FK → torneo | Torneo |
| `nombre` | VARCHAR(100) | Nombre de la ronda (ej: "Semifinal", "Final") |
| `orden` | INT | Orden dentro del bracket (1 = primera ronda) |
| `ida_y_vuelta` | BOOLEAN | Si la ronda se juega a ida y vuelta |
| `creado_en` | TIMESTAMP | Fecha de creación |
| `creado_por` | VARCHAR(100) | Usuario que creó |

Restricción: `(id_torneo, orden)` únicos.

---

**`fixture_partido`**
Partido programado (fixture) antes de jugarse. Al cargarse la planilla real queda vinculado a `partido`. Para partidos de playoff con equipos aún no definidos, `id_equipo_local`/`id_equipo_visitante` son NULL y se usan los campos `placeholder_*`.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_fixture_partido` | INT PK | Identificador |
| `id_torneo` | INT FK → torneo | Torneo |
| `id_equipo_local` | INT FK → equipo (nullable) | Equipo local (NULL en playoff hasta definirse) |
| `id_equipo_visitante` | INT FK → equipo (nullable) | Equipo visitante (NULL en playoff hasta definirse) |
| `id_fixture_fecha` | INT FK → fixture_fecha | Jornada a la que pertenece (NULL en playoff) |
| `id_fixture_playoff_ronda` | INT FK → fixture_playoff_ronda | Ronda de playoff (NULL en fixture de liga) |
| `placeholder_local` | VARCHAR(100) | Ej: "Ganador SF1" mientras no hay equipo definido |
| `placeholder_visitante` | VARCHAR(100) | Ej: "Ganador SF2" |
| `fecha_programada` | DATE | Fecha programada (opcional, asignada manualmente) |
| `horario` | TIME | Horario (opcional) |
| `ubicacion` | VARCHAR(200) | Lugar (opcional) |
| `numero_fecha` | INT | Jornada (copia desnormalizada) |
| `estado` | tipo_estado_partido | Estado del partido de fixture |
| `id_partido_real` | INT FK → partido | Partido real (NULL hasta que se cargue la planilla) |
| `creado_en` | TIMESTAMP | Fecha de creación |
| `creado_por` | VARCHAR(100) | Usuario que creó |
| `actualizado_por` | VARCHAR(100) | Usuario que actualizó |

**Estados de `fixture_partido`:**

| Estado | Visible al público | Descripción |
|--------|-------------------|-------------|
| `BORRADOR` | No | Creado automáticamente por el generador. Sin fecha asignada. |
| `PENDIENTE` | Sí | Tiene fecha asignada. Se muestra en el fixture público. |
| `TERMINADO` | Sí | Partido jugado y planilla cargada. |
| `SUSPENDIDO` | Sí | Partido suspendido. |
| `REPROGRAMADO` | Sí | Partido reprogramado. |
| `ANULADO` | No (en fixture) | Partido anulado. |

> **Transición automática**: cuando se asigna una `fecha_programada` a un partido en estado `BORRADOR`, el backend lo pasa automáticamente a `PENDIENTE`. Si se quita la fecha de un `PENDIENTE`, vuelve a `BORRADOR`.

---

**`usuario`**
Usuario del sistema con acceso al panel administrativo.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_usuario` | INT PK | Identificador |
| `username` | VARCHAR(50) UNIQUE | Nombre de usuario |
| `email` | VARCHAR(100) UNIQUE | Email |
| `password_hash` | TEXT | Contraseña hasheada (argon2) |
| `tipo` | tipo_usuario | Rol: SUPERUSUARIO, ADMIN, EDITOR, LECTOR |
| `activo` | BOOLEAN | Si puede iniciar sesión |
| `intentos_fallidos` | INT | Intentos de login fallidos |
| `bloqueado_hasta` | TIMESTAMP | Bloqueo temporal por intentos |
| `ultimo_login` | TIMESTAMP | Último acceso |

---

**`refresh_token`**
Tokens de sesión de larga duración para renovar el access token sin re-login.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_refresh_token` | INT PK | Identificador |
| `id_usuario` | INT FK → usuario | Usuario |
| `token_hash` | TEXT | Hash del token (no se guarda el token en texto plano) |
| `expires_at` | TIMESTAMP | Expiración |
| `revoked` | BOOLEAN | Si fue revocado |
| `created_by_ip` | INET | IP de creación |
| `user_agent` | TEXT | User-agent del cliente |

---

**`noticias`**
Entradas de contenido publicables en el sitio.

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_noticia` | INT PK | Identificador |
| `titulo` | VARCHAR(255) | Título |
| `imagen_url` | TEXT | Enlace a una foto de otro sitio: solo las noticias de antes de las fotos subidas |
| `epigrafe` | VARCHAR(255) | Epígrafe/bajada (opcional) |
| `texto` | TEXT | Cuerpo de la noticia |
| `url_externa` | TEXT | Nota de otro sitio o post de Instagram (opcional, solo http/https) |
| `destacada` | BOOLEAN | Tarjeta de 2 columnas en el listado público (migración `0053`) |
| `fijada_en` | TIMESTAMP | Cuándo se fijó en portada; NULL = no está fijada (`0053`) |
| `fijada_hasta` | DATE | Último día que sigue fijada, hora de Argentina; NULL = sin vencimiento (`0053`) |

Sin borrado lógico (migración `0052`): borrar una noticia es definitivo y el trigger
`trg_noticia_marca_media` marca sus fotos para borrar.

**Una sola fijada a la vez** (`uq_noticias_una_fijada`, índice único parcial sobre
`fijada_en`). Al vencer no se toca la fila: deja de contar porque se compara con el día
de hoy (`Noticia.fijada`, propiedad híbrida, con el día de Argentina calculado en
Python y no en la base, que está en UTC). Una vencida ocupa el lugar hasta que se fija
otra: fijar desfija las demás bajo `pg_advisory_xact_lock(410043)`
(`noticias_services._fijar`).

**`media`**
Fotos de noticias subidas al servidor (migración `0052`). Ver [Fotos de noticias](#fotos-de-noticias).

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `id_media` | UUID PK | Identificador; también es el nombre de los archivos |
| `id_noticia` | INT FK | Noticia a la que pertenece. NULL = suelta (recién subida) o marcada |
| `orden` | SMALLINT | 1..4; la 1 es la principal. NULL si no tiene noticia |
| `ancho`, `alto` | INT | Dimensiones de la foto ya orientada |
| `bytes_total` | BIGINT | Suma de las versiones: lo que cuenta para la cuota |
| `variantes` | JSONB | `[{ancho, alto, bytes, ruta}]`, una por versión WebP |
| `creado_por` | INT FK | Usuario que la subió |
| `borrado_en` | TIMESTAMP | Marcada para borrar: no se muestra ni cuenta para la cuota; la limpieza nocturna la borra |

`UNIQUE (id_noticia, orden)` es diferible, para poder reordenar en una transacción.

---

### Vistas SQL

La tabla de posiciones se consulta desde una vista SQL (`006_views.sql`) que agrega los resultados de partidos en estado `TERMINADO`. No requiere actualización manual; se recalcula en cada consulta.

---

## Backend — API REST

### Estructura de un módulo

Cada entidad sigue el patrón:

```
models/entidad.py      → Modelo SQLAlchemy (mapeo a tabla)
schemas/entidad.py     → Schemas Pydantic (validación entrada/salida)
services/entidad.py    → Lógica de negocio (queries, reglas)
routers/entidad.py     → Endpoints FastAPI (HTTP handlers)
```

### Prefijo base

Todos los endpoints tienen el prefijo `/api`. Ejemplo: `GET /api/clubes`.

### Endpoints disponibles

#### Auth (`/api/auth`)
| Método | Ruta | Descripción | Rol mínimo |
|--------|------|-------------|-----------|
| POST | `/login` | Iniciar sesión | Público |
| POST | `/refresh` | Renovar access token | Autenticado |
| POST | `/logout` | Cerrar sesión | Autenticado |
| GET | `/me` | Datos del usuario actual | Autenticado |
| POST | `/invitar` | Invitar nuevo usuario por email | Superusuario |
| POST | `/recuperar-password` | Enviar email de recuperación | Público |
| POST | `/reset-password-confirm` | Confirmar nueva contraseña | Público |
| PATCH | `/cambiar-password` | Cambiar contraseña propia | Autenticado |
| GET | `/usuarios` | Listar usuarios | Superusuario |
| PATCH | `/usuarios/{id}/rol` | Cambiar rol de usuario | Superusuario |
| PATCH | `/usuarios/{id}/estado` | Activar/desactivar usuario | Superusuario |

#### Clubes (`/api/clubes`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| GET | `/` | Público |
| GET | `/{id}` | Público |
| POST | `/` | Superusuario |
| PUT | `/{id}` | Superusuario |
| DELETE | `/{id}` | Superusuario |
| POST | `/{id}/restore` | Superusuario |

#### Equipos (`/api/equipos`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| GET | `/` | Público |
| GET | `/{id}` | Público |
| POST | `/` | Admin |
| PUT | `/{id}` | Admin |
| DELETE | `/{id}` | Superusuario |
| POST | `/{id}/restore` | Superusuario |

#### Personas (`/api/personas`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| GET | `/` | Editor |
| GET | `/{id}` | Editor |
| POST | `/` | Admin |
| PUT | `/{id}` | Admin |
| DELETE | `/{id}` | Admin |
| POST | `/{id}/roles` | Admin |
| PUT | `/{id}/roles/{rol_id}` | Admin |

#### Torneos (`/api/torneos`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| GET | `/` | Público |
| GET | `/{id}` | Público |
| POST | `/` | Superusuario |
| PUT | `/{id}` | Superusuario |
| DELETE | `/{id}` | Superusuario |
| POST | `/{id}/finalizar` | Superusuario |
| POST | `/{id}/reabrir` | Superusuario |
| POST | `/{id}/restaurar` | Superusuario |

#### Inscripciones (`/api/torneos/{id}/inscripciones`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| GET | `/` | Público |
| POST | `/` | Admin |
| DELETE | `/{id_equipo}/BAJA` | Admin |

#### Partidos (`/api/partidos`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| GET | `/recientes` | Público |
| GET | `/{id}` | Público |
| GET | `/equipos/{id_equipo}` | Público |
| POST | `/planilla` | Editor |
| PUT | `/planilla/{id}` | Editor |
| DELETE | `/{id}` | Superusuario |

#### Fixture (`/api/fixture`)
| Método | Ruta | Descripción | Rol mínimo |
|--------|------|-------------|-----------|
| GET | `/proximos` | Próximos partidos públicos (PENDIENTE, SUSPENDIDO, REPROGRAMADO) | Público |
| GET | `/torneo/{id}` | Fixture de un torneo (solo estados visibles) | Público |
| GET | `/admin/torneo/{id}` | Fixture de un torneo (todos los estados, incluye BORRADOR) | Editor |
| GET | `/{id}` | Detalle de un partido de fixture | Público |
| POST | `/` | Programar partido manual | Admin |
| POST | `/preview/{id_torneo}` | Previsualizar fixture automático (sin guardar) | Admin |
| POST | `/generar/{id_torneo}` | Generar y guardar fixture automático (round-robin) | Admin |
| PUT | `/{id}` | Editar partido de fixture | Admin |
| DELETE | `/{id}` | Eliminar un partido de fixture | Admin |
| DELETE | `/torneo/{id_torneo}` | Eliminar todo el fixture de un torneo | Admin |
| GET | `/playoff/rondas/{id_torneo}` | Listar rondas de un playoff | Editor |
| POST | `/playoff/rondas/{id_torneo}` | Crear ronda de playoff manualmente | Admin |
| POST | `/playoff/preview/{id_torneo}` | Previsualizar bracket de playoff (sin guardar) | Admin |
| POST | `/playoff/generar/{id_torneo}` | Generar y guardar bracket de playoff | Admin |

> **Importante:** el orden de las rutas en FastAPI es relevante. Las rutas literales (`/proximos`, `/admin/torneo/{id}`, `/torneo/{id}`, `/preview/{id}`, `/generar/{id}`) deben registrarse **antes** de la ruta paramétrica `/{id}` para evitar que FastAPI trate cadenas como "torneo" como un ID entero.

**Tipos de fixture (`tipo`):**

| Valor | Descripción |
|-------|-------------|
| `simple` | Todos contra todos una sola vez (round-robin ida) |
| `ida_y_vuelta` | Vuelta espejo exacto de la ida, mismos enfrentamientos con local/visitante invertidos |
| `ida_y_vuelta_aleatorio` | Vuelta con orden de fechas aleatorio; se garantiza que la primera fecha de vuelta no repita los enfrentamientos de la última de ida |

El campo `rueda` (`"ida"` o `"vuelta"`) se almacena en `fixture_fecha` y se expone en el response de cada `fixture_partido`. Para torneos sin generación automática (programados manualmente) el campo es `null`.

**Generación automática de fixture (round-robin):**

1. El frontend llama a `POST /preview/{id_torneo}` con `{ tipo: "simple" | "ida_y_vuelta" | "ida_y_vuelta_aleatorio" }`.
2. El backend devuelve `FixturePreviewResponse` con todos los partidos y descansos por fecha, sin guardar nada.
3. El usuario revisa el preview y confirma.
4. El frontend llama a `POST /generar/{id_torneo}` con el mismo tipo.
5. El backend guarda `fixture_fecha` y `fixture_partido` en estado `BORRADOR`.
6. Si ya existía fixture para ese torneo, se elimina primero (incluyendo partidos jugados si los hay — el sistema avisa al frontend).

**Generación de bracket de playoff:**

Disponible para torneos de tipo `PLAYOFF` o `COPA`. Genera un cuadro de eliminación directa a partir de los equipos inscriptos.

Parámetros (`GenerarPlayoffRequest`):

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `formato` | `"ida"` \| `"ida_y_vuelta"` | Si cada serie se juega a ida o ida y vuelta |
| `asignacion` | `"automatico"` \| `"manual"` | Cómo se asignan los cruces |
| `duelos` | lista (opcional) | Pares `{id_equipo_local, id_equipo_visitante}` para la primera ronda (solo para `asignacion: "manual"`) |

Algoritmo:
- Se calculan las rondas necesarias según la cantidad de equipos (potencia de 2 superior).
- Si el número de equipos no es potencia de 2, se agrega una ronda de Repechaje donde los equipos "extra" juegan entre sí; los restantes tienen BYE (avanzan directamente).
- Las rondas posteriores se crean con `placeholder_local` / `placeholder_visitante` (ej: `"Ganador SF1"`) sin equipos asignados.
- Cuando se carga la planilla de un partido y queda en estado `TERMINADO`, el backend identifica automáticamente al ganador y reemplaza el placeholder correspondiente en la siguiente ronda (`avanzar_ganador`).

Nombres de ronda según cantidad de partidos: `Repechaje`, `Octavos de Final`, `Cuartos de Final`, `Semifinal`, `Final`.

#### Planteles (`/api/planteles`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| GET | `/activo/{id_equipo}` | Público |
| GET | `/{id}/integrantes` | Público |
| POST | `/` | Admin |
| POST | `/integrantes` | Admin |
| PATCH | `/{id}/cerrar` | Editor |
| DELETE | `/{id}` | Admin |
| DELETE | `/integrantes/{id}` | Admin |

#### Fichajes (`/api/fichajes`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| GET | `/club/{id}` | Público |
| GET | `/disponibles` | Editor |
| POST | `/` | Admin |
| PATCH | `/{id}/baja` | Admin |

#### Noticias (`/api/noticias`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| GET | `/` | Público (`?limit=` 1–50, default 12; `?offset=`) |
| GET | `/{id}` | Público |
| POST | `/` | Editor |
| PUT | `/{id}` | Editor |
| DELETE | `/{id}` | Editor (definitivo, con sus fotos) |
| POST | `/preview-url` | Editor |

"Editor" = EDITOR, ADMIN o SUPERUSUARIO (`require_noticias`), los mismos roles que entran
al panel de noticias. Al crear y editar se pasan las fotos ya subidas en `fotos` (ids, hasta
4, en orden); al editar, si `fotos` viene, la noticia queda exactamente con esas. La salida
trae `fotos` con sus versiones (para el `srcset`) e `imagen_url` = la foto principal.
`preview-url` lee la nota de otro sitio con `utils/descarga_segura.py` (solo direcciones
públicas, anti-SSRF) y, si trae foto, la guarda como foto propia.

`GET /` devuelve una página: `{ items, hay_mas }`, primero la fijada (si hay y no
venció) y después de la más nueva a la más vieja (`creado_en` desc, `id_noticia` desc).
El home pide solo las 3 que muestra; el listado público (de a 12) y la tabla del panel
(de a 20) piden la siguiente tanda con `offset` = las que ya tienen, mientras `hay_mas`
(hook `useNoticiasPaginadas`).

Destacar y fijar: al crear y editar van `destacada`, `fijada` y `fijada_hasta`
(`AAAA-MM-DD`, inclusive; `null` = sin vencimiento; una fecha pasada da 422). Al editar,
sin `fijada` no cambia; `fijada: true` desfija la que estuviera fijada y, si ya estaba
fijada, solo cambia el vencimiento. La salida trae `fijada` = si hoy está fijada (una
vencida sale `false`). En el sitio: la fijada va primera y más grande en el home (dos
tercios del ancho en escritorio) y primera en `/noticias`; las destacadas ocupan dos
columnas en `/noticias` (en celular, una). El panel propone un mes de vencimiento, con
la opción «Tiempo indefinido», y tiene un botón «Desfijar» en la tabla.

#### Fotos de noticias (`/api/media`)
| Método | Ruta | Rol mínimo |
|--------|------|-----------|
| POST | `/media` | Editor. Multipart, campo `archivo`, hasta 20 MB. Devuelve la foto con sus versiones |
| GET | `/media/uso` | Editor. Espacio usado ("1,2 GB de 5 GB"), `aviso` desde el 80 % |
| DELETE | `/media/{id}` | Editor. Descarta una foto suelta (409 si ya está en una noticia) |

Los archivos no los sirve la API: los sirve nginx en `/media/...` (ver [Fotos de noticias](#fotos-de-noticias)).

#### Estadísticas y vistas
| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/api/stats/global` | Estadísticas globales |
| GET | `/api/vistas/torneos/{id}/posiciones` | Tabla de posiciones |
| GET | `/api/vistas/goleadores/{id_torneo}` | Goleadores del torneo |
| GET | `/api/vistas/valla-menos-vencida/{id_torneo}` | Valla menos vencida |
| GET | `/api/vistas/tarjetas-acumuladas` | Ranking de tarjetas |

### Manejo de errores

Todos los errores siguen el formato:

```json
{
  "code": "CODIGO_ERROR",
  "message": "Descripción en español"
}
```

Códigos de estado usados: `400`, `401`, `403`, `404`, `409`, `422`, `429`, `500`.

---

## Frontend — React

### Estructura de `src/`

```
src/
├── api/              # Llamadas a la API agrupadas por entidad
│   ├── config/       # Instancia Axios con baseURL e interceptores
│   └── vistas/       # Endpoints de vistas especiales
├── pages/
│   ├── public/       # Páginas sin autenticación
│   └── admin/        # Páginas del panel admin (requieren auth)
└── components/       # Componentes reutilizables
```

### Convenciones

- Componentes: `PascalCase`
- Variables y funciones: `camelCase`
- Llamadas a la API: funciones en `src/api/<entidad>.api.ts`
- Rutas protegidas: usan un componente `ProtectedRoute` que verifica el token y el rol

### Rutas principales

| Ruta | Tipo | Descripción |
|------|------|-------------|
| `/` | Público | Home |
| `/public/clubes` | Público | Listado de clubes |
| `/public/posiciones` | Público | Tabla de posiciones |
| `/public/ranking` | Público | Goleadores y estadísticas |
| `/fixture` | Público | Próximos partidos |
| `/resultados` | Público | Partidos jugados |
| `/noticias` | Público | Noticias |
| `/login` | Público | Login |
| `/admin` | Auth | Dashboard admin |
| `/admin/partidos` | Editor+ | Gestión de planillas |
| `/admin/fixture` | Editor+ | Gestión de fixture |
| `/admin/noticias` | Editor+ | Gestión de noticias: alta, edición, fotos |
| `/admin/personas` | Admin+ | Gestión de personas |
| `/admin/equipos/:id` | Admin+ | Gestión de equipos |
| `/admin/clubes` | Superusuario | Gestión de clubes |
| `/admin/torneos` | Superusuario | Gestión de torneos |
| `/login/usuarios` | Superusuario | Gestión de usuarios |

### Exportación de fixture a PDF

Módulo: [frontend/src/pages/admin/fixture/exportarFixturePDF.ts](../frontend/src/pages/admin/fixture/exportarFixturePDF.ts)

Dependencias: `jsPDF` + `jspdf-autotable` (ya listadas en el stack).

**API pública:**

```ts
exportarFixturePDF(partidos: FixturePartido[], torneo: Torneo, esPlayoff: boolean): void
```

Genera y descarga el PDF directamente desde el navegador. No requiere llamada al backend.

**Estructura del documento (A4 portrait):**

- Encabezado con título, nombre del torneo (`nombre · categoría · división · género`) y fecha de exportación.
- Línea separadora en azul institucional.
- Cuerpo en dos columnas, cada una con tablas de `jspdf-autotable` (grid theme, filas alternadas).

**Layout según tipo de torneo:**

| Tipo | Función interna | Agrupación |
|------|----------------|------------|
| Liga | `exportarLiga` | Por `numero_fecha`; muestra rueda (ida/vuelta) y equipo que descansa si aplica |
| Playoff / Copa | `exportarPlayoff` | Por `nombre_ronda_playoff` |

**Salto de página:** se estima la altura de cada bloque antes de renderizarlo. Si no entra en la página actual, se agrega una nueva página y se reinician ambas columnas.

**Nombre del archivo:** `fixture_<nombre_torneo_en_snake_case>.pdf`

---

### Build para producción

```bash
docker compose up --build
```

El frontend se construye con `vite build` dentro del contenedor y se sirve desde Nginx.

---

## Autenticación y seguridad

### Flujo JWT

1. El usuario hace POST `/api/auth/login` con credenciales.
2. El servidor responde con:
   - **Access token** (JWT de corta duración, en el body)
   - **Refresh token** (en cookie HTTP-only, 30 días)
3. El frontend incluye el access token en el header `Authorization: Bearer <token>`.
4. Al vencer el access token, el frontend llama a `/api/auth/refresh` (la cookie se envía automáticamente).
5. El servidor valida el refresh token y emite nuevos tokens.

### Roles y jerarquía

```
SUPERUSUARIO > ADMIN > EDITOR > LECTOR
```

Las dependencias FastAPI `require_superusuario`, `require_admin`, `require_editor` en `dependencies/permissions.py` se usan como parámetros en cada endpoint.

### Seguridad adicional

- **Rate limiting**: login limitado a 5 req/min por IP (SlowAPI).
- **Hashing de contraseñas**: argon2 (con fallback a bcrypt vía passlib).
- **Cookies**: `HttpOnly`, `Secure=True` en producción, `SameSite=strict`.
- **CORS**: orígenes permitidos configurados desde `.env`.
- **Invitación de usuarios**: los nuevos usuarios se registran solo desde un enlace de email con token temporal; no hay registro público.

---

## Migraciones

El proyecto usa **Alembic** para migraciones de esquema. La inicialización base se hace por SQL (scripts en `db/init/`). Alembic se usa para cambios incrementales después del deploy inicial.

Consultar `ALEMBIC_MANUAL.txt` en la raíz para el flujo de trabajo detallado.

### Historial de migraciones

| Versión | Descripción |
|---------|-------------|
| `0001` – `0012` | Migraciones iniciales: tablas base, auditoría, fixture básico |
| `0013` | Mejoras de fixture: agrega `PENDIENTE` al enum `tipo_estado_partido`; columna `actualizado_por` en `fixture_partido`; columnas `actualizado_en`, `actualizado_por` e `id_equipo_descansa` en `fixture_fecha`; FK `fixture_fecha → equipo` para el equipo que descansa |
| `0014` | Tipo de torneo: crea enum `tipo_torneo` (`LIGA`, `PLAYOFF`, `COPA`) y agrega columna `tipo` en tabla `torneo` (default `LIGA`) |
| `0015` | Sistema de playoff: crea tabla `fixture_playoff_ronda`; agrega en `fixture_partido` las columnas `id_fixture_playoff_ronda` (FK), `placeholder_local`, `placeholder_visitante`; hace nullable `id_equipo_local` e `id_equipo_visitante`; actualiza constraint de equipos distintos para permitir NULLs |
| `0016` – `0051` | Ver el docstring de cada archivo en `backend/alembic/versions/` |
| `0052` | Fotos de noticias: tabla `media`, trigger `trg_noticia_marca_media` y auditoría. Borrado de noticias definitivo: elimina las que estaban borradas y quita `noticias.borrado_en` |
| `0053` | Noticias destacadas y fijada en portada: `noticias.destacada`, `fijada_en`, `fijada_hasta` e índice `uq_noticias_una_fijada` (una sola fijada) |

### Aplicar migraciones en producción (VPS)

```bash
# 1. Subir los cambios al servidor (git pull o scp)
# 2. Construir las imágenes nuevas, sin reiniciar todavía
docker compose build

# 3. Aplicar migraciones pendientes ANTES de levantar la API nueva: si el
#    código nuevo usa una tabla que todavía no existe (p. ej. `media` en la
#    0052), la API da error hasta que se migra
docker compose run --rm --no-deps api alembic upgrade head

# 4. Levantar
docker compose up -d

# 5. Verificar
docker compose exec api alembic current
```

Comandos básicos:

```bash
# Generar nueva migración (dentro del contenedor api)
docker compose exec api alembic revision --autogenerate -m "descripcion"

# Aplicar migraciones pendientes
docker compose exec api alembic upgrade head

# Ver historial
docker compose exec api alembic history
```

---

## Backups

> **Manual de uso** (para quien administra el VPS: revisar, hacer backups a mano, recuperar
> en cada caso, mensajes de error): [`manual-backups.md`](manual-backups.md). Esta sección es
> la referencia técnica.

### Cómo funciona (resumen)

La página hace **un backup diario completo a Google Drive** a la **1:00** (`backup_diario.sh`, desde el cron del VPS). Son tres pasos, en este orden:

| Paso | Script | Qué hace | En Drive |
|---|---|---|---|
| 1. Limpieza de fotos | `scripts/limpiar_media.py --aplicar` (en el contenedor de la API) | Borra del disco las fotos de noticias borradas, las quitadas de una noticia y las subidas que nadie guardó en 24 h. Escribe el [índice](#fotos-el-índice) | — |
| 2. Base de datos | `backup_hockey.sh` | Dump completo, verificado y **cifrado** (GPG AES-256) | `DRIVE_FOLDER` (`backups/hockey-bari`): **un archivo por día, se guardan 30 días** |
| 3. Fotos | `backup_media.sh` | `rclone sync` de la carpeta de fotos (incremental) | `MEDIA_DRIVE_FOLDER` (`backups/fotos-hockey`): **espejo de anoche**, sin historial |

- **Si un paso falla, los otros igual corren**, y al final el script sale con error nombrando qué falló. Con `KUMA_PUSH_URL`, Uptime Kuma avisa por Telegram si falló algún paso **y también si el backup no corrió** (no recibió el pulso diario).
- **Base y fotos van juntas.** La base dice qué foto es de qué noticia; las fotos solas no alcanzan. Por eso se restauran **del mismo día**, y como el backup de fotos es siempre el de anoche, eso significa **el dump más reciente**.
- **Borrar es definitivo.** Una noticia borrada se va con sus fotos esa misma noche, también de Drive. El backup protege contra perder el servidor, no contra un borrado hecho a propósito.
- **Lo indispensable para no perder nunca el backup:** la passphrase de los dumps guardada **fuera del VPS** (sin ella los dumps son ilegibles) y la [prueba de restauración](#prueba-de-restauración-al-instalar-y-cada-tanto) hecha cada tanto.

Los scripts de `backups/` que comparten las dos páginas del VPS (`pagina-hockey-bariloche` y `pagina-AAH`) son **idénticos**: `backup_hockey.sh`, `restore_hockey.sh`, `backup_media.sh`, `restore_media.sh` y `restore_completo.sh`. Todo lo que cambia entre páginas y entornos vive en `backups/.env.<entorno>`. Al corregir uno, copiar el mismo archivo a la otra página. `backup_diario.sh` solo difiere en el ejemplo de cron de la cabecera.

### Qué hacer en cada caso

| Situación | Qué hacer |
|---|---|
| **¿Anda el backup?** | Mirar el final de `backups/backup.log` (`tail -n 40`): cada noche debe terminar en `Backup diario completo`. Kuma avisa solo si falla |
| **Backup a mano** (antes de una migración o un cambio grande) | `./backups/backup_diario.sh vps` (todo) o `./backups/backup_hockey.sh vps` (solo base) |
| **Se rompieron datos** (migración, error de carga) | Restaurar **solo la base** con el dump de antes del problema ([Restaurar desde un backup](#restaurar-desde-un-backup)). Ver el aviso de abajo |
| **Se perdieron o dañaron fotos** | Restaurar **solo las fotos** ([Fotos: restaurar](#fotos-restaurar)). La base está bien |
| **Se perdió el VPS entero** | Ver [Desastre total](#desastre-total-se-perdió-el-vps) |
| **Comprobar que el backup sirve** | [Prueba de restauración](#prueba-de-restauración-al-instalar-y-cada-tanto), sin tocar producción |
| **El backup de fotos falló con «el backup borraría N archivos de Drive»** | Esa noche se iban a borrar más fotos que el tope o más de la mitad del backup, y **no se borró nada**. El log lista los primeros archivos. Si fue a propósito (se borraron muchas noticias): `MEDIA_PERMITIR_BORRADO_MASIVO=1 ./backups/backup_media.sh vps`. Si no, averiguar qué pasó **antes** de correrlo. Con pocas fotos (los primeros meses) esto salta seguido: borrar una noticia puede ser más de la mitad del backup |
| **El backup falló por el testigo** (`no está .media-raiz`) | La carpeta de fotos no está donde se espera (disco no montado, ruta mal escrita en `.env.vps`). No crear el testigo hasta confirmar que la carpeta es la correcta |
| **Se perdió la passphrase** | Los dumps viejos no se recuperan. Generar una nueva, guardarla fuera del VPS y hacer un backup ya. Mientras tanto, el [índice de fotos](#fotos-el-índice) es lo único que vincula fotos con noticias |

> **Ojo al restaurar solo la base con un dump viejo.** Las noticias creadas después de ese dump desaparecen de la base, pero sus fotos siguen en el disco. **Esa noche la limpieza las borra** por no tener dueño, y el backup de fotos borra también su copia en Drive. `restore_hockey.sh` lo **avisa al terminar** (con `API_CONTAINER` en el `.env`), con la lista de noticias afectadas según el índice:
>
> ```
> ATENCIÓN: 1 fotos de la carpeta no son de ninguna noticia de la base restaurada.
> Según el índice de anoche, eran de:
>   - #25 «Final del Clausura» (2026-12-12): 1 foto
> ```
>
> Si el dump era el correcto, no hay nada que hacer. Si te equivocaste, restaurá el correcto **antes de la 1:00**, o comentá la línea del cron hasta resolverlo.

### Desastre total (se perdió el VPS)

`restore_completo.sh` hace la restauración entera desde Drive: fotos, el **último** dump (el que corresponde a las fotos de anoche) y la revisión final.

1. Servidor nuevo con Docker, `rclone` (con el remoto `drive` configurado, ver [Dependencias](#dependencias-gpg-y-rclone)), `gpg` y el repo clonado en `/root/proyectos/pagina-hockey-bariloche`.
2. Configurar `.env` (con `MEDIA_HOST_DIR=/srv/media/hockey`) y `backups/.env.vps` (con todo lo de la [tabla de configuración](#configuración-por-entorno)).
3. Crear la carpeta de fotos y levantar los contenedores:
   ```bash
   mkdir -p /srv/media/hockey
   docker compose up -d --build
   ```
4. Restaurar todo (pide confirmación y la passphrase de los dumps):
   ```bash
   ./backups/restore_completo.sh vps
   ```
   Al final tiene que decir *OK: todas las fotos que la base espera están en la carpeta*.
5. Volver a poner la línea del cron ([Backup automático en el VPS](#backup-automático-en-el-vps)).

Para usar un dump puntual en vez del último: `./backups/restore_completo.sh vps /ruta/al/archivo.dump.gpg`.

### Base de datos: detalle

`backup_hockey.sh` y `restore_hockey.sh` generan y restauran archivos `.dump.gpg`: un dump binario de PostgreSQL (formato custom, `-Fc`) **cifrado con GPG simétrico AES-256**. El cifrado existe porque los backups salen del servidor: un `.dump` en claro contiene los datos personales de jugadores y los hashes de contraseñas. Las fotos, en cambio, van sin cifrar: ya son públicas.

### Scripts disponibles

| Script | Uso |
|--------|-----|
| `backup_diario.sh` | **El que corre el cron.** Limpieza de fotos → backup de la base → backup de fotos, y avisa a Uptime Kuma |
| `backup_hockey.sh` | Genera un backup cifrado de la base y, en `vps`, lo sube a Google Drive |
| `restore_hockey.sh` | Restaura la base desde un `.dump.gpg` (o un `.dump` viejo sin cifrar) |
| `backup_media.sh` | Espeja la carpeta de fotos de noticias en Google Drive (`rclone sync`) |
| `restore_media.sh` | Restaura las fotos desde Drive o desde una carpeta local (ej. lo bajado de la web de Drive) |
| `restore_completo.sh` | Desastre total: fotos + el último dump de Drive + revisión, en orden |

Todos reciben un argumento de entorno (`local` o `vps`) y leen su configuración desde `backups/.env.<entorno>`.

### Configuración por entorno

| Variable | Obligatoria | Descripción |
|----------|-------------|-------------|
| `CONTAINER_NAME` | sí | Nombre del contenedor de PostgreSQL |
| `DB_USER` | sí | Usuario de la base. Debe poder hacer `DROP`/`CREATE DATABASE` para restaurar |
| `DB_NAME` | sí | Nombre de la base |
| `BACKUP_PATH` | sí (backup) | Carpeta destino de los dumps. **Ruta absoluta y debe existir**: el script no la crea |
| `BACKUP_PASSPHRASE` | sí (backup) | Passphrase de cifrado GPG |
| `DRIVE_REMOTE` | no (default `drive`) | Remoto de rclone. Cada cuenta de Google es un remoto distinto |
| `DRIVE_FOLDER` | sí en `vps` | Carpeta de los dumps en Drive. Una por proyecto |
| `RETENTION_DAYS` | no (default `30`) | Días de retención de los dumps, local y en Drive |
| `API_CONTAINER` | sí (`backup_diario.sh`, `restore_completo.sh`) | Contenedor de la API, donde corre la limpieza de fotos. En `restore_hockey.sh` y `restore_media.sh` activa la revisión de fotos contra la base al terminar |
| `MEDIA_HOST_DIR` | sí (fotos) | Carpeta de fotos en el host. La misma que `MEDIA_HOST_DIR` del `.env` del proyecto |
| `MEDIA_DRIVE_FOLDER` | sí en `vps` | Carpeta de Drive para las fotos. Sin ella, `backup_media.sh` no sube nada. **Al lado** de la de dumps, nunca adentro |
| `MEDIA_MAX_BORRADOS` | no (default `300`) | Tope de archivos borrados en Drive por corrida (3 por foto). Si se pasa, o si se borraría más de la mitad del backup, el sync no corre |
| `KUMA_PUSH_URL` | no | Monitor *Push* de Uptime Kuma: recibe un pulso por noche, `down` si falló un paso |

`backups/.env.vps` de esta página. El usuario y la base se toman del `.env` del proyecto para no duplicar credenciales:

```bash
PROJECT_PATH="/root/proyectos/pagina-hockey-bariloche"
source "$PROJECT_PATH/.env"

CONTAINER_NAME="hockey_db"
DB_USER=$POSTGRES_USER
DB_NAME=$POSTGRES_DB
BACKUP_PATH="/root/proyectos/pagina-hockey-bariloche/backups"

DRIVE_REMOTE="drive"
DRIVE_FOLDER="backups/hockey-bari"

RETENTION_DAYS=30

BACKUP_PASSPHRASE='...'

# Fotos de noticias y backup diario
API_CONTAINER="hockey_api"
MEDIA_HOST_DIR="/srv/media/hockey"
MEDIA_DRIVE_FOLDER="backups/fotos-hockey"
#MEDIA_MAX_BORRADOS=300
#KUMA_PUSH_URL="http://localhost:3001/api/push/XXXXXXXX"
```

El de AAH usa otro remoto (`drive_AAH`, otra cuenta de Google) y sus propias carpetas. **Las carpetas de Drive no se comparten entre proyectos ni entre dumps y fotos:** la limpieza por retención borra todo lo que haya en la carpeta de dumps, y `rclone sync` deja la de fotos idéntica a la carpeta local, así que compartirlas haría que uno borre los backups del otro.

Los archivos `.env.*` están en `.gitignore` y **nunca** se versionan.

> **Permisos:** el `.env.<entorno>` contiene la passphrase. Con `644` cualquier usuario del
> sistema puede leerla. Dejarlo en `600` (solo el dueño):
>
> ```bash
> chmod 600 backups/.env.vps
> chmod 600 .env               # el .env del proyecto tiene aún más secretos
> ```
>
> El script avisa si detecta permisos distintos de `600` o `400`.

### La passphrase

Es lo único que protege los dumps subidos a Drive. Requisitos:

- **30+ caracteres aleatorios.** No una frase memorizable ni una reutilizada de otro lado.
- **Sin comilla simple (`'`).** En el `.env` va entre comillas simples y dentro de ese
  formato no hay forma de escaparla. Cualquier otro carácter es literal y seguro.
- **Comillas simples, no dobles.** El `.env` se lee con `source`: con comillas dobles bash
  expande `$` y las comillas invertidas, y el backup queda cifrado con una passphrase
  distinta de la que figura en el archivo, sin ningún error visible.

```bash
openssl rand -base64 33
```

> **Custodia:** guardar la passphrase **también fuera del VPS** (gestor de contraseñas). Si
> se pierde el servidor y la passphrase estaba únicamente ahí, los backups de Drive quedan
> indescifrables — que es exactamente el escenario para el que existe el backup.
>
> Anotar **desde qué fecha rige**. Si se rota, los backups anteriores siguen necesitando la
> passphrase vieja: GPG no reencripta nada retroactivamente.

### Hacer un backup manualmente

```bash
./backups/backup_diario.sh vps       # todo: limpieza, base y fotos
./backups/backup_hockey.sh vps       # solo la base
./backups/backup_hockey.sh local     # base, en local (necesita BACKUP_PASSPHRASE en .env.local)
```

Salida esperada de la base:

```
[2026-07-23_22-40-00] Iniciando backup (vps) de 'hockey_db' en 'hockey_db'...
[2026-07-23_22-40-01] Verificando el dump...
[2026-07-23_22-40-01] Dump válido: 25 tablas con datos, 1.5M sin cifrar.
[2026-07-23_22-40-01] Cifrando (AES-256)...
[2026-07-23_22-40-01] Verificando el descifrado...
[2026-07-23_22-40-02] Backup generado: .../backup_hockey_db_2026-07-23_22-40-00.dump.gpg (1.2M)
[2026-07-23_22-40-02] Subiendo a drive:backups/hockey-bari ...
[2026-07-23_22-40-55] Subido: drive:backups/hockey-bari/backup_hockey_db_...dump.gpg
[2026-07-23_22-40-56] Backup finalizado correctamente: backup_hockey_db_...dump.gpg
```

El archivo generado tiene el formato `backup_<DB_NAME>_YYYY-MM-DD_HH-MM-SS.dump.gpg`.

### Qué hace el script de la base

1. Valida la configuración y que `BACKUP_PATH` exista.
2. Genera el dump con `pg_dump -Fc` en un archivo temporal.
3. **Verifica el dump** con `pg_restore -l` y comprueba que contenga datos de al menos una
   tabla. Si no, aborta.
4. **Cifra** con GPG simétrico AES-256. La passphrase se pasa por *file descriptor*, nunca
   como argumento: los argumentos de un proceso son visibles con `ps`.
5. **Verifica el cifrado** descifrando y comparando byte a byte contra el original.
6. Borra el dump en claro. Ante cualquier fallo también se borra el archivo a medias.
7. Solo en `vps`: sube a Drive con `rclone` y limpia lo que supere `RETENTION_DAYS` en la
   carpeta remota.
8. Limpia los backups locales que superen `RETENTION_DAYS`.
9. Avisa con `BACKUP OBSOLETO` y sale con error si no hay ningún backup de menos de 48 h.

La limpieza por retención corre **únicamente si el backup del día salió bien**. Si algo
falla antes, el script termina y los backups viejos quedan intactos.

### Restaurar desde un backup

```bash
# 1. Traer el archivo desde Drive
rclone lsl drive:backups/hockey-bari
rclone copy drive:backups/hockey-bari/backup_hockey_db_2026-07-23_01-00-01.dump.gpg /tmp/

# 2. Restaurar (pide la passphrase y, en vps, confirmación)
./backups/restore_hockey.sh vps /tmp/backup_hockey_db_2026-07-23_01-00-01.dump.gpg
```

La API puede quedar levantada: el script corta las conexiones a la base justo antes del
`DROP DATABASE`, y al terminar usa el contenedor de la API para revisar las fotos. Si
igual fallara el `DROP` (la API se reconectó en ese instante), volver a correrlo.

El script detecta por la extensión si el archivo está cifrado, así que sirve igual para los
`.dump` viejos sin cifrar. La passphrase **se pide por teclado** (no sale del `.env`): un
backup se descifra con la passphrase del entorno donde **se generó**, que puede no ser el
de destino (por ejemplo, un dump del VPS restaurado en local).

**El orden importa: valida antes de destruir.** Descifra a un temporal (borrado siempre),
verifica el dump con `pg_restore -l` y cuenta sus tablas con datos, y **recién entonces**
hace `DROP DATABASE`. Una passphrase equivocada o un archivo corrupto abortan con la base
intacta. En `local` corre directo; en `vps` pide `¿Continuar? [s/N]` antes de tocar nada.

**La configuración propia de la base se conserva.** Lo que se fijó con `ALTER DATABASE …
SET` (el `jit = off` de la migración 0051) no viaja en el dump. El script lo lee de la base
actual antes de borrarla y lo reaplica a la nueva (`Reaplicando configuración de la base:
jit = off` en el log). Antes se perdía en silencio y la portada volvía a tardar segundos.

**Revisión de fotos al terminar** (si `API_CONTAINER` está en el `.env`): corre
`limpiar_media.py --al-restaurar` y avisa de las fotos que quedaron sin dueño (ver el
aviso de [Qué hacer en cada caso](#qué-hacer-en-cada-caso)). No hace fallar la restauración.

> El script trae una opción `reset` (tercer argumento, solo `local`) que pisa las
> contraseñas con `test1234` usando `backend/db/dev_seed/reset_passwords_local.sql`. Ese
> archivo es de AAH y acá no existe: con `reset` la base se restaura igual y el paso final
> falla con «no se encontró …». El script es el mismo en las dos páginas, por eso la opción
> sigue ahí.

### Backup automático en el VPS

Un cron job por proyecto, ejecutando como `root`. El de esta página, a la **1:00**:

```
0  1 * * * /root/proyectos/pagina-hockey-bariloche/backups/backup_diario.sh vps >> /root/proyectos/pagina-hockey-bariloche/backups/backup.log 2>&1
30 3 * * * /root/proyectos/pagina-AAH/backups/backup_diario.sh vps >> /root/proyectos/pagina-AAH/backups/backup.log 2>&1
```

Hasta diciembre de 2026 la línea de esta página corría `backup_hockey.sh` (solo la base).
Con las fotos pasa a `backup_diario.sh`, que hace la limpieza, la base y las fotos.

```bash
crontab -l          # ver
crontab -e          # editar
```

> **La ruta del `>>` tiene que existir.** El shell abre el archivo de salida *antes* de
> ejecutar el comando: si el directorio no existe, la redirección falla y el script **no
> llega a ejecutarse**. No queda dump, ni log, ni error visible en ningún lado. Es la causa
> del corte de backups de julio de 2026 (ver más abajo).

Para probar el cron sin esperar al horario, ejecutar **la línea completa**, con el redirect
incluido — no alcanza con correr el script suelto, porque el fallo puede estar en el
redirect:

```bash
bash -c 'cd / && /root/proyectos/pagina-hockey-bariloche/backups/backup_diario.sh vps >> /root/proyectos/pagina-hockey-bariloche/backups/backup.log 2>&1'
echo "exit=$?"
```

En el log cada línea lleva el paso: `[diario]`, `[fotos]` o sin etiqueta para la base. Qué buscar:

- `Backup diario completo` — la noche salió bien.
- `Backup diario con errores: …` — nombra los pasos que fallaron (`limpieza`, `base`, `fotos`); el detalle está más arriba en el mismo log.
- `BACKUP OBSOLETO` — no hay ningún dump de menos de 48 horas. Es la señal de que el cron dejó de correr.
- `BACKUP_PATH no existe` — el script aborta en vez de crear la carpeta. Pasa cuando se mueve el proyecto y el `.env.vps` quedó apuntando a la ruta vieja.

**Aviso por Telegram con Uptime Kuma** (ya instalado en el VPS, ver el repo `proxy-vps`):

1. En Kuma: *Add New Monitor* → tipo **Push**. Nombre: «Backup Hockey Bariloche». *Heartbeat Interval*: `93600` segundos (26 h: un día más un margen).
2. Copiar la *Push URL* que muestra y ponerla en `backups/.env.vps` como `KUMA_PUSH_URL` (sin los parámetros `?status=…`, los agrega el script).
3. Guardar el monitor con la notificación de Telegram.

Desde ahí Kuma avisa si una noche falla algún paso (`down` con el detalle) **o si no llega el pulso**: el cron dejó de correr, el VPS estaba apagado, el script se colgó.

### Fotos: backup

`backup_media.sh` corre `rclone sync` de la carpeta a `MEDIA_DRIVE_FOLDER`:

- **Incremental:** solo sube lo nuevo.
- **Refleja los borrados, en forma definitiva** (`--drive-use-trash=false`, sin carpeta de borrados). El backup protege contra perder el VPS, no contra borrar una noticia.
- Las fotos van sin cifrar: ya son públicas.
- Corre con `nice`/`ionice` para no frenar a las páginas.

Tres protecciones contra borrar el backup entero por error:

1. **Archivo testigo.** Si la carpeta no tiene `.media-raiz` (disco no montado, ruta mal escrita), el script no corre. Un `sync` desde una carpeta vacía borraría todo Drive.
2. **Conteo previo de borrados.** Antes de tocar nada, el script cuenta cuántos archivos borraría el sync. Si son **más que el tope** (`MEDIA_MAX_BORRADOS`, 300 archivos ≈ 100 fotos) **o más de la mitad del backup**, no corre: no borra nada, lista los primeros archivos y falla. La regla de la mitad es la que protege un backup chico: con pocas fotos todo entra por debajo de cualquier tope fijo, y una carpeta vacía con testigo lo vaciaría. Si el borrado fue a propósito, correrlo una vez a mano con permiso explícito: `MEDIA_PERMITIR_BORRADO_MASIVO=1 ./backups/backup_media.sh vps`.
3. **`--max-delete`** de rclone, como último resguardo. Solo no alcanza: rclone borra **hasta** el tope y recién ahí corta (verificado en AAH).

### Fotos: el índice

Cada noche, la limpieza escribe **`indice-fotos.csv`** en la carpeta de fotos, justo antes del backup, así que viaja a Drive con ellas. Tiene una fila por foto de cada noticia:

```
id_noticia;titulo;publicada;orden;id_foto;archivos
25;Final del Clausura;2026-12-12;1;d14bdb82-…;2026/12/d14bdb82-…-800.webp 2026/12/d14bdb82-…-1600.webp …
```

Es una **copia de lo que ya dice la base** (tabla `media`), guardada en otro lugar. Con la base no hace falta. Sirve en un caso: **se perdió el backup de la base** (lo más probable: se perdió la passphrase) **y quedaron las fotos**. Con el índice se sabe qué fotos eran de qué noticia y en qué orden.

- Se abre con Excel o LibreOffice (separado por `;`, UTF-8).
- No se publica en el sitio: nginx solo sirve los `.webp`.
- Lo regenera cada limpieza con `--aplicar`. La restauración desde carpeta lo trae; si el destino ya tiene uno distinto, deja el del backup como `indice-fotos-del-backup.csv`.

### Fotos: cómo se llaman los archivos

La base guarda la ruta exacta de cada archivo (tabla `media`). Una foto vuelve a verse en su noticia **solo si el archivo queda en la misma ruta y con el mismo nombre**:

```
2026/12/3f9c2a7e-5b1d-4c8e-9a0f-7d2e6b4c1a90-800.webp
│    │  └────────────── id de la foto (UUID) ──────────────┘ └ ancho en px
│    └ mes en que se subió
└ año
```

- Cada foto son hasta 3 archivos con el mismo id: `-800`, `-1600` y `-2560` (menos si la original era más chica; por ejemplo `-800` y `-1000`).
- **Los nombres son aleatorios**: no son correlativos y no dicen de qué noticia son. La foto se sube antes de que exista la noticia. **Qué foto es de qué noticia, y en qué orden, está solo en la base** (y en el índice).
- Volver a subirlas desde el panel no las recupera: cada subida crea una foto nueva, con otro nombre, que la base no conoce.

### Fotos: restaurar

`restore_media.sh` acepta dos orígenes. En los dos casos **no borra nada** del destino (si un archivo ya está, se deja) y al final verifica la copia.

**1. Desde Drive (lo normal).** rclone baja la carpeta directo al servidor:

```bash
cd /root/proyectos/pagina-hockey-bariloche
./backups/restore_media.sh vps                         # a la carpeta de la página (pide confirmación)
./backups/restore_media.sh vps --hacia /tmp/prueba     # a otra carpeta, para probar sin tocar nada
```

**2. Desde una carpeta local** (sin rclone, o si las fotos se bajaron a mano):

1. En la web de Drive, botón derecho sobre la carpeta de fotos (`backups/fotos-hockey`) → **Descargar**. Drive arma uno o varios `.zip`.
2. Subir los `.zip` al VPS y descomprimirlos **todos en la misma carpeta**, por ejemplo `/tmp/fotos-bajadas`.
3. Pasar la carpeta que **contiene las carpetas de los años** (`2026/`, `2027/`…). Si al descomprimir quedó una carpeta de más (`/tmp/fotos-bajadas/fotos-hockey/2026/…`), apuntar a esa:

```bash
./backups/restore_media.sh vps --desde /tmp/fotos-bajadas/fotos-hockey
```

Solo copia los archivos con la forma de nombre del sistema (y el índice); los demás se informan. Si ninguno la tiene (típicamente porque `--desde` apunta una carpeta más arriba), no copia nada y avisa. Si un archivo ya existe en el destino con otro contenido, no lo pisa y sale con error.

**Después de restaurar** a la carpeta real de la página, el script compara con la base (con `API_CONTAINER` en el `.env`) e informa las fotos que la base espera y no aparecieron. Si además se restaura la base, **usar el dump del mismo día**.

**Una foto borrada no se puede recuperar** (el borrado es definitivo): la noticia se vuelve a cargar con la foto original.

### Prueba de restauración (al instalar y cada tanto)

Un backup que nunca se restauró no es un backup. Cada tanto, y siempre después de tocar los
scripts o la passphrase, sin tocar nada de producción:

```bash
# Fotos
./backups/backup_media.sh vps                              # asegura un backup al día
./backups/restore_media.sh vps --hacia /tmp/prueba-fotos   # restaura a una carpeta aparte
rclone check /srv/media/hockey /tmp/prueba-fotos --exclude ".subiendo-*" && echo "IDÉNTICAS"
rm -rf /tmp/prueba-fotos

# Base: restaurar en una base descartable
# (usar un .env con DB_NAME apuntando a una base de prueba)
./backups/restore_hockey.sh local /ruta/al/backup.dump.gpg
```

- Se compara con `rclone check` y no con `diff -r`: rclone no copia carpetas vacías, y `diff -r` las marcaría como diferencia aunque no falte ningún archivo.
- La prueba de fotos solo dice algo si **hay fotos**: con la carpeta vacía pasa siempre.
- Hacerla con la passphrase **del gestor de contraseñas**, no copiándola del `.env`: el punto es detectar un error de transcripción antes de necesitarla de verdad.

### Dependencias: gpg y rclone

```bash
rclone listremotes                       # debe aparecer el remoto de DRIVE_REMOTE (drive)
rclone lsl drive:backups/hockey-bari     # dumps en Drive
rclone lsl drive:backups/fotos-hockey    # fotos en Drive
gpg --version                            # si falta: apt install gnupg
```

Si `rclone` no está configurado, seguir la
[guía oficial de rclone con Google Drive](https://rclone.org/drive/). Para instalarlo:
`sudo apt install rclone` (alcanza la versión de la distribución).

**Probar los scripts de fotos en local sin tocar Drive:** rclone acepta una carpeta común como "remoto" definiéndolo por variables de entorno, sin `rclone config`:

```bash
mkdir -p /tmp/drive-falso
export RCLONE_CONFIG_PRUEBA_TYPE=local          # remoto "prueba:" = disco local
MEDIA_HOST_DIR="$PWD/media_local" DRIVE_REMOTE=prueba MEDIA_DRIVE_FOLDER=/tmp/drive-falso/fotos \
    ./backups/backup_media.sh local                                    # "sube" a /tmp/drive-falso/fotos
MEDIA_HOST_DIR="$PWD/media_local" DRIVE_REMOTE=prueba MEDIA_DRIVE_FOLDER=/tmp/drive-falso/fotos \
    ./backups/restore_media.sh local --hacia /tmp/fotos-restauradas    # "baja" a otra carpeta
rclone check media_local /tmp/fotos-restauradas --exclude ".subiendo-*" && echo IDÉNTICAS
```

En local, la API corre como root y las carpetas que crea en `media_local` quedan a su
nombre: restaurar **a** `media_local` falla por permisos. Antes, pasarla a tu usuario:
`docker compose exec api chown -R "$(id -u):$(id -g)" /media`.

### Problemas conocidos

**Corte de backups, 4 al 23 de julio de 2026.** Al mover el repo a
`/root/proyectos/pagina-hockey-bariloche/` para montar la segunda página, el `crontab` quedó
redirigiendo el log a `/root/proyectos/backups/backup.log`, un directorio que dejó de
existir. La redirección fallaba y el script nunca se ejecutaba: 19 días sin backups y sin
ninguna señal. De ahí vienen el chequeo de frescura de 48 h y la eliminación del `mkdir -p`
que antes creaba `BACKUP_PATH` en silencio.

**El `.env` del proyecto debe ser bash válido.** El `.env.<entorno>` hace `source` del `.env`
del proyecto. Un solo valor sin comillas con espacios o paréntesis es un error de sintaxis
que **aborta el `source` entero**, dejando vacías todas las variables posteriores:

```bash
APP_NAME=Hockey Bariloche API (DEV)      # rompe el source
APP_NAME="Hockey Bariloche API (DEV)"    # correcto
```

Verificar con `bash -n .env`. El script detecta el síntoma y lo reporta, pero conviene no
llegar a eso.

**Archivos de marzo de 2026 en `drive:backups/hockey`.** Dos dumps fueron subidos con otra
cuenta de Google y el remoto actual no puede borrarlos (`403 insufficientFilePermissions`).
Aparecen como error en la limpieza pero no afectan el backup. Se borran a mano desde la web
de Drive con la cuenta dueña. La carpeta `backups/hockey` quedó obsoleta al pasar a
`backups/hockey-bari` y contiene los dumps **sin cifrar** anteriores a julio de 2026.

---

## Fotos de noticias

Desde diciembre de 2026 las fotos de las noticias se suben al servidor (antes era un
enlace a la foto de otro sitio en `imagen_url`). Es el mismo sistema que la página de AAH.
El editor sube el original y el servidor guarda **tres versiones WebP** (800, 1600 y 2560 px
de ancho, sin agrandar, calidad 85) sin metadatos. El original no se guarda.

### Dónde viven

Una carpeta por página en el disco del VPS, fuera del repo y de Docker:
**`/srv/media/hockey/`**. Ningún deploy, `git pull` ni `docker compose down -v` la toca.

```
/srv/media/hockey/
├── .media-raiz                  ← archivo testigo (sin él no corren la limpieza ni el backup)
├── indice-fotos.csv             ← qué foto es de qué noticia (ver Backups → Fotos: el índice)
└── 2026/12/<uuid>-800.webp      ← una foto = 3 archivos (o menos si es chica)
             <uuid>-1600.webp
             <uuid>-2560.webp
```

- El `.env` del proyecto la indica en `MEDIA_HOST_DIR`. Docker la monta en `hockey_api`
  (lectura y escritura, en `/media`) y en `hockey_proxy` (solo lectura, en `/srv/media`).
  En local, sin la variable, es `./media_local` (en `.gitignore`).
- **nginx la sirve directo** en `/media/...`, sin pasar por la API, con caché de un año
  (`immutable`): una foto nunca cambia de contenido. Solo responde a nombres con la forma
  exacta que genera el sistema; cualquier otra cosa bajo `/media/` es 404.
- `/api/media` es el único endpoint que acepta cuerpos de hasta 21 MB
  (`client_max_body_size 21m`); el resto sigue en el 1 MB por defecto de nginx. NPM está en
  25 MB (compartido entre las páginas).
- En la base, cada foto es una fila de `media` (migración `0052`), con sus versiones y su
  tamaño.
- **Cuota por página:** `MEDIA_CUOTA_BYTES` (5 GB). Cada página tiene su base, así que lo
  usado es la suma de sus fotos. Para ampliarla: cambiar el `.env` y
  `docker compose up -d api` (`restart` no relee el `.env`).

### Subida y procesamiento

- `POST /api/media` (campo `archivo`, hasta 20 MB): Pillow + pillow-heif. Se valida el
  **contenido** (JPEG, PNG, WebP o HEIC), no la extensión; se aplica la orientación EXIF,
  se pasa a sRGB y se recodifica sin metadatos. Nombres UUID.
- **Cola:** se procesa de a una foto por vez (`MEDIA_CONCURRENCIA`); las demás esperan hasta
  45 s y si no, 503 «probá de nuevo». La espera tiene que entrar en los 60 s con que NPM
  corta una respuesta.
- **Cuota:** control rápido antes de procesar y definitivo, con el tamaño real, bajo un
  lock de Postgres.
- El panel sube con un timeout propio de 3 min, y la vista previa de notas externas con
  90 s (el general de axios es 10 s).

### En el panel y en el sitio

- **Panel** (`/admin/noticias`, EDITOR/ADMIN/SUPERUSUARIO): hasta 4 fotos por noticia, se
  ordenan con flechas (la primera es la principal) y se quitan. Botón **Editar**: textos y
  fotos; las fotos quitadas se borran recién al guardar.
- **Compartir nota externa:** la vista previa lee la nota (título, copete y foto). Si trae
  foto, el servidor la **descarga y la guarda como foto propia** (los diarios cambian o
  bloquean las suyas). Toda URL que pide un usuario pasa por `utils/descarga_segura.py`:
  solo `http(s)` a direcciones públicas, también en cada redirección, con timeout y tope de
  bytes. No usar `httpx` directo con URLs de usuarios.
- **Instagram:** el servidor no puede leer la foto de un post (Instagram no muestra nada sin
  login). Los posts y reels se ven **insertados** en el detalle (embed oficial,
  `utils/instagram.ts` + `EmbedInstagram`). Con un link de Instagram no se llama a la vista
  previa y el link se guarda aunque no se toque el botón. La miniatura es **opcional**: sin
  foto, el home y el listado muestran el recuadro «Ver publicación de Instagram».
- **Enlaces a otros sitios, siempre en una pestaña nueva.** El detalle de una nota externa
  no redirige: muestra la noticia y el botón «Leer la nota completa en ‹sitio› ↗».
- **Sitio público:** `srcset`/`sizes` con las tres versiones. Miniaturas del home y del
  listado en 16:9, recortadas un poco hacia arriba (`object-position: 50% 30%`). En el
  detalle, un carrusel tipo «escenario»: fondo liso, cada foto entera con su forma, el alto
  lo da la más vertical (con tope de pantalla), pasa cada 6 s, flechas y puntos, se frena
  con el mouse encima o navegando con teclado y no avanza solo con «reducir movimiento».
- **Noticias viejas:** las que tienen la foto enlazada de otro sitio en `imagen_url` se
  siguen viendo igual hasta que se les suban fotos (al guardar con fotos, el enlace se
  limpia). Si esa foto deja de cargar, sale la imagen genérica.

### Ciclo de vida y borrado

1. Al subirla queda **suelta**. Al guardar la noticia, se vincula (hasta 4, en orden).
2. Si se quita de la noticia, se descarta antes de guardar o **se borra la noticia**, queda
   **marcada para borrar**: desaparece del sitio y libera la cuota en el momento. Borrar una
   noticia es **definitivo** (no hay borrado lógico) y el trigger `trg_noticia_marca_media`
   marca sus fotos.
3. Las sueltas que nadie guardó en 24 h también se marcan.
4. **Esa noche**, `scripts/limpiar_media.py` borra los archivos y la fila, y el backup lo
   refleja en Drive. **Es definitivo**: no hay papelera.

La limpieza también concilia disco y base: borra archivos sin fila (una subida que falló a
mitad) e informa fotos vigentes con archivos faltantes (sale con error para que el cron
avise). Borra las carpetas de año/mes que quedaron vacías, salvo la del mes en curso. Sin el
testigo `.media-raiz` no corre.

```bash
docker compose exec -T api python3 scripts/limpiar_media.py            # muestra qué haría
docker compose exec -T api python3 scripts/limpiar_media.py --aplicar  # lo hace
```

**Caché de Cloudflare:** una foto borrada puede seguir en la caché de Cloudflare. Si el
`.env` del proyecto tiene `CF_API_TOKEN` (permiso *Cache Purge*) y `CF_ZONE_ID`, la
limpieza purga sus URLs, con y sin `www` (el dominio sale de `SITE_URL`, el mismo del
sitemap). Si no, queda hasta que Cloudflare la descarte (las URLs son UUID: nadie las
adivina).

### Backup y restauración

Ver [Backups](#backups): el backup de fotos, el índice y la restauración están documentados
junto con el de la base.

---

## Deploy en producción

### Requisitos del servidor

- Docker y Docker Compose
- Puerto 80 disponible
- Dominio apuntando al servidor (`hockeybariloche.com.ar`)

### Pasos

1. Clonar el repositorio en el servidor.
2. Crear el archivo `.env` con valores de producción (ver sección [Configuración del entorno](#configuración-del-entorno)).
3. Asegurarse de que `COOKIE_SECURE=True`, `ENVIRONMENT=production`, `ENABLE_SWAGGER=False`.
4. Crear la carpeta de fotos con su testigo y poner `MEDIA_HOST_DIR=/srv/media/hockey` en el `.env`:
   ```bash
   mkdir -p /srv/media/hockey && touch /srv/media/hockey/.media-raiz
   ```
5. Levantar:
   ```bash
   docker compose up --build -d
   ```
6. Verificar que los contenedores corren:
   ```bash
   docker compose ps
   ```

### Nginx

El archivo `nginx.conf` configura el proxy para producción con el dominio `hockeybariloche.com.ar`. Para desarrollo local se usa `nginx.local.conf` (versionado: los cambios de rutas van en los dos). Además del frontend y la API, sirve las fotos de noticias en `/media/` y acepta subidas de hasta 21 MB solo en `/api/media` (ver [Fotos de noticias](#fotos-de-noticias)).

### Variables de entorno críticas para producción

| Variable | Valor recomendado |
|----------|-------------------|
| `COOKIE_SECURE` | `True` |
| `ENVIRONMENT` | `production` |
| `ENABLE_SWAGGER` | `False` |
| `JWT_SECRET` | String aleatorio de al menos 64 caracteres |
| `POSTGRES_PASSWORD` | Contraseña fuerte |
| `FRONTEND_URL` | URL pública del sitio |
| `CORS_ALLOW_ORIGINS` | URL pública del sitio |
| `MEDIA_HOST_DIR` | `/srv/media/hockey` (sin esto las fotos quedarían en `./media_local`, dentro del repo) |
| `MEDIA_CUOTA_BYTES` | `5368709120` (5 GB) |

---

## Logs y diagnóstico

```bash
# Ver logs en tiempo real de todos los servicios
docker compose logs -f

# Logs de un servicio específico
docker compose logs -f api
docker compose logs -f frontend
docker compose logs -f db

# Abrir shell en el contenedor de la API
docker compose exec api bash

# Conectarse a la base de datos
docker compose exec db psql -U hockey_user -d hockey
```

---

*Versión 1.0 — Sistema de Gestión Hockey Pista Bariloche*
