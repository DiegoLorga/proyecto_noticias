// Punto de entrada: pestañas, estado de la API y navegación entre secciones.
import { llamar } from "./api.js";
import * as busqueda from "./busqueda.js";
import * as agrupamiento from "./agrupamiento.js";
import * as grafo from "./grafo.js";
import * as vocabulario from "./vocabulario.js";

const SECCIONES = { busqueda, agrupamiento, grafo, vocabulario };
const iniciadas = new Set();

function mostrarSeccion(nombre) {
  document.querySelectorAll(".pestanas button").forEach((b) => b.classList.toggle("activa", b.dataset.seccion === nombre));
  document.querySelectorAll(".seccion").forEach((s) => s.classList.toggle("activa", s.id === nombre));
  if (!iniciadas.has(nombre)) {          // cada sección se prepara la primera vez que se abre
    iniciadas.add(nombre);
    SECCIONES[nombre].iniciar();
  } else {
    SECCIONES[nombre].alMostrar?.();     // p. ej., redimensionar gráficas que estaban ocultas
  }
  history.replaceState(null, "", `#${nombre}`);
}

document.querySelectorAll(".pestanas button").forEach((boton) =>
  boton.addEventListener("click", () => mostrarSeccion(boton.dataset.seccion)));

// Otras secciones piden cambiar de pestaña con irA(seccion, {...})
document.addEventListener("ir-a", async (evento) => {
  const { seccion, ...detalle } = evento.detail;
  mostrarSeccion(seccion);
  await SECCIONES[seccion].recibir?.(detalle);
});

// Estado de la API (cabecera)
async function revisarEstado() {
  const caja = document.getElementById("estado-api");
  try {
    const s = await llamar("/salud");
    const dispositivo = s.dispositivo === "cuda" ? `GPU (${s.gpu})` : "CPU";
    caja.className = "estado ok";
    caja.innerHTML = `<span class="punto"></span>API conectada · ${s.noticias.toLocaleString("es-MX")} noticias<br>
      ${s.dimension_embeddings} dimensiones · embeddings en ${dispositivo}`;
  } catch (error) {
    caja.className = "estado error";
    caja.innerHTML = `<span class="punto"></span>${error.message}`;
    setTimeout(revisarEstado, 5000);
  }
}

document.getElementById("enlace-docs").href = `${location.protocol}//${location.hostname}:8000/docs`;
revisarEstado();
const inicial = location.hash.slice(1);
mostrarSeccion(SECCIONES[inicial] ? inicial : "busqueda");
