#!/usr/bin/env python3
"""
Limpieza nocturna de las fotos de noticias (ver app/services/limpieza_media_services.py).

Borra del disco las fotos marcadas para borrar (noticia borrada, foto quitada
de una noticia, foto descartada) y las sueltas con más de 24 h, y concilia la
carpeta con la base. La corre backups/backup_diario.sh antes del backup.

Por defecto **no borra nada**: muestra qué haría. Para aplicarlo, --aplicar.

    docker compose exec -T api python3 scripts/limpiar_media.py
    docker compose exec -T api python3 scripts/limpiar_media.py --aplicar

Sale con código 1 si hay fotos vigentes a las que les falta un archivo (hay
que restaurarlas del backup) o si no pudo correr; así el cron lo avisa.

--al-restaurar: revisión para después de restaurar la base (la usa
restore_hockey.sh). No borra nada. Informa las fotos de la carpeta que no son
de ninguna noticia de la base restaurada —esa noche la limpieza las borraría,
también de Drive— y, según el índice de anoche, de qué noticias eran. Sale con
2 si hay fotos en esa situación, 1 si faltan fotos que la base espera, 0 si
base y carpeta coinciden.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.services.limpieza_media_services import leer_indice, limpiar, uuid_de_archivo  # noqa: E402
from app.services.media_services import formatear_bytes  # noqa: E402


def _listar(titulo: str, elementos: list[str], maximo: int = 20) -> None:
    if not elementos:
        return
    print(f"  {titulo} ({len(elementos)}):")
    for elemento in elementos[:maximo]:
        print(f"    - {elemento}")
    if len(elementos) > maximo:
        print(f"    … y {len(elementos) - maximo} más")


def _revisar_restauracion(resumen) -> int:
    """Aviso después de restaurar la base: qué fotos se perderían esta noche."""
    print("Revisión de fotos después de restaurar la base (no se borró nada)")
    codigo = 0

    if resumen.faltantes:
        _listar("ERROR: fotos que la base espera y no están en la carpeta", resumen.faltantes)
        print("  Restaurarlas con backups/restore_media.sh.")
        codigo = 1
    else:
        print("  OK: todas las fotos que la base espera están en la carpeta.")

    sin_dueno = sorted({uuid_de_archivo(r) for r in resumen.huerfanos_borrados})
    if sin_dueno:
        indice = leer_indice()
        por_noticia: dict[str, list[str]] = {}
        for id_foto in sin_dueno:
            dato = indice.get(id_foto)
            clave = (
                f"#{dato['id_noticia']} «{dato['titulo']}» ({dato['publicada']})"
                if dato else "sin datos en el índice"
            )
            por_noticia.setdefault(clave, []).append(id_foto)
        print()
        print(f"  ATENCIÓN: {len(sin_dueno)} fotos de la carpeta no son de ninguna noticia de la base restaurada.")
        print("  Esta noche la limpieza las borra, y el backup de fotos borra también su copia en Drive.")
        print("  Según el índice de anoche, eran de:")
        for noticia, fotos in sorted(por_noticia.items()):
            print(f"    - {noticia}: {len(fotos)} foto{'s' if len(fotos) != 1 else ''}")
        print("  Si restauraste el dump equivocado, restaurá el correcto ANTES de la limpieza")
        print("  nocturna (1:00), o comentá la línea del cron hasta resolverlo.")
        codigo = codigo or 2
    return codigo


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("--aplicar", action="store_true", help="Borrar de verdad (sin esto solo informa)")
    modo.add_argument("--al-restaurar", action="store_true", help="Revisión después de restaurar la base")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.al_restaurar:
            return _revisar_restauracion(limpiar(db, aplicar=False, minutos_gracia=0))
        resumen = limpiar(db, aplicar=args.aplicar)
    except Exception as error:  # el cron tiene que enterarse de cualquier falla
        print(f"ERROR: la limpieza de fotos no pudo correr: {error}", file=sys.stderr)
        return 1
    finally:
        db.close()

    verbo = "Se borraron" if args.aplicar else "Se borrarían"
    print("Limpieza de fotos" + ("" if args.aplicar else " (SIMULACIÓN: no se borró nada; usar --aplicar)"))
    print(f"  Abandonadas (sueltas de más de 24 h) {'marcadas' if args.aplicar else 'a marcar'}: {resumen.abandonadas}")
    print(
        f"  {verbo} {resumen.fotos_borradas} fotos ({resumen.archivos_borrados} archivos, "
        f"{formatear_bytes(resumen.bytes_liberados)})"
    )
    _listar("Archivos huérfanos (sin fila en la base) borrados" if args.aplicar else "Archivos huérfanos a borrar",
            resumen.huerfanos_borrados)
    _listar("Temporales viejos borrados" if args.aplicar else "Temporales viejos a borrar", resumen.temporales_borrados)
    _listar("Archivos desconocidos (no se tocan)", resumen.desconocidos)
    if args.aplicar:
        print(f"  Índice (indice-fotos.csv): {resumen.fotos_en_indice} fotos")
        print(f"  Caché de Cloudflare: {resumen.purga_cloudflare}")
    if resumen.faltantes:
        _listar("ERROR: fotos vigentes con archivos faltantes (restaurar del backup)", resumen.faltantes)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
