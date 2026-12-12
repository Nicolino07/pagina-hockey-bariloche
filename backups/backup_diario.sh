#!/bin/bash
#
# Backup diario completo de una página: es lo que corre el cron.
#
# Uso: ./backup_diario.sh [local|vps]
#
#   0 1 * * * /root/proyectos/pagina-hockey-bariloche/backups/backup_diario.sh vps >> /root/proyectos/pagina-hockey-bariloche/backups/backup.log 2>&1
#
# Pasos, en este orden (el backup tiene que reflejar la limpieza):
#   1. Limpieza de fotos: borra del disco lo marcado para borrar y lo abandonado
#      (scripts/limpiar_media.py --aplicar, dentro del contenedor de la API).
#   2. Dump cifrado de la base a Drive (backup_hockey.sh, sin cambios).
#   3. Fotos a Drive (backup_media.sh).
#
# Si un paso falla se siguen corriendo los demás (cada uno es útil por sí
# solo) y al final el script sale con error, nombrando los pasos que fallaron.
#
# Configuración: backups/.env.<entorno>, además de lo que piden los otros dos
# scripts:
#   API_CONTAINER   Contenedor de la API                  (obligatorio, ej. hockey_api)
#   KUMA_PUSH_URL   URL de un monitor "Push" de Uptime Kuma (opcional)
#                   ej. http://localhost:3001/api/push/XXXXXXXX
#                   Avisa por Telegram si falla un paso y también si el cron
#                   deja de correr (el monitor no recibe el pulso diario).

set -uo pipefail

ENTORNO="${1:-local}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.$ENTORNO"

log() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] [diario] $*"; }
error() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] [diario] ERROR: $*" >&2; }

if [[ ! -f "$ENV_FILE" ]]; then
    error "no se encontró $ENV_FILE"
    exit 1
fi
# shellcheck source=/dev/null
set +u
source "$ENV_FILE" || true
set -u

avisar_kuma() {
    local estado="$1" mensaje="$2"
    [[ -z "${KUMA_PUSH_URL:-}" ]] && return 0
    curl -fsS -m 15 -G "$KUMA_PUSH_URL" \
        --data-urlencode "status=$estado" --data-urlencode "msg=$mensaje" >/dev/null \
        || error "no se pudo avisar a Uptime Kuma"
}

if [[ -z "${API_CONTAINER:-}" ]]; then
    error "falta la variable API_CONTAINER en $ENV_FILE"
    avisar_kuma down "falta API_CONTAINER"
    exit 1
fi

# Una sola corrida a la vez: si una se colgó, la siguiente no se le superpone.
exec 9>"/tmp/backup_diario_${API_CONTAINER}.lock"
if ! flock -n 9; then
    error "ya hay un backup diario corriendo para $API_CONTAINER"
    avisar_kuma down "backup anterior todavía corriendo"
    exit 1
fi

FALLARON=()
log "===== Backup diario ($ENTORNO) ====="

log "1/3 Limpieza de fotos"
if ! docker exec "$API_CONTAINER" python3 scripts/limpiar_media.py --aplicar; then
    error "falló la limpieza de fotos"
    FALLARON+=("limpieza")
fi

log "2/3 Base de datos"
if ! "$SCRIPT_DIR/backup_hockey.sh" "$ENTORNO"; then
    error "falló el backup de la base"
    FALLARON+=("base")
fi

log "3/3 Fotos"
if ! "$SCRIPT_DIR/backup_media.sh" "$ENTORNO"; then
    error "falló el backup de fotos"
    FALLARON+=("fotos")
fi

if [[ ${#FALLARON[@]} -gt 0 ]]; then
    error "===== Backup diario con errores: ${FALLARON[*]} ====="
    avisar_kuma down "fallo: ${FALLARON[*]}"
    exit 1
fi

log "===== Backup diario completo ====="
avisar_kuma up "OK"
