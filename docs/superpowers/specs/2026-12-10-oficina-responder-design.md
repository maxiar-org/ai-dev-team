# Responder desde la oficina: diseño

**Fecha:** 2026-12-10 · **Estado:** aprobado por Eduardo (bot firmado, pregunta + enlace, servicio Python interno)

## Objetivo

Cuando un agente frena con una pregunta (`needs:human`), Eduardo la lee y la responde desde la oficina, sin ir a
GitHub. La respuesta se publica como comentario en el issue o el PR, se saca `needs:human` y el dispatcher retoma
la tarea (PR #48). GitHub sigue siendo la fuente de verdad: la oficina no habla con Canvas ni con el agente.

## Flujo

```mermaid
sequenceDiagram
  participant E as Eduardo (navegador)
  participant P as oficina (Pixel, fork)
  participant B as oficina-bridge (Python)
  participant G as GitHub
  participant D as dispatcher
  E->>P: clic en el personaje que espera
  P->>B: GET /pregunta?session=…  (token interno)
  B->>G: último comentario del bot en el item
  B-->>P: item, enlace, texto de la pregunta
  E->>P: escribe la respuesta y envía (mismo Origin)
  P->>B: POST /responder {session, texto}
  B->>G: comentario "Respuesta de Eduardo (desde la oficina)" + saca needs:human
  D->>D: ve la pregunta respondida y retoma la tarea
```

## Piezas

**Bridge (`dispatcher/oficina.py` + `dispatcher/oficina_acciones.py`).** Un servidor HTTP chico en un hilo del
proceso del bridge, en la red interna `oficina` (puerto 8092). Vive con el bridge porque solo el bridge sabe qué
sesión de la oficina corresponde a qué item (`Tracked.key`).

- `GET /pregunta?session=<id>` → `{key, url, question}`; `404` si esa sesión no espera respuesta.
- `POST /responder` `{session, text}` → comenta en el item con el token del bot y saca `needs:human`; `409` si ya
  no espera (otra pestaña o GitHub respondieron antes), `400` si el texto está vacío o pasa de 4000 caracteres.
- Exige `Authorization: Bearer $OFICINA_ACCIONES_TOKEN`. Sin token configurado, el servidor no arranca.
- El comentario: `**Respuesta de Eduardo** (desde la oficina):` y el texto citado tal cual.
- La pregunta es el último comentario del bot en el item (lo que escribió el agente al frenar).

**Fork (`maxiar-org/pixel-agents`, parche 5).**
- Servidor: `GET /api/actions/question/:agentId` y `POST /api/actions/answer/:agentId`, solo si están
  `PIXEL_ACTIONS_URL` y `PIXEL_ACTIONS_TOKEN`. Traducen el id del personaje a su `sessionId`, solo para agentes de
  un push provider, y reenvían al bridge con el token. El `POST` exige `Origin` igual al host (CSRF).
- Webview: al seleccionar (clic) un personaje en "Waiting for input", el panel pide la pregunta; si hay, muestra
  el texto, el enlace al item, un cuadro de texto y **Responder**. Después de enviar muestra "Enviado".

## Seguridad

- La autenticación es Cloudflare Access sobre `oficina.maxiar.dev` (política "Solo Eduardo"), igual que el botón de
  resumen de `estado`. Las rutas nuevas no usan el token de Pixel: ese token da permisos de layout y no lo tiene el
  navegador.
- CSRF: el `POST` exige `Origin` del mismo host.
- El token de GitHub queda en el bridge (red interna), nunca en el contenedor de la oficina ni en el navegador.
- La única escritura posible es comentar y sacar `needs:human` en un item que espera respuesta. No hay acciones
  sobre Canvas.

## Fuera de alcance

- Hablarle a una conversación en curso de Canvas, pausarla o cancelarla.
- Responder preguntas que no vienen de un agente (escalaciones del dispatcher): esas siguen en GitHub.
