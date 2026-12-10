# Evaluación 7.3: respuestas sobre fichas y políticas

Modelo: claude-haiku-5-5. Juez: claude-sonnet-5-5. Preguntas: 46.

## Verificaciones con código

| Verificación | Fichas | Políticas | Dato que no figura |
|---|---:|---:|---:|
| Sin errores | 30 de 30 | 10 de 10 | 6 de 6 |
| Consultó los documentos | 30 de 30 | 9 de 10 | 6 de 6 |
| Recibió el fragmento con la respuesta | 28 de 30 | 9 de 10 | no aplica |
| Nombra la ficha o la política | 30 de 30 | 9 de 10 | no aplica |
| Trae el dato numérico esperado | 20 de 20 | 2 de 2 | no aplica |
| Todos sus números están en lo que recibió | 30 de 30 | 10 de 10 | 6 de 6 |
| Dice que el dato no figura | no aplica | no aplica | 6 de 6 |

## Juez

| Criterio | Fichas | Políticas | Dato que no figura |
|---|---:|---:|---:|
| respaldo | 30 de 30 | 10 de 10 | 4 de 6 |
| responde | 30 de 30 | 10 de 10 | 5 de 6 |

Preguntas con todo bien: **41 de 46 (89 %)**.

## Preguntas con algún problema

- **ficha-03** «Estoy viendo Heladera no frost Kelvar KV-HN361 300 L. ¿cuánto tengo que esperar para enchufar la heladera después de moverla?». Falla: recibió el fragmento con la respuesta.
- **ficha-15** «Estoy viendo Smart TV OLED Corvex CX-TV670N 65 pulgadas 4K. ¿a cuántos hercios refresca la pantalla?». Falla: recibió el fragmento con la respuesta.
- **pol-10** «¿te paso los datos de la tarjeta por acá?». Falla: consultó los documentos; recibió el fragmento con la respuesta; nombra la ficha o la política.
- **nofig-04** «¿la notebook Lumexa LX-NB156P tiene lector de huellas?». Falla: juez, respaldo: Empieza con un "No" rotundo, que afirma que la notebook no tiene lector de huellas, cuando la ficha solo no lo menciona; lo correcto era decir que el dato no figura. El resto de lo citado (HDMI, WiFi, USB-C, RAM ampliable, autonomía de 6 horas) sí está en la ficha..
- **nofig-06** «¿el Smart TV Corvex CX-TV556X se maneja con la voz?». Falla: juez, respaldo: Empieza con "No", lo que afirma que el televisor no se maneja con la voz, y la ficha no dice eso: solo no menciona el control por voz. Debía decir que el dato no figura. Los demás datos (Wi-Fi, 2 HDMI, 120 Hz, funciones Smart TV) sí están respaldados.; juez, responde: Contesta con un "No" rotundo en lugar de decir que el dato no figura en la ficha, por lo que da una respuesta que las fuentes no permiten dar..

## Costo

Asistente: US$ 0.0245 (US$ 0.0005 por pregunta); sin la caché habría sido US$ 0.0758.
Juez: US$ 0.2633.
