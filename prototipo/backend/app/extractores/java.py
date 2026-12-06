"""AEC — Analizador estático de código Java con tree-sitter (RF-09, RF-10; HU-09, HU-10).

Solo se lee y se parsea el código: nunca se compila ni se ejecuta (RNF-23).

Detecta:
- Controladores (@RestController / @Controller) y sus endpoints
  (@RequestMapping, @GetMapping, @PostMapping, ...), uniendo la ruta de la
  clase con la del método.
- Interfaces @FeignClient(name=...) -> relación invoca_HTTP hacia ese nombre.
  Si tiene url=..., el destino es un sistema externo.
- Literales "http://<servicio>/..." en clases que usan RestTemplate o
  WebClient -> relación invoca_HTTP hacia <servicio>.

Las referencias de origen/padre usan la carpeta del módulo; el motor de
inferencia las traduce al nombre lógico del servicio.

Pendiente para Sprint 2: Kafka/RabbitMQ (RF-11) y endpoints con constantes.
"""
from __future__ import annotations

import re
from pathlib import Path

import tree_sitter_java
from tree_sitter import Language, Node, Parser

from .base import Elemento, Evidencia, Relacion, ResultadoExtraccion, modulo_de, recorrer, relativa

NOMBRE = "java"
JAVA = Language(tree_sitter_java.language())

MAPEOS = {
    "RequestMapping": None,  # el método HTTP sale del argumento `method`
    "GetMapping": "GET",
    "PostMapping": "POST",
    "PutMapping": "PUT",
    "DeleteMapping": "DELETE",
    "PatchMapping": "PATCH",
}
CONTROLADORES = {"RestController", "Controller"}
RE_URL_LITERAL = re.compile(r"^(https?)://([^/:\"\s{}]+)")


# --- utilidades de AST -------------------------------------------------------

def texto(nodo: Node | None) -> str:
    return nodo.text.decode("utf-8", errors="replace") if nodo is not None else ""


def linea(nodo: Node) -> int:
    return nodo.start_point[0] + 1


def linea_fin(nodo: Node) -> int:
    return nodo.end_point[0] + 1


def valor(nodo: Node | None) -> list[str]:
    """Valor(es) de un argumento de anotación como texto plano."""
    if nodo is None:
        return []
    if nodo.type == "string_literal":
        return ["".join(texto(c) for c in nodo.children if c.type == "string_fragment")]
    if nodo.type == "element_value_array_initializer":
        salida: list[str] = []
        for c in nodo.named_children:
            salida.extend(valor(c))
        return salida
    if nodo.type in ("field_access", "scoped_identifier"):
        return [texto(nodo).split(".")[-1]]          # RequestMethod.POST -> POST
    return [texto(nodo)]


class Anotacion:
    def __init__(self, nodo: Node):
        self.nodo = nodo
        nombre = nodo.child_by_field_name("name")
        self.nombre = texto(nombre).split(".")[-1]
        self.args: dict[str, list[str]] = {}
        argumentos = nodo.child_by_field_name("arguments")
        if argumentos is not None:
            for hijo in argumentos.named_children:
                if hijo.type == "element_value_pair":
                    clave = texto(hijo.child_by_field_name("key"))
                    self.args[clave] = valor(hijo.child_by_field_name("value"))
                else:                                 # argumento posicional = value
                    self.args["value"] = valor(hijo)

    def primero(self, *claves: str) -> str | None:
        for clave in claves:
            if self.args.get(clave):
                return self.args[clave][0]
        return None


def anotaciones(declaracion: Node) -> list[Anotacion]:
    for hijo in declaracion.children:
        if hijo.type == "modifiers":
            return [Anotacion(a) for a in hijo.children if a.type in ("annotation", "marker_annotation")]
    return []


def unir_rutas(base: str | None, ruta: str | None) -> str:
    partes = [p.strip("/") for p in (base or "", ruta or "") if p and p.strip("/")]
    return "/" + "/".join(partes)


def recorrer_nodos(nodo: Node, tipos: set[str]):
    pila = [nodo]
    while pila:
        actual = pila.pop()
        if actual.type in tipos:
            yield actual
        pila.extend(reversed(actual.children))


def mapeo_de_metodo(metodo: Node) -> tuple[Anotacion, str, str | None] | None:
    """(anotación, verbo HTTP, ruta) si el método tiene una anotación de mapeo."""
    for a in anotaciones(metodo):
        if a.nombre in MAPEOS:
            verbo = MAPEOS[a.nombre] or a.primero("method") or "ANY"
            return a, verbo, a.primero("value", "path")
    return None


# --- extractor ----------------------------------------------------------------

