/**
 * Partido tal como lo devuelve `GET /partidos/recientes` (`vw_partidos_resumen`).
 *
 * Sin planteles, goles ni tarjetas: el detalle se pide con
 * `obtenerDetallePartido(id)` al abrir el partido. El marcador es el mismo que
 * muestra el detalle (en Sub 12, los cuartos ganados).
 */
export interface PartidoResumen {
  id_partido: number;
  id_torneo: number;
  estado_partido: string | null;
  nombre_torneo: string | null;
  categoria_torneo: string | null;
  genero_torneo: string | null;
  division_torneo: string | null;
  /** "YYYY-MM-DD". Puede faltar en partidos cargados sin fecha. */
  fecha: string | null;
  horario: string | null;
  numero_fecha: number | null;

  id_equipo_local: number | null;
  id_equipo_visitante: number | null;
  equipo_local_nombre: string | null;
  equipo_visitante_nombre: string | null;
  id_club_local: number | null;
  id_club_visitante: number | null;

  goles_local: number;
  goles_visitante: number;
  /** Definición por penales, siempre aparte del marcador. */
  penales_local: number;
  penales_visitante: number;
  hubo_definicion_por_penales: boolean;

  /** Motivo de la entrega de puntos (walkover), o null si se jugó. */
  motivo_puntos: string | null;
  sin_puntos: boolean;

  /** Ronda de playoff (null en fase regular). */
  id_fixture_playoff_ronda: number | null;
  nombre_ronda_playoff: string | null;
}
