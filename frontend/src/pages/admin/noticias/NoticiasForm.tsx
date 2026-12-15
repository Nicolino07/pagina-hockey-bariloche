import { useState, useCallback, useRef } from "react";
import { crearNoticia, actualizarNoticia, eliminarNoticia, previewUrlExterna } from "../../../api/noticias.api";
import { descartarFoto, MAX_FOTOS_NOTICIA } from "../../../api/media.api";
import ImagenNoticia from "../../../components/ui/imagenNoticia/ImagenNoticia";
import SelectorFotos from "../../../components/media/SelectorFotos";
import UsoMedia from "../../../components/media/UsoMedia";
import { useNoticiasPaginadas } from "../../../hooks/useNoticiasPaginadas";
import type { Foto, Noticia } from "../../../types/noticia";
import { mensajeDeError } from "../../../utils/errores";
import Button from "../../../components/ui/button/Button";
import styles from "./NoticiasForm.module.css";
import { dominioDe, urlHttpSegura } from "../../../utils/urlSegura";
import { permalinkInstagram } from "../../../utils/instagram";

// Cuántas noticias trae la tabla de gestión por tanda (las más recientes
// primero); «Ver más» trae las siguientes, hasta la más vieja.
const NOTICIAS_POR_TANDA = 20;

const FORM_VACIO = { titulo: "", epigrafe: "", texto: "", url_externa: "", creado_por: "Admin Local" };

