"""GVC — Generador de vistas C4 (RF-19, RF-20, RF-21 parcial, RF-22).

Lee el grafo persistido y lo transforma en:
- elementos para Cytoscape.js (niveles 1, 2 y 3),
- Structurizr DSL,
- JSON del modelo.
Solo conoce las tablas `elemento` y `relacion`, nunca a los extractores.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from . import modelos
from .inferencia import normalizar

INTERNOS = {"contenedor", "base_datos", "cola"}
SISTEMA_ID = "sistema"


def _cargar(s: Session, analisis_id: int):
    elementos = s.scalars(select(modelos.Elemento).where(modelos.Elemento.analisis_id == analisis_id)
                          .options(selectinload(modelos.Elemento.evidencias))).all()
    relaciones = s.scalars(select(modelos.Relacion).where(modelos.Relacion.analisis_id == analisis_id)
                           .options(selectinload(modelos.Relacion.evidencias))).all()
    return elementos, relaciones


def _nodo(e: modelos.Elemento, padre: str | None = None) -> dict:
    datos = {"id": str(e.id), "label": e.nombre, "tipo": e.tipo, "tecnologia": e.tecnologia or "",
             "nivel": e.nivel_c4, "evidencias": len(e.evidencias),
             "fuentes": e.atributos.get("fuentes", [])}
    if padre:
        datos["parent"] = padre
    return {"data": datos}


def _arista(r: modelos.Relacion) -> dict:
    return {"data": {"id": f"r{r.id}", "relacion_id": r.id, "source": str(r.origen_id),
                     "target": str(r.destino_id), "tipo": r.tipo, "protocolo": r.protocolo or "",
                     "confianza": r.confianza, "detalle": r.detalle or "",
                     "label": f"{r.tipo} [{r.protocolo or '—'}]"}}


def vista_contexto(s: Session, analisis: modelos.Analisis) -> dict:
    """Nivel 1: actor, el sistema analizado y los sistemas externos."""
    elementos, relaciones = _cargar(s, analisis.id)
    por_id = {e.id: e for e in elementos}
    nodos = [
        {"data": {"id": "actor", "label": "Usuario", "tipo": "persona", "tecnologia": ""}},
        {"data": {"id": SISTEMA_ID, "label": analisis.repositorio.nombre, "tipo": "sistema",
                  "tecnologia": "Sistema de software"}},
    ]
    aristas = [{"data": {"id": "a0", "source": "actor", "target": SISTEMA_ID, "tipo": "usa",
                         "protocolo": "HTTPS", "confianza": "", "label": "usa"}}]
    for e in elementos:
        if e.tipo == "sistema_externo":
            nodos.append(_nodo(e))
    for r in relaciones:
        destino = por_id[r.destino_id]
        if destino.tipo == "sistema_externo" and por_id[r.origen_id].tipo in INTERNOS:
            arista = _arista(r)
            arista["data"]["source"] = SISTEMA_ID
            aristas.append(arista)
    return {"nivel": 1, "titulo": f"Contexto — {analisis.repositorio.nombre}", "elementos": nodos + aristas}


def vista_contenedores(s: Session, analisis: modelos.Analisis) -> dict:
    """Nivel 2: contenedores dentro del límite del sistema, externos fuera."""
    elementos, relaciones = _cargar(s, analisis.id)
    # El limite es decoracion C4 (no proviene del codigo): no se selecciona
    # ni se arrastra, para que ningun hover/tap lo trate como nodo real.
    nodos = [{"data": {"id": SISTEMA_ID, "label": analisis.repositorio.nombre, "tipo": "limite"},
              "selectable": False, "grabbable": False}]
    visibles = set()
    for e in elementos:
        if e.nivel_c4 <= 2 and e.padre_id is None:
            nodos.append(_nodo(e, SISTEMA_ID if e.tipo in INTERNOS else None))
            visibles.add(e.id)
    aristas = [_arista(r) for r in relaciones if r.origen_id in visibles and r.destino_id in visibles]
    return {"nivel": 2, "titulo": f"Contenedores — {analisis.repositorio.nombre}", "elementos": nodos + aristas}


def vista_componentes(s: Session, analisis: modelos.Analisis, contenedor_id: int) -> dict:
    """Nivel 3: componentes de un contenedor y los contenedores con los que se relaciona."""
    elementos, relaciones = _cargar(s, analisis.id)
    por_id = {e.id: e for e in elementos}
    contenedor = por_id.get(contenedor_id)
    if contenedor is None:
        raise KeyError(contenedor_id)
    limite = f"c{contenedor.id}"
    nodos = [{"data": {"id": limite, "label": contenedor.nombre, "tipo": "limite"},
              "selectable": False, "grabbable": False}]
    hijos = [e for e in elementos if e.padre_id == contenedor.id]
    for comp in hijos:
        nodo = _nodo(comp, limite)
        nodo["data"]["endpoints"] = [{"id": ep.id, "nombre": ep.nombre} for ep in elementos
                                     if ep.padre_id == comp.id]
        nodos.append(nodo)

    aristas, vecinos = [], set()
    for r in relaciones:
        if r.origen_id == contenedor.id:
            vecinos.add(r.destino_id)
            arista = _arista(r)
            # si un componente (p. ej. cliente Feign) declara ese destino, la arista sale de él
            emisor = _componente_emisor(hijos, por_id[r.destino_id]) if r.tipo == "invoca_HTTP" else None
            arista["data"]["source"] = str(emisor.id) if emisor else limite
            aristas.append(arista)
        elif r.destino_id == contenedor.id:
            vecinos.add(r.origen_id)
            arista = _arista(r)
            arista["data"]["target"] = limite
            aristas.append(arista)
    nodos.extend(_nodo(por_id[v]) for v in vecinos if v in por_id)
    return {"nivel": 3, "titulo": f"Componentes — {contenedor.nombre}", "contenedor_id": contenedor.id,
            "elementos": nodos + aristas}


def _componente_emisor(hijos: list[modelos.Elemento], destino: modelos.Elemento) -> modelos.Elemento | None:
    """Componente que origina la llamada: un cliente Feign cuyo `name` coincide con
    el destino, o uno con url=... si el destino es un sistema externo."""
    for c in hijos:
        if c.atributos.get("destino") and normalizar(c.atributos["destino"]) == destino.clave:
            return c
    if destino.tipo == "sistema_externo":
        return next((c for c in hijos if c.atributos.get("url")), None)
    return None


# --- exportación (RF-22) ------------------------------------------------------------

def _ident(texto: str) -> str:
    ident = re.sub(r"[^A-Za-z0-9_]", "_", texto)
    return ident if ident[:1].isalpha() else f"e_{ident}"


def _q(texto: str | None) -> str:
    return '"' + (texto or "").replace('"', "'") + '"'


def exportar_structurizr(s: Session, analisis: modelos.Analisis) -> str:
    elementos, relaciones = _cargar(s, analisis.id)
    por_id = {e.id: e for e in elementos}
    ids = {e.id: _ident(f"{e.tipo[:3]}_{e.clave}") for e in elementos}
    nombre = analisis.repositorio.nombre
    sis = _ident(f"sis_{nombre}")
    lineas = [f"workspace {_q(nombre)} {_q('Generado automáticamente — análisis ' + str(analisis.id))} {{",
              "    model {",
              "        usuario = person \"Usuario\"",
              f"        {sis} = softwareSystem {_q(nombre)} {{"]
    for e in elementos:
        if e.tipo in INTERNOS and e.padre_id is None:
            etiqueta = {"base_datos": "Database", "cola": "Queue"}.get(e.tipo, "Container")
            lineas.append(f"            {ids[e.id]} = container {_q(e.nombre)} \"\" {_q(e.tecnologia)} {{")
            lineas.append(f"                tags {_q(etiqueta)}")
            for c in elementos:
                if c.padre_id == e.id and c.tipo == "componente":
                    lineas.append(f"                {ids[c.id]} = component {_q(c.nombre)} \"\" {_q(c.tecnologia)}")
            lineas.append("            }")
    lineas.append("        }")
    for e in elementos:
        if e.tipo in ("sistema_externo", "desconocido"):
            lineas.append(f"        {ids[e.id]} = softwareSystem {_q(e.nombre)} {{")
            lineas.append(f"            tags \"External\"")
            lineas.append("        }")
    lineas.append(f"        usuario -> {sis} \"Usa\"")
    for r in relaciones:
        o, d = por_id[r.origen_id], por_id[r.destino_id]
        if o.id in ids and d.id in ids:
            lineas.append(f"        {ids[o.id]} -> {ids[d.id]} {_q(r.tipo)} {_q(r.protocolo)} "
                          f"{{\n            tags {_q('confianza-' + r.confianza)}\n        }}")
    lineas += ["    }", "    views {",
               f"        systemContext {sis} \"Contexto\" {{", "            include *", "            autolayout lr", "        }",
               f"        container {sis} \"Contenedores\" {{", "            include *", "            autolayout lr", "        }"]
    for e in elementos:
        if e.tipo == "contenedor" and any(c.padre_id == e.id for c in elementos):
            lineas += [f"        component {ids[e.id]} {_q('Componentes-' + e.nombre)} {{",
                       "            include *", "            autolayout lr", "        }"]
    lineas += ["        styles {",
               "            element \"Database\" {", "                shape Cylinder", "            }",
               "            element \"Queue\" {", "                shape Pipe", "            }",
               "            element \"External\" {", "                background #999999", "            }",
               "        }", "    }", "}"]
    return "\n".join(lineas) + "\n"


def exportar_json(s: Session, analisis: modelos.Analisis) -> dict:
    elementos, relaciones = _cargar(s, analisis.id)
    ev = lambda lista: [{"archivo": x.archivo, "linea_inicio": x.linea_inicio, "linea_fin": x.linea_fin}
                        for x in lista]
    return {
        "analisis": {"id": analisis.id, "repositorio": analisis.repositorio.nombre,
                     "commit": analisis.commit_sha},
        "elementos": [{"id": e.id, "padre_id": e.padre_id, "nombre": e.nombre, "tipo": e.tipo,
                       "nivel_c4": e.nivel_c4, "tecnologia": e.tecnologia, "evidencias": ev(e.evidencias)}
                      for e in elementos],
        "relaciones": [{"id": r.id, "origen_id": r.origen_id, "destino_id": r.destino_id, "tipo": r.tipo,
                        "protocolo": r.protocolo, "confianza": r.confianza, "detalle": r.detalle,
                        "evidencias": ev(r.evidencias)} for r in relaciones],
    }
