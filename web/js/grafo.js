// 7.3 Exploración incremental de relaciones mediante un grafo (Cytoscape.js)
//
// Funcionamiento:
//  1. El usuario elige una noticia del conjunto o introduce un texto: se agrega como nodo inicial.
//  2. Se recuperan sus N noticias más similares y se agregan como nodos (sin duplicados).
//  3. Se crea una arista entre cada par de nodos cuya similitud coseno supera el umbral (peso = similitud).
//  4. Al seleccionar un nodo se muestran sus datos y se agregan SUS N más similares; se redibuja el layout.
import {
  colorCategoria, escapar, etiquetaCategoria, formatearFecha, irA, llamar,
  mostrarCargando, mostrarError, nombreCategoria, obtenerClusters, recortar, COLORES_CATEGORIA,
} from "./api.js";

const $ = (id) => document.getElementById(id);
const ID_TEXTO = -1;                 // índice del nodo "noticia introducida" (no pertenece a los datos)
const MAX_NODOS = 400;

const estado = {
  cy: null,
  textoInicial: null,                // texto del nodo inicial cuando no es una noticia del conjunto
  expandidos: new Map(),             // índice → N con el que se expandió
  exploracion: new Map(),            // "a|b" → peso: pares nodo-origen → vecina (para no dejar nodos sueltos)
  ocupado: false,
};
let indicePorTitulo = new Map();
let listo;
let percentiles = {};                // de la sección 5.5 (umbrales_similitud.json)
const CLAVE_PERCENTIL = { contenidos: "Embeddings contenidos", titulos: "Embeddings títulos" };

// Umbral inicial: percentil 95 de la similitud entre todas las noticias (solo el 5 % de los pares lo supera)
function aplicarUmbralPorDefecto() {
  const p = percentiles[CLAVE_PERCENTIL[$("grafo-campo").value]];
  const valor = p?.p95 ?? 0.6;
  $("grafo-umbral").value = valor;
  $("grafo-umbral-valor").textContent = Number(valor).toFixed(2);
  $("grafo-umbral-ayuda").textContent = p ? `p90 ${p.p90} · p95 ${p.p95} · p99 ${p.p99}` : "";
}

export function iniciar() {
  listo = preparar();
  return listo;
}

export async function recibir({ indice, texto }) {
  await listo;
  if (indice !== undefined) await iniciarConNoticia(indice);
  else if (texto) await iniciarConTexto(texto);
}

export function alMostrar() {
  estado.cy?.resize();
}

// ------------------------------------------------------------------ preparación
async function preparar() {
  estado.cy = cytoscape({
    container: $("grafo-lienzo"),
    style: estilos(),
    minZoom: 0.2,
    maxZoom: 3,
  });
  estado.cy.on("tap", "node", (e) => seleccionarNodo(e.target));
  mensajeVacio(true);

  $("grafo-umbral").addEventListener("input", () => {
    $("grafo-umbral-valor").textContent = Number($("grafo-umbral").value).toFixed(2);
  });
  $("grafo-umbral").addEventListener("change", () => actualizarAristas(true));
  $("grafo-conectar-origen").addEventListener("change", () => actualizarAristas(false));
  $("grafo-pesos").addEventListener("change", () => estado.cy.style(estilos()));
  $("grafo-campo").addEventListener("change", () => { aplicarUmbralPorDefecto(); reiniciarConMismoOrigen(); });
  $("grafo-reordenar").addEventListener("click", () => reordenar());
  $("grafo-limpiar").addEventListener("click", () => { limpiar(); mensajeVacio(true); });
  $("grafo-imagen").addEventListener("click", descargarImagen);
  $("grafo-buscar").addEventListener("change", () => {
    const indice = indicePorTitulo.get($("grafo-buscar").value);
    if (indice !== undefined) iniciarConNoticia(indice);
  });
  $("grafo-iniciar-texto").addEventListener("click", () => iniciarConTexto($("grafo-texto").value.trim()));
  pintarLeyenda();

  try {
    percentiles = await llamar("/umbrales");
  } catch { /* si falta el archivo se usa 0.60 */ }
  aplicarUmbralPorDefecto();

  try {
    const datos = await obtenerClusters("kmeans");     // solo para la lista de títulos
    indicePorTitulo = new Map(datos.noticias.map((n) => [n.titulo, n.indice]));
    $("grafo-titulos").innerHTML = datos.noticias.map((n) => `<option value="${escapar(n.titulo)}">`).join("");
  } catch (error) {
    mostrarError($("grafo-detalle"), error);
  }
}

