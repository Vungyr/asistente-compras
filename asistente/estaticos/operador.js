// Panel del operador: pedidos para despachar y entregar, y solicitudes de devolución con
// aprobación y rechazo con motivo.
import { detalle, el, esqueleto, numero, pedir, pesos } from "/estaticos/comun.js";

const destino = document.getElementById("solicitudes");
const destinoPedidos = document.getElementById("pedidos");
const botonActualizar = document.getElementById("actualizar");
const CADA_MS = 10000;
let rechazoAbierto = null; // id de la solicitud con el formulario de rechazo abierto

function estadoLegible(estado) {
  return { pendiente: "Pendiente", aprobada: "Aprobada", rechazada: "Rechazada", entregado: "Entregado", en_camino: "En camino", preparando: "En preparación" }[estado] || estado;
}

async function cargar({ conEsqueleto = false } = {}) {
  botonActualizar.setAttribute("aria-busy", "true");
  await Promise.all([cargarPedidos({ conEsqueleto }), cargarSolicitudes({ conEsqueleto })]);
  botonActualizar.removeAttribute("aria-busy");
}

// --- Pedidos ---------------------------------------------------------------------------

const AVANCE = { preparando: "Marcar en camino", en_camino: "Marcar entregado" };
const fecha = new Intl.DateTimeFormat("es-AR", { day: "numeric", month: "numeric", year: "numeric", timeZone: "UTC" });

async function cargarPedidos({ conEsqueleto = false } = {}) {
  if (destinoPedidos.querySelector("[aria-busy='true']")) return; // un cambio en curso
  if (conEsqueleto) destinoPedidos.replaceChildren(esqueleto());
  destinoPedidos.setAttribute("aria-busy", "true");
  const { ok, datos } = await pedir("/operador/pedidos");
  destinoPedidos.removeAttribute("aria-busy");
  if (!ok) {
    destinoPedidos.replaceChildren(el("div", { class: "vacio" },
      el("h3", {}, "No se pudieron leer los pedidos"),
      el("p", { class: "error", role: "alert" }, detalle(datos)),
      el("p", { class: "nota" }, "Revisa que la aplicación y la base estén en pie; la lista vuelve a intentar sola.")));
    return;
  }
  if (!datos.length) {
    destinoPedidos.replaceChildren(el("div", { class: "vacio" },
      el("h3", {}, "No hay pedidos para despachar"),
      el("p", { class: "nota" }, "Aparecen aquí cuando un cliente finaliza una compra desde el carrito del chat.")));
    return;
  }
  destinoPedidos.replaceChildren(el("div", { class: "tabla-envoltura" }, el("table", {},
    el("thead", {}, el("tr", {},
      ["Pedido", "Cliente", "Productos"].map((t) => el("th", { scope: "col" }, t)),
      el("th", { scope: "col", class: "num" }, "Total"),
      el("th", { scope: "col" }, "Estado"))),
    el("tbody", {}, datos.map(filaDePedido)))));
}

function filaDePedido(p) {
  const mensaje = el("p", { class: "ayuda", role: "status" });
  const boton = el("button", { class: "btn btn--quieto", type: "button" }, AVANCE[p.estado]);
  boton.addEventListener("click", () => avanzar(p, boton, mensaje));
  return el("tr", {},
    el("td", {}, el("div", {}, p.numero), el("div", { class: "nota" }, `Comprado el ${fecha.format(new Date(p.fecha_compra))}`)),
    el("td", {}, p.cliente),
    el("td", {}, el("ul", { class: "productos" }, p.productos.map((x) => el("li", {}, `${x.cantidad} × ${x.producto}`)))),
    el("td", { class: "num" }, pesos.format(p.total)),
    el("td", {}, el("div", {}, estadoLegible(p.estado)), el("div", { class: "acciones" }, boton), mensaje));
}

async function avanzar(p, boton, mensaje) {
  boton.disabled = true;
  boton.setAttribute("aria-busy", "true");
  const { ok, datos } = await pedir(`/operador/pedidos/${encodeURIComponent(p.numero)}`, { method: "POST", body: JSON.stringify({ desde: p.estado }) });
  boton.removeAttribute("aria-busy");
  if (!ok) {
    boton.disabled = false;
    mensaje.classList.add("ayuda--error");
    mensaje.textContent = detalle(datos);
    return;
  }
  cargarPedidos();
}

// --- Solicitudes de devolución ---------------------------------------------------------

