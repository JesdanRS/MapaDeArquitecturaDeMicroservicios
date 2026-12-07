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

## Demo en 5 minutos (sin internet)

Pensada para la defensa: usa `piggymetrics` como **carpeta local** (el único
modo que, al no borrar la copia, deja ver también el fragmento de código en el
panel de trazabilidad).

```powershell
# 1. Una sola vez: dejar piggymetrics bajo prototipo/datos/ (fuera del repo)
git clone https://github.com/sqshq/piggymetrics.git prototipo/datos/piggymetrics

# 2. Levantar el prototipo
cd prototipo/backend
.venv\Scripts\python -m uvicorn app.main:app --port 8000

# 3. Demo encadenada: registra, analiza y evalua sin tocar la UI
powershell -ExecutionPolicy Bypass -File ..\..\scripts\demo.ps1
```

En Linux/macOS: `bash scripts/demo.sh`. Ambos guiones registran el repo local,
lanzan el análisis, imprimen cuántos elementos y relaciones salieron y disparan
la evaluación contra las dos referencias (`piggymetrics.json` manual y
`piggymetrics_microsecend.json` del conjunto microSecEnD).

En la UI:

1. Registrar repositorio: nombre `piggymetrics`, origen *Carpeta local*, ruta `piggymetrics`.
2. **Analizar**: etapas en vivo (*Obteniendo copia → Analizando manifiestos →
   Analizando código → Infiriendo dependencias → Guardando grafo*).
3. Vista **2 · Contenedores**: contenedores + sistemas externos y relaciones con su tipo y confianza.
4. Clic en una arista → archivo, líneas y fragmento de código.
5. Doble clic en `account-service` → vista **3 · Componentes**.
6. **Structurizr DSL** / **JSON** / **PNG** y **Evaluar (ejemplo)**: P, R y F1 contra la referencia hecha a mano.

Para la evaluación contra la referencia de **microSecEnD**, usar
`POST /analisis/{id}/evaluacion` con el JSON de `/referencias/piggymetrics_microsecend`.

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

## Referencias de evaluación

Hay dos archivos en `datos/referencia/`, uno citable y otro de respaldo:

- **`piggymetrics_microsecend.json`** (recomendado para discutir F1). Son los
  17 componentes y 36 conexiones del conjunto **microSecEnD** (Schneider et
  al., MSR 2023; DOI 10.5281/zenodo.7574138; archivo
  `dataset/sqshq_piggymetrics/sqshq_piggymetrics.json` del repo
  `tuhh-softsec/microSecEnD`). Al venir de un dataset publicado, el F1 contra
  esta referencia **no está sesgado** por la autoría del detector.
- **`piggymetrics.json`** (manual). Es la referencia inicial, escrita a mano a
  partir del repositorio. Se mantiene como respaldo pedagógico, pero no debe
  usarse para medir el desempeño frente a terceros: la escribió la misma
  persona que escribió el detector, así que el F1 contra ella **está sesgado
  hacia arriba**. Sirve, sí, para explicar el cálculo y para incluir los
  puntos de entrada, que microSecEnD guarda con otra granularidad.

La métrica de **conexiones** compara pares **no dirigidos**: microSecEnD usa
dirección de dataflow (fuente del dato) y esta herramienta emite dirección de
llamada (quien inicia la petición), así que la dirección es una convención. Lo
relevante es que exista una dependencia entre dos servicios.

## Falsos positivos conocidos: la configuración compartida de piggymetrics

En `piggymetrics/config/src/main/resources/shared/application.yml` hay una
propiedad `security.oauth2.resource.user-info-uri` que apunta a `auth-service`.
Esa propiedad **se aplica a todos** los servicios que leen del Config Server,
incluidos los que no participan en OAuth2 (registry, monitoring,
turbine-stream-service). El extractor de configuración Spring, por diseño, no
puede saberlo sin mirar el `pom.xml` de cada módulo, así que emite relaciones
`invoca_HTTP` desde esos tres servicios hacia `auth`. **Son falsos positivos y
están documentados**: no se filtran en la vista, porque filtrarlos solo para
subir el F1 ante un panelista sería trampa.

Cómo se resolverán en el Sprint 2 (RF-08, Maven/Gradle): el extractor de
Maven leerá las `<dependency>` de cada `pom.xml` y las propiedades del Config
Server compartidas solo se aplicarán al servicio cuando tenga la dependencia
que las usa (p. ej. `spring-security-oauth2-resource-server`).

## Limitaciones de seguridad conocidas (resueltas en el Sprint 1)

- **DNS rebinding en la clonación remota.** La validación de IP en
  `seguridad.validar_url_git` se hace **antes** de clonar; un dominio que
  resuelva a una IP pública en la validación y a una IP privada al momento
  del `git clone` podría saltarse la lista negra. Se mitiga con las políticas
  de git (`protocol.allow=never` excepto HTTPS, `http.followRedirects=false`;
  ver `orquestador._git`) y publicando la API solo en `127.0.0.1` dentro de
  Docker. La solución completa (resolver el DNS una sola vez y clonar contra
  esa IP) va en el Sprint 1.
- **Sin autenticación.** Mientras RF-25 no esté, la API es accesible para
  cualquiera en la máquina local. Por eso en `docker-compose.yml` el puerto
  está en `127.0.0.1:8000:8000`, no expuesto al exterior.

## Resultado de ejemplo sobre piggymetrics (commit 6bb2cf9)

Análisis en menos de 1 s. Los números concretos de P, R y F1 contra las dos
referencias se recalculan al terminar cada cambio del prototipo; ver
`scripts/demo.ps1` (o `demo.sh`) para reproducirlos. **Es un ejemplo del
cálculo; la medición formal sobre las 17 apps de microSecEnD y sobre eShop es
trabajo de la fase de validación de Taller II.**
