#!/bin/bash
#
# Restauración completa de una página: fotos + base de datos, desde Drive.
# Es el camino para el desastre total (se perdió el VPS, o hay que levantar la
# página en otro servidor).
#
# Uso: ./restore_completo.sh <local|vps> [archivo.dump.gpg]
#
#   Sin archivo, baja de Drive el dump MÁS RECIENTE: es el que corresponde a las
#   fotos, porque el backup de fotos es siempre el de anoche. Pasar un archivo
#   solo si se sabe lo que se hace (un dump más viejo deja fotos sin dueño, y el
#   paso 3 lo avisa).
#
# Pasos:
#   1. Fotos: restore_media.sh desde Drive a MEDIA_HOST_DIR (no borra nada).
#   2. Base: baja el último dump de Drive y lo restaura con restore_hockey.sh
#      (pide la passphrase y, en vps, confirmación: el DROP DATABASE es
#      irreversible).
#   3. Revisión: restore_hockey.sh compara fotos y base al terminar.
#
# Antes de correrlo:
#   - Docker, rclone (con el remoto de Drive configurado) y gpg instalados.
#   - El repo clonado, el .env del proyecto (con MEDIA_HOST_DIR) y
#     backups/.env.<entorno> (con DRIVE_REMOTE, DRIVE_FOLDER, MEDIA_DRIVE_FOLDER,
#     MEDIA_HOST_DIR, API_CONTAINER, CONTAINER_NAME, DB_USER, DB_NAME).
#   - La carpeta de fotos creada:   mkdir -p /srv/media/<pagina>
#   - Los contenedores levantados:  docker compose up -d --build
#   - La passphrase de los dumps a mano.
#
# Después: volver a poner la línea del cron (ver docs/documentacion-tecnica.md).

set -euo pipefail

ENTORNO="${1:-}"
DUMP_LOCAL="${2:-}"
if [[ "$ENTORNO" != "local" && "$ENTORNO" != "vps" ]]; then
    sed -n '7,12p' "$0" | sed 's/^# \{0,1\}//'
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.$ENTORNO"

log() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] [completo] $*"; }
error() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] [completo] ERROR: $*" >&2; }

if [[ ! -f "$ENV_FILE" ]]; then
    error "no se encontró $ENV_FILE"
    exit 1
fi
# shellcheck source=/dev/null
set +u
source "$ENV_FILE" || true
set -u

DRIVE_REMOTE="${DRIVE_REMOTE:-drive}"
FALTAN=()
for var in MEDIA_HOST_DIR MEDIA_DRIVE_FOLDER API_CONTAINER CONTAINER_NAME DB_USER DB_NAME; do
    [[ -z "${!var:-}" ]] && FALTAN+=("$var")
done
[[ -z "$DUMP_LOCAL" && -z "${DRIVE_FOLDER:-}" ]] && FALTAN+=("DRIVE_FOLDER")
if [[ ${#FALTAN[@]} -gt 0 ]]; then
    error "faltan en $ENV_FILE: ${FALTAN[*]}"
    exit 1
fi
for comando in docker rclone gpg; do
    command -v "$comando" >/dev/null || { error "$comando no está instalado"; exit 1; }
done
for contenedor in "$CONTAINER_NAME" "$API_CONTAINER"; do
    if [[ "$(docker inspect -f '{{.State.Running}}' "$contenedor" 2>/dev/null)" != "true" ]]; then
        error "el contenedor $contenedor no está corriendo. Levantar con: docker compose up -d --build"
        exit 1
    fi
done
if [[ ! -d "$MEDIA_HOST_DIR" ]]; then
    error "no existe la carpeta de fotos $MEDIA_HOST_DIR. Crearla con: mkdir -p '$MEDIA_HOST_DIR'"
    exit 1
fi

# ---------------------------------------------------------------------------
# Qué dump se va a restaurar (se decide antes de tocar nada)
# ---------------------------------------------------------------------------
if [[ -z "$DUMP_LOCAL" ]]; then
    ORIGEN_DUMPS="$DRIVE_REMOTE:$DRIVE_FOLDER"
    # El nombre lleva la fecha y hora (backup_<base>_AAAA-MM-DD_HH-MM-SS.dump.gpg):
    # ordenado alfabéticamente, el último es el más reciente.
    ULTIMO="$(rclone lsf "$ORIGEN_DUMPS" --files-only --include "*.dump.gpg" | sort | tail -n 1)"
    if [[ -z "$ULTIMO" ]]; then
        error "no hay dumps en $ORIGEN_DUMPS"
        exit 1
    fi
    log "Dump más reciente en Drive: $ULTIMO"
else
    [[ -f "$DUMP_LOCAL" ]] || { error "no existe $DUMP_LOCAL"; exit 1; }
    log "Dump indicado: $DUMP_LOCAL"
fi

log "Se van a restaurar las fotos en $MEDIA_HOST_DIR y la base $DB_NAME (se REEMPLAZA entera)."
read -r -p "¿Seguir? [s/N]: " CONFIRMACION
if [[ "$CONFIRMACION" != "s" && "$CONFIRMACION" != "S" ]]; then
    error "cancelado; no se tocó nada"
    exit 1
fi

# ---------------------------------------------------------------------------
# 1. Fotos
# ---------------------------------------------------------------------------
log "1/2 Fotos desde Drive"
SIN_COMPARAR_CON_BASE=1 "$SCRIPT_DIR/restore_media.sh" "$ENTORNO"

# ---------------------------------------------------------------------------
# 2. Base (y 3. revisión, al final de restore_hockey.sh)
# ---------------------------------------------------------------------------
log "2/2 Base de datos"
TMP_DIR=""
limpiar() { [[ -n "$TMP_DIR" ]] && rm -rf "$TMP_DIR"; return 0; }
trap limpiar EXIT
if [[ -z "$DUMP_LOCAL" ]]; then
    TMP_DIR="$(mktemp -d)"
    chmod 700 "$TMP_DIR"
    rclone copy "$ORIGEN_DUMPS/$ULTIMO" "$TMP_DIR" --log-level ERROR
    DUMP_LOCAL="$TMP_DIR/$ULTIMO"
fi
"$SCRIPT_DIR/restore_hockey.sh" "$ENTORNO" "$DUMP_LOCAL"

log "Restauración completa. Falta volver a poner la línea del cron (backup_diario.sh)."
