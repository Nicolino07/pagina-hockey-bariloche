import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import styles from "./PartidosPage.module.css";
import Button from "../../../components/ui/button/Button";
import { obtenerPartidosRecientes, obtenerDetallePartido, eliminarPartido, obtenerTorneosConPartidos } from "../../../api/partidos.api";
import { listarProximosPartidos } from "../../../api/fixture.api";
import { listarTorneos } from "../../../api/torneos.api";
import { parseIncidencias } from "../../../utils/incidencias";
import type { FixturePartido } from "../../../types/fixture";
import type { PartidoResumen } from "../../../types/partido";
import type { Torneo } from "../../../types/torneo";

import { useTorneosActivos } from "../../../hooks/useTorneosActivos";
import { useInscripcionesTorneo } from "../../../hooks/useInscripcionesTorneo";
import { getPlantelActivoPorEquipo } from "../../../api/vistas/plantel.api";
import { generarPlanillaPDF } from "../../../services/PlanillaVacia.service";
import { marcarSuspendidos } from "../../../utils/suspensiones";
import { useAuth } from "../../../auth/AuthContext";
import { mensajeDeError } from "../../../utils/errores";

/**
 * Página administrativa de gestión de partidos.
 * Lista el historial de encuentros con detalle en modal.
 * Permite cargar resultados desde cero o desde el fixture,
 * e imprimir planillas vacías en PDF para completar en campo.
 */
