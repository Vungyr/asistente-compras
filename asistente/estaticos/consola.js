// Consola del asistente: ingreso con un cliente de prueba, chat por eventos, carrito,
// registro de pasos y avisos de la tienda.
import { SIN_CONEXION, dolares, el, esqueleto, markdown, nombreDeDocumento, numero, pedir, detalle, puntaje } from "/estaticos/comun.js";

const principal = document.getElementById("principal");
const barraSesion = document.getElementById("sesion");
const nombreSesion = document.getElementById("sesion-nombre");
const AVISOS_CADA_MS = 10000;
const HERRAMIENTAS = {
  buscar_productos: "Buscar productos",
  consultar_documentos: "Consultar fichas y políticas",
  confirmar_devolucion: "Confirmar devolución",
  pasar_a_postventa: "Pasar a postventa",
  pasar_a_ventas: "Pasar a ventas",
};

let temporizadorAvisos = null;
let alVolver = null;
let turnos = 0;

// --- Ingreso ----------------------------------------------------------------------------

// `aviso` explica por qué se volvió al ingreso, por ejemplo una sesión vencida.
async function mostrarIngreso(aviso = "") {
  detenerAvisos();
  barraSesion.hidden = true;
  const { ok, datos } = await pedir("/clientes-de-prueba");
  const lista = el("ul", { class: "clientes" });
  const ayuda = el("p", { class: "ayuda", role: "status" });
  if (!ok) {
    ayuda.classList.add("ayuda--error");
    ayuda.textContent = `No se pudieron cargar los clientes de prueba. ${detalle(datos)}`;
  } else if (aviso) {
    ayuda.classList.add("ayuda--error");
    ayuda.textContent = aviso;
  }
  for (const cliente of ok ? datos : []) {
    const boton = el(
      "button",
      { class: "btn btn--quieto", type: "button", "aria-label": `Entrar como ${cliente.nombre}`, onclick: () => entrar(cliente, boton, ayuda) },
      "Entrar",
    );
    lista.append(el("li", { class: "cliente" },
      el("div", {}, el("strong", {}, cliente.nombre), el("span", {}, cliente.descripcion)), boton));
  }
  principal.replaceChildren(
    el("div", { class: "ingreso" },
      el("section", { class: "ingreso__contexto", "aria-labelledby": "titulo-ingreso" },
        el("h1", { id: "titulo-ingreso" }, "Un asistente de compras con RAG"),
        el("p", { class: "lead" }, "Casa Corriente es una tienda ficticia de electrodomésticos. El asistente responde con el catálogo, las fichas técnicas y las políticas que recupera en cada mensaje, y deja cada devolución a la aprobación de una persona."),
        el("h2", {}, "Las dos pantallas"),
        el("dl", { class: "pantallas" },
          el("div", {}, el("dt", {}, "Chat del cliente"), el("dd", {}, "Lo que ve el cliente: el chat y su carrito. Al costado, solo para la demostración, lo que hizo el asistente en cada respuesta: qué productos y qué fragmentos de las fichas y las políticas encontró la búsqueda, en qué posición de cada lista y con qué puntaje, qué herramientas usó, cuánto tardó y cuánto costó.")),
          el("div", {}, el("dt", {}, el("a", { href: "/operador" }, "Panel del operador")), el("dd", {}, "Lo que ve la tienda: aprueba o rechaza las devoluciones que el cliente confirmó."))),
        el("h2", {}, "Recorrido sugerido"),
        el("ol", { class: "recorrido" },
          el("li", {}, "Entra como Lucía y escribe que quieres devolver la cafetera; confirma cuando te muestre el monto."),
          el("li", {}, "En el panel del operador, aprueba la solicitud."),
          el("li", {}, "Vuelve al chat: llega el aviso de la aprobación."))),
      el("section", { class: "ingreso__clientes", "aria-labelledby": "titulo-clientes" },
        el("h2", { id: "titulo-clientes" }, "Elige un cliente de prueba"),
        el("p", { class: "nota" }, "Cada uno tiene pedidos distintos. Todos usan la clave de prueba casa-corriente."),
        lista,
        ayuda)),
  );
}

