"""Repara los cuadros de playoff existentes después de la migración 0048.

Contexto: hasta la 0048 el cuadro se sostenía con placeholders de texto y la
llave salía del orden por id. Eso permitió que se rompieran cuadros sin aviso:

- Finales Damas Mayores A Clausura (torneo 33): el 30/10 se reescribieron los
  placeholders de las semis con la regla nueva de llaves contiguas, pero los
  cuartos tenían el orden viejo, así que cruzaba 1º vs 2º en semis. Para
  corregirlo se borraron las dos semis y se creó a mano una sola (649, en
  BORRADOR): la ronda quedó sin la segunda semi y oculta en el sitio público.

La 0048 ya guardó la estructura (llave y origen de cada lado). Este script:

1. Completa las llaves que faltan en una ronda: si hay llaves de la ronda
   origen que no alimentan ningún lugar, crea los cruces que faltan
   emparejándolas en orden (torneo 33: Ganador Cuartos 2 vs Ganador Cuartos 4).
2. Pasa a PENDIENTE los cruces del cuadro que quedaron en BORRADOR: el cuadro
   se muestra siempre, aunque el partido no tenga fecha.
3. Recalcula cada cuadro con los resultados actuales y muestra qué cambia. Si
   hay un conflicto (un partido jugado que no coincide con quién debería haber
   avanzado), lo informa y no toca ese torneo.

Es **idempotente**.

Uso (desde la raíz del repo), simulación y aplicación:

    docker compose exec -T -e PYTHONPATH=/app api \\
        python db/maintenance/2026-11_reparar_cuadros_playoff.py

    docker compose exec -T -e PYTHONPATH=/app api \\
        python db/maintenance/2026-11_reparar_cuadros_playoff.py --aplicar

Flags: `--aplicar` escribe (sin él es simulación con rollback), `--torneo N`
acota a un torneo puntual.
"""
import sys

from fastapi import HTTPException

from app.database import SessionLocal
from app.models.fixture_playoff_ronda import FixturePlayoffRonda
from app.models.partido import Partido
from app.services.playoff_services import (
    SlotPlan,
    _crear_llave,
    recalcular_cuadro,
)

USUARIO = "mantenimiento_cuadros"


def _completar_llaves(db, id_torneo: int) -> list[str]:
    """Crea los cruces que faltan con las llaves de origen que no alimentan a nadie."""
    acciones: list[str] = []
    rondas = (
        db.query(FixturePlayoffRonda)
        .filter(FixturePlayoffRonda.id_torneo == id_torneo)
        .order_by(FixturePlayoffRonda.orden)
        .all()
    )
    por_id = {r.id_fixture_playoff_ronda: r for r in rondas}

    for ronda in rondas:
        if ronda.id_ronda_origen is None or ronda.toma_perdedor:
            continue
        origen = por_id[ronda.id_ronda_origen]
        llaves_origen = sorted({
            p.numero_llave for p in db.query(Partido)
            .filter(Partido.id_fixture_playoff_ronda == origen.id_fixture_playoff_ronda)
            if p.numero_llave is not None
        })
        partidos = (
            db.query(Partido)
            .filter(Partido.id_fixture_playoff_ronda == ronda.id_fixture_playoff_ronda)
            .all()
        )
        usadas = {
            ll for p in partidos for ll in (p.origen_local_llave, p.origen_visitante_llave)
            if ll is not None
        }
        libres = [ll for ll in llaves_origen if ll not in usadas]
        if not libres or len(libres) % 2 != 0:
            continue

        siguiente = max((p.numero_llave or 0) for p in partidos) + 1 if partidos else 1
        for i in range(0, len(libres), 2):
            _crear_llave(
                db, id_torneo, ronda, siguiente,
                SlotPlan(origen_llave=libres[i]), SlotPlan(origen_llave=libres[i + 1]),
                origen.nombre, USUARIO,
            )
            acciones.append(
                f"crea {ronda.nombre} {siguiente}: Ganador {origen.nombre} {libres[i]} "
                f"vs Ganador {origen.nombre} {libres[i + 1]}"
            )
            siguiente += 1
    db.flush()
    return acciones


def _publicar_borradores(db, id_torneo: int) -> list[str]:
    """Los cruces del cuadro no quedan en BORRADOR: se ven aunque no tengan fecha."""
    acciones: list[str] = []
    borradores = (
        db.query(Partido)
        .join(FixturePlayoffRonda, Partido.id_fixture_playoff_ronda == FixturePlayoffRonda.id_fixture_playoff_ronda)
        .filter(
            Partido.id_torneo == id_torneo,
            Partido.numero_llave.isnot(None),
            Partido.estado_partido == "BORRADOR",
        )
        .all()
    )
    for p in borradores:
        p.estado_partido = "PENDIENTE"
        p.actualizado_por = USUARIO
        acciones.append(f"partido {p.id_partido}: BORRADOR → PENDIENTE")
    db.flush()
    return acciones


def main() -> None:
    aplicar = "--aplicar" in sys.argv
    id_torneo_filtro = None
    if "--torneo" in sys.argv:
        id_torneo_filtro = int(sys.argv[sys.argv.index("--torneo") + 1])

    db = SessionLocal()
    try:
        ids = sorted({
            r.id_torneo for r in db.query(FixturePlayoffRonda)
            .filter(FixturePlayoffRonda.id_ronda_origen.isnot(None))
        })
        if id_torneo_filtro is not None:
            ids = [i for i in ids if i == id_torneo_filtro]

        print(f"{'APLICANDO' if aplicar else 'SIMULACIÓN'} — {len(ids)} cuadro(s)\n")
        for id_torneo in ids:
            savepoint = db.begin_nested()
            try:
                acciones = _completar_llaves(db, id_torneo)
                acciones += _publicar_borradores(db, id_torneo)
                acciones += recalcular_cuadro(db, id_torneo, USUARIO)
                savepoint.commit()
            except HTTPException as e:
                savepoint.rollback()
                print(f"Torneo {id_torneo}: CONFLICTO, no se toca.\n  {e.detail}\n")
                continue
            if acciones:
                print(f"Torneo {id_torneo}:")
                for a in acciones:
                    print(f"  - {a}")
                print()
            else:
                print(f"Torneo {id_torneo}: sin cambios")

        if aplicar:
            db.commit()
            print("\nCambios guardados.")
        else:
            db.rollback()
            print("\nSimulación: no se guardó nada. Correr con --aplicar para escribir.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
