"""Esquemas Pydantic de entrada y salida de la API (IW)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RepositorioCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=200, examples=["piggymetrics"])
    origen: Literal["local", "git"] = Field(
        description="local: carpeta dentro de DATOS_DIR (prototipo). git: URL https.")
    url: str = Field(min_length=1, max_length=500, examples=["piggymetrics"])


class RepositorioEditar(BaseModel):
    nombre: str = Field(min_length=1, max_length=200)


class RepositorioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nombre: str
    origen: str
    url: str
    creado_en: datetime


class AnalisisCrear(BaseModel):
    repositorio_id: int
    referencia: str | None = Field(default=None, description="Rama, tag o commit (opcional)")


class AnalisisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    repositorio_id: int
    referencia: str | None
    commit_sha: str | None
    estado: str
    etapa: str | None
    motivo_error: str | None
    eventos: list[dict]
    creado_en: datetime
    finalizado_en: datetime | None
    duracion_s: float | None


class EvidenciaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    archivo: str
    linea_inicio: int
    linea_fin: int
    extractor: str | None


class ElementoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    padre_id: int | None
    nombre: str
    tipo: str
    nivel_c4: int
    tecnologia: str | None
    atributos: dict
    evidencias: list[EvidenciaOut]


class RelacionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    origen_id: int
    destino_id: int
    tipo: str
    protocolo: str | None
    confianza: str
    detalle: str | None
    evidencias: list[EvidenciaOut]


class ReferenciaEvaluacion(BaseModel):
    """Arquitectura de referencia elaborada a mano (RF-27)."""
    componentes: list[str] = Field(description="Nombres de servicios/contenedores")
    conexiones: list[tuple[str, str]] = Field(description="Pares [origen, destino]")
    puntos_entrada: list[str] = Field(default_factory=list, description='p. ej. "GET /current"')


class MetricaOut(BaseModel):
    caracteristica: str
    vp: int
    fp: int
    fn: int
    precision: float
    exhaustividad: float
    f1: float