export default function PartidosPage() {
  const [partidos, setPartidos] = useState<PartidoResumen[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedPartido, setSelectedPartido] = useState<any>(null);
  const [showModal, setShowModal] = useState(false);

  const navigate = useNavigate();
  const { user } = useAuth();
  const esSuperusuario = user?.rol === "SUPERUSUARIO";

  const agruparGoles = (str: string) => {
    const items = parseIncidencias(str);
    const map = new Map<string, { jugador: string; esAutogol: boolean; tiempos: { min: number; label: string }[] }>();
    items.forEach(g => {
      const key = `${g.jugador}|${g.esAutogol}`;
      if (!map.has(key)) map.set(key, { jugador: g.jugador, esAutogol: g.esAutogol, tiempos: [] });
      map.get(key)!.tiempos.push({ min: Number(g.minuto), label: `${g.minuto}'(${g.cuarto}C)` });
    });
    return Array.from(map.values()).map(g => ({
      ...g,
      tiempos: g.tiempos.sort((a, b) => a.min - b.min).map(t => t.label),
    }));
  };

  const agruparTarjetas = (str: string) => {
    const items = parseIncidencias(str);
    const map = new Map<string, { jugador: string; tipoTarjeta?: string; tiempos: { min: number; label: string }[] }>();
    items.forEach(t => {
      const key = `${t.jugador}|${t.tipoTarjeta}`;
      if (!map.has(key)) map.set(key, { jugador: t.jugador, tipoTarjeta: t.tipoTarjeta, tiempos: [] });
      map.get(key)!.tiempos.push({ min: Number(t.minuto), label: `${t.minuto}'(${t.cuarto}C)` });
    });
    return Array.from(map.values()).map(t => ({
      ...t,
      tiempos: t.tiempos.sort((a, b) => a.min - b.min).map(x => x.label),
    }));
  };

  // Estados para modal de fixture
  const [showFixtureModal, setShowFixtureModal] = useState(false);
  const [partidosPendientes, setPartidosPendientes] = useState<FixturePartido[]>([]);
  const [loadingFixture, setLoadingFixture] = useState(false);
  const [filtroFixture, setFiltroFixture] = useState("");

  /**
   * Abre el modal de fixture y carga los partidos pendientes programados.
   */
  const abrirModalFixture = async () => {
    setShowFixtureModal(true);
    setLoadingFixture(true);
    try {
      const data = await listarProximosPartidos();
      setPartidosPendientes(data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoadingFixture(false);
    }
  };

  // Estados para Impresión de Planilla
  const { torneos } = useTorneosActivos();
  const [showPrintModal, setShowPrintModal] = useState(false);
  const [selTorneo, setSelTorneo] = useState<any>(null);
  const { inscripciones } = useInscripcionesTorneo(selTorneo?.id_torneo);
  const [equipoL, setEquipoL] = useState<any>(null);
  const [equipoV, setEquipoV] = useState<any>(null);

  // Filtros
  const [filtroTorneo, setFiltroTorneo] = useState<string>("");
  const [filtroFecha, setFiltroFecha] = useState<string>("");

  // Torneos con partidos cargados, activos y finalizados, para el selector del
  // historial. Antes el selector salía de los últimos 200 partidos y los
  // torneos más viejos (ej. el Apertura) no aparecían.
  const [torneosHistorial, setTorneosHistorial] = useState<Torneo[]>([]);

  useEffect(() => {
    Promise.all([listarTorneos(false), obtenerTorneosConPartidos()])
      .then(([todos, ids]) => {
        const conPartidos = new Set(ids);
        setTorneosHistorial(
          todos
            .filter(t => conPartidos.has(t.id_torneo))
            .sort((a, b) => (b.fecha_inicio ?? "").localeCompare(a.fecha_inicio ?? ""))
        );
      })
      .catch(err => console.error("Error al cargar torneos", err))
      .finally(() => setLoading(false));
  }, []);

  // Partidos del torneo elegido: todos, sin el tope del listado global.
  useEffect(() => {
    if (!filtroTorneo) {
      setPartidos([]);
      return;
    }
    let vigente = true;
    setLoading(true);
    obtenerPartidosRecientes({ torneoId: Number(filtroTorneo) })
      .then(data => { if (vigente) setPartidos(data); })
      .catch(err => {
        console.error("Error al cargar partidos", err);
        if (vigente) setPartidos([]);
      })
      .finally(() => { if (vigente) setLoading(false); });
    return () => { vigente = false; };
  }, [filtroTorneo]);

  const handleEliminarPartido = async (partido: any) => {
    const confirmado = window.confirm(
      `¿Eliminar el partido ${partido.equipo_local_nombre} vs ${partido.equipo_visitante_nombre}?\n\nEsto eliminará también todos los goles, tarjetas y participantes asociados. Esta acción no se puede deshacer.`
    );
    if (!confirmado) return;

    try {
      await eliminarPartido(partido.id_partido);
      setPartidos(prev => prev.filter(p => p.id_partido !== partido.id_partido));
    } catch (error: any) {
      alert(mensajeDeError(error, "No se pudo eliminar el partido"));
    }
  };

  /**
   * Obtiene el plantel activo de un equipo filtrando solo integrantes con persona asignada.
   * @param idEquipo - ID del equipo cuyo plantel se quiere obtener.
   * @returns Array de integrantes válidos, o array vacío si no hay plantel.
   */
  const obtenerDatosPlantel = async (idEquipo: number, idTorneo?: number) => {
    const data = await getPlantelActivoPorEquipo(idEquipo, idTorneo);
    if (!data || data.length === 0) return { jugadores: [], cuerpoTecnico: [] };
    const conPersona = data.filter((i: any) => i.id_persona !== null && i.id_persona !== undefined);
    const marcados = await marcarSuspendidos(conPersona, idTorneo ?? null);
    return {
      jugadores: marcados.filter((i: any) => i.rol_en_plantel === "JUGADOR"),
      cuerpoTecnico: marcados.filter((i: any) => i.rol_en_plantel !== "JUGADOR"),
    };
  };

  /**
   * Obtiene los planteles de ambos equipos y genera el PDF de planilla vacía para imprimir.
   * Requiere que ambos equipos estén seleccionados en el modal de impresión.
   */
  const prepararImpresion = async () => {
    if (!equipoL || !equipoV) return alert("Selecciona ambos equipos");

    try {
      setLoading(true);

      const [datosLocal, datosVisit] = await Promise.all([
        obtenerDatosPlantel(equipoL.id_equipo, selTorneo?.id_torneo),
        obtenerDatosPlantel(equipoV.id_equipo, selTorneo?.id_torneo),
      ]);

      if (datosLocal.jugadores.length === 0 && datosVisit.jugadores.length === 0) {
        alert("Atención: No se encontraron jugadores en estos equipos.");
      }

      generarPlanillaPDF({
        torneo: selTorneo,
        local: equipoL,
        visitante: equipoV,
        plantelLocal: datosLocal.jugadores,
        plantelVisitante: datosVisit.jugadores,
        cuerpoTecnicoLocal: datosLocal.cuerpoTecnico,
        cuerpoTecnicoVisitante: datosVisit.cuerpoTecnico,
      });
      
      setShowPrintModal(false);
    } catch (error) {
      console.error("Error en impresión:", error);
      alert("Error al obtener los planteles para el PDF");
    } finally {
      setLoading(false);
    }
  };

  const generarPlanillaDesdeFixture = async (p: FixturePartido) => {
    try {
      setLoading(true);
      const [datosLocal, datosVisit] = await Promise.all([
        obtenerDatosPlantel(p.id_equipo_local, p.id_torneo),
        obtenerDatosPlantel(p.id_equipo_visitante, p.id_torneo),
      ]);
      // Si el torneo no está en la lista cargada, se reconstruye con los datos
      // que ya trae el fixture (el encabezado de la planilla necesita
      // género/categoría/división, no sólo el nombre).
      const torneo = torneos.find(t => t.id_torneo === p.id_torneo) ?? {
        nombre: p.nombre_torneo ?? "",
        genero: p.genero ?? undefined,
        categoria: p.categoria ?? undefined,
        division: p.division ?? undefined,
      };
      generarPlanillaPDF({
        torneo,
        local: { nombre_equipo: p.nombre_equipo_local },
        visitante: { nombre_equipo: p.nombre_equipo_visitante },
        plantelLocal: datosLocal.jugadores,
        plantelVisitante: datosVisit.jugadores,
        cuerpoTecnicoLocal: datosLocal.cuerpoTecnico,
        cuerpoTecnicoVisitante: datosVisit.cuerpoTecnico,
        fecha: p.fecha_programada ?? undefined,
        numero_fecha: p.numero_fecha ?? undefined,
      });
    } catch (error) {
      console.error("Error generando planilla desde fixture:", error);
      alert("Error al obtener los planteles para el PDF");
    } finally {
      setLoading(false);
    }
  };

  /**
   * Carga el detalle completo de un partido y abre el modal de visualización.
   * @param partido - Objeto partido con al menos `id_partido`.
   */
  const handleVerDetalle = async (partido: any) => {
  try {
    setLoading(true); // Reutilizamos tu estado de loading
    const detalle = await obtenerDetallePartido(partido.id_partido);
    setSelectedPartido(detalle);
    setShowModal(true);
  } catch (error) {
    alert("No se pudo cargar el detalle del partido");
    console.error(error);
  } finally {
    setLoading(false);
  }
};

  /**
   * Parsea el string de plantilla de la DB y retorna un array de jugadores/staff.
   * @param str - String con integrantes separados por "; " y campos por "|".
   *              Formato: "Apellido|Nombre|Camiseta|Rol; ...".
   * @returns Array con nombreCompleto, camiseta y rol de cada integrante.
   */
  const parsePlantilla = (str: string) => {
    if (!str) return [];
    return str.split("; ").map(item => {
      // Usamos split con el pipe. Si vienen 3 campos (viejo) o 4 (nuevo), funcionará.
      const parts = item.split("|");
      const apellido = parts[0];
      const nombre = parts[1];
      const camiseta = parts[2];
      const rol = parts[3] || "JUGADOR";
      const capitan = parts[4] === "true";

      return {
        nombreCompleto: `${apellido}, ${nombre}`,
        camiseta: (camiseta === "" || camiseta === "null") ? null : camiseta,
        rol,
        capitan,
      };
    });
  };

  /**
   * Retorna el ícono visual correspondiente al tipo de tarjeta disciplinaria.
   * @param tipo - Tipo de tarjeta: "VERDE", "AMARILLA" o "ROJA".
   * @returns Elemento JSX con el ícono, o null si el tipo no aplica.
   */
  const renderIconoTarjeta = (tipo?: string) => {
  switch (tipo) {
    case "VERDE":
      return <span className={`${styles.cardIcon} ${styles.verde}`} />;
    case "AMARILLA":
      return <span className={`${styles.cardIcon} ${styles.amarilla}`} />;
    case "ROJA":
      return <span className={`${styles.cardIcon} ${styles.roja}`} />;
    default:
      return null;
  }
};

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div>
          <h1>Gestión de Partidos</h1>
          <p>Administra resultados y planillas de campo.</p>
        </div>
        <div className={styles.botones}>
          <Button variant="outline" onClick={() => setShowPrintModal(true)}>
            🖨️ Imprimir Planilla Vacía
          </Button>
          <Button variant="outline" onClick={abrirModalFixture}>
            📋 Desde fixture
          </Button>
          <Button variant="outline" onClick={() => navigate("/admin/partidos/nueva-planilla")}>
            + Cargar Resultado
          </Button>
          <Button variant="secondary" onClick={() => navigate("/admin")}>
            ← Volver
          </Button>
        </div>
      </header>

      <div className={styles.tableContainer}>
        <h3>Historial de Encuentros</h3>

        <div className={styles.filterBar}>
          <select value={filtroTorneo} onChange={e => { setFiltroTorneo(e.target.value); setFiltroFecha(""); }}>
            <option value="">— Seleccionar torneo —</option>
            {torneosHistorial.map(torneo => {
              const anio = torneo.fecha_inicio ? ` ${torneo.fecha_inicio.slice(0, 4)}` : "";
              const cat = torneo.categoria.replace(/_/g, " ");
              const div = torneo.division ? ` ${torneo.division}` : "";
              const gen = ` · ${torneo.genero === "FEMENINO" ? "Femenino" : torneo.genero === "MASCULINO" ? "Masculino" : "Mixto"}`;
              const label = `${torneo.nombre}${anio} — ${cat}${div}${gen}`;
              return <option key={torneo.id_torneo} value={torneo.id_torneo}>{label}</option>;
            })}
          </select>
          <select value={filtroFecha} onChange={e => setFiltroFecha(e.target.value)} disabled={!filtroTorneo}>
            <option value="">— Seleccionar día —</option>
            {Array.from(new Set(
              partidos
                .filter(p => !filtroTorneo || p.id_torneo === Number(filtroTorneo))
                .map(p => p.fecha?.slice(0, 10))
                .filter((f): f is string => Boolean(f))
            )).sort((a, b) => b.localeCompare(a)).map(f => (
              <option key={f} value={f}>{new Date(f + "T00:00:00").toLocaleDateString()}</option>
            ))}
          </select>
        </div>

        {loading && !showPrintModal ? (
          <p className={styles.loadingText}>Cargando datos...</p>
        ) : !filtroTorneo ? (
          <p className={styles.loadingText}>Seleccioná un torneo para ver los partidos.</p>
        ) : (
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Torneo</th>
                <th>Encuentro</th>
                <th>Resultado</th>
                <th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              {partidos
                .filter(p => p.id_torneo === Number(filtroTorneo))
                .filter(p => !filtroFecha || p.fecha?.slice(0, 10) === filtroFecha)
                .map((partido) => (
                <tr key={partido.id_partido}>
                  <td>📅 {partido.fecha ? new Date(partido.fecha + "T00:00:00").toLocaleDateString() : "Sin fecha"}</td>
                  <td>{partido.nombre_torneo}</td>
                  <td>
                    <div className={styles.matchupRow}>
                      <strong>{partido.equipo_local_nombre}</strong>
                      <small className={styles.vsLabel}>vs</small>
                      <strong>{partido.equipo_visitante_nombre}</strong>
                    </div>
                  </td>
                  <td>
                    <span className={styles.resHighlight}>
                      {partido.goles_local} - {partido.goles_visitante}
                    </span>
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: '8px' }}>
                      <Button variant="secondary" size="sm" onClick={() => handleVerDetalle(partido)}>
                        📄 Detalle
                      </Button>
                      <Button variant="outline" size="sm" onClick={() => navigate(`/admin/partidos/nueva-planilla?partido=${partido.id_partido}`)}>
                        ✏️ Editar
                      </Button>
                      {esSuperusuario && (
                        <Button variant="danger" size="sm" onClick={() => handleEliminarPartido(partido)}>
                          🗑️ Eliminar
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
         {/* Modal Detalle */}
      {showModal && selectedPartido && (
        <div className={styles.modalOverlay} onClick={() => setShowModal(false)}>
          <div className={styles.modalContent} onClick={e => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <div>
                <h2>{selectedPartido.nombre_torneo}</h2>
                <p className={styles.subHeader}>
                  Fecha {selectedPartido.numero_fecha} | {new Date(selectedPartido.fecha + "T00:00:00").toLocaleDateString()}
                </p>
              </div>
              <button className={styles.closeBtn} onClick={() => setShowModal(false)}>×</button>
            </div>

            <div className={styles.mainScoreBanner}>
              <div className={styles.bigTeamName}>{selectedPartido.equipo_local_nombre}</div>
              <div className={styles.bigScore}>{selectedPartido.goles_local} - {selectedPartido.goles_visitante}</div>
              <div className={styles.bigTeamName}>{selectedPartido.equipo_visitante_nombre}</div>
            </div>

            {/* --- NUEVA SECCIÓN DE AUTORIDADES --- */}
              <div className={styles.refereeRibbon}>
                <div className={styles.refereeItem}>
                  <span className={styles.icon}>🏁</span>
                  <span>Árbitros: <strong>{selectedPartido.arbitros || "No designados"}</strong></span>
                </div>
                {(selectedPartido.juez_mesa_local || selectedPartido.juez_mesa_visitante) && (
                  <div className={styles.refereeItem}>
                    <span className={styles.icon}>📋</span>
                    <span>Mesa: <strong>{
                      [selectedPartido.juez_mesa_local, selectedPartido.juez_mesa_visitante]
                        .filter(Boolean)
                        .join(" / ")
                    }</strong></span>
                  </div>
                )}
              </div>

            <div className={styles.detailsBody}>
              {selectedPartido.categoria_torneo === "SUB_12" ? (
                /* Vista simplificada para SUB_12: solo plantilla, sin goles ni tarjetas */
                <div className={styles.sub12Grid}>
                  <div className={styles.teamSection}>
                    <h3 className={styles.localTitle}>🏠 {selectedPartido.equipo_local_nombre}</h3>
                    <div className={styles.plantillaList}>
                      {parsePlantilla(selectedPartido.lista_jugadores_local).map((j, i) => (
                        <div key={i} className={styles.jugadorRow}>
                          <span className={styles.tshirt}>{j.rol === "JUGADOR" ? (j.camiseta || '-') : '📋'}</span>
                          <span className={j.rol !== "JUGADOR" ? styles.staffName : ""}>
                            {j.nombreCompleto}
                            {j.capitan && <small className={styles.capitanTag}> (C)</small>}
                            {j.rol !== "JUGADOR" && <small className={styles.rolTag}> ({j.rol})</small>}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className={styles.teamSection}>
                    <h3 className={styles.visitanteTitle}>🚩 {selectedPartido.equipo_visitante_nombre}</h3>
                    <div className={styles.plantillaList}>
                      {parsePlantilla(selectedPartido.lista_jugadores_visitante).map((j, i) => (
                        <div key={i} className={styles.jugadorRow}>
                          <span className={styles.tshirt}>{j.rol === "JUGADOR" ? (j.camiseta || '-') : '📋'}</span>
                          <span className={j.rol !== "JUGADOR" ? styles.staffName : ""}>
                            {j.nombreCompleto}
                            {j.capitan && <small className={styles.capitanTag}> (C)</small>}
                            {j.rol !== "JUGADOR" && <small className={styles.rolTag}> ({j.rol})</small>}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              ) : (
                <>
                  <div className={styles.teamSection}>
                    <h3 className={styles.localTitle}>🏠 {selectedPartido.equipo_local_nombre}</h3>
                    <div className={styles.infoGrid}>
                      <div className={styles.infoCol}>
                        <label>📋 Plantilla</label>
                        <div className={styles.plantillaList}>
                          {parsePlantilla(selectedPartido.lista_jugadores_local).map((j, i) => (
                            <div key={i} className={styles.jugadorRow}>
                              <span className={styles.tshirt}>{j.rol === "JUGADOR" ? (j.camiseta || '-') : '📋'}</span>
                              <span className={j.rol !== "JUGADOR" ? styles.staffName : ""}>
                                {j.nombreCompleto}
                                {j.capitan && <small className={styles.capitanTag}> (C)</small>}
                                {j.rol !== "JUGADOR" && <small className={styles.rolTag}> ({j.rol})</small>}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                      <div className={styles.infoCol}>
                        <label>🏑 Goles / 🎴 Sanciones</label>
                        {agruparGoles(selectedPartido.lista_goles_local).map((g, i) => (
                          <div key={i} className={styles.incidenciaItem}>
                            <div className={styles.incRow}>
                              <span>🏑 {g.jugador} {g.esAutogol && <strong>(En contra)</strong>}</span>
                              {g.tiempos.length > 1 && <span className={styles.incCount}>x{g.tiempos.length}</span>}
                            </div>
                            <small className={styles.incTiempos}>{g.tiempos.join("  ")}</small>
                          </div>
                        ))}
                        {agruparTarjetas(selectedPartido.lista_tarjetas_local).map((t, i) => (
                          <div key={i} className={styles.incidenciaItem}>
                            <div className={styles.incRow}>
                              <span>{renderIconoTarjeta(t.tipoTarjeta)}{t.jugador}</span>
                              {t.tiempos.length > 1 && <span className={styles.incCount}>x{t.tiempos.length}</span>}
                            </div>
                            <small className={styles.incTiempos}>{t.tiempos.join("  ")}</small>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>

                  <hr className={styles.divider} />

                  <div className={styles.teamSection}>
                    <h3 className={styles.visitanteTitle}>🚩 {selectedPartido.equipo_visitante_nombre}</h3>
                    <div className={styles.infoGrid}>
                      <div className={styles.infoCol}>
                        <label>📋 Plantilla</label>
                        <div className={styles.plantillaList}>
                          {parsePlantilla(selectedPartido.lista_jugadores_visitante).map((j, i) => (
                            <div key={i} className={styles.jugadorRow}>
                              <span className={styles.tshirt}>{j.rol === "JUGADOR" ? (j.camiseta || '-') : '📋'}</span>
                              <span className={j.rol !== "JUGADOR" ? styles.staffName : ""}>
                                {j.nombreCompleto}
                                {j.capitan && <small className={styles.capitanTag}> (C)</small>}
                                {j.rol !== "JUGADOR" && <small className={styles.rolTag}> ({j.rol})</small>}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                      <div className={styles.infoCol}>
                        <label>🏑 Goles / 🎴 Sanciones</label>
                        {agruparGoles(selectedPartido.lista_goles_visitante).map((g, i) => (
                          <div key={i} className={styles.incidenciaItem}>
                            <div className={styles.incRow}>
                              <span>🏑 {g.jugador} {g.esAutogol && <strong>(En contra)</strong>}</span>
                              {g.tiempos.length > 1 && <span className={styles.incCount}>x{g.tiempos.length}</span>}
                            </div>
                            <small className={styles.incTiempos}>{g.tiempos.join("  ")}</small>
                          </div>
                        ))}
                        {agruparTarjetas(selectedPartido.lista_tarjetas_visitante).map((t, i) => (
                          <div key={i} className={styles.incidenciaItem}>
                            <div className={styles.incRow}>
                              <span>{renderIconoTarjeta(t.tipoTarjeta)}{t.jugador}</span>
                              {t.tiempos.length > 1 && <span className={styles.incCount}>x{t.tiempos.length}</span>}
                            </div>
                            <small className={styles.incTiempos}>{t.tiempos.join("  ")}</small>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>
            
            <div className={styles.modalFooter}>
               <p>Ubicación: <strong>{selectedPartido.ubicacion}</strong></p>
               <p className={styles.audit}>Cargado por: {selectedPartido.creado_por}</p>
            </div>
          </div>
        </div>
      )}

      {/* Modal fixture pendiente */}
      {showFixtureModal && (
        <div className={styles.modalOverlay} onClick={() => setShowFixtureModal(false)}>
          <div className={styles.modalContentSmall} onClick={e => e.stopPropagation()}>
            <h3>Partidos pendientes del fixture</h3>

            <input
              className={styles.filtroInput}
              placeholder="Buscar por equipo, torneo, categoría..."
              value={filtroFixture}
              onChange={e => setFiltroFixture(e.target.value)}
              autoFocus
            />

            {loadingFixture ? (
              <p>Cargando...</p>
            ) : partidosPendientes.length === 0 ? (
              <p className={styles.modalHelp}>No hay partidos pendientes en el fixture.</p>
            ) : (
              <div className={styles.fixtureList}>
                {partidosPendientes
                  .filter(p => {
                    const q = filtroFixture.toLowerCase();
                    return (
                      !q ||
                      p.nombre_equipo_local?.toLowerCase().includes(q) ||
                      p.nombre_equipo_visitante?.toLowerCase().includes(q) ||
                      p.nombre_torneo?.toLowerCase().includes(q) ||
                      p.categoria?.toLowerCase().includes(q) ||
                      p.division?.toLowerCase().includes(q) ||
                      p.genero?.toLowerCase().includes(q)
                    );
                  })
                  .map(p => (
                  <div
                    key={p.id_fixture_partido}
                    className={styles.fixtureItem}
                    onClick={() => {
                      setShowFixtureModal(false);
                      setFiltroFixture("");
                      navigate(`/admin/partidos/nueva-planilla?fixture=${p.id_fixture_partido}`);
                    }}
                  >
                    <div className={styles.fixtureItemInfo}>
                      <span className={styles.fixtureEquipos}>
                        {p.nombre_equipo_local} vs {p.nombre_equipo_visitante}
                      </span>
                      <span className={styles.fixtureMeta}>
                        {p.nombre_torneo}
                        {p.categoria && ` · ${p.categoria.replace(/_/g, " ")}`}
                        {p.division && ` ${p.division}`}
                        {p.genero && ` · ${p.genero}`}
                        {p.fecha_programada ? ` · ${new Date(p.fecha_programada + "T00:00:00").toLocaleDateString("es-AR")}` : ""}
                        {p.numero_fecha ? ` · Fecha ${p.numero_fecha}` : ""}
                      </span>
                    </div>
                    <button
                      className={styles.pdfBtn}
                      title="Generar planilla PDF"
                      disabled={loading}
                      onClick={e => {
                        e.stopPropagation();
                        generarPlanillaDesdeFixture(p);
                      }}
                    >
                      📄
                    </button>
                  </div>
                ))}
              </div>
            )}

            <div className={styles.modalActions}>
              <Button variant="secondary" onClick={() => { setShowFixtureModal(false); setFiltroFixture(""); }}>Cerrar</Button>
            </div>
          </div>
        </div>
      )}

      {showPrintModal && (
        <div className={styles.modalOverlay} onClick={() => setShowPrintModal(false)}>
          <div className={styles.modalContentSmall} onClick={e => e.stopPropagation()}>
            <h3>Generar Planilla de Campo</h3>
            <p className={styles.modalHelp}>Selecciona los equipos para generar el PDF de asistencia.</p>
            
            <div className={styles.printForm}>
              <select onChange={(e) => {
                const id = Number(e.target.value);
                setSelTorneo(torneos.find(t => t.id_torneo === id));
                setEquipoL(null); setEquipoV(null);
              }}>
                <option value="">Seleccionar Torneo...</option>
                {torneos.map(t => <option key={t.id_torneo} value={t.id_torneo}>{t.nombre} - {t.genero} - {t.categoria}{t.division ? ` ${t.division}` : ""}</option>)}
              </select>

              <select disabled={!selTorneo} value={equipoL?.id_inscripcion || ""} onChange={(e) => setEquipoL(inscripciones.find(i => i.id_inscripcion === Number(e.target.value)))}>
                <option value="">Equipo Local</option>
                {inscripciones.map(i => <option key={i.id_inscripcion} value={i.id_inscripcion}>{i.nombre_equipo}</option>)}
              </select>

              <select disabled={!selTorneo} value={equipoV?.id_inscripcion || ""} onChange={(e) => setEquipoV(inscripciones.find(i => i.id_inscripcion === Number(e.target.value)))}>
                <option value="">Equipo Visitante</option>
                {inscripciones.map(i => <option key={i.id_inscripcion} value={i.id_inscripcion}>{i.nombre_equipo}</option>)}
              </select>
            </div>

            <div className={styles.modalActions}>
              <Button variant="secondary" onClick={() => setShowPrintModal(false)}>Cancelar</Button>
              <Button variant="primary" onClick={prepararImpresion} disabled={!equipoV || loading}>
                {loading ? "Obteniendo datos..." : "🖨️ Generar PDF"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}