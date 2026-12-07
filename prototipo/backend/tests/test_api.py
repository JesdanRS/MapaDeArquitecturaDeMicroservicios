"""Pruebas de punta a punta de la API (RF-01, RF-04, RF-05, RF-18, RF-20, RF-22)
y de la atomicidad del guardado (RNF-21)."""
from sqlalchemy import func, select

from app import db, modelos, orquestador
from app.extractores.base import Evidencia
from app.inferencia import Grafo, NodoGrafo


def _registrar(cliente, carpeta="mini_feign"):
    r = cliente.post("/repositorios", json={"nombre": carpeta, "origen": "local", "url": carpeta})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_flujo_completo(cliente):
    repo_id = _registrar(cliente)
    r = cliente.post("/analisis", json={"repositorio_id": repo_id})
    assert r.status_code == 202
    analisis = cliente.get(f"/analisis/{r.json()['id']}").json()
    assert analisis["estado"] == "Completado", analisis
    etapas = [e["etapa"] for e in analisis["eventos"]]
    assert etapas[0] == "Obteniendo copia" and "Guardando grafo" in etapas

    vista = cliente.get(f"/analisis/{analisis['id']}/vistas/contenedores").json()
    aristas = [e["data"] for e in vista["elementos"] if "source" in e["data"]]
    assert any(a["tipo"] == "invoca_HTTP" and a["confianza"] == "alta" for a in aristas)

    # trazabilidad: la relación tiene evidencias de los DOS extractores
    # (CustomerClient.java por Feign, bootstrap.yml por la URL) -> confianza alta
    rel = next(a for a in aristas if a["tipo"] == "invoca_HTTP")
    ev = cliente.get(f"/relaciones/{rel['relacion_id']}/evidencia").json()
    archivos = {e["archivo"] for e in ev["evidencias"]}
    assert any(a.endswith("CustomerClient.java") for a in archivos)
    assert any(a.endswith("bootstrap.yml") for a in archivos)
    java_ev = next(e for e in ev["evidencias"] if e["archivo"].endswith("CustomerClient.java"))
    frag = cliente.get(f"/evidencias/{java_ev['id']}/fragmento").json()
    assert any("@FeignClient" in l["texto"] for l in frag["lineas"])

    # nivel 3: componentes del contenedor billing
    billing = next(e["data"] for e in vista["elementos"] if e["data"].get("label") == "billing-service")
    comp = cliente.get(f"/analisis/{analisis['id']}/vistas/componentes/{billing['id']}").json()
    nombres = {e["data"]["label"] for e in comp["elementos"] if "source" not in e["data"]}
    assert {"BillingController", "CustomerClient"} <= nombres

    dsl = cliente.get(f"/analisis/{analisis['id']}/exportar/structurizr").text
    assert dsl.startswith("workspace") and "container" in dsl and "invoca_HTTP" in dsl


def test_cada_elemento_tiene_al_menos_una_evidencia(cliente):
    repo_id = _registrar(cliente, "mini_resttemplate")
    analisis_id = cliente.post("/analisis", json={"repositorio_id": repo_id}).json()["id"]
    with db.SesionLocal() as s:
        elementos = s.scalars(select(modelos.Elemento).where(modelos.Elemento.analisis_id == analisis_id)).all()
        assert elementos and all(e.evidencias for e in elementos)          # RF-18: 100 %


def test_ruta_fuera_de_datos_se_rechaza(cliente):
    r = cliente.post("/repositorios", json={"nombre": "x", "origen": "local", "url": "../../.."})
    assert r.status_code == 422


def test_url_http_o_interna_se_rechaza(cliente):
    for url in ("http://github.com/a/b", "https://127.0.0.1/a", "https://10.0.0.5/repo", "file:///etc"):
        r = cliente.post("/repositorios", json={"nombre": "x", "origen": "git", "url": url})
        assert r.status_code == 422, url


def test_fallo_marca_fallido_sin_grafo_parcial(cliente, monkeypatch):
    """Un nodo sin evidencia a mitad del guardado provoca rollback completo."""
    def grafo_roto(_resultado):
        g = Grafo()
        g.nodos["a"] = NodoGrafo(clave="a", tipo="contenedor", nombre="a",
                                 evidencia=[Evidencia("x.yml", 1, 1)])
        g.nodos["b"] = NodoGrafo(clave="b", tipo="contenedor", nombre="b", evidencia=[])
        return g

    monkeypatch.setattr(orquestador, "inferir", grafo_roto)
    repo_id = _registrar(cliente, "mini_compose")
    analisis_id = cliente.post("/analisis", json={"repositorio_id": repo_id}).json()["id"]
    a = cliente.get(f"/analisis/{analisis_id}").json()
    assert a["estado"] == "Fallido"
    assert a["etapa"] == "Guardando grafo" and "sin evidencia" in a["motivo_error"]
    with db.SesionLocal() as s:
        n = s.scalar(select(func.count()).select_from(modelos.Elemento)
                     .where(modelos.Elemento.analisis_id == analisis_id))
    assert n == 0
