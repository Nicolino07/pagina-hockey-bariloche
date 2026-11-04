"""
Servicios para generación y gestión de fixture de playoff (eliminación directa).

El cuadro guarda su estructura (ver migración 0048): cada partido tiene su
número de llave y, por lado, de qué llave de la ronda origen sale. Con eso el
cuadro se recalcula entero (`recalcular_cuadro`) cada vez que cambia un
resultado, en vez de "avanzar" ganadores de a uno.
"""
import logging
import math
import random
from dataclasses import dataclass, field
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.partido import Partido, PartidoDetallado
from app.models.fixture_playoff_ronda import FixturePlayoffRonda
from app.models.inscripcion_torneo import InscripcionTorneo
from app.models.equipo import Equipo
from app.models.posicion import Posicion
from app.models.torneo import Torneo
from app.models.enums import RolTorneoTemporada
from app.models.vistas import TablaPosicionesAnual
from app.schemas.fixture_playoff import (
    CruceUpdate,
    GenerarPlayoffRequest,
    LadoCruce,
    PlayoffPreviewResponse,
)

logger = logging.getLogger(__name__)


# Cantidad de equipos que clasifican según la ronda inicial elegida.
_EQUIPOS_POR_RONDA = {
    "final": 2,
    "semifinal": 4,
    "cuartos": 8,
    "octavos": 16,
    "dieciseisavos": 32,
}


# Nombres de ronda según cantidad de partidos en esa ronda
_NOMBRES_RONDA = {
    1: "Final",
    2: "Semifinal",
    4: "Cuartos de final",
    8: "Octavos de final",
    16: "Dieciseisavos de final",
}


def _nombre_ronda(n_partidos: int) -> str:
    return _NOMBRES_RONDA.get(n_partidos, f"Ronda de {n_partidos * 2}")


def _listar_equipos_inscriptos(db: Session, id_torneo: int) -> list[dict]:
    """Equipos inscriptos (sin baja) de un torneo, sin validaciones."""
    inscripciones = (
        db.query(InscripcionTorneo)
        .filter(
            InscripcionTorneo.id_torneo == id_torneo,
            InscripcionTorneo.fecha_baja.is_(None),
        )
        .join(Equipo, InscripcionTorneo.id_equipo == Equipo.id_equipo)
        .all()
    )
    return [{"id": i.id_equipo, "nombre": i.equipo.nombre} for i in inscripciones]


def _es_final_anual(torneo: Torneo | None) -> bool:
    """Playoff por el campeón del año.

    Se distingue del playoff normal en de dónde saca los equipos: este se
    siembra de la tabla anual de su temporada (la suma de Apertura + Clausura),
    no de la tabla de un único `torneo_base_id`, que justamente no tiene.
    """
    return bool(
        torneo is not None
        and torneo.id_temporada is not None
        and torneo.rol_en_temporada == RolTorneoTemporada.FINAL_ANUAL
    )


def _tabla_anual(db: Session, id_temporada: int) -> list[TablaPosicionesAnual]:
    """Filas de la tabla anual, de mejor a peor. El orden lo define la vista."""
    return (
        db.query(TablaPosicionesAnual)
        .filter(TablaPosicionesAnual.id_temporada == id_temporada)
        .order_by(TablaPosicionesAnual.puesto)
        .all()
    )


def _clasificados_anual(
    db: Session, torneo: Torneo, n_equipos: int | None
) -> list[dict]:
    """Los N mejores de la tabla anual de la temporada del torneo.

    Con `n_equipos=None` entran todos los de la tabla. El desempate ya viene
    resuelto por la vista (puntos → diferencia de gol → goles a favor), así que
    acá solo se corta.
    """
    filas = _tabla_anual(db, torneo.id_temporada)

    if n_equipos is None:
        seleccion = filas
    else:
        if len(filas) < n_equipos:
            raise HTTPException(
                400,
                f"La tabla anual tiene {len(filas)} equipos; "
                f"se necesitan {n_equipos} para esa ronda inicial.",
            )
        seleccion = filas[:n_equipos]

    if len(seleccion) < 2:
        raise HTTPException(
            400, "La tabla anual necesita al menos 2 equipos para armar un playoff."
        )
    if len(seleccion) % 2 != 0:
        raise HTTPException(
            400, "El número de equipos del playoff anual debe ser par."
        )
    return [{"id": f.id_equipo, "nombre": f.equipo} for f in seleccion]


def _pool_equipos(db: Session, id_torneo: int) -> list[dict]:
    """
    Pool de equipos disponibles para el playoff/copa:
    - si es el playoff anual, los equipos de la tabla anual de su temporada;
    - si el torneo tiene torneo_base, los inscriptos del torneo base;
    - si no, los inscriptos del propio torneo.
    """
    torneo = db.get(Torneo, id_torneo)
    if _es_final_anual(torneo):
        return [{"id": f.id_equipo, "nombre": f.equipo} for f in _tabla_anual(db, torneo.id_temporada)]
    origen = torneo.torneo_base_id if (torneo and torneo.torneo_base_id) else id_torneo
    return _listar_equipos_inscriptos(db, origen)


def _obtener_equipos(db: Session, id_torneo: int) -> list[dict]:
    equipos = _pool_equipos(db, id_torneo)
    if len(equipos) < 2:
        raise HTTPException(400, "Se necesitan al menos 2 equipos inscriptos")
    if len(equipos) % 2 != 0:
        raise HTTPException(400, "El número de equipos debe ser par para un playoff")
    return equipos


