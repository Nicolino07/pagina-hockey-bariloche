# Sistema deportivo Hockey Pista

## Descripción
Sistema de gestión para torneos de hockey sobre pista.

- Resultados, goles, tarjetas y sanciones
- Tabla de posiciones automática
- Fixture por categoría (a implementar)
- Sección de noticias
- Exportación a Excel/PDF
- Sitio público + panel administrativo

## Stack
- **Backend:** Python 3.x, FastAPI, PostgreSQL
- **Frontend:** TypeScript, React
- **Otros:** Docker, SQLAlchemy.

## Estructura del proyecto
El proyecto se organiza en dos grandes carpetas, backend y frontend. 
Dentro de backend tenemos models/ routers/ schemas/ 
Dentro de Front las apis, paginas publicas y administratibas mas login.

- `/backend` - API FastAPI
- `/frontend` - App React
- Leer `Arbol_repositorio.txt` en la raíz para entender la estructura completa del proyecto

## Convenciones
- **Backend:** PEP8, docstrings en español, type hints obligatorios
- **Frontend:** camelCase para variables/funciones, PascalCase para componentes React
- **API:** respuestas en español, nombres de endpoints en inglés

## Deuda técnica conocida
- Falta documentación en funciones y endpoints
- Bugs visuales pendientes: [listá cuáles si los conocés]
- Fixture por categoría sin implementar

### Post-unificación partido/fixture (limpieza pendiente, no urgente)
- **Vista muerta `vw_fixture_partidos`** (`db/init/006_views.sql`): ya no la usa
  nadie (solo aparece en grants). Lee de `partido`, así que no rompe nada; se puede
  borrar (vista + su grant en `007_grants.sql`).
- **Schemas `FixturePartido*`** (`app/schemas/fixture_partido.py`:
  `FixturePartidoResponse/Create/Update/Preview`): siguen siendo el **contrato del
  fixture** (no son el modelo, que ya no existe). Funcionan bien; el nombre quedó
  histórico. Renombrarlos a algo como `FixturePartido*` → `PartidoProgramado*` sería
  más claro, pero implica tocar router + frontend. Opcional.
- ~~Marcador duplicado~~: resuelto en la 0051 (ver la sección de abajo).
- **`db/init` desfasado de Alembic** (dic 2026): una base armada desde cero no
  queda igual a una migrada. La 0051 trajo lo de la 0044 y la 0045 (penales y
  motivo de puntos), pero siguen distintos otros objetos: `vw_jugadores_participaron_torneo`
  (0034) falta, y difieren varias funciones y constraints. Para revisarlo: armar
  una base desde `db/init` en un contenedor descartable y comparar `pg_dump --schema-only`.

## Lecturas públicas livianas y JIT apagado (diciembre 2026)
La portada tardaba ~2 s en producción: `vw_partidos_detallados` supera
`jit_above_cost` y Postgres pasaba 0,9 s compilándola contra 87 ms
ejecutándola. Migración `0051`:
- **`jit = off` para la base** (también en `009_index.sql`). Vale para
  conexiones nuevas: después de aplicarla, reiniciar la API.
- **`vw_partidos_detallados` es solo para el detalle de un partido por id**
  (y el historial de 10 de un equipo, que necesita los goles). **No usarla en
  listados ni dentro de bucles**: planificarla cuesta ~8 ms por consulta.
  Para listas está **`vw_partidos_resumen`** (portada, Resultados, panel de
  partidos, fixture, playoff).
- **Un solo marcador**: `vw_resultado_partido` cuenta los goles una vez.
  `goles_local/visitante` → tabla de posiciones. `marcador_local/visitante` →
  lo que se muestra: en Sub 12 es el resultado manual (cuartos ganados), que la
  tabla ignora a propósito. La detallada y la resumen leen `marcador_*`; no
  volver a contar goles en otra vista.
- `/partidos/recientes` devuelve `PartidoResumen`: sin `torneo_id`, los últimos
  `limit` (máx. 200; la portada pide 8); con `torneo_id`, todos los del torneo.
  Orden: fecha desc (sin fecha al final), horario desc, id desc.
- El fixture precarga marcadores y relacionados (`_marcadores`,
  `_precargar_relacionados`): 7 consultas por listado en vez de una por renglón.

