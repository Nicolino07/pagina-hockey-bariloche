import styles from "./Home.module.css";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { obtenerPartidosRecientes, obtenerDetallePartido } from "../../../api/partidos.api";
import Button from "../../../components/ui/button/Button";
import PartidoDetalleModal from "../../../components/partidos/PartidoDetalleModal";
import { obtenerNoticias } from "../../../api/noticias.api";
import { obtenerStatsGlobales } from "../../../api/estadisticas.api";
import { listarProximosPartidos } from "../../../api/fixture.api";
import type { FixturePartido } from "../../../types/fixture";
import type { PartidoResumen } from "../../../types/partido";
import type { Noticia } from "../../../types/noticia";
import ImagenNoticia from "../../../components/ui/imagenNoticia/ImagenNoticia";
import { permalinkInstagram } from "../../../utils/instagram";
import { abrirEnPestanaNueva, urlHttpSegura } from "../../../utils/urlSegura";

import { useSeo } from "../../../hooks/useSeo";

// Noticias que muestra la portada; el resto está en /noticias.
const NOTICIAS_EN_PORTADA = 3;

/** El comienzo del texto, con "..." si sigue. */
const recortar = (texto: string, largo: number) => (texto.length > largo ? `${texto.substring(0, largo)}...` : texto);

/**
 * Página de inicio pública.
 * Muestra estadísticas globales (partidos y goles), las últimas noticias
 * y los últimos encuentros jugados con detalle en modal al hacer clic.
 */
