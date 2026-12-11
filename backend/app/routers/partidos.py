"""
Rutas para la gestión de partidos del torneo.
- Lectura de partidos recientes e historial por equipo: acceso público.
- Carga de planilla completa: rol EDITOR o superior.
- Eliminación de partidos en borrador: rol ADMIN o superior.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import get_db
from app.dependencies.permissions import require_editor, require_superuser
from app.schemas.partido import (
    PartidoBase,
    PartidoDetalle,
    PartidoResumen,
    OtorgarPuntosRequest,
    DeshacerPuntosResponse,
)
from app.schemas.planilla_partido import PlanillaPartidoCreate, PartidoEdicionResponse

from app.services.partidos_services import (
    crear_planilla_partido,
    deshacer_puntos_partido,
    get_partido_by_id,
    get_ultimos_partidos,
    get_torneos_con_partidos,
    get_historial_por_equipo,
    get_partido_edicion,
    actualizar_planilla_partido,
    eliminar_partido_service,
    otorgar_puntos_partido,
)

router = APIRouter(
    prefix="/partidos",
    tags=["Partidos"],
)


@router.get("/recientes", response_model=List[PartidoResumen])
def listar_partidos_recientes(
    torneo_id: Optional[int] = Query(None),
    limit: int = Query(200, ge=1, le=200),
    db: Session = Depends(get_db),
) -> List[PartidoResumen]:
    """
    Últimos partidos, del más reciente al más viejo, en versión resumen
    (equipos, marcador, penales, ronda). Acceso público.

    - Sin `torneo_id`: los últimos `limit` de todos los torneos (máx. 200).
    - Con `torneo_id`: TODOS los partidos de ese torneo; `limit` no se aplica.

    El detalle de un partido (planteles, goles, tarjetas) está en
    `GET /partidos/{id}`. Los penales van siempre aparte del marcador.
    """
    return get_ultimos_partidos(db, torneo_id=torneo_id, limit=limit)


@router.get("/torneos-con-partidos", response_model=List[int])
def listar_torneos_con_partidos(db: Session = Depends(get_db)) -> List[int]:
    """
    Devuelve los IDs de los torneos que tienen partidos cargados. Acceso público.

    Lo usa la página pública de resultados para armar el selector sin tener
    que descargar todos los partidos de todos los torneos.
    """
    return get_torneos_con_partidos(db)

@router.get("/{partido_id}", response_model=PartidoDetalle)
def detalle_partido(partido_id: int, db: Session = Depends(get_db)):
    """
    Devuelve el detalle completo de un partido por su ID. Acceso público.

    El `response_model` es necesario para exponer la definición por penales:
    se calcula con properties del modelo y sin él FastAPI serializaría sólo las
    columnas. Los penales van SIEMPRE en campos aparte; `goles_local` y
    `goles_visitante` no los incluyen nunca.
    """
    partido = get_partido_by_id(db, partido_id)
    if not partido:
        raise HTTPException(status_code=404, detail="Partido no encontrado")
    return partido

# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.post(
    "/planilla",
    response_model=PartidoBase,
    status_code=status.HTTP_201_CREATED,
)
def crear_planilla(
    data: PlanillaPartidoCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_editor),
):
    """
    Carga la planilla completa de un partido (resultado, goles, tarjetas).
    Requiere rol EDITOR o superior.
    """
    return crear_planilla_partido(db, data, current_user)


# 🔐 SUPERUSUARIO
@router.delete("/{id_partido}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_partido(
    id_partido: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_superuser),
):
    """
    Elimina un partido y todos sus datos asociados (goles, tarjetas, participantes).
    Si estaba TERMINADO, recalcula la tabla de posiciones del torneo. Requiere rol SUPERUSUARIO.
    """
    eliminar_partido_service(db, id_partido)


@router.get("/equipos/{id_equipo}", response_model=List[PartidoDetalle])
def listar_historial_equipo(
    id_equipo: int,
    limit: int = Query(10),
    db: Session = Depends(get_db)
):
    """
    Devuelve los últimos N partidos disputados por un equipo.
    El parámetro `limit` controla la cantidad de resultados (por defecto 10).
    Acceso público.
    """
    partidos = get_historial_por_equipo(db, id_equipo=id_equipo, limit=limit)
    if not partidos:
        return []
    return partidos


# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.get("/planilla/{id_partido}/editar", response_model=PartidoEdicionResponse)
def obtener_planilla_para_editar(
    id_partido: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_editor),
):
    """
    Obtiene los datos estructurados de un partido para precarga en modo edición.
    Incluye participantes (separados local/visitante), goles y tarjetas.
    Requiere rol EDITOR o superior.
    """
    return get_partido_edicion(db, id_partido)


@router.put("/planilla/{id_partido}", response_model=PartidoBase)
def actualizar_planilla(
    id_partido: int,
    data: PlanillaPartidoCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_editor),
):
    """
    Actualiza la planilla completa de un partido existente.
    Borra y recrea participantes, goles y tarjetas.
    Mantiene el id_partido para preservar referencias (como fixture_partido).
    Requiere rol EDITOR o superior.
    """
    return actualizar_planilla_partido(db, id_partido, data, current_user)


@router.post("/fixture/{id_fixture_partido}/otorgar-puntos", response_model=PartidoBase)
def otorgar_puntos(
    id_fixture_partido: int,
    data: OtorgarPuntosRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_editor),
):
    """
    Otorga puntos a un partido mediante goles por defecto
    (descalificación, no presentación, abandono, etc.).

    **Anula los goles que ya estuvieran cargados**: el resultado pasa a ser
    exclusivamente los goles por defecto, para que el marcador y la diferencia de
    gol no queden con doble carga. La convocatoria y las tarjetas se conservan.

    Cambia el estado a TERMINADO y recalcula posiciones.
    Requiere rol EDITOR o superior.
    """
    return otorgar_puntos_partido(
        db,
        id_fixture_partido,
        data.goles_local,
        data.goles_visitante,
        current_user,
        motivo=data.motivo,
        descripcion=data.descripcion,
        sin_puntos=data.sin_puntos,
    )

# 🔐 EDITOR / ADMIN / SUPERUSUARIO
@router.delete(
    "/fixture/{id_partido}/otorgar-puntos",
    response_model=DeshacerPuntosResponse,
    summary="Deshacer la entrega de puntos de un partido",
)
def deshacer_puntos(
    id_partido: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_editor),
):
    """
    Deshace una entrega de puntos hecha por error: limpia los goles por defecto
    y el motivo, devuelve el partido a PENDIENTE y **recalcula la tabla de
    posiciones**.

    Los goles que la entrega había anulado **no se recuperan**: si el partido se
    jugó, hay que volver a cargar la planilla.

    Requiere rol EDITOR o superior.
    """
    return deshacer_puntos_partido(
        db=db,
        id_partido=id_partido,
        current_user=current_user,
    )