## Fotos de noticias subidas al servidor (diciembre 2026)

Portado de la página de AAH (mismo sistema, mismos scripts de backup). Reemplaza
el enlace a la foto de otro sitio en `noticias.imagen_url`. Detalle operativo en
`docs/documentacion-tecnica.md` → «Fotos de noticias» y «Backups»; manual de uso
de los backups (operación del VPS) en `docs/manual-backups.md`.
- **Tabla `media`** (migración `0052`): cada foto pertenece a **una sola
  noticia** (sin reutilización), hasta 4, `orden` 1..4 (la 1 es la principal).
  Recién subida queda suelta (`id_noticia` NULL). `borrado_en` = marcada para
  borrar: deja de verse y de contar para la cuota al instante. Las vincula solo
  `media_services.vincular_fotos` (deja la noticia con exactamente esas fotos).
- **Noticias sin borrado lógico** (0052 quitó `noticias.borrado_en`): borrar es
  definitivo y el trigger `trg_noticia_marca_media` marca sus fotos. La lógica
  está en `noticias_services`. Permisos: `require_noticias` = EDITOR, ADMIN y
  SUPERUSUARIO (los mismos que entran al panel).
- **Procesamiento** (`imagenes_services`): Pillow + pillow-heif; valida el
  contenido, aplica EXIF orientation, pasa a sRGB, WebP 85 en 800/1600/2560 sin
  agrandar, sin metadatos. Cola = semáforo en proceso, espera máx. 45 s (tiene
  que entrar en los 60 s de NPM). Cuota `MEDIA_CUOTA_BYTES` (5 GB) con doble
  control bajo advisory lock.
- **Almacenamiento** detrás de `media_storage.AlmacenamientoMedia`; hoy disco:
  `/srv/media/hockey` (`MEDIA_HOST_DIR`; en local `./media_local`) montado en la
  API (`/media`) y en `hockey_proxy` (`/srv/media`, solo lectura). **nginx sirve
  `/media/` directo** con regex estricta y caché `immutable`; `/api/media` es el
  único con `client_max_body_size 21m`. Los dos confs (`nginx.conf` y
  `nginx.local.conf`) llevan los bloques.
- **Toda URL que pide un usuario pasa por `utils/descarga_segura.py`** (anti-SSRF:
  solo IPs públicas, también en cada redirección). No usar httpx directo con
  URLs de usuarios. `preview-url` guarda la foto de la nota como foto propia.
  `url_externa` solo acepta http(s) (back) y se abre con `urlHttpSegura` (front).
- **Instagram:** el servidor no puede leer la foto. Posts/reels insertados en el
  detalle (`utils/instagram.ts` + `EmbedInstagram`, blockquote armado con la API
  del DOM en un contenedor que React no toca). Miniatura opcional.
- **Enlaces a otros sitios siempre en pestaña nueva**; el detalle de una nota
  externa no redirige.
- **Limpieza y backup:** `scripts/limpiar_media.py` (en `backup_diario.sh`, antes
  del backup; cron a la **1:00**). `backup_media.sh` hace `rclone sync`
  definitivo a `drive:backups/fotos-hockey` (al lado de `backups/hockey-bari`).
  Protecciones: testigo `.media-raiz` y conteo previo de borrados (aborta sin
  borrar si superan MEDIA_MAX_BORRADOS o la mitad del backup;
  `MEDIA_PERMITIR_BORRADO_MASIVO=1` para un borrado a propósito). Los scripts de
  `backups/` son idénticos a los de AAH: al corregir uno, copiarlo a la otra
  página. Marcar los nuevos con `git update-index --chmod=+x`.
- **Migrar antes de levantar la API nueva** cuando el código usa una tabla
  nueva: `docker compose run --rm --no-deps api alembic upgrade head`.
- **Tests de fotos** (`tests/test_media.py`): solo contra una base descartable
  (`TEST_DATABASE_URL`, ver `tests/README.md`).
- Las noticias viejas con `imagen_url` se siguen mostrando hasta que se les
  suban fotos. En local, `media_local` queda a nombre de root (la API corre como
  root).

## Comandos útiles
- Levantar proyecto: docker compose up 
- Levantar proyecto + cambios: docker compose up --build -d
- bajar proyecto: docker compose down
- bajar proyecto + limpieza de contenedores: docker compose down -v
