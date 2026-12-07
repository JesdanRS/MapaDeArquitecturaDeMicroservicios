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


def test_spring_detecta_rabbit_mail_y_turbine(tmp_path):
    """RabbitMQ (usa_cola), SMTP (externo) y Hystrix Turbine stream."""
    carpeta = tmp_path / "monitoring/src/main/resources"
    carpeta.mkdir(parents=True)
    (carpeta / "bootstrap.yml").write_text(
        "spring:\n"
        "  application:\n"
        "    name: monitoring\n"
        "  rabbitmq:\n"
        "    host: rabbitmq\n"
        "  mail:\n"
        "    host: smtp.gmail.com\n"
        "turbine:\n"
        "  stream:\n"
        "    host: turbine-stream-service\n",
        encoding="utf-8",
    )
    r = ExtractorSpringConfig().extraer(tmp_path)
    por_destino = {x.destino_nombre: x for x in r.relaciones}
    assert por_destino["rabbitmq"].tipo == "usa_cola"
    assert por_destino["rabbitmq"].protocolo == "AMQP"
    assert por_destino["smtp.gmail.com"].tipo == "invoca_HTTP"
    assert por_destino["smtp.gmail.com"].externo is True
    assert por_destino["smtp.gmail.com"].protocolo == "SMTP"
    assert por_destino["turbine-stream-service"].tipo == "invoca_HTTP"


def test_spring_rabbit_addresses_extrae_el_primer_host(tmp_path):
    """`spring.rabbitmq.addresses` puede traer usuario/clave y varios host:puerto."""
    carpeta = tmp_path / "svc/src/main/resources"
    carpeta.mkdir(parents=True)
    (carpeta / "bootstrap.yml").write_text(
        "spring:\n"
        "  application:\n"
        "    name: svc\n"
        "  rabbitmq:\n"
        "    addresses: usr:pw@rabbit-a:5672,rabbit-b:5672\n",
        encoding="utf-8",
    )
    r = ExtractorSpringConfig().extraer(tmp_path)
    cola = [x for x in r.relaciones if x.tipo == "usa_cola"]
    assert len(cola) == 1 and cola[0].destino_nombre == "rabbit-a"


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
