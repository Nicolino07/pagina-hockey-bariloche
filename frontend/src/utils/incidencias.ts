/**
 * Incidencia de un partido (gol o tarjeta) tal como llega de
 * `vw_partidos_detallados` en `lista_goles_*` / `lista_tarjetas_*`.
 */
export interface Incidencia {
  jugador: string;
  minuto: string;
  cuarto: string;
  esAutogol: boolean;
  tipoTarjeta?: "VERDE" | "AMARILLA" | "ROJA";
}

/**
 * Parsea un string de incidencias concatenadas (goles/tarjetas) proveniente de la DB
 * y lo convierte en un array de objetos estructurados.
 *
 * Antes vivía en el hook `usePartidos`, que además descargaba `/partidos/recientes`
 * entero cada vez que se abría el modal de detalle solo para exponer esta función.
 * @param str - String con incidencias separadas por "; " y campos por "|".
 * @returns Array de objetos con jugador, minuto, cuarto, esAutogol y tipoTarjeta.
 */
export const parseIncidencias = (str: string | null | undefined): Incidencia[] => {
  if (!str) return [];

  return str.split("; ").map((item) => {
    const [apellido, nombre, minuto, cuarto, extra] = item.split("|");

    return {
      jugador: `${apellido}, ${nombre}`,
      minuto,
      cuarto,
      esAutogol: extra === "true",
      tipoTarjeta:
        extra === "VERDE" || extra === "AMARILLA" || extra === "ROJA"
          ? extra
          : undefined,
    };
  });
};
