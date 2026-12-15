// pages/noticias/Noticias.tsx
import { useNavigate } from "react-router-dom";
import ImagenNoticia from "../../../components/ui/imagenNoticia/ImagenNoticia";
import Button from "../../../components/ui/button/Button";
import { useNoticiasPaginadas } from "../../../hooks/useNoticiasPaginadas";
import { permalinkInstagram } from "../../../utils/instagram";
import { abrirEnPestanaNueva, urlHttpSegura } from "../../../utils/urlSegura";
import styles from "./Noticias.module.css";

import { useSeo } from "../../../hooks/useSeo";

// Noticias por tanda. Múltiplo de 2 y de 3: con la destacada aparte, las filas
// de la grilla quedan completas en cualquier ancho.
const NOTICIAS_POR_TANDA = 12;

/**
 * Página pública de noticias.
 * Lista todas las novedades de la asociación en formato grilla, de la más
 * nueva a la más vieja, de a tandas con «Ver más noticias». La fijada en
 * portada viene primera (y sale grande, como la primera); las destacadas
 * ocupan dos columnas.
 * Al hacer clic en una noticia navega al detalle; una nota de otro sitio se
 * abre en una pestaña nueva (Instagram no: se ve insertado en el detalle).
 */
export default function Noticias() {
  useSeo({
    title: "Noticias",
    description:
      "Noticias del hockey sobre pista de Bariloche y Lagos del Sur: torneos, clubes, jugadores y novedades de la asociación.",
  });

  const { noticias, hayMas, cargando, cargandoMas, error, cargarMas } = useNoticiasPaginadas(NOTICIAS_POR_TANDA);
  const navigate = useNavigate();

  if (cargando) return <div className={styles.loading}>Cargando noticias...</div>;

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <h1>Novedades y Prensa</h1>
        <p>Toda la actualidad del hockey en Bariloche</p>
      </header>

      <div className={styles.mainGrid}>
        {noticias.map((n, i) => (
          <article
            key={n.id_noticia}
            className={`${styles.newsCard} ${n.destacada ? styles.destacada : ""}`}
            onClick={() => {
              const destinoExterno = urlHttpSegura(n.url_externa);
              // Instagram se ve dentro del sitio (post insertado en el detalle);
              // el resto de las notas externas, en una pestaña nueva.
              if (destinoExterno && !permalinkInstagram(destinoExterno)) abrirEnPestanaNueva(destinoExterno);
              else navigate(`/noticias/${n.id_noticia}`);
            }}
          >
            <div className={styles.imageWrapper}>
              <ImagenNoticia
                foto={n.fotos?.[0]}
                src={n.imagen_url}
                alt={n.titulo}
                // La primera es la destacada: ocupa el ancho de la grilla y se ve al abrir.
                prioridad={i === 0}
                sizes={i === 0 ? "(max-width: 760px) 100vw, 700px" : undefined}
                instagram={!!permalinkInstagram(n.url_externa)}
              />
              {n.url_externa && (
                <div className={styles.badgeExterno}>{permalinkInstagram(n.url_externa) ? "Instagram" : "Nota de prensa"}</div>
              )}
              {n.epigrafe && !n.url_externa && <div className={styles.epigrafe}>{n.epigrafe}</div>}
            </div>
            <div className={styles.content}>
              <span className={styles.date}>
                {new Date(n.creado_en).toLocaleDateString()}
              </span>
              <h2>{n.titulo}</h2>
              <p>{n.texto.substring(0, 150)}...</p>
              <span className={styles.readMore}>
                {permalinkInstagram(n.url_externa) ? "Ver publicación →" : n.url_externa ? "Ver nota original ↗" : "Leer más →"}
              </span>
            </div>
          </article>
        ))}
      </div>

      {!noticias.length && !error && <p className={styles.estado}>Todavía no hay noticias publicadas.</p>}
      {error && <p className={styles.estado}>{error}</p>}
      {hayMas && (
        <div className={styles.verMas}>
          <Button variant="outline" onClick={cargarMas} disabled={cargandoMas}>
            {cargandoMas ? "Cargando..." : "Ver más noticias"}
          </Button>
        </div>
      )}
    </div>
  );
}