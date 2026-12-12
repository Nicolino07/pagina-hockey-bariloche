// api/media.api.ts — fotos de noticias
import api from "./axiosAdmin";
import type { Foto, UsoMedia } from "../types/noticia";

/** Tamaño máximo del original. Espeja MEDIA_MAX_SUBIDA_BYTES del backend. */
export const MAX_BYTES_FOTO = 20 * 1024 * 1024;

/** Hasta 4 fotos por noticia. Espeja MAX_FOTOS_POR_NOTICIA del backend. */
export const MAX_FOTOS_NOTICIA = 4;

// Subir 20 MB desde un celular con poca señal, más la espera en la cola del
// servidor, supera de lejos el timeout general de 10 s.
const TIMEOUT_SUBIDA_MS = 180_000;

/**
 * Sube una foto. El servidor la valida, la optimiza y devuelve sus versiones.
 * `onProgreso` recibe de 0 a 100 mientras se envía el archivo.
 */
export const subirFoto = async (archivo: File, onProgreso?: (porcentaje: number) => void): Promise<Foto> => {
  const datos = new FormData();
  datos.append("archivo", archivo);
  const res = await api.post("/media", datos, {
    timeout: TIMEOUT_SUBIDA_MS,
    onUploadProgress: (e) => {
      if (onProgreso && e.total) onProgreso(Math.round((e.loaded * 100) / e.total));
    },
  });
  return res.data;
};

/** Descarta una foto subida que todavía no se guardó en ninguna noticia. */
export const descartarFoto = async (idMedia: string): Promise<void> => {
  await api.delete(`/media/${idMedia}`);
};

/** Espacio usado por las fotos de esta página. */
export const obtenerUsoMedia = async (): Promise<UsoMedia> => {
  const res = await api.get("/media/uso");
  return res.data;
};
