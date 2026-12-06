"""AEC/MID — Configuración de Spring (RF-12 mínimo, HU-12).

1. Asocia cada módulo (carpeta) con su `spring.application.name`.
2. Une la configuración propia del módulo con la del Config Server
   (`shared/<servicio>.yml` y `shared/application.yml`).
3. Deriva relaciones a partir de propiedades conocidas:
   - eureka...defaultZone            -> se_registra_en
   - spring.cloud.config.uri         -> invoca_HTTP (Config Server)
   - zuul.routes.* / gateway.routes  -> enruta_a
   - spring.data.mongodb.host, datasource.url, redis.host -> usa_bd
   - cualquier otra URL http(s)://host  -> invoca_HTTP
Los marcadores `${VAR:defecto}` se resuelven con el valor por defecto o con
otra propiedad del mismo servicio.

Pendiente para Sprint 2: mensajería (spring.rabbitmq / spring.kafka) y
Spring Cloud Gateway con predicados complejos.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import yaml_lineas as yl
from .base import Evidencia, Elemento, Relacion, ResultadoExtraccion, modulo_de, recorrer, relativa

NOMBRE = "spring_config"
PATRONES = ("*.yml", "*.yaml", "*.properties")

RE_URL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:)?([a-z][a-z0-9+.-]*)://([^/:;?,\s]+)", re.IGNORECASE)
RE_MARCADOR = re.compile(r"\$\{([^}:]+)(?::([^}]*))?\}")
CLAVES_BD = ("spring.data.mongodb.host", "spring.data.mongodb.uri", "spring.datasource.url",
             "spring.redis.host", "spring.data.redis.host")


@dataclass
class Prop:
    valor: str
    archivo: str
    linea: int


def host_de(valor: str) -> tuple[str | None, str | None]:
    """('http', 'auth-service') para 'http://auth-service:5000/uaa'."""
    m = RE_URL.match(valor.strip())
    if not m:
        return None, None
    return m.group(1).lower(), m.group(2)


def resolver(valor: str, props: dict[str, Prop], profundidad: int = 0) -> str:
    """Resuelve ${clave:defecto} usando otras propiedades o el valor por defecto."""
    if profundidad > 5:
        return valor

    def reemplazo(m: re.Match) -> str:
        clave, defecto = m.group(1), m.group(2)
        if clave in props:
            return resolver(props[clave].valor, props, profundidad + 1)
        return defecto if defecto is not None else m.group(0)

    return RE_MARCADOR.sub(reemplazo, valor)


def leer_propiedades(raiz: Path, archivo: Path) -> dict[str, Prop]:
    ruta = relativa(raiz, archivo)
    texto = archivo.read_text(encoding="utf-8", errors="replace")
    props: dict[str, Prop] = {}
    if archivo.suffix == ".properties":
        for i, linea in enumerate(texto.splitlines(), start=1):
            linea = linea.strip()
            if linea and not linea.startswith(("#", "!")) and "=" in linea:
                clave, valor = linea.split("=", 1)
                props[clave.strip()] = Prop(valor.strip(), ruta, i)
        return props
    for doc in yl.documentos(texto):
        for clave, valor, linea in yl.aplanar(doc):
            props.setdefault(clave, Prop(valor, ruta, linea))
    return props


def es_config_propia(archivo: Path) -> bool:
    """bootstrap/application del propio módulo (src/main/resources)."""
    nombre = archivo.stem
    return archivo.parent.name == "resources" and (
        nombre in ("bootstrap", "application") or nombre.startswith(("application-", "bootstrap-")))


class ExtractorSpringConfig:
    nombre = NOMBRE

    def extraer(self, raiz: Path) -> ResultadoExtraccion:
        resultado = ResultadoExtraccion()
        propias: dict[str, dict[str, Prop]] = {}      # módulo -> props
        compartidas: dict[str, dict[str, Prop]] = {}  # servicio | "*" -> props (Config Server)

        for archivo in recorrer(raiz, PATRONES):
            if "docker-compose" in archivo.name or archivo.name.startswith("compose"):
                continue
            if es_config_propia(archivo):
                modulo = modulo_de(raiz, archivo)
                for k, p in leer_propiedades(raiz, archivo).items():
                    propias.setdefault(modulo, {}).setdefault(k, p)
            elif archivo.parent.name in ("shared", "config-repo", "config"):
                destino = "*" if archivo.stem == "application" else archivo.stem
                compartidas.setdefault(destino, {}).update(leer_propiedades(raiz, archivo))

        for modulo, props in propias.items():
            nombre_prop = props.get("spring.application.name")
            if not nombre_prop:
                continue
            servicio = resolver(nombre_prop.valor, props)
            resultado.alias[modulo] = servicio

            usa_config_server = "spring.cloud.config.uri" in props
            todas: dict[str, Prop] = {}
            if usa_config_server:
                todas.update(compartidas.get("*", {}))
                todas.update(compartidas.get(servicio, {}))
            todas.update(props)

            puerto = todas.get("server.port")
            resultado.elementos.append(Elemento(
                tipo="contenedor",
                nombre=servicio,
                padre=None,
                tecnologia="Spring Boot",
                atributos={"modulo": modulo, "puerto": puerto.valor if puerto else None,
                           "fuente": "spring"},
                evidencia=[Evidencia(nombre_prop.archivo, nombre_prop.linea, nombre_prop.linea, NOMBRE)],
            ))
            resultado.propiedades[servicio] = {k: resolver(p.valor, todas) for k, p in todas.items()}
            resultado.relaciones.extend(self._relaciones(servicio, todas))
        return resultado

    def _relaciones(self, servicio: str, props: dict[str, Prop]) -> list[Relacion]:
        relaciones: list[Relacion] = []

        def agregar(destino: str, tipo: str, protocolo: str, p: Prop, detalle: str, externo=False):
            relaciones.append(Relacion(
                origen=servicio, destino_nombre=destino, tipo=tipo, protocolo=protocolo,
                detalle=detalle, externo=externo,
                evidencia=[Evidencia(p.archivo, p.linea, p.linea, NOMBRE)],
            ))

        rutas_zuul: dict[str, dict[str, Prop]] = {}
        for clave, p in props.items():
            valor = resolver(p.valor, props)

            # Rutas de Zuul: zuul.routes.<ruta>.(serviceId|url|path)
            m = re.match(r"zuul\.routes\.([^.]+)\.(serviceId|url|path)$", clave)
            if m:
                rutas_zuul.setdefault(m.group(1), {})[m.group(2)] = Prop(valor, p.archivo, p.linea)
                continue
            # Spring Cloud Gateway: spring.cloud.gateway.routes[i].uri = lb://servicio
            if re.match(r"spring\.cloud\.gateway\.routes\[\d+\]\.uri$", clave):
                esquema, host = host_de(valor)
                if host:
                    agregar(host, "enruta_a", "HTTP", p, f"gateway {valor}")
                continue

            esquema, host = host_de(valor)
            if "defaultzone" in clave.lower() and host:
                agregar(host, "se_registra_en", "HTTP", p, "Eureka")
            elif clave == "spring.cloud.config.uri" and host:
                agregar(host, "invoca_HTTP", "HTTP", p, "Config Server")
            elif clave in CLAVES_BD:
                agregar(host or valor, "usa_bd", (esquema or "TCP").upper(), p, clave)
            elif esquema in ("http", "https") and host:
                externo = "." in host and not host.replace(".", "").isdigit()
                agregar(host, "invoca_HTTP", esquema.upper(), p, clave, externo=externo)

        for ruta, partes in rutas_zuul.items():
            destino = partes.get("serviceId") or partes.get("url")
            if not destino:
                continue
            nombre = host_de(destino.valor)[1] or destino.valor
            camino = partes["path"].valor if "path" in partes else ""
            agregar(nombre, "enruta_a", "HTTP", destino, f"zuul {camino}".strip())
        return relaciones
