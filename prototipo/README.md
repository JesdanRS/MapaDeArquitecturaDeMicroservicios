# Prototipo — Reconstrucción del mapa de arquitectura de microservicios

Prototipo de Taller de Grado I (avance para la predefensa). Es una **rebanada vertical**
que funciona de punta a punta con Java/Spring y `sqshq/piggymetrics`:

```
repositorio → manifiestos + configuración + código → grafo con evidencia → BD → vistas C4 en el navegador
```

No es la herramienta terminada: la construcción completa se hace en Taller II con Scrum
(Tabla 3.3 del documento). Lo que está aquí es el esqueleto de cada módulo, funcionando,
sobre el que se apilan los incrementos de cada Sprint.

## Cómo correrlo

### Sin Docker (desarrollo)

```powershell
cd prototipo/backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
git clone https://github.com/sqshq/piggymetrics.git ..\datos\piggymetrics
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Usa SQLite (`backend/prototipo.db`). Abre http://localhost:8000 (interfaz) y http://localhost:8000/docs (OpenAPI).

### Con Docker Compose (como dice el documento)

```bash
cp .env.example .env          # y cambia la contraseña
docker compose up --build
```

Levanta PostgreSQL 18 y la API, que también sirve la interfaz.

### Pruebas

```powershell
cd prototipo/backend
.venv\Scripts\python -m pytest --cov=app
```

## Demo en 1 minuto

1. Registrar repositorio: nombre `piggymetrics`, origen *Carpeta local*, ruta `piggymetrics`.
2. **Analizar**: se ven las etapas en vivo (*Obteniendo copia → Analizando manifiestos →
   Analizando código → Infiriendo dependencias → Guardando grafo*).
3. Vista **2 · Contenedores**: 14 contenedores + 1 sistema externo y sus relaciones por tipo y confianza.
4. Clic en una arista → archivo, líneas y fragmento de código que la sustentan.
5. Doble clic en `account-service` → vista **3 · Componentes** (controladores, clientes Feign, endpoints).
6. **Structurizr DSL** / **JSON** / **PNG** y **Evaluar (ejemplo)**: P, R y F1 contra una referencia hecha a mano.

## Estructura

```
prototipo/
├── docker-compose.yml           # postgres + api
├── datos/                       # repos de prueba (no versionados) + referencia de ejemplo
├── web/                         # interfaz: HTML + JS + Cytoscape.js
└── backend/
    ├── app/
    │   ├── main.py              # IW  — rutas REST (FastAPI, OpenAPI en /docs)
    │   ├── esquemas.py          # IW  — validación con Pydantic
    │   ├── seguridad.py         # SEG — https, bloqueo de IP privadas, rutas dentro de datos/
    │   ├── orquestador.py       # etapas, estado, eventos, copia temporal, guardado atómico
    │   ├── db.py · modelos.py   # persistencia (SQLAlchemy) — tablas de la Figura 3.27
    │   ├── extractores/         # modelo intermedio común (RNF-17)
    │   │   ├── base.py          #   Elemento, Relacion, Evidencia
    │   │   ├── compose.py       #   MAN — Docker Compose
    │   │   ├── spring_config.py #   AEC — bootstrap/application.yml + Config Server
    │   │   └── java.py          #   AEC — tree-sitter Java: endpoints, Feign, RestTemplate
    │   ├── inferencia.py        # MID — normalizar, resolver, confianza (RF-17)
    │   ├── vistas_c4.py         # GVC — niveles 1-3 para Cytoscape + Structurizr DSL + JSON
    │   └── evaluacion.py        # EVA — VP, FP, FN, P, R, F1
    └── tests/                   # pytest con mini-repos: compose, Feign, RestTemplate