async function entrar(cliente, boton, ayuda) {
  boton.setAttribute("aria-busy", "true");
  boton.disabled = true;
  const { ok, datos } = await pedir("/sesion", {
    method: "POST",
    body: JSON.stringify({ usuario: cliente.usuario, clave: "casa-corriente" }),
  });
  boton.removeAttribute("aria-busy");
  boton.disabled = false;
  if (!ok) {
    ayuda.classList.add("ayuda--error");
    ayuda.textContent = `No se pudo entrar como ${cliente.nombre}. ${detalle(datos)}`;
    return;
  }
  mostrarConsola({ ...datos, usuario: cliente.usuario, sugerencias: cliente.sugerencias });
}

document.getElementById("salir").addEventListener("click", async () => {
  await pedir("/sesion", { method: "DELETE" });
  mostrarIngreso();
});

// --- Consola ----------------------------------------------------------------------------

function mostrarConsola(sesion) {
  turnos = 0;
  barraSesion.hidden = false;
  nombreSesion.textContent = `Sesión de ${sesion.nombre}`;

  const conversacion = el("div", { class: "conversacion", id: "conversacion", role: "log", "aria-live": "polite", "aria-label": "Conversación" });
  const texto = el("textarea", {
    class: "entrada", id: "texto", name: "texto", rows: "1", maxlength: "2000",
    "aria-label": "Mensaje para el asistente", placeholder: "Escribe lo que buscas",
    "aria-describedby": "ayuda-redactor",
  });
  const enviar = el("button", { class: "btn", type: "submit" }, "Enviar");
  const ayuda = el("p", { class: "ayuda", id: "ayuda-redactor" }, "Enter envía; Mayús y Enter agrega una línea.");
  const redactor = el("form", { class: "redactor", "aria-label": "Escribir al asistente" }, texto, enviar, ayuda);

  const carrito = el("section", { class: "pozo carrito", "aria-labelledby": "titulo-carrito" },
    el("h2", { id: "titulo-carrito" }, "Carrito"), esqueleto());
  const registro = el("div", { class: "registro", id: "registro" },
    el("p", { class: "nota" }, "Cada respuesta deja aquí qué productos y qué fragmentos encontró la búsqueda, en qué posición de cada lista y con qué puntaje, qué herramientas usó el asistente, cuánto tardó y cuánto costó."));
  const lateral = el("aside", { class: "lateral", "aria-label": "Carrito y detrás de la respuesta" },
    carrito,
    el("section", { class: "registro-seccion", "aria-labelledby": "titulo-registro" },
      el("div", {}, el("h2", { id: "titulo-registro" }, "Detrás de la respuesta"),
        el("p", { class: "nota" }, "Un cliente real no ve este panel.")),
      registro));

  principal.replaceChildren(el("div", { class: "consola" }, el("section", { class: "chat", "aria-label": "Chat" }, conversacion, redactor), lateral));

  if (!sesion.chat_habilitado) {
    conversacion.append(chatApagado());
    texto.disabled = true;
    enviar.disabled = true;
    ayuda.textContent = "El chat está apagado porque falta la credencial del modelo en el archivo .env.";
  } else {
    conversacion.append(bienvenida(sesion, (sugerencia) => { texto.value = sugerencia; redactor.requestSubmit(); }));
  }

  texto.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" && !evento.shiftKey && !evento.isComposing) {
      evento.preventDefault();
      redactor.requestSubmit();
    }
  });
  redactor.addEventListener("submit", (evento) => {
    evento.preventDefault();
    const mensaje = texto.value.trim();
    if (!mensaje || enviar.disabled) return;
    texto.value = "";
    enviarMensaje(mensaje, { conversacion, registro, carrito, enviar, texto, ayuda });
  });

  actualizarCarrito(carrito);
  if (sesion.chat_habilitado) recuperarConversacion(conversacion);
  iniciarAvisos(conversacion);
  if (sesion.chat_habilitado) texto.focus();
}

