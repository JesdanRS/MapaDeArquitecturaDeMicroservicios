"""MAN — Analizador de Docker Compose (RF-06, HU-07).

Lee `services`, `image`, `ports` y `depends_on`. Cada servicio es un
contenedor C4; si la imagen o el nombre delatan una base de datos o un broker,
se clasifica como tal. Las dependencias de arranque (`depends_on`) se
convierten en `usa_bd` cuando apuntan a una base de datos y en `depende_de`
en el resto de casos.
"""
from __future__ import annotations

from pathlib import Path

from . import yaml_lineas as yl
from .base import Elemento, Evidencia, Relacion, ResultadoExtraccion, recorrer, relativa

NOMBRE = "compose"
PATRONES = ("docker-compose*.yml", "docker-compose*.yaml", "compose*.yml", "compose*.yaml")

# palabra clave en imagen/nombre -> (tipo, tecnología)
CLASIFICACION = [
    ("mongo", "base_datos", "MongoDB"),
    ("postgres", "base_datos", "PostgreSQL"),
    ("mysql", "base_datos", "MySQL"),
    ("mariadb", "base_datos", "MariaDB"),
    ("mssql", "base_datos", "SQL Server"),
    ("sqlserver", "base_datos", "SQL Server"),
    ("redis", "base_datos", "Redis"),
    ("cassandra", "base_datos", "Cassandra"),
    ("elasticsearch", "base_datos", "Elasticsearch"),
    ("rabbitmq", "cola", "RabbitMQ"),
    ("kafka", "cola", "Kafka"),
    ("activemq", "cola", "ActiveMQ"),
    ("nats", "cola", "NATS"),
]


def clasificar(nombre: str, imagen: str | None) -> tuple[str, str | None]:
    texto = f"{imagen or ''} {nombre}".lower()
    for clave, tipo, tecnologia in CLASIFICACION:
        if clave in texto:
            return tipo, tecnologia
    return "contenedor", None


class ExtractorCompose:
    nombre = NOMBRE

    def extraer(self, raiz: Path) -> ResultadoExtraccion:
        resultado = ResultadoExtraccion()
        archivos = list(recorrer(raiz, PATRONES))
        # Si hay un compose principal, los de override (dev, test) solo aportarían
        # duplicados; en el prototipo se prefiere el principal.
        principales = [a for a in archivos if a.name in ("docker-compose.yml", "docker-compose.yaml",
                                                          "compose.yml", "compose.yaml")]
        for archivo in principales or archivos:
            self._analizar_archivo(raiz, archivo, resultado)
        return resultado

    def _analizar_archivo(self, raiz: Path, archivo: Path, resultado: ResultadoExtraccion) -> None:
        ruta = relativa(raiz, archivo)
        for doc in yl.documentos(archivo.read_text(encoding="utf-8", errors="replace")):
            servicios, _ = yl.hijo(doc, "services")
            if servicios is None:
                continue
            tipos: dict[str, str] = {}
            pendientes: list[tuple[str, str, int]] = []
            for nombre, nodo, linea in yl.pares(servicios):
                imagen = yl.escalar(yl.hijo(nodo, "image")[0])
                build = yl.hijo(nodo, "build")[0]
                tipo, tecnologia = clasificar(nombre, imagen)
                tipos[nombre] = tipo
                fin = nodo.end_mark.line if nodo.end_mark else linea
                puertos = [p for p, _ in yl.lista_escalares(yl.hijo(nodo, "ports")[0])]
                resultado.elementos.append(Elemento(
                    tipo=tipo,
                    nombre=nombre,
                    tecnologia=tecnologia or ("Docker" if imagen or build else None),
                    atributos={"imagen": imagen, "puertos": puertos, "fuente": "docker-compose"},
                    evidencia=[Evidencia(ruta, linea, max(linea, fin), NOMBRE)],
                ))
                for destino, linea_dep in yl.lista_escalares(yl.hijo(nodo, "depends_on")[0]):
                    pendientes.append((nombre, destino, linea_dep))

            for origen, destino, linea_dep in pendientes:
                es_bd = tipos.get(destino) == "base_datos"
                resultado.relaciones.append(Relacion(
                    origen=origen,
                    destino_nombre=destino,
                    tipo="usa_bd" if es_bd else "depende_de",
                    protocolo="—" if not es_bd else "TCP",
                    detalle="depends_on",
                    evidencia=[Evidencia(ruta, linea_dep, linea_dep, NOMBRE)],
                ))
