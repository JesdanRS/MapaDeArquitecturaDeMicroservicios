# CLAUDE.md — Herramienta de reconstrucción del mapa de arquitectura de microservicios

> Contexto para Claude Code. Proyecto de Grado (Ingeniería de Sistemas, UCB “San Pablo”, La Paz).
> Fuente de verdad: el documento `Proyecto_de_Grado_Taller_I.docx`, capítulos 1 a 3.
> Si este archivo y el documento no coinciden, manda el documento.

---

## 1. Qué es el proyecto

**Título:** Herramienta web para la reconstrucción automática del mapa de arquitectura y dependencias en sistemas basados en microservicios a partir del código fuente.

| Rol | Persona |
| --- | --- |
| Estudiante | Jesús Daniel Imaña Imaña |
| Tutor | Ing. Ángel Ávila |
| Panelista | Ing. Adalid Yujra |

**Estado:** Taller de Grado I (análisis y diseño) terminado. El prototipo es un avance para la predefensa. La construcción completa se hace en Taller II con Scrum (Sprints 0 a 4 y validación).

**Problema (causa → efecto):** la documentación de la arquitectura de microservicios queda desactualizada, así que el mapa de servicios y dependencias se reconstruye a mano. Eso aumenta el tiempo de comprensión y de capacitación (≈58 % del tiempo del desarrollador se va en comprender, Xia et al., 2018).

### Objetivo general (textual)

Desarrollar una herramienta web que, a partir del código fuente y de los archivos de configuración de un sistema basado en microservicios escrito en Java o C#, genere automáticamente sus diagramas de arquitectura en los niveles de Contexto, Contenedores y Componentes del modelo C4. La meta es reducir en al menos un 80 % el tiempo de obtención de la documentación arquitectónica respecto de su elaboración manual, con una exactitud (valor F1) de 0,80 o más.

### Objetivos específicos

| OE | Resultado | Requerimientos |
| --- | --- | --- |
| OE1 | Catálogo de reglas de detección: manifiestos, configuración y código Java/C# | RF-06 a RF-16 |
| OE2 | Grafo de dependencias con archivo y línea por relación | RF-17, RF-18 |
| OE3 | Diagramas C4 de niveles 1, 2 y 3, navegables y exportables a Structurizr DSL | RF-19 a RF-24 |
| OE4 | Exactitud (precisión, exhaustividad, F1) sobre microSecEnD (17 apps) y eShop, más el tiempo frente al trabajo manual | RF-27 |

**El requerimiento más importante es el par RF-17 y RF-18.** RF-17 infiere las dependencias y RF-18 persiste el grafo con trazabilidad. Todo lo demás alimenta o consume ese grafo.

---

## 2. Arquitectura

Es una aplicación web de tres capas y corre entera con `docker compose up`.

```
[Navegador] ──HTTPS──> [Aplicación web: React + TS + Cytoscape.js]
                              │ REST/JSON
                              v
                     [API de análisis: FastAPI + tree-sitter]
                       │                 │                  │
                       v                 v                  v
              [PostgreSQL]   [Almacén temporal (copia     [Servidor Git
               grafo, evidencia, del repo, se borra       externo]
               auditoría]        al terminar)]
```

### Contenedores (C4 nivel 2)

- **Aplicación web:** React + TypeScript; vistas con Cytoscape.js.
- **API de análisis:** Python + FastAPI, analizadores con tree-sitter, motor de inferencia.
- **Base de datos:** PostgreSQL (SQLAlchemy).
- **Almacén temporal:** la copia de trabajo del repositorio. Se elimina al terminar el análisis.
- **Externo:** el servidor Git que aloja los repositorios.

### Componentes de la API (C4 nivel 3) y módulos del documento

