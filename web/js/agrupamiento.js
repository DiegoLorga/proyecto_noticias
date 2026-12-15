// 7.2 Exploración de agrupamientos (servicios 6.7 y 6.8)
import {
  colorCategoria, colorGrupo, escapar, etiquetaCategoria, formatearFecha, irA, llamar,
  mostrarCargando, mostrarError, nombreCategoria, obtenerClusters, recortar,
} from "./api.js";

const $ = (id) => document.getElementById(id);
const estado = {
  algoritmo: "kmeans",
  datos: null,          // respuesta de /clusters/{algoritmo}
  consulta: null,       // {tipo: "noticia"|"texto", indice?, texto?, x, y, cluster, vecinos: [{indice, similitud}]}
  seleccionada: null,   // índice de la noticia cuyo detalle se muestra
};
let indicePorTitulo = new Map();
let listo;

export function iniciar() {
  listo = preparar();
  return listo;
}

async function preparar() {
  $("agrup-algoritmo").addEventListener("change", async (e) => {
    estado.algoritmo = e.target.value;
    await cargar();
    if (estado.consulta?.tipo === "texto") await ubicarTexto(estado.consulta.texto);   // el grupo depende del algoritmo
  });
  $("agrup-buscar").addEventListener("change", () => {
    const indice = indicePorTitulo.get($("agrup-buscar").value);
    if (indice !== undefined) consultarNoticia(indice);
  });
  $("agrup-ubicar").addEventListener("click", () => ubicarTexto($("agrup-texto").value.trim()));
  $("agrup-vecinos").addEventListener("change", () => {
    if (estado.consulta?.tipo === "noticia") consultarNoticia(estado.consulta.indice);
    if (estado.consulta?.tipo === "texto") ubicarTexto(estado.consulta.texto);
  });
  await cargar();
}

export function alMostrar() {
  ["grafica-grupos", "grafica-categorias"].forEach((id) => Plotly.Plots.resize($(id)));
}

export async function recibir({ indice, texto }) {
  await listo;
  if (indice !== undefined) await consultarNoticia(indice);
  else if (texto) await ubicarTexto(texto);
}

// ------------------------------------------------------------------ datos
async function cargar() {
  mostrarCargando($("agrup-metricas"), "Cargando agrupamiento…");
  try {
    estado.datos = await obtenerClusters(estado.algoritmo);
  } catch (error) {
    mostrarError($("agrup-metricas"), error);
    return;
  }
  const d = estado.datos;
  indicePorTitulo = new Map(d.noticias.map((n) => [n.titulo, n.indice]));
  $("agrup-titulos").innerHTML = d.noticias.map((n) => `<option value="${escapar(n.titulo)}">`).join("");
  const nombre = estado.algoritmo === "kmeans" ? "K-means" : "jerárquico aglomerativo";
  $("agrup-titulo-1").textContent = `Gráfica 1. Agrupamiento automático (${nombre}, k = ${d.n_clusters})`;
  const m = d.metricas || {};
  const fmt = (v) => (typeof v === "number" ? v.toFixed(3) : "—");
  $("agrup-metricas").innerHTML = `
    <span>Silhouette <strong>${fmt(m.silhouette)}</strong></span>
    <span>ARI vs. categorías <strong>${fmt(m.ARI)}</strong></span>
    <span>NMI vs. categorías <strong>${fmt(m.NMI)}</strong></span>
    <span>Varianza conservada por PCA <strong>${(d["varianza_pca_%"] || []).reduce((a, b) => a + b, 0).toFixed(1)} %</strong></span>
    <span>Representación <strong>${escapar(d.representacion || "")}</strong></span>`;
  pintarGrupos();
  dibujar();
}

async function consultarNoticia(indice) {
  const n = Number($("agrup-vecinos").value) || 5;
  try {
    const r = await llamar(`/noticias/${indice}/similares?n=${n}&campo=contenidos`);
    const punto = estado.datos.noticias[indice];
    estado.consulta = {
      tipo: "noticia", indice, x: punto.x, y: punto.y, cluster: punto.cluster,
      vecinos: r.resultados.map((v) => ({ indice: v.indice, similitud: v.similitud })),
    };
    $("agrup-buscar").value = punto.titulo;
    dibujar();
    mostrarDetalle(indice);
  } catch (error) {
    mostrarError($("agrup-detalle"), error);
  }
}

