# ADR 0001: integración de Pixel Agents en el Control Center

**Estado:** aceptado y confirmado en producción el 2026-12-10, con la tarea en vivo `agent-playground#9` y la prueba de apodos `agent-playground#11` · **Fecha:** 2026-12-10
**Contexto:** [control-center-discovery.md](../control-center-discovery.md), [Dev-AI-Team-Control-Center.md](../Dev-AI-Team-Control-Center.md)

## Contexto

Dev AI Team corre sobre OpenHands Agent Canvas 1.24 (agentes ACP Claude, Codex y Gemini) y lo orquesta un dispatcher en Python. GitHub es la fuente de verdad del trabajo. La vista `estado` ya muestra la bandeja, el equipo, los proyectos, los deploys y el presupuesto. Falta una representación visual del equipo y la observación de sesiones de Claude Code fuera del dispatcher.

Pixel Agents v1.6.0 (`4dd14d6`) compila y pasa 1494 tests. El código es MIT. Pero su runtime admite un solo provider, y el contrato visual es estricto y cambia mucho entre releases.

## Decisión

1. **Opción A, con alcance mínimo.** Fork `maxiar-org/pixel-agents` fijado por SHA, con siete parches documentados en «Consecuencias en producción». El primero agrega ruteo de eventos por `providerId` y un provider `openhands` sin instalación de hooks. Para la adopción sin transcript se usa la rama hooks-only que ya trae el upstream ([PR #1](https://github.com/maxiar-org/pixel-agents/pull/1)). Se propone al upstream como provider genérico.
2. **El bridge vive en este repo, en Python:** hace polling de `events/search` de las conversaciones activas (`state.json`) y POST autenticado a `/api/hooks/openhands`. No escribe en Canvas. Su única escritura en GitHub es responder la pregunta de un agente, mediante las acciones opcionales de `oficina_acciones.py`.
3. **Sin shell React ni API general del Control Center.** La oficina es un servicio aparte (`--no-terminal`, red interna, Cloudflare Access), enlazado desde `estado`. Projects, GitHub, Inbox e Inspector se extienden en `estado`. La oficina suma únicamente las rutas de acciones para consultar y responder preguntas.
4. **Sin base de datos en el MVP.** GitHub sigue como autoridad del trabajo, Canvas de la ejecución y Pixel del layout y lo visual.

## Alternativas descartadas

- **A′** (imitar payloads de Claude): simula a otro proveedor.
- **B** (transporte propio): 80 mensajes y drift del protocolo.
- **C** (standalone sin bridge): no muestra a los agentes de Canvas. Queda como fallback.

## Consecuencias

- Hay que mantener los siete parches del fork, incluidos cambios en archivos que el upstream toca en cada release (`agentRuntime.ts`, `hookEventHandler.ts`). Mitigación: parches chicos con tests, ramas `upstream-main` / `integration` / `sync/*`, y la propuesta al upstream.
- Bus factor 1 en el upstream. Si el proyecto se abandona, el fork queda congelado y la oficina sigue funcionando. La reevaluación (Agent Office) se dispara solo si el fork deja de compilar con Node LTS.
- Redistribuir exige conservar el aviso MIT y el de la Open Font License de la fuente. La licencia de los muebles y de la fuente se verificó el 2026-12-10 (CC-002b).

## Consecuencias en producción

El fork lleva **siete parches**, registrados en [docs/fork-patches.md](https://github.com/maxiar-org/pixel-agents/blob/bac648c/docs/fork-patches.md):

1. **Provider `openhands` y ruteo por `providerId`.** El upstream procesaba todos los eventos con el provider de Claude. Canvas corre en otro servidor y no genera un transcript local: este parche permite adoptar sus sesiones por eventos push, usando la ruta hooks-only existente.
2. **Auditoría de dependencias.** La versión de `ws` que traía el upstream era vulnerable a agotamiento de memoria por pongs. Se actualizó a 8.23.2 en el lockfile, junto con `glob` y `minimatch`. Quedan dos avisos moderados en estas últimas dependencias, registrados en el fork para revisar en cada sincronización; la auditoría no implica cero avisos.
3. **Nombre del agente desde un provider push (`agent_name`).** El nombre visible era el directorio del repo, que también define el área. El parche permite mostrar el apodo del puesto —por ejemplo, «El Code»— sin cambiar la asignación al área. El bridge lo envía cuando tiene un nombre disponible.
4. **Última herramienta para clientes que se conectan tarde** ([fork PR #4](https://github.com/maxiar-org/pixel-agents/pull/4)). Si abrís la oficina a mitad de un turno, ves la última herramienta del agente en vez de «Idle», incluso entre dos herramientas ya terminadas. El estado se limpia al terminar el turno.
5. **Responder desde la oficina** ([fork PR #5](https://github.com/maxiar-org/pixel-agents/pull/5)). Al seleccionar un personaje en «Waiting for input», podés leer la pregunta, abrir el item y enviar la respuesta. El mismo parche corrige tres bugs de upstream:

   - «Waiting for input» desaparecía a los dos segundos: ahora persiste hasta que el agente vuelve a trabajar.
   - Si el personaje se creaba después de recibir el estado de espera, no lo mostraba: ahora lo recibe al crearse.
   - Un cliente que se conectaba tarde no recibía `awaitingInput`: ahora el servidor conserva y reenvía ese estado.

   La parte genérica de estas correcciones se propuso al upstream en [pixel-agents#512](https://github.com/pixel-agents-hq/pixel-agents/pull/512).
6. **Aprobación pendiente desde un provider push** ([fork PR #6](https://github.com/maxiar-org/pixel-agents/pull/6)). Cuando una sesión de Claude de la Mac espera que Eduardo apruebe una herramienta, el personaje muestra «Needs approval», también para un navegador que se conecta durante la espera.

7. **Paseo dentro del área** ([fork PR #7](https://github.com/maxiar-org/pixel-agents/pull/7)). Un personaje ocioso pasea dentro del área de su asiento, o de la sala común si su asiento no tiene área, y no por toda la oficina.

Los parches 1, 3, 4 y 6 se propusieron al upstream como un provider push genérico en [pixel-agents#513](https://github.com/pixel-agents-hq/pixel-agents/issues/513).

La integración se confirmó con la [tarea en vivo agent-playground#9](https://github.com/maxiar-org/agent-playground/issues/9) y la [prueba de apodos agent-playground#11](https://github.com/maxiar-org/agent-playground/issues/11). La respuesta desde la oficina se verificó de punta a punta con [agent-playground#13](https://github.com/maxiar-org/agent-playground/issues/13), que terminó en el [PR #14 mergeado](https://github.com/maxiar-org/agent-playground/pull/14).

La única escritura desde la oficina es **responder la pregunta de un agente**. `oficina-bridge` publica en el issue o PR un comentario firmado del bot, encabezado con `**Respuesta de Eduardo** (desde la oficina):`, y saca `needs:human`. El dispatcher detecta la respuesta y retoma la tarea automáticamente. GitHub sigue siendo la fuente de verdad; esta acción no toca Canvas.

El servidor de acciones del bridge escucha en `bridge-oficina:8092`, dentro de la red interna `oficina`, y solo arranca si existe `OFICINA_ACCIONES_TOKEN` con un valor no vacío. Usa el token de GitHub del bot, que queda en el bridge; la oficina y el navegador no lo reciben. La oficina reenvía las acciones con el token interno y requiere `PIXEL_ACTIONS_URL` y `PIXEL_ACTIONS_TOKEN` configurados. La autenticación de Eduardo es **Cloudflare Access** (política «Solo Eduardo») y el POST de la oficina exige **mismo origen** (`Origin` contra `Host`) para evitar CSRF. Las escalaciones que no son preguntas de un agente siguen en GitHub. Para responder paso a paso, consultá [Cuando un agente pregunta](../../src/content/docs/guia/flujo-del-equipo.md#cuando-un-agente-pregunta). Ver también el [diseño de responder desde la oficina](../../superpowers/specs/2026-12-10-oficina-responder-design.md).

## Matriz de compatibilidad en producción

| Componente | Versión |
|---|---|
| Pixel Agents upstream | v1.6.0 `4dd14d6` |
| Fork en producción | `maxiar-org/pixel-agents`, rama `integration`, `bac648c` (`ARG PIXEL_SHA` en `oficina/Dockerfile`) |
| Parches del fork | 1: provider `openhands` y ruteo por `providerId`; 2: auditoría de dependencias (`ws` vulnerable); 3: nombre del agente desde un provider push (`agent_name`); 4: última herramienta para clientes tardíos; 5: responder desde la oficina y correcciones de «Waiting for input»; 6: aprobación pendiente («Needs approval») desde un provider push; 7: los personajes ociosos pasean dentro de su área. Detalle en [docs/fork-patches.md del fork](https://github.com/maxiar-org/pixel-agents/blob/bac648c/docs/fork-patches.md) |
| OpenHands Agent Canvas | 1.24.0 |
| Contrato del bridge | Provider `openhands`, `protocolVersion` 1, 5 eventos (SessionStart, ToolStart, ToolEnd, TurnEnd, SessionEnd) con `agent_name` opcional y `awaiting_input` en `TurnEnd`; el colector de la Mac suma `PermissionRequest` |
| Colector de la Mac | `colector.maxiar.dev` (Access con *service token*) → `oficina-bridge` en `colector-publico:8093`, `POST /eventos` con `COLECTOR_TOKEN`; sesiones `mac-*` en `/mac/<carpeta>` |
| Acciones | Bridge: `GET /pregunta?session=<id>` y `POST /responder` con `{session, text}`; oficina: `GET /api/actions/question/:agentId` y `POST /api/actions/answer/:agentId` |
| Node | 20 o superior |

El Dockerfile fija el SHA completo `bac648ca2ccd800f5ddde1d624c4aa896a8455d2` y usa Node 22. El contrato del provider declara `protocolVersion` 1; el bridge manda los cinco eventos con `agent_name` opcional y `awaiting_input` en `TurnEnd`, sin incluir `protocolVersion` en cada POST. El colector de la Mac suma un sexto, `PermissionRequest`, sin campos propios.

## Rollback

Sacar el servicio `oficina` y el bridge del compose. El dispatcher, Canvas y `estado` no dependen de ellos.

## Criterios de reevaluación

- El spike CC-003 requiere tocar el motor o `App.tsx`.
- La sincronización con un release upstream da conflictos que no se resuelven en menos de 1 h.
- Canvas no expone eventos suficientes para distinguir actividad de espera.