| Módulo | Sigla | Responsabilidad |
| --- | --- | --- |
| Interfaz web / rutas REST | IW | Endpoints, validación con Pydantic |
| Historial y repositorios | HIS | Registrar, clonar, versionar y comparar análisis |
| Analizador de manifiestos | MAN | Docker Compose, Kubernetes, Maven/Gradle, .csproj, AppHost de Aspire |
| Analizador estático de código | AEC | tree-sitter Java y C#: endpoints, clientes HTTP/gRPC, mensajería, configuración |
| Motor de inferencia de dependencias | MID | Normalizar nombres, resolver destinos, asignar confianza, armar el grafo |
| Generador de vistas C4 | GVC | Vistas de niveles 1 a 3 y exportación (DSL, JSON, PNG/SVG, Mermaid/PlantUML) |
| Seguridad | SEG | Autenticación, RBAC0 (Administrador, Desarrollador, Lector), auditoría |
| Evaluación | EVA | VP, FP, FN, precisión, exhaustividad y F1 frente a una referencia |
| Orquestador de análisis | — | Cola y etapas del análisis, estado y eventos |
| Capa de persistencia | — | SQLAlchemy; el grafo se guarda en una sola transacción |

**Regla de modularidad (RNF-17):** un extractor nuevo se agrega sin cambiar MID ni GVC. Todos los extractores devuelven el mismo modelo intermedio (elementos, relaciones, evidencias).

### Flujo de un análisis (secuencia principal)

1. El usuario lanza un análisis (repositorio + rama o commit). La API lo crea en estado `En cola` y responde en menos de 1 s.
2. El orquestador obtiene la copia del repositorio en el almacén temporal.
3. MAN lee los manifiestos y AEC analiza el código con tree-sitter.
4. MID normaliza nombres, resuelve destinos y calcula la confianza.
5. La persistencia guarda el grafo y las evidencias en **una transacción**: no quedan grafos parciales.
6. Se borra la copia temporal y el análisis pasa a `Completado` (o a `Fallido`, con la etapa y el motivo).
7. GVC sirve las vistas C4 a la interfaz.

---

## 3. Tecnologías (versiones según el documento)

