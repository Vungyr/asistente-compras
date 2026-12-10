// Consola del asistente: ingreso con un cliente de prueba, chat por eventos, carrito,
// registro de pasos y avisos de la tienda.
import { SIN_CONEXION, dolares, el, esqueleto, markdown, nombreDeDocumento, numero, pedir, detalle, puntaje } from "/estaticos/comun.js";

const principal = document.getElementById("principal");
const barraSesion = document.getElementById("sesion");
const nombreSesion = document.getElementById("sesion-nombre");
const AVISOS_CADA_MS = 10000;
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
        el("p", { class: "lead" }, "Casa Corriente es una tienda ficticia de electrodomésticos. El asistente responde con el catálogo, las fichas técnicas y las políticas que recupera en cada mensaje. Comprar, despachar y aprobar devoluciones quedan en manos de personas."),
        el("h2", {}, "Las dos pantallas"),
        el("dl", { class: "pantallas" },
          el("div", {}, el("dt", {}, "Chat del cliente"), el("dd", {}, "Lo que ve el cliente: el chat y su carrito, desde donde finaliza la compra con un pago simulado. Al costado, solo para la demostración, lo que hizo el asistente en cada respuesta: qué productos y qué fragmentos de las fichas y las políticas encontró la búsqueda, en qué posición de cada lista y con qué puntaje, qué herramientas usó, cuánto tardó y cuánto costó.")),
          el("div", {}, el("dt", {}, el("a", { href: "/operador" }, "Panel del operador")), el("dd", {}, "Lo que ve la tienda: despacha y entrega los pedidos, y aprueba o rechaza las devoluciones que el cliente confirmó."))),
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
    el("p", { class: "nota registro__vacio" }, "Cuando escribas un mensaje, aquí aparece lo que hizo el asistente para responderlo, paso por paso."));
  const lateral = el("aside", { class: "lateral", "aria-label": "Carrito y detrás de la respuesta" },
    carrito,
    el("section", { class: "registro-seccion", "aria-labelledby": "titulo-registro" },
      el("div", { class: "registro__cabeza" }, el("h2", { id: "titulo-registro" }, "Detrás de la respuesta"),
        el("p", { class: "nota" }, "Solo para la demostración: un cliente real no ve este panel. Haz clic en un paso para ver qué hizo y para qué sirve."),
        comoLeer()),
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

function comoLeer() {
  return el("details", { class: "como-leer" },
    el("summary", {}, "Cómo leer este panel"),
    el("dl", {},
      el("dt", {}, "Cada recuadro"), el("dd", {}, "Un mensaje del cliente y lo que pasó detrás, en orden. Los anteriores se pliegan; un clic los abre. Lo mismo con cada paso."),
      el("dt", {}, "Las etiquetas"), el("dd", {}, "En qué puesto quedó cada resultado en cada búsqueda: texto busca por palabras, vectores por significado, trigramas tolera errores de tipeo y código exacto encuentra el modelo."),
      el("dt", {}, "El puntaje"), el("dd", {}, "Combina esos puestos: más alto, más arriba. El reordenador es un segundo modelo que vuelve a ordenar los fragmentos."),
      el("dt", {}, "La caché"), el("dd", {}, "La parte del pedido a Claude que se repite se lee de la caché y cuesta la décima parte.")));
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

  const turno = { numero: ++turnos, hora: new Date(), pregunta: mensaje, pasos: [], uso: null, tarjeta: false };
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
    registro.querySelector(".registro__vacio")?.remove();
    // El mensaje nuevo queda abierto arriba; los anteriores se pliegan a su resumen.
    for (const anterior of registro.querySelectorAll(":scope > details.turno")) anterior.open = false;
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

// Qué hizo y para qué sirve cada paso, en palabras.
const PASOS = {
  buscar_productos: ["Buscó productos en el catálogo", "Lo que le pidió a la base de productos y lo que encontró, en el orden en que se lo pasó a Claude."],
  consultar_documentos: ["Leyó fichas y políticas", "Esta es la parte de RAG: los textos que Claude recibió para responder. Lo que no está acá, no lo puede afirmar."],
  comparar_productos: ["Comparó productos", "Trajo los mismos datos de cada producto para ponerlos lado a lado."],
  ver_carrito: ["Miró el carrito", "Leyó el carrito con los precios de hoy."],
  agregar_al_carrito: ["Agregó al carrito", "El código revisa el stock y cambia el carrito en la base; Claude no toca montos."],
  cambiar_cantidad: ["Cambió una cantidad del carrito", "El código revisa el stock antes de cambiarla."],
  quitar_del_carrito: ["Quitó un producto del carrito", "El código lo saca de la base."],
  listar_pedidos: ["Miró los pedidos del cliente", "Solo los de la sesión: Claude no puede pedir los de otro cliente."],
  ver_pedido: ["Miró un pedido", "Solo si es del cliente de la sesión."],
  recomendar_para: ["Buscó productos compatibles", "Accesorios que sirven para lo que el cliente compró y tienen stock."],
  proponer_devolucion: ["Revisó si se puede devolver", "Calcula el plazo y el monto; todavía no registra nada."],
  confirmar_devolucion: ["Registró la devolución", "Queda pendiente hasta que la apruebe una persona en el panel del operador."],
  pasar_a_postventa: ["Pasó la charla a postventa", "Sigue otro asistente, con las herramientas de pedidos y devoluciones."],
  pasar_a_ventas: ["Pasó la charla a ventas", "Sigue el asistente de productos y carrito."],
};
const ARGUMENTOS = { sku: "SKU", skus: "SKU", cantidad: "cantidad", numero_pedido: "pedido", propuesta_id: "propuesta" };

// "SKU CC-ACC-003; cantidad 2"
function argumentos(args) {
  return Object.entries(args || {})
    .map(([clave, valor]) => `${ARGUMENTOS[clave] || clave.replaceAll("_", " ")} ${Array.isArray(valor) ? valor.join(", ") : valor}`)
    .join("; ");
}

// Una etiqueta por lista en la que apareció: "texto 2", "vectores 1".
function etiquetas(posiciones, reordenador) {
  const lista = Object.entries(posiciones || {}).map(([nombre, pos]) => el("span", { class: "etiqueta" }, `${LISTAS[nombre] || nombre} ${pos}`));
  if (reordenador !== null && reordenador !== undefined) lista.push(el("span", { class: "etiqueta etiqueta--reordenador" }, `reordenador ${puntaje.format(reordenador)}`));
  if (!lista.length) lista.push(el("span", { class: "etiqueta" }, "solo filtros"));
  return el("div", { class: "etiquetas" }, lista);
}

function tablaDeResultados(cabeza, filas) {
  return el("table", { class: "resultados" },
    el("thead", {}, el("tr", {}, el("th", { scope: "col" }, cabeza), el("th", { class: "num", scope: "col" }, "Puntaje"))),
    el("tbody", {}, filas));
}

// Un paso de la línea de tiempo del mensaje. Plegado muestra solo qué hizo; con un clic
// aparece para qué sirve y el detalle.
function paso(titulo, para, cuerpo, cantidad = "") {
  return el("li", { class: "paso" },
    el("details", {},
      el("summary", { class: "paso__titulo" }, el("h4", {}, titulo), cantidad ? el("span", { class: "nota cifra" }, cantidad) : ""),
      para ? el("p", { class: "paso__para" }, para) : "",
      cuerpo.length ? el("div", { class: "paso__detalle" }, cuerpo) : ""));
}

function productosEncontrados(datos) {
  const consulta = [];
  if (datos.texto) consulta.push(`Texto «${datos.texto}».`);
  consulta.push(`Condiciones: ${datos.condiciones?.length ? datos.condiciones.join("; ") : "ninguna"}.`);
  if (datos.orden) consulta.push(`Orden ${datos.orden}.`);
  const cuerpo = [el("p", { class: "nota" }, consulta.join(" "))];
  if (datos.productos.length) {
    cuerpo.push(tablaDeResultados("Producto", datos.productos.map((p, i) =>
      el("tr", {},
        el("td", {}, el("div", { class: "resultado__nombre" }, `${i + 1}. ${p.nombre}`),
          el("div", { class: "cifra" }, p.precio), etiquetas(p.posiciones)),
        el("td", { class: "num" }, Object.keys(p.posiciones || {}).length ? puntaje.format(p.puntaje) : "")))));
  } else {
    cuerpo.push(el("p", {}, "Ningún producto cumple todas las condiciones."));
    for (const d of (datos.sin_resultados || []).filter((d) => d.resultados_sin_ella).slice(0, 2)) {
      cuerpo.push(el("p", { class: "nota" }, `Sin «${d.condicion}» habría ${numero.format(d.resultados_sin_ella)}; el más cercano es ${d.mas_cercano}.`));
    }
  }
  return cuerpo;
}

function fragmentosEncontrados(datos) {
  const alcance = datos.sku ? `En la ficha de ${datos.sku}.` : datos.solo_politicas ? "Solo en las políticas." : "En fichas y políticas.";
  const cuerpo = [el("p", { class: "nota" }, `Pregunta «${datos.pregunta}». ${alcance}`)];
  if (!datos.fragmentos.length) {
    cuerpo.push(el("p", {}, "Ningún fragmento responde: el asistente dice que el dato no figura."));
    return cuerpo;
  }
  cuerpo.push(tablaDeResultados("Fragmento", datos.fragmentos.map((f, i) =>
    el("tr", {},
      el("td", {}, el("div", { class: "resultado__nombre" }, `${i + 1}. ${nombreDeDocumento(f.documento)}, ${f.seccion}`),
        etiquetas(f.posiciones, f.reordenador),
        el("details", {}, el("summary", {}, "Ver el texto"), el("p", {}, f.texto))),
      el("td", { class: "num" }, puntaje.format(f.puntaje))))));
  return cuerpo;
}

function pasoDeHerramienta(datos) {
  const [titulo, para] = PASOS[datos.nombre] || [datos.nombre.replaceAll("_", " "), ""];
  if (Array.isArray(datos.productos)) {
    return paso(titulo, para, productosEncontrados(datos), datos.productos.length === 1 ? "1 producto" : `${datos.productos.length} productos`);
  }
  if (Array.isArray(datos.fragmentos)) {
    return paso(titulo, para, fragmentosEncontrados(datos), datos.fragmentos.length === 1 ? "1 fragmento" : `${datos.fragmentos.length} fragmentos`);
  }
  const cuerpo = [];
  const args = argumentos(datos.argumentos);
  if (args) cuerpo.push(el("p", { class: "nota cifra" }, `${args.charAt(0).toUpperCase()}${args.slice(1)}.`));
  if (datos.resultado) cuerpo.push(el("p", {}, `Resultado: ${datos.resultado}`));
  if (datos.motivo) cuerpo.push(el("p", { class: "nota" }, `Motivo: ${datos.motivo}.`));
  if (datos.solicitud) {
    cuerpo.push(el("p", {}, `Solicitud ${datos.solicitud}, esperando a la tienda. `,
      el("a", { href: "/operador", target: "_blank", rel: "noopener" }, "Abrir el panel del operador en otra pestaña")));
  }
  return paso(titulo, para, cuerpo);
}

function pasoDelModelo(uso) {
  const t = uso.tokens;
  const veces = uso.llamadas_al_modelo === 1 ? "1 vez" : `${numero.format(uso.llamadas_al_modelo)} veces`;
  return paso("Respondió con Claude", "Cuántas veces se llamó al modelo en este mensaje, cuántos tokens usó, cuánto costó y en qué se fue el tiempo.", [
    el("dl", {},
      el("dt", {}, "Llamadas"), el("dd", { class: "cifra" }, veces),
      el("dt", {}, "Entrada"), el("dd", { class: "cifra" }, `${numero.format(t.entrada)} tokens, ${numero.format(t.lectura_de_cache)} leídos de la caché`),
      el("dt", {}, "Salida"), el("dd", { class: "cifra" }, `${numero.format(t.salida)} tokens`),
      el("dt", {}, "Costo"), el("dd", { class: "cifra" }, uso.costo_usd === null ? "modelo sin precio en la tabla" : `${dolares.format(uso.costo_usd)}; sin caché habría sido ${dolares.format(uso.costo_usd_sin_cache)}`)),
    ...barraDeTiempos(uso.milisegundos),
  ]);
}

function segundos(ms) {
  const total = (ms?.busqueda || 0) + (ms?.reordenador || 0) + (ms?.modelo || 0);
  return `${numero.format(Math.round(total / 100) / 10)} s`;
}

// Cada mensaje en su recuadro: arriba la pregunta del cliente y un resumen; adentro, lo que
// pasó, paso por paso y en orden. Plegado, el resumen alcanza para distinguir los mensajes.
function pintarTurno(turno) {
  const herramientas = turno.pasos.filter((p) => p.tipo === "herramienta");
  const asistentes = [...new Set(turno.pasos.filter((p) => p.tipo === "modelo").map((p) => p.asistente))];
  const uso = turno.uso;
  const hora = turno.hora.toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit" });
  const resumen = [`Atendió ${asistentes.length ? asistentes.join(" y luego ") : (uso?.asistente_activo || "sin datos")}`];
  resumen.push(herramientas.length === 1 ? "1 herramienta" : herramientas.length ? `${herramientas.length} herramientas` : "sin herramientas");
  if (uso) {
    resumen.push(segundos(uso.milisegundos));
    if (uso.costo_usd !== null) resumen.push(dolares.format(uso.costo_usd));
  }
  const pasos = herramientas.map(pasoDeHerramienta);
  if (uso) pasos.push(pasoDelModelo(uso));
  const turnoEl = el("details", { class: "turno pozo", open: true },
    el("summary", { class: "turno__cabeza" },
      el("span", { class: "turno__fila" }, el("h3", {}, `Mensaje ${turno.numero}`), el("time", { class: "nota", datetime: turno.hora.toISOString() }, hora)),
      el("span", { class: "turno__pregunta" }, `«${turno.pregunta}»`),
      el("span", { class: "nota cifra" }, resumen.join(", "))));
  if (turno.tarjeta) turnoEl.append(el("p", { class: "turno__aviso" }, "Se ocultó un número de tarjeta antes de enviarlo a Claude."));
  turnoEl.append(el("ol", { class: "pasos", "aria-label": `Qué pasó en el mensaje ${turno.numero}` }, pasos));
  return turnoEl;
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

// `aviso` es un mensaje sobre lo último que pasó (una compra confirmada o un error), arriba
// de las líneas.
function pintarCarrito(carrito, datos, aviso = null) {
  const titulo = el("h2", { id: "titulo-carrito", tabindex: "-1" }, "Carrito");
  const contenido = [titulo];
  if (aviso) contenido.push(aviso);
  if (!datos.lineas.length) {
    if (!aviso) contenido.push(el("p", { class: "nota" }, "Vacío. Pide al asistente que agregue un producto."));
    carrito.replaceChildren(...contenido);
    return;
  }
  contenido.push(el("ul", {}, datos.lineas.map((l) =>
    el("li", {},
      el("span", {}, `${l.cantidad} × ${l.producto}`),
      el("span", { class: "cifra" }, l.subtotal),
      el("button", { class: "carrito__quitar", type: "button", "aria-label": `Quitar ${l.producto} del carrito`,
        onclick: (evento) => quitarDelCarrito(carrito, l.sku, evento.currentTarget) }, "Quitar")))));
  for (const texto of datos.avisos || []) contenido.push(el("p", { class: "nota" }, texto));
  contenido.push(el("div", { class: "carrito__total" }, el("span", {}, "Total"), el("strong", {}, datos.total)));
  const finalizar = el("button", { class: "btn carrito__accion", type: "button", onclick: () => pedirConfirmacion(carrito, datos, finalizar) }, "Finalizar compra");
  contenido.push(finalizar);
  carrito.replaceChildren(...contenido);
}

async function quitarDelCarrito(carrito, sku, boton) {
  boton.disabled = true;
  const { ok, estado, datos } = await pedir(`/carrito/${encodeURIComponent(sku)}`, { method: "DELETE" });
  if (estado === 401) { mostrarIngreso(detalle(datos)); return; }
  if (!ok) {
    boton.disabled = false;
    carrito.querySelector(".carrito__error")?.remove();
    boton.closest("ul").after(el("p", { class: "error carrito__error", role: "alert" }, `No se pudo quitar. ${detalle(datos)}`));
    return;
  }
  pintarCarrito(carrito, datos);
  carrito.querySelector("#titulo-carrito").focus();
}

// Antes de comprar, el carrito muestra qué se compra y por cuánto. La compra la confirma
// el cliente con este botón; el asistente no puede comprar.
function pedirConfirmacion(carrito, datos, finalizar) {
  const unidades = datos.lineas.reduce((suma, l) => suma + l.cantidad, 0);
  const confirmar = el("button", { class: "btn", type: "button" }, "Confirmar compra");
  const volver = el("button", { class: "btn btn--quieto", type: "button" }, "Volver");
  const caja = el("div", { class: "carrito__confirmar", role: "group", "aria-label": "Confirmar la compra" },
    el("p", {}, `Vas a comprar ${unidades === 1 ? "1 unidad" : `${numero.format(unidades)} unidades`} por ${datos.total}.`),
    el("p", { class: "nota" }, "El pago es simulado: no se cobra nada ni se pide una tarjeta. El pedido queda en preparación."),
    el("div", { class: "carrito__botones" }, confirmar, volver));
  volver.addEventListener("click", () => { caja.replaceWith(finalizar); finalizar.focus(); });
  confirmar.addEventListener("click", async () => {
    confirmar.disabled = volver.disabled = true;
    confirmar.textContent = "Confirmando";
    const respuesta = await pedir("/compras", { method: "POST", body: JSON.stringify({ total: datos.importe }) });
    if (respuesta.estado === 401) { mostrarIngreso(detalle(respuesta.datos)); return; }
    if (respuesta.ok) {
      const { numero: pedido, total } = respuesta.datos;
      pintarCarrito(carrito, respuesta.datos.carrito, el("p", { class: "carrito__hecho", role: "status" },
        el("strong", {}, "Compra confirmada. "), `Pedido ${pedido} por ${total}, en preparación. Puedes preguntarle al asistente por él.`));
    } else if (respuesta.datos?.carrito) {
      pintarCarrito(carrito, respuesta.datos.carrito, el("p", { class: "error", role: "alert" }, detalle(respuesta.datos)));
    } else {
      confirmar.disabled = volver.disabled = false;
      confirmar.textContent = "Confirmar compra";
      caja.querySelector(".error")?.remove();
      caja.append(el("p", { class: "error", role: "alert" }, `No se pudo confirmar la compra. ${detalle(respuesta.datos)}`));
      return;
    }
    carrito.querySelector("#titulo-carrito").focus();
  });
  finalizar.replaceWith(caja);
  confirmar.focus();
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
