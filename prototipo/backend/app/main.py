"""IW — API REST (FastAPI). Documentación OpenAPI en /docs (RNF-19).

Prototipo de predefensa: rebanada vertical
  repositorio -> manifiestos + código -> grafo con evidencia -> BD -> vista C4.
Sin autenticación todavía (HU-01, Sprint 1).
"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Response, status
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, db, esquemas, evaluacion, modelos, orquestador, vistas_c4
from .seguridad import OrigenInvalido, validar_ruta_local, validar_url_git

ROLES = ("Administrador", "Desarrollador", "Lector")


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    db.crear_tablas()
    with db.SesionLocal() as s:
        existentes = set(s.scalars(select(modelos.Rol.nombre)))
        s.add_all(modelos.Rol(nombre=r) for r in ROLES if r not in existentes)
        s.commit()
    yield


app = FastAPI(
    title="Reconstrucción del mapa de arquitectura de microservicios — Prototipo",
    version="0.1.0",
    description="Prototipo de Taller de Grado I. Analiza manifiestos, configuración y código Java "
                "para generar el grafo de dependencias y las vistas C4.",
    lifespan=ciclo_de_vida,
)

Sesion = Depends(db.obtener_sesion)


def _obtener(s: Session, modelo, id_: int):
    obj = s.get(modelo, id_)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{modelo.__tablename__} {id_} no existe")
    return obj


@app.get("/salud", tags=["sistema"])
def salud():
    return {"estado": "ok"}


# --- Repositorios (RF-01, RF-03; HU-02, HU-04) -----------------------------------

@app.post("/repositorios", response_model=esquemas.RepositorioOut, status_code=201, tags=["repositorios"])
def crear_repositorio(datos: esquemas.RepositorioCrear, s: Session = Sesion):
    try:
        if datos.origen == "git":
            url = validar_url_git(datos.url)
        else:
            validar_ruta_local(datos.url)
            url = datos.url
    except OrigenInvalido as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    repo = modelos.Repositorio(nombre=datos.nombre, origen=datos.origen, url=url)
    s.add(repo)
    s.commit()
    return repo


@app.get("/repositorios", response_model=list[esquemas.RepositorioOut], tags=["repositorios"])
def listar_repositorios(s: Session = Sesion):
    return s.scalars(select(modelos.Repositorio).order_by(modelos.Repositorio.id.desc())).all()


@app.patch("/repositorios/{repo_id}", response_model=esquemas.RepositorioOut, tags=["repositorios"])
def editar_repositorio(repo_id: int, datos: esquemas.RepositorioEditar, s: Session = Sesion):
    repo = _obtener(s, modelos.Repositorio, repo_id)
    repo.nombre = datos.nombre
    s.commit()
    return repo


@app.delete("/repositorios/{repo_id}", status_code=204, tags=["repositorios"])
def eliminar_repositorio(repo_id: int, s: Session = Sesion):
    s.delete(_obtener(s, modelos.Repositorio, repo_id))
    s.commit()
    return Response(status_code=204)


# --- Análisis (RF-04, RF-05; HU-05, HU-06) ------------------------------------------

@app.post("/analisis", response_model=esquemas.AnalisisOut, status_code=202, tags=["analisis"])
def lanzar_analisis(datos: esquemas.AnalisisCrear, tareas: BackgroundTasks, s: Session = Sesion):
    _obtener(s, modelos.Repositorio, datos.repositorio_id)
    analisis = modelos.Analisis(repositorio_id=datos.repositorio_id, referencia=datos.referencia,
                                estado="En cola", etapa="En cola", eventos=[])
    s.add(analisis)
    s.commit()
    tareas.add_task(orquestador.ejecutar_analisis, analisis.id)   # responde de inmediato
    return analisis


@app.get("/analisis", response_model=list[esquemas.AnalisisOut], tags=["analisis"])
def listar_analisis(repositorio_id: int | None = None, s: Session = Sesion):
    q = select(modelos.Analisis).order_by(modelos.Analisis.id.desc())
    if repositorio_id is not None:
        q = q.where(modelos.Analisis.repositorio_id == repositorio_id)
    return s.scalars(q).all()


@app.get("/analisis/{analisis_id}", response_model=esquemas.AnalisisOut, tags=["analisis"])
def estado_analisis(analisis_id: int, s: Session = Sesion):
    return _obtener(s, modelos.Analisis, analisis_id)


def _completado(s: Session, analisis_id: int) -> modelos.Analisis:
    a = _obtener(s, modelos.Analisis, analisis_id)
    if a.estado != "Completado":
        raise HTTPException(status.HTTP_409_CONFLICT, f"El análisis está en estado '{a.estado}'")
    return a


# --- Grafo y vistas C4 (RF-18 a RF-21; HU-14, HU-15) ----------------------------------

@app.get("/analisis/{analisis_id}/grafo", tags=["vistas"], summary="Vista de contenedores (alias)")
def grafo(analisis_id: int, s: Session = Sesion):
    return vistas_c4.vista_contenedores(s, _completado(s, analisis_id))


@app.get("/analisis/{analisis_id}/vistas/contexto", tags=["vistas"])
def vista_contexto(analisis_id: int, s: Session = Sesion):
    return vistas_c4.vista_contexto(s, _completado(s, analisis_id))


@app.get("/analisis/{analisis_id}/vistas/contenedores", tags=["vistas"])
def vista_contenedores(analisis_id: int, s: Session = Sesion):
    return vistas_c4.vista_contenedores(s, _completado(s, analisis_id))


@app.get("/analisis/{analisis_id}/vistas/componentes/{elemento_id}", tags=["vistas"])
def vista_componentes(analisis_id: int, elemento_id: int, s: Session = Sesion):
    try:
        return vistas_c4.vista_componentes(s, _completado(s, analisis_id), elemento_id)
    except KeyError:
        raise HTTPException(404, "El contenedor no pertenece a este análisis") from None


@app.get("/elementos/{elemento_id}", response_model=esquemas.ElementoOut, tags=["trazabilidad"])
def elemento(elemento_id: int, s: Session = Sesion):
    return _obtener(s, modelos.Elemento, elemento_id)


@app.get("/relaciones/{relacion_id}/evidencia", response_model=esquemas.RelacionOut, tags=["trazabilidad"])
def evidencia_relacion(relacion_id: int, s: Session = Sesion):
    return _obtener(s, modelos.Relacion, relacion_id)


@app.get("/evidencias/{evidencia_id}/fragmento", tags=["trazabilidad"],
         summary="Líneas de código de una evidencia (solo repos locales; no se guarda en la BD)")
def fragmento(evidencia_id: int, contexto: int = 2, s: Session = Sesion):
    ev = _obtener(s, modelos.Evidencia, evidencia_id)
    elemento_ = s.get(modelos.Elemento, ev.elemento_id) if ev.elemento_id else None
    analisis_id = elemento_.analisis_id if elemento_ else s.get(modelos.Relacion, ev.relacion_id).analisis_id
    repo = s.get(modelos.Analisis, analisis_id).repositorio
    if repo.origen != "local":
        raise HTTPException(404, "La copia temporal ya se eliminó; el fragmento solo está disponible "
                                 "para repositorios locales")
    try:
        base = validar_ruta_local(repo.url)
    except OrigenInvalido as e:
        raise HTTPException(404, str(e)) from e
    archivo = (base / ev.archivo).resolve()
    if base not in archivo.parents or not archivo.is_file():
        raise HTTPException(404, "Archivo no disponible")
    lineas = archivo.read_text(encoding="utf-8", errors="replace").splitlines()
    desde = max(1, ev.linea_inicio - contexto)
    hasta = min(len(lineas), ev.linea_fin + contexto, desde + 60)
    return {"archivo": ev.archivo, "desde": desde, "hasta": hasta,
            "resaltado": [ev.linea_inicio, ev.linea_fin],
            "lineas": [{"n": i, "texto": lineas[i - 1]} for i in range(desde, hasta + 1)]}


# --- Exportación (RF-22; HU-16) --------------------------------------------------------

@app.get("/analisis/{analisis_id}/exportar/structurizr", response_class=PlainTextResponse, tags=["exportar"])
def exportar_dsl(analisis_id: int, s: Session = Sesion):
    a = _completado(s, analisis_id)
    return PlainTextResponse(vistas_c4.exportar_structurizr(s, a), headers={
        "Content-Disposition": f'attachment; filename="workspace-{analisis_id}.dsl"'})


@app.get("/analisis/{analisis_id}/exportar/json", tags=["exportar"])
def exportar_json(analisis_id: int, s: Session = Sesion):
    return vistas_c4.exportar_json(s, _completado(s, analisis_id))


# --- Evaluación (RF-27, ejemplo) ----------------------------------------------------------

@app.post("/analisis/{analisis_id}/evaluacion", response_model=list[esquemas.MetricaOut], tags=["evaluacion"])
def evaluar(analisis_id: int, referencia: esquemas.ReferenciaEvaluacion, s: Session = Sesion):
    _completado(s, analisis_id)
    return [m.como_dict() for m in evaluacion.evaluar(s, analisis_id, referencia.model_dump())]


@app.get("/analisis/{analisis_id}/evaluacion.csv", response_class=PlainTextResponse, tags=["evaluacion"])
def evaluacion_csv(analisis_id: int, s: Session = Sesion):
    filas = s.scalars(select(modelos.Evaluacion).where(modelos.Evaluacion.analisis_id == analisis_id)).all()
    if not filas:
        raise HTTPException(404, "Todavía no se evaluó este análisis")
    metricas = [evaluacion.Metrica(f.caracteristica, f.vp, f.fp, f.fn) for f in filas]
    return PlainTextResponse(evaluacion.a_csv(metricas), media_type="text/csv")


@app.get("/referencias/{nombre}", tags=["evaluacion"], summary="Referencia de ejemplo guardada en datos/referencia")
def referencia(nombre: str):
    ruta = (config.DATOS_DIR / "referencia" / f"{nombre}.json").resolve()
    if config.DATOS_DIR not in ruta.parents or not ruta.is_file():
        raise HTTPException(404, "Referencia no encontrada")
    return json.loads(ruta.read_text(encoding="utf-8"))


# --- Interfaz web estática ---------------------------------------------------------------

if Path(config.WEB_DIR).is_dir():
    app.mount("/app", StaticFiles(directory=config.WEB_DIR, html=True), name="web")


@app.get("/", include_in_schema=False)
def inicio():
    return RedirectResponse("/app/")
