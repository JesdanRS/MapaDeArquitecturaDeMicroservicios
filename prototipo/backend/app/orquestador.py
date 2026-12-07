"""Orquestador de análisis: etapas, estado y eventos (RF-04, RF-05, RF-18).

Secuencia (sección 2 de CLAUDE.md):
  En cola -> En curso [Obteniendo copia -> Analizando manifiestos ->
  Analizando código -> Infiriendo dependencias -> Guardando grafo -> Limpiando]
  -> Completado | Fallido (con etapa y motivo)

El grafo se guarda en UNA transacción (RNF-21): si algo falla no quedan
grafos parciales. La copia temporal se borra siempre.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config, db, modelos
from .extractores import CODIGO, MANIFIESTOS
from .extractores.base import ResultadoExtraccion
from .inferencia import Grafo, inferir
from .seguridad import validar_ruta_local, validar_url_git

log = logging.getLogger("orquestador")
RE_SHA = re.compile(r"^[0-9a-f]{7,40}$")
RE_REF = re.compile(r"^[\w./-]{1,200}$")


class ErrorAnalisis(Exception):
    pass


# --- estado ------------------------------------------------------------------

def _actualizar(analisis_id: int, mensaje: str | None = None, **campos) -> None:
    with db.SesionLocal() as s:
        a = s.get(modelos.Analisis, analisis_id)
        for k, v in campos.items():
            setattr(a, k, v)
        if mensaje:
            a.eventos = [*(a.eventos or []), {
                "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "etapa": a.etapa, "mensaje": mensaje}]
        s.commit()


# --- obtención de la copia (almacén temporal) ----------------------------------

def _git(*args: str, cwd: Path | None = None) -> str:
    """Ejecuta git SIN shell, con lista de argumentos y sin prompts (RNF-10).

    Lista blanca de protocolos: solo HTTPS está permitido. Se desactivan las
    redirecciones HTTP para que una URL HTTPS con redirección no acabe
    saltándose el bloqueo de IP privadas de `validar_url_git`.
    """
    entorno = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "echo"}
    r = subprocess.run(["git",
                        "-c", "core.hooksPath=/dev/null",
                        "-c", "protocol.allow=never",
                        "-c", "protocol.https.allow=always",
                        "-c", "protocol.file.allow=never",
                        "-c", "http.followRedirects=false",
                        *args],
                       cwd=cwd, capture_output=True, text=True, timeout=config.GIT_TIMEOUT_S,
                       env=entorno, shell=False, check=False)
    if r.returncode != 0:
        raise ErrorAnalisis(f"git {args[0]} falló: {r.stderr.strip()[:300]}")
    return r.stdout.strip()


def obtener_copia(origen: str, url: str, referencia: str | None, destino: Path) -> str | None:
    """Deja el repositorio en `destino` y devuelve el commit analizado."""
    if referencia and not RE_REF.match(referencia):
        raise ErrorAnalisis("Referencia (rama/tag/commit) inválida")
    if origen == "local":
        fuente = validar_ruta_local(url)
        sha = None
        if (fuente / ".git").exists():
            try:
                sha = _git("rev-parse", "HEAD", cwd=fuente)
            except ErrorAnalisis:
                sha = None
        shutil.copytree(fuente, destino, symlinks=True,
                        ignore=shutil.ignore_patterns(".git", "node_modules", "target", "build"))
        return sha

    url = validar_url_git(url)
    if referencia and RE_SHA.match(referencia):
        _git("clone", "--no-checkout", "--", url, str(destino))
        _git("checkout", "--detach", referencia, cwd=destino)
    else:
        rama = ["--branch", referencia] if referencia else []
        _git("clone", "--depth", "1", *rama, "--", url, str(destino))
    return _git("rev-parse", "HEAD", cwd=destino)


# --- persistencia (RF-18) -------------------------------------------------------

def persistir_grafo(analisis_id: int, grafo: Grafo) -> tuple[int, int]:
    """Guarda elementos, relaciones y evidencias en una sola transacción."""

    def profundidad(clave: str) -> int:
        n, p = 0, grafo.nodos[clave].padre
        while p:
            n, p = n + 1, grafo.nodos[p].padre
        return n

    with db.SesionLocal() as s, s.begin():
        ids: dict[str, int] = {}
        for nodo in sorted(grafo.nodos.values(), key=lambda n: profundidad(n.clave)):
            if not nodo.evidencia:
                raise ErrorAnalisis(f"Elemento sin evidencia: {nodo.nombre}")   # trazabilidad obligatoria
            el = modelos.Elemento(
                analisis_id=analisis_id, padre_id=ids.get(nodo.padre) if nodo.padre else None,
                clave=nodo.clave, nombre=nodo.nombre, tipo=nodo.tipo, nivel_c4=nodo.nivel_c4,
                tecnologia=nodo.tecnologia, atributos={**nodo.atributos, "fuentes": sorted(nodo.fuentes)},
                evidencias=[modelos.Evidencia(archivo=e.archivo, linea_inicio=e.linea_inicio,
                                              linea_fin=e.linea_fin, extractor=e.extractor)
                            for e in nodo.evidencia])
            s.add(el)
            s.flush()
            ids[nodo.clave] = el.id
        for a in grafo.aristas:
            if not a.evidencia:
                raise ErrorAnalisis(f"Relación sin evidencia: {a.origen} -> {a.destino}")
            s.add(modelos.Relacion(
                analisis_id=analisis_id, origen_id=ids[a.origen], destino_id=ids[a.destino],
                tipo=a.tipo, protocolo=a.protocolo, confianza=a.confianza,
                detalle="; ".join(a.detalle) or None,
                evidencias=[modelos.Evidencia(archivo=e.archivo, linea_inicio=e.linea_inicio,
                                              linea_fin=e.linea_fin, extractor=e.extractor)
                            for e in a.evidencia]))
        # el commit ocurre al salir de s.begin(); ante una excepción se hace rollback
    return len(grafo.nodos), len(grafo.aristas)


# --- análisis completo ------------------------------------------------------------

def analizar_carpeta(raiz: Path) -> Grafo:
    """Etapas puras (sin BD). Útil también para pruebas y para la CLI."""
    resultado = ResultadoExtraccion()
    for ex in [*MANIFIESTOS, *CODIGO]:
        resultado.unir(ex.extraer(raiz))
    return inferir(resultado)


def ejecutar_analisis(analisis_id: int) -> None:
    inicio = time.perf_counter()
    with db.SesionLocal() as s:
        a = s.get(modelos.Analisis, analisis_id)
        origen, url, referencia = a.repositorio.origen, a.repositorio.url, a.referencia

    config.TEMP_DIR.mkdir(parents=True, exist_ok=True)
    temporal = Path(tempfile.mkdtemp(prefix=f"analisis_{analisis_id}_", dir=config.TEMP_DIR))
    etapa = "Obteniendo copia"
    try:
        _actualizar(analisis_id, "Copiando el repositorio al almacén temporal", estado="En curso", etapa=etapa)
        copia = temporal / "repo"
        sha = obtener_copia(origen, url, referencia, copia)
        _actualizar(analisis_id, f"Commit {sha or 'sin git'}", commit_sha=sha)

        resultado = ResultadoExtraccion()
        etapa = "Analizando manifiestos"
        _actualizar(analisis_id, "Docker Compose", etapa=etapa)
        for ex in MANIFIESTOS:
            parcial = ex.extraer(copia)
            resultado.unir(parcial)
            _actualizar(analisis_id, f"{ex.nombre}: {len(parcial.elementos)} elementos, "
                                     f"{len(parcial.relaciones)} relaciones")

        etapa = "Analizando código"
        _actualizar(analisis_id, "Configuración Spring y código Java (tree-sitter)", etapa=etapa)
        for ex in CODIGO:
            parcial = ex.extraer(copia)
            resultado.unir(parcial)
            _actualizar(analisis_id, f"{ex.nombre}: {len(parcial.elementos)} elementos, "
                                     f"{len(parcial.relaciones)} relaciones")

        etapa = "Infiriendo dependencias"
        _actualizar(analisis_id, "Normalizando nombres y resolviendo destinos", etapa=etapa)
        grafo = inferir(resultado)

        etapa = "Guardando grafo"
        _actualizar(analisis_id, "Transacción única", etapa=etapa)
        n_el, n_rel = persistir_grafo(analisis_id, grafo)

        _actualizar(analisis_id, f"Grafo guardado: {n_el} elementos, {n_rel} relaciones",
                    estado="Completado", etapa="Terminado",
                    finalizado_en=datetime.now(timezone.utc),
                    duracion_s=round(time.perf_counter() - inicio, 2))
    except Exception as e:  # noqa: BLE001 — cualquier fallo marca el análisis como Fallido
        log.exception("Análisis %s falló en %s", analisis_id, etapa)
        _actualizar(analisis_id, f"Error: {e}", estado="Fallido", etapa=etapa,
                    motivo_error=str(e)[:1000], finalizado_en=datetime.now(timezone.utc),
                    duracion_s=round(time.perf_counter() - inicio, 2))
    finally:
        borrar_copia(temporal)   # nunca queda código en disco


def borrar_copia(ruta: Path) -> None:
    """Borra la copia temporal. En Windows git deja archivos de solo lectura en
    .git/objects, así que se les quita ese atributo y se reintenta."""
    def quitar_solo_lectura(funcion, camino, _exc):
        os.chmod(camino, stat.S_IWRITE)
        funcion(camino)

    try:
        shutil.rmtree(ruta, onexc=quitar_solo_lectura)
    except FileNotFoundError:
        pass
    except OSError:
        log.exception("No se pudo borrar la copia temporal %s", ruta)