def _orden_cuadro(n: int) -> list[int]:
    """
    Devuelve las posiciones (1-based) de los n sembrados en orden de cuadro,
    con n potencia de 2. Ej. para 8: [1, 8, 4, 5, 2, 7, 3, 6].

    Leídos de a pares son los cruces de la primera ronda, y como cada ronda
    siguiente enfrenta llaves contiguas (1-2, 3-4, ...), el 1º y el 2º sólo
    pueden cruzarse en la final.
    """
    orden = [1]
    tam = 1
    while tam < n:
        tam *= 2
        orden = [x for s in orden for x in (s, tam + 1 - s)]
    return orden


def _obtener_equipos_clasificados(
    db: Session, id_torneo: int, n_equipos: int | None = None
) -> list[dict]:
    """
    Devuelve los equipos según la tabla de posiciones de referencia, ordenados
    de mejor a peor: la tabla anual de la temporada si el torneo es el playoff
    del campeón del año, y si no la del torneo base. Con n_equipos=None se
    toman todos los de la tabla.
    """
    torneo = db.get(Torneo, id_torneo)
    if _es_final_anual(torneo):
        return _clasificados_anual(db, torneo, n_equipos)

    if not torneo or not torneo.torneo_base_id:
        raise HTTPException(
            400,
            "El torneo debe tener un torneo base configurado para clasificar por posiciones.",
        )

    filas = (
        db.query(Posicion)
        .filter(Posicion.id_torneo == torneo.torneo_base_id)
        .order_by(
            Posicion.puntos.desc(),
            Posicion.diferencia_gol.desc(),
            Posicion.goles_a_favor.desc(),
        )
        .all()
    )
    if n_equipos is None:
        seleccion = filas
    else:
        if len(filas) < n_equipos:
            raise HTTPException(
                400,
                f"El torneo base tiene {len(filas)} equipos en la tabla; "
                f"se necesitan {n_equipos} para esa ronda inicial.",
            )
        seleccion = filas[:n_equipos]

    if len(seleccion) < 2:
        raise HTTPException(400, "El torneo base necesita al menos 2 equipos en la tabla de posiciones.")
    if len(seleccion) % 2 != 0:
        raise HTTPException(400, "El número de equipos del torneo base debe ser par para un playoff.")
    return [{"id": f.id_equipo, "nombre": f.equipo.nombre} for f in seleccion]


def _obtener_equipos_automatico(
    db: Session, id_torneo: int, ronda_inicial: str | None
) -> list[dict]:
    """
    Resuelve la lista de equipos para el modo automático.
    - Con ronda_inicial: toma los N mejores de la tabla del torneo base.
    - Sin ronda_inicial y con torneo base: toma todos los equipos del base.
    - Sin ronda_inicial y sin torneo base: usa todos los inscriptos al azar.

    Devuelve los equipos de mejor a peor; los cruces los arma
    `planificar_cuadro_sembrado`.
    """
    if ronda_inicial:
        n_equipos = _EQUIPOS_POR_RONDA.get(ronda_inicial)
        if not n_equipos:
            raise HTTPException(400, "Ronda inicial inválida.")

        torneo = db.get(Torneo, id_torneo)
        if _es_final_anual(torneo) or (torneo and torneo.torneo_base_id):
            # Con tabla de referencia — la anual o la del torneo base —
            # clasifican los N mejores, sembrados mejor contra peor.
            clasificados = _obtener_equipos_clasificados(db, id_torneo, n_equipos)
            return clasificados

        # Sin torneo base (ej: playoff de ascenso/descenso con equipos de
        # distintas divisiones): se toman N equipos entre los inscriptos.
        equipos = _obtener_equipos(db, id_torneo)
        if len(equipos) < n_equipos:
            raise HTTPException(
                400,
                f"Hay {len(equipos)} equipos inscriptos; "
                f"se necesitan {n_equipos} para esa ronda inicial.",
            )
        random.shuffle(equipos)
        return equipos[:n_equipos]

    # Sin ronda_inicial: con torneo base usamos todos sus equipos sembrados por
    # posición; sin base, todos los inscriptos del propio torneo al azar.
    torneo = db.get(Torneo, id_torneo)
    if _es_final_anual(torneo) or (torneo and torneo.torneo_base_id):
        clasificados = _obtener_equipos_clasificados(db, id_torneo, None)
        return clasificados

    equipos = _obtener_equipos(db, id_torneo)
    random.shuffle(equipos)
    return equipos


# ── Plan del cuadro ───────────────────────────────────────────────────────────
#
# El cuadro se arma primero como un plan en memoria (rondas → llaves → de dónde
# sale cada lado) y después se previsualiza o se guarda. Preview y generación
# usan el mismo plan, así no se pueden desincronizar.


@dataclass
class SlotPlan:
    """Un lado de una llave: un equipo fijo o el resultado de una llave anterior."""
    equipo: dict | None = None
    origen_llave: int | None = None


@dataclass
class RondaPlan:
    nombre: str
    orden: int
    llaves: list[tuple[SlotPlan, SlotPlan]]
    # Índice (en la lista del plan) de la ronda de la que salen los equipos.
    idx_origen: int | None = None
    toma_perdedor: bool = False
    es_tercer_puesto: bool = False
    byes: list[dict] = field(default_factory=list)


def texto_placeholder(toma_perdedor: bool, nombre_ronda_origen: str, llave: int) -> str:
    """Texto que se muestra mientras una llave no tiene equipo definido."""
    return f"{'Perdedor' if toma_perdedor else 'Ganador'} {nombre_ronda_origen} {llave}"


