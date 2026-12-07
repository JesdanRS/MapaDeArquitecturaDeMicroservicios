# Cómo funciona el prototipo (para estudiar antes de la defensa)

Este documento explica el prototipo en español sencillo. Objetivo: que puedas
describir en la defensa qué pasa dentro, sin tener que leer el código.

## 1. Recorrido de un análisis, de punta a punta

Un análisis se dispara con `POST /analisis` y lo lleva adelante el
**orquestador** (`backend/app/orquestador.py`). El flujo tiene siete etapas y
el estado se persiste en la tabla `analisis` después de cada una:

```
En cola -> En curso
  Obteniendo copia  ->  Analizando manifiestos  ->  Analizando código
  ->  Infiriendo dependencias  ->  Guardando grafo  ->  Limpiando
-> Completado | Fallido (con etapa y motivo)
```

Archivo por archivo:

1. **`main.py` (IW).** Recibe el `POST /analisis`, crea la fila en `analisis`
   con estado `En cola` y encola la tarea de fondo. Responde `202` en menos
   de 1 s (RF-04, RF-05).
2. **`orquestador.py`, etapa `Obteniendo copia`.** Si el origen es `local`,
   `shutil.copytree` copia el repo bajo `TEMP_DIR/analisis_<id>_xxx/`. Si es
   `git`, llama a `git clone` (sin shell, lista de argumentos, `protocol.
   allow=never` + `protocol.https.allow=always`, `http.followRedirects=false`,
   `GIT_TERMINAL_PROMPT=0`) — ver `_git()`.
3. **`orquestador.py`, etapa `Analizando manifiestos`.** Corre los extractores
   de `MANIFIESTOS = [ExtractorCompose(), ExtractorSpringConfig()]`. Cada uno
   lee los archivos de configuración y devuelve un `ResultadoExtraccion`
   común (dataclasses `Elemento`, `Relacion`, `Evidencia`; ver
   `extractores/base.py`). **Nunca** se instala ni se compila nada — solo se
   parsea (RNF-23).
4. **Etapa `Analizando código`.** Corre `CODIGO = [ExtractorJava()]`, que usa
   `tree-sitter` para leer archivos `.java`. Lee, no ejecuta.
5. **`inferencia.py`, etapa `Infiriendo dependencias` (MID).** Recibe los
   elementos y relaciones sin resolver y los convierte en un **grafo**:
   normaliza nombres (ver §3), fusiona contenedores que aparecieron en varias
   fuentes, resuelve los `${...}` que quedaron en los destinos, empareja cada
   relación con su destino y asigna una **confianza** por arista (ver §4).
6. **`orquestador.persistir_grafo`, etapa `Guardando grafo`.** Guarda todos
   los `elemento`, `relacion` y `evidencia` **en UNA sola transacción**
   (`with db.SesionLocal() as s, s.begin()`). Si algo falla a mitad, rollback
   completo y el análisis queda en `Fallido` con etapa y motivo (RNF-21,
   RF-18). Antes del commit comprueba que **todo elemento y toda relación
   tenga al menos una evidencia** — es el requisito de trazabilidad total.
7. **Etapa `Limpiando`.** `borrar_copia(temporal)` elimina la copia del repo.
   En Windows `git` deja archivos de solo lectura en `.git/objects`, así que
   se les quita el atributo y se reintenta (`onexc=quitar_solo_lectura`).
   **Nunca queda código del sistema analizado en disco** (RNF-23).
8. **`vistas_c4.py` (GVC) y los endpoints de `main.py`.** Cuando la interfaz
   pide `GET /analisis/{id}/vistas/contenedores`, `vistas_c4` lee los
   elementos y relaciones y los transforma al JSON que entiende Cytoscape.js
   (RF-19, RF-20, RF-21). La exportación a Structurizr DSL (RF-22) se genera
   también desde este mismo grafo.

## 2. Cómo encuentra un `@FeignClient` con tree-sitter

`extractores/java.py` instancia `Parser(JAVA)` con la gramática
`tree_sitter_java.language()`. Para cada archivo `.java`, llama
`parser.parse(bytes)` y obtiene un árbol de sintaxis. Luego recorre el árbol
buscando los tipos de nodo `class_declaration` e `interface_declaration`.

Tomemos este código:

```java
@FeignClient(name = "customer-service")
public interface CustomerClient {

    @GetMapping("/customers/{id}")
    Customer find(@PathVariable("id") String id);
}
```

Lo que ve tree-sitter (simplificado):

```
interface_declaration
├── modifiers
│   └── annotation
│       ├── name:          FeignClient
│       └── arguments:
│           └── element_value_pair
│               ├── key:   name
│               └── value: string_literal "customer-service"
├── name: CustomerClient
└── body
    └── method_declaration
        ├── modifiers
        │   └── annotation
        │       ├── name:      GetMapping
        │       └── arguments: string_literal "/customers/{id}"
        └── name: find
```

