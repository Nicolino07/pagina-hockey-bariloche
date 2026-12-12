import { useCallback, useEffect, useState } from "react";
import ImagenNoticia from "../imagenNoticia/ImagenNoticia";
import type { Foto } from "../../../types/noticia";
import styles from "./CarruselFotos.module.css";

/**
 * Proporción (ancho / alto) del escenario: la de la foto más vertical de la
 * nota, para que entre entera. Nunca más ancho que 16:9 (una panorámica no
 * achata el escenario) ni más alto que 9:16. El alto además tiene un tope de
 * pantalla en el CSS. Las fotos sin datos (enlaces viejos a fotos de otro
 * sitio) cuentan como 16:9.
 */
const PROPORCION_MAS_ANCHA = 16 / 9;
const PROPORCION_MAS_ALTA = 9 / 16;

function proporcionDelEscenario(items: ItemCarrusel[]): number {
  const proporciones = items.map(({ foto }) =>
    foto?.ancho && foto?.alto ? foto.ancho / foto.alto : PROPORCION_MAS_ANCHA
  );
  const masVertical = Math.min(...proporciones);
  return Math.min(PROPORCION_MAS_ANCHA, Math.max(PROPORCION_MAS_ALTA, masVertical));
}

/** Cada cuánto pasa sola a la siguiente foto. */
const INTERVALO_MS = 6_000;

export type ItemCarrusel = {
  /** Foto subida (con sus versiones). */
  foto?: Foto;
  /** URL suelta: noticias viejas con la foto enlazada de otro sitio. */
  src: string;
};

type Props = {
  items: ItemCarrusel[];
  alt: string;
};

function prefiereMenosMovimiento(): boolean {
  return typeof window !== "undefined"
    && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

/**
 * Fotos de una noticia en una sola caja grande.
 *
 * Empieza por la principal (la misma que se ve de miniatura en el home y en el
 * listado) y pasa sola a la siguiente cada 6 segundos, con un fundido. Las
 * flechas y los puntos permiten pasar a mano; tocar uno reinicia la cuenta.
 *
 * No avanza mientras el mouse está sobre la caja o se navega con el teclado
 * dentro de ella (para no cambiarle la foto a quien la está mirando), ni si el
 * sistema pide reducir el movimiento.
 *
 * Todas las fotos se montan apiladas: así la siguiente ya está cargada cuando
 * le toca y el cambio no muestra un hueco.
 *
 * Como en Unsplash: un "escenario" de tamaño fijo, a todo el ancho de la
 * columna y con fondo liso, donde cada foto se ve **entera, con su forma**,
 * centrada. No se recorta nada y la página no salta al pasar de una foto a
 * otra. El alto lo da la foto más vertical (con tope de pantalla): una nota
 * con una sola foto horizontal no tiene fondo de sobra.
 */
export default function CarruselFotos({ items, alt }: Props) {
  const [activa, setActiva] = useState(0);
  const [pausado, setPausado] = useState(false);
  // Cambia cada vez que el usuario pasa de foto: reinicia la cuenta de 6 s.
  const [reinicio, setReinicio] = useState(0);
  const total = items.length;

  const ir = useCallback((indice: number) => {
    setActiva(((indice % total) + total) % total);
    setReinicio(r => r + 1);
  }, [total]);

  useEffect(() => {
    if (total < 2 || pausado || prefiereMenosMovimiento()) return;
    const temporizador = window.setInterval(() => setActiva(a => (a + 1) % total), INTERVALO_MS);
    return () => window.clearInterval(temporizador);
  }, [total, pausado, reinicio]);

  if (total === 0) return null;
  // Si cambian las fotos (otra noticia), no quedar apuntando fuera de la lista.
  const actual = activa < total ? activa : 0;

  return (
    <div
      className={styles.carrusel}
      style={{ "--proporcion": proporcionDelEscenario(items) } as React.CSSProperties}
      role={total > 1 ? "region" : undefined}
      aria-roledescription={total > 1 ? "carrusel" : undefined}
      aria-label={total > 1 ? `Fotos de la noticia (${total})` : undefined}
      // Solo mouse: en un celular, tocar una flecha "entra" y nunca "sale", y
      // el carrusel quedaría frenado para siempre.
      onPointerEnter={e => { if (e.pointerType === "mouse") setPausado(true); }}
      onPointerLeave={e => { if (e.pointerType === "mouse") setPausado(false); }}
      // Solo teclado: un clic en una flecha también deja el foco en ella, y
      // después de pasar de foto a mano el carrusel tiene que seguir solo.
      onFocus={e => { if (e.target.matches(":focus-visible")) setPausado(true); }}
      onBlur={() => setPausado(false)}
      onKeyDown={e => {
        if (e.key === "ArrowLeft") ir(actual - 1);
        if (e.key === "ArrowRight") ir(actual + 1);
      }}
    >
      {items.map((item, i) => (
        <div
          key={item.src}
          className={`${styles.capa} ${i === actual ? styles.capaActiva : ""}`}
          aria-hidden={i !== actual}
        >
          <ImagenNoticia
            foto={item.foto}
            src={item.src}
            alt={total > 1 ? `${alt} — foto ${i + 1} de ${total}` : alt}
            variante="detalle"
            entera
            // La principal se ve apenas abre la página; las demás, después.
            prioridad={i === 0}
          />
        </div>
      ))}

      {total > 1 && (
        <>
          <button type="button" className={`${styles.flecha} ${styles.anterior}`} onClick={() => ir(actual - 1)} aria-label="Foto anterior">
            ‹
          </button>
          <button type="button" className={`${styles.flecha} ${styles.siguiente}`} onClick={() => ir(actual + 1)} aria-label="Foto siguiente">
            ›
          </button>
          <div className={styles.puntos}>
            {items.map((item, i) => (
              <button
                key={item.src}
                type="button"
                className={`${styles.punto} ${i === actual ? styles.puntoActivo : ""}`}
                onClick={() => ir(i)}
                aria-label={`Ver foto ${i + 1} de ${total}`}
                aria-current={i === actual}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
