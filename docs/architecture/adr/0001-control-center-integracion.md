# ADR 0001: integración de Pixel Agents en el Control Center

**Estado:** aceptado y confirmado en producción el 2026-12-10, con la tarea en vivo `agent-playground#9` y la prueba de apodos `agent-playground#11` · **Fecha:** 2026-12-10
**Contexto:** [control-center-discovery.md](../control-center-discovery.md), [Dev-AI-Team-Control-Center.md](../Dev-AI-Team-Control-Center.md)

## Contexto

Dev AI Team corre sobre OpenHands Agent Canvas 1.24 (agentes ACP Claude, Codex y Gemini) y lo orquesta un dispatcher en Python. GitHub es la fuente de verdad del trabajo. La vista `estado` ya muestra la bandeja, el equipo, los proyectos, los deploys y el presupuesto. Falta una representación visual del equipo y la observación de sesiones de Claude Code fuera del dispatcher.

Pixel Agents v1.6.0 (`4dd14d6`) compila y pasa 1494 tests. El código es MIT. Pero su runtime admite un solo provider, y el contrato visual es estricto y cambia mucho entre releases.

## Decisión

1. **Opción A, con alcance mínimo.** Fork `maxiar-org/pixel-agents` fijado por SHA, con tres parches documentados en «Consecuencias en producción». El primero agrega ruteo de eventos por `providerId` y un provider `openhands` sin instalación de hooks. Para la adopción sin transcript se usa la rama hooks-only que ya trae el upstream ([PR #1](https://github.com/maxiar-org/pixel-agents/pull/1)). Se propone al upstream como provider genérico.
2. **El bridge vive en este repo, en Python:** hace polling de `events/search` de las conversaciones activas (`state.json`) y POST autenticado a `/api/hooks/openhands`. No escribe en Canvas ni en GitHub.
3. **Sin shell React ni API nueva.** La oficina es un servicio aparte (`--no-terminal`, red interna, Cloudflare Access), enlazado desde `estado`. Projects, GitHub, Inbox e Inspector se extienden en `estado`.
4. **Sin base de datos en el MVP.** GitHub sigue como autoridad del trabajo, Canvas de la ejecución y Pixel del layout y lo visual.

## Alternativas descartadas

- **A′** (imitar payloads de Claude): simula a otro proveedor.
- **B** (transporte propio): 80 mensajes y drift del protocolo.
- **C** (standalone sin bridge): no muestra a los agentes de Canvas. Queda como fallback.

## Consecuencias

- Hay que mantener los tres parches del fork, incluidos cambios en archivos que el upstream toca en cada release (`agentRuntime.ts`, `hookEventHandler.ts`). Mitigación: parches chicos con tests, ramas `upstream-main` / `integration` / `sync/*`, y la propuesta al upstream.
- Bus factor 1 en el upstream. Si el proyecto se abandona, el fork queda congelado y la oficina sigue funcionando. La reevaluación (Agent Office) se dispara solo si el fork deja de compilar con Node LTS.
- Redistribuir exige conservar el aviso MIT y el de la Open Font License de la fuente. La licencia de los muebles y de la fuente se verificó el 2026-12-10 (CC-002b).

## Consecuencias en producción

El fork lleva **tres parches**, registrados en [docs/fork-patches.md](https://github.com/maxiar-org/pixel-agents/blob/9891d9d/docs/fork-patches.md):

1. **Provider `openhands` y ruteo por `providerId`.** El upstream procesaba todos los eventos con el provider de Claude. Canvas corre en otro servidor y no genera un transcript local: este parche permite adoptar sus sesiones por eventos push, usando la ruta hooks-only existente.
2. **Auditoría de dependencias.** La versión de `ws` que traía el upstream era vulnerable a agotamiento de memoria por pongs. Se actualizó a 8.23.2 en el lockfile, junto con `glob` y `minimatch`. Quedan dos avisos moderados en estas últimas dependencias, registrados en el fork para revisar en cada sincronización; la auditoría no implica cero avisos.
3. **Nombre del agente desde un provider push (`agent_name`).** El nombre visible era el directorio del repo, que también define el área. El parche permite mostrar el apodo del puesto —por ejemplo, «El Code»— sin cambiar la asignación al área. El bridge lo envía cuando tiene un nombre disponible.

La integración se confirmó con la [tarea en vivo agent-playground#9](https://github.com/maxiar-org/agent-playground/issues/9) y la [prueba de apodos agent-playground#11](https://github.com/maxiar-org/agent-playground/issues/11). **Limitación conocida:** un cliente que se conecta a mitad de una tarea ve «Idle» hasta la próxima herramienta; ese estado visual no alcanza para concluir que la tarea se detuvo.

La oficina es **de solo lectura**. Las respuestas a los agentes siguen yendo por GitHub: cuando aparece `needs:human`, respondé en el issue y sacá el label, o usá `@openhands ...` para retomar con tu instrucción. Ver [Cuando un agente pregunta](../../src/content/docs/guia/flujo-del-equipo.md#cuando-un-agente-pregunta).

## Matriz de compatibilidad en producción

| Componente | Versión |
|---|---|
| Pixel Agents upstream | v1.6.0 `4dd14d6` |
| Fork en producción | `maxiar-org/pixel-agents`, rama `integration`, `9891d9d` (`ARG PIXEL_SHA` en `oficina/Dockerfile`) |
| Parches del fork | 1: provider `openhands` y ruteo por `providerId`; 2: auditoría de dependencias (`ws` vulnerable); 3: nombre del agente desde un provider push (`agent_name`). Detalle en [docs/fork-patches.md del fork](https://github.com/maxiar-org/pixel-agents/blob/9891d9d/docs/fork-patches.md) |
| OpenHands Agent Canvas | 1.24.0 |
| Contrato del bridge | Provider `openhands`, `protocolVersion` 1, 5 eventos (SessionStart, ToolStart, ToolEnd, TurnEnd, SessionEnd) con `agent_name` opcional |
| Node | 20 o superior |

El Dockerfile fija el SHA completo `9891d9d1321df17919c1f6ae435eaecfad06064e` y usa Node 22. El contrato del provider declara `protocolVersion` 1; el bridge manda los cinco eventos con `agent_name` opcional, sin incluir `protocolVersion` en cada POST.

## Rollback

Sacar el servicio `oficina` y el bridge del compose. El dispatcher, Canvas y `estado` no dependen de ellos.

## Criterios de reevaluación

- El spike CC-003 requiere tocar el motor o `App.tsx`.
- La sincronización con un release upstream da conflictos que no se resuelven en menos de 1 h.
- Canvas no expone eventos suficientes para distinguir actividad de espera.