La clase `Anotacion` extrae `nombre = "FeignClient"` y
`args = {"name": ["customer-service"]}`. Si entre las anotaciones de una
clase o interfaz aparece `FeignClient`, el método `_feign()`:

1. Crea un `Elemento(tipo="componente", nombre="CustomerClient", padre="billing")`
   con `tecnologia="Feign client"`, cuya evidencia es la línea de la
   `interface_declaration`.
2. Recorre los métodos para armar la lista de llamadas (`GET /customers/{id}`,
   etc.), con una evidencia por método.
3. Crea una `Relacion(origen="billing", destino_nombre="customer-service",
   tipo="invoca_HTTP", protocolo="HTTP", evidencia=[...])`. Si el
   `@FeignClient` trae `url=...`, se marca `externo=True`.

El origen es `"billing"` — el nombre de la **carpeta del módulo**, que
`modulo_de()` encuentra subiendo hasta el `pom.xml` más cercano. El motor
de inferencia (MID) lo traducirá al nombre lógico del servicio, que sale
de `spring.application.name`.

`RestTemplate`/`WebClient` se tratan diferente: no hay anotación, así que se
recorren los `string_literal` buscando `^(https?)://<host>` (regex
`RE_URL_LITERAL`). Si lo encuentra, crea una relación hacia `<host>`
marcándola externa si el host tiene un punto (p. ej. `api.rates.io`).

## 3. Normalización de nombres y alias

El mismo servicio puede aparecer con tres nombres distintos:

- `account-service` en `docker-compose.yml` (nombre del servicio Compose),
- `account-service` en `bootstrap.yml` (`spring.application.name`),
- `account-service` en `@FeignClient(name = "account-service")`.

Y en otros proyectos:

- `AccountService` (clase Java),
- `account_svc` (variable de entorno),
- `account-service-api` (sufijo decorativo).

`inferencia.normalizar()` baja a minúsculas, cambia `_` por `-`, elimina
caracteres raros y quita los sufijos `-service`, `-svc`, `-server`, `-ms`,
`-microservice`, `-api`, `service`. Todas las variantes de arriba terminan
siendo `account`.

Además, la relación de la carpeta del módulo con el servicio se guarda en
`resultado.alias` (p. ej. `alias["billing"] = "billing-service"` leído del
`spring.application.name`). En el motor de inferencia, `clave_contenedor()`
primero aplica el alias y después normaliza, para que la carpeta `billing/`
y el servicio `billing-service` se unan en el mismo nodo `billing`.

## 4. Cómo se calcula la confianza

Cada arista del grafo tiene un atributo `confianza ∈ {alta, media, baja}`.
Desde la revisión actual la regla depende SOLO de la arista:

- **alta**: la misma relación (mismo origen, mismo destino, mismo tipo) la
  confirman **2 o más extractores** distintos. Por ejemplo, un
  `@FeignClient(name="customer-service")` en el código Java (extractor
  `java`) y una propiedad `customer-service.url: http://customer-service:8080`
  en `bootstrap.yml` (extractor `spring_config`).
- **media**: el destino se resolvió (apunta a un contenedor conocido o a un
  sistema externo), pero solo lo vio un extractor.
- **baja**: el destino no se resolvió → el grafo guarda un nodo
  `tipo="desconocido"` con nombre `"destino desconocido: X"`.

**Importante:** antes la regla era `len(a.fuentes) >= 2 OR len(destino.
fuentes) >= 2`. Eso contaba la fusión del NODO destino: si el servicio
destino aparecía en Docker Compose y en Spring (muy común), **todas** las
aristas que apuntaban a él subían a "alta" aunque las hubiera inventado un
solo extractor. Ya no: la fusión del nodo no infla la arista.

## 5. Por qué el prototipo reporta 17/50 y la referencia dice 14/35

En piggymetrics, un análisis del prototipo informa aproximadamente
**17 elementos y 50 relaciones**. La referencia hecha a mano de
`datos/referencia/piggymetrics.json` tiene **14 componentes y 35 conexiones**.
No es un error; es que no se cuenta lo mismo:

- En el prototipo, un `Elemento` incluye contenedores, bases de datos, colas,
  **componentes (p. ej. controladores, clientes Feign)** y **endpoints**.
  Los endpoints aparecen como elementos de nivel C4 4, con padre el
  componente que los expone. La referencia solo lista los 14 contenedores +
  bases de datos + colas, porque son el nivel que compara microSecEnD.
- En las relaciones, el prototipo también cuenta `depende_de`
  (dependencias de arranque de Compose), aunque `evaluacion.py` las
  **excluye** antes de contar, igual que lo hace microSecEnD.
