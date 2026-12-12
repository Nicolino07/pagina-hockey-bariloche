/**
 * Devuelve la URL solo si es un enlace http(s) absoluto; si no, null.
 *
 * Para enlaces que vienen de datos cargados por usuarios (p. ej. `url_externa`
 * de una noticia) antes de navegar a ellos o ponerlos en un `href`: un
 * `javascript:` o `data:` se ejecutaría en el navegador de quien lo abre, con su
 * sesión. El backend ya lo valida al guardar; esto cubre datos viejos.
 */
export function urlHttpSegura(url: string | null | undefined): string | null {
  if (!url) return null
  try {
    const parsed = new URL(url.trim())
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? parsed.href : null
  } catch {
    return null
  }
}

/** El sitio de un enlace, para mostrarlo ("ole.com.ar"); null si no es http(s). */
export function dominioDe(url: string | null | undefined): string | null {
  const segura = urlHttpSegura(url)
  if (!segura) return null
  return new URL(segura).hostname.replace(/^www\./, '')
}

/**
 * Abre un enlace externo en una pestaña nueva, sin darle acceso a esta página
 * (noopener). Nunca se navega fuera del sitio en la misma pestaña.
 */
export function abrirEnPestanaNueva(url: string | null | undefined): void {
  const segura = urlHttpSegura(url)
  if (segura) window.open(segura, '_blank', 'noopener,noreferrer')
}
