// pages/noticias/NoticiaDetalle.tsx
import { useEffect, useMemo, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { obtenerNoticiaPorId } from "../../../api/noticias.api";
import Button from "../../../components/ui/button/Button";
import CarruselFotos from "../../../components/ui/carruselFotos/CarruselFotos";
import type { ItemCarrusel } from "../../../components/ui/carruselFotos/CarruselFotos";
import EmbedInstagram from "../../../components/ui/embedInstagram/EmbedInstagram";
import { urlAbsoluta, useSeo } from "../../../hooks/useSeo";
import type { Noticia } from "../../../types/noticia";
import { permalinkInstagram } from "../../../utils/instagram";
import { dominioDe, urlHttpSegura } from "../../../utils/urlSegura";
import styles from "./NoticiaDetalle.module.css";

/**
 * Página pública de detalle de una noticia.
 *
 * Carga la noticia por su ID y muestra título, fotos (en carrusel), epígrafe y
 * el texto separado en párrafos.
 *
 * - Nota de otro sitio (diario, Facebook): ya no redirige. Se ve acá, con su
 *   foto y su copete, y un botón «Leer la nota completa en <sitio> ↗» que abre
 *   en una pestaña nueva, para que el visitante no se vaya del sitio. Sirve
 *   también para los links compartidos: abrir una pestaña sola al entrar lo
 *   bloquean los navegadores.
 * - Publicación de Instagram: el post se ve insertado en vez de las fotos.
 */
export default function NoticiaDetalle() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [noticia, setNoticia] = useState<Noticia | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!id) return;

    const cargarData = async () => {
      try {
        setNoticia(await obtenerNoticiaPorId(id));
      } catch (error) {
        console.error("Error cargando noticia:", error);
      } finally {
        setLoading(false);
      }
    };

    cargarData();
  }, [id]);

  // Resumen corto para la meta description y las previsualizaciones en redes.
  const resumen: string = noticia
    ? (noticia.epigrafe || String(noticia.texto || "").replace(/\s+/g, " ").trim()).slice(0, 160)
    : "Noticias del hockey sobre pista de Bariloche y Lagos del Sur.";

  // Todas las fotos, para los buscadores: las subidas o el enlace viejo.
  const imagenesSeo = useMemo(() => {
    if (!noticia) return [];
    const urls = noticia.fotos?.length
      ? noticia.fotos.map(f => f.url)
      : (noticia.imagen_url ? [noticia.imagen_url] : []);
    return urls.map(urlAbsoluta);
  }, [noticia]);

  const jsonLd = useMemo(
    () =>
      noticia
        ? {
            "@context": "https://schema.org",
            "@type": "NewsArticle",
            headline: noticia.titulo,
            description: resumen,
            image: imagenesSeo.length ? imagenesSeo : undefined,
            datePublished: noticia.creado_en,
            dateModified: noticia.actualizado_en || noticia.creado_en,
            publisher: {
              "@type": "Organization",
              name: "Asociación de Hockey Bariloche y Lagos del Sur",
              logo: {
                "@type": "ImageObject",
                url: "https://hockeybariloche.com.ar/logoAHBLS.png",
              },
            },
          }
        : null,
    [noticia, resumen, imagenesSeo]
  );

  useSeo({
    title: noticia ? noticia.titulo : "Noticia",
    description: resumen,
    image: imagenesSeo[0],
    type: "article",
    // Sin noticia cargada no hay nada que indexar.
    noIndex: !noticia,
    jsonLd,
  });

  if (loading) return <div className={styles.loading}>Cargando...</div>;
  if (!noticia) return <div>Noticia no encontrada</div>;

  // Publicación de Instagram: se muestra insertada en vez de las fotos.
  const instagram = permalinkInstagram(noticia.url_externa);
  // Nota de otro sitio (diario, Facebook, etc.): enlace a la original.
  const notaExterna = instagram ? null : urlHttpSegura(noticia.url_externa);

  // Fotos subidas (con sus versiones) o, en las noticias viejas, el enlace.
  const galeria: ItemCarrusel[] = noticia.fotos?.length
    ? noticia.fotos.map(foto => ({ foto, src: foto.url }))
    : (noticia.imagen_url ? [{ src: noticia.imagen_url }] : []);

  return (
    <div className={styles.container}>
      <Button variant="secondary" onClick={() => window.history.length > 1 ? navigate(-1) : navigate("/noticias")} className={styles.backBtn}>
        ← Volver
      </Button>

      <article className={styles.article}>
        <header className={styles.header}>
          <span className={styles.date}>
            Publicado el {new Date(noticia.creado_en).toLocaleDateString()}
          </span>
          <h1>{noticia.titulo}</h1>
        </header>

        {instagram ? (
          // El post trae su propia foto o video: la foto subida es solo la
          // miniatura del home y del listado.
          <EmbedInstagram permalink={instagram} />
        ) : (
          <figure className={styles.mainImage}>
            {/* Una sola caja: las fotos pasan solas, empezando por la principal.
                Sin fotos, la imagen genérica. */}
            <CarruselFotos items={galeria.length ? galeria : [{ src: "" }]} alt={noticia.titulo} />
            {noticia.epigrafe && <figcaption>{noticia.epigrafe}</figcaption>}
          </figure>
        )}

        <div className={styles.content}>
          {/* El texto de la noticia separado por párrafos */}
          {noticia.texto.split('\n').map((parrafo: string, i: number) => (
            <p key={i}>{parrafo}</p>
          ))}
          {instagram && (
            <p>
              <a href={instagram} target="_blank" rel="noopener noreferrer" className={styles.enlaceOriginal}>
                Ver la publicación en Instagram ↗
              </a>
            </p>
          )}
          {notaExterna && (
            <p>
              <a href={notaExterna} target="_blank" rel="noopener noreferrer" className={styles.botonNotaOriginal}>
                Leer la nota completa en {dominioDe(notaExterna)} ↗
              </a>
            </p>
          )}
        </div>
      </article>
    </div>
  );
}
