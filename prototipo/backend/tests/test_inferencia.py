"""Pruebas del motor de inferencia (RF-17) y de la evaluación (RF-27)."""
import pytest

from app.evaluacion import Metrica, comparar
from app.inferencia import normalizar
from app.orquestador import analizar_carpeta


@pytest.mark.parametrize("entrada,esperado", [
    ("Account-Service", "account"), ("orders_svc", "orders"), ("auth-mongodb", "auth-mongodb"),
    ("gateway", "gateway"), ("UserService", "user"),
])
def test_normalizar(entrada, esperado):
    assert normalizar(entrada) == esperado


def test_fusiona_compose_y_spring_y_asigna_confianza_alta(fixtures):
    g = analizar_carpeta(fixtures / "mini_feign")
    billing = g.nodos["billing"]
    assert billing.fuentes == {"compose", "spring_config"}
    [arista] = [a for a in g.aristas if a.tipo == "invoca_HTTP"]
    assert (arista.origen, arista.destino, arista.confianza) == ("billing", "customer", "alta")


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
