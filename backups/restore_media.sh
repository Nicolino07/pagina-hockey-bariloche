#!/bin/bash
#
# Restaura las fotos de noticias.
#
# Uso:
#   ./restore_media.sh <local|vps>                       Desde Drive (rclone) a MEDIA_HOST_DIR
#   ./restore_media.sh <local|vps> --desde <carpeta>     Desde una carpeta local
#   ./restore_media.sh <local|vps> ... --hacia <carpeta> A otra carpeta (para probar sin tocar nada)
#
# DOS ORÍGENES POSIBLES
#
#   1. Drive (por defecto): rclone baja la carpeta MEDIA_DRIVE_FOLDER directo al
#      servidor. Es lo normal.
#   2. Carpeta local (--desde): para cuando no hay rclone, o las fotos se bajaron
#      a mano desde la web de Drive (Descargar → uno o varios .zip). Descomprimir
#      y pasar la carpeta que contiene las carpetas de los años (2026/, 2027/…).
#
# LOS NOMBRES TIENEN QUE SER LOS ORIGINALES
#
#   La base guarda la ruta exacta de cada archivo. Una foto vuelve a verse en su
#   noticia solo si el archivo queda en la MISMA ruta y con el MISMO nombre:
#
#       2026/12/3f9c2a7e-5b1d-4c8e-9a0f-7d2e6b4c1a90-800.webp
#       └ año/mes de subida └ id de la foto (UUID)  └ ancho en px
#
#   Cada foto son hasta 3 archivos (800, 1600 y 2560 de ancho; menos si la foto
#   original era chica). Los nombres son aleatorios: no son correlativos y no
#   dicen de qué noticia son; esa relación está en la base (tabla media) y,
#   como copia de resguardo, en indice-fotos.csv, que viaja con las fotos. Por
#   eso no sirve volver a subir las fotos desde el panel: cada subida crea una
#   foto nueva, con otro nombre, que la base no conoce.
#
#   Con --desde, los archivos que no tienen esa forma se informan y no se copian.
#
# QUÉ HACE
#
#   Copia sin borrar nada del destino (si un archivo ya está, se deja). Al final
#   verifica que todo lo del origen quedó igual en el destino y, si el destino es
#   la carpeta real de la página, compara con la base: informa las fotos que la
#   base espera y no aparecieron.
#
# DESPUÉS
#
#   Si también se restaura la base (restore_hockey.sh), usar el dump del MISMO
#   día que las fotos: el backup de fotos es siempre el de anoche.
#
# Configuración: backups/.env.<entorno> (MEDIA_HOST_DIR, MEDIA_DRIVE_FOLDER,
# DRIVE_REMOTE, API_CONTAINER). Ver backup_media.sh.

set -euo pipefail

log() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] [fotos] $*"; }
error() { echo "[$(date +%Y-%m-%d_%H-%M-%S)] [fotos] ERROR: $*" >&2; }
uso() { sed -n '3,8p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }

ENTORNO="${1:-}"
[[ "$ENTORNO" == "local" || "$ENTORNO" == "vps" ]] || uso
shift

ORIGEN_LOCAL=""
DESTINO=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --desde) ORIGEN_LOCAL="${2:-}"; shift 2 || uso ;;
        --hacia) DESTINO="${2:-}"; shift 2 || uso ;;
        *) uso ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.$ENTORNO"
if [[ ! -f "$ENV_FILE" ]]; then
    error "no se encontró $ENV_FILE"
    exit 1
fi
# shellcheck source=/dev/null
set +u
source "$ENV_FILE" || true
set -u

DRIVE_REMOTE="${DRIVE_REMOTE:-drive}"
DESTINO="${DESTINO:-${MEDIA_HOST_DIR:-}}"
if [[ -z "$DESTINO" ]]; then
    error "no hay carpeta destino: definí MEDIA_HOST_DIR en $ENV_FILE o pasá --hacia"
    exit 1
fi
ES_CARPETA_REAL=false
if [[ -n "${MEDIA_HOST_DIR:-}" && "$(realpath -m "$DESTINO")" == "$(realpath -m "$MEDIA_HOST_DIR")" ]]; then
    ES_CARPETA_REAL=true
fi

# Qué foto es de qué noticia (lo escribe la limpieza nocturna; ver más abajo).
INDICE="indice-fotos.csv"

# Única forma de ruta que genera el sistema (igual que nginx y la API).
PATRON='^[0-9]{4}/[0-9]{2}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}-[0-9]{1,5}\.webp$'

confirmar() {
    [[ "$ENTORNO" != "vps" || "$ES_CARPETA_REAL" != true ]] && return 0
    read -r -p "¿Copiar las fotos a $DESTINO? No se borra nada del destino. [s/N]: " CONFIRMACION
    if [[ "$CONFIRMACION" != "s" && "$CONFIRMACION" != "S" ]]; then
        error "cancelado; no se tocó nada"
        exit 1
    fi
}

