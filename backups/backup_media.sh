#!/bin/bash
#
# Backup de las fotos de noticias a Google Drive.
#
# Uso: ./backup_media.sh [local|vps]
#
# Espeja la carpeta de fotos de la página en Drive con `rclone sync`:
#   - Incremental: solo sube lo nuevo (las fotos nunca cambian de contenido;
#     una foto reemplazada es otra foto con otro nombre).
#   - Refleja los borrados: lo que la limpieza nocturna borró del disco se
#     borra también de Drive. DEFINITIVO: sin carpeta de borrados y sin pasar
#     por la papelera de Drive (--drive-use-trash=false). Decisión de diseño:
#     el backup protege contra perder el VPS, no contra borrar una noticia.
#
# Este archivo es IDENTICO en todos los proyectos. Lo que cambia vive en
# backups/.env.<entorno> (el mismo que usa backup_hockey.sh):
#
#   MEDIA_HOST_DIR      Carpeta de fotos en el host            (obligatorio)
#                       (/srv/media/<pagina> en el VPS)
#   MEDIA_DRIVE_FOLDER  Carpeta destino en Drive               (sin ella no se sube nada)
#   DRIVE_REMOTE        Remoto de rclone de la cuenta de Google (default: drive)
#   MEDIA_MAX_BORRADOS  Tope de borrados por corrida            (default: 300)
#
# Protecciones contra borrar el backup entero por error:
#   1. La carpeta tiene que tener el archivo testigo `.media-raiz`. Si el disco
#      no está montado o la ruta está mal, la carpeta aparece vacía y un sync
#      borraría todo Drive: sin testigo, el script no corre.
#   2. ANTES de tocar nada se cuenta cuántos archivos borraría el sync. Si son
#      más que MEDIA_MAX_BORRADOS (3 por foto) o más de la MITAD del backup, no
#      se corre: no se borra nada y el script falla. La regla de la mitad es la
#      que protege un backup chico (un sitio nuevo con pocas fotos entra entero
#      por debajo de cualquier tope fijo).
#   3. --max-delete como último resguardo. Ojo: rclone borra HASTA el tope y
#      recién ahí corta, por eso el conteo previo del punto 2.
#
#   Borrar muchas fotos en un día no es normal. Si fue a propósito (se borraron
#   muchas noticias), se corre una vez a mano con permiso explícito:
#          MEDIA_PERMITIR_BORRADO_MASIVO=1 ./backup_media.sh vps

set -euo pipefail

ENTORNO="${1:-local}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.$ENTORNO"

log() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] [fotos] $*"; }
error() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] [fotos] ERROR: $*" >&2; }

if [[ ! -f "$ENV_FILE" ]]; then
    error "no se encontró $ENV_FILE"
    exit 1
fi

# Un valor pasado por el entorno (ej. MEDIA_MAX_BORRADOS=2000 ./backup_media.sh)
# gana sobre el del .env.
TOPE_PEDIDO="${MEDIA_MAX_BORRADOS:-}"
# Ver el comentario equivalente en backup_hockey.sh sobre el source.
# shellcheck source=/dev/null
set +u
source "$ENV_FILE" || true
set -u

DRIVE_REMOTE="${DRIVE_REMOTE:-drive}"
MEDIA_MAX_BORRADOS="${TOPE_PEDIDO:-${MEDIA_MAX_BORRADOS:-300}}"
TESTIGO=".media-raiz"

if [[ -z "${MEDIA_HOST_DIR:-}" ]]; then
    error "falta la variable MEDIA_HOST_DIR en $ENV_FILE"
    exit 1
fi

if [[ -z "${MEDIA_DRIVE_FOLDER:-}" ]]; then
    log "MEDIA_DRIVE_FOLDER no está definida en $ENV_FILE: no se sube nada a Drive."
    exit 0
fi

if ! command -v rclone >/dev/null; then
    error "rclone no está instalado"
    exit 1
fi

