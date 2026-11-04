"""
Tests de la planificación del cuadro de playoff (funciones puras, sin base).

Verifican que cada lado de cada llave sepa de dónde sale (equipo fijo o llave
de la ronda origen), que es lo que permite recalcular el cuadro entero cuando
se corrige un resultado.
"""
import pytest
from fastapi import HTTPException

from app.services.playoff_services import (
    planificar_cuadro_manual,
    planificar_cuadro_sembrado,
    texto_placeholder,
)


def _equipos(n: int) -> list[dict]:
    """Equipos ordenados de mejor a peor: el sembrado k tiene id k."""
    return [{"id": k, "nombre": f"E{k}"} for k in range(1, n + 1)]


def _ids(llave) -> tuple:
    local, visitante = llave
    return (
        local.equipo["id"] if local.equipo else f"L{local.origen_llave}",
        visitante.equipo["id"] if visitante.equipo else f"L{visitante.origen_llave}",
    )


def test_ocho_equipos_cruza_en_orden_de_cuadro():
    plan = planificar_cuadro_sembrado(_equipos(8), tercer_puesto=False)

    assert [r.nombre for r in plan] == ["Cuartos de final", "Semifinal", "Final"]
    assert [_ids(l) for l in plan[0].llaves] == [(1, 8), (4, 5), (2, 7), (3, 6)]
    # Semis con llaves contiguas: 1º sólo puede cruzarse con 2º en la final.
    assert [_ids(l) for l in plan[1].llaves] == [("L1", "L2"), ("L3", "L4")]
    assert [_ids(l) for l in plan[2].llaves] == [("L1", "L2")]
    assert plan[1].idx_origen == 0 and plan[2].idx_origen == 1


def test_tercer_puesto_toma_perdedores_de_semifinal():
    plan = planificar_cuadro_sembrado(_equipos(4), tercer_puesto=True)

    tercero = plan[-1]
    assert tercero.es_tercer_puesto and tercero.toma_perdedor
    assert plan[tercero.idx_origen].nombre == "Semifinal"
    assert _ids(tercero.llaves[0]) == ("L1", "L2")


def test_sin_semifinal_no_hay_tercer_puesto():
    plan = planificar_cuadro_sembrado(_equipos(2), tercer_puesto=True)
    assert [r.nombre for r in plan] == ["Final"]


def test_repechaje_ubica_a_los_equipos_con_bye():
    # 6 equipos: 1º y 2º pasan directo; 3º-6º y 4º-5º juegan repechaje.
    plan = planificar_cuadro_sembrado(_equipos(6), tercer_puesto=False)

    assert [r.nombre for r in plan] == ["Repechaje", "Semifinal", "Final"]
    assert [_ids(l) for l in plan[0].llaves] == [(3, 6), (4, 5)]
    assert [b["id"] for b in plan[0].byes] == [1, 2]
    # El 1º espera al ganador de 4-5 y el 2º al de 3-6.
    assert [_ids(l) for l in plan[1].llaves] == [(1, "L2"), (2, "L1")]


def test_repechaje_con_cantidad_impar():
    plan = planificar_cuadro_sembrado(_equipos(5), tercer_puesto=False)

    assert [_ids(l) for l in plan[0].llaves] == [(4, 5)]
    assert [_ids(l) for l in plan[1].llaves] == [(1, "L1"), (2, 3)]
    # Ningún equipo queda afuera: cada uno juega o espera en un lugar.
    fijos = {s.equipo["id"] for r in plan for l in r.llaves for s in l if s.equipo}
    assert fijos == {1, 2, 3, 4, 5}


def test_manual_respeta_el_orden_de_los_cruces():
    duelos = [({"id": 1}, {"id": 2}), ({"id": 3}, {"id": 4})]
    plan = planificar_cuadro_manual(duelos, tercer_puesto=True)

    assert [_ids(l) for l in plan[0].llaves] == [(1, 2), (3, 4)]
    assert [r.nombre for r in plan] == ["Semifinal", "Final", "Tercer puesto"]


def test_manual_rechaza_cantidad_que_no_es_potencia_de_dos():
    duelos = [({"id": i}, {"id": i + 10}) for i in range(3)]
    with pytest.raises(HTTPException) as exc:
        planificar_cuadro_manual(duelos, tercer_puesto=False)
    assert exc.value.status_code == 400


def test_texto_placeholder():
    assert texto_placeholder(False, "Cuartos de final", 2) == "Ganador Cuartos de final 2"
    assert texto_placeholder(True, "Semifinal", 1) == "Perdedor Semifinal 1"
