#!/bin/bash
#
# Restaura un backup de PostgreSQL sobre el contenedor Docker del entorno.
#
# Uso: ./restore_hockey.sh [local|vps] archivo.dump.gpg [reset]
#
#   Acepta tanto los backups cifrados nuevos (.dump.gpg) como los dumps en
#   claro viejos (.dump). Para los cifrados, la passphrase se pide por
#   teclado: NO se lee de backups/.env.<entorno>. Cada backup pudo haberse
#   generado con una passphrase distinta (la del entorno donde se corrió
#   backup_hockey.sh en ese momento), así que atarla al .env del entorno de
#   DESTINO era incorrecto — p. ej. restaurar en local un backup bajado del
#   VPS necesita la passphrase de .env.vps, no la de .env.local.
#
#   [reset] (opcional, SOLO entorno local): tras restaurar, pisa las contraseñas
#           de todos los usuarios que no sean superusuario con 'test1234', para
#           poder loguearse como cualquier ADMIN_CLUB/EDITOR y probar sus flujos
#           sobre datos reales. Se ignora/rechaza en entorno 'vps'.
#           Sin este argumento, el comportamiento es el habitual (base idéntica
#           a la del dump, con los hashes reales).
#
#   Si backups/.env.<entorno> define API_CONTAINER (proyectos con fotos de
#   noticias subidas), al final revisa las fotos contra la base restaurada y
#   avisa si hay fotos que la limpieza nocturna borraría (ver el paso 5).

set -euo pipefail

ENTORNO="${1:-local}"
BACKUP_FILE="${2:-}"
RESET="${3:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.$ENTORNO"

log() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] $*"; }
error() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] ERROR: $*" >&2; }

if [[ ! -f "$ENV_FILE" ]]; then
    error "no se encontró $ENV_FILE"
    exit 1
fi

if [[ -z "$BACKUP_FILE" ]]; then
    echo "Uso: ./restore_hockey.sh [local|vps] archivo.dump.gpg [reset]"
    exit 1
fi

# Guarda de seguridad: el reset de contraseñas de prueba es exclusivo de local.
if [[ -n "$RESET" ]]; then
    if [[ "$RESET" != "reset" ]]; then
        error "tercer argumento inválido ('$RESET'). Sólo se admite 'reset'."
        exit 1
    fi
    if [[ "$ENTORNO" != "local" ]]; then
        error "la opción 'reset' sólo está permitida en entorno 'local', nunca en producción."
        exit 1
    fi
fi

if [[ ! -f "$BACKUP_FILE" ]]; then
    error "no se encontró el archivo $BACKUP_FILE"
    exit 1
fi

# Ver el comentario equivalente en backup_hockey.sh: si el .env hace source de
# otro .env que no es bash válido, las variables posteriores quedan vacías y
# preferimos detectarlo en la validación de abajo.
# shellcheck source=/dev/null
set +u
source "$ENV_FILE" || true
set -u

for var in CONTAINER_NAME DB_USER DB_NAME; do
    if [[ -z "${!var:-}" ]]; then
        error "falta la variable $var en $ENV_FILE (o quedó vacía)"
        error "Si el .env hace 'source' del .env del proyecto, revisá que ese"
        error "archivo sea bash válido: un solo valor sin comillas corta el"
        error "source a mitad y vacía todas las variables posteriores."
        exit 1
    fi
done

# ---------------------------------------------------------------------------
# 1. Descifrar si hace falta (passphrase por teclado, no por .env)
# ---------------------------------------------------------------------------

# Cuando el origen está cifrado se descifra a un archivo temporal en vez de
# entubarlo directo a pg_restore: así el dump se valida entero antes de tocar
# la base, y no se destruye la base actual para descubrir después que la
# passphrase era otra.
TMP_DUMP=""
# El "return 0" no es decorativo: esta función corre como trap EXIT, y si su
# último comando falla (el [[ -n ]] cuando ya no hay temporal que borrar) el
# script termina con código 1 aunque la restauración haya salido perfecta.
limpiar() { [[ -n "$TMP_DUMP" ]] && rm -f "$TMP_DUMP"; return 0; }
trap limpiar EXIT

DUMP_FILE="$BACKUP_FILE"

