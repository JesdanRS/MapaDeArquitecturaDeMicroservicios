"""EVA — Precisión, exhaustividad y F1 frente a una referencia (RF-27, ejemplo).

P = VP/(VP+FP); R = VP/(VP+FN); F1 = 2PR/(P+R).
En el prototipo la referencia de piggymetrics está hecha a mano y el
resultado es solo un EJEMPLO del cálculo; la medición formal sobre
microSecEnD y eShop se hace en la fase de validación de Taller II.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import modelos
from .inferencia import normalizar


@dataclass
class Metrica:
    caracteristica: str
    vp: int
    fp: int
    fn: int

    @property
    def precision(self) -> float:
        return self.vp / (self.vp + self.fp) if self.vp + self.fp else 0.0

    @property
    def exhaustividad(self) -> float:
        return self.vp / (self.vp + self.fn) if self.vp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.exhaustividad
        return 2 * p * r / (p + r) if p + r else 0.0

    def como_dict(self) -> dict:
        return {"caracteristica": self.caracteristica, "vp": self.vp, "fp": self.fp, "fn": self.fn,
                "precision": round(self.precision, 3), "exhaustividad": round(self.exhaustividad, 3),
                "f1": round(self.f1, 3)}


def comparar(caracteristica: str, detectado: set, referencia: set) -> Metrica:
    return Metrica(caracteristica, vp=len(detectado & referencia),
                   fp=len(detectado - referencia), fn=len(referencia - detectado))


def global_(metricas: list[Metrica]) -> Metrica:
    return Metrica("global", sum(m.vp for m in metricas), sum(m.fp for m in metricas),
                   sum(m.fn for m in metricas))


def evaluar(s: Session, analisis_id: int, referencia: dict, guardar: bool = True) -> list[Metrica]:
    elementos = s.scalars(select(modelos.Elemento).where(modelos.Elemento.analisis_id == analisis_id)).all()
    relaciones = s.scalars(select(modelos.Relacion).where(modelos.Relacion.analisis_id == analisis_id)).all()
    por_id = {e.id: e for e in elementos}

    comp_det = {e.clave for e in elementos if e.tipo in ("contenedor", "base_datos", "cola")}
    comp_ref = {normalizar(c) for c in referencia.get("componentes", [])}

    # Conexiones: pares de servicios SIN DIRECCION. Las referencias publicadas
    # (p. ej. microSecEnD) usan direccion de DATAFLOW (fuente del dato) y esta
    # herramienta emite direccion de LLAMADA (quien inicia); la direccion es
    # una convencion, lo relevante es que exista una dependencia entre dos
    # servicios. Se excluye `depende_de`, que es dependencia de arranque.
    def par(o, d):
        return frozenset((normalizar(o), normalizar(d)))
    con_det = {par(por_id[r.origen_id].clave, por_id[r.destino_id].clave) for r in relaciones
               if r.tipo != "depende_de"}
    con_ref = {par(o, d) for o, d in referencia.get("conexiones", [])}

    ep_det = {e.nombre for e in elementos if e.tipo == "endpoint"}
    ep_ref = set(referencia.get("puntos_entrada", []))

    metricas = [comparar("componentes", comp_det, comp_ref),
                comparar("conexiones", con_det, con_ref)]
    if ep_ref:
        metricas.append(comparar("puntos_entrada", ep_det, ep_ref))
    metricas.append(global_(metricas))

    if guardar:
        for m in metricas:
            fila = s.scalar(select(modelos.Evaluacion).where(
                modelos.Evaluacion.analisis_id == analisis_id,
                modelos.Evaluacion.caracteristica == m.caracteristica))
            if fila is None:
                fila = modelos.Evaluacion(analisis_id=analisis_id, caracteristica=m.caracteristica)
                s.add(fila)
            fila.vp, fila.fp, fila.fn = m.vp, m.fp, m.fn
        s.commit()
    return metricas


def a_csv(metricas: list[Metrica]) -> str:
    filas = ["caracteristica,vp,fp,fn,precision,exhaustividad,f1"]
    filas += [f"{m.caracteristica},{m.vp},{m.fp},{m.fn},{m.precision:.3f},{m.exhaustividad:.3f},{m.f1:.3f}"
              for m in metricas]
    return "\n".join(filas) + "\n"