async function cargarSolicitudes({ conEsqueleto = false } = {}) {
  if (rechazoAbierto !== null) return; // no pisar un motivo a medio escribir
  if (conEsqueleto) destino.replaceChildren(esqueleto());
  destino.setAttribute("aria-busy", "true");
  const { ok, datos } = await pedir("/operador/solicitudes");
  destino.removeAttribute("aria-busy");
  if (!ok) {
    destino.replaceChildren(el("div", { class: "vacio" },
      el("h3", {}, "No se pudieron leer las solicitudes"),
      el("p", { class: "error", role: "alert" }, detalle(datos)),
      el("p", { class: "nota" }, "Revisa que la aplicación y la base estén en pie; la lista vuelve a intentar sola.")));
    return;
  }
  if (!datos.length) {
    destino.replaceChildren(el("div", { class: "vacio" },
      el("h3", {}, "No hay solicitudes de devolución"),
      el("p", { class: "nota" }, "Aparecen aquí cuando un cliente confirma una devolución en el chat. Para probarlo, entra al chat como Lucía y pide devolver la cafetera.")));
    return;
  }
  destino.replaceChildren(el("div", { class: "tabla-envoltura" }, el("table", {},
    el("thead", {}, el("tr", {},
      ["Cliente", "Pedido", "Producto"].map((t) => el("th", { scope: "col" }, t)),
      el("th", { scope: "col", class: "num" }, "Días desde la entrega"),
      el("th", { scope: "col" }, "Plazo"),
      el("th", { scope: "col", class: "num" }, "Monto"),
      el("th", { scope: "col" }, "Estado"))),
    el("tbody", {}, datos.map(fila)))));
}

function fila(s) {
  const estado = el("td", {});
  if (s.estado === "pendiente") estado.append(el("div", {}, "Pendiente"), acciones(s));
  else {
    estado.append(el("div", {}, estadoLegible(s.estado)));
    if (s.motivo_rechazo) estado.append(el("div", { class: "nota" }, `Motivo: ${s.motivo_rechazo}`));
  }
  return el("tr", {},
    el("td", {}, s.cliente),
    el("td", {}, el("div", {}, s.numero_pedido), el("div", { class: "nota" }, estadoLegible(s.estado_pedido))),
    el("td", {}, el("div", {}, s.producto), el("div", { class: "nota" }, s.sku)),
    el("td", { class: "num" }, s.dias_desde_entrega === null ? "sin entregar" : numero.format(s.dias_desde_entrega)),
    el("td", {}, s.dentro_del_plazo ? "Dentro del plazo" : "Fuera del plazo"),
    el("td", { class: "num" }, pesos.format(s.monto)),
    estado);
}

function acciones(s) {
  const contenedor = el("div", { class: "acciones" });
  const mensaje = el("p", { class: "ayuda", role: "status" });
  const aprobar = el("button", { class: "btn btn--quieto", type: "button" }, "Aprobar");
  const rechazar = el("button", { class: "btn btn--quieto", type: "button" }, "Rechazar");
  aprobar.addEventListener("click", () => resolver(s.id, { decision: "aprobada" }, [aprobar, rechazar], mensaje));
  rechazar.addEventListener("click", () => {
    rechazoAbierto = s.id;
    const motivo = el("input", { class: "entrada", name: "motivo", "aria-label": `Motivo del rechazo de ${s.producto}`, placeholder: "Por qué se rechaza", maxlength: "500", autocomplete: "off", "aria-describedby": `ayuda-${s.id}` });
    const confirmar = el("button", { class: "btn btn--quieto", type: "submit" }, "Confirmar rechazo");
    const cancelar = el("button", { class: "btn btn--quieto", type: "button" }, "Cancelar");
    mensaje.id = `ayuda-${s.id}`;
    const form = el("form", { class: "rechazo", novalidate: true }, motivo, confirmar, cancelar);
    cancelar.addEventListener("click", () => { rechazoAbierto = null; form.remove(); mensaje.textContent = ""; rechazar.disabled = false; aprobar.disabled = false; rechazar.focus(); });
    form.addEventListener("submit", (evento) => {
      evento.preventDefault();
      if (!motivo.value.trim()) {
        motivo.setAttribute("aria-invalid", "true");
        mensaje.classList.add("ayuda--error");
        mensaje.textContent = "Para rechazar hace falta un motivo; el cliente lo va a ver en el aviso.";
        motivo.focus();
        return;
      }
      resolver(s.id, { decision: "rechazada", motivo: motivo.value.trim() }, [confirmar, cancelar, aprobar], mensaje);
    });
    rechazar.disabled = true;
    aprobar.disabled = true;
    contenedor.after(form);
    motivo.focus();
  });
  contenedor.append(aprobar, rechazar);
  return el("div", {}, contenedor, mensaje);
}

async function resolver(id, cuerpo, botones, mensaje) {
  botones.forEach((b) => { b.disabled = true; });
  botones[0].setAttribute("aria-busy", "true");
  const { ok, datos } = await pedir(`/operador/solicitudes/${id}`, { method: "POST", body: JSON.stringify(cuerpo) });
  botones[0].removeAttribute("aria-busy");
  if (!ok) {
    botones.forEach((b) => { b.disabled = false; });
    mensaje.classList.add("ayuda--error");
    mensaje.textContent = detalle(datos);
    return;
  }
  rechazoAbierto = null;
  cargarSolicitudes();
}

botonActualizar.addEventListener("click", () => { rechazoAbierto = null; cargar(); });
cargar({ conEsqueleto: true });
setInterval(() => { if (!document.hidden) cargar(); }, CADA_MS);
