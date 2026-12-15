// Comunicación con la API y utilidades compartidas por todas las secciones.
// nginx reenvía /api/... al contenedor de la API (ver nginx.conf).
export const API = "/api";

export async function llamar(ruta, { metodo = "GET", cuerpo } = {}) {
  const opciones = { method: metodo, headers: {} };
  if (cuerpo !== undefined) {
    opciones.headers["Content-Type"] = "application/json";
    opciones.body = JSON.stringify(cuerpo);
  }
  let respuesta;
  try {
    respuesta = await fetch(`${API}${ruta}`, opciones);
  } catch {
    throw new Error("No se pudo conectar con la API. ¿Está corriendo el contenedor noticias-api?");
  }
  const tipo = respuesta.headers.get("content-type") || "";
  const datos = tipo.includes("application/json") ? await respuesta.json() : await respuesta.blob();
  if (!respuesta.ok) {
    const detalle = datos && datos.detail;
    const mensaje = Array.isArray(detalle)
      ? detalle.map((d) => `${d.loc.slice(-1)[0]}: ${d.msg}`).join("; ")
      : detalle || `Error ${respuesta.status}`;
    throw new Error(mensaje);
  }
  return datos;
}

// Caché de los agrupamientos (6.7 y 6.8): se descargan una sola vez
const cacheClusters = {};
export async function obtenerClusters(algoritmo) {
  if (!cacheClusters[algoritmo]) cacheClusters[algoritmo] = llamar(`/clusters/${algoritmo}`);
  return cacheClusters[algoritmo];
}

// ---------------------------------------------------------------- colores
// Categorías originales: mismos colores en toda la aplicación
export const COLORES_CATEGORIA = {
  politica: "#2563eb",
  economia: "#16a34a",
  cultura: "#d97706",
  sociedad: "#db2777",
};
export const NOMBRES_CATEGORIA = {
  politica: "Política", economia: "Economía", cultura: "Cultura", sociedad: "Sociedad",
};
export const colorCategoria = (c) => COLORES_CATEGORIA[c] || "#64748b";
export const nombreCategoria = (c) => NOMBRES_CATEGORIA[c] || c;

// Grupos descubiertos: paleta distinta a propósito (el grupo 0 no "es" ninguna categoría)
export const COLORES_GRUPO = ["#0f766e", "#7c3aed", "#ea580c", "#0891b2", "#65a30d", "#be123c", "#a16207", "#475569"];
export const colorGrupo = (g) => COLORES_GRUPO[g % COLORES_GRUPO.length];

// ---------------------------------------------------------------- utilidades
export function escapar(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

export function recortar(texto, n) {
  texto = String(texto ?? "");
  return texto.length > n ? texto.slice(0, n).replace(/\s+\S*$/, "") + "…" : texto;
}

export function formatearFecha(iso) {
  if (!iso) return "";
  const [a, m, d] = iso.split("-").map(Number);
  return new Date(a, m - 1, d).toLocaleDateString("es-MX", { day: "numeric", month: "short", year: "numeric" });
}

export function etiquetaCategoria(categoria) {
  return `<span class="etiqueta" style="--c:${colorCategoria(categoria)}">${escapar(nombreCategoria(categoria))}</span>`;
}

export function mostrarError(contenedor, error) {
  contenedor.innerHTML = `<div class="aviso error">${escapar(error.message || error)}</div>`;
}

export function mostrarCargando(contenedor, texto = "Calculando…") {
  contenedor.innerHTML = `<div class="cargando"><span class="giro"></span>${escapar(texto)}</div>`;
}

// Navegación entre secciones (por ejemplo, "ver en el grafo" desde un resultado de búsqueda)
export function irA(seccion, detalle = {}) {
  document.dispatchEvent(new CustomEvent("ir-a", { detail: { seccion, ...detalle } }));
}