function bienvenida(sesion, usar) {
  return el("div", { class: "vacio", id: "bienvenida" },
    el("h1", {}, `Hola, ${sesion.nombre}`),
    el("p", {}, "Pide productos con tus condiciones, pregunta por una ficha o por tus pedidos."),
    el("div", { class: "sugerencias" },
      (sesion.sugerencias || []).map((s) => el("button", { class: "btn btn--quieto", type: "button", onclick: () => usar(s) }, s))));
}

function chatApagado() {
  return el("div", { class: "vacio" },
    el("h1", {}, "El chat está apagado"),
    el("p", {}, "Falta la credencial del modelo. Agrega ANTHROPIC_API_KEY en el archivo .env y vuelve a levantar la aplicación."),
    el("p", {}, "El carrito y el panel del operador funcionan sin ella. La evaluación de la búsqueda también: los pasos están en el README."));
}

function bajarAlFinal(conversacion) {
  conversacion.scrollTop = conversacion.scrollHeight;
}

async function enviarMensaje(mensaje, ui) {
  const { conversacion, registro, carrito, enviar, texto, ayuda } = ui;
  document.getElementById("bienvenida")?.remove();
  conversacion.append(el("div", { class: "mensaje mensaje--cliente" }, mensaje));
  const respuesta = el("div", { class: "mensaje mensaje--esperando" }, "Escribiendo…");
  conversacion.append(respuesta);
  bajarAlFinal(conversacion);

  enviar.disabled = true;
  enviar.setAttribute("aria-busy", "true");
  conversacion.setAttribute("aria-busy", "true");
  ayuda.classList.remove("ayuda--error");
  ayuda.textContent = "El asistente está respondiendo.";

  const turno = { numero: ++turnos, hora: new Date(), pasos: [], uso: null, tarjeta: false };
  let textoRespuesta = "";
  let huboError = false;
  let terminado = false;

  try {
    const r = await fetch("/mensajes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ texto: mensaje }),
    });
    if (!r.ok) {
      const datos = await r.json().catch(() => null);
      if (r.status === 401) { terminado = true; mostrarIngreso(detalle(datos)); return; }
      throw new Error(detalle(datos));
    }
    const lector = r.body.getReader();
    const decodificador = new TextDecoder();
    let pendiente = "";
    for (;;) {
      const { value, done } = await lector.read();
      if (done) break;
      pendiente += decodificador.decode(value, { stream: true });
      let corte;
      while ((corte = pendiente.indexOf("\n\n")) >= 0) {
        const bloque = pendiente.slice(0, corte);
        pendiente = pendiente.slice(corte + 2);
        const nombre = bloque.match(/^event: (.*)$/m)?.[1];
        const datos = JSON.parse(bloque.match(/^data: (.*)$/m)?.[1] || "{}");
        if (nombre === "texto") {
          textoRespuesta += datos.texto;
          respuesta.classList.remove("mensaje--esperando");
          respuesta.replaceChildren(markdown(textoRespuesta));
          bajarAlFinal(conversacion);
        } else if (nombre === "paso") {
          if (datos.tipo === "tarjeta_omitida") turno.tarjeta = true;
          else turno.pasos.push(datos);
        } else if (nombre === "uso") {
          turno.uso = datos;
        } else if (nombre === "carrito") {
          pintarCarrito(carrito, datos);
        } else if (nombre === "fin") {
          terminado = true;
        } else if (nombre === "error") {
          huboError = true;
          respuesta.after(el("p", { class: "mensaje error", role: "alert" }, datos.texto));
        }
      }
    }
  } catch (error) {
    huboError = true;
    // fetch avisa una conexión cortada con un TypeError en inglés ("network error", "Failed to fetch").
    const motivo = error instanceof TypeError
      ? (textoRespuesta ? "La conexión con el servidor se cortó en medio de la respuesta. Revisa que siga en marcha y vuelve a enviar el mensaje." : SIN_CONEXION)
      : error.message || detalle(null);
    respuesta.after(el("p", { class: "mensaje error", role: "alert" }, motivo));
  } finally {
    if (!huboError && !terminado) {
      huboError = true;
      respuesta.after(el("p", { class: "mensaje error", role: "alert" }, "La respuesta se cortó antes de terminar. Vuelve a enviar el mensaje."));
    }
    if (!textoRespuesta) respuesta.remove();
    // Sin respuesta, el mensaje vuelve al cuadro de texto para reenviarlo con Enter.
    if (huboError && !textoRespuesta && !texto.value) texto.value = mensaje;
    enviar.disabled = false;
    enviar.removeAttribute("aria-busy");
    conversacion.removeAttribute("aria-busy");
    ayuda.textContent = !huboError ? "Enter envía; Mayús y Enter agrega una línea."
      : textoRespuesta ? "Puedes volver a escribir el mensaje y enviarlo."
      : "Tu mensaje quedó en el cuadro; Enter lo vuelve a enviar.";
    texto.focus();
    bajarAlFinal(conversacion);
  }
  if (turno.uso || turno.pasos.length) {
    registro.querySelector(":scope > p.nota")?.remove();
    registro.prepend(pintarTurno(turno));
  }
}