# ---------------------------------------------------------------------------
# Origen: Drive
# ---------------------------------------------------------------------------
restaurar_desde_drive() {
    if [[ -z "${MEDIA_DRIVE_FOLDER:-}" ]]; then
        error "falta MEDIA_DRIVE_FOLDER en $ENV_FILE (o usá --desde con una carpeta local)"
        exit 1
    fi
    if ! command -v rclone >/dev/null; then
        error "rclone no está instalado. Alternativa: bajar la carpeta desde la web de Drive y usar --desde"
        exit 1
    fi
    local origen="$DRIVE_REMOTE:$MEDIA_DRIVE_FOLDER"
    if [[ -z "$(rclone lsf "$origen" --max-depth 1 --files-only --include "/.media-raiz" 2>/dev/null)" ]]; then
        error "$origen no tiene el archivo testigo .media-raiz: no parece un backup de fotos."
        exit 1
    fi

    log "Origen : $origen ($(rclone size "$origen" 2>/dev/null | tr '\n' ' '))"
    log "Destino: $DESTINO"
    confirmar

    mkdir -p "$DESTINO"
    rclone copy "$origen" "$DESTINO" --transfers 4 --checkers 8 --tpslimit 8 \
        --log-level NOTICE --stats 0 --stats-one-line

    log "Verificando contra Drive..."
    if ! rclone check "$origen" "$DESTINO" --one-way --log-level ERROR; then
        error "la verificación encontró diferencias (ver arriba)"
        exit 1
    fi
}

# ---------------------------------------------------------------------------
# Origen: carpeta local
# ---------------------------------------------------------------------------
restaurar_desde_carpeta() {
    local origen
    origen="$(realpath -e "$ORIGEN_LOCAL" 2>/dev/null)" || { error "no existe la carpeta $ORIGEN_LOCAL"; exit 1; }
    if [[ "$origen" == "$(realpath -m "$DESTINO")" ]]; then
        error "el origen y el destino son la misma carpeta"
        exit 1
    fi

    local validos=() ignorados=() relativa
    while IFS= read -r -d '' archivo; do
        relativa="${archivo#"$origen"/}"
        if [[ "$relativa" =~ $PATRON ]]; then
            validos+=("$relativa")
        elif [[ "$relativa" != ".media-raiz" && "$relativa" != "$INDICE" ]]; then
            ignorados+=("$relativa")
        fi
    done < <(find "$origen" -type f -print0)

    log "Origen : $origen (${#validos[@]} archivos de fotos)"
    log "Destino: $DESTINO"
    if [[ ${#ignorados[@]} -gt 0 ]]; then
        log "AVISO: ${#ignorados[@]} archivos no tienen el nombre esperado (AAAA/MM/<uuid>-<ancho>.webp) y no se copian:"
        printf '         %s\n' "${ignorados[@]:0:20}"
        [[ ${#ignorados[@]} -gt 20 ]] && log "         … y $(( ${#ignorados[@]} - 20 )) más"
        log "Si son fotos del backup, revisá que --desde apunte a la carpeta que contiene los años (2026/…)."
    fi
    if [[ ${#validos[@]} -eq 0 ]]; then
        error "no hay ningún archivo con el nombre esperado en $origen: no se copia nada"
        exit 1
    fi
    confirmar

    local copiados=0 ya_estaban=0 distintos=()
    for relativa in "${validos[@]}"; do
        if [[ -e "$DESTINO/$relativa" ]]; then
            if cmp -s "$origen/$relativa" "$DESTINO/$relativa"; then
                ya_estaban=$((ya_estaban + 1))
            else
                distintos+=("$relativa")
            fi
            continue
        fi
        install -D -m 644 "$origen/$relativa" "$DESTINO/$relativa"
        copiados=$((copiados + 1))
    done
    # El índice viaja con las fotos. Si el destino ya tiene uno distinto (lo
    # regenera la limpieza cada noche), el del backup se deja al lado.
    if [[ -f "$origen/$INDICE" ]]; then
        if [[ ! -e "$DESTINO/$INDICE" ]]; then
            install -D -m 644 "$origen/$INDICE" "$DESTINO/$INDICE"
            log "Se copió el índice $INDICE"
        elif ! cmp -s "$origen/$INDICE" "$DESTINO/$INDICE"; then
            install -D -m 644 "$origen/$INDICE" "$DESTINO/indice-fotos-del-backup.csv"
            log "El destino ya tenía otro índice: el del backup quedó en indice-fotos-del-backup.csv"
        fi
    fi
    # El testigo, si el destino no lo tiene (por ejemplo, un disco nuevo).
    if [[ "$ES_CARPETA_REAL" == true && ! -e "$DESTINO/.media-raiz" ]]; then
        touch "$DESTINO/.media-raiz"
        log "Se creó el testigo $DESTINO/.media-raiz"
    fi

    log "Copiados: $copiados · Ya estaban iguales: $ya_estaban"
    if [[ ${#distintos[@]} -gt 0 ]]; then
        error "${#distintos[@]} archivos ya existían en el destino con otro contenido y NO se pisaron:"
        printf '         %s\n' "${distintos[@]:0:20}" >&2
        exit 1
    fi
}

if [[ -n "$ORIGEN_LOCAL" ]]; then
    restaurar_desde_carpeta
else
    restaurar_desde_drive
fi

log "Archivos de fotos en el destino: $(find "$DESTINO" -type f -name '*.webp' | wc -l)"

# ---------------------------------------------------------------------------
# Comparar con la base (solo si se restauró la carpeta real de la página)
# ---------------------------------------------------------------------------
# restore_completo.sh restaura las fotos antes que la base: ahí la comparación
# no tiene sentido todavía (la hace restore_hockey.sh al final).
if [[ "$ES_CARPETA_REAL" == true && -n "${API_CONTAINER:-}" && -z "${SIN_COMPARAR_CON_BASE:-}" ]]; then
    log "Comparando con la base (las fotos que la base espera y no están)..."
    if docker exec "$API_CONTAINER" python3 scripts/limpiar_media.py; then
        log "Restauración completa: la base y la carpeta coinciden."
    else
        error "faltan fotos que la base espera (ver arriba). No estaban en el origen restaurado."
        exit 1
    fi
else
    log "Restauración completa. Para comparar con la base:"
    log "    docker compose exec -T api python3 scripts/limpiar_media.py"
fi
