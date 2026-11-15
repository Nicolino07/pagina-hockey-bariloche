import { useState, useEffect } from "react"
import { useSearchParams, useNavigate } from "react-router-dom"
import { listarTorneos } from "../../../api/torneos.api"
import { obtenerGoleadoresTorneo } from "../../../api/vistas/goleadores.api"
import { obtenerTarjetasAcumuladas } from "../../../api/vistas/tarjetas.api"
import { obtenerVallaMenosVencida } from "../../../api/vistas/valla.api"

import type { Torneo } from "../../../types/torneo"
import type { GoleadorTorneo, TarjetaAcumulada, VallaMenosVencida } from "../../../types/vistas"

import styles from "./RankingPage.module.css"
import { useSeo } from "../../../hooks/useSeo"

type Tab = "goleadores" | "tarjetas" | "valla"

const ORDEN_CATEGORIA: Record<string, number> = {
  MAYORES: 0, SUB_19: 1, SUB_16: 2, SUB_14: 3, SUB_12: 4,
}
const CATEGORIA_LABEL: Record<string, string> = {
  MAYORES: "Mayores", SUB_19: "Sub 19", SUB_16: "Sub 16", SUB_14: "Sub 14", SUB_12: "Sub 12",
}
const GENERO_ICON: Record<string, string> = {
  MASCULINO: "♂", FEMENINO: "♀", MIXTO: "⚥",
}

/**
 * Asteriscos que acompañan al total de tarjetas de un jugador: uno por cada
 * fecha de suspensión que ya cumplió. Solo cuentan las cumplidas, no las que
 * todavía están pendientes de jugarse.
 */
function Asteriscos({ cantidad, titulo }: { cantidad?: number; titulo: string }) {
  if (!cantidad) return null
  return (
    <span
      className={styles.asterisco}
      title={cantidad === 1 ? `1 ${titulo}` : `${cantidad} ${titulo}s`}
    >
      {"*".repeat(cantidad)}
    </span>
  )
}

/** Referencias al pie de la tabla de tarjetas: qué es cada columna y qué es el *. */
function LeyendaTarjetas() {
  return (
    <div className={styles.leyenda}>
      <p className={styles.leyendaTitulo}>Referencias</p>
      <ul className={styles.leyendaLista}>
        <li>
          <span className={styles.boxVerde}>V</span> verdes ·{" "}
          <span className={styles.boxAmarilla}>A</span> amarillas ·{" "}
          <span className={styles.boxRoja}>R</span> rojas ·{" "}
          <span className={styles.boxTotal}>T</span> total de tarjetas
        </li>
        <li>
          <span className={styles.asterisco}>*</span> Cada asterisco es{" "}
          <strong>una fecha de suspensión ya cumplida</strong>. En la columna{" "}
          <span className={styles.boxAmarilla}>A</span> corresponde a una sanción por
          acumular 3 amarillas; en la <span className={styles.boxRoja}>R</span>, a una
          sanción por tarjeta roja.
        </li>
        <li>
          Las tarjetas no se descuentan del total: el asterisco marca que esa sanción
          ya fue cumplida. Una suspensión todavía pendiente de jugarse{" "}
          <strong>no</strong> muestra asterisco.
        </li>
        <li>
          Ejemplo: <strong>4*</strong> en amarillas son 4 amarillas en el torneo, de las
          cuales las 3 primeras derivaron en una fecha de suspensión que el jugador ya
          cumplió; le queda 1 amarilla acumulada.
        </li>
      </ul>
    </div>
  )
}