async function ubicarTexto(texto) {
  if (!texto || texto.length < 3) {
    mostrarError($("agrup-detalle"), new Error("Escribe al menos 3 caracteres."));
    return;
  }
  const boton = $("agrup-ubicar");
  boton.disabled = true;
  mostrarCargando($("agrup-detalle"), "Calculando el embedding y ubicando la noticia…");
  try {
    const r = await llamar(`/clusters/${estado.algoritmo}/ubicar`, {
      metodo: "POST", cuerpo: { texto, n_vecinos: Number($("agrup-vecinos").value) || 5 },
    });
    estado.consulta = { tipo: "texto", texto, x: r.x, y: r.y, cluster: r.cluster, terminos: r.terminos_cluster,
      vecinos: r.vecinos.map((v) => ({ indice: v.indice, similitud: v.similitud })) };
    estado.seleccionada = null;
    dibujar();
    detalleTexto();
  } catch (error) {
    mostrarError($("agrup-detalle"), error);
  } finally {
    boton.disabled = false;
  }
}

// ------------------------------------------------------------------ gráficas
function trazasBase(colorear) {
  const d = estado.datos;
  const grupos = new Map();
  for (const n of d.noticias) {
    const clave = colorear === "grupo" ? n.cluster : n.categoria;
    if (!grupos.has(clave)) grupos.set(clave, []);
    grupos.get(clave).push(n);
  }
  const claves = [...grupos.keys()].sort((a, b) => (a > b ? 1 : -1));
  return claves.map((clave) => {
    const puntos = grupos.get(clave);
    const terminos = colorear === "grupo" ? (d.grupos[clave]?.terminos || []).slice(0, 3).join(", ") : "";
    return {
      type: "scatter", mode: "markers",
      name: colorear === "grupo" ? `Grupo ${clave} · ${terminos}` : nombreCategoria(clave),
      x: puntos.map((p) => p.x), y: puntos.map((p) => p.y),
      customdata: puntos.map((p) => p.indice),
      text: puntos.map((p) => `${escapar(recortar(p.titulo, 70))}<br>${nombreCategoria(p.categoria)} · grupo ${p.cluster}`),
      hovertemplate: "%{text}<extra></extra>",
      marker: { size: 6, opacity: 0.7, color: colorear === "grupo" ? colorGrupo(clave) : colorCategoria(clave) },
    };
  });
}

function trazasResaltado() {
  const c = estado.consulta, d = estado.datos, trazas = [];
  if (c) {
    const vecinos = c.vecinos.map((v) => d.noticias[v.indice]);
    trazas.push({
      type: "scatter", mode: "lines", hoverinfo: "skip", showlegend: false,
      x: vecinos.flatMap((v) => [c.x, v.x, null]), y: vecinos.flatMap((v) => [c.y, v.y, null]),
      line: { color: "#111827", width: 1, dash: "dot" },
    });
    trazas.push({
      type: "scatter", mode: "markers", name: "Vecinas más cercanas", showlegend: false,
      x: vecinos.map((v) => v.x), y: vecinos.map((v) => v.y), customdata: vecinos.map((v) => v.indice),
      text: c.vecinos.map((v, i) => `${escapar(recortar(vecinos[i].titulo, 70))}<br>similitud ${v.similitud.toFixed(3)}`),
      hovertemplate: "%{text}<extra>vecina</extra>",
      marker: { size: 15, symbol: "circle-open", color: "#111827", line: { width: 2 } },
    });
    trazas.push({
      type: "scatter", mode: "markers", name: "Noticia consultada", showlegend: false,
      x: [c.x], y: [c.y], customdata: [c.tipo === "noticia" ? c.indice : -1],
      text: [c.tipo === "noticia" ? escapar(recortar(d.noticias[c.indice].titulo, 70)) : "Noticia introducida"],
      hovertemplate: "%{text}<extra>consulta</extra>",
      marker: { size: 22, symbol: "star", color: "#facc15", line: { color: "#111827", width: 1.5 } },
    });
  }
  if (estado.seleccionada !== null && estado.seleccionada !== c?.indice) {
    const s = d.noticias[estado.seleccionada];
    trazas.push({
      type: "scatter", mode: "markers", showlegend: false, hoverinfo: "skip",
      x: [s.x], y: [s.y], marker: { size: 16, symbol: "diamond-open", color: "#dc2626", line: { width: 2.5 } },
    });
  }
  return trazas;
}

function diseno() {
  const d = estado.datos;
  const margen = (a, b) => [a - (b - a) * 0.04, b + (b - a) * 0.04];
  return {
    margin: { l: 55, r: 10, t: 10, b: 50 },
    xaxis: { title: { text: d.ejes?.x || "PC1", font: { size: 12 } }, range: margen(...d.limites.x), zeroline: false },
    yaxis: { title: { text: d.ejes?.y || "PC2", font: { size: 12 } }, range: margen(...d.limites.y), zeroline: false },
    legend: { orientation: "h", y: -0.18, font: { size: 11 } },
    hovermode: "closest", plot_bgcolor: "#fff", paper_bgcolor: "#fff",
    font: { family: "system-ui, sans-serif" },
  };
}

