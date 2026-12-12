"""
Descarga de URLs que pega un usuario (vista previa de notas externas).

Que el servidor pida una URL elegida por otro es riesgoso (SSRF): sin control,
alguien podría hacer que la API consulte direcciones internas (los otros
contenedores, la red de Docker, el propio VPS) y ver la respuesta. Por eso:

- solo ``http`` y ``https``;
- el nombre se resuelve y se rechaza si alguna de sus IPs no es pública
  (privadas, loopback, link-local, red de Docker, etc.);
- las redirecciones se siguen a mano, validando cada salto;
- timeout corto y tope de bytes: se corta en cuanto se pasa.

Queda un riesgo residual conocido: un DNS que responde una IP pública al
validar y otra privada al conectar (DNS rebinding). Para un endpoint que solo
usan usuarios logueados que gestionan noticias se acepta.
"""
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx

TIMEOUT_SEGUNDOS = 10.0
MAX_REDIRECCIONES = 5
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


class DescargaNoPermitidaError(Exception):
    """La URL no se puede o no se debe descargar. El mensaje es para el usuario."""


@dataclass(frozen=True)
class Descarga:
    contenido: bytes
    tipo: str
    url_final: str


def validar_destino(url: str) -> None:
    """Corta si la URL no es http(s) o apunta a una dirección que no es pública."""
    partes = urlparse(url)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise DescargaNoPermitidaError("El enlace tiene que empezar con http:// o https://.")
    puerto = partes.port or (443 if partes.scheme == "https" else 80)
    try:
        direcciones = socket.getaddrinfo(partes.hostname, puerto, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise DescargaNoPermitidaError("No se encontró el sitio del enlace.")
    for direccion in direcciones:
        ip = ipaddress.ip_address(direccion[4][0])
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise DescargaNoPermitidaError("El enlace no apunta a un sitio público.")


def descargar(url: str, max_bytes: int) -> Descarga:
    """Descarga la URL respetando las reglas del módulo."""
    with httpx.Client(
        timeout=TIMEOUT_SEGUNDOS,
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT},
    ) as cliente:
        for _ in range(MAX_REDIRECCIONES + 1):
            validar_destino(url)
            try:
                with cliente.stream("GET", url) as respuesta:
                    if respuesta.is_redirect and "location" in respuesta.headers:
                        url = urljoin(url, respuesta.headers["location"])
                        continue
                    if respuesta.status_code != 200:
                        raise DescargaNoPermitidaError(
                            f"El sitio respondió con un error ({respuesta.status_code})."
                        )
                    partes: list[bytes] = []
                    total = 0
                    for bloque in respuesta.iter_bytes():
                        total += len(bloque)
                        if total > max_bytes:
                            raise DescargaNoPermitidaError("El archivo del enlace es demasiado grande.")
                        partes.append(bloque)
                    return Descarga(
                        contenido=b"".join(partes),
                        tipo=respuesta.headers.get("content-type", ""),
                        url_final=url,
                    )
            except httpx.HTTPError:
                raise DescargaNoPermitidaError("No se pudo acceder al enlace.")
    raise DescargaNoPermitidaError("El enlace redirige demasiadas veces.")
