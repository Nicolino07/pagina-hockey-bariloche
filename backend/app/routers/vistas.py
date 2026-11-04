# app/routers/vistas.py

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import List, Optional

from app.database import get_db
from app.dependencies.permissions import require_editor
from app.schemas.vistas import (
    PlantelActivoIntegrante,
    PlantelActivoIntegranteDetalle,
    PersonasArbitro,
    PosicionSchema,
    TarjetaDetalle,
    TarjetaAcumulada,
    GoleadorTorneo,
    VallaMenosVencida,
    JugadorParticipoTorneo
)
from app.services.competencia import id_competencia



router = APIRouter(
    prefix="/vistas",
    tags=["Vistas"],
    responses={
        404: {"description": "Recurso no encontrado"},
        500: {"description": "Error interno del servidor"}
    }
)


# Selección determinista del plantel cuando NO se especifica torneo.
# Desde la migración 0033 un equipo puede tener varios planteles activos (uno
# por torneo), así que filtrar solo por `plantel_activo = true` devolvería filas
# de planteles distintos mezcladas. Se elige uno solo: el histórico si existe
# (comportamiento previo), y si no el más reciente.
_SQL_PLANTEL_SIN_TORNEO = """
    SELECT id_plantel
    FROM plantel
    WHERE id_equipo = :id_equipo
      AND activo = true
      AND borrado_en IS NULL
    ORDER BY (id_torneo IS NULL) DESC, fecha_apertura DESC, id_plantel DESC
    LIMIT 1
"""


def _plantel_detallado(
    db: Session,
    id_equipo: int,
    id_torneo: Optional[int],
    rol: Optional[str],
):
    """Filas de vw_plantel_detallado de UN plantel del equipo (ver endpoints abajo).

    Devuelve todas las columnas de la vista, DNI incluido: cada endpoint decide
    qué expone mediante su response_model.
    """
    try:
        if id_torneo is not None:
            # Resolución canónica (espejo de app/services/plantel_resolver.py).
            id_plantel = db.execute(
                text("SELECT fn_plantel_de_equipo_en_torneo(:id_equipo, :id_torneo)"),
                {"id_equipo": id_equipo, "id_torneo": id_torneo},
            ).scalar()
        else:
            id_plantel = db.execute(
                text(_SQL_PLANTEL_SIN_TORNEO), {"id_equipo": id_equipo}
            ).scalar()

        if id_plantel is None:
            return []

        query = """
            SELECT *
            FROM vw_plantel_detallado
            WHERE id_plantel = :id_plantel
        """
        params = {"id_plantel": id_plantel}

        if rol:
            query += " AND (rol_en_plantel = :rol OR rol_en_plantel IS NULL)"
            params["rol"] = rol

        query += " ORDER BY rol_en_plantel, apellido_persona, nombre_persona"

        return db.execute(text(query), params).mappings().all()

    except Exception as e:
        print(f"Error en DB: {e}") # Debug para consola
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al obtener el plantel detallado: {str(e)}"
        )


@router.get(
    "/plantel-activo/{id_equipo}",
    response_model=List[PlantelActivoIntegrante],
    summary="Obtener el plantel de un equipo",
    description=(
        "Devuelve el plantel de un equipo, siempre de UN solo plantel. "
        "Con `id_torneo` resuelve el plantel de ese torneo (contemplando "
        "playoffs y el fallback al plantel histórico). Sin `id_torneo` elige el "
        "histórico si existe y, si no, el más reciente. "
        "Si el plantel existe pero no tiene integrantes, devuelve una fila con "
        "los datos de persona en null. Acceso público: no incluye el DNI."
    ),
)
def obtener_plantel_activo_por_equipo(
    id_equipo: int,
    id_torneo: Optional[int] = Query(None, description="Torneo para el que se quiere la nómina"),
    rol: Optional[str] = Query(None, description="Filtrar por rol (JUGADOR, DT, etc.)"),
    db: Session = Depends(get_db),
):
    return _plantel_detallado(db, id_equipo, id_torneo, rol)


# 🔐 EDITOR
@router.get(
    "/plantel-activo/{id_equipo}/detalle",
    response_model=List[PlantelActivoIntegranteDetalle],
    summary="Obtener el plantel de un equipo con DNI",
    description="Igual que `/plantel-activo/{id_equipo}` pero incluye el DNI. Rol EDITOR o superior.",
)
def obtener_plantel_activo_detalle_por_equipo(
    id_equipo: int,
    id_torneo: Optional[int] = Query(None, description="Torneo para el que se quiere la nómina"),
    rol: Optional[str] = Query(None, description="Filtrar por rol (JUGADOR, DT, etc.)"),
    db: Session = Depends(get_db),
    current_user=Depends(require_editor),
):
    return _plantel_detallado(db, id_equipo, id_torneo, rol)

@router.get(
    "/persona-arbitro/",
    response_model=List[PersonasArbitro],
    summary="Obtener arbitros activos",
    description="Devuelve todos los arbitros activos",
)
def obtener_arbitros(
    db: Session = Depends(get_db),
):
    # Aquí debes consultar la vista de la base de datos
    # Asumiendo que tu vista se llama "vista_arbitros_activos"
    arbitros = db.execute(
        text("SELECT * FROM vista_arbitros_activos")
    ).fetchall()
    
    # O si usas SQLAlchemy ORM con un modelo mapeado a la vista:
    # arbitros = db.query(VistaArbitros).all()
    
    return arbitros