function estilos() {
  const mostrarPesos = $("grafo-pesos").checked;
  const umbral = Number($("grafo-umbral").value);
  return [
    { selector: "node", style: {
      "background-color": "data(color)", width: 28, height: 28,
      label: "data(etiqueta)", "font-size": 11, color: "#1f2430", "text-wrap": "wrap", "text-max-width": 130,
      "text-valign": "bottom", "text-margin-y": 4, "border-width": 1.5, "border-color": "#ffffff",
      "text-background-color": "#ffffff", "text-background-opacity": 0.75, "text-background-padding": 1,
    } },
    { selector: "node[?expandido]", style: { "border-width": 3, "border-color": "#334155" } },
    { selector: "node[?inicial]", style: {
      shape: "star", width: 50, height: 50, "border-width": 3, "border-color": "#111827", "font-weight": 700, "font-size": 10,
    } },
    { selector: `node[indice = ${ID_TEXTO}]`, style: { "background-color": "#facc15" } },
    { selector: "node:selected", style: { "overlay-color": "#4338ca", "overlay-opacity": 0.18, "overlay-padding": 6 } },
    { selector: "edge", style: {
      width: `mapData(peso, ${umbral}, 1, 1.5, 9)`,
      "line-color": `mapData(peso, ${umbral}, 1, #cbd5e1, #1e293b)`,
      "curve-style": "haystack", opacity: 0.85,
      label: mostrarPesos ? "data(textoPeso)" : "", "font-size": 8, color: "#475569",
      "text-background-color": "#ffffff", "text-background-opacity": 0.9, "text-background-padding": 1,
    } },
    { selector: "edge[tipo = 'exploracion']", style: {
      "line-style": "dashed", width: 1.2, "line-color": "#94a3b8", opacity: 0.7,
    } },
    { selector: "edge.resaltada", style: { "line-color": "#4338ca", opacity: 1, "z-index": 10 } },
  ];
}

// ------------------------------------------------------------------ construcción del grafo
function limpiar() {
  estado.cy.elements().remove();
  estado.textoInicial = null;
  estado.expandidos.clear();
  estado.exploracion.clear();
  $("grafo-detalle").innerHTML = `<p class="ayuda">Elige una noticia inicial.</p>`;
}

function mensajeVacio(visible) {
  let caja = $("grafo-lienzo").querySelector(".grafo-vacio");
  if (visible && !caja) {
    caja = document.createElement("div");
    caja.className = "grafo-vacio";
    caja.textContent = "Selecciona una noticia del conjunto o introduce un texto para empezar a explorar.";
    $("grafo-lienzo").appendChild(caja);
  }
  if (!visible && caja) caja.remove();
}

function agregarNodo({ indice, titulo, categoria, descripcion, fecha, fuente }, { inicial = false, cerca = null } = {}) {
  const id = `n${indice}`;
  if (estado.cy.getElementById(id).length) return false;             // evitar duplicados
  const posicion = cerca
    ? { x: cerca.x + (Math.random() - 0.5) * 120, y: cerca.y + (Math.random() - 0.5) * 120 }
    : { x: estado.cy.width() / 2, y: estado.cy.height() / 2 };
  estado.cy.add({
    group: "nodes", position: posicion,
    data: {
      id, indice, titulo, categoria, descripcion, fecha, fuente, inicial,
      color: indice === ID_TEXTO ? "#facc15" : colorCategoria(categoria),
      etiqueta: recortar(titulo, 55), expandido: false,
    },
  });
  return true;
}

