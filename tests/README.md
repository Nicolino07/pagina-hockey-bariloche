# Tests del backend

Por defecto `conftest.py` usa la base de desarrollo (`hockey_db`) y los tests
**dejan datos escritos** ahí. Para no ensuciarla, se puede pasar una base
descartable en `TEST_DATABASE_URL`: la app y los tests usan esa en su lugar.

Los tests de fotos (`test_media.py`) **solo corren contra una base
descartable** (con `test` en el nombre); sin ella se saltean.

## Base descartable

Se arma con el esquema de la base de desarrollo (sin datos) y se lleva a la
última migración con alembic. Así prueba también las migraciones nuevas.
`db/init` no sirve para esto: está desfasado de Alembic (ver `CLAUDE.md`).

Desde la raíz del repo, con `hockey_db` levantado:

```bash
# 1. Postgres descartable en su propia red
docker network create hockey_test_net
docker run -d --rm --name hockey_test_db --network hockey_test_net \
  -e POSTGRES_DB=hockey_test -e POSTGRES_USER=hockey_test -e POSTGRES_PASSWORD=hockey_test \
  postgres:15
# esperar unos segundos a que acepte conexiones

# 2. Esquema de desarrollo, sin datos, dueños ni permisos
docker exec hockey_db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --schema-only --no-owner --no-privileges' \
  | docker exec -i hockey_test_db psql -q -U hockey_test -d hockey_test
# pg_dump --schema-only no trae la fila de alembic_version: copiarla
VERSION=$(docker exec hockey_db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT version_num FROM alembic_version"')
docker exec hockey_test_db psql -U hockey_test -d hockey_test -c "INSERT INTO alembic_version VALUES ('$VERSION')"

# 3. Migraciones pendientes (las del código actual)
TEST_URL=postgresql://hockey_test:hockey_test@hockey_test_db:5432/hockey_test
docker run --rm --network hockey_test_net -v "$PWD/backend:/app" \
  -e DATABASE_URL=$TEST_URL -e JWT_SECRET=x -e RESEND_API_KEY=x \
  --entrypoint alembic pagina-hockey-bariloche-api upgrade head

# 4. Tests, con la imagen de la api y el código montado
docker run --rm --network hockey_test_net \
  -v "$PWD/backend:/app" -v "$PWD/tests:/app/tests" \
  -e TEST_DATABASE_URL=$TEST_URL -e JWT_SECRET=secreto-solo-para-tests -e RESEND_API_KEY=re_test \
  --entrypoint pytest pagina-hockey-bariloche-api -q -p no:cacheprovider tests

# 5. Limpiar
docker stop hockey_test_db && docker network rm hockey_test_net
```

Se puede correr varias veces sobre la misma base: los tests usan nombres al azar.

## Fallas conocidas (dic 2026)

Con la base vacía fallan 9 tests de clubes, equipos, partidos, personas y
torneos (`test_eliminar_*`, `test_restaurar_*`, `test_partido_completo_*`):
ya fallaban antes de las fotos de noticias (mismo resultado con el commit
`7c5b346`). No se investigaron.
