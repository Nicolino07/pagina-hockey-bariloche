// src/hooks/useNoticiasPaginadas.ts
import { useCallback, useEffect, useRef, useState } from "react"
import { obtenerNoticias } from "../api/noticias.api"
import type { Noticia } from "../types/noticia"

/** Agrega las nuevas al final, sin repetir las que ya están. */
function agregarSinRepetir(actuales: Noticia[], nuevas: Noticia[]): Noticia[] {
  const vistas = new Set(actuales.map((n) => n.id_noticia))
  return [...actuales, ...nuevas.filter((n) => !vistas.has(n.id_noticia))]
}

/**
 * Listado de noticias de a tandas, en el orden del backend (la fijada primero,
 * después de la más nueva a la más vieja): carga la primera al montar y
 * `cargarMas` trae la siguiente mientras `hayMas`.
 *
 * El `offset` es la cantidad ya cargada. Si se publica una noticia mientras
 * tanto, la siguiente tanda repite una: se descarta. El panel usa
 * `setNoticias` para reflejar un alta, edición o borrado sin volver a pedir
 * todo, y `recargar` cuando cambia el orden (fijar o desfijar).
 * @param porPagina Cuántas se piden por tanda (máximo 50).
 */
export function useNoticiasPaginadas(porPagina: number) {
  const [noticias, setNoticias] = useState<Noticia[]>([])
  const [hayMas, setHayMas] = useState(false)
  const [cargando, setCargando] = useState(true)
  const [cargandoMas, setCargandoMas] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Cada recarga invalida las respuestas que todavía no llegaron.
  const version = useRef(0)
  // Evita dos pedidos de la misma tanda por un doble clic.
  const pidiendo = useRef(false)

  const recargar = useCallback(async () => {
    const esta = ++version.current
    setCargando(true)
    setError(null)
    try {
      const pagina = await obtenerNoticias(porPagina)
      if (esta !== version.current) return
      setNoticias(pagina.items)
      setHayMas(pagina.hay_mas)
    } catch {
      if (esta === version.current) setError("No se pudieron cargar las noticias.")
    } finally {
      if (esta === version.current) setCargando(false)
    }
  }, [porPagina])

  useEffect(() => {
    recargar()
  }, [recargar])

  const cargarMas = useCallback(async () => {
    if (pidiendo.current) return
    pidiendo.current = true
    const esta = version.current
    setCargandoMas(true)
    setError(null)
    try {
      const pagina = await obtenerNoticias(porPagina, noticias.length)
      if (esta !== version.current) return
      setNoticias((prev) => agregarSinRepetir(prev, pagina.items))
      setHayMas(pagina.hay_mas)
    } catch {
      if (esta === version.current) setError("No se pudieron cargar más noticias. Probá de nuevo.")
    } finally {
      pidiendo.current = false
      setCargandoMas(false)
    }
  }, [porPagina, noticias.length])

  return { noticias, setNoticias, hayMas, cargando, cargandoMas, error, cargarMas, recargar }
}
