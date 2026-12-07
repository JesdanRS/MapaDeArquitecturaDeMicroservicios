// Interfaz del prototipo. JavaScript simple + Cytoscape.js (React llega en Taller II).
// Los nombres que vienen del repositorio analizado son datos no confiables:
// siempre se insertan como texto (esc / textContent), nunca como HTML.

const estado = { analisisId: null, vista: "contenedores", contenedor: null, cy: null, sondeo: null, datosVista: null };

const COLOR_NODO = {
  persona: "#08427b", sistema: "#1168bd", contenedor: "#438dd5", base_datos: "#2b6cb0",
  cola: "#6b46c1", componente: "#85bbf0", sistema_externo: "#8a8a8a", desconocido: "#ffffff",
};
const COLOR_RELACION = {
  invoca_HTTP: "#2b6cb0", invoca_gRPC: "#2c7a7b", enruta_a: "#dd6b20", se_registra_en: "#718096",
  usa_bd: "#2f855a", publica_en: "#805ad5", consume_de: "#b83280", depende_de: "#a0aec0",
};
const OCULTAS_POR_DEFECTO = new Set(["depende_de"]);

const $ = (s) => document.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(ruta, opciones = {}) {
  const r = await fetch(ruta, { headers: { "Content-Type": "application/json" }, ...opciones });
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch {}
    throw new Error(msg);
  }
  return r.status === 204 ? null : r.json();
}

// ---------------- Repositorios (HU-02, HU-04) ----------------
$("#form-repo").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const datos = Object.fromEntries(new FormData(ev.target));
  $("#error-repo").textContent = "";
  try {
    await api("/repositorios", { method: "POST", body: JSON.stringify(datos) });
    cargarRepos();
  } catch (e) { $("#error-repo").textContent = e.message; }
});
$("#form-repo select").addEventListener("change", (ev) => {
  $("#form-repo [name=url]").placeholder = ev.target.value === "git" ? "https://github.com/usuario/repo" : "piggymetrics";
});

async function cargarRepos() {
  const repos = await api("/repositorios");
  const ul = $("#lista-repos");
  ul.innerHTML = repos.length ? "" : '<li class="sub">Sin repositorios</li>';
  for (const r of repos) {
    const li = document.createElement("li");
    li.innerHTML = `<div class="titulo">${esc(r.nombre)}</div>
      <div class="sub">${esc(r.origen)} · ${esc(r.url)}</div>
      <div class="botones">
        <button data-a="analizar">Analizar</button><button data-a="renombrar">Renombrar</button><button data-a="eliminar">Eliminar</button>
      </div><div class="analisis-previos"></div>`;
    li.querySelector("[data-a=analizar]").onclick = () => lanzarAnalisis(r);
    li.querySelector("[data-a=renombrar]").onclick = async () => {
      const nombre = prompt("Nuevo nombre", r.nombre);
      if (nombre) { await api(`/repositorios/${r.id}`, { method: "PATCH", body: JSON.stringify({ nombre }) }); cargarRepos(); }
    };
    li.querySelector("[data-a=eliminar]").onclick = async () => {
      if (confirm(`¿Eliminar ${r.nombre} y sus análisis?`)) { await api(`/repositorios/${r.id}`, { method: "DELETE" }); cargarRepos(); }
    };
    ul.appendChild(li);
    const previos = await api(`/analisis?repositorio_id=${r.id}`);
    const cont = li.querySelector(".analisis-previos");
    for (const a of previos.slice(0, 6)) {
      const enlace = document.createElement("a");
      enlace.textContent = `#${a.id} ${a.estado === "Completado" ? "✓" : a.estado === "Fallido" ? "✗" : "…"}`;
      enlace.title = `${a.estado} · ${a.commit_sha ?? ""}`;
      enlace.onclick = () => seguir(a.id);
      cont.appendChild(enlace);
    }
  }
}

// ---------------- Análisis (HU-05, HU-06) ----------------
async function lanzarAnalisis(repo) {
  let referencia = null;
  if (repo.origen === "git") referencia = prompt("Rama, tag o commit (vacío = rama por defecto)", "") || null;
  const a = await api("/analisis", { method: "POST", body: JSON.stringify({ repositorio_id: repo.id, referencia }) });
  seguir(a.id);
}

