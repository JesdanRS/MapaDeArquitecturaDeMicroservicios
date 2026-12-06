"""Pruebas unitarias de los extractores (MAN y AEC) — una por patrón."""
from app.extractores.compose import ExtractorCompose
from app.extractores.java import ExtractorJava
from app.extractores.spring_config import ExtractorSpringConfig, host_de, resolver, Prop


# --- Docker Compose (RF-06) -----------------------------------------------------

def test_compose_detecta_todos_los_servicios_y_clasifica(fixtures):
    r = ExtractorCompose().extraer(fixtures / "mini_compose")
    tipos = {e.nombre: e.tipo for e in r.elementos}
    assert tipos == {"orders": "contenedor", "orders-db": "base_datos", "rabbit": "cola"}


def test_compose_guarda_linea_de_cada_servicio(fixtures):
    r = ExtractorCompose().extraer(fixtures / "mini_compose")
    lineas = {e.nombre: e.evidencia[0].linea_inicio for e in r.elementos}
    assert lineas == {"orders": 2, "orders-db": 9, "rabbit": 11}
    assert all(e.evidencia[0].archivo == "docker-compose.yml" for e in r.elementos)


def test_compose_depends_on_a_bd_es_usa_bd(fixtures):
    r = ExtractorCompose().extraer(fixtures / "mini_compose")
    rel = {(x.origen, x.destino_nombre): x.tipo for x in r.relaciones}
    assert rel == {("orders", "orders-db"): "usa_bd", ("orders", "rabbit"): "depende_de"}


# --- Configuración Spring (RF-12) ---------------------------------------------------

def test_spring_asocia_carpeta_con_nombre_y_resuelve_marcadores(fixtures):
    r = ExtractorSpringConfig().extraer(fixtures / "mini_feign")
    assert r.alias == {"billing": "billing-service", "customer": "customer-service"}
    assert r.propiedades["billing-service"]["server.servlet.context-path"] == "/billing"


def test_resolver_y_host():
    props = {"rates.url": Prop("https://api.rates.io", "a.yml", 1)}
    assert resolver("${rates.url}/latest", props) == "https://api.rates.io/latest"
    assert resolver("${NO_EXISTE:defecto}", props) == "defecto"
    assert host_de("http://auth-service:5000/uaa") == ("http", "auth-service")
    assert host_de("lb://account-service") == ("lb", "account-service")
    assert host_de("jdbc:postgresql://orders-db:5432/x") == ("postgresql", "orders-db")


# --- Java con tree-sitter (RF-09, RF-10) ----------------------------------------------

def test_java_endpoints_unen_ruta_de_clase_y_metodo(fixtures):
    r = ExtractorJava().extraer(fixtures / "mini_feign")
    endpoints = sorted(e.nombre for e in r.elementos if e.tipo == "endpoint")
    assert endpoints == ["DELETE /invoices/{id}", "GET /customers/{id}", "GET /invoices/{id}", "POST /invoices"]


def test_java_feign_genera_invoca_http_con_evidencia(fixtures):
    r = ExtractorJava().extraer(fixtures / "mini_feign")
    [rel] = r.relaciones
    assert (rel.origen, rel.destino_nombre, rel.tipo) == ("billing", "customer-service", "invoca_HTTP")
    assert rel.detalle == "Feign GET /customers/{id}"
    assert rel.evidencia[0].archivo.endswith("CustomerClient.java")
    assert rel.evidencia[0].linea_inicio == 7          # línea de @FeignClient


def test_java_resttemplate_literal_y_externo(fixtures):
    r = ExtractorJava().extraer(fixtures / "mini_resttemplate")
    rel = {x.destino_nombre: x for x in r.relaciones}
    assert rel["inventory"].externo is False and rel["inventory"].evidencia[0].linea_inicio == 11
    assert rel["api.tracking.example.com"].externo is True
    assert "ghost-service" in rel                        # Feign hacia un servicio que no existe
