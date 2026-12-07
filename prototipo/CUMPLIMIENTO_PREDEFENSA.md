# Cumplimiento del prototipo — predefensa (Taller de Grado I)

> Lo que el prototipo cubre del plan de la sección 7 de `CLAUDE.md`, con los
> requerimientos del documento (secciones 4 y 6) que ya están alineados.
> Alcance de la predefensa: **rebanada vertical** para Java/Spring sobre
> `piggymetrics`, de punta a punta.

## 1. Pasos del plan del prototipo (sección 7 de CLAUDE.md)

Los pasos 1–9 son el mínimo para la predefensa; 10–12 son opcionales.

| # | Paso | Estado | Evidencia en el código |
| --- | --- | --- | --- |
| 1 | Entorno con `docker compose up` y `/docs` (OpenAPI) | Hecho | `prototipo/docker-compose.yml`, `backend/app/main.py` |
| 2 | Modelo de datos `repositorio`, `analisis`, `elemento`, `relacion`, `evidencia` | Hecho | `backend/app/modelos.py`, `db.py` |
| 3 | Modelo intermedio común (`Elemento`, `Relacion`, `Evidencia`) | Hecho | `backend/app/extractores/base.py` |
| 4 | Extractor Docker Compose (servicios, `depends_on`, puertos, clasificación de BD/cola) con línea de cada servicio | Hecho | `extractores/compose.py`, `yaml_lineas.py` |
| 5 | Configuración Spring (`spring.application.name` y resolución de `${...}`) | Hecho | `extractores/spring_config.py` |
| 6 | Extractor Java con tree-sitter: `@RestController`, `@FeignClient`, literales HTTP en `RestTemplate`/`WebClient`, con archivo y línea | Hecho | `extractores/java.py` |
| 7 | Motor de inferencia: normalización de nombres, resolución de destinos y asignación de confianza (alta / media / baja / destino desconocido) | Hecho | `backend/app/inferencia.py` |
| 8 | Persistencia y API REST (`POST /repositorios`, `POST /analisis`, `GET /analisis/{id}`, `GET /analisis/{id}/grafo`, evidencia por relación) con el grafo guardado en **una sola transacción** | Hecho | `backend/app/main.py`, `orquestador.py` |
| 9 | Vista de contenedores con Cytoscape.js, panel de trazabilidad y leyenda C4 | Hecho | `web/index.html`, `web/app.js` |
| 10 | Exportar Structurizr DSL (opcional) | Hecho | `backend/app/vistas_c4.py`, `/analisis/{id}/exportar/structurizr` |
| 11 | Evaluación P/R/F1 frente a referencia (opcional) | Hecho como ejemplo con `piggymetrics.json` (RF-27 es prioridad S y la medición formal es trabajo de Taller II) | `backend/app/evaluacion.py`, `datos/referencia/piggymetrics.json` |
| 12 | Pruebas con mini-repositorios (RNF-18) | Hecho — 23 pruebas pasan | `backend/tests/` (`test_api.py`, `test_extractores.py`, `test_inferencia.py`, `fixtures/`) |

## 2. Requerimientos funcionales cubiertos (resumen)

| RF | Descripción | En el prototipo |
| --- | --- | --- |
| RF-01 | Registrar repositorio por URL Git HTTPS | **Sí** — solo `https://`; rechaza IP privadas, SSH, credenciales en la URL |
| RF-03 | Listar, editar y eliminar repositorios | Sí (sin la restricción de "solo los propios", que requiere RF-25) |
| RF-04 | Lanzar análisis por rama, tag o commit | **Sí** — acepta `referencia` libre; responde `202` en < 1 s |
| RF-05 | Seguir estado, etapa y eventos del análisis | **Sí** — `GET /analisis/{id}` con estado, etapa, eventos y motivo si falla |
| RF-06 | Analizar Docker Compose | **Sí** — detecta servicios, puertos, `depends_on` y clasifica BD/cola |
| RF-09 | Endpoints REST Java/Spring | **Sí** — `@RestController` + `@RequestMapping`/`@Get`/`@Post`/etc., uniendo ruta de clase y método |
| RF-10 | Clientes HTTP Java (Feign, RestTemplate, WebClient) | **Sí** — con `invoca_HTTP`, archivo y línea |
| RF-12 | Configuración Spring (mínimo: `spring.application.name`, resolución `${...}`) | **Sí** (mínimo) — Eureka/Config Server/gateway se dejan para Taller II |
| RF-17 | Inferir dependencias por nombres normalizados | **Sí** — con confianza alta / media / baja y "destino desconocido" |
| RF-18 | Persistir grafo con trazabilidad | **Sí** — 100 % de elementos y relaciones con al menos una evidencia; una sola transacción |
| RF-19 | Vista C4 nivel 1 (contexto) | Sí — `GET /analisis/{id}/vistas/contexto` |
| RF-20 | Vista C4 nivel 2 (contenedores) | **Sí** — eje central de la demo |
| RF-21 | Vista C4 nivel 3 (componentes) con zoom | Sí — `GET /analisis/{id}/vistas/componentes/{id}` (navegación por jerarquía padre→hijo) |
| RF-22 | Exportar a Structurizr DSL y JSON | Sí — ambos endpoints `/exportar/...` |
| RF-27 | Evaluación VP, FP, FN, precisión, exhaustividad, F1 + CSV | Sí, **como ejemplo** con la referencia a mano de piggymetrics |

