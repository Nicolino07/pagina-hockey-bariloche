// api/noticias.api.ts
import api from "./axiosAdmin"
import axiosPublic from "./axiosPublic";
import type { Foto, Noticia } from "../types/noticia";

/** Lo que se manda al crear o editar una noticia. */
export type NoticiaEntrada = {
  titulo: string;
  texto: string;
  epigrafe?: string | null;
  url_externa?: string | null;
  creado_por?: string | null;
  /** Ids de las fotos subidas, en orden: la primera es la principal. */
  fotos?: string[];
};

// --- FUNCIONES PÚBLICAS (Usan axiosPublic) ---

export const obtenerNoticiasRecientes = async (limit: number = 5): Promise<Noticia[]> => {
  // Usamos axiosPublic porque cualquier usuario debe ver el home/lista
  const res = await axiosPublic.get(`/noticias/`, { params: { limit } }); // ✅ Barra final
  return res.data;
};

export const obtenerNoticiaPorId = async (id: string | number): Promise<Noticia> => {
  // Sin barra final: la ruta del backend es /noticias/{id}. Con barra, FastAPI
  // contesta un 307 a una URL absoluta armada con el header Host, que detrás del
  // proxy puede perder el puerto.
  const response = await axiosPublic.get(`/noticias/${id}`);
  return response.data;
};


// --- FUNCIONES PRIVADAS (Usan axiosAdmin / Requieren Token) ---

export const crearNoticia = async (noticia: NoticiaEntrada): Promise<Noticia> => {
  const res = await api.post(`/noticias/`, noticia); // ✅ Barra final
  return res.data;
};

export const eliminarNoticia = async (id_noticia: number) => {
  const res = await api.delete(`/noticias/${id_noticia}`);
  return res.data;
};

export const actualizarNoticia = async (id_noticia: number, datos: Partial<NoticiaEntrada>): Promise<Noticia> => {
  const res = await api.put(`/noticias/${id_noticia}`, datos);
  return res.data;
};

// Leer la nota y descargar su foto puede tardar bastante más que el timeout general.
const TIMEOUT_PREVIEW_MS = 90_000;

/**
 * Lee una nota de otro sitio. Si trae foto, el servidor ya la descargó y la
 * devuelve como foto subida; si no, `aviso_foto` dice por qué.
 */
export const previewUrlExterna = async (url: string) => {
  const res = await api.post(`/noticias/preview-url`, { url }, { timeout: TIMEOUT_PREVIEW_MS });
  return res.data as {
    titulo?: string | null;
    descripcion?: string | null;
    foto?: Foto | null;
    aviso_foto?: string | null;
  };
};