def _rondas_siguientes(plan: list[RondaPlan], n_llaves: int) -> None:
    """Agrega al plan las rondas que siguen a una de `n_llaves` llaves, hasta la final.

    Cada llave j de una ronda la juegan los ganadores de las llaves contiguas
    2j-1 y 2j de la anterior. Es el orden de `_orden_cuadro`: el 1º y el 2º
    sólo pueden cruzarse en la final.
    """
    while n_llaves > 1:
        n_llaves //= 2
        idx_ant = len(plan) - 1
        plan.append(RondaPlan(
            nombre=_nombre_ronda(n_llaves),
            orden=len(plan) + 1,
            idx_origen=idx_ant,
            llaves=[
                (SlotPlan(origen_llave=2 * j - 1), SlotPlan(origen_llave=2 * j))
                for j in range(1, n_llaves + 1)
            ],
        ))


def _agregar_tercer_puesto(plan: list[RondaPlan]) -> None:
    """Agrega el partido por el 3er puesto si el cuadro tiene semifinal."""
    if len(plan) < 2 or len(plan[-2].llaves) != 2:
        return
    plan.append(RondaPlan(
        nombre="Tercer puesto",
        orden=len(plan) + 1,
        idx_origen=len(plan) - 2,
        toma_perdedor=True,
        es_tercer_puesto=True,
        llaves=[(SlotPlan(origen_llave=1), SlotPlan(origen_llave=2))],
    ))


