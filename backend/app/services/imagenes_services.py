"""
Procesamiento de las fotos que sube el editor.

Recibe el archivo original tal como sale del celular o la cámara y devuelve las
versiones WebP que se guardan. El original no se guarda.

- **Se valida el contenido, no la extensión ni el tipo que declara el
  navegador:** Pillow tiene que reconocerlo como JPEG, PNG, WebP o HEIC y
  poder decodificarlo entero.
- **Se vuelve a codificar desde los píxeles.** Lo que no son píxeles (EXIF con
  GPS y modelo de cámara, miniaturas, comentarios, cualquier cosa escondida en
  el archivo) no pasa a las versiones.
- **La orientación EXIF se aplica antes de descartarla**: una foto vertical de
  celular viene "acostada" con una marca que dice cómo girarla.
- **Los colores se pasan a sRGB.** Los iPhone sacan en Display P3; si solo se
  descartara el perfil, las fotos quedarían lavadas.
- **Nunca se agranda:** una foto de 1200 px de ancho da dos versiones (800 y
  1200), no tres.
"""
import io
from dataclasses import dataclass

import pillow_heif
from PIL import Image, ImageCms, ImageOps

from app.core.exceptions import FormatoNoSoportadoError, ImagenInvalidaError

pillow_heif.register_heif_opener()

# Anchos de las versiones (sin agrandar) y calidad WebP.
ANCHOS = (800, 1600, 2560)
CALIDAD_WEBP = 85

# MPO es el JPEG "multi-imagen" que generan muchos celulares y cámaras.
FORMATOS_ACEPTADOS = {"JPEG", "MPO", "PNG", "WEBP", "HEIF"}

# Una foto de 80 MP ocupa ~240 MB descomprimida. Más que eso no es una foto de
# celular o cámara de uso normal, y es la puerta de las "bombas de
# descompresión": un archivo chico que al abrirse ocupa gigas de memoria.
MAX_PIXELES = 80_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELES

# Límite del formato WebP por lado.
_MAX_LADO_WEBP = 16383

_SRGB = ImageCms.createProfile("sRGB")


@dataclass(frozen=True)
class Version:
    """Una versión WebP lista para guardar."""
    ancho: int
    alto: int
    contenido: bytes


@dataclass(frozen=True)
class FotoProcesada:
    """Resultado del procesamiento: dimensiones de la foto y sus versiones."""
    ancho: int
    alto: int
    versiones: list[Version]

    @property
    def bytes_total(self) -> int:
        return sum(len(v.contenido) for v in self.versiones)


def _tiene_transparencia(img: Image.Image) -> bool:
    """True si la imagen tiene algún píxel transparente de verdad."""
    if img.mode in ("RGBA", "LA", "PA"):
        alfa = img.getchannel("A")
        return alfa.getextrema()[0] < 255
    return "transparency" in img.info


def _a_srgb(img: Image.Image, icc: bytes | None, modo: str) -> Image.Image:
    """
    Pasa la imagen a sRGB en el modo pedido (RGB o RGBA).

    Si trae perfil de color se convierte con él; si no lo trae, o el perfil
    está roto, se asume que ya es sRGB (lo habitual en la web).
    """
    if icc and img.mode in ("RGB", "RGBA", "CMYK"):
        try:
            origen = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            salida = modo if img.mode != "CMYK" else "RGB"
            img = ImageCms.profileToProfile(img, origen, _SRGB, outputMode=salida)
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass
    return img if img.mode == modo else img.convert(modo)


def _anchos_de_salida(ancho: int, alto: int) -> list[int]:
    """Anchos de las versiones: los estándar sin pasar el original ni el límite de WebP."""
    tope = min(ancho, _MAX_LADO_WEBP, (_MAX_LADO_WEBP * ancho) // alto)
    return sorted({min(a, tope) for a in ANCHOS})


def procesar_foto(contenido: bytes) -> FotoProcesada:
    """
    Valida el archivo y genera las versiones WebP.

    Lanza ``FormatoNoSoportadoError`` si no es una imagen o es de un formato no
    aceptado, e ``ImagenInvalidaError`` si está dañada o es desmesurada.
    """
    try:
        img = Image.open(io.BytesIO(contenido))
    except Image.DecompressionBombError:
        raise ImagenInvalidaError("La foto tiene demasiados píxeles (más de 80 megapíxeles).")
    except (Image.UnidentifiedImageError, OSError, ValueError):
        raise FormatoNoSoportadoError(
            "El archivo no es una imagen o su formato no está soportado. "
            "Subí una foto JPG, PNG, WebP o HEIC."
        )

    with img:
        if img.format not in FORMATOS_ACEPTADOS:
            raise FormatoNoSoportadoError(
                f"Formato {img.format or 'desconocido'} no soportado. Subí una foto JPG, PNG, WebP o HEIC."
            )
        if img.width * img.height > MAX_PIXELES:
            raise ImagenInvalidaError("La foto tiene demasiados píxeles (más de 80 megapíxeles).")

        try:
            # Image.open solo lee el encabezado: recién acá se decodifica todo
            # y aparece un archivo cortado o dañado.
            img.load()
            icc = img.info.get("icc_profile")
            img = ImageOps.exif_transpose(img)
            modo = "RGBA" if _tiene_transparencia(img) else "RGB"
            img = _a_srgb(img, icc, modo)
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            raise ImagenInvalidaError("La foto está dañada o incompleta. Probá exportarla de nuevo.")

        ancho, alto = img.size
        versiones: list[Version] = []
        for ancho_version in _anchos_de_salida(ancho, alto):
            alto_version = max(1, round(alto * ancho_version / ancho))
            if (ancho_version, alto_version) == (ancho, alto):
                copia = img
            else:
                copia = img.resize((ancho_version, alto_version), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            # Sin exif= ni icc_profile=: la versión sale limpia y en sRGB.
            copia.save(buffer, "WEBP", quality=CALIDAD_WEBP, method=4)
            versiones.append(Version(ancho_version, alto_version, buffer.getvalue()))

    return FotoProcesada(ancho=ancho, alto=alto, versiones=versiones)
