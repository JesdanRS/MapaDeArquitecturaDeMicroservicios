"""Modelo intermedio común a todos los extractores (RNF-17).

Todos los extractores devuelven un ResultadoExtraccion con estas mismas
estructuras. El motor de inferencia (MID) y el generador de vistas (GVC)
solo conocen este modelo, así que un extractor nuevo se agrega sin tocarlos.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


# Tipos de elemento y su nivel C4
TIPOS_ELEMENTO = {
    "sistema": 1,
    "sistema_externo": 1,
    "contenedor": 2,       # microservicio
    "base_datos": 2,
    "cola": 2,             # broker de mensajería
    "desconocido": 2,      # destino que no se pudo resolver (RF-17)
    "componente": 3,       # controlador, cliente Feign, etc.
    "endpoint": 4,         # punto de entrada REST (debajo del componente)
}

# Tipos de relación del documento + sugeridos en CLAUDE.md
TIPOS_RELACION = {
    "invoca_HTTP", "invoca_gRPC", "publica_en", "consume_de",
    "enruta_a", "se_registra_en", "usa_bd", "usa_cola", "depende_de",
}


@dataclass(frozen=True)
class Evidencia:
    """Trazabilidad: archivo (relativo a la raíz del repo) y rango de líneas."""
    archivo: str
    linea_inicio: int
    linea_fin: int
    extractor: str = ""


@dataclass
class Elemento:
    """Un elemento del modelo C4.

    `nombre` es el identificador tal como aparece en la fuente. `padre` es la
    referencia (sin normalizar) al elemento que lo contiene; para componentes
    suele ser la carpeta del módulo, que MID traduce al nombre del servicio.
    """
    tipo: str
    nombre: str
    evidencia: list[Evidencia]
    padre: str | None = None
    tecnologia: str | None = None
    atributos: dict = field(default_factory=dict)


@dataclass
class Relacion:
    """Relación dirigida origen -> destino. El destino todavía no está resuelto."""
    origen: str
    destino_nombre: str
    tipo: str
    protocolo: str
    evidencia: list[Evidencia]
    detalle: str | None = None     # p. ej. "POST /uaa/users"
    externo: bool = False          # el destino es un sistema externo (URL absoluta)


@dataclass
class ResultadoExtraccion:
    elementos: list[Elemento] = field(default_factory=list)
    relaciones: list[Relacion] = field(default_factory=list)
    # carpeta del módulo -> nombre lógico del servicio (spring.application.name)
    alias: dict[str, str] = field(default_factory=dict)
    # nombre del servicio -> propiedades de configuración aplanadas (para ${...})
    propiedades: dict[str, dict[str, str]] = field(default_factory=dict)

    def unir(self, otro: "ResultadoExtraccion") -> None:
        self.elementos.extend(otro.elementos)
        self.relaciones.extend(otro.relaciones)
        self.alias.update(otro.alias)
        for servicio, props in otro.propiedades.items():
            self.propiedades.setdefault(servicio, {}).update(props)


class Extractor(Protocol):
    """Contrato de un extractor enchufable."""
    nombre: str

    def extraer(self, raiz: Path) -> ResultadoExtraccion: ...


# --- utilidades compartidas -------------------------------------------------

CARPETAS_IGNORADAS = {".git", "node_modules", "target", "build", "bin", "obj", ".idea", ".gradle"}


def recorrer(raiz: Path, patrones: tuple[str, ...]):
    """Itera los archivos de `raiz` que cumplen alguno de los patrones glob,
    saltando carpetas de compilación y pruebas."""
    for patron in patrones:
        for ruta in sorted(raiz.rglob(patron)):
            partes = set(ruta.relative_to(raiz).parts)
            if partes & CARPETAS_IGNORADAS or "test" in partes:
                continue
            if ruta.is_file() and not ruta.is_symlink():
                yield ruta


def relativa(raiz: Path, ruta: Path) -> str:
    return ruta.relative_to(raiz).as_posix()


def modulo_de(raiz: Path, ruta: Path) -> str:
    """Carpeta del módulo al que pertenece un archivo: la carpeta más cercana
    que contiene pom.xml, build.gradle(.kts) o *.csproj. Si no hay, la primera
    carpeta bajo la raíz."""
    actual = ruta.parent
    while actual != raiz and raiz in actual.parents:
        if any((actual / m).exists() for m in ("pom.xml", "build.gradle", "build.gradle.kts")):
            return actual.name
        if any(actual.glob("*.csproj")):
            return actual.name
        actual = actual.parent
    partes = ruta.relative_to(raiz).parts
    return partes[0] if len(partes) > 1 else raiz.name