// La conversación vive en el servidor: al volver a la pantalla se vuelve a mostrar.
async function recuperarConversacion(conversacion) {
  const { ok, datos } = await pedir("/conversacion");
  if (!ok || !datos.length) return;
  document.getElementById("bienvenida")?.remove();
  for (const m of datos) {
    conversacion.append(m.rol === "cliente"
      ? el("div", { class: "mensaje mensaje--cliente" }, m.texto)
      : el("div", { class: "mensaje" }, markdown(m.texto)));
  }
  bajarAlFinal(conversacion);
}

// --- Registro de pasos -------------------------------------------------------------------

const LISTAS = { modelo: "código exacto", texto: "texto", vectores: "vectores", trigramas: "trigramas" };

// "texto 2, vectores 1": en qué posición quedó en cada lista antes de combinarlas.
function posiciones(p) {
  const partes = Object.entries(p || {}).map(([lista, pos]) => `${LISTAS[lista] || lista} ${pos}`);
  return partes.length ? `Posición: ${partes.join(", ")}.` : "Entró solo por los filtros, sin coincidir con el texto.";
}

function productosEncontrados(paso) {
  const consulta = [];
  if (paso.texto) consulta.push(`Texto: «${paso.texto}».`);
  consulta.push(`Condiciones: ${paso.condiciones?.length ? paso.condiciones.join("; ") : "ninguna"}.`);
  if (paso.orden) consulta.push(`Orden: ${paso.orden}.`);
  const partes = [el("p", { class: "nota" }, consulta.join(" "))];
  if (paso.productos.length) {
    partes.push(el("ol", { class: "encontrados" }, paso.productos.map((p) =>
      el("li", {}, el("div", {}, p.nombre),
        el("div", { class: "nota cifra" }, `${p.precio}. ${posiciones(p.posiciones)}`,
          Object.keys(p.posiciones || {}).length ? ` Puntaje ${puntaje.format(p.puntaje)}.` : "")))));
  } else {
    partes.push(el("p", {}, "Ningún producto cumple todas las condiciones."));
    for (const d of (paso.sin_resultados || []).filter((d) => d.resultados_sin_ella).slice(0, 2)) {
      partes.push(el("p", { class: "nota" }, `Sin «${d.condicion}» habría ${numero.format(d.resultados_sin_ella)}; el más cercano es ${d.mas_cercano}.`));
    }
  }
  return partes;
}