async function iniciarConNoticia(indice) {
  if (estado.ocupado) return;
  limpiar();
  mensajeVacio(false);
  try {
    const n = await llamar(`/noticias/${indice}`);
    $("grafo-buscar").value = n.titulo;
    agregarNodo({ ...n, indice }, { inicial: true });
    const nodo = estado.cy.getElementById(`n${indice}`);
    await expandir(nodo);
    marcarSeleccion(nodo);
  } catch (error) {
    mostrarError($("grafo-detalle"), error);
  }
}

async function iniciarConTexto(texto) {
  if (estado.ocupado) return;
  if (!texto || texto.length < 3) {
    mostrarError($("grafo-detalle"), new Error("Escribe al menos 3 caracteres."));
    return;
  }
  limpiar();
  mensajeVacio(false);
  estado.textoInicial = texto;
  $("grafo-buscar").value = "";
  agregarNodo({ indice: ID_TEXTO, titulo: `Noticia introducida: ${texto}`, categoria: null,
    descripcion: texto, fecha: "", fuente: "" }, { inicial: true });
  const nodo = estado.cy.getElementById(`n${ID_TEXTO}`);
  await expandir(nodo);
  marcarSeleccion(nodo);
}

function reiniciarConMismoOrigen() {
  // Cambiar entre títulos y contenidos cambia el espacio de similitud: se reconstruye desde el nodo inicial
  const inicial = estado.cy.nodes("[?inicial]");
  if (!inicial.length) return;
  const indice = inicial.data("indice");
  if (indice === ID_TEXTO) iniciarConTexto(estado.textoInicial);
  else iniciarConNoticia(indice);
}

async function vecinasDe(nodo, n) {
  const campo = $("grafo-campo").value;
  const indice = nodo.data("indice");
  if (indice === ID_TEXTO) {
    const r = await llamar(`/similares/${campo}`, {
      metodo: "POST", cuerpo: { texto: estado.textoInicial, n, max_caracteres_contenido: 300 },
    });
    return r.resultados;
  }
  const r = await llamar(`/noticias/${indice}/similares?n=${n}&campo=${campo}`);
  return r.resultados;
}

async function expandir(nodo) {
  const n = Number($("grafo-n").value) || 5;
  const indice = nodo.data("indice");
  if ((estado.expandidos.get(indice) || 0) >= n) return;             // ya tiene sus N vecinas en el grafo
  if (estado.cy.nodes().length >= MAX_NODOS) {
    mostrarError($("grafo-detalle"), new Error(`El grafo llegó a ${MAX_NODOS} nodos. Usa "Limpiar" para empezar otro.`));
    return;
  }
  estado.ocupado = true;
  $("grafo-lienzo").style.cursor = "progress";
  try {
    const vecinas = await vecinasDe(nodo, n);
    let nuevas = 0;
    for (const v of vecinas) {
      if (agregarNodo(v, { cerca: nodo.position() })) nuevas++;
      const clave = [indice, v.indice].sort((a, b) => a - b).join("|");
      estado.exploracion.set(clave, v.similitud);
    }
    estado.expandidos.set(indice, n);
    nodo.data("expandido", true);
    await actualizarAristas(nuevas > 0);
  } catch (error) {
    mostrarError($("grafo-detalle"), error);
  } finally {
    estado.ocupado = false;
    $("grafo-lienzo").style.cursor = "";
  }
}

