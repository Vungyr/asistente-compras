// Buscador del catálogo. La vista y los filtros viven en la URL.
import { detalle, el, esqueleto, nombreDeDocumento, numero, pedir, pesos, puntaje } from "/estaticos/comun.js";

const formularios = {
  productos: document.getElementById("form-productos"),
  documentos: document.getElementById("form-documentos"),
};
const enlaces = {
  productos: document.getElementById("vista-productos"),
  documentos: document.getElementById("vista-documentos"),
};
const resultados = document.getElementById("resultados");
const ayudaPregunta = document.getElementById("ayuda-pregunta");

function vistaActual() {
  return new URLSearchParams(location.search).get("vista") === "documentos" ? "documentos" : "productos";
}

function parametros(form) {
  const p = new URLSearchParams();
  for (const [clave, valor] of new FormData(form)) {
    const v = String(valor).trim();
    if (!v) continue;
    if (clave === "etiquetas") v.split(",").map((e) => e.trim()).filter(Boolean).forEach((e) => p.append(clave, e));
    else p.append(clave, v);
  }
  return p;
}

function rellenar(form, params) {
  for (const campo of form.elements) {
    if (!campo.name) continue;
    const valores = params.getAll(campo.name);
    if (!valores.length) continue;
    campo.value = campo.name === "etiquetas" ? valores.join(", ") : valores[0];
  }
}

function hayBusqueda(vista, params) {
  // Un orden por precio solo ya es una búsqueda: el más barato de todo el catálogo.
  const claves = [...params.keys()].filter((k) => !["vista", "configuracion", "politicas"].includes(k)
    && !(k === "orden" && params.get(k) === "relevancia"));
  return vista === "documentos" ? params.has("texto") : claves.length > 0;
}

function mostrarVista(vista) {
  for (const [nombre, form] of Object.entries(formularios)) form.hidden = nombre !== vista;
  for (const [nombre, enlace] of Object.entries(enlaces)) {
    if (nombre === vista) enlace.setAttribute("aria-current", "true");
    else enlace.removeAttribute("aria-current");
  }
}

function vacio() {
  const vista = vistaActual();
  resultados.replaceChildren(el("div", { class: "vacio" },
    el("h2", {}, vista === "documentos" ? "Pregunta algo de una ficha o una política" : "Busca como lo pediría un cliente"),
    el("p", { class: "nota" }, vista === "documentos"
      ? "Por ejemplo, si la cesta de una freidora va al lavavajillas, o cuánto tarda un envío."
      : "Texto libre, filtros o las dos cosas. Si nada cumple todas las condiciones, el buscador dice cuál sobra.")));
}

function posiciones(p) {
  const partes = Object.entries(p).map(([lista, pos]) => `${lista} ${pos}`);
  return partes.length ? partes.join(", ") : "solo filtros";
}

function tabla(cabezas, filas) {
  return el("div", { class: "tabla-envoltura" }, el("table", {},
    el("thead", {}, el("tr", {}, cabezas.map(([texto, clase]) => el("th", { class: clase, scope: "col" }, texto)))),
    el("tbody", {}, filas)));
}

function errorDeBusqueda(datos, estado) {
  resultados.replaceChildren(el("div", { class: "vacio" },
    el("h2", {}, estado === 422 ? "Hay una condición que no se entiende" : "No se pudo buscar"),
    el("p", { class: "error", role: "alert" }, detalle(datos)),
    el("p", { class: "nota" }, estado === 422 ? "Corrige el filtro y vuelve a buscar." : "Revisa que la aplicación y la base estén en pie y vuelve a intentar.")));
}

