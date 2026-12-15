/** Una versión WebP de una foto subida (para armar el `srcset`). */
export type VarianteFoto = {
  ancho: number;
  alto: number;
  url: string;
};

/** Foto subida al servidor. `url` es la versión de 1600 px (o la mayor si es más chica). */
export type Foto = {
  id_media: string;
  ancho: number;
  alto: number;
  url: string;
  /** De menor a mayor ancho. */
  variantes: VarianteFoto[];
};

export type Noticia = {
  id_noticia: number;
  titulo: string;
  texto: string;
  epigrafe?: string | null;
  url_externa?: string | null;
  creado_en: string;
  actualizado_en?: string | null;
  creado_por?: string | null;
  /** Fotos subidas, en orden: la primera es la principal. */
  fotos: Foto[];
  /** Tarjeta de 2 columnas en el listado público. */
  destacada: boolean;
  /** Si hoy está fijada: va primera en la portada y en el listado. Una sola a la vez. */
  fijada: boolean;
  /** Último día que queda fijada ("AAAA-MM-DD"); null = sin vencimiento. Solo vale con `fijada`. */
  fijada_hasta?: string | null;
  /**
   * La principal: la miniatura y la que se comparte en redes. Es la primera
   * foto subida o, en las noticias viejas, el enlace a la foto de otro sitio.
   */
  imagen_url?: string | null;
};

/** Uso de la cuota de fotos de la página. */
export type UsoMedia = {
  usado_bytes: number;
  limite_bytes: number;
  porcentaje: number;
  /** true desde el 80 %. */
  aviso: boolean;
  /** "1,2 GB de 5 GB" */
  texto: string;
};
