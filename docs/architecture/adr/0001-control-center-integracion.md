# ADR 0001: integración de Pixel Agents en el Control Center

**Estado:** aceptado por Eduardo el 2026-12-10 (P1 mini-PC, P2 fork); se confirma con una tarea en vivo después de CC-008 · **Fecha:** 2026-12-10
**Contexto:** [control-center-discovery.md](../control-center-discovery.md), [Dev-AI-Team-Control-Center.md](../Dev-AI-Team-Control-Center.md)

## Contexto

Dev AI Team corre sobre OpenHands Agent Canvas 1.24 (agentes ACP Claude, Codex y Gemini) y lo orquesta un dispatcher en Python. GitHub es la fuente de verdad del trabajo. La vista `estado` ya muestra la bandeja, el equipo, los proyectos, los deploys y el presupuesto. Falta una representación visual del equipo y la observación de sesiones de Claude Code fuera del dispatcher.

Pixel Agents v1.6.0 (`4dd14d6`) compila y pasa 1494 tests. El código es MIT. Pero su runtime admite un solo provider, y el contrato visual es estricto y cambia mucho entre releases.

## Decisión

1. **Opción A, con alcance mínimo.** Fork `maxiar-org/pixel-agents` fijado por SHA, con un único parche: ruteo de eventos por `providerId` y un provider `openhands` sin instalación de hooks. Para la adopción sin transcript se usa la rama hooks-only que ya trae el upstream ([PR #1](https://github.com/maxiar-org/pixel-agents/pull/1)). Se propone al upstream como provider genérico.
2. **El bridge vive en este repo, en Python:** hace polling de `events/search` de las conversaciones activas (`state.json`) y POST autenticado a `/api/hooks/openhands`. No escribe en Canvas ni en GitHub.
3. **Sin shell React ni API nueva.** La oficina es un servicio aparte (`--no-terminal`, red interna, Cloudflare Access), enlazado desde `estado`. Projects, GitHub, Inbox e Inspector se extienden en `estado`.
4. **Sin base de datos en el MVP.** GitHub sigue como autoridad del trabajo, Canvas de la ejecución y Pixel del layout y lo visual.

## Alternativas descartadas

- **A′** (imitar payloads de Claude): simula a otro proveedor.
- **B** (transporte propio): 80 mensajes y drift del protocolo.
- **C** (standalone sin bridge): no muestra a los agentes de Canvas. Queda como fallback.

## Consecuencias

- Hay que mantener un parche en archivos que el upstream toca en cada release (`agentRuntime.ts`, `hookEventHandler.ts`). Mitigación: un parche chico con tests, ramas `upstream-main` / `integration` / `sync/*`, y la propuesta al upstream.
- Bus factor 1 en el upstream. Si el proyecto se abandona, el fork queda congelado y la oficina sigue funcionando. La reevaluación (Agent Office) se dispara solo si el fork deja de compilar con Node LTS.
- Redistribuir exige conservar el aviso MIT y el de la Open Font License de la fuente. La licencia de los muebles y de la fuente se verificó el 2026-12-10 (CC-002b).

## Rollback

Sacar el servicio `oficina` y el bridge del compose. El dispatcher, Canvas y `estado` no dependen de ellos.

## Criterios de reevaluación

- El spike CC-003 requiere tocar el motor o `App.tsx`.
- La sincronización con un release upstream da conflictos que no se resuelven en menos de 1 h.
- Canvas no expone eventos suficientes para distinguir actividad de espera.