// Aristas: similitud entre TODOS los pares de nodos del grafo que supera el umbral (servicio /grafo/aristas)
async function actualizarAristas(reacomodar) {
  const cy = estado.cy;
  const indices = cy.nodes().map((n) => n.data("indice"));
  if (indices.length < 2) return;
  const umbral = Number($("grafo-umbral").value);
  const cuerpo = { indices, umbral, campo: $("grafo-campo").value };
  if (estado.textoInicial && indices.includes(ID_TEXTO)) cuerpo.texto = estado.textoInicial;
  const respuesta = await llamar("/grafo/aristas", { metodo: "POST", cuerpo });

  const aristas = new Map();
  for (const a of respuesta.aristas) {
    aristas.set([a.origen, a.destino].sort((x, y) => x - y).join("|"), { peso: a.peso, tipo: "similitud" });
  }
  if ($("grafo-conectar-origen").checked) {
    for (const [clave, peso] of estado.exploracion) {
      if (!aristas.has(clave)) aristas.set(clave, { peso, tipo: "exploracion" });
    }
  }

  cy.batch(() => {
    cy.edges().remove();
    for (const [clave, { peso, tipo }] of aristas) {
      const [a, b] = clave.split("|");
      cy.add({ group: "edges", data: {
        id: `e${clave}`, source: `n${a}`, target: `n${b}`, peso, tipo, textoPeso: peso.toFixed(2),
      } });
    }
  });
  cy.style(estilos());               // la escala de grosor depende del umbral
  if (reacomodar) reordenar();
  const seleccionado = cy.nodes(":selected");
  if (seleccionado.length) pintarDetalle(seleccionado[0]);
}

function reordenar() {
  const cy = estado.cy;
  if (!cy.nodes().length) return;
  const layout = cy.layout({
    name: "cose", animate: true, animationDuration: 600, randomize: false, fit: true, padding: 50,
    nodeDimensionsIncludeLabels: true,          // considera el tamaño de las etiquetas para no encimarlas
    nodeRepulsion: () => 400000, nodeOverlap: 20, componentSpacing: 120,
    idealEdgeLength: (e) => 90 + 220 * (1 - e.data("peso")),   // más similares = más cerca
    edgeElasticity: (e) => 50 + 150 * e.data("peso"), gravity: 0.25, numIter: 1500,
  });
  // Con pocos nodos, "fit" acercaría demasiado: se limita el zoom para que las etiquetas se lean bien
  layout.one("layoutstop", () => {
    if (cy.zoom() > 1.1) {
      cy.zoom(1.1);
      cy.center();
    }
  });
  layout.run();
}

// ------------------------------------------------------------------ selección y detalle
// Resalta el nodo y sus conexiones y muestra su información (sin expandirlo)
function marcarSeleccion(nodo) {
  estado.cy.nodes().unselect();
  nodo.select();
  estado.cy.edges().removeClass("resaltada");
  nodo.connectedEdges().addClass("resaltada");
  pintarDetalle(nodo);
}

async function seleccionarNodo(nodo) {
  marcarSeleccion(nodo);
  if ($("grafo-expandir-clic").checked && !estado.ocupado) {
    await expandir(nodo);
    pintarDetalle(nodo);
  }
}

