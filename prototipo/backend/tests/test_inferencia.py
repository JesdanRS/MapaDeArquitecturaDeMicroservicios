"""Pruebas del motor de inferencia (RF-17) y de la evaluación (RF-27)."""
import pytest

from app.evaluacion import Metrica, comparar
from app.extractores.base import Elemento, Evidencia, Relacion, ResultadoExtraccion
from app.inferencia import inferir, normalizar
from app.orquestador import analizar_carpeta


@pytest.mark.parametrize("entrada,esperado", [
    ("Account-Service", "account"), ("orders_svc", "orders"), ("auth-mongodb", "auth-mongodb"),
    ("gateway", "gateway"), ("UserService", "user"),
])
def test_normalizar(entrada, esperado):
    assert normalizar(entrada) == esperado


def test_fusiona_compose_y_spring_y_asigna_confianza_alta(fixtures):
    """La MISMA arista detectada por dos extractores (Feign en el código y la
    URL en bootstrap.yml) sube a confianza 'alta'."""
    g = analizar_carpeta(fixtures / "mini_feign")
    billing = g.nodos["billing"]
    assert billing.fuentes == {"compose", "spring_config"}
    [arista] = [a for a in g.aristas if a.tipo == "invoca_HTTP"]
    assert (arista.origen, arista.destino, arista.confianza) == ("billing", "customer", "alta")
    assert arista.fuentes == {"java", "spring_config"}


def test_confianza_media_aunque_el_nodo_destino_tenga_varias_fuentes():
    """Una arista detectada por UN solo extractor es 'media', aun cuando el
    nodo destino aparezca en varias fuentes (fusión de nodo no infla la arista)."""
    r = ResultadoExtraccion()
    ev = Evidencia("docker-compose.yml", 1, 1, "compose")
    r.elementos.append(Elemento("contenedor", "a", padre=None, evidencia=[ev]))
    r.elementos.append(Elemento("contenedor", "b", padre=None, evidencia=[ev]))
    r.elementos.append(Elemento("contenedor", "b", padre=None,
                                evidencia=[Evidencia("b/bootstrap.yml", 1, 1, "spring_config")]))
    r.relaciones.append(Relacion(origen="a", destino_nombre="b", tipo="invoca_HTTP",
                                 protocolo="HTTP", evidencia=[Evidencia("a/Cliente.java", 5, 5, "java")]))
    g = inferir(r)
    assert g.nodos["b"].fuentes == {"compose", "spring_config"}
    [arista] = g.aristas
    assert arista.fuentes == {"java"} and arista.confianza == "media"


def test_endpoints_con_context_path_y_jerarquia(fixtures):
    g = analizar_carpeta(fixtures / "mini_feign")
    endpoints = {n.nombre for n in g.nodos.values() if n.tipo == "endpoint" and n.padre.startswith("billing/")}
    assert endpoints == {"GET /billing/invoices/{id}", "POST /billing/invoices", "DELETE /billing/invoices/{id}"}
    assert g.nodos["billing/BillingController"].padre == "billing"


def test_destino_desconocido_y_externo(fixtures):
    g = analizar_carpeta(fixtures / "mini_resttemplate")
    por_destino = {a.destino: a for a in g.aristas}
    assert g.nodos["inventory"].tipo == "desconocido"
    assert por_destino["inventory"].confianza == "baja"
    assert g.nodos["ghost"].tipo == "desconocido"
    assert g.nodos["api.tracking.example.com"].tipo == "sistema_externo"


def test_todo_elemento_y_relacion_tiene_evidencia(fixtures):
    for repo in ("mini_compose", "mini_feign", "mini_resttemplate"):
        g = analizar_carpeta(fixtures / repo)
        assert all(n.evidencia for n in g.nodos.values())
        assert all(a.evidencia for a in g.aristas)


def test_metricas_caso_conocido():
    m = comparar("conexiones", {1, 2, 3, 4}, {2, 3, 4, 5, 6})
    assert (m.vp, m.fp, m.fn) == (3, 1, 2)
    assert m.precision == pytest.approx(0.75)
    assert m.exhaustividad == pytest.approx(0.6)
    assert m.f1 == pytest.approx(2 * 0.75 * 0.6 / 1.35)
    assert Metrica("x", 0, 0, 0).f1 == 0.0