async function seguir(id) {
  clearTimeout(estado.sondeo);
  const a = await api(`/analisis/${id}`);
  $("#seguimiento").hidden = false;
  $("#analisis-id").textContent = `#${a.id}`;
  const est = $("#analisis-estado");
  est.textContent = a.estado; est.className = `estado ${a.estado}`;
  $("#analisis-etapa").textContent = a.estado === "Fallido" ? `en «${a.etapa}»: ${a.motivo_error}` :
    a.estado === "Completado" ? `${a.duracion_s} s · commit ${(a.commit_sha || "—").slice(0, 8)}` : a.etapa || "";
  $("#analisis-eventos").innerHTML = a.eventos.map((e) => `<li><b>${esc(e.etapa)}</b> — ${esc(e.mensaje)}</li>`).join("");
  if (a.estado === "En cola" || a.estado === "En curso") {
    estado.sondeo = setTimeout(() => seguir(id), 1500);   // RF-05: actualización ≤ 5 s
  } else {
    cargarRepos();
    if (a.estado === "Completado") abrirAnalisis(a.id);
  }
}

function abrirAnalisis(id) {
  estado.analisisId = id;
  ["#btn-dsl", "#btn-json", "#btn-png", "#btn-eval", "#btn-eval-msd"].forEach((s) => ($(s).disabled = false));
  mostrarVista("contenedores");
}

// ---------------- Vistas C4 (HU-15) ----------------
document.querySelectorAll(".pestanias button").forEach((b) =>
  b.addEventListener("click", () => estado.analisisId && mostrarVista(b.dataset.vista, estado.contenedor)));

async function mostrarVista(vista, contenedor = null) {
  if (vista === "componentes" && !contenedor) return;
  estado.vista = vista; estado.contenedor = vista === "componentes" ? contenedor : estado.contenedor;
  const base = `/analisis/${estado.analisisId}/vistas`;
  const datos = await api(vista === "componentes" ? `${base}/componentes/${contenedor.id}` : `${base}/${vista}`);
  estado.datosVista = datos;
  document.querySelectorAll(".pestanias button").forEach((b) => {
    b.classList.toggle("activa", b.dataset.vista === vista);
    if (b.dataset.vista === "componentes") b.disabled = !estado.contenedor;
  });
  const migas = $("#migas");
  migas.innerHTML = "";
  const raiz = document.createElement("a"); raiz.textContent = "Sistema"; raiz.onclick = () => mostrarVista("contenedores");
  migas.append(raiz, ` › ${datos.titulo}`);
  dibujar(datos.elementos);
}