if [[ ! -f "$MEDIA_HOST_DIR/$TESTIGO" ]]; then
    error "no está $MEDIA_HOST_DIR/$TESTIGO"
    error "La carpeta de fotos no parece la correcta (¿no está montada?). No se toca el backup."
    error "Si la ruta es la correcta, crear el testigo:  touch '$MEDIA_HOST_DIR/$TESTIGO'"
    exit 1
fi

DESTINO="$DRIVE_REMOTE:$MEDIA_DRIVE_FOLDER"
CANTIDAD="$(find "$MEDIA_HOST_DIR" -type f -name '*.webp' | wc -l)"
TAMANO="$(du -sh "$MEDIA_HOST_DIR" | cut -f1)"

# ---------------------------------------------------------------------------
# Cuántos archivos borraría el sync, contado antes de tocar nada
# ---------------------------------------------------------------------------
LISTA_LOCAL="$(mktemp)"
LISTA_BACKUP="$(mktemp)"
trap 'rm -f "$LISTA_LOCAL" "$LISTA_BACKUP"' EXIT
rclone lsf -R --files-only --exclude ".subiendo-*" "$MEDIA_HOST_DIR" | LC_ALL=C sort > "$LISTA_LOCAL"
# En el primer backup la carpeta de Drive todavía no existe: lista vacía.
if rclone lsf "$DESTINO" --max-depth 1 >/dev/null 2>&1; then
    rclone lsf -R --files-only --fast-list "$DESTINO" | LC_ALL=C sort > "$LISTA_BACKUP"
fi
EN_BACKUP="$(wc -l < "$LISTA_BACKUP")"
A_BORRAR="$(LC_ALL=C comm -13 "$LISTA_LOCAL" "$LISTA_BACKUP" | wc -l)"

if [[ "${MEDIA_PERMITIR_BORRADO_MASIVO:-}" == "1" ]]; then
    log "Borrado masivo permitido a mano (MEDIA_PERMITIR_BORRADO_MASIVO=1): se borrarán $A_BORRAR archivos del backup."
    TOPE_RCLONE=-1
else
    MOTIVO=""
    if (( A_BORRAR > MEDIA_MAX_BORRADOS )); then
        MOTIVO="son más que el tope ($MEDIA_MAX_BORRADOS)"
    elif (( A_BORRAR > 3 && A_BORRAR * 2 > EN_BACKUP )); then
        MOTIVO="son más de la mitad del backup ($EN_BACKUP archivos)"
    fi
    if [[ -n "$MOTIVO" ]]; then
        error "el backup borraría $A_BORRAR archivos de Drive y $MOTIVO. No se tocó nada."
        error "Primeros archivos que se borrarían:"
        LC_ALL=C comm -13 "$LISTA_LOCAL" "$LISTA_BACKUP" | head -n 10 | sed 's/^/           /' >&2
        error "Si la carpeta $MEDIA_HOST_DIR es la correcta y el borrado fue a propósito:"
        error "    MEDIA_PERMITIR_BORRADO_MASIVO=1 $0 $ENTORNO"
        exit 1
    fi
    TOPE_RCLONE="$MEDIA_MAX_BORRADOS"
fi

log "Sincronizando $MEDIA_HOST_DIR ($CANTIDAD archivos, $TAMANO) -> $DESTINO ($A_BORRAR archivos a borrar del backup)"

# nice/ionice: corre con la menor prioridad para no frenar a las páginas.
# --tpslimit: Drive limita los pedidos por segundo; sin esto, un primer
# backup grande termina en errores 403 de "rate limit".
# Cada archivo copiado o borrado queda en el log (nivel INFO).
if ! nice -n 10 ionice -c3 rclone sync "$MEDIA_HOST_DIR" "$DESTINO" \
        --drive-use-trash=false \
        --max-delete "$TOPE_RCLONE" \
        --exclude ".subiendo-*" \
        --transfers 2 --checkers 4 --tpslimit 8 \
        --log-level INFO --stats 0 --stats-one-line 2>&1; then
    error "falló rclone sync (ver arriba)."
    exit 1
fi

log "Backup de fotos finalizado correctamente."
