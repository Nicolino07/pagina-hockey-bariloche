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

## Comandos útiles
- Levantar proyecto: docker compose up 
- Levantar proyecto + cambios: docker compose up --build -d
- bajar proyecto: docker compose down
- bajar proyecto + limpieza de contenedores: docker compose down -v