| Tecnología | Rol | Versión |
| --- | --- | --- |
| Python | Backend | 3.14 |
| FastAPI | API REST con OpenAPI | 0.143.0 |
| Pydantic | Validación | 2.14.1 |
| tree-sitter | Análisis sintáctico | 0.26.0 (gramáticas Java y C# 0.23.5) |
| SQLAlchemy | ORM | 2.1.4 |
| PostgreSQL | Base de datos | 18 |
| React | Interfaz | 19.3.0 |
| TypeScript | Interfaz tipada | 7.0.2 |
| Cytoscape.js | Visualización de grafos | 3.34.3 |
| Structurizr DSL | Exportación C4 | — |
| pytest | Pruebas | 9.1.1 |
| Docker / Docker Compose | Despliegue local | — |

Todo el stack es software libre y no tiene costo de licencias.

> Versiones instaladas en el prototipo (dic. 2026): Python 3.13.5, FastAPI 0.165.2, Pydantic 2.14.4, SQLAlchemy 2.1.10, tree-sitter 0.27.0, tree-sitter-java 0.23.5, pytest 9.2.0. Interfaz del prototipo en HTML + JS + Cytoscape 3 (React en Taller II). Ver `prototipo/README.md`.
>
> Nota práctica: si una versión no está disponible al instalar, usa la estable más cercana y anótala aquí. Con los paquetes de PyPI (`tree-sitter`, `tree-sitter-java`, `tree-sitter-c-sharp`) el parser se inicializa así:
>
> ```python
> import tree_sitter_java
> from tree_sitter import Language, Parser
> JAVA = Language(tree_sitter_java.language())
> parser = Parser(JAVA)
> ```

---

## 4. Requerimientos funcionales (28)

Prioridad MoSCoW: M = imprescindible, S = debería, C = podría, W = fuera de alcance.

| RF | Descripción | Módulo | Prior. | Criterio de aceptación (resumen) |
| --- | --- | --- | --- | --- |
| RF-01 | Registrar repositorio por URL Git HTTPS | IW/HIS | M | URL válida se clona y queda “Listo”; inválida o hacia la red interna se rechaza y se audita |
| RF-02 | Cargar repositorio local (.zip) | IW/HIS | S | Hasta 200 MB; rechaza `../` y enlaces simbólicos externos |
| RF-03 | Listar, editar y eliminar repositorios propios | IW/HIS | M | Cada usuario ve solo los suyos; al eliminar se borra la copia |
| RF-04 | Lanzar análisis por commit, rama o tag | IW/MID | M | Estado “En cola”; la API responde en menos de 1 s |
| RF-05 | Seguir el análisis (estado, etapa, eventos) | IW | M | Actualización cada 5 s o menos; ante un fallo, etapa y motivo |
| RF-06 | Analizar Docker Compose | MAN | M | Exhaustividad 1,0 sobre los servicios declarados |
| RF-07 | Analizar Kubernetes (Deployment, Service, Ingress) | MAN | S | Service por selector; Ingress como punto de entrada |
| RF-08 | Analizar Maven/Gradle (Feign, Kafka, AMQP, Eureka, Gateway) | MAN | M | Dependencias clave con archivo y línea |
| RF-09 | Endpoints REST Java/Spring (`@RequestMapping` y variantes) | AEC | M | Método y ruta completa; exhaustividad ≥ 0,90 sobre 160 puntos de entrada |
| RF-10 | Clientes HTTP Java (`@FeignClient`, RestTemplate, WebClient) | AEC | M | Destino, método, ruta y evidencia; una prueba por tipo |
| RF-11 | Mensajería Kafka/RabbitMQ en Java | AEC | M | Aristas `publica_en` y `consume_de` |
| RF-12 | Configuración Spring: nombres, puertos, Eureka, Config Server, gateway | AEC/MID | M | Resuelve `${...}`; aristas `enruta_a` y `se_registra_en` |
| RF-13 | .NET: `.csproj` (NuGet) y AppHost de .NET Aspire | MAN | M | Servicios y `WithReference` con evidencia |
| RF-14 | Endpoints C#/ASP.NET Core (`[ApiController]`, `[Route]`, `[HttpGet]`, Minimal APIs) | AEC | M | Exhaustividad ≥ 0,90 en eShop |
| RF-15 | Clientes y mensajería en C# (HttpClient, gRPC, eventos) | AEC | M | Aristas `invoca_HTTP`, `publica_en` y `consume_de` |
| RF-16 | Configuración .NET: appsettings, variables de entorno, YARP | AEC/MID | S | Aristas `enruta_a` desde el proxy |
| **RF-17** | **Inferir dependencias por nombres normalizados** | MID | M | Arista con origen, destino, tipo y confianza; si no se resuelve, “destino desconocido” |
| **RF-18** | **Persistir el grafo con trazabilidad a archivo y línea** | MID/HIS | M | 100 % de los elementos con al menos una evidencia |
| RF-19 | Vista C4 de contexto (nivel 1) | GVC/IW | M | Sistema, actores y sistemas externos |
| RF-20 | Vista C4 de contenedores (nivel 2) | GVC/IW | M | Tipo y tecnología por elemento; protocolo por relación |
| RF-21 | Vista C4 de componentes (nivel 3), con zoom | GVC/IW | M | Doble clic baja de nivel; ruta de navegación y filtros |
| RF-22 | Exportar a Structurizr DSL y JSON | GVC | M | Structurizr CLI lo acepta; JSON válido |
| RF-23 | Exportar a PNG/SVG y Mermaid/PlantUML | GVC/IW | C | Se abre en un visor estándar |
| RF-24 | Historial y comparación de análisis | HIS/IW | S | Añadidos, eliminados y conservados por color |
| RF-25 | Autenticación y roles (RBAC0) | SEG | M | Sin sesión, 401; recurso ajeno, 403 |
| RF-26 | Auditoría | SEG | M | Usuario, fecha UTC, acción, recurso y resultado; solo inserción |
| RF-27 | Evaluación: VP, FP, FN, precisión, exhaustividad y F1 | EVA | S | Coincide con un caso conocido; informe en CSV |
| RF-28 | Analizar otros lenguajes | AEC | W | Fuera de alcance; solo por manifiestos |

### Tipos de relación del grafo

Del documento: `invoca_HTTP`, `publica_en`, `consume_de`, `enruta_a`, `se_registra_en`. Sugeridos para completar: `invoca_gRPC` (RF-15), `usa_bd` (servicio → base de datos) y `usa_cola` (servicio → broker de mensajería; se emite cuando la configuración declara el broker pero no se puede distinguir aún entre publicador y consumidor, lo cual es trabajo del Sprint 2 — RF-11). Cada relación tiene un `tipo`, un `protocolo` y una `confianza`. Si no se resuelve el destino, la relación queda como “destino desconocido”.

### Requerimientos no funcionales clave (24 en total, ISO/IEC 25010)

| RNF | Meta |
| --- | --- |
| RNF-01 | F1 global ≥ 0,80 (aspiracional 0,86) en microSecEnD; precisión de componentes ≥ 0,95 |
| RNF-02 | Exhaustividad de conexiones ≥ 0,75 sobre las 385 de referencia |
| RNF-03 | ≤ 120 s por repositorio de hasta 50 000 líneas (sin clonación); API ≤ 500 ms (p95) |
| RNF-04 | ≥ 500 elementos renderizados; < 100 ms por interacción |
| RNF-05 | ≤ 2 GB de RAM por análisis |
| RNF-06 | Ningún código fuente se envía al exterior |
| RNF-07, RNF-08 | Contraseñas con Argon2id o bcrypt; tokens de ≤ 60 min, revocables |
| RNF-09 | 100 % de los endpoints con autorización en el servidor |
| RNF-10 | Solo URL `https`, IP privadas bloqueadas (SSRF), clonación sin shell |
| RNF-11, RNF-12 | Auditoría sin secretos; sin credenciales en el código |
| RNF-14 | Leyenda C4 en cada vista |
| RNF-15 | `docker compose up` en 10 min o menos |
| RNF-17 | Extractores enchufables, sin tocar MID ni GVC |
| RNF-18 | Cobertura pytest ≥ 70 % en AEC, MAN y MID |
| RNF-19 | API documentada con OpenAPI |
| RNF-20 | ≥ 95 % de los análisis del conjunto de datos se completan |
| RNF-21 | Transacciones ACID: no quedan grafos parciales |
| RNF-23 | **Nunca se ejecuta código del sistema analizado** |
| RNF-24 | F1 global ≥ 0,75 en eShop (C#) |

---

## 5. Modelo de datos (PostgreSQL)

| Tabla | Campos clave |
| --- | --- |
| `usuario` | id (PK), correo (único), hash_contrasena, activo |
| `rol` | id (PK), nombre (único): Administrador, Desarrollador, Lector |
| `usuario_rol` | usuario_id (FK), rol_id (FK) |
| `repositorio` | id (PK), propietario_id (FK), origen, url |
| `analisis` | id (PK), repositorio_id (FK), commit_sha, estado, etapa |
| `elemento` | id (PK), analisis_id (FK), padre_id (FK, autorreferencia), tipo, nivel_c4 |
| `relacion` | id (PK), origen_id (FK), destino_id (FK), tipo, protocolo, confianza |
| `evidencia` | id (PK), elemento_id o relacion_id (FK), archivo, linea_inicio, linea_fin |
| `evaluacion` | id (PK), analisis_id (FK), caracteristica, vp, fp, fn; UNIQUE (analisis_id, caracteristica) |
| `auditoria` | id (PK), usuario_id (FK), fecha, accion, resultado (solo inserción) |

- `elemento.padre_id` arma la jerarquía C4: sistema → contenedor → componente → endpoint. El zoom entre niveles sale de ahí.
- Estados de `analisis`: `En cola` → `En curso` (con etapa) → `Completado` | `Fallido`.
- **No se guarda el código fuente**, solo rutas y números de línea.

---

## 6. Datos de prueba y evaluación

- **microSecEnD** (Schneider et al., 2023): 17 aplicaciones Java/Spring con arquitectura de referencia. Suman 182 componentes, 385 conexiones y 160 puntos de entrada.
- **eShop** (Microsoft, .NET): para C#.
- **Caso de demostración recomendado:** `sqshq/piggymetrics`, con 17 componentes, 37 conexiones y 10 puntos de entrada en la referencia.
- **Métricas:** P = VP/(VP+FP); R = VP/(VP+FN); F1 = 2PR/(P+R). Se calculan por característica (componentes, conexiones, puntos de entrada) y en global.
- **Tiempo:** se cronometra el mapa manual de tres aplicaciones y se compara con la herramienta. La meta es al menos 80 % menos tiempo.
- **Referencias del estado del arte:**
  - Code2DFD logra un F1 de 0,86 (Schneider et al., 2025).
  - La combinación de cuatro herramientas logra 0,91.
  - Bakhtin et al. (2024) mapean 37 herramientas.

---

## 7. Plan paso a paso para el prototipo

**Meta del prototipo (predefensa):** una rebanada vertical que funcione de punta a punta con Java y piggymetrics:

> repositorio → manifiestos + código → grafo con evidencia → PostgreSQL → vista de contenedores en el navegador

Debe ser **simple**. El objetivo es comparar lo modelado con un resultado real. Lo que no entra aquí se hace en los Sprints de Taller II.

### Estructura de carpetas sugerida

```
prototipo/
├── docker-compose.yml          # postgres + api (+ web)
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI (IW)
│   │   ├── db.py               # engine/sesión SQLAlchemy
│   │   ├── modelos.py          # tablas de la sección 5
│   │   ├── esquemas.py         # Pydantic
│   │   ├── orquestador.py      # etapas del análisis
│   │   ├── extractores/
│   │   │   ├── base.py         # modelo intermedio: Elemento, Relacion, Evidencia
│   │   │   ├── compose.py      # MAN: docker-compose
│   │   │   ├── spring_config.py# AEC/MID: bootstrap.yml / application.yml
│   │   │   └── java.py         # AEC: tree-sitter Java
│   │   ├── inferencia.py       # MID: normalizar nombres, resolver, confianza
│   │   ├── vistas_c4.py        # GVC: JSON para Cytoscape + Structurizr DSL
│   │   └── evaluacion.py       # EVA: P, R, F1
│   └── tests/                  # pytest con mini-repos de prueba
└── web/                        # React + TS + Cytoscape.js
```

### Pasos

Los pasos 1 a 9 son el mínimo para la predefensa; el resto es opcional.

1. **Entorno** (Sprint 0). Crea un `docker-compose.yml` con PostgreSQL y la API. Clona piggymetrics en una carpeta de datos de prueba, fuera del código del prototipo.
   - Hecho cuando: `docker compose up` levanta la API y `/docs` muestra OpenAPI.
2. **Modelo de datos** (RF-18). Escribe en SQLAlchemy al menos `repositorio`, `analisis`, `elemento`, `relacion` y `evidencia`. Usuarios, roles y auditoría pueden esperar.
   - Hecho cuando: las tablas se crean al arrancar.
3. **Modelo intermedio común** (RNF-17). Define las dataclasses `Elemento(tipo, nombre, padre, evidencia)`, `Relacion(origen, destino_nombre, tipo, protocolo, evidencia)` y `Evidencia(archivo, linea_inicio, linea_fin)`. Todos los extractores devuelven listas de estos objetos.
4. **Extractor de Docker Compose** (RF-06). Lee `services`, `image`, `depends_on` y `ports` con PyYAML. Una imagen `mongo`, `postgres` o `rabbitmq` se convierte en un contenedor de tipo base de datos o cola. Guarda la línea de cada servicio: con PyYAML, usa un loader que conserve `start_mark.line`.
   - Hecho cuando: detecta todos los servicios del compose de piggymetrics.
5. **Configuración Spring** (RF-12, mínimo). Por cada módulo, lee `spring.application.name` de `bootstrap.yml` o `application.yml` y asocia la carpeta al nombre del servicio.
6. **Extractor Java con tree-sitter** (RF-09, RF-10).
   - Recorre las clases con `@RestController` o `@Controller` y saca los endpoints de `@RequestMapping`, `@GetMapping`, etc. Une la ruta de la clase con la del método.
   - Interfaces con `@FeignClient(name=…)`: relación `invoca_HTTP` hacia ese nombre. Si tiene `url=…`, el destino es un sistema externo.
   - Literales `"http://<servicio>/…"` en RestTemplate o WebClient: relación hacia `<servicio>`.
   - Guarda el archivo y la línea (`node.start_point[0] + 1`).
   - Hecho cuando: encuentra los Feign clients y los endpoints de piggymetrics.
7. **Motor de inferencia** (RF-17).
   - Normaliza los nombres: minúsculas y sin sufijos `-service`, `_svc`, etc.
   - Resuelve cada `destino_nombre` contra los servicios conocidos (compose + `spring.application.name`).
   - Confianza: **alta** si coincide en código y configuración, **media** si coincide solo por nombre, **baja** si el destino es desconocido. Marca “destino desconocido” cuando no se resuelve.
8. **Persistencia y API** (RF-04, RF-05, RF-18).
   - `POST /repositorios` con una ruta local en el prototipo.
   - `POST /analisis`, que puede correr de forma síncrona en el prototipo.
   - `GET /analisis/{id}` devuelve el estado.
   - `GET /analisis/{id}/grafo` devuelve el JSON para Cytoscape.
   - `GET /relaciones/{id}/evidencia` devuelve la trazabilidad.
   - Guarda todo el grafo en una sola transacción.
   - Hecho cuando: las tablas `relacion` y `evidencia` tienen filas de piggymetrics.
9. **Vista de contenedores** (RF-20). Una página con Cytoscape.js; React es opcional en el prototipo y un HTML simple sirve.
   - Nodos por tipo, aristas con su tipo y protocolo, y la leyenda C4 (RNF-14).
   - Al hacer clic en una arista, un panel muestra el archivo y las líneas.
   - Hecho cuando: se ve el mapa de piggymetrics y el clic muestra la evidencia.
10. *(Opcional)* **Exportar Structurizr DSL** (RF-22): genera `workspace { model { … } views { container … } }` desde el grafo.
11. *(Opcional)* **Evaluación** (RF-27). Escribe a mano un JSON de referencia de piggymetrics (servicios y conexiones) y calcula P, R y F1. Muestra el resultado como “ejemplo”; no lo presentes como el resultado final de la investigación.
12. **Pruebas** (RNF-18): pytest con mini-repositorios de prueba, uno por tipo de patrón: un Feign, un RestTemplate, un compose.

### Para Taller II (no hacer ahora)

- Sprint 1: autenticación y roles, `.zip`, Kubernetes, Maven/Gradle.
- Sprint 2: mensajería Kafka/RabbitMQ, Eureka, Config Server, gateway.
- Sprint 3: niveles 1 y 3 con zoom, historial y comparación, exportaciones.
- Sprint 4: soporte de C#/.NET (tree-sitter C#, Aspire, YARP), auditoría y módulo de evaluación completo.
- Validación: las 17 apps de microSecEnD y eShop.

---

## 8. Reglas para trabajar en este repo

- **Seguridad primero:**
  - Nunca ejecutes, compiles ni instales el código del sistema analizado (RNF-23); solo se lee y se parsea.
  - Clona sin shell, con una lista de argumentos y no con una cadena de comandos.
  - Acepta solo `https` y bloquea las IP privadas (RNF-10).
  - Valida las rutas de `.zip` (`../`, symlinks).
- **Trazabilidad obligatoria:** ningún elemento ni relación se guarda sin al menos una evidencia (archivo y línea).
- **Grafo atómico:** guarda todo en una transacción; si algo falla, haz rollback y marca el análisis como `Fallido` con la etapa y el motivo.
- **Extractores enchufables:** se agregan en `extractores/` y devuelven el modelo intermedio. No toques `inferencia.py` ni `vistas_c4.py` para soportar un patrón nuevo.
- **Nombres en español** para las entidades del dominio (`repositorio`, `analisis`, `elemento`, `relacion`, `evidencia`), igual que en el documento.
- **No guardes el código fuente** en la base de datos, solo rutas y líneas.
- **Mantén la simpleza:** es un prototipo académico. Prefiere código claro y fácil de explicar en la defensa antes que optimizaciones.
- **Tiene que poder mostrarse:** cada paso del plan debe dejar algo visible en el navegador, en `/docs` o en la base de datos.