function fragmentosEncontrados(paso) {
  const alcance = paso.sku ? `En la ficha de ${paso.sku}.` : paso.solo_politicas ? "Solo en las políticas." : "En fichas y políticas.";
  const partes = [el("p", { class: "nota" }, `Pregunta: «${paso.pregunta}». ${alcance}`)];
  if (!paso.fragmentos.length) {
    partes.push(el("p", {}, "Ningún fragmento responde: el asistente dice que el dato no figura."));
    return partes;
  }
  partes.push(el("ol", { class: "encontrados" }, paso.fragmentos.map((f) =>
    el("li", {}, el("div", {}, `${nombreDeDocumento(f.documento)}, ${f.seccion}`),
      el("div", { class: "nota cifra" }, `${posiciones(f.posiciones)} Puntaje ${puntaje.format(f.puntaje)}`,
        f.reordenador === null || f.reordenador === undefined ? "." : `; reordenador ${puntaje.format(f.reordenador)}.`),
      el("details", {}, el("summary", {}, "Ver el texto"), el("p", {}, f.texto))))));
  return partes;
}

function describirHerramienta(paso) {
  const nombre = HERRAMIENTAS[paso.nombre] || paso.nombre.replaceAll("_", " ");
  const detalle = [];
  if (Array.isArray(paso.productos)) detalle.push(...productosEncontrados(paso));
  if (Array.isArray(paso.fragmentos)) detalle.push(...fragmentosEncontrados(paso));
  if (paso.motivo) detalle.push(el("p", { class: "nota" }, paso.motivo));
  if (paso.solicitud) {
    detalle.push(el("p", {}, `Solicitud ${paso.solicitud}, esperando a la tienda. `,
      el("a", { href: "/operador", target: "_blank", rel: "noopener" }, "Abrir el panel del operador en otra pestaña")));
  }
  return el("li", { class: "herramienta" }, el("p", { class: "herramienta__nombre" }, nombre), detalle);
}

function pintarTurno(turno) {
  const herramientas = turno.pasos.filter((p) => p.tipo === "herramienta");
  const asistentes = [...new Set(turno.pasos.filter((p) => p.tipo === "modelo").map((p) => p.asistente))];
  const uso = turno.uso;
  const hora = turno.hora.toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit" });
  const filas = [
    el("dt", {}, "Asistente"), el("dd", {}, asistentes.length ? asistentes.join(", luego ") : (uso?.asistente_activo || "sin datos")),
  ];
  if (!herramientas.length) filas.push(el("dt", {}, "Herramientas"), el("dd", {}, "ninguna"));
  if (turno.tarjeta) filas.push(el("dt", {}, "Tarjeta"), el("dd", {}, "Se ocultó un número de tarjeta antes de enviarlo."));
  const seccion = el("section", { class: "paso", "aria-label": `Mensaje ${turno.numero}` },
    el("div", { class: "paso__cabeza" }, el("h3", {}, `Mensaje ${turno.numero}`),
      el("time", { datetime: turno.hora.toISOString() }, hora)));
  const filasDeUso = [];
  if (uso) {
    const t = uso.tokens;
    filasDeUso.push(
      el("dt", {}, "Modelo"),
      el("dd", { class: "cifra" }, `${uso.llamadas_al_modelo} ${uso.llamadas_al_modelo === 1 ? "llamada" : "llamadas"}, ${numero.format(t.entrada)} tokens de entrada (${numero.format(t.lectura_de_cache)} de caché), ${numero.format(t.salida)} de salida`),
      el("dt", {}, "Costo"),
      el("dd", { class: "cifra" }, uso.costo_usd === null ? "modelo sin precio en la tabla" : `${dolares.format(uso.costo_usd)}; sin caché, ${dolares.format(uso.costo_usd_sin_cache)}`),
    );
  }
  seccion.append(el("dl", {}, filas));
  if (herramientas.length) {
    seccion.append(el("ol", { class: "herramientas", "aria-label": "Herramientas que usó" }, herramientas.map(describirHerramienta)));
  }
  if (filasDeUso.length) seccion.append(el("dl", {}, filasDeUso));
  if (uso) seccion.append(...barraDeTiempos(uso.milisegundos));
  return seccion;
}

