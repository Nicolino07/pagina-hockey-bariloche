import { useEffect, useRef, useState } from "react";
import type { Dispatch, SetStateAction } from "react";
import { descartarFoto, MAX_BYTES_FOTO, MAX_FOTOS_NOTICIA, subirFoto } from "../../api/media.api";
import { mensajeDeError } from "../../utils/errores";
import type { Foto } from "../../types/noticia";
import styles from "./Media.module.css";

// HEIC por tipo y por extensión: algunos navegadores no le ponen tipo.
const ACEPTA = "image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif";

type Subida = {
  clave: string;
  nombre: string;
  /** Vista previa local mientras sube (un HEIC puede no verse fuera de Safari). */
  vistaLocal: string;
  progreso: number;
  error?: string;
};

type Props = {
  fotos: Foto[];
  setFotos: Dispatch<SetStateAction<Foto[]>>;
  /** Se llama después de cada subida, para refrescar el indicador de espacio. */
  onSubida?: () => void;
  /** Avisa si hay fotos subiendo: mientras tanto no se debería guardar la noticia. */
  onSubiendo?: (subiendo: boolean) => void;
  /**
   * Fotos que ya están guardadas en la noticia (al editar). Al quitarlas no se
   * descartan en el momento: se borran recién al guardar los cambios, así
   * "Cancelar" deja la noticia como estaba.
   */
  idsGuardados?: string[];
};

