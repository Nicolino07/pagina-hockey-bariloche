from datetime import date, datetime, time
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, field_validator
from app.schemas.validators import corregir_anio_fecha

TipoFixture = Literal["simple", "ida_y_vuelta", "ida_y_vuelta_aleatorio"]


class FixtureGenerarRequest(BaseModel):
    tipo: TipoFixture = "simple"


class FixturePartidoPreview(BaseModel):
    """Partido generado para previsualización, sin ID (aún no guardado)."""
    numero_fecha: int
    rueda: str
    id_equipo_local: int
    id_equipo_visitante: int
    nombre_equipo_local: str
    nombre_equipo_visitante: str


class FixtureDescansoPreview(BaseModel):
    """Equipo que descansa en una fecha (número impar de equipos)."""
    numero_fecha: int
    rueda: str
    id_equipo: int
    nombre_equipo: str


class FixturePreviewResponse(BaseModel):
    total_fechas: int
    total_partidos: int
    tipo: TipoFixture
    partidos: list[FixturePartidoPreview]
    descansos: list[FixtureDescansoPreview]

EstadoPartido = Literal["BORRADOR", "PENDIENTE", "TERMINADO", "SUSPENDIDO", "ANULADO", "REPROGRAMADO"]


class FixturePartidoCreate(BaseModel):
    """Datos para programar un partido futuro."""
    id_torneo: int
    id_equipo_local: int
    id_equipo_visitante: int
    fecha_programada: Optional[date] = None
    horario: Optional[time] = None
    ubicacion: Optional[str] = None
    numero_fecha: Optional[int] = None
    id_fixture_playoff_ronda: Optional[int] = None
    estado: Optional[EstadoPartido] = None

    @field_validator("fecha_programada", mode="after")
    @classmethod
    def validar_fecha(cls, v: Optional[date]) -> Optional[date]:
        return corregir_anio_fecha(v) if v is not None else v


class FixturePartidoUpdate(BaseModel):
    """Campos editables de un partido programado."""
    fecha_programada: Optional[date] = None
    horario: Optional[time] = None
    ubicacion: Optional[str] = None
    numero_fecha: Optional[int] = None
    estado: Optional[EstadoPartido] = None

    @field_validator("fecha_programada", mode="after")
    @classmethod
    def validar_fecha(cls, v: Optional[date]) -> Optional[date]:
        return corregir_anio_fecha(v) if v is not None else v


class FixturePartidoResponse(BaseModel):
    id_fixture_partido: int
    id_torneo: int
    id_equipo_local: Optional[int] = None
    id_equipo_visitante: Optional[int] = None
    id_club_local: Optional[int] = None
    id_club_visitante: Optional[int] = None
    nombre_equipo_local: Optional[str] = None
    nombre_equipo_visitante: Optional[str] = None
    nombre_torneo: Optional[str] = None
    categoria: Optional[str] = None
    division: Optional[str] = None
    genero: Optional[str] = None
    fecha_programada: Optional[date]
    horario: Optional[time]
    ubicacion: Optional[str]
    numero_fecha: Optional[int]
    estado: EstadoPartido
    id_partido_real: Optional[int]
    goles_local: Optional[int] = None
    goles_visitante: Optional[int] = None
    id_arbitro1: Optional[int] = None
    id_arbitro2: Optional[int] = None
    nombre_arbitro1: Optional[str] = None
    nombre_arbitro2: Optional[str] = None
    nombre_equipo_descansa: Optional[str] = None
    rueda: Optional[str] = None
    # Entrega de puntos (walkover). `motivo_puntos` no nulo significa que este
    # partido se resolvió por puntos y que se puede deshacer.
    motivo_puntos: Optional[str] = None
    sin_puntos: bool = False
    placeholder_local: Optional[str] = None
    placeholder_visitante: Optional[str] = None
    id_fixture_playoff_ronda: Optional[int] = None
    nombre_ronda_playoff: Optional[str] = None
    es_tercer_puesto: bool = False
    # La ronda de playoff se juega ida y vuelta: sus partidos van de a pares
    # (ida, vuelta) por llave, ordenados por id.
    ida_y_vuelta_ronda: bool = False
    # Estructura del cuadro: orden de la ronda, posición de la llave y de qué
    # llave de la ronda origen sale cada lado (None = equipo fijo).
    orden_ronda_playoff: Optional[int] = None
    id_ronda_origen: Optional[int] = None
    numero_llave: Optional[int] = None
    es_vuelta: bool = False
    origen_local_llave: Optional[int] = None
    origen_visitante_llave: Optional[int] = None
    creado_en: datetime
    creado_por: Optional[str]

    model_config = ConfigDict(from_attributes=True)