async function pintarDetalle(nodo) {
  const caja = $("grafo-detalle");
  const indice = nodo.data("indice");
  const relacionadas = nodo.connectedEdges()
    .map((e) => ({ otro: e.source().id() === nodo.id() ? e.target() : e.source(), peso: e.data("peso"), tipo: e.data("tipo") }))
    .sort((a, b) => b.peso - a.peso);
  const lista = relacionadas.map(({ otro, peso, tipo }) => `
    <li><button class="enlace" data-nodo="${otro.id()}" style="text-align:left">${escapar(recortar(otro.data("titulo"), 85))}</button>
      <span class="peso" title="${tipo === "exploracion" ? "No supera el umbral" : "Similitud coseno"}">
        ${peso.toFixed(3)}${tipo === "exploracion" ? " ⋯" : ""}</span></li>`).join("");
  const expandidoCon = estado.expandidos.get(indice);
  const cabecera = indice === ID_TEXTO
    ? `<h3>Noticia introducida</h3><p>${escapar(recortar(estado.textoInicial, 600))}</p>`
    : `<h3>${escapar(nodo.data("titulo"))}</h3><div id="grafo-detalle-noticia">${""}</div>`;

  caja.innerHTML = `${cabecera}
    <div class="acciones" style="flex-wrap:wrap">
      <button class="enlace" id="grafo-det-expandir">${expandidoCon ? `Expandida con N = ${expandidoCon}` : "Agregar sus noticias similares"}</button>
      ${indice !== ID_TEXTO ? `<button class="enlace" id="grafo-det-mapa">Ver en el mapa</button>` : ""}
      <button class="enlace" id="grafo-det-buscar">Buscar similares</button>
    </div>
    <h3>Relacionadas en el grafo (${relacionadas.length})</h3>
    ${lista ? `<ul class="lista-relacionadas">${lista}</ul>` : `<p class="ayuda">Sin conexiones con el umbral actual.</p>`}`;

  $("grafo-det-expandir").onclick = async () => { await expandir(nodo); pintarDetalle(nodo); };
  if ($("grafo-det-mapa")) $("grafo-det-mapa").onclick = () => irA("agrupamiento", { indice });
  $("grafo-det-buscar").onclick = () => irA("busqueda", { texto: indice === ID_TEXTO ? estado.textoInicial : nodo.data("titulo") });
  caja.querySelectorAll("[data-nodo]").forEach((b) => b.addEventListener("click", () => {
    const destino = estado.cy.getElementById(b.dataset.nodo);
    estado.cy.animate({ center: { eles: destino }, duration: 300 });
    seleccionarNodo(destino);
  }));

  if (indice !== ID_TEXTO) {
    const zona = $("grafo-detalle-noticia");
    mostrarCargando(zona, "Cargando noticia…");
    try {
      const n = await llamar(`/noticias/${indice}`);
      if (!zona.isConnected) return;               // el usuario ya eligió otro nodo
      zona.innerHTML = `
        <div class="meta">${etiquetaCategoria(n.categoria)}<span>${escapar(n.fuente)}</span>
          <span>${formatearFecha(n.fecha)}</span></div>
        <p>${escapar(n.descripcion)}</p>
        <div class="contenido-completo">${escapar(recortar(n.contenido, 1200))}</div>
        ${n.url ? `<p><a href="${escapar(n.url)}" target="_blank" rel="noopener">Abrir en El País</a></p>` : ""}`;
    } catch (error) {
      mostrarError(zona, error);
    }
  }
}

// ------------------------------------------------------------------ extras
function pintarLeyenda() {
  const categorias = Object.keys(COLORES_CATEGORIA).map((c) =>
    `<span class="item"><span class="circulo" style="background:${colorCategoria(c)}"></span>${nombreCategoria(c)}</span>`).join("");
  $("grafo-leyenda").innerHTML = `${categorias}
    <span class="item"><span class="estrella">★</span>Noticia inicial</span>
    <span class="item"><span class="estrella" style="color:#ca8a04">★</span>Noticia introducida</span>
    <span class="item"><span class="circulo" style="background:#fff;border:3px solid #334155"></span>Ya expandida</span>
    <span class="item"><span class="linea"></span>Similitud alta</span>
    <span class="item"><span class="linea fina"></span>Similitud cercana al umbral</span>
    <span class="item"><span class="linea punteada"></span>Debajo del umbral (de exploración)</span>`;
}

function descargarImagen() {
  if (!estado.cy.nodes().length) return;
  const enlace = document.createElement("a");
  enlace.href = estado.cy.png({ full: true, scale: 2, bg: "#ffffff" });
  enlace.download = "grafo_noticias.png";
  enlace.click();
}
