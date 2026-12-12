import { useEffect, useState } from "react";
import { obtenerUsoMedia } from "../../api/media.api";
import type { UsoMedia as Uso } from "../../types/noticia";
import styles from "./Media.module.css";

type Props = {
  /** Cambiar este número vuelve a consultar el uso (después de subir o borrar). */
  actualizar?: number;
};

/**
 * Espacio usado por las fotos de la página: "1,2 GB de 5 GB" con una barra, y
 * un aviso desde el 80 %. Si no se puede consultar, no muestra nada: no es
 * motivo para trabar el formulario.
 */
export default function UsoMedia({ actualizar = 0 }: Props) {
  const [uso, setUso] = useState<Uso | null>(null);

  useEffect(() => {
    obtenerUsoMedia().then(setUso).catch(() => setUso(null));
  }, [actualizar]);

  if (!uso) return null;

  const porcentaje = Math.min(uso.porcentaje, 100);
  const lleno = uso.porcentaje >= 100;

  return (
    <div className={styles.uso}>
      <div className={styles.usoTexto}>
        <span>Espacio para fotos</span>
        <strong>{uso.texto}</strong>
      </div>
      <div
        className={styles.barra}
        role="progressbar"
        aria-valuenow={Math.round(porcentaje)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Espacio usado por las fotos"
      >
        <div
          className={`${styles.barraUsada} ${uso.aviso ? styles.barraAviso : ""}`}
          style={{ width: `${porcentaje}%` }}
        />
      </div>
      {uso.aviso && (
        <small className={styles.aviso}>
          {lleno
            ? "No queda espacio para fotos. Borrá noticias viejas o pedí que amplíen el límite."
            : `Queda poco espacio para fotos (${uso.porcentaje.toLocaleString("es-AR")} % usado). Borrá noticias viejas o pedí que amplíen el límite.`}
        </small>
      )}
    </div>
  );
}