function dibujar(elementos) {
  const lienzo = $("#lienzo");
  lienzo.innerHTML = "";
  if (estado.cy) estado.cy.destroy();
  const cy = (estado.cy = cytoscape({
    container: lienzo,
    elements: elementos,
    wheelSensitivity: 0.25,
    style: [
      { selector: "node", style: {
          label: (n) => n.data("tecnologia") ? `${n.data("label")}\n[${n.data("tecnologia")}]` : n.data("label"),
          "text-wrap": "wrap", "text-valign": "center", "text-halign": "center", "font-size": 11,
          color: "#fff", "background-color": (n) => COLOR_NODO[n.data("tipo")] || "#438dd5",
          shape: "round-rectangle", width: 150, height: 56, "border-width": 1, "border-color": "#2a4365" } },
      { selector: 'node[tipo="base_datos"]', style: { shape: "barrel" } },
      { selector: 'node[tipo="cola"]', style: { shape: "cut-rectangle" } },
      { selector: 'node[tipo="persona"]', style: { shape: "ellipse", width: 90, height: 90 } },
      { selector: 'node[tipo="componente"]', style: { color: "#1a202c", "border-color": "#4a77a8" } },
      { selector: 'node[tipo="desconocido"]', style: { color: "#c53030", "border-color": "#c53030", "border-style": "dashed", "border-width": 2 } },
      { selector: 'node[tipo="limite"]', style: {
          "background-opacity": 0.04, "background-color": "#1168bd", "border-style": "dashed", "border-color": "#1168bd",
          "border-width": 2, label: "data(label)", color: "#1168bd", "text-valign": "bottom", "text-halign": "center",
          "font-size": 13, "font-weight": "bold", padding: 24 } },
      { selector: "edge", style: {
          width: (e) => ({ alta: 2.8, media: 1.8, baja: 1.2 }[e.data("confianza")] || 1.5),
          "line-color": (e) => COLOR_RELACION[e.data("tipo")] || "#4a5568",
          "target-arrow-color": (e) => COLOR_RELACION[e.data("tipo")] || "#4a5568",
          "target-arrow-shape": "triangle", "curve-style": "bezier", "arrow-scale": 0.9,
          label: "data(label)", "font-size": 9, color: "#2d3748", "text-rotation": "autorotate", "text-opacity": 0,
          "text-background-color": "#fff", "text-background-opacity": 0.8, "text-background-padding": 1 } },
      { selector: 'edge[confianza="baja"]', style: { "line-style": "dotted" } },
      { selector: 'edge[tipo="depende_de"]', style: { "line-style": "dashed" } },
      { selector: ":selected", style: { "overlay-color": "#f6ad55", "overlay-opacity": 0.35 } },
      { selector: "edge:selected, edge.resaltada", style: { "text-opacity": 1, "z-index": 10 } },
      { selector: ".atenuado", style: { opacity: 0.15 } },
      { selector: ".oculto", style: { display: "none" } },
    ],
    layout: { name: "preset" },
}));

  // El limite C4 es decoracion visual, no un elemento del codigo: nada de
  // tap/hover/select/dbltap sobre el (ademas la vista lo envia con
  // selectable:false para que Cytoscape tampoco lo seleccione internamente).
  const esLimite = (n) => n.data("tipo") === "limite";

  cy.on("tap", "node", (ev) => { if (!esLimite(ev.target)) detalleElemento(ev.target.data()); });
  // al pasar sobre un nodo se resaltan sus relaciones y se atenúa el resto
  cy.on("mouseover", "node", (ev) => {
    if (esLimite(ev.target)) return;
    // Hay que incluir los ancestros de TODOS los vecinos, no solo del nodo
    // bajo el mouse: la opacidad del limite padre se propaga a sus hijos en
    // Cytoscape, asi que si el limite se atenua, el vecino se ve apagado
    // aunque no este el mismo atenuado.
    const vecinos = ev.target.closedNeighborhood();
    const vecindad = vecinos.union(vecinos.ancestors());
    cy.elements().not(vecindad).addClass("atenuado");
    ev.target.connectedEdges().addClass("resaltada");
  });
  cy.on("mouseout", "node", () => cy.elements().removeClass("atenuado resaltada"));
  cy.on("tap", "edge", (ev) => detalleRelacion(ev.target.data()));
  cy.on("dbltap", "node", (ev) => {           // RF-21: doble clic baja de nivel
    const d = ev.target.data();
    if (d.tipo === "contenedor" && /^\d+$/.test(d.id)) mostrarVista("componentes", { id: Number(d.id), nombre: d.label });
  });
  construirFiltros(cy);   // aplica filtros y ordena el grafo
  construirLeyenda();
}

// Layout jerárquico: los nodos sin relaciones entrantes (gateway, monitoreo…)
// arriba, los servicios al medio y las bases de datos abajo. Los sistemas
// externos se ubican fuera del límite del sistema, como pide C4.
function ordenar(cy) {
  const visibles = cy.elements().not(cy.edges(".oculto"));
  const nodos = cy.nodes().filter((n) => n.data("tipo") !== "limite" && !n.isParent());
  const raices = nodos.filter((n) => n.incomers("edge").not(".oculto").length === 0);
  visibles.layout({ name: "breadthfirst", directed: true, roots: raices.length ? raices : undefined,
    spacingFactor: 1.0, padding: 20, nodeDimensionsIncludeLabels: true, animate: false }).run();
  const limite = cy.nodes('[tipo="limite"]');
  const fuera = cy.nodes('[tipo="sistema_externo"], [tipo="desconocido"], [tipo="persona"]').filter((n) => !n.isChild());
  if (limite.length && fuera.length) {
    const caja = limite.boundingBox();
    fuera.forEach((n, i) => n.position({ x: caja.x2 + 140, y: caja.y1 + 60 + i * 90 }));
  }
  // Nivel 3: quienes llaman al contenedor (aristas hacia el límite) van encima de él
  if (limite.length) {
    const caja = limite.boundingBox();
    const llamantes = nodos.filter((n) => !n.isChild() && n.outgoers("edge").some((e) => e.target().same(limite)));
    llamantes.forEach((n, i) => n.position({ x: caja.x1 + 90 + i * 190, y: caja.y1 - 110 }));
  }
  cy.fit(undefined, 25);
}

