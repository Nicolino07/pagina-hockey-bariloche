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
  /** Tarjeta de 2 columnas en el listado público. */
  destacada?: boolean;
  /** true la fija (y desfija la que estuviera fijada); false la desfija; sin enviar, no cambia. */
  fijada?: boolean;
  /** Último día que queda fijada ("AAAA-MM-DD"); null = sin vencimiento. */
  fijada_hasta?: string | null;
};

// --- FUNCIONES PÚBLICAS (Usan axiosPublic) ---

/** Una página del listado de noticias. */
export type NoticiasPagina = {
  /** La fijada primero; después, de la más nueva a la más vieja. */
  items: Noticia[];
  /** Si quedan noticias más viejas para pedir. */
  hay_mas: boolean;
};

/**
 * Una página de noticias: primero la fijada (si hay), después de la más nueva
 * a la más vieja. Pública: la usan el
 * home (solo las que muestra), el listado y el panel (de a tandas con `offset`).
 */
export const obtenerNoticias = async (limit: number, offset: number = 0): Promise<NoticiasPagina> => {
  const res = await axiosPublic.get(`/noticias/`, { params: { limit, offset } }); // ✅ Barra final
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
