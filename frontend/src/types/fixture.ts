export type EstadoPartido = "BORRADOR" | "PENDIENTE" | "TERMINADO" | "SUSPENDIDO" | "ANULADO" | "REPROGRAMADO"
export type TipoFixture = "simple" | "ida_y_vuelta" | "ida_y_vuelta_aleatorio"
export type TipoFormatoPlayoff = "ida" | "ida_y_vuelta"
export type TipoAsignacion = "automatico" | "manual"
export type TipoRondaInicial = "dieciseisavos" | "octavos" | "cuartos" | "semifinal" | "final"

export interface DueloManual {
  id_equipo_local: number
  id_equipo_visitante: number
}

export interface PlayoffRonda {
  id_fixture_playoff_ronda: number
  id_torneo: number
  nombre: string
  orden: number
  ida_y_vuelta: boolean
  es_tercer_puesto?: boolean
  /** De qué ronda salen los equipos de esta (null = equipos fijos). */
  id_ronda_origen?: number | null
  /** Se llena con los perdedores de la ronda origen (3er puesto). */
  toma_perdedor?: boolean
}

/** Un lado de un cruce: sale de una llave de la ronda origen, o es un equipo fijo. */
export interface LadoCruce {
  origen_llave?: number | null
  id_equipo?: number | null
}

/** Cambio de quién juega un cruce. Los lados se refieren al partido de ida. */
export interface CruceUpdate {
  local?: LadoCruce
  visitante?: LadoCruce
}

/** Qué cambió en el cuadro después de una operación, en lenguaje llano. */
export interface InformeCuadro {
  cambios: string[]
}

export interface PlayoffPartidoPreview {
  local?: string | null
  visitante?: string | null
  placeholder_local?: string | null
  placeholder_visitante?: string | null
  bye?: string
}

export interface PlayoffRondaPreview {
  nombre: string
  orden: number
  ida_y_vuelta: boolean
  es_tercer_puesto?: boolean
  partidos: PlayoffPartidoPreview[]
}

export interface PlayoffPreviewResponse {
  total_rondas: number
  total_partidos: number
  formato: TipoFormatoPlayoff
  rondas: PlayoffRondaPreview[]
}

export interface FixturePartidoPreview {
  numero_fecha: number
  rueda: string
  id_equipo_local: number
  id_equipo_visitante: number
  nombre_equipo_local: string
  nombre_equipo_visitante: string
}

export interface FixtureDescansoPreview {
  numero_fecha: number
  rueda: string
  id_equipo: number
  nombre_equipo: string
}

export interface FixturePreviewResponse {
  total_fechas: number
  total_partidos: number
  tipo: TipoFixture
  partidos: FixturePartidoPreview[]
  descansos: FixtureDescansoPreview[]
}

export interface FixturePartido {
  id_fixture_partido: number
  id_torneo: number
  id_equipo_local: number
  id_equipo_visitante: number
  id_club_local: number | null
  id_club_visitante: number | null
  nombre_equipo_local: string | null
  nombre_equipo_visitante: string | null
  nombre_torneo: string | null
  categoria: string | null
  division: string | null
  genero: string | null
  fecha_programada: string | null
  horario: string | null
  ubicacion: string | null
  numero_fecha: number | null
  estado: EstadoPartido
  id_partido_real: number | null
  goles_local: number | null
  goles_visitante: number | null
  id_arbitro1: number | null
  id_arbitro2: number | null
  nombre_arbitro1: string | null
  nombre_arbitro2: string | null
  nombre_equipo_descansa: string | null
  rueda: string | null
  /** Motivo del walkover. No nulo = el partido se resolvió por entrega de puntos. */
  motivo_puntos: string | null
  sin_puntos: boolean
  placeholder_local: string | null
  placeholder_visitante: string | null
  id_fixture_playoff_ronda: number | null
  nombre_ronda_playoff: string | null
  es_tercer_puesto?: boolean
  /** La ronda de playoff es ida y vuelta: los partidos van de a pares (ida, vuelta) por llave. */
  ida_y_vuelta_ronda?: boolean
  /** Estructura del cuadro: orden de la ronda, llave y de qué llave de la ronda origen sale cada lado. */
  orden_ronda_playoff?: number | null
  id_ronda_origen?: number | null
  numero_llave?: number | null
  es_vuelta?: boolean
  origen_local_llave?: number | null
  origen_visitante_llave?: number | null
  creado_en: string
  creado_por: string | null
}

export interface FixturePartidoCreate {
  id_torneo: number
  id_equipo_local: number
  id_equipo_visitante: number
  fecha_programada?: string | null
  horario?: string | null
  ubicacion?: string | null
  numero_fecha?: number | null
  id_fixture_playoff_ronda?: number | null
  estado?: EstadoPartido | null
}

export interface FixturePartidoUpdate {
  fecha_programada?: string | null
  horario?: string | null
  ubicacion?: string | null
  numero_fecha?: number | null
  estado?: EstadoPartido | null
}
