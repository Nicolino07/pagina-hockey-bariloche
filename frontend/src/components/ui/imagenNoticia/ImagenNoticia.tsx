import { useState } from "react";
import type { Foto } from "../../../types/noticia";
import styles from "./ImagenNoticia.module.css";

const PLACEHOLDER = "/placeholder-noticia.svg";

/** Qué parte de la foto queda visible al recortar: centrada a lo ancho, 30 % desde arriba. */
const POSICION_RECORTE = "50% 30%";

/**
 * Qué ancho ocupa la foto en pantalla, para que el navegador elija la versión
 * justa del `srcset`. Miniatura: tarjetas del home y del listado (a lo sumo
 * ~560 px; en celular, todo el ancho). Detalle: la columna de lectura de 850 px.
 */
const SIZES = {
  miniatura: "(max-width: 760px) 100vw, 560px",
  detalle: "(max-width: 900px) 100vw, 850px",
};

type Props = {
  /** Foto subida al servidor: se muestra con `srcset`. */
  foto?: Foto | null;
  /** URL suelta (noticias viejas con la foto enlazada de otro sitio). Se usa si no hay `foto`. */
  src?: string | null;
  alt: string;
  /** Clase para el marco (la caja de la foto), no para el `img` de adentro. */
  className?: string;
  /**
   * "miniatura" ocupa la caja que le da el contenedor (tarjetas del home y del
   * listado); "detalle" fija su propio alto para la foto grande de la nota.
   */
  variante?: "miniatura" | "detalle";
  /**
   * Carga inmediata y con prioridad: para la foto que se ve apenas abre la
   * página (portada, la destacada del listado, la principal de la nota). El
   * resto se carga recién cuando el usuario se acerca (`loading="lazy"`).
   */
  prioridad?: boolean;
  /** Ancho en pantalla, si no alcanza con el de la variante. */
  sizes?: string;
  /**
   * Es una publicación de Instagram: si no tiene foto, en vez de la imagen
   * genérica se muestra un recuadro que lo indica.
   */
  instagram?: boolean;
  /**
   * Mostrar la foto entera, con su forma, centrada en la caja (sin recortar).
   * El fondo del marco queda transparente: se ve el del contenedor. Lo usa el
   * carrusel del detalle.
   */
  entera?: boolean;
};

/**
 * Imagen de una noticia.
 *
 * En las miniaturas la foto **llena la caja y se recorta**, como en los
 * diarios deportivos: las cajas tienen proporción fija (16:9) y todas las
 * tarjetas se ven parejas. El recorte se corre hacia arriba
 * (`POSICION_RECORTE`) para no cortar caras, que en las fotos de deporte
 * suelen estar en el tercio superior.
 *
 * Las fotos subidas traen tres versiones y el navegador baja la que necesita
 * según el ancho de pantalla. Si una foto enlazada de otro sitio no carga (el
 * diario la borró o la bloquea), cae a la imagen genérica en vez de dejar el
 * ícono de imagen rota.
 */
export default function ImagenNoticia({
  foto,
  src,
  alt,
  className,
  variante = "miniatura",
  prioridad = false,
  sizes,
  instagram = false,
  entera = false,
}: Props) {
  const url = foto?.url || src || PLACEHOLDER;
  // La URL que no cargó. Se compara con la actual: si cambia la foto (otra
  // noticia), se vuelve a intentar sin tener que resetear nada.
  const [urlFallida, setUrlFallida] = useState<string | null>(null);
  const fallo = urlFallida === url;

  const marco = [
    styles.marco,
    variante === "detalle" ? styles.marcoDetalle : styles.marcoMiniatura,
    entera ? styles.marcoEntera : "",
    className || "",
  ].filter(Boolean).join(" ");

  if (instagram && !foto && !src) {
    return (
      <span className={`${marco} ${styles.sinFotoInstagram}`} role="img" aria-label={alt}>
        <span className={styles.iconoInstagram} aria-hidden="true">📷</span>
        <span>Ver publicación de Instagram</span>
      </span>
    );
  }

  const usarFoto = !!foto && !fallo;
  const urlFinal = fallo ? PLACEHOLDER : url;
  const srcSet = usarFoto ? foto.variantes.map(v => `${v.url} ${v.ancho}w`).join(", ") : undefined;
  // Las dimensiones reservan el lugar antes de que llegue la foto: la página no salta.
  const dimension = usarFoto ? foto.variantes.find(v => v.url === foto.url) : undefined;

  return (
    <span className={marco}>
      <img
        src={urlFinal}
        srcSet={srcSet}
        sizes={srcSet ? sizes || SIZES[variante] : undefined}
        width={dimension?.ancho}
        height={dimension?.alto}
        alt={alt}
        // Inline y no por clase: algunas páginas definen `object-fit` con un
        // selector más específico que le ganaría.
        style={entera
          ? { objectFit: "contain", objectPosition: "center", height: "100%" }
          : { objectFit: "cover", objectPosition: POSICION_RECORTE, height: "100%" }}
        className={styles.imagen}
        loading={prioridad ? "eager" : "lazy"}
        fetchPriority={prioridad ? "high" : undefined}
        decoding="async"
        // Algunos diarios bloquean sus fotos si el pedido dice de qué sitio
        // viene. Las fotos propias no lo necesitan.
        referrerPolicy={usarFoto ? undefined : "no-referrer"}
        onError={() => { if (urlFinal !== PLACEHOLDER) setUrlFallida(url); }}
      />
    </span>
  );
}
