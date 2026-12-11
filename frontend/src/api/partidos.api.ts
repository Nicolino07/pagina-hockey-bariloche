
import api from "./axiosAdmin"
import axiosPublic from "./axiosPublic";
import type { PartidoResumen } from "../types/partido";


/** IDs de los torneos que tienen al menos un partido cargado. */
export const obtenerTorneosConPartidos = async (): Promise<number[]> => {
  const response = await axiosPublic.get<number[]>(`/partidos/torneos-con-partidos`);
  return response.data;
};

/**
 * Últimos partidos, del más reciente al más viejo, en versión resumen
 * (equipos, marcador, penales, ronda). El detalle con planteles, goles y
 * tarjetas se pide aparte con `obtenerDetallePartido`.
 * @param opciones.torneoId - Opcional: TODOS los partidos de ese torneo (sin tope).
 * @param opciones.limit - Opcional, sin `torneoId`: cantidad máxima (hasta 200).
 */
export const obtenerPartidosRecientes = async (
  opciones: { torneoId?: number; limit?: number } = {}
): Promise<PartidoResumen[]> => {
  const response = await axiosPublic.get<PartidoResumen[]>(`/partidos/recientes`, {
    params: { torneo_id: opciones.torneoId, limit: opciones.limit },
    withCredentials: true,
  });
  return response.data;
};


/**
 * Crea la planilla completa del partido (Endpoint: POST /partidos/planilla)
 * Este objeto 'data' debe seguir la estructura PlanillaPartidoCreate de tu backend.
 */
export const crearPlanillaPartido = async (data: any) => {
  try {
    const response = await api.post(`/partidos/planilla`, data, {
      withCredentials: true,
      headers: {
        "Content-Type": "application/json",
      },
    });
    return response.data;
  } catch (error: any) {
    // Capturamos el error detallado de FastAPI si existe
    // Se re-lanza el error original: la UI necesita status y code para
    // distinguir una advertencia confirmable de un error real.
    console.error("Error en crearPlanillaPartido:", error);
    throw error;
  }
};

/**
 * Elimina un partido (solo si está en estado BORRADOR)
 */
export const eliminarPartido = async (id_partido: number) => {
  try {
    const response = await api.delete(`/partidos/${id_partido}`, {
      withCredentials: true,
    });
    return response.data;
  } catch (error: any) {
    console.error("Error en eliminarPartido:", error);
    throw error;
  }
};

/**
 * Obtiene los datos estructurados de un partido para edición
 * Incluye participantes, goles y tarjetas separados
 */
export const getPartidoParaEditar = async (id_partido: number) => {
  try {
    const response = await api.get(`/partidos/planilla/${id_partido}/editar`, {
      withCredentials: true,
    });
    return response.data;
  } catch (error: any) {
    console.error("Error en getPartidoParaEditar:", error);
    throw error;
  }
};

/**
 * Actualiza la planilla completa de un partido existente
 * Borra y recrea participantes, goles y tarjetas
 */
export const actualizarPlanillaPartido = async (id_partido: number, data: any) => {
  try {
    const response = await api.put(`/partidos/planilla/${id_partido}`, data, {
      withCredentials: true,
      headers: {
        "Content-Type": "application/json",
      },
    });
    return response.data;
  } catch (error: any) {
    console.error("Error en actualizarPlanillaPartido:", error);
    throw error;
  }
};

/**
 * Obtiene el detalle completo de un partido por su ID
 */
export const obtenerDetallePartido = async (partidoId: number) => {
  try {
    const response = await axiosPublic.get(`/partidos/${partidoId}`, {
      withCredentials: true,
    });
    return response.data;
  } catch (error) {
    console.error("Error al obtener detalle del partido:", error);
    throw error;
  }
};


/**
 * Trae los partidos del equipo usando la vista vw_partidos_detallados
 */
export const getPartidosByEquipo = async (equipoNombre: string) => {
  // Nota: Si tu backend permite filtrar la vista por query params
  const response = await axiosPublic.get(`/partidos/detallados?equipo=${equipoNombre}`);
  return response.data; 
  // Si el backend no filtra, tendrías que hacer el .filter() en el frontend
};

/**
 * Trae el historial de partidos de un equipo por su id
 */
export const getHistorialPorEquipo = async (id_equipo: number, limit = 10) => {
  const response = await axiosPublic.get(`/partidos/equipos/${id_equipo}`, {
    params: { limit },
  });
  return response.data;
};

/**
 * Otorga puntos a un partido mediante goles por defecto
 * (descalificación, no presentación, abandono, etc.)
 */
/**
 * Otorga puntos por defecto (walkover). El motivo es obligatorio y se publica en
 * el detalle del partido; la descripción es interna y no se muestra.
 *
 * Ojo: la operación **anula los goles que el partido tuviera cargados**, para
 * que el marcador no quede con doble carga.
 */
export const otorgarPuntosPartido = async (
  id_fixture_partido: number,
  golesLocal: number,
  golesVisitante: number,
  motivo: string,
  descripcion?: string,
  sinPuntos = false,
) => {
  try {
    const response = await api.post(`/partidos/fixture/${id_fixture_partido}/otorgar-puntos`, {
      goles_local: golesLocal,
      goles_visitante: golesVisitante,
      motivo,
      descripcion: descripcion?.trim() || null,
      sin_puntos: sinPuntos,
    }, {
      withCredentials: true,
      headers: {
        "Content-Type": "application/json",
      },
    });
    return response.data;
  } catch (error: any) {
    console.error("Error en otorgarPuntosPartido:", error);
    throw error;
  }
};
/**
 * Deshace una entrega de puntos hecha por error: limpia los goles por defecto y
 * el motivo, devuelve el partido a PENDIENTE y recalcula la tabla de posiciones.
 *
 * Los goles que la entrega había anulado NO se recuperan.
 */
export const deshacerPuntosPartido = async (id_partido: number) => {
  const response = await api.delete(`/partidos/fixture/${id_partido}/otorgar-puntos`, {
    withCredentials: true,
  });
  return response.data as {
    id_partido: number;
    id_torneo: number;
    estado_partido: string;
    advertencias: string[];
  };
};