if [[ "$BACKUP_FILE" == *.gpg ]]; then
    if ! command -v gpg >/dev/null; then
        error "gpg no está instalado (apt install gnupg)"
        exit 1
    fi

    # Se pide siempre por teclado: el backup pudo haberse generado en otro
    # entorno (VPS, u otra máquina) con una passphrase distinta a la del
    # .env.<entorno> de destino. Visible a propósito (no -s): la passphrase
    # es larga y así se puede confirmar que se pegó bien.
    read -r -p "Passphrase del backup: " BACKUP_PASSPHRASE
    if [[ -z "$BACKUP_PASSPHRASE" ]]; then
        error "no se ingresó ninguna passphrase"
        exit 1
    fi

    TMP_DUMP="$(mktemp)"
    chmod 600 "$TMP_DUMP"   # dump en claro: sólo el dueño
    DUMP_FILE="$TMP_DUMP"

    log "Descifrando $BACKUP_FILE ..."
    # Passphrase por file descriptor, no por argumento: los argumentos son
    # visibles para cualquier usuario con ps.
    # El --yes es obligatorio: mktemp ya creó el archivo, y sin él gpg se niega
    # a sobreescribirlo con un "handle plaintext failed" bastante críptico.
    if ! gpg --batch --yes --quiet --decrypt --passphrase-fd 3 \
            --output "$TMP_DUMP" "$BACKUP_FILE" 3<<<"$BACKUP_PASSPHRASE"; then
        error "no se pudo descifrar (¿passphrase incorrecta o archivo corrupto?)"
        exit 1
    fi
fi

# ---------------------------------------------------------------------------
# 2. Validar el dump ANTES de destruir la base
# ---------------------------------------------------------------------------

log "Verificando el dump..."
if ! docker exec -i "$CONTAINER_NAME" pg_restore -l < "$DUMP_FILE" > /dev/null; then
    error "el dump no es legible; se aborta sin tocar la base"
    exit 1
fi

# Se cuentan las entradas "TABLE DATA": una por cada tabla cuyo contenido
# quedó dentro del dump. No sirve contar " TABLE " a secas, porque también
# matchea las entradas ACL y las definiciones sin datos.
TABLAS="$(docker exec -i "$CONTAINER_NAME" pg_restore -l < "$DUMP_FILE" \
    | grep -cP '^\d+;\s+\d+\s+\d+\s+TABLE DATA\s' || true)"
if [[ "$TABLAS" -eq 0 ]]; then
    error "el dump no contiene datos de ninguna tabla; se aborta sin tocar la base"
    exit 1
fi

log "Restaurando $BACKUP_FILE en entorno '$ENTORNO' ($TABLAS tablas con datos)..."
log "  Contenedor : $CONTAINER_NAME"
log "  Usuario    : $DB_USER"
log "  Base       : $DB_NAME"

echo
echo "Esto ELIMINA la base '$DB_NAME' actual y la reemplaza por completo."
# En local se restaura directo (es el uso habitual: probar datos reales sobre
# el entorno de desarrollo). En vps queda una confirmación explícita porque el
# DROP DATABASE es irreversible y ahí la base es producción.
if [[ "$ENTORNO" == "vps" ]]; then
    read -r -p "¿Continuar? [s/N]: " CONFIRMACION
    if [[ "$CONFIRMACION" != "s" && "$CONFIRMACION" != "S" ]]; then
        error "cancelado; no se tocó nada"
        exit 1
    fi
fi

# ---------------------------------------------------------------------------
# 3. Recrear la base y restaurar
# ---------------------------------------------------------------------------

log "Terminando conexiones activas..."
docker exec "$CONTAINER_NAME" psql -U "$DB_USER" -d postgres -c \
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$DB_NAME' AND pid <> pg_backend_pid();" \
    > /dev/null

# La configuración propia de la base (ALTER DATABASE ... SET, por ejemplo el
# `jit = off` de la migración 0040) NO viaja en el dump: pg_dump solo la
# incluye con --create. Se guarda la de la base actual antes de borrarla y se
# vuelve a aplicar a la nueva; si no, la restauración la pierde en silencio
# (con el JIT encendido, la portada vuelve a tardar segundos).
CONFIG_BASE="$(docker exec "$CONTAINER_NAME" psql -U "$DB_USER" -d postgres -tA -c \
    "SELECT unnest(s.setconfig) FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase
      WHERE d.datname = '$DB_NAME' AND s.setrole = 0;" || true)"

