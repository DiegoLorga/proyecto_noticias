// 7.1 Búsqueda y recuperación de noticias similares (servicios 6.3 y 6.4)
import { escapar, etiquetaCategoria, formatearFecha, irA, llamar, mostrarCargando, mostrarError, recortar } from "./api.js";

const $ = (id) => document.getElementById(id);
let descripcionMetricas = {};

let listo;

export function iniciar() {
  listo = preparar();
  return listo;
}

async function preparar() {
  $("busqueda-boton").addEventListener("click", buscar);
  $("busqueda-texto").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) buscar();
  });
  $("busqueda-metrica").addEventListener("change", actualizarAyuda);
  try {
    descripcionMetricas = await llamar("/metricas");
  } catch { /* la ayuda es opcional */ }
  actualizarAyuda();
  buscar();
}

// Desde otras secciones: "buscar noticias similares a esta"
export async function recibir({ texto }) {
  await listo;
  if (texto) {
    $("busqueda-texto").value = texto;
    buscar();
  }
}

function actualizarAyuda() {
  $("busqueda-ayuda-metrica").textContent = descripcionMetricas[$("busqueda-metrica").value] || "";
}

async function buscar() {
  const texto = $("busqueda-texto").value.trim();
  const zonaT = $("resultados-titulos"), zonaC = $("resultados-contenidos");
  if (texto.length < 3) {
    mostrarError(zonaT, new Error("Escribe al menos 3 caracteres."));
    zonaC.innerHTML = "";
    return;
  }
  const cuerpo = { texto, n: Number($("busqueda-n").value) || 5, metrica: $("busqueda-metrica").value };
  const boton = $("busqueda-boton");
  boton.disabled = true;
  mostrarCargando(zonaT, "Comparando con los títulos…");
  mostrarCargando(zonaC, "Comparando con los contenidos…");
  // Las dos consultas se lanzan a la vez
  await Promise.all([
    pintar("titulos", cuerpo, zonaT),
    pintar("contenidos", cuerpo, zonaC),
  ]);
  boton.disabled = false;
}

async function pintar(campo, cuerpo, zona) {
  try {
    const datos = await llamar(`/similares/${campo}`, { metodo: "POST", cuerpo });
    zona.innerHTML = datos.resultados.map(tarjeta).join("");
    zona.querySelectorAll("[data-alternar]").forEach((b) => b.addEventListener("click", () => alternarContenido(b)));
    zona.querySelectorAll("[data-mapa]").forEach((b) =>
      b.addEventListener("click", () => irA("agrupamiento", { indice: Number(b.dataset.mapa) })));
    zona.querySelectorAll("[data-grafo]").forEach((b) =>
      b.addEventListener("click", () => irA("grafo", { indice: Number(b.dataset.grafo) })));
  } catch (error) {
    mostrarError(zona, error);
  }
}

function tarjeta(r) {
  const esDistancia = r.distancia !== null && r.distancia !== undefined;
  const valor = esDistancia ? r.distancia.toFixed(3) : `${(r.similitud * 100).toFixed(1)} %`;
  const detalle = esDistancia ? "distancia" : `similitud ${r.similitud.toFixed(3)}`;
  const barra = Math.max(0, Math.min(1, r.similitud)) * 100;
  const resumen = r.descripcion || recortar(r.contenido, 260);
  const titulo = r.url
    ? `<a href="${escapar(r.url)}" target="_blank" rel="noopener">${escapar(r.titulo)}</a>`
    : escapar(r.titulo);
  return `
    <article class="tarjeta">
      <div class="tarjeta-cabecera">
        <div>
          <h3><span class="posicion">${r.posicion}.</span>${titulo}</h3>
          <div class="meta">${etiquetaCategoria(r.categoria)}<span>${escapar(r.fuente)}</span>
            <span>${formatearFecha(r.fecha)}</span></div>
        </div>
        <div class="similitud" title="${esDistancia ? "Menor distancia = más similar" : "Mayor = más similar"}">
          <span class="valor">${valor}</span><span class="detalle-valor">${detalle}</span>
          <div class="barra"><span style="width:${barra}%"></span></div>
        </div>
      </div>
      <p>${escapar(resumen)}</p>
      <div class="contenido-completo" hidden>${escapar(r.contenido)}</div>
      <div class="acciones">
        <button class="enlace" data-alternar>Ver contenido completo</button>
        <button class="enlace" data-mapa="${r.indice}">Ver en el mapa</button>
        <button class="enlace" data-grafo="${r.indice}">Explorar en el grafo</button>
      </div>
    </article>`;
}

function alternarContenido(boton) {
  const caja = boton.closest(".tarjeta").querySelector(".contenido-completo");
  caja.hidden = !caja.hidden;
  boton.textContent = caja.hidden ? "Ver contenido completo" : "Ocultar contenido";
}