Fuera del alcance del prototipo (planeado para Taller II por los Sprints 1–4):
`RF-02` (zip), `RF-07` (K8s), `RF-08` (Maven/Gradle), `RF-11` (mensajería),
`RF-13`–`RF-16` (C#), `RF-23` (PNG/SVG/Mermaid), `RF-24` (historial), `RF-25` y
`RF-26` (auth y auditoría), `RF-28` (otros lenguajes, fuera de alcance).

## 3. Requerimientos no funcionales (ISO/IEC 25010) alineados ya

| RNF | Meta | En el prototipo |
| --- | --- | --- |
| RNF-10 | Solo `https`; bloqueo de SSRF; clonación sin shell | `backend/app/seguridad.py` + `orquestador.py` llama a `git` por lista de argumentos |
| RNF-14 | Leyenda C4 en cada vista | `web/index.html` (leyenda visible) |
| RNF-15 | Despliegue con `docker compose up` | `prototipo/docker-compose.yml` |
| RNF-17 | Extractores enchufables, sin tocar MID ni GVC | Todos los extractores devuelven el modelo intermedio común; se agregan nuevos sin tocar `inferencia.py` ni `vistas_c4.py` |
| RNF-18 | Cobertura pytest ≥ 70 % en AEC, MAN y MID | 23 pruebas pasan sobre `java`, `compose`, `spring_config` y `inferencia` |
| RNF-19 | API documentada con OpenAPI | FastAPI genera `/docs` automáticamente |
| RNF-21 | ACID — no quedan grafos parciales | `orquestador.py` guarda el grafo en una transacción, con rollback y análisis marcado como `Fallido` en caso de error |
| RNF-23 | **Nunca** se ejecuta código del sistema analizado | Solo `tree-sitter` parsea; no se instala ni se compila nada. Las copias temporales **se borran al terminar** (corregido para Windows con `.git` de solo lectura) |

## 4. Coherencia con el documento

- La arquitectura del prototipo es la de la sección 2 del documento: aplicación
  web + API de análisis + PostgreSQL + almacén temporal que se borra al terminar.
- Los módulos corresponden a los del documento: **IW** (`main.py`),
  **MAN** (`extractores/compose.py`, `spring_config.py`),
  **AEC** (`extractores/java.py`),
  **MID** (`inferencia.py`),
  **GVC** (`vistas_c4.py`),
  **EVA** (`evaluacion.py`),
  más el **orquestador** y la **capa de persistencia** (`orquestador.py`, `modelos.py`, `db.py`).
- Las entidades del dominio están en español (`repositorio`, `analisis`,
  `elemento`, `relacion`, `evidencia`), como pide el documento.
- Las versiones del prototipo son las anotadas en la nota práctica de la
  sección 3 (Python 3.13, FastAPI 0.165, Pydantic 2.14, SQLAlchemy 2.1,
  tree-sitter 0.27 + `tree-sitter-java` 0.23.5, pytest 9.2). La interfaz del
  prototipo es HTML + JS + Cytoscape 3; React queda para Taller II, también
  como pide la misma nota.
- Caso de demostración: `sqshq/piggymetrics` (17 componentes, 37 conexiones,
  10 puntos de entrada), tal cual lo recomienda la sección 6.

## 5. Qué se verá en la predefensa

1. `docker compose up` levanta API y base en minutos.
2. Se registra un repositorio (local o por URL de GitHub/GitLab pública).
3. Se lanza un análisis y la interfaz muestra estado, etapa y eventos.
4. Al terminar: mapa de contenedores en Cytoscape con la **leyenda C4**.
5. Un clic en una arista abre el panel de evidencia con archivo y líneas.
6. Botones de exportación (Structurizr DSL y JSON) y botón "Evaluar
   (ejemplo)" con la referencia de piggymetrics para mostrar el cálculo
   de P, R y F1 (presentado como demostración del mecanismo, no como
   resultado final de la investigación).