async function buscarProductos(params) {
  resultados.replaceChildren(esqueleto());
  resultados.setAttribute("aria-busy", "true");
  const { ok, estado, datos } = await pedir(`/api/productos?${params}`);
  resultados.removeAttribute("aria-busy");
  if (!ok) return errorDeBusqueda(datos, estado);
  const contenido = [
    el("h2", {}, datos.productos.length ? `${datos.productos.length} productos` : "Ningún producto cumple todo"),
    el("p", { class: "nota cifra" }, `En ${numero.format(datos.milisegundos)} ms. Condiciones aplicadas: ${datos.condiciones_aplicadas.join("; ") || "ninguna"}. Orden: ${datos.orden}.`),
  ];
  if (datos.productos.length) {
    contenido.push(tabla(
      [["Producto"], ["Precio", "num"], ["Stock", "num"], ["Posición en cada lista"], ["Puntaje", "num"]],
      datos.productos.map((p) => el("tr", {},
        el("td", {}, el("div", {}, p.nombre), el("div", { class: "nota" }, p.sku)),
        el("td", { class: "num" }, pesos.format(p.precio)),
        el("td", { class: "num" }, p.stock ? numero.format(p.stock) : "sin stock"),
        el("td", {}, posiciones(p.posiciones)),
        el("td", { class: "num" }, Object.keys(p.posiciones).length ? puntaje.format(p.puntaje) : "sin texto")))));
  }
  if (datos.diagnostico.length) {
    contenido.push(el("h2", {}, "Qué pasa si se quita una condición"));
    contenido.push(tabla(
      [["Condición"], ["Resultados sin ella", "num"], ["Más cercano"], ["En qué no cumple"]],
      datos.diagnostico.map((d) => el("tr", {},
        el("td", {}, d.condicion),
        el("td", { class: "num" }, numero.format(d.resultados_sin_ella)),
        el("td", {}, d.mas_cercano ? `${d.mas_cercano.nombre}, ${pesos.format(d.mas_cercano.precio)}` : "ninguno"),
        el("td", {}, d.incumplimientos.join("; ") || "cumple el resto")))));
  }
  resultados.replaceChildren(...contenido);
}

async function buscarDocumentos(params) {
  resultados.replaceChildren(esqueleto());
  resultados.setAttribute("aria-busy", "true");
  const { ok, estado, datos } = await pedir(`/api/documentos?${params}`);
  resultados.removeAttribute("aria-busy");
  if (!ok) return errorDeBusqueda(datos, estado);
  const contenido = [
    el("h2", {}, datos.fragmentos.length ? `${datos.fragmentos.length} fragmentos` : "Ningún fragmento responde"),
    el("p", { class: "nota cifra" }, `En ${numero.format(datos.milisegundos)} ms, ${numero.format(datos.milisegundos_reordenador)} ms del reordenador (${datos.reordenador || "sin reordenador"}).`),
  ];
  if (datos.fragmentos.length) {
    contenido.push(tabla(
      [["Documento"], ["Sección"], ["Posición en cada lista"], ["Puntaje", "num"], ["Reordenador", "num"]],
      datos.fragmentos.map((f) => el("tr", {},
        el("td", {}, nombreDeDocumento(f.documento), el("details", {}, el("summary", {}, "Ver el texto"), el("p", {}, f.texto))),
        el("td", {}, f.seccion),
        el("td", {}, posiciones(f.posiciones)),
        el("td", { class: "num" }, puntaje.format(f.puntaje)),
        el("td", { class: "num" }, f.puntaje_reordenador === null ? "sin reordenar" : puntaje.format(f.puntaje_reordenador))))));
  } else {
    contenido.push(el("p", { class: "nota" }, "El asistente respondería que el dato no figura en las fichas ni en las políticas."));
  }
  resultados.replaceChildren(...contenido);
}

function ejecutar() {
  const vista = vistaActual();
  const params = new URLSearchParams(location.search);
  mostrarVista(vista);
  rellenar(formularios[vista], params);
  if (!hayBusqueda(vista, params)) return vacio();
  params.delete("vista");
  return vista === "documentos" ? buscarDocumentos(params) : buscarProductos(params);
}

for (const [vista, form] of Object.entries(formularios)) {
  form.addEventListener("submit", (evento) => {
    evento.preventDefault();
    if (vista === "documentos") {
      const pregunta = form.elements.texto;
      const falta = !pregunta.value.trim();
      pregunta.setAttribute("aria-invalid", falta ? "true" : "false");
      ayudaPregunta.classList.toggle("ayuda--error", falta);
      ayudaPregunta.textContent = falta ? "Escribe la pregunta para buscar en las fichas y las políticas." : "";
      if (falta) { pregunta.focus(); return; }
    }
    const params = parametros(form);
    params.set("vista", vista);
    history.pushState(null, "", `/buscar?${params}`);
    ejecutar();
  });
}
for (const [vista, enlace] of Object.entries(enlaces)) {
  enlace.addEventListener("click", (evento) => {
    evento.preventDefault();
    history.pushState(null, "", `/buscar?vista=${vista}`);
    ejecutar();
  });
}
window.addEventListener("popstate", ejecutar);
ejecutar();