function barraDeTiempos(ms) {
  const partes = [
    ["busqueda", "Búsqueda", ms.busqueda],
    ["reordenador", "Reordenamiento", ms.reordenador],
    ["modelo", "Modelo", ms.modelo],
  ];
  const total = partes.reduce((suma, [, , valor]) => suma + valor, 0) || 1;
  const etiqueta = partes.map(([, nombre, valor]) => `${nombre} ${numero.format(Math.round(valor))} ms`).join(", ");
  const barra = el("div", { class: "tiempos", role: "img", "aria-label": `Tiempo del mensaje: ${etiqueta}` },
    partes.filter(([, , valor]) => valor > 0).map(([clase, , valor]) => {
      const tramo = el("span", { class: `tiempos__${clase}` });
      tramo.style.flexGrow = String(valor / total);
      return tramo;
    }));
  const leyenda = el("dl", { class: "leyenda" }, partes.map(([clase, nombre, valor]) =>
    el("div", {}, el("dt", { class: `tiempos__${clase}` }, nombre), el("dd", {}, `${numero.format(Math.round(valor))} ms`))));
  return [barra, leyenda];
}

// --- Carrito ----------------------------------------------------------------------------

async function actualizarCarrito(carrito) {
  const { ok, estado, datos } = await pedir("/carrito");
  if (estado === 401) { mostrarIngreso(detalle(datos)); return; }
  if (!ok) {
    carrito.replaceChildren(el("h2", { id: "titulo-carrito" }, "Carrito"),
      el("p", { class: "error", role: "alert" }, `No se pudo leer el carrito. ${detalle(datos)}`),
      el("button", { class: "btn btn--quieto", type: "button", onclick: () => actualizarCarrito(carrito) }, "Reintentar"));
    return;
  }
  pintarCarrito(carrito, datos);
}

function pintarCarrito(carrito, datos) {
  const contenido = [el("h2", { id: "titulo-carrito" }, "Carrito")];
  if (!datos.lineas.length) {
    contenido.push(el("p", { class: "nota" }, "Vacío. Pide al asistente que agregue un producto."));
  } else {
    contenido.push(el("ul", {}, datos.lineas.map((l) =>
      el("li", {}, el("span", {}, `${l.cantidad} × ${l.producto}`), el("span", { class: "cifra" }, l.subtotal)))));
    for (const aviso of datos.avisos || []) contenido.push(el("p", { class: "nota" }, aviso));
    contenido.push(el("div", { class: "carrito__total" }, el("span", {}, "Total"), el("strong", {}, datos.total)));
  }
  carrito.replaceChildren(...contenido);
}

// --- Avisos -----------------------------------------------------------------------------

function iniciarAvisos(conversacion) {
  detenerAvisos();
  const consultar = async () => {
    // Con la pestaña oculta no se pregunta; al volver a verla se consulta enseguida.
    if (document.hidden) return;
    const { ok, estado, datos } = await pedir("/avisos");
    if (estado === 401) { detenerAvisos(); return; }
    if (!ok) return;
    for (const aviso of datos) {
      document.getElementById("bienvenida")?.remove();
      conversacion.append(el("div", { class: "mensaje mensaje--aviso pozo", role: "status" },
        el("p", {}, el("strong", {}, "Aviso de la tienda. "), aviso.texto)));
      bajarAlFinal(conversacion);
    }
  };
  consultar();
  temporizadorAvisos = setInterval(consultar, AVISOS_CADA_MS);
  alVolver = () => { if (!document.hidden) consultar(); };
  document.addEventListener("visibilitychange", alVolver);
}

function detenerAvisos() {
  if (temporizadorAvisos) clearInterval(temporizadorAvisos);
  temporizadorAvisos = null;
  if (alVolver) document.removeEventListener("visibilitychange", alVolver);
  alVolver = null;
}

// --- Arranque ---------------------------------------------------------------------------

const { ok, datos } = await pedir("/sesion");
if (ok) {
  const clientes = await pedir("/clientes-de-prueba");
  const propio = clientes.ok ? clientes.datos.find((c) => c.usuario === datos.usuario) : null;
  mostrarConsola({ ...datos, sugerencias: propio?.sugerencias || [] });
} else {
  mostrarIngreso();
}
