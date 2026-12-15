// Términos representativos (6.1), nubes de palabras (6.2) y embeddings de palabras (6.5 y 6.6)
import { API, colorCategoria, escapar, llamar, mostrarCargando, mostrarError, nombreCategoria } from "./api.js";

const $ = (id) => document.getElementById(id);
const CONFIG = { responsive: true, displaylogo: false, displayModeBar: false };

export async function iniciar() {
  try {
    const categorias = await llamar("/categorias");
    $("voc-categoria").innerHTML = categorias
      .map((c) => `<option value="${escapar(c)}">${escapar(nombreCategoria(c))}</option>`).join("");
  } catch (error) {
    mostrarError($("voc-grafica"), error);
    return;
  }
  $("voc-categoria").addEventListener("change", cargarCategoria);
  $("voc-n").addEventListener("change", cargarCategoria);
  $("voc-palabra-boton").addEventListener("click", consultarPalabra);
  $("voc-palabra").addEventListener("keydown", (e) => e.key === "Enter" && consultarPalabra());
  $("voc-comparar").addEventListener("click", compararPalabras);
  cargarCategoria();
  consultarPalabra();
}

export function alMostrar() {
  ["voc-grafica", "voc-vector"].forEach((id) => $(id).data && Plotly.Plots.resize($(id)));
}

async function cargarCategoria() {
  const categoria = $("voc-categoria").value;
  const n = Number($("voc-n").value) || 15;
  try {
    const datos = await llamar(`/terminos/${encodeURIComponent(categoria)}?n=${n}`);
    const terminos = [...datos.terminos].reverse();       // el más importante arriba
    Plotly.react("voc-grafica", [{
      type: "bar", orientation: "h",
      x: terminos.map((t) => t.importancia), y: terminos.map((t) => t.termino),
      marker: { color: colorCategoria(categoria) },
      hovertemplate: "%{y}: %{x:.4f}<extra></extra>",
    }], {
      margin: { l: 110, r: 15, t: 5, b: 40 }, xaxis: { title: { text: "Importancia (TF-IDF promedio)", font: { size: 12 } } },
      yaxis: { automargin: true, tickfont: { size: 11 } }, font: { family: "system-ui, sans-serif" },
    }, CONFIG);
  } catch (error) {
    mostrarError($("voc-grafica"), error);
  }
  // La imagen la genera el servicio 6.2
  $("voc-nube").src = `${API}/nube/${encodeURIComponent(categoria)}?n_terminos=100&ancho=900&alto=420`;
}

async function consultarPalabra() {
  const palabra = $("voc-palabra").value.trim();
  if (!palabra) return;
  const n = Number($("voc-palabra-n").value) || 10;
  const zona = $("voc-similares");
  mostrarCargando(zona, "Buscando…");
  try {
    const [similares, vector] = await Promise.all([
      llamar(`/palabras/${encodeURIComponent(palabra)}/similares?n=${n}`),
      llamar(`/palabras/${encodeURIComponent(palabra)}/vector`),
    ]);
    const nota = similares.palabra_usada !== palabra.toLowerCase()
      ? `<p class="ayuda">No está «${escapar(palabra)}» tal cual; se usó su lema «${escapar(similares.palabra_usada)}».</p>` : "";
    zona.innerHTML = `${nota}<table class="tabla-palabras">${similares.resultados.map((r) => `
      <tr><td>${escapar(r.palabra)}</td><td class="similitud" style="text-align:left">
        <div class="barra"><span style="width:${Math.max(0, r.similitud) * 100}%"></span></div>
        <span class="detalle-valor">${r.similitud.toFixed(3)}</span></td></tr>`).join("")}</table>`;
    Plotly.react("voc-vector", [{
      type: "bar", y: vector.vector, x: vector.vector.map((_, i) => i),
      marker: { color: vector.vector.map((v) => (v >= 0 ? "#4338ca" : "#db2777")) },
      hovertemplate: "dimensión %{x}: %{y:.4f}<extra></extra>",
    }], {
      margin: { l: 40, r: 10, t: 5, b: 30 }, bargap: 0.1,
      xaxis: { title: { text: `${vector.dimension} dimensiones de «${vector.palabra_usada}»`, font: { size: 11 } } },
      font: { family: "system-ui, sans-serif", size: 10 },
    }, CONFIG);
  } catch (error) {
    mostrarError(zona, error);
    Plotly.purge("voc-vector");
  }
}

async function compararPalabras() {
  const a = $("voc-a").value.trim(), b = $("voc-b").value.trim();
  if (!a || !b) return;
  try {
    const r = await llamar(`/palabras/similitud?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
    $("voc-similitud").textContent = `${r.similitud.toFixed(3)} (${r.palabra_a} – ${r.palabra_b})`;
  } catch (error) {
    $("voc-similitud").textContent = error.message;
  }
}
