import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { obtenerPartidosRecientes, obtenerDetallePartido, obtenerTorneosConPartidos } from "../../../api/partidos.api"
import { listarTorneosPublico } from "../../../api/torneos.api"
import { listarFixturePorTorneo } from "../../../api/fixture.api"
import PartidoDetalleModal from "../../../components/partidos/PartidoDetalleModal"
import BracketPlayoff from "../../../pages/public/posiciones/BracketPlayoff"
import type { Torneo } from "../../../types/torneo"
import type { FixturePartido } from "../../../types/fixture"
import type { PartidoResumen } from "../../../types/partido"
import styles from "./ResultadosPage.module.css"
import { useSeo } from "../../../hooks/useSeo"

const ORDEN_CATEGORIA: Record<string, number> = {
  MAYORES: 0, SUB_19: 1, SUB_16: 2, SUB_14: 3, SUB_12: 4,
}
const CATEGORIA_LABEL: Record<string, string> = {
  MAYORES: "Mayores", SUB_19: "Sub 19", SUB_16: "Sub 16", SUB_14: "Sub 14", SUB_12: "Sub 12",
}
const GENERO_ICON: Record<string, string> = {
  MASCULINO: "♂", FEMENINO: "♀", MIXTO: "⚥",
}

const DIAS = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
const MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]

function labelDia(fechaStr: string): string {
  const [year, month, day] = fechaStr.split("-").map(Number)
  const date = new Date(year, month - 1, day)
  return `${DIAS[date.getDay()]} ${day} de ${MESES[month - 1]}`
}