function dibujar() {
  if (!estado.datos) return;
  const config = { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["select2d", "lasso2d"] };
  const resaltado = trazasResaltado();
  Plotly.react("grafica-grupos", [...trazasBase("grupo"), ...resaltado], diseno(), config);
  Plotly.react("grafica-categorias", [...trazasBase("categoria"), ...resaltado], diseno(), config);
  for (const id of ["grafica-grupos", "grafica-categorias"]) {
    const grafica = $(id);
    if (!grafica.dataset.conClic) {
      grafica.dataset.conClic = "1";
      grafica.on("plotly_click", (e) => {
        const indice = e.points[0]?.customdata;
        if (indice === undefined || indice === null) return;
        if (indice === -1) return detalleTexto();
        estado.seleccionada = indice;
        dibujar();
        mostrarDetalle(indice);
      });
    }
  }
}

// ------------------------------------------------------------------ paneles
function pintarGrupos() {
  const d = estado.datos;
  const filas = d.grupos.map((g) => {
    const miembros = d.noticias.filter((n) => n.cluster === g.cluster);
    const conteo = {};
    miembros.forEach((n) => (conteo[n.categoria] = (conteo[n.categoria] || 0) + 1));
    const ordenadas = Object.entries(conteo).sort((a, b) => b[1] - a[1]);
    const [dominante, cuantas] = ordenadas[0] || ["", 0];
    const barra = ordenadas.map(([c, k]) =>
      `<span title="${nombreCategoria(c)}: ${k}" style="width:${(100 * k) / miembros.length}%;background:${colorCategoria(c)}"></span>`).join("");
    return `<div class="grupo-fila"><span class="muestra" style="background:${colorGrupo(g.cluster)}"></span>
      <div style="flex:1"><strong>Grupo ${g.cluster}</strong> · ${miembros.length} noticias ·
        ${(100 * cuantas / miembros.length).toFixed(0)} % ${escapar(nombreCategoria(dominante))}
        <div class="ayuda" style="margin:.1rem 0">${escapar((g.terminos || []).slice(0, 8).join(", "))}</div>
        <div class="composicion">${barra}</div></div></div>`;
  }).join("");
  $("agrup-grupos").innerHTML = `<h3>Composición de los grupos</h3>
    <p class="ayuda">Cada barra muestra qué categorías originales cayeron en el grupo.</p>${filas}`;
}

async function mostrarDetalle(indice) {
  const caja = $("agrup-detalle");
  mostrarCargando(caja, "Cargando noticia…");
  try {
    const n = await llamar(`/noticias/${indice}`);
    caja.innerHTML = `
      <h3>${escapar(n.titulo)}</h3>
      <div class="meta">${etiquetaCategoria(n.categoria)}<span>${escapar(n.fuente)}</span>
        <span>${formatearFecha(n.fecha)}</span>
        <span>K-means: grupo ${n.cluster_kmeans}</span><span>Jerárquico: grupo ${n.cluster_jerarquico}</span></div>
      <p>${escapar(n.descripcion)}</p>
      <div class="contenido-completo">${escapar(recortar(n.contenido, 1500))}</div>
      <div class="acciones">
        ${n.url ? `<a href="${escapar(n.url)}" target="_blank" rel="noopener">Abrir en El País</a>` : ""}
        <button class="enlace" id="det-vecinas">Mostrar sus vecinas</button>
        <button class="enlace" id="det-buscar">Buscar similares</button>
        <button class="enlace" id="det-grafo">Explorar en el grafo</button>
      </div>`;
    $("det-vecinas").onclick = () => consultarNoticia(indice);
    $("det-buscar").onclick = () => irA("busqueda", { texto: n.titulo });
    $("det-grafo").onclick = () => irA("grafo", { indice });
  } catch (error) {
    mostrarError(caja, error);
  }
}

function detalleTexto() {
  const c = estado.consulta, d = estado.datos;
  const filas = c.vecinos.map((v) => {
    const n = d.noticias[v.indice];
    return `<li><button class="enlace" data-indice="${v.indice}">${escapar(recortar(n.titulo, 80))}</button>
      <span class="peso">${v.similitud.toFixed(3)}</span></li>`;
  }).join("");
  $("agrup-detalle").innerHTML = `
    <h3>Noticia introducida</h3>
    <p>${escapar(recortar(c.texto, 300))}</p>
    <div class="meta"><span class="etiqueta" style="--c:${colorGrupo(c.cluster)}">Grupo ${c.cluster}</span>
      <span>${escapar((c.terminos || []).slice(0, 6).join(", "))}</span></div>
    <h3>Noticias más cercanas</h3><ul class="lista-relacionadas">${filas}</ul>`;
  $("agrup-detalle").querySelectorAll("[data-indice]").forEach((b) => b.addEventListener("click", () => {
    estado.seleccionada = Number(b.dataset.indice);
    dibujar();
    mostrarDetalle(estado.seleccionada);
  }));
}