export default function RankingPage() {
  useSeo({
    title: "Ranking de goleadores",
    description:
      "Ranking de goleadoras y goleadores del hockey sobre pista de Bariloche, con estadísticas por torneo y categoría.",
  })

  const [searchParams] = useSearchParams()
  const navigate = useNavigate()

  const idTorneoParam = searchParams.get("torneo")
  const tabParam = (searchParams.get("tab") as Tab) || "goleadores"

  // Todos los torneos (activos e históricos, finales incluidas). Las finales no
  // se listan: son la misma competencia que su torneo base y la API ya devuelve
  // sus goles y tarjetas sumados al base.
  const [todosTorneos, setTodosTorneos] = useState<Torneo[]>([])
  const [torneoSeleccionado, setTorneoSeleccionado] = useState<number | null>(
    idTorneoParam ? Number(idTorneoParam) : null
  )
  const [tab, setTab] = useState<Tab>(tabParam)
  const [selectorAbierto, setSelectorAbierto] = useState(false)

  const [goleadores, setGoleadores] = useState<GoleadorTorneo[]>([])
  const [tarjetas, setTarjetas] = useState<TarjetaAcumulada[]>([])
  const [valla, setValla] = useState<VallaMenosVencida[]>([])
  const [loading, setLoading] = useState(false)

  // Filtros y paginación de tarjetas
  const [filtroPersona, setFiltroPersona] = useState("")
  const [filtroEquipo, setFiltroEquipo] = useState("")
  const [paginaTarjetas, setPaginaTarjetas] = useState(1)

  // Paginación de goleadores
  const [paginaGoleadores, setPaginaGoleadores] = useState(1)

  const POR_PAGINA = 20
  const [verHistoricos, setVerHistoricos] = useState(false)

  useEffect(() => {
    listarTorneos(false)
      .then(data => setTodosTorneos(data))
      .catch(console.error)
  }, [])

  // Si llega el id de una final (p. ej. desde la pestaña de playoff en
  // Posiciones), se muestra su torneo base: es la misma competencia.
  const idCompetencia: number | null =
    todosTorneos.find(t => t.id_torneo === torneoSeleccionado)?.torneo_base_id ?? torneoSeleccionado

  const porCategoria = (a: Torneo, b: Torneo) => {
    const catDiff = (ORDEN_CATEGORIA[a.categoria] ?? 99) - (ORDEN_CATEGORIA[b.categoria] ?? 99)
    if (catDiff !== 0) return catDiff
    return (a.division ?? "").localeCompare(b.division ?? "")
  }

  // Una competencia está activa si lo está el torneo base o alguna de sus finales.
  const competencias = todosTorneos.filter(t => !t.torneo_base_id)
  const competenciaActiva = (base: Torneo) =>
    base.activo || todosTorneos.some(f => f.torneo_base_id === base.id_torneo && f.activo)
  const torneos = competencias.filter(competenciaActiva).sort(porCategoria)
  const torneosHistoricos = competencias.filter(t => !competenciaActiva(t)).sort(porCategoria)

  function cargarHistoricos() {
    setVerHistoricos(true)
  }

  useEffect(() => {
    // Hasta conocer los torneos no se sabe si el id es una final que hay que
    // llevar a su base (y la valla de una final sola no es la del torneo).
    if (!idCompetencia || todosTorneos.length === 0) return
    setLoading(true)
    Promise.all([
      obtenerGoleadoresTorneo(idCompetencia),
      obtenerTarjetasAcumuladas(idCompetencia),
      obtenerVallaMenosVencida(idCompetencia),
    ])
      .then(([g, t, v]) => { setGoleadores(g); setTarjetas(t); setValla(v); setPaginaGoleadores(1) })
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [idCompetencia, todosTorneos.length])

  function seleccionar(id: number) {
    setTorneoSeleccionado(id)
    setSelectorAbierto(false)
  }

  const torneoActual = competencias.find(t => t.id_torneo === idCompetencia)

  return (
    <div className={styles.container}>

      <button className={styles.backBtn} onClick={() => window.history.length > 1 ? navigate(-1) : navigate("/")}>← Volver</button>

      <header className={styles.header}>
        <h1 className={styles.title}>Estadísticas</h1>
        <p className={styles.subtitle}>Goleadores, valla y tarjetas por torneo</p>
      </header>

      <div className={styles.layout}>

        {/* ── Columna izquierda: selector de torneos ── */}
        <aside className={styles.colSelector}>
          {/* Toggle mobile */}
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
            {torneos.map(t => {
              const activo = idCompetencia === t.id_torneo
              return (
                <button
                  key={t.id_torneo}
                  className={`${styles.torneoFila} ${activo ? styles.torneoFilaActiva : ""}`}
                  onClick={() => seleccionar(t.id_torneo)}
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
            {torneos.length === 0 && (
              <p className={styles.infoSmall}>Sin torneos activos</p>
            )}

            {verHistoricos && torneosHistoricos.length > 0 && (
              <>
                <div className={styles.historicosHeader}>Históricos</div>
                {torneosHistoricos.map(t => {
                  const activo = idCompetencia === t.id_torneo
                  return (
                    <button
                      key={t.id_torneo}
                      className={`${styles.torneoFila} ${activo ? styles.torneoFilaActiva : ""}`}
                      onClick={() => seleccionar(t.id_torneo)}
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

            {!verHistoricos && (
              <button
                className={styles.historicosBtn}
                onClick={cargarHistoricos}
              >
                Ver torneos históricos
              </button>
            )}
          </div>
        </aside>

        {/* ── Columna derecha: contenido ── */}
        <div className={styles.colContenido}>
          {!idCompetencia ? (
            <div className={styles.placeholder}>Seleccioná un torneo para ver las estadísticas</div>
          ) : torneoActual?.categoria === "SUB_12" ? (
            <div className={styles.placeholder}>Esta categoría no registra estadísticas individuales.</div>
          ) : (
            <>
              {/* Título */}
              <div className={styles.sectionTitle}>
                {torneoActual?.nombre}
                <span className={styles.sectionTitleMeta}>
                  {CATEGORIA_LABEL[torneoActual?.categoria ?? ""] ?? torneoActual?.categoria}
                  {torneoActual?.division ? ` ${torneoActual.division}` : ""}
                  {" · "}
                  {torneoActual?.genero === "MASCULINO" ? "Masculino" : torneoActual?.genero === "FEMENINO" ? "Femenino" : "Mixto"}
                </span>
              </div>

              {/* Tabs */}
              <div className={styles.tabs}>
                {(["goleadores", "tarjetas", "valla"] as Tab[]).map(t => (
                  <button
                    key={t}
                    className={`${styles.tab} ${tab === t ? styles.activeTab : ""}`}
                    onClick={() => setTab(t)}
                  >
                    {t === "goleadores" && "🏑 Goleadores"}
                    {t === "tarjetas" && "🟨 Tarjetas"}
                    {t === "valla" && "🧤 Valla"}
                  </button>
                ))}
              </div>

              {loading ? (
                <p className={styles.info}>Cargando...</p>
              ) : (
                <div className={styles.tableCard}>

                  {/* GOLEADORES */}
                  {tab === "goleadores" && (() => {
                    const totalPaginasG = Math.ceil(goleadores.length / POR_PAGINA)
                    const paginaG = Math.min(paginaGoleadores, totalPaginasG || 1)
                    const visiblesG = goleadores.slice((paginaG - 1) * POR_PAGINA, paginaG * POR_PAGINA)

                    return goleadores.length === 0
                      ? <p className={styles.info}>Sin goles registrados.</p>
                      : (
                        <>
                          <div className={styles.responsiveScroll}>
                            <table className={styles.table}>
                              <thead>
                                <tr>
                                  <th>#</th>
                                  <th className={styles.alignLeft}>Jugador</th>
                                  <th className={styles.alignLeft}>Equipo</th>
                                  <th>Goles</th>
                                  <th>PJ</th>
                                  <th>Prom.</th>
                                </tr>
                              </thead>
                              <tbody>
                                {visiblesG.map(g => (
                                  <tr key={`${g.id_persona}-${g.nombre_equipo}`}>
                                    <td>{g.ranking_en_torneo}</td>
                                    <td className={styles.alignLeft}>
                                      <span className={styles.playerName}>{g.apellido}, {g.nombre}</span>
                                    </td>
                                    <td className={styles.alignLeft}>
                                      <span className={styles.playerTeam}>{g.nombre_equipo}</span>
                                    </td>
                                    <td className={styles.bold}>
                                      {g.goles_netos_en_torneo}
                                      {g.autogoles_en_torneo > 0 && (
                                        <span className={styles.autogol}> ({g.autogoles_en_torneo} en contra)</span>
                                      )}
                                    </td>
                                    <td className={styles.muted}>{g.partidos_jugados}</td>
                                    <td className={styles.muted}>{g.promedio_goles ?? "—"}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>

                          {totalPaginasG > 1 && (
                            <div className={styles.paginacion}>
                              <button
                                className={styles.paginaBtn}
                                disabled={paginaG === 1}
                                onClick={() => setPaginaGoleadores(p => p - 1)}
                              >←</button>
                              <span className={styles.paginaInfo}>
                                {paginaG} / {totalPaginasG}
                                <span className={styles.paginaTotal}> ({goleadores.length} jugadores)</span>
                              </span>
                              <button
                                className={styles.paginaBtn}
                                disabled={paginaG === totalPaginasG}
                                onClick={() => setPaginaGoleadores(p => p + 1)}
                              >→</button>
                            </div>
                          )}
                        </>
                      )
                  })()}

                  {/* TARJETAS */}
                  {tab === "tarjetas" && (() => {
                    const filtradas = tarjetas.filter(t =>
                      `${t.nombre_persona} ${t.apellido_persona}`.toLowerCase().includes(filtroPersona.toLowerCase()) &&
                      t.equipo.toLowerCase().includes(filtroEquipo.toLowerCase())
                    )
                    const totalPaginas = Math.ceil(filtradas.length / POR_PAGINA)
                    const pagina = Math.min(paginaTarjetas, totalPaginas || 1)
                    const visibles = filtradas.slice((pagina - 1) * POR_PAGINA, pagina * POR_PAGINA)

                    return tarjetas.length === 0
                      ? <p className={styles.info}>Sin tarjetas registradas.</p>
                      : (
                        <>
                          {/* Filtros */}
                          <div className={styles.filtrosRow}>
                            <input
                              className={styles.filtroInput}
                              placeholder="Buscar jugador..."
                              value={filtroPersona}
                              onChange={e => { setFiltroPersona(e.target.value); setPaginaTarjetas(1) }}
                            />
                            <input
                              className={styles.filtroInput}
                              placeholder="Buscar equipo..."
                              value={filtroEquipo}
                              onChange={e => { setFiltroEquipo(e.target.value); setPaginaTarjetas(1) }}
                            />
                          </div>

                          {filtradas.length === 0 ? (
                            <p className={styles.info}>Sin resultados.</p>
                          ) : (
                            <>
                              <div className={styles.responsiveScroll}>
                                <table className={styles.table}>
                                  <thead>
                                    <tr>
                                      <th>#</th>
                                      <th className={styles.alignLeft}>Jugador</th>
                                      <th className={styles.alignLeft}>Equipo</th>
                                      <th><span className={styles.boxVerde}>V</span></th>
                                      <th><span className={styles.boxAmarilla}>A</span></th>
                                      <th><span className={styles.boxRoja}>R</span></th>
                                      <th><span className={styles.boxTotal}>T</span></th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {visibles.map((t, i) => (
                                      <tr key={t.id_persona}>
                                        <td>{(pagina - 1) * POR_PAGINA + i + 1}</td>
                                        <td className={styles.alignLeft}>
                                          <span className={styles.playerName}>{t.apellido_persona}, {t.nombre_persona}</span>
                                        </td>
                                        <td className={styles.alignLeft}>
                                          <span className={styles.playerTeam}>{t.equipo}</span>
                                        </td>
                                        <td>{t.total_verdes}</td>
                                        <td>
                                          {t.total_amarillas}
                                          <Asteriscos
                                            cantidad={t.suspensiones_cumplidas_amarillas}
                                            titulo="fecha de suspensión ya cumplida por acumulación de 3 amarillas"
                                          />
                                        </td>
                                        <td>
                                          {t.total_rojas}
                                          <Asteriscos
                                            cantidad={t.suspensiones_cumplidas_rojas}
                                            titulo="fecha de suspensión ya cumplida por tarjeta roja"
                                          />
                                        </td>
                                        <td className={styles.bold}>{t.total_tarjetas}</td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>

                              {/* Paginación */}
                              {totalPaginas > 1 && (
                                <div className={styles.paginacion}>
                                  <button
                                    className={styles.paginaBtn}
                                    disabled={pagina === 1}
                                    onClick={() => setPaginaTarjetas(p => p - 1)}
                                  >←</button>
                                  <span className={styles.paginaInfo}>
                                    {pagina} / {totalPaginas}
                                    <span className={styles.paginaTotal}> ({filtradas.length} jugadores)</span>
                                  </span>
                                  <button
                                    className={styles.paginaBtn}
                                    disabled={pagina === totalPaginas}
                                    onClick={() => setPaginaTarjetas(p => p + 1)}
                                  >→</button>
                                </div>
                              )}

                              <LeyendaTarjetas />
                            </>
                          )}
                        </>
                      )
                  })()}

                  {/* VALLA */}
                  {tab === "valla" && (
                    valla.length > 0 ? (
                      <div className={styles.responsiveScroll}>
                        <table className={styles.table}>
                          <thead>
                            <tr>
                              <th>#</th>
                              <th className={styles.alignLeft}>Equipo</th>
                              <th className={styles.alignLeft}>Club</th>
                              <th>PJ</th>
                              <th>GC</th>
                              <th>Prom.</th>
                            </tr>
                          </thead>
                          <tbody>
                            {valla.map(v => (
                              <tr key={v.id_equipo}>
                                <td>{v.ranking_en_torneo}</td>
                                <td className={styles.alignLeft}>
                                  <span className={styles.playerName}>{v.nombre_equipo}</span>
                                </td>
                                <td className={styles.alignLeft}>
                                  <span className={styles.playerTeam}>{v.nombre_club}</span>
                                </td>
                                <td>{v.partidos_jugados}</td>
                                <td className={styles.bold}>{v.goles_en_contra}</td>
                                <td className={styles.muted}>{v.promedio_goles_recibidos ?? "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : <p className={styles.info}>Sin datos registrados.</p>
                  )}

                </div>
              )}
            </>
          )}
        </div>

      </div>
    </div>
  )
}