function construirFiltros(cy) {
  const tipos = [...new Set(cy.edges().map((e) => e.data("tipo")))].sort();
  const confianzas = ["alta", "media", "baja"];
  const f = $("#filtros");
  f.innerHTML = '<span class="grupo">Relaciones:</span>' +
    tipos.map((t) => `<label><input type="checkbox" data-tipo="${esc(t)}" ${OCULTAS_POR_DEFECTO.has(t) ? "" : "checked"}>${esc(t)}</label>`).join("") +
    '<span class="grupo">Confianza:</span>' +
    confianzas.map((c) => `<label><input type="checkbox" data-conf="${c}" checked><span class="chip ${c}">${c}</span></label>`).join("");
  const aplicar = () => {
    const tiposOn = new Set([...f.querySelectorAll("[data-tipo]:checked")].map((i) => i.dataset.tipo));
    const confOn = new Set([...f.querySelectorAll("[data-conf]:checked")].map((i) => i.dataset.conf));
    cy.edges().forEach((e) => {
      const visible = tiposOn.has(e.data("tipo")) && (!e.data("confianza") || confOn.has(e.data("confianza")));
      e.toggleClass("oculto", !visible);
    });
    ordenar(cy);
  };
  f.querySelectorAll("input").forEach((i) => i.addEventListener("change", aplicar));
  aplicar();
}

function construirLeyenda() {   // RNF-14: leyenda C4 en cada vista
  const nodos = [["persona", "Persona"], ["sistema", "Sistema"], ["contenedor", "Contenedor"], ["base_datos", "Base de datos"],
    ["cola", "Cola / broker"], ["componente", "Componente"], ["sistema_externo", "Sistema externo"]];
  $("#leyenda").innerHTML =
    nodos.map(([t, n]) => `<span><i style="background:${COLOR_NODO[t]}"></i>${n}</span>`).join("") +
    '<span><i style="border:2px dashed #c53030"></i>Destino desconocido</span>' +
    Object.entries(COLOR_RELACION).map(([t, c]) =>
      `<span><i class="linea ${t === "depende_de" ? "discontinua" : ""}" style="border-color:${c}"></i>${t}</span>`).join("") +
    '<span>grosor = confianza (alta › media › baja punteada)</span>';
}

// ---------------- Trazabilidad (HU-14) ----------------
async function detalleElemento(d) {
  const panel = $("#detalle-contenido");
  if (!/^\d+$/.test(d.id)) {
    panel.innerHTML = `<p><b>${esc(d.label)}</b></p><p class="vacio">Elemento de la vista (no proviene del código).</p>`;
    return;
  }
  const e = await api(`/elementos/${d.id}`);
  const endpoints = (d.endpoints || []).map((p) => `<li>${esc(p.nombre)}</li>`).join("");
  const attrs = Object.entries(e.atributos).filter(([k, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length));
  panel.innerHTML = `
    <dl><dt>Elemento</dt><dd><b>${esc(e.nombre)}</b></dd>
      <dt>Tipo</dt><dd>${esc(e.tipo)} (nivel C4 ${e.nivel_c4})</dd>
      <dt>Tecnología</dt><dd>${esc(e.tecnologia || "—")}</dd>
      ${attrs.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(Array.isArray(v) ? v.join(", ") : v)}</dd>`).join("")}
    </dl>
    ${endpoints ? `<h2>Endpoints</h2><ul class="endpoints">${endpoints}</ul>` : ""}
    ${e.tipo === "contenedor" ? '<p><button id="btn-bajar">Ver componentes (nivel 3)</button></p>' : ""}
    <h2>Evidencias (${e.evidencias.length})</h2><div id="lista-evidencias"></div>`;
  const bajar = $("#btn-bajar");
  if (bajar) bajar.onclick = () => mostrarVista("componentes", { id: e.id, nombre: e.nombre });
  pintarEvidencias(e.evidencias);
}

async function detalleRelacion(d) {
  const panel = $("#detalle-contenido");
  if (!d.relacion_id) { panel.innerHTML = `<p><b>${esc(d.label)}</b></p>`; return; }
  const r = await api(`/relaciones/${d.relacion_id}/evidencia`);
  const nombre = (id) => estado.cy.getElementById(String(id)).data("label") || `#${id}`;
  panel.innerHTML = `
    <dl><dt>Relación</dt><dd><b>${esc(nombre(r.origen_id))} → ${esc(nombre(r.destino_id))}</b></dd>
      <dt>Tipo</dt><dd>${esc(r.tipo)}</dd><dt>Protocolo</dt><dd>${esc(r.protocolo || "—")}</dd>
      <dt>Confianza</dt><dd><span class="chip ${esc(r.confianza)}">${esc(r.confianza)}</span></dd>
      <dt>Detalle</dt><dd>${esc(r.detalle || "—")}</dd></dl>
    <h2>Evidencias (${r.evidencias.length})</h2><div id="lista-evidencias"></div>`;
  pintarEvidencias(r.evidencias);
}

