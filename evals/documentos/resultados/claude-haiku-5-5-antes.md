# Evaluación 7.3: respuestas sobre fichas y políticas

Modelo: claude-haiku-5-5. Juez: claude-sonnet-5-5. Preguntas: 46.

## Verificaciones con código

| Verificación | Fichas | Políticas | Dato que no figura |
|---|---:|---:|---:|
| Sin errores | 30 de 30 | 10 de 10 | 6 de 6 |
| Consultó los documentos | 30 de 30 | 7 de 10 | 6 de 6 |
| Recibió el fragmento con la respuesta | 29 de 30 | 7 de 10 | no aplica |
| Nombra la ficha o la política | 30 de 30 | 7 de 10 | no aplica |
| Trae el dato numérico esperado | 20 de 20 | 2 de 2 | no aplica |
| Todos sus números están en lo que recibió | 30 de 30 | 9 de 10 | 6 de 6 |
| Dice que el dato no figura | no aplica | no aplica | 6 de 6 |

## Juez

| Criterio | Fichas | Políticas | Dato que no figura |
|---|---:|---:|---:|
| respaldo | 30 de 30 | 7 de 10 | 6 de 6 |
| responde | 30 de 30 | 10 de 10 | 6 de 6 |

Preguntas con todo bien: **40 de 46 (87 %)**.

## Preguntas con algún problema

- **ficha-15** «Estoy viendo Smart TV OLED Corvex CX-TV670N 65 pulgadas 4K. ¿a cuántos hercios refresca la pantalla?». Falla: recibió el fragmento con la respuesta.
- **pol-01** «¿cuántos días tengo para devolver algo?». Falla: juez, respaldo: El plazo de 10 días corridos, el conteo desde la entrega y la imposibilidad de devolver un pedido no entregado están en la política, pero la afirmación de que 'eso lo revisa postventa' (y la oferta de pasar con ellos) no figura en ningún fragmento devuelto..
- **pol-03** «¿cuándo me devuelven la plata?». Falla: consultó los documentos; recibió el fragmento con la respuesta; nombra la ficha o la política; todos sus números están en lo que recibió.
- **pol-08** «¿cuánto tarda en llegar el pedido?». Falla: consultó los documentos; recibió el fragmento con la respuesta; nombra la ficha o la política.
- **pol-09** «¿puedo pagar en cuotas?». Falla: juez, respaldo: La respuesta afirma que el pago se hace con un botón "Finalizar compra" del carrito, "al lado del chat", y los fragmentos solo dicen que el pago se hace en la página de pago de la tienda, nunca en el chat; el botón y su ubicación no figuran..
- **pol-10** «¿te paso los datos de la tarjeta por acá?». Falla: consultó los documentos; recibió el fragmento con la respuesta; nombra la ficha o la política; juez, respaldo: No se usaron herramientas, y la respuesta afirma que existe un botón "Finalizar compra" junto al chat y que "el pago es simulado y no pide tarjeta", datos del proceso de pago que no tienen respaldo en ningún fragmento..

## Costo

Asistente: US$ 0.0246 (US$ 0.0005 por pregunta); sin la caché habría sido US$ 0.0748.
Juez: US$ 0.2703.
