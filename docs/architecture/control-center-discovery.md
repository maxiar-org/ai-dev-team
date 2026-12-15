# Control Center: descubrimiento y evaluación técnica (Fase 0)

**Fecha:** 2026-12-10 · **Estado:** CC-004, CC-005, CC-006, CC-007 y CC-011 hechos; CC-012 y CC-013 en curso; integración confirmada en producción. Backlog actualizado en [§8](#8-backlog-ajustado) y matriz de producción en [§10](#matriz-de-compatibilidad-en-producción).
**Base:** [Dev-AI-Team-Control-Center.md](Dev-AI-Team-Control-Center.md) (v0.1). **Decisión confirmada:** [adr/0001-control-center-integracion.md](adr/0001-control-center-integracion.md).

> **Conclusión del descubrimiento (antes del despliegue):** gran parte del Control Center ya existe en la vista de estado (`estado.maxiar.dev`): la bandeja "Te espera", el Equipo, los Proyectos, los Deploys y el Presupuesto. Lo que falta es la **oficina** y la **observación de sesiones fuera del dispatcher**. Pixel Agents compila y pasa sus tests, y el modo standalone corre sin terminal. Pero su runtime admite **un solo provider** (Claude), así que mostrar las conversaciones de Canvas en la oficina exige un parche chico en el fork. La propuesta: no construir un shell React ni una API nueva, extender `estado`, sumar la oficina como servicio aparte y escribir el bridge de Canvas en Python, en este repo.

## 1. Inventario del sistema real (CC-001)

El documento de arquitectura supone una "API existente con persistencia, eventos y proyecciones". El sistema real es más simple:

| Pieza | Qué es hoy | Dónde |
|---|---|---|
| Core de ejecución | **OpenHands Agent Canvas 1.24.0** (agent server). Los agentes son **ACP**: Claude Code, Codex y Gemini CLI, corriendo adentro del contenedor | `canvas/Dockerfile`, `docker-compose.yml` (`127.0.0.1:8000`) |
| API de Canvas que usamos | REST con `X-Session-API-Key`: crear conversación, `GET /api/conversations?ids=`, `events/search` (eventos `ACPToolCallEvent` con `title` y `status`), `agent_final_response`, `pause` | `dispatcher/src/dispatcher/canvas.py` |
| Orquestación | **Dispatcher en Python**: bucle de polling (Canvas → GitHub → `decide()` → acciones). Sin framework web | `runner.py`, `decide.py`, `outcomes.py` |
| Estado de trabajo | **Labels de GitHub** como máquina de estados (`agent:dev`, `agent:working`, `agent:review`, `agent:qa`, `agent:fix`, `needs:human`). `state.json` es efímero: tareas activas, rondas, cupos | `models.py`, `state.py` |
| Proyectos | Un proyecto es un repo de `REPOS`. Tablero de GitHub Projects v2 (#1) sincronizado por GraphQL. Épicas con sub-issues | `config.py`, `projects.py`, `board.py` |
| Puestos | `SLOTS=nombre:motor:nivel`: una tarea por puesto, con cupo y costo | `routing.py`, `limits.py`, `team_report.py` |
| Vista de estado | Servicio `estado`: junta datos cada 60 s y arma HTML del lado del servidor (Python `http.server`). Secciones: **Te espera**, **Equipo**, **Proyectos**, **Deploys** (Coolify) y **Presupuesto**. Publicada con Cloudflare Access en una red interna `publico` | `estado.py`, `view.py`, `render.py` |
| Integración con GitHub | **Token fine-grained del bot** + polling REST + GraphQL. **Sin webhooks ni GitHub App** | `github.py` |
| Salud | `watchdog` → issues `[ops]`. El dispatcher escribe un latido (heartbeat) en `/state/heartbeat` | `watchdog.py` |
| Métricas | `pilot/metrics.csv` y `pilot/limits.csv`. Sin Prometheus ni OpenTelemetry | `metrics.py` |
| Operador | Contenedor con Claude Code, resúmenes a pedido (`resumen.py`, `:8091`) | `operador/` |
| Despliegue | Docker Compose en el mini-PC, con Cloudflare Tunnel y Coolify | `docker-compose.yml` |

**No hay** .NET, SignalR, SQL Server, RabbitMQ, Temporal, base de datos, bus de eventos ni frontend con framework. El documento ya lo advierte (§5.1). Para no sumar infraestructura, la conclusión es reutilizar Python + `estado` + GitHub como fuente de verdad.

### 1.1 Mapeo del modelo propuesto (§6) al real

| Entidad propuesta | Equivalente actual | Brecha |
|---|---|---|
| Project | Repo en `REPOS` + vistas de Projects v2 por repo | Sin `projectId` propio; hoy la clave es el nombre del repo. Alcanza para el MVP |
| Repository | `maxiar-org/<repo>` | Falta el ID inmutable de GitHub; se agrega cuando haga falta |
| WorkItem | Issue o PR + labels (`_stage` en `view.py`) | Ya es persistente (GitHub) |
| AgentSession | `ActiveTask` (`conversation_id`, puesto, motor, rol, `started_at`) en `state.json` | Se borra al terminar la tarea: no hay historial de sesiones. Las sesiones externas (Claude en VS Code) no existen en el modelo |
| Host | Implícito: el mini-PC | Aparece recién con collectors (P1) |
| Intervention | Label `needs:human` + último comentario del bot + sección "Te espera" | Sin estado propio (Open/Acknowledged…); la resolución pasa en GitHub. Alcanza para el MVP (solo observar y redirigir) |
| AgentEvent | Ninguno: el dispatcher solo mira `execution_status` y cuenta llamadas a herramientas | Es la pieza nueva: el bridge de eventos |
| Capabilities | Implícitas: el dispatcher crea y pausa conversaciones | P1 |

### 1.2 Qué reutilizamos y qué cambia

| Vista o componente del documento | Reutilizar | Modificación necesaria |
|---|---|---|
| Overview + Action Inbox | **"Te espera"** y **"Salud"** de `estado` | Sumar señales de sesiones externas cuando existan (P1) |
| Projects | Sección **Proyectos** (conteos por columna, épicas, vistas, sitios) | Enlazar la sesión activa de cada item con la oficina |
| GitHub | `github.py` (PRs, CI, archivos, merge state) | Nada para el MVP; webhooks y GitHub App, solo si el polling no alcanza |
| Agent Inspector | Tarjetas de **Equipo** (puesto, tarea, motor, cupo) | Detalle por conversación: issue, rama, PR y enlace a Canvas |
| Office | — | **Nuevo:** Pixel Agents como servicio aparte |
| Pixel Event Bridge | `CanvasClient` (`canvas.py`) | **Nuevo:** polling de `events/search` de las conversaciones activas → POST a Pixel |
| Control Center API | `estado` | Sin API nueva en el MVP: `estado` ya junta los datos y los muestra |
| Persistencia | GitHub (tareas), `state.json` (activas) | Nada en el MVP; en P1, SQLite en el volumen `dispatcher-state` si hace falta historial |
| Shell React | — | **No se construye:** la oficina es una SPA aparte, enlazada desde el encabezado de `estado` |

## 2. Pixel Agents: baseline (CC-002)

| Dato | Valor |
|---|---|
| Upstream | `https://github.com/pixel-agents-hq/pixel-agents` |
| Versión fijada | **v1.6.0**, SHA `4dd14d612fd37d89ffbbc977959f572395c4eec8` (2026-11-09) |
| Runtime usado | Node v26.4.0, npm 11.17.0 (upstream pide Node >= 20) |
| `npm ci` | OK. npm 11 bloqueó los scripts de instalación de `fsevents` y `@lydell/node-pty` (opcional), lo que no afecta el modo `--no-terminal` |
| `npm run build` (asyncapi:generate + check-types + lint + esbuild + vite) | **OK**. Aviso: bundle del webview de 1,18 MB (411 kB gzip) |
| `npm test` | **OK**: webview 54 archivos y 439 tests; server 55 archivos y 1055 tests; contrato del paquete npm |
| Standalone headless | `node dist/cli.js --no-terminal --port 3199` con un `HOME` aislado: `/api/health` 200, SPA 200, `POST /api/hooks/claude` sin token → **401**. Carga 6 personajes, 38 muebles y el layout por defecto. Escucha en `127.0.0.1` por defecto |
| `npm audit --omit=dev` | 3 vulnerabilidades (2 moderadas, 1 alta, en `ws`). Hay que revisarlas antes de exponer el servicio |
| E2E upstream | No se ejecutaron: requieren VS Code/Electron y Playwright |

### 2.1 Licencias (RNF-09)

| Elemento | Licencia | Estado |
|---|---|---|
| Código | MIT, © 2026 Pablo De Lucca | OK; conservar el aviso |
| Personajes | Basados en *Metro City* de JIK-A-4: **CC0 1.0** según su página de itch.io; el crédito es opcional | OK |
| Muebles, pisos y paredes | El PR #117 del upstream los agregó como "25+ original furniture pieces" para reemplazar un tileset privado, dentro del repo MIT y sin un aviso aparte: quedan cubiertos por el MIT | OK (verificado 2026-12-10); conservar el aviso MIT |
| Fuente `FSPixelSansUnicode-Regular.ttf` | *FS Pixel Sans Unicode* de NZWStudios2024 ([FontStruct](https://fontstruct.com/fontstructions/show/2606508/fs-pixel-sans-unicode-regular)). Los metadatos del `.ttf` dicen **Open Font License** | OK (verificado 2026-12-10); al redistribuir, incluir el aviso OFL y no venderla suelta |

Para un uso **privado** no hay restricciones. Para redistribuir (una imagen pública, un producto) alcanza con conservar el aviso MIT y agregar el de la OFL para la fuente (CC-002b, cerrado el 2026-12-10).

### 2.2 Arquitectura verificada en el código

Contrastado contra §8.1 del documento:

1. **Un solo provider en el runtime.** `AgentRuntime` crea un único `HookEventHandler(provider)`. `handleEvent(_providerId, …)` **ignora el id del provider** de la URL y normaliza todo con el de Claude (`server/src/hookEventHandler.ts:132`). `core/src/provider.ts` lo dice explícitamente: los otros tipos de provider se diseñarán "cuando llegue un segundo provider real". **Consecuencia:** la opción A requiere un parche en el fork, sí o sí.
2. **La adopción está centrada en transcripts.** Una sesión externa se adopta con `sessionStart` (con `cwd` o `transcriptPath`) seguido de un evento de confirmación, y solo si el directorio coincide con un *Directory* o si está activo *Watch All Sessions*. Los medidores de contexto y el historial leen archivos JSONL de `~/.claude`. Canvas no tiene esos archivos: hay que probar la adopción **solo con `cwd`**.
3. **El contrato es estricto.** AsyncAPI 3.0 con 46 mensajes de servidor y 34 de cliente, `additionalProperties: false` y tipos generados; el CI falla si `messages.ts` difiere. No hay que agregar campos propios: la metadata operativa queda en `estado`.
4. **La seguridad sirve para una vista de solo lectura.** Un cliente sin token es de solo lectura (solo `webviewReady`). La terminal es una shell por WebSocket: en nuestro despliegue va **siempre con `--no-terminal`**. `--allowed-host` está pensado para un proxy inverso.
5. **El webview es una app completa, no un componente.** `App.tsx` orquesta todo. No hay un export embebible; el documento ya lo anticipaba (§9.1). Se puede usar como SPA aparte o en un iframe.
6. **Hay un mapeo directo de proyectos a áreas.** Los *Directories* (directorio de trabajo + nombre de área) son el concepto de "área por proyecto". El `working_dir` de cada conversación de Canvas (`/projects/<repo>-…`) puede usarse para asignar el área.

### 2.3 Salud del upstream y costo de mantener el fork

- En los últimos 90 días hubo 16 commits: **15 de un mismo autor** (bus factor 1). En los últimos 30 días, **0 commits**.
- Los releases son grandes y llegan aplastados (squash): v1.5.0 → v1.6.0 tocó 463 archivos (+44k/−4,6k líneas), incluido `core/asyncapi.yaml` (+594 líneas). Los archivos que tocaría el parche cambian en cada release: `agentRuntime.ts` (+80/−35), `provider.ts` (+81/−3), `hookEventHandler.ts` (+21/−6).
- **Prueba de sincronización (paso 6):** sobre v1.5.0 apliqué un parche representativo de 6 líneas (ruteo por `providerId` en `hookEventHandler.ts` y un registro en `providers/index.ts`) y después mergeé v1.6.0: **sin conflictos**. La evidencia es limitada: el parche real va a ser más grande. Confirma lo que pide el documento: el parche tiene que ser mínimo y quedar fuera de `App.tsx` y del motor.

## 3. Hallazgos que cambian la propuesta

| # | Supuesto del documento | Realidad | Ajuste |
|---|---|---|---|
| H1 | Existe una API y persistencia operativa para extender | Solo existen `estado` (lectura cada 60 s) y GitHub | No crear API ni base de datos en el MVP; extender `estado` |
| H2 | Shell React con Office, Projects, GitHub e Inbox | `estado` ya cubre Projects, GitHub e Inbox con HTML del servidor | La oficina va como SPA aparte, con un enlace en el encabezado; no se suma un stack de frontend nuevo |
| H3 | `HookProvider` permite sumar OpenHands | El runtime usa un solo provider | Parche mínimo en el fork (ruteo por provider + adopción sin transcript) o proponerlo al upstream |
| H4 | "Sesión OpenHands" = una conversación | Cada conversación de Canvas corre un agente ACP (Claude, Codex o Gemini) con puesto y rol | El avatar representa el **puesto**: nombre, motor y rol. El provider de Pixel se llama `openhands`, pero muestra el motor real |
| H5 | Detectar Claude externo en el mismo sistema | Claude corre en la Mac de Eduardo y el stack en el mini-PC | Decidir dónde corre la oficina (pregunta P1 en §7). Un collector entre máquinas es RF-14 (P1) |
| H6 | Webhooks y GitHub App | Token del bot + polling, y anda | Mantener el polling; la GitHub App queda fuera del MVP |
| H7 | Métricas Prometheus (§10) | No hay Prometheus | Logs estructurados + contadores en `/health` de `estado`; Prometheus solo con un ADR aparte |
| H8 | Los agentes pueden implementar el Control Center | `AGENTS.md`: en este repo los agentes **solo tocan docs** | El código del Control Center lo escriben Eduardo y Claude Code, o se cambia la regla (pregunta P3) |

## 4. Señales disponibles en Canvas para el bridge

Hoy el dispatcher lee `execution_status` (`DONE_STATUSES` y `STALL_STATUSES` en `decide.py`) y `events/search` con `ACPToolCallEvent` (`title`, `status`, `tool_call_id`, `is_error`). Mapeo tentativo al `AgentEvent` de Pixel:

| Canvas | Pixel `AgentEvent` | Evidencia |
|---|---|---|
| Conversación creada por el dispatcher (`ActiveTask`) | `sessionStart` con `cwd` = workspace | `state.json` |
| `ACPToolCallEvent` en curso | `toolStart` (`toolName` = `title`) | `canvas.py:count_tool_calls` ya los recorre |
| `ACPToolCallEvent` con `completed` | `toolEnd` | Ídem |
| `execution_status` idle o finished | `turnEnd` | `decide.py` |
| `needs:human` en el item | `turnEnd` con `awaitingInput: true` | Labels |
| Tarea sacada de `active` | `sessionEnd` | `runner._finish` |

**Pendiente de comprobar contra Canvas real (CC-003):** el orden y la paginación de `events/search` durante la ejecución, si hay un WebSocket de eventos en 1.24 que evite el polling, y la latencia.

## 5. Opciones de integración, reevaluadas

| Opción | Viabilidad con lo verificado | Veredicto |
|---|---|---|
| **A.** Provider `openhands` en el fork + bridge Python que hace POST a `/api/hooks/openhands` | Requiere un parche en el runtime (ruteo por provider, adopción solo con `cwd`, `install`/`uninstall` sin efecto). La prueba de sincronización con un parche chico dio cero conflictos | **Preferida**; validar en el spike CC-003 |
| **A′.** Bridge que imita payloads de Claude contra `/api/hooks/claude`, sin fork | Funcionaría sin parche, pero **simula** a otro proveedor y depende del formato interno de Claude | **Descartada** (viola "no simular") |
| **B.** Transporte o servidor propio que habla el protocolo visual | 80 mensajes, handshake, layouts, assets; el protocolo cambió +594 líneas en un solo release | **Descartada** por costo y drift |
| **C.** Standalone tal cual, enlazado desde `estado` | Sirve hoy para Claude local, pero no muestra a los agentes de Canvas, que son el equipo | **Fallback** del POC y paso intermedio |

## 6. Checklist del POC (§8.4)

| Criterio | Estado | Evidencia o falta |
|---|---|---|
| Build y tests upstream desde un checkout limpio; SHA, lockfile y runtime documentados | **Pass** | §2 |
| Dos agentes reales (OpenHands + Claude externo) sin duplicados | **Pass parcial** | OpenHands: conversación real repetida desde Canvas, sin duplicados (§10). Claude externo: en esta etapa, con una oficina local en la Mac (P4) |
| Dos proyectos o áreas; la asignación sobrevive al reinicio del navegador | Pendiente | El mapeo Directory ↔ repo está diseñado (§2.2.6), sin probar |
| Transición de actividad real + espera humana verificable, sin autoaprobación | **Pass parcial** | Actividad: 69 tool calls reales (§10). Espera humana: `waiting_for_confirmation` → `awaiting_input`, cubierto por tests; falta un caso real. El bridge solo lee |
| Issue y PR reales con enlace y estado | **Pass (existente)** | Sección Proyectos y "Te espera" de `estado` |
| Agente termina, la tarea y la intervención siguen visibles | **Pass (existente)** | GitHub es la fuente de verdad; `needs:human` persiste |
| Reconexión del navegador sin avatares fantasma | Pendiente | CC-003 |
| Detener Pixel o el Control Center no afecta a OpenHands | **Pass** | El bridge es un proceso aparte y solo lee; con la oficina caída cuenta el error y sigue (test `test_office_down_never_breaks_the_cycle`) |
| Web privada sin terminales ni endpoints sensibles expuestos | Pendiente | Plan: `--no-terminal`, red interna, Cloudflare Access; revisar el `ws` vulnerable |
| Archivos upstream modificados + prueba de sincronización | **Pass parcial** | Parche real: 3 archivos modificados + 2 nuevos ([PR #1 del fork](https://github.com/maxiar-org/pixel-agents/pull/1)). La sincronización con un release posterior queda para cuando salga v1.7 |
| Revisión inicial de licencias, incluidos los assets | **Pass** | §2.1: muebles bajo MIT, fuente bajo OFL (CC-002b) |

## 7. Decisiones de Eduardo (2026-12-10)

Respuestas: P1 = (a), la oficina va en el mini-PC. P2 = sí, crear el fork en `maxiar-org/pixel-agents`. P3 = lo que resulte más conveniente; elegí que el código lo escribamos Eduardo y Claude Code y que `AGENTS.md` siga igual. P4 = sí, alcanza para esta etapa.

Las preguntas tal como se plantearon:


- **P1. ¿Dónde vive la oficina?**
  - **(a) En el mini-PC, en el compose** (recomendada): ve a Canvas directo y se publica como `estado`, con Access. Para Claude en la Mac hace falta un collector (hook → túnel); eso adelanta parte de RF-14.
  - **(b) En la Mac:** Claude local anda sin cambios, pero el bridge tiene que llegar a Canvas por el túnel y la oficina se apaga junto con la laptop.
- **P2. Fork:** ¿creo `maxiar-org/pixel-agents` (fork, ramas `upstream-main` / `integration`)? ¿Y propongo al upstream el ruteo por provider, para no cargar el parche para siempre?
- **P3. Regla de `AGENTS.md`:** ¿el código del Control Center lo hacemos vos y Claude Code, o habilitamos a los agentes para un directorio nuevo (`control-center/`)?
- **P4. RF-02 en el MVP:** con (a), ¿alcanza con observar Claude en la Mac usando Pixel standalone local (dos oficinas) hasta que exista el collector?

## 8. Backlog ajustado

Estado verificado al 2026-12-10, al cerrar el MVP: todos los PRs del Control Center están mergeados y desplegados, con el fork en `bac648c` (parches 1 a 7). Queda solo CC-010, en espera hasta que el uso diario muestre qué hace falta.

| Issue | Objetivo | Cambio respecto del documento | Depende de |
|---|---|---|---|
| CC-001 | Inventario | **Hecho** (§1) | — |
| CC-002 | Baseline + licencias | **Hecho** (§2.1) | — |
| CC-002b | Verificar la licencia de los muebles y de la fuente | **Hecho** 2026-12-10: MIT y OFL (§2.1) | — |
| CC-003 | Spike: fork + provider `openhands` mínimo + bridge Python (`dispatcher/oficina_bridge.py`) contra Canvas real | **Hecho** (§10): `dispatcher/oficina.py` y el parche 1 del fork | — |
| CC-004 | Spike de Claude en la Mac: hooks de Pixel (consentimiento) → oficina; convivencia con los hooks existentes | **Hecho (2026-12-10)**: hooks de Pixel en la Mac de Eduardo y oficina local con `scripts/oficina-local.sh` ([PR #46](https://github.com/maxiar-org/ai-dev-team/pull/46)) | P1 |
| CC-005 | Directories por repo (`/projects/<repo>-*` → área); el nombre del puesto como nombre del agente | **Hecho (2026-12-10)**: áreas por repo en `oficina/layout.json` y `oficina/area-mappings.json` ([PR #43](https://github.com/maxiar-org/ai-dev-team/pull/43)); apodo del puesto como nombre del personaje ([PR #45](https://github.com/maxiar-org/ai-dev-team/pull/45) y parche 3 del fork, desplegado con [#47](https://github.com/maxiar-org/ai-dev-team/pull/47)) | CC-003 |
| CC-006 | GitHub: issue, PR y correlación | **Hecho (2026-12-10)**: correlación disponible en `estado` y tarea visible en el nombre del personaje, por ejemplo `El Code · #11 dev` ([PR #50](https://github.com/maxiar-org/ai-dev-team/pull/50)) | — |
| CC-007 | ADR definitivo + matriz de compatibilidad + sincronización con el parche real | **Hecho (2026-12-10)**: ADR y matriz contrastados con el fork desplegado ([issue #49](https://github.com/maxiar-org/ai-dev-team/issues/49)); la sincronización con un release posterior sigue pendiente de que exista (§6) | CC-003 a CC-005 |
| CC-008 | Servicio `oficina` en el compose (`--no-terminal`, red interna, Access) + enlace en el encabezado de `estado` | **Hecho** 2026-12-10 (PR #38): `oficina.maxiar.dev` | — |
| CC-009 | Inspector: detalle por conversación en `estado` (issue, rama, PR, enlace a Canvas) | **Hecho** 2026-12-10 (PR #40): última herramienta y enlaces en la tarjeta del puesto | — |
| CC-010 | Historial de sesiones e intervenciones con estado propio (SQLite en `dispatcher-state`) | **En espera** (2026-12-10): responder desde la oficina cubre la intervención principal; el historial se decide con el uso | MVP validado |
| CC-011 | Despliegue, observabilidad (contadores del bridge) y rollback (`docs/`) | **Hecho (2026-12-10)**: contadores y logs del bridge, más [La oficina](../src/content/docs/guia/operacion.md#la-oficina) en la guía de operación ([PR #44](https://github.com/maxiar-org/ai-dev-team/pull/44)) | CC-008 |
| CC-012 | Colector entre máquinas + acciones remotas autorizadas | **Hecho (2026-12-10)**: responder desde la oficina ([PR #52](https://github.com/maxiar-org/ai-dev-team/pull/52), [#54](https://github.com/maxiar-org/ai-dev-team/pull/54), [#57](https://github.com/maxiar-org/ai-dev-team/pull/57) y [fork #5](https://github.com/maxiar-org/pixel-agents/pull/5)); colector de la Mac en `colector.maxiar.dev` ([PR #60](https://github.com/maxiar-org/ai-dev-team/pull/60), [#61](https://github.com/maxiar-org/ai-dev-team/pull/61)); sesiones archivadas que se cierran por inactividad ([PR #62](https://github.com/maxiar-org/ai-dev-team/pull/62)); «Needs approval» ([PR #63](https://github.com/maxiar-org/ai-dev-team/pull/63) y [fork #6](https://github.com/maxiar-org/pixel-agents/pull/6)) | MVP validado |
| CC-013 | Robustez del bridge y del dispatcher | **Hecho (2026-12-10)**: el bridge detecta reinicios de la oficina aunque esta arranque después del bridge ([PR #55](https://github.com/maxiar-org/ai-dev-team/pull/55)) y los errores 5xx de GitHub se reintentan antes de escalar ([PR #56](https://github.com/maxiar-org/ai-dev-team/pull/56)) | CC-008 |

## 9. Reproducir el baseline

```bash
mkdir -p ~/eval && cd ~/eval
git clone https://github.com/pixel-agents-hq/pixel-agents.git && cd pixel-agents
git checkout --detach 4dd14d612fd37d89ffbbc977959f572395c4eec8   # v1.6.0
npm ci && npm run build && npm test
# Standalone sin terminal y con HOME aislado (no toca ~/.claude ni ~/.pixel-agents reales)
HOME=$PWD/../home node dist/cli.js --no-terminal --port 3199
curl -s localhost:3199/api/health
```

## 10. Spike CC-003: resultados

**Registro histórico del spike:** los resultados siguientes corresponden a la prueba inicial. El estado desplegado está en la matriz de producción y en el ADR definitivo.

**Fork durante el spike:** https://github.com/maxiar-org/pixel-agents. Ramas `upstream-main` y `integration` en v1.6.0 (`4dd14d6`). Parche 1 en `feature/openhands-provider`, en revisión en el [PR #1](https://github.com/maxiar-org/pixel-agents/pull/1), sin mergear.

**Hallazgo que achica el parche:** el upstream ya tiene una rama de adopción **hooks-only**, sin transcript, pensada para OpenCode/Copilot (`fileWatcher.ts`, `adoptExternalSessionFromHook`). El parche solo agrega:
- el provider `openhands`;
- un handler por provider en `AgentRuntime`, ruteado por `providerId`;
- el cableado en la CLI standalone.

En total, 3 archivos modificados (+~35 líneas) y 2 nuevos (provider y tests). No toca ni el motor, ni `App.tsx`, ni el protocolo AsyncAPI.

**Bridge:** `dispatcher/src/dispatcher/oficina.py` (`python -m dispatcher.oficina`).
- Lee las tareas activas de `state.json`.
- Por cada conversación lee de Canvas `events/search` (`source=agent`, `timestamp__gte`) y `execution_status`.
- Manda a la oficina `SessionStart`, `ToolStart`, `ToolEnd`, `TurnEnd` y `SessionEnd`.
- El `cwd` es `/projects/<repo>`, así el área de la oficina es el proyecto.
- Solo manda el título del tool call (comando o archivo, recortado a 200 caracteres), nunca la salida ni el contenido (RNF-05).
- Si la oficina se reinicia (cambia el PID de `/api/health`), vuelve a presentar las sesiones abiertas.

**Hallazgo de Canvas 1.24:** el filtro `kind=ACPToolCallEvent` de `events/search` devuelve vacío. Se filtra por `source=agent` y por `kind` del lado del bridge.

**Prueba punta a punta** (Mac → túnel SSH → Canvas real del mini-PC):
- Oficina del fork con `--no-terminal`, `HOME` aislado y *Watch All Sessions* activado en `config.json`.
- Un `state.json` armado para el spike apunta a la conversación real `ddaf65c5` (qr-generator, PR 39, ya terminada). Es una **repetición de datos reales**, no actividad en vivo.

| Comprobación | Resultado |
|---|---|
| Adopción | Agente 1, hooks-only, área `qr-generator` |
| Actividad | 69/69 tool calls (los `tool_call_id` únicos de Canvas) → 69 `ToolStart` + 69 `ToolEnd`; `TurnEnd` al final |
| Duplicados entre ciclos | Ninguno (el bridge recuerda los ids de evento; `timestamp__gte` repite el último) |
| Vista sin token | "View only": el personaje está en el escritorio y la tarjeta arriba a la derecha. Con un `ToolStart` de prueba (marcado FIXTURE), la tarjeta pasa a activo |
| Tests | Fork: server 1064/1064 (9 nuevos) y webview 439/439. Dispatcher: 10 tests nuevos en `test_oficina.py`. La suite completa da 341 OK; el único fallo, `test_watchdog.py::test_missing_or_garbage_heartbeat_fails_cleanly`, ya fallaba antes de este cambio |

**Pendientes al terminar el spike, resueltos al 2026-12-10:**
1. Tarea en vivo: confirmada con `agent-playground#9` (§11), después del despliegue de CC-008.
2. Auditoría de `ws`: incorporada como parche 2 del fork.
3. Provider `openhands`: integrado en la rama `integration` que consume producción.
4. ADR definitivo y matriz de compatibilidad: cerrados con CC-007 (issue #49).

### Matriz de compatibilidad en producción

| Componente | Versión |
|---|---|
| Pixel Agents upstream | v1.6.0 `4dd14d6` |
| Fork en producción | `maxiar-org/pixel-agents`, rama `integration`, `bac648c` (`ARG PIXEL_SHA` en `oficina/Dockerfile`) |
| Parches del fork | 1: provider `openhands` y ruteo por `providerId`; 2: auditoría de dependencias (`ws` vulnerable); 3: nombre del agente desde un provider push (`agent_name`); 4: última herramienta para clientes tardíos; 5: responder desde la oficina y correcciones de «Waiting for input»; 6: aprobación pendiente («Needs approval») desde un provider push; 7: los personajes ociosos pasean dentro de su área. Detalle en [docs/fork-patches.md del fork](https://github.com/maxiar-org/pixel-agents/blob/bac648c/docs/fork-patches.md) |
| OpenHands Agent Canvas | 1.24.0 |
| Contrato del bridge | Provider `openhands`, `protocolVersion` 1, 5 eventos (SessionStart, ToolStart, ToolEnd, TurnEnd, SessionEnd) con `agent_name` opcional y `awaiting_input` en `TurnEnd` |
| Acciones | Bridge: `GET /pregunta?session=<id>` y `POST /responder` con `{session, text}`; oficina: `GET /api/actions/question/:agentId` y `POST /api/actions/answer/:agentId` |
| Node | 20 o superior |

El Dockerfile fija el SHA completo `bac648ca2ccd800f5ddde1d624c4aa896a8455d2` y usa Node 22. El contrato del provider declara `protocolVersion` 1; el bridge manda los cinco eventos con `agent_name` opcional y `awaiting_input` en `TurnEnd`, sin incluir `protocolVersion` en cada POST. El colector de la Mac suma un sexto, `PermissionRequest`, sin campos propios.

## 11. Prueba en vivo (2026-12-10)

Tarea de prueba [agent-playground#9](https://github.com/maxiar-org/agent-playground/issues/9) (`countdown.sh`, `size:S`), seguida en la oficina y en `estado` de punta a punta:

| Etapa | Puesto | Duración | En la oficina |
|---|---|---|---|
| dev | codex-senior (El Code) | ~2 min; abrió el PR #10 | Agent 1 entra, se sienta, alterna herramientas y sale con `task_finished` |
| review | claude-senior (El Claudio) | ~1,5 min; aprobó | Agent 2, otro personaje |
| QA | gemini (La Jeni) | ~6 min; aprobó | Agent 3 |

- El bridge pasó 60 herramientas sin errores ni advertencias, y cada sesión cerró con `SessionEnd`.
- El inspector de `estado` mostró "Hace 0 min: Ejecuta: test_countdown.sh…" con los enlaces al issue, la conversación y la oficina.
- **Corregido (PR #41):** cada personaje aparecía unos segundos en reposo antes de su primera herramienta. Canvas muestra `idle` a una conversación recién creada, y el bridge lo tomaba como fin de turno.
- **Hallazgos de la prueba inicial, resueltos en CC-005:**
  - el layout inicial no tenía áreas: se agregaron áreas por repo en el PR #43;
  - el nombre inicial era el directorio (`agent-playground`): el PR #45 y el parche 3 del fork, desplegado con #47, agregaron el apodo del puesto. Se confirmó con la [prueba de apodos agent-playground#11](https://github.com/maxiar-org/agent-playground/issues/11).