export default function ResultadosPage() {
  useSeo({
    title: "Resultados",
    description:
      "Resultados de todos los partidos de hockey sobre pista en Bariloche: marcadores, goleadores y tarjetas fecha por fecha.",
  })

  const navigate = useNavigate()
  const [torneos, setTorneos] = useState<Torneo[]>([])
  const [partidos, setPartidos] = useState<PartidoResumen[]>([])
  const [idsConPartidos, setIdsConPartidos] = useState<number[]>([])
  const [loading, setLoading] = useState(true)
  const [loadingPartidos, setLoadingPartidos] = useState(false)
  const [torneoSeleccionado, setTorneoSeleccionado] = useState<number | null>(null)
  const [selectorAbierto, setSelectorAbierto] = useState(false)
  const [selectedPartido, setSelectedPartido] = useState<any>(null)
  const [loadingDetalle, setLoadingDetalle] = useState(false)
  const [filtroEquipo, setFiltroEquipo] = useState("")
  const [filtroFecha, setFiltroFecha] = useState("")
  const [verHistoricos, setVerHistoricos] = useState(false)
  // Fase final abierta como pestaña dentro del torneo elegido. null = la liga.
  const [subTabPlayoff, setSubTabPlayoff] = useState<number | null>(null)
  const [partidosPlayoff, setPartidosPlayoff] = useState<FixturePartido[]>([])

  const porCategoria = (a: Torneo, b: Torneo) => {
    const catDiff = (ORDEN_CATEGORIA[a.categoria] ?? 99) - (ORDEN_CATEGORIA[b.categoria] ?? 99)
    if (catDiff !== 0) return catDiff
    return (a.division ?? "").localeCompare(b.division ?? "")
  }

  // Activos y finalizados juntos: el playoff de una liga en curso puede estar
  // ya terminado, y aun así es una pestaña de esa liga.
  useEffect(() => {
    Promise.all([listarTorneosPublico(false), obtenerTorneosConPartidos()])
      .then(([t, ids]) => {
        setTorneos([...t].sort(porCategoria))
        setIdsConPartidos(ids)
      })
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  // Los partidos se piden por torneo: el listado global viene recortado a los
  // más recientes y dejaba torneos viejos (o fechas sueltas) afuera.
  useEffect(() => {
    if (torneoSeleccionado === null) return
    let cancelado = false
    setPartidos([])
    setLoadingPartidos(true)
    obtenerPartidosRecientes({ torneoId: torneoSeleccionado })
      .then(p => { if (!cancelado) setPartidos(p) })
      .catch(console.error)
      .finally(() => { if (!cancelado) setLoadingPartidos(false) })
    return () => { cancelado = true }
  }, [torneoSeleccionado])

  const handleVerDetalle = async (partido: any) => {
    setLoadingDetalle(true)
    try {
      const detalle = await obtenerDetallePartido(partido.id_partido)
      setSelectedPartido(detalle)
    } catch (e) {
      console.error(e)
    } finally {
      setLoadingDetalle(false)
    }
  }

  // Los playoffs no se listan sueltos: se abren como pestaña dentro del torneo
  // que los originó. Uno sin torneo base sí aparece — no hay otro lado desde
  // donde llegar a él.
  const enSelector = torneos.filter(t => !t.torneo_base_id)
  const torneosEnSelector = enSelector.filter(t => t.activo)
  const torneosHistoricosFiltrados = enSelector.filter(t => !t.activo)

  const torneoActual = enSelector.find(t => t.id_torneo === torneoSeleccionado)

  /** Fases finales colgadas del torneo elegido, en orden cronológico. */
  const playoffsDelBase = torneoActual
    ? torneos
        .filter(t => t.torneo_base_id === torneoActual.id_torneo)
        .sort((a, b) => (a.fecha_inicio ?? "").localeCompare(b.fecha_inicio ?? ""))
    : []

  const playoffAbierto = playoffsDelBase.find(t => t.id_torneo === subTabPlayoff)

  useEffect(() => {
    if (!playoffAbierto) return
    setPartidosPlayoff([])
    listarFixturePorTorneo(playoffAbierto.id_torneo)
      .then(setPartidosPlayoff)
      .catch(() => setPartidosPlayoff([]))
  }, [playoffAbierto?.id_torneo])

  // Partidos del torneo seleccionado con filtros aplicados
  const partidosFiltrados = partidos
    .filter(p => p.id_torneo === torneoSeleccionado)
    .filter(p => {
      if (!filtroEquipo) return true
      const eq = filtroEquipo.toLowerCase()
      return p.equipo_local_nombre?.toLowerCase().includes(eq) ||
             p.equipo_visitante_nombre?.toLowerCase().includes(eq)
    })
    .filter(p => !filtroFecha || p.fecha?.slice(0, 10) === filtroFecha)
    // Hay partidos sin fecha (p. ej. walkovers cargados sin programar): van al
    // final en vez de romper el orden.
    .sort((a, b) => {
      if (!a.fecha && !b.fecha) return 0
      if (!a.fecha) return 1
      if (!b.fecha) return -1
      return b.fecha.localeCompare(a.fecha)
    })

  // Fechas disponibles para el selector (del torneo, sin filtro equipo)
  const fechasDisponibles = Array.from(new Set(
    partidos
      .filter(p => p.id_torneo === torneoSeleccionado)
      .map(p => p.fecha?.slice(0, 10))
      .filter(Boolean)
  )).sort((a, b) => b.localeCompare(a))

  const porFecha = (() => {
    const mapa = new Map<string, any[]>()
    for (const p of partidosFiltrados) {
      const f = p.fecha?.slice(0, 10) ?? "sin-fecha"
      if (!mapa.has(f)) mapa.set(f, [])
      mapa.get(f)!.push(p)
    }
    return Array.from(mapa.entries()).map(([fecha, ps]) => ({
      fecha,
      label: fecha === "sin-fecha" ? "Sin fecha" : labelDia(fecha),
      partidos: ps,
    }))
  })()

  // Torneos que tienen partidos cargados
  const torneosConPartidos = new Set(idsConPartidos)

  return (
    <div className={styles.container}>
      <button className={styles.backBtn} onClick={() => window.history.length > 1 ? navigate(-1) : navigate("/")}>← Volver</button>

      <header className={styles.header}>
        <h1 className={styles.title}>Resultados</h1>
        <p className={styles.subtitle}>Historial de encuentros jugados por torneo</p>
      </header>

      {loading ? (
        <p className={styles.loader}>Cargando...</p>
      ) : (
        <div className={styles.layout}>

          {/* ── Sidebar selector ── */}
          <aside className={styles.colSelector}>
            <button
              className={styles.selectorMobileToggle}
              onClick={() => setSelectorAbierto(v => !v)}
            >
              <span>🏆 {torneoActual
                ? `${torneoActual.nombre} · ${CATEGORIA_LABEL[torneoActual.categoria] ?? torneoActual.categoria}`
                : "Seleccionar torneo"}
              </span>
              <span>{selectorAbierto ? "∧" : "∨"}</span>
            </button>

            <div className={`${styles.torneosTabla} ${selectorAbierto ? styles.torneosTablaAbierta : ""}`}>
              <div className={styles.torneosTablaHeader}>
                <span>🏆</span>
                <span>TORNEOS</span>
              </div>
              {torneosEnSelector.filter(t => torneosConPartidos.has(t.id_torneo)).map(t => {
                const activo = torneoSeleccionado === t.id_torneo
                return (
                  <button
                    key={t.id_torneo}
                    className={`${styles.torneoFila} ${activo ? styles.torneoFilaActiva : ""}`}
                    onClick={() => { setTorneoSeleccionado(t.id_torneo); setSubTabPlayoff(null); setSelectorAbierto(false); setFiltroEquipo(""); setFiltroFecha("") }}
                  >
                    <div className={styles.torneoFilaInfo}>
                      <span className={styles.torneoFilaNombre}>{t.nombre}</span>
                      <div className={styles.torneoFilaBadges}>
                        <span className={styles.torneoFilaBadge}>
                          {CATEGORIA_LABEL[t.categoria] ?? t.categoria}
                        </span>
                        <span className={styles.torneoFilaBadge}>
                          {GENERO_ICON[t.genero]} {t.genero === "MASCULINO" ? "Masc." : t.genero === "FEMENINO" ? "Fem." : "Mixto"}
                        </span>
                        {t.division && <span className={styles.torneoFilaBadge}>{t.division}</span>}
                      </div>
                    </div>
                    {activo && <span className={styles.torneoFilaCheck}>✓</span>}
                  </button>
                )
              })}
              {torneosEnSelector.filter(t => torneosConPartidos.has(t.id_torneo)).length === 0 && (
                <p className={styles.infoSmall}>Sin partidos registrados</p>
              )}

              {/* Históricos */}
              {verHistoricos && torneosHistoricosFiltrados.length > 0 && (
                <>
                  <div className={styles.historicosHeader}>Históricos</div>
                  {torneosHistoricosFiltrados.map(t => {
                    const activo = torneoSeleccionado === t.id_torneo
                    return (
                      <button
                        key={t.id_torneo}
                        className={`${styles.torneoFila} ${activo ? styles.torneoFilaActiva : ""}`}
                        onClick={() => { setTorneoSeleccionado(t.id_torneo); setSubTabPlayoff(null); setSelectorAbierto(false); setFiltroEquipo(""); setFiltroFecha("") }}
                      >
                        <div className={styles.torneoFilaInfo}>
                          <span className={styles.torneoFilaNombre}>{t.nombre}</span>
                          <div className={styles.torneoFilaBadges}>
                            <span className={styles.torneoFilaBadge}>{CATEGORIA_LABEL[t.categoria] ?? t.categoria}</span>
                            <span className={styles.torneoFilaBadge}>{GENERO_ICON[t.genero]} {t.genero === "MASCULINO" ? "Masc." : t.genero === "FEMENINO" ? "Fem." : "Mixto"}</span>
                            {t.division && <span className={styles.torneoFilaBadge}>{t.division}</span>}
                          </div>
                        </div>
                        {activo && <span className={styles.torneoFilaCheck}>✓</span>}
                      </button>
                    )
                  })}
                </>
              )}

              {/* Botón ver históricos */}
              {!verHistoricos && (
                <button
                  className={styles.historicosBtn}
                  onClick={() => setVerHistoricos(true)}
                >
                  Ver torneos históricos
                </button>
              )}
            </div>
          </aside>

          {/* ── Contenido ── */}
          <div className={styles.colContenido}>
            {!torneoSeleccionado ? (
              <div className={styles.placeholder}>Seleccioná un torneo para ver los resultados</div>
            ) : loadingPartidos ? (
              <div className={styles.placeholder}>Cargando partidos...</div>
            ) : partidosFiltrados.length === 0 ? (
              <div className={styles.placeholder}>Sin partidos registrados para este torneo</div>
            ) : (
              <>
                <div className={styles.sectionTitle}>
                  {torneoActual?.nombre}
                  <span className={styles.sectionTitleMeta}>
                    {CATEGORIA_LABEL[torneoActual?.categoria ?? ""] ?? torneoActual?.categoria}
                    {torneoActual?.division ? ` ${torneoActual.division}` : ""}
                    {" · "}
                    {torneoActual?.genero === "MASCULINO" ? "Masculino" : torneoActual?.genero === "FEMENINO" ? "Femenino" : "Mixto"}
                  </span>
                </div>

                {/* Pestañas inline: la liga y sus fases finales. Un playoff no
                    es un torneo aparte en la navegación, es una pestaña de la
                    liga que lo originó. */}
                {playoffsDelBase.length > 0 && (
                  <div className={styles.viewTabsContainer}>
                    <div className={styles.viewTabs}>
                      <button
                        onClick={() => setSubTabPlayoff(null)}
                        className={`${styles.viewTabBtn} ${subTabPlayoff === null ? styles.active : ""}`}
                      >
                        Liga
                      </button>
                      {playoffsDelBase.map(pl => (
                        <button
                          key={pl.id_torneo}
                          onClick={() => setSubTabPlayoff(pl.id_torneo)}
                          className={`${styles.viewTabBtn} ${subTabPlayoff === pl.id_torneo ? styles.active : ""}`}
                        >
                          {pl.tipo === "COPA" ? "🏆" : "🥇"} {pl.nombre}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {playoffAbierto && partidosPlayoff.length > 0 ? (
                  // Vista del bracket de playoff
                  <div style={{ padding: "20px" }}>
                    <BracketPlayoff
                      partidos={partidosPlayoff}
                      onPartidoClick={(partido) => {
                        if (partido.id_partido_real) {
                          handleVerDetalle({ id_partido: partido.id_partido_real })
                        }
                      }}
                    />
                  </div>
                ) : playoffAbierto ? (
                  <div className={styles.placeholder}>Cargando playoff...</div>
                ) : (
                  <>
                    <div className={styles.filtrosRow}>
                  <input
                    className={styles.filtroInput}
                    placeholder="Buscar equipo..."
                    value={filtroEquipo}
                    onChange={e => setFiltroEquipo(e.target.value)}
                  />
                  <select
                    className={styles.filtroSelect}
                    value={filtroFecha}
                    onChange={e => setFiltroFecha(e.target.value)}
                  >
                    <option value="">Todas las fechas</option>
                    {fechasDisponibles.map(f => (
                      <option key={f} value={f}>
                        {labelDia(f)}
                      </option>
                    ))}
                  </select>
                </div>

                {partidosFiltrados.length === 0 ? (
                  <div className={styles.placeholder}>Sin partidos para los filtros aplicados</div>
                ) : porFecha.map(grupo => (
                  <div key={grupo.fecha} className={styles.grupoFecha}>
                    <div className={styles.grupoFechaHeader}>{grupo.label}</div>
                    <div className={styles.grupoPartidos}>
                      {grupo.partidos.map(p => (
                        <button
                          key={p.id_partido}
                          className={styles.partidoCard}
                          onClick={() => handleVerDetalle(p)}
                        >
                          <div className={styles.partidoEncuentro}>
                            <span className={styles.equipoNombre}>{p.equipo_local_nombre}</span>
                            <span className={styles.marcador}>
                              {p.goles_local} - {p.goles_visitante}
                              {/* La tanda va AL LADO del marcador, nunca sumada. */}
                              {p.hubo_definicion_por_penales && (
                                <small className={styles.marcadorPenales}>
                                  ({p.penales_local}-{p.penales_visitante} pen.)
                                </small>
                              )}
                              {/* Walkover: avisa que el resultado no se jugó. */}
                              {p.motivo_puntos && (
                                <small className={styles.marcadorWalkover}>
                                  {p.motivo_puntos.startsWith("DESCALIFICADO") ? "desc." : "no present."}
                                </small>
                              )}
                            </span>
                            <span className={`${styles.equipoNombre} ${styles.equipoVisitante}`}>{p.equipo_visitante_nombre}</span>
                          </div>
                          {p.numero_fecha ? (
                            <span className={styles.fechaTag}>Fecha {p.numero_fecha}</span>
                          ) : null}
                        </button>
                      ))}
                    </div>
                  </div>
                    ))
                    }
                  </>
                )}
              </>
            )}
          </div>

        </div>
      )}

      {/* ── Modal detalle ── */}
      {selectedPartido && (
        <PartidoDetalleModal partido={selectedPartido} onClose={() => setSelectedPartido(null)} />
      )}

      {loadingDetalle && <div className={styles.loadingOverlay}>Cargando detalle...</div>}
    </div>
  )
}
