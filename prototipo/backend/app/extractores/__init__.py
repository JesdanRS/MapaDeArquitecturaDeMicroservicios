"""Registro de extractores enchufables (RNF-17).

Para soportar un patrón nuevo (p. ej. Kubernetes en Sprint 1 o C# en
Sprint 4) se crea un módulo en esta carpeta que devuelva el modelo intermedio
de `base.py` y se agrega aquí. No hay que tocar inferencia.py ni vistas_c4.py.
"""
from .base import Extractor
from .compose import ExtractorCompose
from .java import ExtractorJava
from .spring_config import ExtractorSpringConfig

# Orden: primero manifiestos (MAN), luego configuración y código (AEC)
MANIFIESTOS: list[Extractor] = [ExtractorCompose()]
CODIGO: list[Extractor] = [ExtractorSpringConfig(), ExtractorJava()]
