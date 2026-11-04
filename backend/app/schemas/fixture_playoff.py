from typing import Optional, Literal
from pydantic import BaseModel

TipoFormatoPlayoff = Literal["ida", "ida_y_vuelta"]
TipoAsignacion = Literal["automatico", "manual"]
TipoRondaInicial = Literal["dieciseisavos", "octavos", "cuartos", "semifinal", "final"]


class DueloManual(BaseModel):
    """Par de equipos para el primer round del playoff manual."""
    id_equipo_local: int
    id_equipo_visitante: int


class GenerarPlayoffRequest(BaseModel):
    formato: TipoFormatoPlayoff = "ida"
    asignacion: TipoAsignacion = "automatico"
    duelos: Optional[list[DueloManual]] = None  # solo para asignacion=manual
    # Ronda inicial (solo automatico). Si se indica, clasifican los N mejores
    # de la tabla del torneo base. Si es None, se usan todos los inscriptos.
    ronda_inicial: Optional[TipoRondaInicial] = None
    # Agrega un partido por el 3er puesto (perdedores de semifinal).
    # Solo tiene efecto si el bracket tiene semifinal (4+ equipos).
    tercer_puesto: bool = False


class PlayoffPartidoPreview(BaseModel):
    ronda_nombre: str
    ronda_orden: int
    placeholder_local: Optional[str] = None
    placeholder_visitante: Optional[str] = None
    nombre_equipo_local: Optional[str] = None
    nombre_equipo_visitante: Optional[str] = None


class PlayoffPreviewResponse(BaseModel):
    total_rondas: int
    total_partidos: int
    formato: TipoFormatoPlayoff
    rondas: list[dict]


class PlayoffRondaCreate(BaseModel):
    nombre: str
    ida_y_vuelta: bool = False


class PlayoffRondaResponse(BaseModel):
    id_fixture_playoff_ronda: int
    id_torneo: int
    nombre: str
    orden: int
    ida_y_vuelta: bool
    es_tercer_puesto: bool = False
    # De qué ronda salen los equipos (None = equipos fijos) y si son los
    # perdedores (3er puesto) en vez de los ganadores.
    id_ronda_origen: Optional[int] = None
    toma_perdedor: bool = False

    class Config:
        from_attributes = True


class LadoCruce(BaseModel):
    """Un lado de un cruce: sale de una llave de la ronda origen, o es un equipo fijo."""
    origen_llave: Optional[int] = None
    id_equipo: Optional[int] = None


class CruceUpdate(BaseModel):
    """Cambio de quién juega un cruce. Los lados se refieren al partido de ida;
    un lado que no se manda queda como está."""
    local: Optional[LadoCruce] = None
    visitante: Optional[LadoCruce] = None


class InformeCuadroResponse(BaseModel):
    """Qué cambió en el cuadro después de una operación, en lenguaje llano."""
    cambios: list[str]