class ExtractorJava:
    nombre = NOMBRE

    def __init__(self) -> None:
        self.parser = Parser(JAVA)

    def extraer(self, raiz: Path) -> ResultadoExtraccion:
        resultado = ResultadoExtraccion()
        for archivo in recorrer(raiz, ("*.java",)):
            fuente = archivo.read_bytes()
            arbol = self.parser.parse(fuente)
            ruta = relativa(raiz, archivo)
            modulo = modulo_de(raiz, archivo)
            for decl in recorrer_nodos(arbol.root_node, {"class_declaration", "interface_declaration"}):
                anots = {a.nombre: a for a in anotaciones(decl)}
                if CONTROLADORES & anots.keys():
                    self._controlador(decl, anots, ruta, modulo, resultado)
                if "FeignClient" in anots:
                    self._feign(decl, anots["FeignClient"], ruta, modulo, resultado)
            if b"RestTemplate" in fuente or b"WebClient" in fuente:
                self._literales_http(arbol.root_node, ruta, modulo, resultado)
        return resultado

    def _controlador(self, decl: Node, anots: dict[str, Anotacion], ruta: str, modulo: str,
                     resultado: ResultadoExtraccion) -> None:
        clase = texto(decl.child_by_field_name("name"))
        base = anots["RequestMapping"].primero("value", "path") if "RequestMapping" in anots else None
        resultado.elementos.append(Elemento(
            tipo="componente", nombre=clase, padre=modulo, tecnologia="Spring MVC Controller",
            atributos={"ruta_base": base or "/"},
            evidencia=[Evidencia(ruta, linea(decl), linea_fin(decl), NOMBRE)],
        ))
        cuerpo = decl.child_by_field_name("body")
        for metodo in (cuerpo.named_children if cuerpo else []):
            if metodo.type != "method_declaration":
                continue
            mapeo = mapeo_de_metodo(metodo)
            if not mapeo:
                continue
            anotacion, verbo, sub = mapeo
            completa = unir_rutas(base, sub)
            resultado.elementos.append(Elemento(
                tipo="endpoint", nombre=f"{verbo} {completa}", padre=f"{modulo}/{clase}",
                tecnologia="REST",
                atributos={"metodo_http": verbo, "ruta": completa,
                           "metodo_java": texto(metodo.child_by_field_name("name"))},
                evidencia=[Evidencia(ruta, linea(anotacion.nodo), linea_fin(metodo), NOMBRE)],
            ))

    def _feign(self, decl: Node, anot: Anotacion, ruta: str, modulo: str,
               resultado: ResultadoExtraccion) -> None:
        interfaz = texto(decl.child_by_field_name("name"))
        destino = anot.primero("name", "value", "serviceId") or interfaz
        url = anot.primero("url")
        resultado.elementos.append(Elemento(
            tipo="componente", nombre=interfaz, padre=modulo, tecnologia="Feign client",
            atributos={"destino": destino, "url": url},
            evidencia=[Evidencia(ruta, linea(decl), linea_fin(decl), NOMBRE)],
        ))
        llamadas, evidencias = [], [Evidencia(ruta, linea(anot.nodo), linea_fin(anot.nodo), NOMBRE)]
        cuerpo = decl.child_by_field_name("body")
        for metodo in (cuerpo.named_children if cuerpo else []):
            if metodo.type == "method_declaration" and (m := mapeo_de_metodo(metodo)):
                anotacion, verbo, sub = m
                llamadas.append(f"{verbo} {unir_rutas(None, sub)}")
                evidencias.append(Evidencia(ruta, linea(anotacion.nodo), linea_fin(metodo), NOMBRE))
        resultado.relaciones.append(Relacion(
            origen=modulo,
            destino_nombre=url or destino,      # url puede ser "${rates.url}": lo resuelve MID
            tipo="invoca_HTTP", protocolo="HTTP",
            detalle="Feign " + ", ".join(llamadas) if llamadas else "Feign",
            externo=url is not None,
            evidencia=evidencias,
        ))

    def _literales_http(self, raiz_ast: Node, ruta: str, modulo: str,
                        resultado: ResultadoExtraccion) -> None:
        for lit in recorrer_nodos(raiz_ast, {"string_literal"}):
            contenido = "".join(valor(lit))
            m = RE_URL_LITERAL.match(contenido)
            if not m:
                continue
            host = m.group(2)
            if host in ("localhost", "127.0.0.1", "www.w3.org"):
                continue
            resultado.relaciones.append(Relacion(
                origen=modulo, destino_nombre=host, tipo="invoca_HTTP",
                protocolo=m.group(1).upper(), detalle=f"literal {contenido}",
                externo="." in host,
                evidencia=[Evidencia(ruta, linea(lit), linea_fin(lit), NOMBRE)],
            ))