@router.get("/torneos/{id_torneo}/posiciones", response_model=List[PosicionSchema])
def get_tabla_posiciones(id_torneo: int, db: Session = Depends(get_db)):
    try:
        # Consultamos la vista directamente
        query = text("""
            SELECT * FROM vw_tabla_posiciones 
            WHERE id_torneo = :id_torneo
        """)
        
        result = db.execute(query, {"id_torneo": id_torneo}).mappings().all()
        
        if not result:
            return [] # O podrías lanzar una 404 si el torneo no existe
            
        return result
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail="Error al obtener la tabla")
    

@router.get("/tarjetas/", response_model=List[TarjetaDetalle])
def get_tarjetas_filtradas(
    id_torneo: Optional[int] = None,
    id_equipo: Optional[int] = None,
    id_persona: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Tarjetas válidas con su detalle. Con `id_torneo` trae las de toda la
    competencia: una final devuelve también las de su torneo base."""
    # Base de la consulta
    query_str = "SELECT * FROM vw_tarjetas_detalle_torneo WHERE 1=1"
    params = {}

    # Filtros dinámicos
    if id_torneo:
        query_str += " AND id_torneo = :id_torneo"
        params["id_torneo"] = id_competencia(db, id_torneo)
    
    if id_equipo:
        query_str += " AND id_equipo = :id_equipo"
        params["id_equipo"] = id_equipo

    if id_persona:
        query_str += " AND id_persona = :id_persona"
        params["id_persona"] = id_persona

    # Orden predeterminado por fecha de partido
    query_str += " ORDER BY fecha_partido DESC"

    result = db.execute(text(query_str), params).mappings().all()
    return result


@router.get("/tarjetas-acumuladas", response_model=List[TarjetaAcumulada])
def get_tarjetas_acumuladas(
    id_torneo: Optional[int] = None,
    id_equipo: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Tarjetas acumuladas por persona: una sola fila aunque esté en varios
    equipos del torneo, con los totales de la persona (que es como se cuentan
    las suspensiones). Con `id_torneo` cuenta toda la competencia: las finales
    suman con su torneo base. `id_equipo` deja a quienes figuraron en ese
    equipo."""
    query_str = "SELECT * FROM vw_tarjetas_acumuladas_torneo WHERE 1=1"
    params = {}

    if id_torneo:
        query_str += " AND id_torneo = :id_torneo"
        params["id_torneo"] = id_competencia(db, id_torneo)
    
    if id_equipo:
        query_str += " AND :id_equipo = ANY(ids_equipo)"
        params["id_equipo"] = id_equipo

    # Ordenamos por total de tarjetas primero, luego por las más graves como desempate
    query_str += " ORDER BY total_tarjetas DESC, total_rojas DESC, total_amarillas DESC"

    result = db.execute(text(query_str), params).mappings().all()
    return result


@router.get("/goleadores/{id_torneo}", response_model=List[GoleadorTorneo])
def get_goleadores_torneo(id_torneo: int, db: Session = Depends(get_db)):
    """Goleadores de la competencia: los goles de las finales suman con los
    de su torneo base, y pedir una final devuelve la tabla completa."""
    query = text("""
        SELECT * FROM v_goleadores_torneo
        WHERE id_torneo = :id_torneo
        ORDER BY goles_netos_en_torneo DESC
    """)
    result = db.execute(query, {"id_torneo": id_competencia(db, id_torneo)}).mappings().all()
    return result


@router.get("/valla-menos-vencida/{id_torneo}", response_model=List[VallaMenosVencida])
def get_valla_menos_vencida(id_torneo: int, db: Session = Depends(get_db)):
    """
    Ranking de equipos con menos goles recibidos en el torneo.

    Devuelve todos los equipos que jugaron al menos un partido, sin corte:
    con un top fijo, los últimos de la tabla desaparecían del ranking.
    """
    query = text("""
        SELECT * FROM v_valla_menos_vencida_torneo
        WHERE id_torneo = :id_torneo
        ORDER BY goles_en_contra ASC, promedio_goles_recibidos ASC
    """)
    result = db.execute(query, {"id_torneo": id_torneo}).mappings().all()
    return result


@router.get(
    "/jugadores-participaron/{id_torneo}",
    response_model=List[JugadorParticipoTorneo],
    summary="Jugadores que participaron en un torneo",
    description=(
        "Lista de quiénes fueron efectivamente planillados en el torneo, con "
        "partidos jugados. Es un hecho histórico derivado de las planillas, así "
        "que funciona igual para torneos cerrados. Los playoffs se agrupan con "
        "su torneo base."
    ),
)
def get_jugadores_participaron_torneo(
    id_torneo: int,
    id_equipo: Optional[int] = Query(None, description="Filtrar por equipo"),
    rol: Optional[str] = Query(None, description="Filtrar por rol (JUGADOR, DT, etc.)"),
    db: Session = Depends(get_db),
):
    query = """
        SELECT * FROM vw_jugadores_participaron_torneo
        WHERE id_torneo = :id_torneo
    """
    params = {"id_torneo": id_torneo}

    if id_equipo is not None:
        query += " AND id_equipo = :id_equipo"
        params["id_equipo"] = id_equipo
    if rol:
        query += " AND rol_en_plantel = :rol"
        params["rol"] = rol

    query += " ORDER BY nombre_equipo, apellido_persona, nombre_persona"
    return db.execute(text(query), params).mappings().all()