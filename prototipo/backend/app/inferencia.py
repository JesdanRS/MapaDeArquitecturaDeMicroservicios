"""MID — Motor de inferencia de dependencias (RF-17, HU-13).

Recibe el modelo intermedio de todos los extractores y produce un grafo
consolidado:
1. Normaliza nombres (minúsculas, sin sufijos -service, _svc, ...).
2. Fusiona los contenedores que aparecen en varias fuentes (compose + Spring).
3. Traduce carpetas de módulo a servicios (alias) y resuelve `${...}`.
4. Resuelve el destino de cada relación contra los servicios conocidos.
5. Asigna confianza, mirando SOLO la arista (no el destino):
   - alta : la misma relación (mismos origen, destino y tipo) la confirmaron
            2+ extractores (p. ej. código Feign + propiedad de configuración).
   - media: el destino se resolvió, pero solo lo vio un extractor.
   - baja : el destino no se resolvió -> elemento "destino desconocido".
   Antes se tomaba también `len(destino.fuentes) >= 2`, pero eso contaba la
   fusión del NODO: una relación caía en "alta" aunque el extractor único la
   hubiera inventado, si el destino casualmente aparecía en varias fuentes.
No depende de ningún extractor concreto (RNF-17).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .extractores.base import TIPOS_ELEMENTO, Elemento, Evidencia, Relacion, ResultadoExtraccion
from .extractores.spring_config import RE_MARCADOR, host_de

SUFIJOS = ("-service", "-svc", "-server", "-ms", "-microservice", "-api", "service")


def normalizar(nombre: str) -> str:
    n = nombre.strip().lower().replace("_", "-").replace(" ", "-")
    n = re.sub(r"[^a-z0-9.\-]", "", n)
    for sufijo in SUFIJOS:
        if n.endswith(sufijo) and len(n) > len(sufijo):
            n = n[: -len(sufijo)].rstrip("-.")
            break
    return n


@dataclass
class NodoGrafo:
    clave: str
    tipo: str
    nombre: str
    padre: str | None = None
    tecnologia: str | None = None
    atributos: dict = field(default_factory=dict)
    evidencia: list[Evidencia] = field(default_factory=list)
    fuentes: set[str] = field(default_factory=set)

    @property
    def nivel_c4(self) -> int:
        return TIPOS_ELEMENTO.get(self.tipo, 2)


@dataclass
class AristaGrafo:
    origen: str
    destino: str
    tipo: str
    protocolo: str
    confianza: str
    detalle: list[str] = field(default_factory=list)
    evidencia: list[Evidencia] = field(default_factory=list)
    fuentes: set[str] = field(default_factory=set)


@dataclass
class Grafo:
    nodos: dict[str, NodoGrafo] = field(default_factory=dict)
    aristas: list[AristaGrafo] = field(default_factory=list)


# Prioridad al fusionar tipos: lo más específico gana
PRIORIDAD_TIPO = {"base_datos": 3, "cola": 3, "contenedor": 2, "sistema_externo": 1, "desconocido": 0}


def inferir(resultado: ResultadoExtraccion) -> Grafo:
    grafo = Grafo()
    alias = {normalizar(k): v for k, v in resultado.alias.items()}

    def clave_contenedor(referencia: str) -> str:
        n = normalizar(referencia)
        return normalizar(alias.get(n, referencia))

    def resolver_padre(referencia: str) -> str:
        """'account-service/AccountController' -> 'account/AccountController'."""
        primero, _, resto = referencia.partition("/")
        clave = clave_contenedor(primero)
        return f"{clave}/{resto}" if resto else clave

    # 1-2. Contenedores (nivel 1-2), fusionando fuentes
    for e in resultado.elementos:
        if e.padre is not None:
            continue
        clave = clave_contenedor(e.nombre)
        nodo = grafo.nodos.get(clave)
        if nodo is None:
            nodo = grafo.nodos[clave] = NodoGrafo(clave=clave, tipo=e.tipo, nombre=e.nombre)
        elif PRIORIDAD_TIPO.get(e.tipo, 0) > PRIORIDAD_TIPO.get(nodo.tipo, 0):
            nodo.tipo = e.tipo
        _fusionar(nodo, e)

    # Componentes y endpoints (nivel 3-4): padres primero (los componentes no
    # tienen "/" en la referencia del padre)
    for e in sorted((e for e in resultado.elementos if e.padre), key=lambda e: e.padre.count("/")):
        padre = resolver_padre(e.padre)
        if padre not in grafo.nodos:
            # el módulo no apareció en manifiestos ni configuración: se crea igual
            grafo.nodos[padre] = NodoGrafo(clave=padre, tipo="contenedor", nombre=e.padre.split("/")[0],
                                           evidencia=list(e.evidencia), fuentes={"inferido"})
        nombre = e.nombre
        if e.tipo == "endpoint" and e.atributos.get("ruta"):
            nombre = _con_context_path(e, grafo.nodos[padre.split("/")[0]].nombre, resultado)
        clave = f"{padre}/{nombre}"
        nodo = grafo.nodos.setdefault(clave, NodoGrafo(clave=clave, tipo=e.tipo, nombre=nombre, padre=padre))
        _fusionar(nodo, e)

    # 3-5. Relaciones
    indice: dict[tuple[str, str, str], AristaGrafo] = {}
    for r in resultado.relaciones:
        origen = clave_contenedor(r.origen)
        if origen not in grafo.nodos:
            continue
        destino_txt = _resolver_marcadores(r.destino_nombre, grafo.nodos[origen].nombre, resultado)
        destino, confianza = _resolver_destino(destino_txt, r, grafo, clave_contenedor)
        if destino == origen:
            continue                                   # autorreferencia (p. ej. registry -> registry)
        llave = (origen, destino, r.tipo)
        arista = indice.get(llave)
        if arista is None:
            arista = indice[llave] = AristaGrafo(origen, destino, r.tipo, r.protocolo, confianza)
            grafo.aristas.append(arista)
        if r.detalle and r.detalle not in arista.detalle:
            arista.detalle.append(r.detalle)
        for ev in r.evidencia:
            if ev not in arista.evidencia:
                arista.evidencia.append(ev)
            arista.fuentes.add(ev.extractor)

    # confianza final: por ARISTA, no por nodo (ver docstring)
    for a in grafo.aristas:
        if grafo.nodos[a.destino].tipo == "desconocido":
            a.confianza = "baja"
        elif len(a.fuentes) >= 2:
            a.confianza = "alta"
        else:
            a.confianza = "media"
    return grafo


def _fusionar(nodo: NodoGrafo, e: Elemento) -> None:
    nodo.tecnologia = nodo.tecnologia if nodo.tecnologia not in (None, "Docker") else (e.tecnologia or nodo.tecnologia)
    nodo.atributos.update({k: v for k, v in e.atributos.items() if v not in (None, [], "")})
    for ev in e.evidencia:
        if ev not in nodo.evidencia:
            nodo.evidencia.append(ev)
        nodo.fuentes.add(ev.extractor)


def _con_context_path(e: Elemento, servicio: str, resultado: ResultadoExtraccion) -> str:
    """'GET /current' -> 'GET /accounts/current' si el servicio tiene context-path."""
    props = resultado.propiedades.get(servicio, {})
    contexto = props.get("server.servlet.context-path") or props.get("server.context-path")
    if not contexto:
        return e.nombre
    ruta = "/" + "/".join(p.strip("/") for p in (contexto, e.atributos["ruta"]) if p.strip("/"))
    e.atributos["ruta_completa"] = ruta
    return f"{e.atributos.get('metodo_http', 'ANY')} {ruta}"


def _resolver_marcadores(texto: str, servicio: str, resultado: ResultadoExtraccion) -> str:
    """'${rates.url}' -> 'https://api.exchangeratesapi.io' usando la config del servicio."""
    props = resultado.propiedades.get(servicio, {})
    return RE_MARCADOR.sub(lambda m: props.get(m.group(1), m.group(2) or m.group(0)), texto)


def _resolver_destino(texto: str, r: Relacion, grafo: Grafo, clave_contenedor) -> tuple[str, str]:
    _, host = host_de(texto)
    nombre = host or texto
    clave = clave_contenedor(nombre)
    if clave in grafo.nodos and grafo.nodos[clave].padre is None:
        return clave, "media"
    evidencia = list(r.evidencia)
    if r.externo or ("." in nombre and "${" not in nombre):
        tipo, etiqueta = "sistema_externo", nombre
    else:
        tipo, etiqueta = "desconocido", f"destino desconocido: {nombre}"
    nodo = grafo.nodos.setdefault(clave, NodoGrafo(clave=clave, tipo=tipo, nombre=etiqueta))
    for ev in evidencia:
        if ev not in nodo.evidencia:
            nodo.evidencia.append(ev)
        nodo.fuentes.add(ev.extractor)
    return clave, "baja" if tipo == "desconocido" else "media"
