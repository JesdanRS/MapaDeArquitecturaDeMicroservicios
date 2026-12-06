"""Lectura de YAML conservando el número de línea de cada clave.

PyYAML descarta las posiciones al construir objetos Python, por eso aquí se
trabaja con el árbol de nodos (yaml.compose_all), que sí guarda `start_mark`.
Solo se usa SafeLoader: nunca se construyen objetos arbitrarios.
"""
from __future__ import annotations

from collections.abc import Iterator

import yaml


def documentos(texto: str) -> list[yaml.Node]:
    try:
        return [d for d in yaml.compose_all(texto, Loader=yaml.SafeLoader) if d is not None]
    except yaml.YAMLError:
        return []


def pares(nodo: yaml.Node) -> Iterator[tuple[str, yaml.Node, int]]:
    """(clave, nodo_valor, línea 1-based de la clave) de un mapeo."""
    if isinstance(nodo, yaml.MappingNode):
        for k, v in nodo.value:
            yield str(k.value), v, k.start_mark.line + 1


def hijo(nodo: yaml.Node, clave: str) -> tuple[yaml.Node | None, int]:
    for k, v, linea in pares(nodo):
        if k == clave:
            return v, linea
    return None, 0


def escalar(nodo: yaml.Node | None) -> str | None:
    return str(nodo.value) if isinstance(nodo, yaml.ScalarNode) else None


def lista_escalares(nodo: yaml.Node | None) -> list[tuple[str, int]]:
    """Elementos de una secuencia de escalares, o claves de un mapeo
    (depends_on admite ambas formas en Docker Compose)."""
    if isinstance(nodo, yaml.SequenceNode):
        return [(str(n.value), n.start_mark.line + 1) for n in nodo.value if isinstance(n, yaml.ScalarNode)]
    if isinstance(nodo, yaml.MappingNode):
        return [(k, linea) for k, _, linea in pares(nodo)]
    return []


def aplanar(nodo: yaml.Node, prefijo: str = "") -> Iterator[tuple[str, str, int]]:
    """Convierte un mapeo anidado en claves con puntos:
    ('spring.application.name', 'account-service', 3)."""
    if isinstance(nodo, yaml.MappingNode):
        for k, v, linea in pares(nodo):
            clave = f"{prefijo}.{k}" if prefijo else k
            if isinstance(v, yaml.ScalarNode):
                yield clave, str(v.value), linea
            else:
                yield from aplanar(v, clave)
    elif isinstance(nodo, yaml.SequenceNode):
        for i, v in enumerate(nodo.value):
            clave = f"{prefijo}[{i}]"
            if isinstance(v, yaml.ScalarNode):
                yield clave, str(v.value), v.start_mark.line + 1
            else:
                yield from aplanar(v, clave)