- La referencia de microSecEnD agrega **3 entidades externas**: `user`,
  `mail_server`, `external_website`. El prototipo las nombra según lo que
  aparece en el código (`smtp.gmail.com`, `api.exchangeratesapi.io`) y no
  tiene actor humano, así que estos tres aparecen como falso negativo en la
  métrica de componentes (es un desacople de nomenclatura, no un fallo de
  detección).

Por eso `evaluacion.py` filtra:

```python
comp_det = {e.clave for e in elementos
            if e.tipo in ("contenedor", "base_datos", "cola")}
con_det  = {par(...) for r in relaciones if r.tipo != "depende_de"}
```

y compara **conexiones como pares no dirigidos** (frozenset), porque
microSecEnD usa dirección de dataflow y esta herramienta emite dirección de
llamada: el signo de la flecha es una convención, lo que importa es que
exista la dependencia.

## 6. Falsos positivos y falsos negativos conocidos en piggymetrics

### Falsos positivos (FP)

| FP | Causa | Cuándo se arregla |
| --- | --- | --- |
| `registry -> auth`, `monitoring -> auth`, `turbine-stream -> auth` | `config/shared/application.yml` declara `security.oauth2.resource.user-info-uri: http://auth-service/uaa/user`, que se aplica a todos los servicios que pidan la configuración, aunque no tengan la dependencia de Spring Security. El extractor de Spring config no lo sabe hasta que vea el `pom.xml`. | Sprint 2 (RF-08, Maven). El extractor de Maven leerá cada `<dependency>` y las propiedades `shared/application.yml` solo se aplicarán a los servicios que incluyan la dependencia correspondiente. |
| Posibles FP en gateway/zuul si el servicio destino ya no existe | zuul.routes apunta a un `serviceId` que un refactor borró | Mismo arreglo del Sprint 2 o del Sprint 4 (resolución cruzada contra el registro del gateway). |

### Falsos negativos (FN) que YA no son FN tras los cambios actuales

Antes faltaban 6 conexiones. Tras añadir detección en `spring_config.py`
para `spring.rabbitmq.host`/`addresses`, `spring.mail.host` y
`turbine.stream.host`, estas aristas ya se detectan:

- `account -> rabbitmq`, `statistics -> rabbitmq`, `notification -> rabbitmq`,
  `turbine-stream -> rabbitmq` → tipo `usa_cola`, protocolo AMQP.
- `notification -> smtp.gmail.com` → `invoca_HTTP` externa, protocolo SMTP.
- `monitoring -> turbine-stream` → `invoca_HTTP`.

Los `publica_en`/`consume_de` concretos son trabajo del Sprint 2 (RF-11):
hay que leer anotaciones como `@RabbitListener` y métodos `convertAndSend`
para saber en qué dirección va cada mensaje. Para la predefensa, `usa_cola`
alcanza: declara que existe una dependencia entre el servicio y el broker,
con evidencia (archivo y línea).

### Falsos negativos que quedan contra microSecEnD

- `user -> gateway`: microSecEnD modela al usuario como actor. El prototipo
  no lo emite (no hay código que lo "detecte" — el panelista lo entenderá
  como una limitación del enfoque estático).
- `rabbitmq -> turbine-stream-service` como consumidor: el prototipo emite
  `turbine-stream -> rabbitmq` (dirección de llamada). Con la métrica no
  dirigida se cuenta como VP; con direccional sería FN.
- 1-2 conexiones que microSecEnD lista entre servicios cuando el código
  llega a ellas por `DiscoveryClient` sin URL literal: el extractor Java
  todavía no sigue esas cadenas (Sprint 2).

## 7. Qué mirar en la defensa

- **El panelista preguntará por el F1.** Responder con el número **contra
  microSecEnD**, no contra la referencia manual: al venir de un dataset
  publicado por Schneider et al. (MSR 2023), el F1 **no está sesgado** por
  la autoría del detector. La referencia manual sirve para explicar el
  cálculo y para los puntos de entrada.
- **Si pregunta por los 3 FP de `shared/application.yml`:** decir que están
  documentados en el README como limitación conocida y que se resuelven en
  el Sprint 2 con el extractor de Maven, no filtrándolos a mano.
- **Si pregunta por la dirección de las aristas:** nuestro tool emite
  dirección de llamada; microSecEnD usa dirección de dataflow;
  `evaluacion.py` compara pares no dirigidos (frozenset) porque la
  dirección es una convención.
- **Si pregunta por qué no se diferencian publicador y consumidor del
  broker:** hace falta analizar el código de los listeners (RF-11) — es
  Sprint 2.
- **Si pregunta por la confianza "alta":** explicar la regla por arista y
  mostrar `mini_feign` en los tests como el ejemplo canónico (Feign +
  `customer-service.url` detectan la misma arista → alta).