def planificar_cuadro_sembrado(equipos: list[dict], tercer_puesto: bool) -> list[RondaPlan]:
    """
    Plan de un cuadro a partir de equipos ordenados de mejor a peor.

    Con una cantidad potencia de 2 la primera ronda cruza 1º vs último en orden
    de cuadro. Si no, los mejores pasan directo (bye) a la segunda ronda y el
    resto juega un repechaje (mejor vs peor entre ellos); cada ganador del
    repechaje ocupa en la segunda ronda el lugar de su sembrado.
    """
    n = len(equipos)
    if n < 2:
        raise HTTPException(400, "Se necesitan al menos 2 equipos para generar el playoff.")

    tam = 2 ** math.ceil(math.log2(n))
    plan: list[RondaPlan] = []

    if tam == n:
        orden = _orden_cuadro(n)
        plan.append(RondaPlan(
            nombre=_nombre_ronda(n // 2),
            orden=1,
            llaves=[
                (SlotPlan(equipo=equipos[orden[i] - 1]), SlotPlan(equipo=equipos[orden[i + 1] - 1]))
                for i in range(0, n, 2)
            ],
        ))
    else:
        m = tam // 2              # lugares de la segunda ronda
        n_repechaje = n - m       # llaves de repechaje
        n_bye = n - 2 * n_repechaje
        plan.append(RondaPlan(
            nombre="Repechaje",
            orden=1,
            llaves=[
                (SlotPlan(equipo=equipos[n_bye + k - 1]), SlotPlan(equipo=equipos[n - k]))
                for k in range(1, n_repechaje + 1)
            ],
            byes=equipos[:n_bye],
        ))

        def lugar(sembrado: int) -> SlotPlan:
            if sembrado <= n_bye:
                return SlotPlan(equipo=equipos[sembrado - 1])
            return SlotPlan(origen_llave=sembrado - n_bye)

        orden = _orden_cuadro(m)
        plan.append(RondaPlan(
            nombre=_nombre_ronda(m // 2),
            orden=2,
            idx_origen=0,
            llaves=[(lugar(orden[i]), lugar(orden[i + 1])) for i in range(0, m, 2)],
        ))

    _rondas_siguientes(plan, len(plan[-1].llaves))
    if tercer_puesto:
        _agregar_tercer_puesto(plan)
    return plan


def planificar_cuadro_manual(
    duelos: list[tuple[dict, dict]], tercer_puesto: bool
) -> list[RondaPlan]:
    """Plan con los cruces de la primera ronda elegidos a mano, en el orden dado."""
    d = len(duelos)
    if d < 1:
        raise HTTPException(400, "Se necesitan al menos 2 equipos para generar el playoff.")
    if d & (d - 1) != 0:
        raise HTTPException(
            400,
            "En la asignación manual la cantidad de cruces tiene que ser 1, 2, 4, 8 o 16. "
            "Con otra cantidad usá la asignación automática, que arma el repechaje.",
        )
    plan = [RondaPlan(
        nombre=_nombre_ronda(d),
        orden=1,
        llaves=[(SlotPlan(equipo=l), SlotPlan(equipo=v)) for l, v in duelos],
    )]
    _rondas_siguientes(plan, d)
    if tercer_puesto:
        _agregar_tercer_puesto(plan)
    return plan


def _plan_desde_request(
    db: Session, id_torneo: int, request: GenerarPlayoffRequest
) -> list[RondaPlan]:
    if request.asignacion == "manual" and request.duelos:
        nombres = {e["id"]: e["nombre"] for e in _pool_equipos(db, id_torneo)}

        def equipo(id_equipo: int) -> dict:
            return {"id": id_equipo, "nombre": nombres.get(id_equipo, f"Equipo {id_equipo}")}

        duelos = [(equipo(d.id_equipo_local), equipo(d.id_equipo_visitante)) for d in request.duelos]
        return planificar_cuadro_manual(duelos, request.tercer_puesto)

    equipos = _obtener_equipos_automatico(db, id_torneo, request.ronda_inicial)
    return planificar_cuadro_sembrado(equipos, request.tercer_puesto)


def previsualizar_playoff(
    db: Session, id_torneo: int, request: GenerarPlayoffRequest
) -> PlayoffPreviewResponse:
    """Muestra el cuadro que se generaría, sin guardar nada."""
    plan = _plan_desde_request(db, id_torneo, request)
    ida_y_vuelta = request.formato == "ida_y_vuelta"

    def lado(slot: SlotPlan, ronda: RondaPlan) -> tuple[str | None, str | None]:
        if slot.equipo:
            return slot.equipo["nombre"], None
        origen = plan[ronda.idx_origen]
        return None, texto_placeholder(ronda.toma_perdedor, origen.nombre, slot.origen_llave)

    rondas_preview = []
    for ronda in plan:
        partidos = []
        for local, visitante in ronda.llaves:
            nl, phl = lado(local, ronda)
            nv, phv = lado(visitante, ronda)
            partidos.append({
                "local": nl,
                "visitante": nv,
                "placeholder_local": phl,
                "placeholder_visitante": phv,
            })
        for bye in ronda.byes:
            partidos.append({"bye": bye["nombre"]})
        rondas_preview.append({
            "nombre": ronda.nombre,
            "orden": ronda.orden,
            "ida_y_vuelta": ida_y_vuelta,
            "es_tercer_puesto": ronda.es_tercer_puesto,
            "partidos": partidos,
        })

    total_partidos = sum(len(r.llaves) for r in plan) * (2 if ida_y_vuelta else 1)
    return PlayoffPreviewResponse(
        total_rondas=len(rondas_preview),
        total_partidos=total_partidos,
        formato=request.formato,
        rondas=rondas_preview,
    )


def _crear_llave(
    db: Session,
    id_torneo: int,
    ronda: FixturePlayoffRonda,
    numero_llave: int,
    local: SlotPlan,
    visitante: SlotPlan,
    nombre_origen: str | None,
    username: str,
) -> list[Partido]:
    """Crea el partido de una llave (y su vuelta, si la ronda es ida y vuelta)."""
    def placeholder(slot: SlotPlan) -> str | None:
        if slot.origen_llave is None or nombre_origen is None:
            return None
        return texto_placeholder(ronda.toma_perdedor, nombre_origen, slot.origen_llave)

    def nuevo(a: SlotPlan, b: SlotPlan, es_vuelta: bool) -> Partido:
        p = Partido(
            id_torneo=id_torneo,
            id_fixture_playoff_ronda=ronda.id_fixture_playoff_ronda,
            numero_llave=numero_llave,
            es_vuelta=es_vuelta,
            id_equipo_local=a.equipo["id"] if a.equipo else None,
            id_equipo_visitante=b.equipo["id"] if b.equipo else None,
            origen_local_llave=a.origen_llave,
            origen_visitante_llave=b.origen_llave,
            placeholder_local=placeholder(a),
            placeholder_visitante=placeholder(b),
            # Los partidos de playoff van directamente a PENDIENTE: se ven en
            # el cuadro público aunque todavía no tengan fecha.
            estado_partido="PENDIENTE",
            creado_por=username,
        )
        db.add(p)
        return p

    partidos = [nuevo(local, visitante, False)]
    if ronda.ida_y_vuelta:
        # En la vuelta se invierte la localía, y con ella los orígenes.
        partidos.append(nuevo(visitante, local, True))
    return partidos


def generar_playoff(
    db: Session, id_torneo: int, request: GenerarPlayoffRequest, username: str
) -> list:
    """Genera y guarda el cuadro completo. Sólo si el torneo no tiene partidos jugados."""
    tiene_jugados = (
        db.query(Partido)
        .filter(
            Partido.id_torneo == id_torneo,
            Partido.estado_partido == "TERMINADO",
        )
        .first()
    )
    if tiene_jugados:
        raise HTTPException(400, "El torneo tiene partidos ya jugados. No se puede regenerar el fixture.")

    plan = _plan_desde_request(db, id_torneo, request)

    # Limpiar bracket previo: partidos programados (no jugados) y sus rondas.
    db.query(Partido).filter(
        Partido.id_torneo == id_torneo,
        Partido.estado_partido != "TERMINADO",
    ).delete(synchronize_session=False)
    db.query(FixturePlayoffRonda).filter(FixturePlayoffRonda.id_torneo == id_torneo).delete()
    db.flush()

    ida_y_vuelta = request.formato == "ida_y_vuelta"
    rondas_db: list[FixturePlayoffRonda] = []
    for ronda in plan:
        origen = rondas_db[ronda.idx_origen] if ronda.idx_origen is not None else None
        ronda_obj = FixturePlayoffRonda(
            id_torneo=id_torneo,
            nombre=ronda.nombre,
            orden=ronda.orden,
            ida_y_vuelta=ida_y_vuelta,
            es_tercer_puesto=ronda.es_tercer_puesto,
            id_ronda_origen=origen.id_fixture_playoff_ronda if origen else None,
            toma_perdedor=ronda.toma_perdedor,
            creado_por=username,
        )
        db.add(ronda_obj)
        db.flush()
        rondas_db.append(ronda_obj)

        for numero, (local, visitante) in enumerate(ronda.llaves, start=1):
            _crear_llave(
                db, id_torneo, ronda_obj, numero, local, visitante,
                origen.nombre if origen else None, username,
            )
    db.flush()

    db.commit()

    from app.services.fixture_services import listar_fixture_por_torneo
    return listar_fixture_por_torneo(db, id_torneo)


def _penales_del_partido(db: Session, partido: Partido) -> tuple[int, int] | None:
    """
    Penales convertidos por cada lado en la tanda de ESTE partido.

    Devuelve `(penales_local, penales_visitante)` según las inscripciones del
    propio partido, o `None` si no hay tanda cargada. El lado sale de
    `id_inscripcion`, nunca del club: si se enfrentan dos equipos del mismo club
    la comparación por club daría verdadero para los dos lados.
    """
    from app.models.penal_definicion import PenalDefinicion

    if not partido.id_inscripcion_local or not partido.id_inscripcion_visitante:
        return None

    filas = (
        db.query(PenalDefinicion.id_inscripcion, func.count(PenalDefinicion.id_penal_definicion))
        .filter(
            PenalDefinicion.id_partido == partido.id_partido,
            PenalDefinicion.convertido.is_(True),
        )
        .group_by(PenalDefinicion.id_inscripcion)
        .all()
    )

    hay_tanda = (
        db.query(PenalDefinicion)
        .filter(PenalDefinicion.id_partido == partido.id_partido)
        .first()
        is not None
    )
    if not hay_tanda:
        return None

    convertidos = {insc: total for insc, total in filas}
    return (
        convertidos.get(partido.id_inscripcion_local, 0),
        convertidos.get(partido.id_inscripcion_visitante, 0),
    )


def _ganador_por_penales(db: Session, partido: Partido) -> int | None:
    """
    Equipo que gana la tanda de este partido, o `None` si no hay tanda cargada
    o si quedó empatada (una tanda empatada no define nada).

    Devuelve el `id_equipo` del partido donde se pateó la tanda. En una serie de
    ida y vuelta eso es el partido de VUELTA, donde los equipos están invertidos
    respecto del cruce: por eso se usan `id_equipo_local` / `id_equipo_visitante`
    de ESE partido y no los de la llave.
    """
    penales = _penales_del_partido(db, partido)
    if penales is None:
        return None

    pen_local, pen_visitante = penales
    if pen_local > pen_visitante:
        return partido.id_equipo_local
    if pen_visitante > pen_local:
        return partido.id_equipo_visitante
    return None


# ── Recálculo del cuadro ──────────────────────────────────────────────────────
#
# El cuadro no se "avanza" de a un partido: se recalcula entero a partir de los
# resultados cada vez que algo cambia (planilla nueva o corregida, puntos
# otorgados o deshechos, cruce editado). Así una corrección se propaga sola por
# todas las rondas, y deshacerla vuelve el cuadro a como estaba.


def _estado(p: Partido) -> str:
    return str(getattr(p.estado_partido, "value", p.estado_partido))


def _resultado_llave(
    db: Session, partidos: list[Partido], ida_y_vuelta: bool
) -> tuple[int, int] | None:
    """
    `(ganador, perdedor)` de una llave, o `None` si todavía no está definida:
    falta jugar algún partido, falta un equipo, o terminó empatada sin tanda de
    penales que la defina.

    En ida y vuelta se suman los goles de los dos partidos y, si la serie queda
    empatada, decide la tanda del partido de vuelta. Los penales nunca se suman
    al marcador: sólo definen quién pasa.
    """
    ida = next((p for p in partidos if not p.es_vuelta), None)
    if ida is None or ida.id_equipo_local is None or ida.id_equipo_visitante is None:
        return None
    equipos = {ida.id_equipo_local, ida.id_equipo_visitante}

    jugados = [ida]
    if ida_y_vuelta:
        vuelta = next((p for p in partidos if p.es_vuelta), None)
        if vuelta is None or {vuelta.id_equipo_local, vuelta.id_equipo_visitante} != equipos:
            return None
        jugados.append(vuelta)

    if any(_estado(p) != "TERMINADO" for p in jugados):
        return None

    goles = {e: 0 for e in equipos}
    for p in jugados:
        detalle = db.get(PartidoDetallado, p.id_partido)
        if detalle is None or detalle.goles_local is None or detalle.goles_visitante is None:
            return None
        goles[p.id_equipo_local] += detalle.goles_local
        goles[p.id_equipo_visitante] += detalle.goles_visitante

    a, b = ida.id_equipo_local, ida.id_equipo_visitante
    if goles[a] > goles[b]:
        return a, b
    if goles[b] > goles[a]:
        return b, a

    # Empate: lo define la tanda del último partido de la serie.
    ganador = _ganador_por_penales(db, jugados[-1])
    if ganador not in equipos:
        return None
    return ganador, (b if ganador == a else a)


def _nombre_equipo(db: Session, id_equipo: int | None) -> str:
    if id_equipo is None:
        return "nadie"
    equipo = db.get(Equipo, id_equipo)
    return equipo.nombre if equipo else f"equipo {id_equipo}"


def _rondas_con_partidos(
    db: Session, id_torneo: int
) -> tuple[list[FixturePlayoffRonda], dict[int, list[Partido]]]:
    rondas = (
        db.query(FixturePlayoffRonda)
        .filter(FixturePlayoffRonda.id_torneo == id_torneo)
        .order_by(FixturePlayoffRonda.orden)
        .all()
    )
    partidos = {
        r.id_fixture_playoff_ronda: (
            db.query(Partido)
            .filter(Partido.id_fixture_playoff_ronda == r.id_fixture_playoff_ronda)
            .order_by(Partido.numero_llave.asc().nulls_last(), Partido.es_vuelta, Partido.id_partido)
            .all()
        )
        for r in rondas
    }
    return rondas, partidos


def recalcular_cuadro(db: Session, id_torneo: int, username: str) -> list[str]:
    """
    Recalcula quién ocupa cada lugar del cuadro de playoff de un torneo a partir
    de los resultados actuales, ronda por ronda.

    - Un lugar que sale de una llave ya definida recibe al ganador (o al
      perdedor, en el 3er puesto). Si la llave dejó de estar definida (se
      deshizo o se corrigió el resultado), vuelve al placeholder.
    - Si un lugar tendría que cambiar pero ese partido **ya se jugó**, no se
      toca nada: se rechaza toda la operación con un 409 que explica qué
      partido habría que corregir primero. Las correcciones que no cambian
      quién avanza (un gol, una tarjeta) pasan sin problema.

    No hace commit. Devuelve la lista de cambios aplicados, en lenguaje llano,
    para mostrarle al admin qué se movió.
    """
    db.flush()
    # La vista de resultados se lee de la base: hay que olvidar lo cacheado.
    db.expire_all()

    rondas, partidos_por_ronda = _rondas_con_partidos(db, id_torneo)
    if not any(r.id_ronda_origen for r in rondas):
        return []
    por_id = {r.id_fixture_playoff_ronda: r for r in rondas}

    resultados: dict[tuple[int, int], tuple[int, int] | None] = {}
    cambios: list[str] = []
    conflictos: list[str] = []
    equipos_afectados: set[int] = set()

    for ronda in rondas:
        origen = por_id.get(ronda.id_ronda_origen) if ronda.id_ronda_origen else None
        partidos = partidos_por_ronda[ronda.id_fixture_playoff_ronda]

        if origen is not None:
            for p in partidos:
                for lado in ("local", "visitante"):
                    llave_origen = getattr(p, f"origen_{lado}_llave")
                    if llave_origen is None:
                        continue
                    resultado = resultados.get((origen.id_fixture_playoff_ronda, llave_origen))
                    nuevo = None if resultado is None else resultado[1 if ronda.toma_perdedor else 0]
                    texto = texto_placeholder(ronda.toma_perdedor, origen.nombre, llave_origen)
                    actual = getattr(p, f"id_equipo_{lado}")
                    llave_txt = f"{ronda.nombre} {p.numero_llave}" if ronda.nombre != "Final" else "Final"

                    if actual == nuevo:
                        # Sólo sincroniza el texto (no es un cambio de equipo).
                        placeholder = None if nuevo else texto
                        if getattr(p, f"placeholder_{lado}") != placeholder:
                            setattr(p, f"placeholder_{lado}", placeholder)
                        continue

                    if _estado(p) == "TERMINADO":
                        conflictos.append(
                            f"{llave_txt} ya se jugó con {_nombre_equipo(db, actual)}, "
                            f"pero ese lugar ({texto}) ahora le corresponde a "
                            f"{_nombre_equipo(db, nuevo) if nuevo else 'un equipo todavía sin definir'}."
                        )
                        continue

                    setattr(p, f"id_equipo_{lado}", nuevo)
                    setattr(p, f"placeholder_{lado}", None if nuevo else texto)
                    # La inscripción se completa al cargar la planilla; si quedó
                    # la del equipo anterior, ya no corresponde.
                    setattr(p, f"id_inscripcion_{lado}", None)
                    p.actualizado_por = username
                    equipos_afectados |= {e for e in (actual, nuevo) if e is not None}

                    if p.es_vuelta:
                        continue  # el cambio ya se informó con la ida
                    if nuevo and actual:
                        cambios.append(
                            f"{llave_txt}: {_nombre_equipo(db, nuevo)} reemplaza a "
                            f"{_nombre_equipo(db, actual)} ({texto})."
                        )
                    elif nuevo:
                        cambios.append(f"{llave_txt}: pasa {_nombre_equipo(db, nuevo)} ({texto}).")
                    else:
                        cambios.append(
                            f"{llave_txt}: se quita a {_nombre_equipo(db, actual)}; "
                            f"queda «{texto}» hasta que se defina."
                        )

        por_llave: dict[int, list[Partido]] = {}
        for p in partidos:
            if p.numero_llave is not None:
                por_llave.setdefault(p.numero_llave, []).append(p)
        for llave, ps in por_llave.items():
            resultados[(ronda.id_fixture_playoff_ronda, llave)] = _resultado_llave(
                db, ps, ronda.ida_y_vuelta
            )

    if conflictos:
        raise HTTPException(
            409,
            "No se puede guardar: el cambio altera quién avanza en el playoff y "
            "el partido siguiente ya se jugó.\n- "
            + "\n- ".join(dict.fromkeys(conflictos))
            + "\nPrimero corregí o deshacé ese partido. Las correcciones que no "
            "cambian quién avanza (goles, tarjetas) se pueden hacer sin problema.",
        )

    db.flush()

    if equipos_afectados:
        # Un equipo que entra o sale de un cruce cambia su "próximo partido",
        # que es donde se cumplen las suspensiones.
        from app.services.suspensiones_services import recalcular_cola_por_equipos_en_torneo
        recalcular_cola_por_equipos_en_torneo(db, id_torneo, sorted(equipos_afectados))

    for cambio in cambios:
        logger.info("Cuadro del torneo %s (%s): %s", id_torneo, username, cambio)
    return cambios


def recalcular_cuadro_si_playoff(db: Session, partido: Partido, username: str) -> list[str]:
    """Atajo para los servicios de partidos: recalcula sólo si es de playoff."""
    if not partido.id_fixture_playoff_ronda:
        return []
    return recalcular_cuadro(db, partido.id_torneo, username)


def _es_ronda_estructurada(db: Session, ronda: FixturePlayoffRonda) -> bool:
    """La ronda es parte de un cuadro: recibe equipos de otra o le pasa a otra."""
    if ronda.id_ronda_origen is not None:
        return True
    return (
        db.query(FixturePlayoffRonda)
        .filter(FixturePlayoffRonda.id_ronda_origen == ronda.id_fixture_playoff_ronda)
        .first()
        is not None
    )


def validar_borrado_partido_playoff(db: Session, partido: Partido) -> None:
    """
    Los partidos que forman parte de un cuadro no se borran sueltos: el cuadro
    perdería una llave y el ganador de la ronda anterior no tendría adónde ir.
    Para cambiar quién juega un cruce está la edición de cruces.
    """
    if not partido.id_fixture_playoff_ronda:
        return
    ronda = db.get(FixturePlayoffRonda, partido.id_fixture_playoff_ronda)
    if ronda and _es_ronda_estructurada(db, ronda):
        raise HTTPException(
            400,
            "Este partido es parte del cuadro de playoff y no se puede borrar suelto. "
            "Si querés cambiar quién lo juega, usá «Editar cruce»; si querés rehacer "
            "todo el cuadro, regeneralo.",
        )


def preparar_partido_manual_en_ronda(db: Session, partido: Partido) -> None:
    """
    Asigna el número de llave a un partido creado a mano dentro de una ronda.
    En rondas que son parte de un cuadro generado no se permite: ahí los cruces
    se cambian editándolos, no agregando partidos sueltos.
    """
    if not partido.id_fixture_playoff_ronda:
        return
    ronda = db.get(FixturePlayoffRonda, partido.id_fixture_playoff_ronda)
    if ronda is None:
        raise HTTPException(404, "Ronda de playoff no encontrada")
    if _es_ronda_estructurada(db, ronda):
        raise HTTPException(
            400,
            f"La ronda «{ronda.nombre}» es parte del cuadro generado: no se le "
            "agregan partidos sueltos. Para cambiar quién juega un cruce usá "
            "«Editar cruce».",
        )
    maximo = (
        db.query(func.max(Partido.numero_llave))
        .filter(Partido.id_fixture_playoff_ronda == ronda.id_fixture_playoff_ronda)
        .scalar()
    )
    partido.numero_llave = (maximo or 0) + 1
    partido.es_vuelta = False


def editar_cruce(db: Session, id_partido: int, data: CruceUpdate, username: str) -> list[str]:
    """
    Cambia quién juega un cruce: cada lado puede salir de una llave de la ronda
    origen o ser un equipo fijo. En ida y vuelta se aplica a los dos partidos
    de la serie (en la vuelta, espejado). Después recalcula todo el cuadro y
    devuelve los cambios.

    Los lados se interpretan respecto del partido de ida.
    """
    partido = db.get(Partido, id_partido)
    if not partido or not partido.id_fixture_playoff_ronda:
        raise HTTPException(404, "Partido de playoff no encontrado")
    ronda = db.get(FixturePlayoffRonda, partido.id_fixture_playoff_ronda)
    if partido.numero_llave is None:
        raise HTTPException(400, "El partido no tiene una llave asignada en el cuadro.")

    serie = (
        db.query(Partido)
        .filter(
            Partido.id_fixture_playoff_ronda == ronda.id_fixture_playoff_ronda,
            Partido.numero_llave == partido.numero_llave,
        )
        .all()
    )
    if any(_estado(p) == "TERMINADO" for p in serie):
        raise HTTPException(
            400,
            "Este cruce ya se jugó: no se puede cambiar quién lo juega. "
            "Si el resultado está mal, corregí la planilla.",
        )
    ida = next((p for p in serie if not p.es_vuelta), partido)
    vuelta = next((p for p in serie if p.es_vuelta), None)

    origen = db.get(FixturePlayoffRonda, ronda.id_ronda_origen) if ronda.id_ronda_origen else None
    llaves_origen: set[int] = set()
    if origen:
        llaves_origen = {
            n for (n,) in db.query(Partido.numero_llave)
            .filter(
                Partido.id_fixture_playoff_ronda == origen.id_fixture_playoff_ronda,
                Partido.numero_llave.isnot(None),
            )
            .distinct()
        }

    equipos_antes = {e for p in serie for e in (p.id_equipo_local, p.id_equipo_visitante) if e}

    for lado in ("local", "visitante"):
        valor: LadoCruce | None = getattr(data, lado)
        if valor is None:
            continue
        if (valor.origen_llave is None) == (valor.id_equipo is None):
            raise HTTPException(400, f"Lado {lado}: indicá una llave de origen o un equipo, no ambos.")
        if valor.origen_llave is not None:
            if origen is None:
                raise HTTPException(
                    400, f"La ronda «{ronda.nombre}» no recibe equipos de otra ronda: elegí un equipo."
                )
            if valor.origen_llave not in llaves_origen:
                raise HTTPException(
                    400, f"La ronda «{origen.nombre}» no tiene la llave {valor.origen_llave}."
                )
            setattr(ida, f"origen_{lado}_llave", valor.origen_llave)
            setattr(ida, f"id_equipo_{lado}", None)
            setattr(ida, f"placeholder_{lado}", texto_placeholder(ronda.toma_perdedor, origen.nombre, valor.origen_llave))
        else:
            if db.get(Equipo, valor.id_equipo) is None:
                raise HTTPException(404, f"Lado {lado}: equipo no encontrado.")
            setattr(ida, f"origen_{lado}_llave", None)
            setattr(ida, f"id_equipo_{lado}", valor.id_equipo)
            setattr(ida, f"placeholder_{lado}", None)
        setattr(ida, f"id_inscripcion_{lado}", None)

    if ida.id_equipo_local and ida.id_equipo_local == ida.id_equipo_visitante:
        raise HTTPException(400, "El equipo local y el visitante deben ser distintos.")
    if (
        ida.origen_local_llave is not None
        and ida.origen_local_llave == ida.origen_visitante_llave
    ):
        raise HTTPException(400, "Los dos lados no pueden salir de la misma llave.")

    # Cada llave de la ronda origen alimenta un único lugar de esta ronda.
    usadas_por_otras: dict[int, int] = {}
    for p in db.query(Partido).filter(
        Partido.id_fixture_playoff_ronda == ronda.id_fixture_playoff_ronda,
        Partido.es_vuelta.is_(False),
        Partido.numero_llave != ida.numero_llave,
    ):
        for llave in (p.origen_local_llave, p.origen_visitante_llave):
            if llave is not None:
                usadas_por_otras[llave] = p.numero_llave
    for llave in (ida.origen_local_llave, ida.origen_visitante_llave):
        if llave is not None and llave in usadas_por_otras:
            raise HTTPException(
                400,
                f"La llave {llave} de «{origen.nombre if origen else ''}» ya alimenta "
                f"la llave {usadas_por_otras[llave]} de «{ronda.nombre}». Cambiá primero esa.",
            )

    if vuelta is not None:
        vuelta.id_equipo_local, vuelta.id_equipo_visitante = ida.id_equipo_visitante, ida.id_equipo_local
        vuelta.origen_local_llave, vuelta.origen_visitante_llave = ida.origen_visitante_llave, ida.origen_local_llave
        vuelta.placeholder_local, vuelta.placeholder_visitante = ida.placeholder_visitante, ida.placeholder_local
        vuelta.id_inscripcion_local = vuelta.id_inscripcion_visitante = None
        vuelta.actualizado_por = username
    ida.actualizado_por = username

    cambios = recalcular_cuadro(db, ronda.id_torneo, username)

    equipos_despues = {e for p in serie for e in (p.id_equipo_local, p.id_equipo_visitante) if e}
    if equipos_antes != equipos_despues:
        from app.services.suspensiones_services import recalcular_cola_por_equipos_en_torneo
        recalcular_cola_por_equipos_en_torneo(
            db, ronda.id_torneo, sorted(equipos_antes | equipos_despues)
        )

    llave_txt = f"{ronda.nombre} {ida.numero_llave}" if ronda.nombre != "Final" else "Final"
    db.commit()
    return [f"Cruce de {llave_txt} actualizado."] + cambios


def agregar_tercer_puesto(db: Session, id_torneo: int, username: str) -> list[str]:
    """Agrega el partido por el 3er puesto a un cuadro que no lo tiene."""
    rondas, partidos = _rondas_con_partidos(db, id_torneo)
    if any(r.es_tercer_puesto for r in rondas):
        raise HTTPException(400, "El cuadro ya tiene partido por el 3er puesto.")
    principales = [r for r in rondas if not r.es_tercer_puesto]
    if len(principales) < 2:
        raise HTTPException(400, "El cuadro no tiene semifinal.")

    final = principales[-1]
    semifinal = next(
        (r for r in principales if r.id_fixture_playoff_ronda == final.id_ronda_origen),
        principales[-2],
    )
    llaves_semi = {p.numero_llave for p in partidos[semifinal.id_fixture_playoff_ronda]} - {None}
    if llaves_semi != {1, 2}:
        raise HTTPException(400, f"«{semifinal.nombre}» tiene que tener exactamente 2 llaves.")

    ronda = FixturePlayoffRonda(
        id_torneo=id_torneo,
        nombre="Tercer puesto",
        orden=max(r.orden for r in rondas) + 1,
        ida_y_vuelta=final.ida_y_vuelta,
        es_tercer_puesto=True,
        id_ronda_origen=semifinal.id_fixture_playoff_ronda,
        toma_perdedor=True,
        creado_por=username,
    )
    db.add(ronda)
    db.flush()
    _crear_llave(
        db, id_torneo, ronda, 1,
        SlotPlan(origen_llave=1), SlotPlan(origen_llave=2),
        semifinal.nombre, username,
    )
    cambios = recalcular_cuadro(db, id_torneo, username)
    db.commit()
    return ["Se agregó el partido por el 3er puesto."] + cambios


def crear_ronda_playoff(db: Session, id_torneo: int, nombre: str, ida_y_vuelta: bool, username: str) -> FixturePlayoffRonda:
    """Crea una ronda de playoff manualmente para un torneo."""
    ultimo_orden = (
        db.query(FixturePlayoffRonda)
        .filter(FixturePlayoffRonda.id_torneo == id_torneo)
        .count()
    )
    ronda = FixturePlayoffRonda(
        id_torneo=id_torneo,
        nombre=nombre,
        orden=ultimo_orden + 1,
        ida_y_vuelta=ida_y_vuelta,
        creado_por=username,
    )
    db.add(ronda)
    db.commit()
    db.refresh(ronda)
    return ronda


def listar_rondas_playoff(db: Session, id_torneo: int) -> list[FixturePlayoffRonda]:
    return (
        db.query(FixturePlayoffRonda)
        .filter(FixturePlayoffRonda.id_torneo == id_torneo)
        .order_by(FixturePlayoffRonda.orden)
        .all()
    )