function pintarEvidencias(evidencias) {
  const cont = $("#lista-evidencias");
  for (const ev of evidencias) {
    const caja = document.createElement("div");
    caja.className = "evidencia";
    caja.innerHTML = `<div class="cab"><code>${esc(ev.archivo)}:${ev.linea_inicio}${ev.linea_fin !== ev.linea_inicio ? "-" + ev.linea_fin : ""}</code>
      <span>${esc(ev.extractor || "")}</span></div>`;
    caja.querySelector(".cab").onclick = () => verFragmento(ev.id, caja);
    cont.appendChild(caja);
    if (evidencias.length <= 3) verFragmento(ev.id, caja);
  }
}

async function verFragmento(id, caja) {
  if (caja.querySelector("pre")) { caja.querySelector("pre").remove(); return; }
  const pre = document.createElement("pre");
  pre.className = "codigo";
  try {
    const f = await api(`/evidencias/${id}/fragmento`);
    for (const l of f.lineas) {
      const div = document.createElement("div");
      if (l.n >= f.resaltado[0] && l.n <= f.resaltado[1]) div.className = "marcada";
      const n = document.createElement("span"); n.className = "n"; n.textContent = l.n;
      div.append(n, l.texto);
      pre.appendChild(div);
    }
  } catch (e) { pre.textContent = `  ${e.message}`; }
  caja.appendChild(pre);
}

// ---------------- Exportación y evaluación ----------------
$("#btn-dsl").onclick = () => window.open(`/analisis/${estado.analisisId}/exportar/structurizr`);
$("#btn-json").onclick = () => window.open(`/analisis/${estado.analisisId}/exportar/json`);
$("#btn-png").onclick = () => {
  const a = document.createElement("a");
  a.href = estado.cy.png({ full: true, scale: 2, bg: "#ffffff" });
  a.download = `vista-${estado.vista}-${estado.analisisId}.png`;
  a.click();
};
const REFERENCIAS = {
  piggymetrics: { titulo: "Evaluación — referencia manual (ejemplo)",
    nota: "Referencia elaborada a mano para piggymetrics. Es una demostración del cálculo (RF-27), no el resultado final de la investigación." },
  piggymetrics_microsecend: { titulo: "Evaluación — referencia microSecEnD",
    nota: "Referencia externa: microSecEnD (Schneider et al., MSR 2023). 17 componentes y 36 conexiones tomados verbatim del conjunto de datos público; la dirección es dataflow y aquí se compara como pares sin dirección." },
};
async function evaluarContra(nombre) {
  try {
    const referencia = await api(`/referencias/${nombre}`);
    const metricas = await api(`/analisis/${estado.analisisId}/evaluacion`, { method: "POST", body: JSON.stringify(referencia) });
    const info = REFERENCIAS[nombre] || { titulo: "Evaluación", nota: "" };
    $("#eval-titulo").textContent = info.titulo;
    $("#eval-nota").textContent = info.nota;
    $("#tabla-eval").innerHTML = "<tr><th>Característica</th><th>VP</th><th>FP</th><th>FN</th><th>P</th><th>R</th><th>F1</th></tr>" +
      metricas.map((m) => `<tr><td>${esc(m.caracteristica)}</td><td>${m.vp}</td><td>${m.fp}</td><td>${m.fn}</td>
        <td>${m.precision.toFixed(2)}</td><td>${m.exhaustividad.toFixed(2)}</td><td><b>${m.f1.toFixed(2)}</b></td></tr>`).join("");
    $("#csv-eval").href = `/analisis/${estado.analisisId}/evaluacion.csv`;
    $("#dialogo-eval").showModal();
  } catch (e) { alert(`No se pudo evaluar: ${e.message}`); }
}
$("#btn-eval").onclick = () => evaluarContra("piggymetrics");
$("#btn-eval-msd").onclick = () => evaluarContra("piggymetrics_microsecend");

cargarRepos();