/** "AAAA-MM-DD" de una fecha, en la hora de quien edita. */
function aIso(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Vencimiento por defecto de una noticia fijada: dentro de un mes. */
function fechaEnUnMes(): string {
  const hoy = new Date();
  const enUnMes = new Date(hoy.getFullYear(), hoy.getMonth() + 1, hoy.getDate());
  // El 31/1 + un mes no existe: queda el último día de febrero.
  if (enUnMes.getDate() !== hoy.getDate()) enUnMes.setDate(0);
  return aIso(enUnMes);
}

/** "2027-01-15" → "15/01/2027" (sin pasar por Date, que la movería de día por la zona horaria). */
function fechaCorta(iso: string): string {
  const [a, m, d] = iso.split("-");
  return `${d}/${m}/${a}`;
}

/** Dónde se ve la noticia: destacada en el listado y fijada en portada. */
type Ubicacion = { destacada: boolean; fijada: boolean; fijadaHasta: string; sinVencimiento: boolean };

const ubicacionVacia = (): Ubicacion => ({ destacada: false, fijada: false, fijadaHasta: fechaEnUnMes(), sinVencimiento: false });

export default function Noticias() {
  const {
    noticias,
    setNoticias,
    hayMas,
    cargando: cargandoLista,
    cargandoMas,
    error: errorLista,
    cargarMas,
    recargar,
  } = useNoticiasPaginadas(NOTICIAS_POR_TANDA);
  const [loading, setLoading] = useState(false);
  const [form, setForm] = useState(FORM_VACIO);
  const [ubicacion, setUbicacion] = useState<Ubicacion>(ubicacionVacia);
  // La noticia que se está editando; null = alta de una nueva.
  const [editando, setEditando] = useState<Noticia | null>(null);
  const seccionForm = useRef<HTMLElement>(null);

  // Estado para el modo "nota externa"
  const [urlPreview, setUrlPreview] = useState("");
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [errorPreview, setErrorPreview] = useState<string | null>(null);
  const [modoExterno, setModoExterno] = useState(false);

  // Fotos ya subidas al servidor, en orden: la primera es la principal.
  const [fotos, setFotos] = useState<Foto[]>([]);
  const [subiendoFotos, setSubiendoFotos] = useState(false);
  // Por qué la nota externa no trajo foto (si no la trajo).
  const [avisoFotoExterna, setAvisoFotoExterna] = useState<string | null>(null);
  // Cambia después de subir o borrar: el indicador de espacio se vuelve a consultar.
  const [versionUso, setVersionUso] = useState(0);
  const refrescarUso = useCallback(() => setVersionUso(v => v + 1), []);

  const handleInput = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    setForm({ ...form, [e.target.name]: e.target.value });
  };

  /**
   * Lee la nota externa. Si trae foto, el servidor ya la descargó y la guardó:
   * entra como foto principal, igual que si la hubiera subido el editor.
   */
  const handleCargarPreview = async () => {
    if (!urlPreview.trim()) return;
    // Instagram no deja leer nada sin login: la vista previa nunca trae datos y
    // completaba el título con "Instagram". Se toma el link directo.
    if (permalinkInstagram(urlPreview)) {
      setForm(f => ({ ...f, url_externa: urlPreview.trim() }));
      setErrorPreview(null);
      setAvisoFotoExterna(null);
      return;
    }
    setLoadingPreview(true);
    setErrorPreview(null);
    setAvisoFotoExterna(null);
    try {
      const data = await previewUrlExterna(urlPreview.trim());
      setForm(f => ({
        ...f,
        titulo: data.titulo || f.titulo,
        texto: data.descripcion || f.texto,
        url_externa: urlPreview.trim(),
      }));
      const fotoNota = data.foto;
      if (fotoNota) {
        if (fotos.length < MAX_FOTOS_NOTICIA) {
          setFotos(prev => [fotoNota, ...prev]);
        } else {
          descartarFoto(fotoNota.id_media).catch(() => {});
          setAvisoFotoExterna(`La nota trae foto, pero ya hay ${MAX_FOTOS_NOTICIA}. Quitá una y volvé a cargar la vista previa.`);
        }
        refrescarUso();
      } else {
        setAvisoFotoExterna(data.aviso_foto || "La nota no trae foto: subila a mano.");
      }
    } catch (err) {
      // El enlace se guarda igual: antes, si la vista previa fallaba (lo
      // habitual con Instagram), la noticia quedaba sin su link.
      if (urlHttpSegura(urlPreview.trim())) {
        setForm(f => ({ ...f, url_externa: urlPreview.trim() }));
      }
      setErrorPreview(
        mensajeDeError(err, "No se pudo obtener la vista previa.") +
        " Podés completar los datos y subir la foto a mano."
      );
    } finally {
      setLoadingPreview(false);
    }
  };

  /** Deja el formulario vacío, listo para una noticia nueva. */
  const limpiarFormulario = () => {
    setForm(FORM_VACIO);
    setUbicacion(ubicacionVacia());
    setFotos([]);
    setUrlPreview("");
    setErrorPreview(null);
    setAvisoFotoExterna(null);
    setModoExterno(false);
    setEditando(null);
  };

  /** Carga una noticia en el formulario para editarla. */
  const handleEditar = (n: Noticia) => {
    setEditando(n);
    setForm({
      titulo: n.titulo,
      epigrafe: n.epigrafe || "",
      texto: n.texto,
      url_externa: n.url_externa || "",
      creado_por: n.creado_por || "",
    });
    setUbicacion({
      destacada: n.destacada,
      fijada: n.fijada,
      fijadaHasta: n.fijada && n.fijada_hasta ? n.fijada_hasta : fechaEnUnMes(),
      sinVencimiento: n.fijada && !n.fijada_hasta,
    });
    setFotos(n.fotos || []);
    setModoExterno(!!n.url_externa);
    setUrlPreview(n.url_externa || "");
    setErrorPreview(null);
    setAvisoFotoExterna(
      !n.fotos?.length && n.imagen_url
        ? `Esta noticia muestra una foto enlazada desde ${dominioDe(n.imagen_url) ?? "otro sitio"}, que puede dejar de verse. Subila acá para reemplazarla.`
        : null
    );
    seccionForm.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  /**
   * Sale de la edición sin guardar. Las fotos subidas mientras tanto, que no
   * llegaron a la noticia, se descartan; las que ya tenía quedan como estaban.
   */
  const handleCancelarEdicion = () => {
    const originales = new Set(editando?.fotos?.map(f => f.id_media));
    fotos
      .filter(f => !originales.has(f.id_media))
      .forEach(f => descartarFoto(f.id_media).catch(() => {}));
    limpiarFormulario();
    refrescarUso();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    const fotosIds = fotos.map(f => f.id_media);
    // Si pegaron el link y no tocaron "Cargar vista previa", se usa igual.
    const urlExterna = form.url_externa
      || (modoExterno && urlHttpSegura(urlPreview.trim()) ? urlPreview.trim() : "");
    const datosUbicacion = {
      destacada: ubicacion.destacada,
      fijada: ubicacion.fijada,
      fijada_hasta: ubicacion.fijada && !ubicacion.sinVencimiento ? ubicacion.fijadaHasta : null,
    };
    // Fijar o desfijar cambia el orden (y puede desfijar otra): se recarga la
    // tabla. Si no, se actualiza en el lugar: volver a pedirla la dejaría en la
    // primera tanda y perdería de vista la noticia editada si era vieja.
    const cambiaElOrden = ubicacion.fijada || !!editando?.fijada;
    try {
      if (editando) {
        // Sin creado_por: el autor no cambia al editar.
        const editada = await actualizarNoticia(editando.id_noticia, {
          titulo: form.titulo,
          texto: form.texto,
          epigrafe: form.epigrafe || null,
          url_externa: urlExterna || null,
          fotos: fotosIds,
          ...datosUbicacion,
        });
        if (!cambiaElOrden) setNoticias(prev => prev.map(n => (n.id_noticia === editada.id_noticia ? editada : n)));
      } else {
        const nueva = await crearNoticia({ ...form, url_externa: urlExterna || null, fotos: fotosIds, ...datosUbicacion });
        if (!cambiaElOrden) setNoticias(prev => [nueva, ...prev]);
      }
      if (cambiaElOrden) recargar();
      const eraEdicion = !!editando;
      limpiarFormulario();
      refrescarUso();
      alert(eraEdicion ? "Cambios guardados" : "Noticia publicada correctamente");
    } catch (error) {
      alert(mensajeDeError(error, editando ? "Error al guardar los cambios" : "Error al publicar"));
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: number) => {
    if (confirm("¿Eliminar esta noticia? Se borran también sus fotos y no se puede deshacer.")) {
      try {
        await eliminarNoticia(id);
      } catch (error) {
        alert(mensajeDeError(error, "No se pudo eliminar la noticia."));
        return;
      }
      if (editando?.id_noticia === id) limpiarFormulario();
      setNoticias(prev => prev.filter(n => n.id_noticia !== id));
      refrescarUso();
    }
  };

  /** La saca de la portada sin abrir la edición. */
  const handleDesfijar = async (n: Noticia) => {
    try {
      await actualizarNoticia(n.id_noticia, { fijada: false });
    } catch (error) {
      alert(mensajeDeError(error, "No se pudo desfijar la noticia."));
      return;
    }
    if (editando?.id_noticia === n.id_noticia) setUbicacion(u => ({ ...u, fijada: false }));
    recargar();
  };

  // La fijada va primera en la tabla: siempre está cargada.
  const otraFijada = noticias.find(n => n.fijada && n.id_noticia !== editando?.id_noticia);

  // Instagram no comparte la foto del post. La miniatura es opcional: sin
  // ella, el home y el listado muestran el recuadro de Instagram.
  const esInstagram = !!permalinkInstagram(form.url_externa || (modoExterno ? urlPreview : ""));

  return (
    <div className={styles.adminWrapper}>
      <section className={styles.formSection} ref={seccionForm}>
        <h2>{editando ? "✏️ Editar noticia" : "🗞️ Nueva Noticia"}</h2>
        {editando && (
          <p className={styles.editandoAviso}>
            Editando «{editando.titulo}». Los cambios, incluidas las fotos que quites, se aplican al guardar.
          </p>
        )}

        <UsoMedia actualizar={versionUso} />

        {/* Toggle modo externo */}
        <div className={styles.modoToggle}>
          <button
            type="button"
            className={`${styles.modoBtn} ${!modoExterno ? styles.modoBtnActivo : ""}`}
            onClick={() => setModoExterno(false)}
          >
            Noticia propia
          </button>
          <button
            type="button"
            className={`${styles.modoBtn} ${modoExterno ? styles.modoBtnActivo : ""}`}
            onClick={() => setModoExterno(true)}
          >
            Compartir nota externa
          </button>
        </div>

        {/* Sección de carga desde URL externa */}
        {modoExterno && (
          <div className={styles.urlExternaBox}>
            <label className={styles.urlExternaLabel}>URL de la nota</label>
            <div className={styles.urlExternaRow}>
              <input
                className={styles.urlExternaInput}
                type="url"
                value={urlPreview}
                onChange={e => setUrlPreview(e.target.value)}
                placeholder="https://www.diario.com/nota-hockey..."
              />
              <Button type="button" onClick={handleCargarPreview} disabled={loadingPreview || !urlPreview.trim()}>
                {loadingPreview ? "Cargando..." : permalinkInstagram(urlPreview) ? "Usar este link" : "Cargar vista previa"}
              </Button>
            </div>
            {permalinkInstagram(urlPreview) && (
              <p className={styles.avisoInstagram}>
                📷 <strong>Publicación de Instagram.</strong> Se va a ver dentro de la noticia, con su
                foto, carrusel o video. Instagram no comparte la foto para la miniatura: si querés
                una, <strong>subí la foto original o una captura</strong> en «Fotos».
              </p>
            )}
            {errorPreview && <p className={styles.urlExternaError}>{errorPreview}</p>}
          </div>
        )}

        <form onSubmit={handleSubmit} className={styles.newsForm}>
          <div className={styles.inputGroup}>
            <label>Título</label>
            <input name="titulo" value={form.titulo} onChange={handleInput} required placeholder="Ej: Torneo relámpago en el Nahuel Huapi" />
          </div>

          <div className={styles.inputGroup}>
            <label>Fotos ({fotos.length}/{MAX_FOTOS_NOTICIA})</label>
            <SelectorFotos
              fotos={fotos}
              setFotos={setFotos}
              onSubida={refrescarUso}
              onSubiendo={setSubiendoFotos}
              idsGuardados={editando?.fotos?.map(f => f.id_media)}
            />
            <small className={styles.ayudaCampo}>
              <strong>La primera es la principal</strong>: se ve grande y es la miniatura de la noticia.
              Usá las flechas para cambiar el orden.
            </small>
            {avisoFotoExterna && <small className={styles.avisoCampo}>⚠️ {avisoFotoExterna}</small>}
            {esInstagram && fotos.length === 0 && (
              <small className={styles.ayudaCampo}>
                Opcional: sin foto, en el home y en el listado se muestra un recuadro «Ver publicación de Instagram».
              </small>
            )}
          </div>

          <div className={styles.inputGroup}>
            <label>Epígrafe (Pie de foto)</label>
            <input name="epigrafe" value={form.epigrafe} onChange={handleInput} placeholder="Ej: Equipo local festejando" />
          </div>

          <div className={styles.inputGroup}>
            <label>{modoExterno ? "Descripción / Copete" : "Contenido de la Noticia"}</label>
            <textarea name="texto" value={form.texto} onChange={handleInput} required rows={5} placeholder="Escribe aquí los detalles..." />
          </div>

          <fieldset className={styles.ubicacion}>
            <legend>Ubicación en el sitio</legend>
            <label className={styles.opcion}>
              <input
                type="checkbox"
                checked={ubicacion.destacada}
                onChange={e => setUbicacion(u => ({ ...u, destacada: e.target.checked }))}
              />
              <span>⭐ <strong>Destacar</strong>: se ve más grande en el listado de noticias.</span>
            </label>
            <label className={styles.opcion}>
              <input
                type="checkbox"
                checked={ubicacion.fijada}
                onChange={e => setUbicacion(u => ({ ...u, fijada: e.target.checked }))}
              />
              <span>📌 <strong>Fijar en portada</strong>: va primera en el inicio y en el listado.</span>
            </label>
            {ubicacion.fijada && (
              <div className={styles.fijacion}>
                <label className={styles.opcion}>
                  <span>Hasta el</span>
                  <input
                    type="date"
                    className={styles.fechaFijada}
                    value={ubicacion.fijadaHasta}
                    min={aIso(new Date())}
                    required={!ubicacion.sinVencimiento}
                    disabled={ubicacion.sinVencimiento}
                    onChange={e => setUbicacion(u => ({ ...u, fijadaHasta: e.target.value }))}
                  />
                  <span className={styles.ayudaCampo}>(inclusive)</span>
                </label>
                <label className={styles.opcion}>
                  <input
                    type="checkbox"
                    checked={ubicacion.sinVencimiento}
                    onChange={e => setUbicacion(u => ({ ...u, sinVencimiento: e.target.checked }))}
                  />
                  <span>Tiempo indefinido (hasta que alguien la desfije)</span>
                </label>
                {otraFijada && (
                  <small className={styles.avisoCampo}>
                    ⚠️ Ahora está fijada «{otraFijada.titulo}». Al guardar, deja de estarlo: hay una sola fijada.
                  </small>
                )}
              </div>
            )}
          </fieldset>

          <div className={styles.accionesForm}>
            <Button variant="primary" type="submit" disabled={loading || subiendoFotos}>
              {loading
                ? "Guardando..."
                : subiendoFotos
                  ? "Esperando las fotos…"
                  : editando ? "Guardar cambios" : "Publicar Noticia"}
            </Button>
            {editando && (
              <Button variant="secondary" type="button" onClick={handleCancelarEdicion} disabled={loading}>
                Cancelar
              </Button>
            )}
          </div>
        </form>
      </section>

      <section className={styles.previewSection}>
        <h2>👁️ Vista Previa</h2>
        <div className={styles.previewCard}>
          {fotos[0] && <ImagenNoticia foto={fotos[0]} alt="Foto principal" className={styles.previewFotoPrincipal} prioridad sizes="480px" />}
          {fotos.length > 1 && (
            <div className={styles.previewGaleria}>
              {fotos.slice(1).map((foto, i) => (
                <img
                  key={foto.id_media}
                  src={foto.variantes[0]?.url || foto.url}
                  alt={`Foto ${i + 2}`}
                  className={styles.previewFotoSecundaria}
                  style={{ aspectRatio: `${foto.ancho} / ${foto.alto}` }}
                />
              ))}
            </div>
          )}
          <div className={styles.previewContent}>
            {form.url_externa && (
              <span className={styles.previewBadge}>Nota de prensa</span>
            )}
            <h3>{form.titulo || "Título de la noticia"}</h3>
            <p>{form.texto || "Aquí se verá el contenido..."}</p>
            {form.epigrafe && <small className={styles.previewEpigrafe}>{form.epigrafe}</small>}
            {urlHttpSegura(form.url_externa) && (
              <a href={urlHttpSegura(form.url_externa) ?? undefined} target="_blank" rel="noopener noreferrer" className={styles.previewLinkExterno}>
                Ver nota original →
              </a>
            )}
          </div>
        </div>
      </section>

      <section className={styles.listSection}>
        <h2>Gestión de Noticias</h2>
        <table className={styles.adminTable}>
          <thead>
            <tr>
              <th>Título</th>
              <th>Fecha</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {noticias.map((n) => (
              <tr key={n.id_noticia} className={editando?.id_noticia === n.id_noticia ? styles.filaEditando : undefined}>
                <td>
                  {n.fijada && (
                    <span className={styles.badgeFijada}>
                      📌 Fijada{n.fijada_hasta ? ` hasta el ${fechaCorta(n.fijada_hasta)}` : " sin vencimiento"}
                    </span>
                  )}
                  {n.destacada && <span className={styles.badgeDestacada}>⭐ Destacada</span>}
                  {n.url_externa && (
                    <span className={styles.badgeExterno}>{permalinkInstagram(n.url_externa) ? "Instagram" : "Prensa"}</span>
                  )}
                  {n.titulo}
                </td>
                <td>{new Date(n.creado_en).toLocaleDateString()}</td>
                <td className={styles.accionesFila}>
                  <button onClick={() => handleEditar(n)} className={styles.editBtn}>✏️ Editar</button>
                  {n.fijada && (
                    <button onClick={() => handleDesfijar(n)} className={styles.editBtn}>📌 Desfijar</button>
                  )}
                  <button onClick={() => handleDelete(n.id_noticia)} className={styles.deleteBtn}>🗑️ Borrar</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {cargandoLista && <p className={styles.estadoLista}>Cargando noticias...</p>}
        {!cargandoLista && !noticias.length && !errorLista && (
          <p className={styles.estadoLista}>Todavía no hay noticias.</p>
        )}
        {errorLista && <p className={styles.estadoLista}>{errorLista}</p>}
        {hayMas && (
          <div className={styles.verMas}>
            <Button variant="outline" type="button" onClick={cargarMas} disabled={cargandoMas}>
              {cargandoMas ? "Cargando..." : "Ver más noticias"}
            </Button>
          </div>
        )}
      </section>
    </div>
  );
}