log "Recreando base de datos..."
if ! docker exec "$CONTAINER_NAME" psql -U "$DB_USER" -d postgres -c "DROP DATABASE IF EXISTS $DB_NAME;"; then
    error "falló al eliminar la base de datos"
    exit 1
fi
if ! docker exec "$CONTAINER_NAME" psql -U "$DB_USER" -d postgres -c "CREATE DATABASE $DB_NAME OWNER $DB_USER;"; then
    error "falló al crear la base de datos"
    exit 1
fi
while IFS= read -r AJUSTE; do
    [[ -z "$AJUSTE" ]] && continue
    CLAVE="${AJUSTE%%=*}"
    VALOR="${AJUSTE#*=}"
    log "Reaplicando configuración de la base: $CLAVE = $VALOR"
    # Por stdin y con variables de psql: psql cita base, clave y valor.
    echo "ALTER DATABASE :\"base\" SET :\"clave\" TO :'valor';" \
        | docker exec -i "$CONTAINER_NAME" psql -U "$DB_USER" -d postgres -q -v ON_ERROR_STOP=1 \
            -v base="$DB_NAME" -v clave="$CLAVE" -v valor="$VALOR" \
        || log "AVISO: no se pudo reaplicar $CLAVE (revisar a mano con: ALTER DATABASE $DB_NAME SET ...)"
done <<< "$CONFIG_BASE"

if ! docker exec -i "$CONTAINER_NAME" pg_restore \
        -U "$DB_USER" \
        -d "$DB_NAME" \
        --no-owner < "$DUMP_FILE"; then
    error "falló la restauración"
    exit 1
fi

limpiar
TMP_DUMP=""
log "Restauración completa."

# ---------------------------------------------------------------------------
# 4. Paso opcional SOLO local
# ---------------------------------------------------------------------------

# Dejar contraseñas de prueba para poder loguearse como cualquier
# ADMIN_CLUB/EDITOR sobre los datos reales del dump.
if [[ "$RESET" == "reset" ]]; then
    RESET_SQL="$SCRIPT_DIR/../backend/db/dev_seed/reset_passwords_local.sql"
    if [[ ! -f "$RESET_SQL" ]]; then
        error "no se encontró $RESET_SQL"
        exit 1
    fi
    log "Aplicando reset de contraseñas de prueba (test1234 para no-superusuarios)..."
    docker exec -i "$CONTAINER_NAME" psql -U "$DB_USER" -d "$DB_NAME" < "$RESET_SQL"
    log "Reset aplicado. Login por EMAIL con la clave: test1234"
fi

# ---------------------------------------------------------------------------
# 5. Fotos de noticias (solo proyectos con fotos subidas al servidor)
# ---------------------------------------------------------------------------

# Restaurar la base con un dump viejo deja en la carpeta fotos de noticias que
# la base restaurada ya no tiene. Esa noche la limpieza las borra por no tener
# dueño, y el backup de fotos borra también su copia en Drive: si el dump era
# el equivocado, esas fotos se pierden. Se avisa ahora, cuando todavía se puede
# corregir restaurando el dump correcto.
#
# Solo corre si backups/.env.<entorno> define API_CONTAINER (los proyectos sin
# fotos no lo tienen): así este archivo sigue siendo idéntico en todos.
if [[ -n "${API_CONTAINER:-}" ]]; then
    echo
    log "Revisando las fotos de noticias contra la base restaurada..."
    set +e
    docker exec "$API_CONTAINER" python3 scripts/limpiar_media.py --al-restaurar
    REVISION=$?
    set -e
    case "$REVISION" in
        0) ;;
        2) log "AVISO: hay fotos que se borrarían esta noche (ver arriba). Si el dump era el correcto, no hay nada que hacer." ;;
        *) log "AVISO: la revisión de fotos informó problemas (ver arriba). La base quedó restaurada igual." ;;
    esac
fi
