/**
 * Publicaciones de Instagram en las noticias.
 *
 * Instagram no muestra nada a quien no está logueado, así que el servidor no
 * puede leer la foto de un post para la vista previa. Lo que sí permite es
 * insertar el post público en otra página: se ve como en Instagram (foto,
 * carrusel o video reproducible). Las noticias que comparten un post se abren
 * en el sitio con el post insertado, en vez de saltar a Instagram.
 */

// instagram.com/p/<código>, /reel/<código>, /reels/<código>, /tv/<código>,
// también con el usuario adelante (instagram.com/<usuario>/p/<código>).
const PATRON = /^https?:\/\/(?:www\.)?instagram\.com\/(?:[A-Za-z0-9_.]+\/)?(p|reels?|tv)\/([A-Za-z0-9_-]+)/i;

/**
 * Si la URL es de una publicación de Instagram, devuelve su enlace canónico
 * (sin parámetros de seguimiento); si no, null.
 */
export function permalinkInstagram(url?: string | null): string | null {
  if (!url) return null;
  const coincidencia = PATRON.exec(url.trim());
  if (!coincidencia) return null;
  const tipo = coincidencia[1].toLowerCase() === "reels" ? "reel" : coincidencia[1].toLowerCase();
  return `https://www.instagram.com/${tipo}/${coincidencia[2]}/`;
}
