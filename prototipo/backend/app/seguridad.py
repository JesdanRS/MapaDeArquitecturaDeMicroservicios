"""SEG — Validaciones de seguridad del origen del repositorio (RNF-10, RNF-23).

En el prototipo no hay autenticación (llega en Sprint 1, HU-01), pero sí las
reglas que evitan los riesgos más serios:
- Solo URL https; se bloquean hosts que resuelven a IP privadas (SSRF).
- La clonación usa una lista de argumentos, nunca un shell.
- Un repositorio local debe estar dentro de DATOS_DIR (sin `..` ni symlinks).
"""
from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlparse

from . import config


class OrigenInvalido(ValueError):
    pass


def validar_url_git(url: str, resolver_dns: bool = True) -> str:
    partes = urlparse(url.strip())
    if partes.scheme != "https":
        raise OrigenInvalido("Solo se aceptan URL https")
    if not partes.hostname:
        raise OrigenInvalido("La URL no tiene host")
    if partes.username or partes.password:
        raise OrigenInvalido("No se aceptan credenciales en la URL")
    host = partes.hostname
    if host == "localhost" or host.endswith((".local", ".internal")):
        raise OrigenInvalido("Host no permitido")
    direcciones: list[str] = []
    try:
        direcciones = [str(ipaddress.ip_address(host))]
    except ValueError:
        if resolver_dns:
            try:
                direcciones = [info[4][0] for info in socket.getaddrinfo(host, 443)]
            except socket.gaierror as e:
                raise OrigenInvalido(f"No se pudo resolver el host: {host}") from e
    for d in direcciones:
        ip = ipaddress.ip_address(d)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise OrigenInvalido("La URL apunta a la red interna (bloqueada)")
    return url.strip()


def validar_ruta_local(ruta: str) -> Path:
    """La ruta puede ser relativa a DATOS_DIR o absoluta, pero debe quedar dentro."""
    candidata = Path(ruta)
    if not candidata.is_absolute():
        candidata = config.DATOS_DIR / candidata
    if candidata.is_symlink():
        raise OrigenInvalido("No se aceptan enlaces simbólicos")
    real = candidata.resolve()
    if real != config.DATOS_DIR and config.DATOS_DIR not in real.parents:
        raise OrigenInvalido(f"La ruta debe estar dentro de {config.DATOS_DIR}")
    if not real.is_dir():
        raise OrigenInvalido("La ruta no existe o no es una carpeta")
    return real