function megas(bytes: number): string {
  return `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
}

/**
 * Fotos de una noticia: subir (hasta 4), ordenar y quitar.
 *
 * Cada foto se sube apenas se elige: el servidor la valida y la optimiza, y
 * queda lista para guardarse con la noticia. Se suben de a una, en el orden
 * elegido. La primera de la lista es la principal (la miniatura y la que se
 * comparte en redes).
 */
export default function SelectorFotos({ fotos, setFotos, onSubida, onSubiendo, idsGuardados = [] }: Props) {
  const [subidas, setSubidas] = useState<Subida[]>([]);
  const [aviso, setAviso] = useState<string | null>(null);
  const [arrastrando, setArrastrando] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const enCurso = subidas.filter(s => !s.error).length;
  const libres = MAX_FOTOS_NOTICIA - fotos.length - enCurso;

  useEffect(() => {
    onSubiendo?.(enCurso > 0);
  }, [enCurso, onSubiendo]);

  // Las vistas previas locales ocupan memoria hasta que se liberan.
  useEffect(() => () => subidas.forEach(s => URL.revokeObjectURL(s.vistaLocal)), []); // eslint-disable-line react-hooks/exhaustive-deps

  const actualizar = (clave: string, cambios: Partial<Subida>) =>
    setSubidas(prev => prev.map(s => (s.clave === clave ? { ...s, ...cambios } : s)));

  const quitarSubida = (clave: string) =>
    setSubidas(prev => {
      const item = prev.find(s => s.clave === clave);
      if (item) URL.revokeObjectURL(item.vistaLocal);
      return prev.filter(s => s.clave !== clave);
    });

  const agregar = async (lista: FileList | File[]) => {
    setAviso(null);
    let archivos = Array.from(lista);
    if (archivos.length > libres) {
      setAviso(
        libres > 0
          ? `Se admiten hasta ${MAX_FOTOS_NOTICIA} fotos: se agregan solo las primeras ${libres}.`
          : `Ya hay ${MAX_FOTOS_NOTICIA} fotos. Quitá alguna para agregar otra.`
      );
      archivos = archivos.slice(0, Math.max(libres, 0));
    }

    const nuevas = archivos.map(archivo => ({
      archivo,
      subida: {
        clave: `${Date.now()}-${Math.random()}`,
        nombre: archivo.name,
        vistaLocal: URL.createObjectURL(archivo),
        progreso: 0,
        error: archivo.size > MAX_BYTES_FOTO
          ? `Pesa ${megas(archivo.size)}; el máximo es ${megas(MAX_BYTES_FOTO)}.`
          : undefined,
      } as Subida,
    }));
    setSubidas(prev => [...prev, ...nuevas.map(n => n.subida)]);

    // De a una: el servidor igual las procesa en fila, y así el orden se respeta.
    for (const { archivo, subida: item } of nuevas) {
      if (item.error) continue;
      try {
        const foto = await subirFoto(archivo, p => actualizar(item.clave, { progreso: p }));
        setFotos(prev => [...prev, foto]);
        quitarSubida(item.clave);
        onSubida?.();
      } catch (err) {
        actualizar(item.clave, { error: mensajeDeError(err, "No se pudo subir la foto.") });
      }
    }
  };

  const mover = (indice: number, salto: -1 | 1) =>
    setFotos(prev => {
      const destino = indice + salto;
      if (destino < 0 || destino >= prev.length) return prev;
      const copia = [...prev];
      [copia[indice], copia[destino]] = [copia[destino], copia[indice]];
      return copia;
    });

  const quitar = (foto: Foto) => {
    setFotos(prev => prev.filter(f => f.id_media !== foto.id_media));
    // Ya guardada en la noticia: se borra al guardar los cambios.
    if (idsGuardados.includes(foto.id_media)) return;
    // Todavía no está en ninguna noticia guardada: se descarta en el servidor.
    // Si falla, la limpieza nocturna la borra igual.
    descartarFoto(foto.id_media).then(() => onSubida?.()).catch(() => {});
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setArrastrando(false);
    if (e.dataTransfer.files?.length) agregar(e.dataTransfer.files);
  };

  return (
    <div className={styles.selector}>
      {(fotos.length > 0 || subidas.length > 0) && (
        <ul className={styles.grilla}>
          {fotos.map((foto, i) => (
            <li key={foto.id_media} className={styles.item}>
              <img
                src={foto.variantes[0]?.url || foto.url}
                alt={`Foto ${i + 1}`}
                className={styles.miniatura}
                // La proporción ya se sabe: el lugar queda reservado antes de que cargue.
                style={{ aspectRatio: `${foto.ancho} / ${foto.alto}` }}
              />
              {i === 0 && <span className={styles.principal}>Principal</span>}
              <div className={styles.acciones}>
                <button type="button" onClick={() => mover(i, -1)} disabled={i === 0} aria-label="Mover antes">←</button>
                <button type="button" onClick={() => mover(i, 1)} disabled={i === fotos.length - 1} aria-label="Mover después">→</button>
                <button type="button" onClick={() => quitar(foto)} className={styles.quitar} aria-label="Quitar foto">✕</button>
              </div>
            </li>
          ))}
          {subidas.map(s => (
            <li key={s.clave} className={`${styles.item} ${styles.itemSubida} ${s.error ? styles.itemError : ""}`}>
              <img
                src={s.vistaLocal}
                alt={s.nombre}
                className={styles.miniatura}
                onError={e => { e.currentTarget.style.visibility = "hidden"; }}
              />
              {s.error ? (
                <div className={styles.estado}>
                  <span>{s.error}</span>
                  <button type="button" onClick={() => quitarSubida(s.clave)}>Quitar</button>
                </div>
              ) : (
                <div className={styles.estado}>
                  <span>{s.progreso < 100 ? `Subiendo… ${s.progreso} %` : "Optimizando…"}</span>
                  <progress max={100} value={s.progreso} />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      {libres > 0 && (
        <label
          className={`${styles.zona} ${arrastrando ? styles.zonaActiva : ""}`}
          onDragOver={e => { e.preventDefault(); setArrastrando(true); }}
          onDragLeave={() => setArrastrando(false)}
          onDrop={onDrop}
        >
          <input
            ref={input}
            type="file"
            accept={ACEPTA}
            multiple
            hidden
            onChange={e => {
              if (e.target.files?.length) agregar(e.target.files);
              e.target.value = ""; // permite volver a elegir el mismo archivo
            }}
          />
          <strong>📷 Elegir fotos</strong>
          <span>Arrastralas hasta acá</span>
          <span>JPG, PNG, WebP o HEIC · hasta {megas(MAX_BYTES_FOTO)} cada una</span>
          <span>Quedan {libres} de {MAX_FOTOS_NOTICIA}.</span>
        </label>
      )}

      {aviso && <small className={styles.aviso}>{aviso}</small>}
    </div>
  );
}