export default function Home() {
  useSeo({
    title: "Hockey Bariloche | Asociación de Hockey Bariloche y Lagos del Sur",
    description:
      "Toda la información del hockey sobre pista en Bariloche: últimos resultados, próximos partidos, noticias y estadísticas de la temporada.",
  });


  const [noticias, setNoticias] = useState<Noticia[]>([]);
  const [partidos, setPartidos] = useState<PartidoResumen[]>([]);
  const [proximosPartidos, setProximosPartidos] = useState<FixturePartido[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingDetalle, setLoadingDetalle] = useState(false);
  const [selectedPartido, setSelectedPartido] = useState<any>(null);
  const [showModal, setShowModal] = useState(false);
  const [stats, setStats] = useState({ partidos_totales: 0, goles_totales: 0 });
  const navigate = useNavigate();


  // Carga en paralelo partidos recientes, noticias y estadísticas globales al montar el componente.
  useEffect(() => {
    const cargarTodo = async () => {
      setLoading(true);
      try {
        // Usamos Promise.all para que carguen en paralelo, es más eficiente 🚀
        const [partidosData, noticiasData, statsData, proximosData] = await Promise.all([
          // La portada muestra los últimos 8: se piden solo esos.
          obtenerPartidosRecientes({ limit: 8 }),
          // Y las 3 noticias que muestra: nada de más, para que la portada sea liviana.
          obtenerNoticias(NOTICIAS_EN_PORTADA),
          obtenerStatsGlobales(),
          listarProximosPartidos(),
        ]);

        setPartidos(partidosData);
        setNoticias(noticiasData.items);
        setStats(statsData);
        const ahora = Date.now();
        const vigentes = proximosData.filter((p) => {
          if (!p.fecha_programada) return true;
          const [year, month, day] = p.fecha_programada.split("-").map(Number);
          if (p.horario) {
            const [h, m] = p.horario.split(":").map(Number);
            const inicio = new Date(year, month - 1, day, h, m, 0).getTime();
            return ahora < inicio + 60 * 60 * 1000;
          }
          // Sin hora: ocultar si la fecha ya pasó
          return new Date(year, month - 1, day).getTime() >= new Date(new Date().getFullYear(), new Date().getMonth(), new Date().getDate()).getTime();
        });
        setProximosPartidos(vigentes.slice(0, 6));
      } catch (error) {
        console.error("Error cargando datos del Home:", error);
      } finally {
        setLoading(false);
       
      }
    };

    cargarTodo();
  }, []);



  /**
   * Carga el detalle completo de un partido y abre el modal de visualización.
   * @param partido - Objeto de partido con al menos `id_partido`.
   */
  const handleVerDetalle = async (partido: any) => {
    try {
      setLoadingDetalle(true);
      const detalle = await obtenerDetallePartido(partido.id_partido);
      setSelectedPartido(detalle);
      setShowModal(true);
    } catch (error) {
      console.error("Error al cargar detalle:", error);
      alert("No se pudo obtener el detalle del encuentro.");
    } finally {
      setLoadingDetalle(false);
    }
  };


  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div className={styles.headerTitle}>
          <img src="/logo_icon.png" alt="Logo" className={styles.headerLogo} />
          <h1>Asociación Hockey Bariloche</h1>
        </div>
      </header>

      <div className={styles.statsAndFixtureRow}>
        {/* Tarjeta compacta de estadísticas */}
        <div className={styles.compactStatsCard}>
          <div className={styles.compactStatRow}>
            <span className={styles.compactStatIcon}>📊</span>
            <span className={styles.compactStatLabel}>Partidos Temporada</span>
            <strong className={styles.compactStatValue}>{stats.partidos_totales}</strong>
          </div>
          <div className={styles.compactStatDivider} />
          <div className={styles.compactStatRow}>
            <span className={styles.compactStatIcon}>🏑</span>
            <span className={styles.compactStatLabel}>Goles Convertidos</span>
            <strong className={styles.compactStatValue}>{stats.goles_totales}</strong>
          </div>
        </div>

        {/* Próximos partidos del fixture */}
        <div className={styles.proximosCard}>
          <h3 className={styles.proximosTitle}>Próximos Encuentros</h3>
          {proximosPartidos.length === 0 ? (
            <p className={styles.proximosEmpty}>No hay encuentros programados.</p>
          ) : (
            <ul className={styles.proximosList}>
              {proximosPartidos.map((p) => (
                <li key={p.id_fixture_partido} className={styles.proximoItem}>
                  {/* Fila superior: equipos y logos */}
                  <div className={styles.proximoVs}>
                    <div className={styles.proximoLado} style={{ justifyContent: 'flex-end' }}>
                      <span className={styles.proximoEquipo} style={{ textAlign: 'right' }}>{p.nombre_equipo_local ?? p.placeholder_local ?? "—"}</span>
                      {p.id_club_local && (
                        <img
                          src={`/logos/clubes/${p.id_club_local}.jpg?v=2`}
                          alt=""
                          className={styles.proximoEscudo}
                          onLoad={(e) => { e.currentTarget.style.display = 'block' }}
                          onError={(e) => { e.currentTarget.style.display = 'none' }}
                        />
                      )}
                    </div>
                    <span className={styles.proximoSeparator}>vs</span>
                    <div className={styles.proximoLado} style={{ justifyContent: 'flex-start' }}>
                      {p.id_club_visitante && (
                        <img
                          src={`/logos/clubes/${p.id_club_visitante}.jpg?v=2`}
                          alt=""
                          className={styles.proximoEscudo}
                          onLoad={(e) => { e.currentTarget.style.display = 'block' }}
                          onError={(e) => { e.currentTarget.style.display = 'none' }}
                        />
                      )}
                      <span className={styles.proximoEquipo}>{p.nombre_equipo_visitante ?? p.placeholder_visitante ?? "—"}</span>
                    </div>
                  </div>
                  {/* Fila inferior: meta info */}
                  <div className={styles.proximoMeta}>
                    <span className={styles.proximoFecha}>
                      {p.fecha_programada
                        ? new Date(p.fecha_programada + "T00:00:00").toLocaleDateString("es-AR", { day: "numeric", month: "short" })
                        : "—"}
                      {p.horario && <span className={styles.proximoHorario}> · {p.horario.slice(0, 5)}</span>}
                    </span>
                    {p.ubicacion && (
                      <span className={styles.proximoUbicacion}>📍 {p.ubicacion}</span>
                    )}
                    {p.categoria && (
                      <span className={styles.proximoBadge}>{p.categoria.replace(/_/g, " ")}</span>
                    )}
                    {p.genero && (
                      <span className={styles.proximoBadge}>{p.genero === 'FEMENINO' ? '♀ Fem.' : p.genero === 'MASCULINO' ? '♂ Masc.' : '⚥ Mixto'}</span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* --- SECCIÓN DE NOTICIAS --- */}
        <section className={styles.newsSection}>
          <div className={styles.sectionHeader}>
            <h2>Novedades de la Asociación</h2>
            <Button variant="primary" onClick={() => navigate("/noticias")}>
              Ver todas →
            </Button>
          </div>

          {/* La fijada viene primera y se ve más grande que las demás. */}
          <div className={`${styles.newsGrid} ${noticias[0]?.fijada ? styles.conFijada : ""}`}>
            {noticias.map((n) => (
              <article key={n.id_noticia} className={`${styles.newsCard} ${n.fijada ? styles.newsCardFijada : ""}`}>
                <div className={styles.newsImageWrapper}>
                  <ImagenNoticia
                    foto={n.fotos?.[0]}
                    src={n.imagen_url}
                    alt={n.titulo}
                    prioridad
                    sizes={n.fijada ? "(max-width: 900px) 100vw, 800px" : "(max-width: 760px) 100vw, 400px"}
                    instagram={!!permalinkInstagram(n.url_externa)}
                  />
                  
                  {/* Pie de foto suave en el margen inferior de la imagen */}
                  {n.epigrafe && (
                    <div className={styles.epigrafeSutil}>
                      {n.epigrafe}
                    </div>
                  )}
                </div>
                
                <div className={styles.newsContent}>
                  <div className={styles.newsMeta}>
                    {/* <span className={styles.newsTag}>Institucional</span> */}
                    <span className={styles.newsDate}>
                      {new Date(n.creado_en).toLocaleDateString('es-AR', { day: 'numeric', month: 'long' })}
                    </span>
                  </div>
                  
                  <h3>{n.titulo}</h3>
                  
                  <p className={styles.newsExcerpt}>
                    {recortar(n.texto, n.fijada ? 240 : 110)}
                  </p>
                  
                  <div className={styles.newsFooter}>
                    {urlHttpSegura(n.url_externa) && !permalinkInstagram(n.url_externa) ? (
                      // Nota de otro sitio: se abre en una pestaña nueva, sin salir de acá.
                      <button className={styles.readMoreBtn} onClick={() => abrirEnPestanaNueva(n.url_externa)}>
                        Ver nota original ↗
                      </button>
                    ) : (
                      <button className={styles.readMoreBtn} onClick={() => navigate(`/noticias/${n.id_noticia}`)}>
                        {permalinkInstagram(n.url_externa) ? "Ver publicación" : "Leer noticia completa"}
                      </button>
                    )}
                  </div>
                </div>
              </article>
            ))}
          </div>
        </section>

        {/* --- SECCIÓN Ultimos encuentros--- */}
      <div className={styles.ultimosEncuentrosContainer}>
        <h3>Últimos Encuentros</h3>
        {loading ? (
          <p className={styles.loadingText}>Cargando datos...</p>
        ) : (
          <ul className={styles.ultimosList}>
            {partidos.map((partido) => (
              <li key={partido.id_partido} className={styles.ultimosItem} onClick={() => handleVerDetalle(partido)} style={{ cursor: 'pointer' }}>
                {/* Fila superior: equipos con logos y resultado */}
                <div className={styles.ultimosVs}>
                  <div className={styles.ultimosLado} style={{ justifyContent: 'flex-end' }}>
                    <span className={styles.ultimosEquipo} style={{ textAlign: 'right' }}>{partido.equipo_local_nombre}</span>
                    {partido.id_club_local && (
                      <img
                        src={`/logos/clubes/${partido.id_club_local}.jpg?v=2`}
                        alt=""
                        className={styles.ultimosEscudo}
                        onLoad={(e) => { e.currentTarget.style.display = 'block' }}
                        onError={(e) => { e.currentTarget.style.display = 'none' }}
                      />
                    )}
                  </div>
                  <span className={styles.ultimosResultado}>{partido.goles_local} - {partido.goles_visitante}</span>
                  <div className={styles.ultimosLado} style={{ justifyContent: 'flex-start' }}>
                    {partido.id_club_visitante && (
                      <img
                        src={`/logos/clubes/${partido.id_club_visitante}.jpg?v=2`}
                        alt=""
                        className={styles.ultimosEscudo}
                        onLoad={(e) => { e.currentTarget.style.display = 'block' }}
                        onError={(e) => { e.currentTarget.style.display = 'none' }}
                      />
                    )}
                    <span className={styles.ultimosEquipo}>{partido.equipo_visitante_nombre}</span>
                  </div>
                </div>
                {/* Fila inferior: meta info */}
                <div className={styles.ultimosMeta}>
                  <span className={styles.ultimosFecha}>
                    {partido.fecha
                      ? new Date(partido.fecha + "T00:00:00").toLocaleDateString("es-AR", { day: "numeric", month: "short" })
                      : "Sin fecha"}
                  </span>
                  <span className={styles.ultimosTorneo}>{partido.nombre_torneo}</span>
                  {partido.categoria_torneo && (
                    <span className={styles.ultimoBadge}>{partido.categoria_torneo.replace(/_/g, " ")}</span>
                  )}
                  {partido.genero_torneo && (
                    <span className={styles.ultimoBadge}>{partido.genero_torneo === 'FEMENINO' ? '♀ Fem.' : partido.genero_torneo === 'MASCULINO' ? '♂ Masc.' : '⚥ Mixto'}</span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {showModal && selectedPartido && (
        <PartidoDetalleModal partido={selectedPartido} onClose={() => setShowModal(false)} />
      )}
    </div>
  );
}