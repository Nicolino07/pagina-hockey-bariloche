import { useEffect, useRef } from "react";
import styles from "./EmbedInstagram.module.css";

declare global {
  interface Window {
    instgrm?: { Embeds: { process: () => void } };
  }
}

const SCRIPT_INSTAGRAM = "https://www.instagram.com/embed.js";
let cargaDelScript: Promise<void> | null = null;

/** Carga el script de Instagram una sola vez por página. */
function cargarScript(): Promise<void> {
  if (window.instgrm) return Promise.resolve();
  if (!cargaDelScript) {
    cargaDelScript = new Promise((resolver, rechazar) => {
      const script = document.createElement("script");
      script.src = SCRIPT_INSTAGRAM;
      script.async = true;
      script.onload = () => resolver();
      script.onerror = () => {
        cargaDelScript = null;
        rechazar(new Error("No cargó el script de Instagram"));
      };
      document.body.appendChild(script);
    });
  }
  return cargaDelScript;
}

type Props = {
  /** Enlace canónico de la publicación (ver utils/instagram.ts). */
  permalink: string;
};

/**
 * Publicación de Instagram insertada en la página, con el mecanismo oficial
 * de Instagram (sin cuenta ni permisos): foto, carrusel o video reproducible.
 *
 * El script de Instagram reemplaza el `blockquote` por un iframe. Por eso el
 * blockquote se arma a mano dentro de un contenedor que React no toca: si lo
 * manejara React, al reemplazarlo el script lo dejaría con un nodo que ya no
 * existe.
 *
 * Si el script no carga (un bloqueador de anuncios, por ejemplo), queda
 * visible el enlace a la publicación.
 */
export default function EmbedInstagram({ permalink }: Props) {
  const contenedor = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const nodo = contenedor.current;
    if (!nodo) return;

    const cita = document.createElement("blockquote");
    cita.className = "instagram-media";
    cita.setAttribute("data-instgrm-permalink", permalink);
    cita.setAttribute("data-instgrm-version", "14");
    cita.setAttribute("data-instgrm-captioned", "");
    const enlace = document.createElement("a");
    enlace.href = permalink;
    enlace.target = "_blank";
    enlace.rel = "noopener noreferrer";
    enlace.textContent = "Ver esta publicación en Instagram";
    cita.appendChild(enlace);
    nodo.replaceChildren(cita);

    cargarScript()
      .then(() => window.instgrm?.Embeds.process())
      .catch(() => { /* queda el enlace */ });

    return () => nodo.replaceChildren();
  }, [permalink]);

  return <div ref={contenedor} className={styles.contenedor} />;
}
