// Piezas compartidas por las tres pantallas.

export const pesos = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", maximumFractionDigits: 0 });
export const numero = new Intl.NumberFormat("es-AR");
export const puntaje = new Intl.NumberFormat("es-AR", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
export const dolares = new Intl.NumberFormat("es-AR", { style: "currency", currency: "USD", minimumFractionDigits: 5, maximumFractionDigits: 5 });

/** Crea un elemento con atributos e hijos. Los textos se insertan como texto, nunca como HTML. */
export function el(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (clave === "class") nodo.className = valor;
    else if (clave.startsWith("on")) nodo.addEventListener(clave.slice(2), valor);
    else nodo.setAttribute(clave, valor === true ? "" : valor);
  }
  for (const hijo of hijos.flat()) {
    if (hijo === null || hijo === undefined || hijo === false) continue;
    nodo.append(hijo instanceof Node ? hijo : String(hijo));
  }
  return nodo;
}

/** Pide JSON. Devuelve { ok, estado, datos }; nunca lanza por un error HTTP. */
export async function pedir(url, opciones = {}) {
  try {
    const respuesta = await fetch(url, {
      ...opciones,
      headers: { "Content-Type": "application/json", ...(opciones.headers || {}) },
    });
    const texto = await respuesta.text();
    let datos = null;
    try {
      datos = texto ? JSON.parse(texto) : null;
    } catch {
      // Una respuesta que no es JSON es un error del servidor, no una conexión caída.
      datos = { detail: `La aplicación respondió con un error ${respuesta.status} sin detalle. Revisa la consola del servidor.` };
    }
    return { ok: respuesta.ok, estado: respuesta.status, datos };
  } catch {
    return { ok: false, estado: 0, datos: { detail: SIN_CONEXION } };
  }
}

export const SIN_CONEXION = "No hay conexión con la aplicación. Revisa que el servidor siga en marcha y vuelve a intentarlo.";

export function detalle(datos, porDefecto = "La aplicación devolvió un error sin detalle. Revisa la consola del servidor.") {
  if (!datos) return porDefecto;
  if (typeof datos.detail === "string") return datos.detail;
  if (Array.isArray(datos.detail)) return datos.detail.map((d) => d.msg).join(". ");
  return porDefecto;
}

const POLITICAS = { garantia: "garantía", devoluciones: "devoluciones", envios: "envíos", "medios-de-pago": "medios de pago" };

/** "politica:envios" pasa a "Política de envíos"; "ficha:CC-HEL-001", a "Ficha de CC-HEL-001". */
export function nombreDeDocumento(documento) {
  const [tipo, clave] = documento.split(":");
  if (tipo === "politica") return `Política de ${POLITICAS[clave] || clave}`;
  if (tipo === "ficha") return `Ficha de ${clave}`;
  return documento;
}

/** Esqueleto de carga de tres líneas. */
export function esqueleto() {
  return el("div", { class: "esqueleto", "aria-hidden": "true" }, el("span"), el("span"), el("span"));
}

function enLinea(texto, destino) {
  // **negrita** y `código`; el resto como texto.
  const partes = texto.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  for (const parte of partes) {
    if (!parte) continue;
    if (parte.startsWith("**") && parte.endsWith("**")) destino.append(el("strong", {}, parte.slice(2, -2)));
    else if (parte.startsWith("`") && parte.endsWith("`")) destino.append(el("code", {}, parte.slice(1, -1)));
    else destino.append(parte);
  }
}

/** Markdown mínimo y seguro para las respuestas del asistente: párrafos, listas de dos niveles,
 * negrita y código. Nunca interpreta HTML. */
export function markdown(texto) {
  const raiz = document.createDocumentFragment();
  let parrafo = null;
  const listas = []; // pila de { nivel, nodo }
  const cerrarListas = () => { listas.length = 0; };
  for (const linea of texto.split("\n")) {
    const item = linea.match(/^(\s*)(\d+\.|[-*•])\s+(.*)$/);
    if (item) {
      parrafo = null;
      const nivel = item[1].length >= 2 && listas.length ? 1 : 0;
      const ordenada = /\d/.test(item[2]);
      while (listas.length > nivel + 1) listas.pop();
      if (listas.length === nivel) {
        // Una línea en blanco cierra la lista: si el modelo las separa, la siguiente sigue
        // desde su número en lugar de volver a empezar en 1.
        const inicio = ordenada ? parseInt(item[2], 10) : 1;
        const lista = el(ordenada ? "ol" : "ul", inicio > 1 ? { start: String(inicio) } : {});
        if (nivel === 0) raiz.append(lista);
        else {
          const padre = listas[0].nodo.lastElementChild || listas[0].nodo;
          padre.append(lista);
        }
        listas.push({ nivel, nodo: lista });
      }
      const li = el("li");
      enLinea(item[3], li);
      listas[nivel].nodo.append(li);
      continue;
    }
    if (!linea.trim()) { parrafo = null; cerrarListas(); continue; }
    cerrarListas();
    const titulo = linea.match(/^#{1,6}\s+(.*)$/);
    if (titulo) { const p = el("p", {}, el("strong", {}, titulo[1])); raiz.append(p); parrafo = null; continue; }
    if (!parrafo) { parrafo = el("p"); raiz.append(parrafo); } else parrafo.append(el("br"));
    enLinea(linea, parrafo);
  }
  return raiz;
}