```

## Estado frente a la Pila del Producto

Leyenda: ✅ hecho en el prototipo · 🟡 parcial · ⏳ pendiente (Sprint de Taller II)

| HU | Historia (resumen) | RF | Estado | Qué falta |
| --- | --- | --- | --- | --- |
| HU-01 | Iniciar sesión | RF-25 | ⏳ | Sprint 1 (tablas ya creadas) |
| HU-02 | Registrar repo por URL Git | RF-01 | ✅ | Auditoría del rechazo |
| HU-03 | Cargar .zip | RF-02 | ⏳ | Sprint 1 (en su lugar: carpeta local en `datos/`) |
| HU-04 | Listar, editar, eliminar repos | RF-03 | 🟡 | Filtrar por propietario (requiere HU-01) |
| HU-05 | Lanzar análisis por rama/commit | RF-04 | ✅ | Cola real (hoy: tarea en segundo plano) |
| HU-06 | Ver progreso del análisis | RF-05 | ✅ | — |
| HU-07 | Servicios de Compose y Kubernetes | RF-06, RF-07 | 🟡 | Kubernetes |
| HU-08 | Maven y Gradle | RF-08 | ⏳ | Sprint 1 |
| HU-09 | Endpoints REST | RF-09 | ✅ | Rutas con constantes |
| HU-10 | Llamadas HTTP | RF-10 | ✅ | WebClient encadenado, URLs construidas |
| HU-11 | Productores/consumidores de mensajes | RF-11 | ⏳ | Sprint 2 |
| HU-12 | Configuración Spring | RF-12 | 🟡 | Spring Cloud Gateway completo, perfiles |
| HU-13 | Confianza por relación | RF-17 | ✅ | Calibrar criterios con microSecEnD |
| HU-14 | Archivo y líneas de cada elemento | RF-18 | ✅ | — |
| HU-15 | Navegar vistas C4 1-3 | RF-19–21 | 🟡 | Filtros por contenedor, zoom fino |
| HU-16 | Exportar Structurizr DSL y JSON | RF-22 | ✅ | Validar con Structurizr CLI |
| HU-17 | Exportar imagen, Mermaid, PlantUML | RF-23 | 🟡 | Solo PNG |
| HU-18 | Comparar análisis | RF-24 | ⏳ | Sprint 3 (`elemento.clave` ya permite cruzarlos) |
| HU-19, HU-20 | Usuarios, roles, auditoría | RF-25, RF-26 | ⏳ | Sprint 4 |
| HU-21 | P, R, F1 | RF-27 | 🟡 | Ejemplo con referencia propia; falta microSecEnD/eShop |
| HU-22–24 | Soporte C#/.NET | RF-13–16 | ⏳ | Sprint 4 (nuevo extractor en `extractores/`) |

## Decisiones y desviaciones del documento (para la defensa)

- **Interfaz en HTML + JS** en lugar de React + TypeScript: CLAUDE.md lo permite para el
  prototipo. Migrar a React es una tarea del Sprint 3 (vistas navegables).
- **Python 3.13** (el documento dice 3.14) y versiones de librerías cercanas a las del
  documento: ver `backend/requirements.txt`.
- **SQLite sin Docker** para desarrollar en una máquina sin Docker; con `docker compose up` se usa PostgreSQL.
- **Repositorio local** en `datos/` además de URL Git, para demostrar sin depender de la red.
- **Análisis en segundo plano** con `BackgroundTasks` de FastAPI; la cola formal queda para Sprint 1.
- La relación `depende_de` (de `depends_on`) es de arranque, no de comunicación: se oculta por
  defecto en la vista y no cuenta en la evaluación.

## Resultado de ejemplo sobre piggymetrics (commit 6bb2cf9)

Análisis en < 1 s; 34 elementos y 41 relaciones, todos con evidencia.
Contra la referencia **de ejemplo hecha a mano** (`datos/referencia/piggymetrics.json`):

| Característica | P | R | F1 |
| --- | --- | --- | --- |
| Componentes | 1,00 | 1,00 | 1,00 |
| Conexiones | 0,91 | 0,83 | 0,87 |
| Puntos de entrada | 1,00 | 1,00 | 1,00 |
| Global | 0,95 | 0,90 | 0,92 |

Las conexiones que faltan son las de RabbitMQ (mensajería, Sprint 2) y el servidor SMTP.
**Este es un ejemplo del cálculo, no el resultado de la investigación.**
