---
title: Operación
description: Arrancar con Docker, credenciales, métricas y cómo sumar un proyecto.
sidebar:
  order: 5
---

## Arrancar

```bash
cp .env.example .env        # completar (ver Credenciales)
docker compose up -d --build
docker compose logs -f dispatcher
```

Esto levanta dos servicios: **canvas** (el runtime de agentes, con la UI en `http://localhost:8000/canvas`, pide la
`CANVAS_API_KEY`) y **dispatcher** (el orquestador, sin interfaz propia — se opera por su CLI y por los logs).

## Credenciales

Ninguna credencial se sube al repo: todas van en `.env` (está en `.gitignore`). El `.env.example` tiene la lista
completa de variables; estas son las que requieren un paso manual:

- **Claude (cuenta Pro del piloto):** se genera con `claude setup-token` dentro de un contenedor temporal, iniciando
  sesión en una ventana de incógnito **solo** con la cuenta Pro (nunca una cuenta Max de clientes). El token
  (`sk-ant-oat01-…`) dura un año y va en `CLAUDE_CODE_OAUTH_TOKEN`.
- **Codex (ChatGPT):** se habilita el login por código de dispositivo en la configuración de seguridad de ChatGPT y
  se genera `codex_auth.json` con `codex login --device-auth` dentro de un contenedor temporal. Su contenido (una
  línea) va en `CODEX_AUTH_JSON`, y después se borra el archivo local.
- **Respaldo pagado:** si las suscripciones no alcanzan, se puede agregar `ANTHROPIC_API_KEY` al servicio `canvas`
  del compose y vaciar `CLAUDE_CODE_OAUTH_TOKEN`, con un tope acordado en USD.

Los pasos exactos (comandos de `docker run`, dónde pegar cada token) están en el `README.md` del repo, sección
Credenciales.

## Métricas

Cada tarea terminada agrega una fila a `pilot/metrics.csv`: repo, issue o PR, rol, motor, duración, tokens y costo
estimado. Para ver el resumen:

```bash
docker compose run --rm dispatcher report
```

Imprime tres tablas en Markdown: tareas y costo por motor (con el máximo de tareas en cualquier ventana de 5
horas), cantidad de tareas por resultado (`pr_abierto`, `aprobado`, `qa_ok`, `needs_human`, …) y qué PRs están
mergeados.

El tablero de métricas está en https://estado.maxiar.dev/metricas (o con el botón **Ver métricas** de la sección de
consumo). Se filtra con `?rango=7`, `30` o `90` y `&proyecto=<repo>`, y `/api/metricas` devuelve lo mismo en JSON. Mide
cada issue terminado, es decir, con un PR de agente mergeado que tiene `Closes #N`:

- **Hasta el merge:** desde la primera conversación del issue hasta el merge. El tiempo en Backlog no cuenta.
- **Espera tuya:** desde que terminó el último agente hasta que mergeaste.
- **Retrabajo:** un `VEREDICTO: CAMBIOS`, un `QA: FALLA` o un pedido tuyo con `@openhands`. Si no hubo ninguno, el
  issue cuenta como «sin retrabajo».
- **Costo:** el real (el fijo de cada puesto repartido por minutos) y el equivalente en API, para comparar con lo que
  costaría sin suscripciones.

Todo se desglosa por el motor que programó el issue y por semana.

## Agregar un proyecto nuevo

1. `scripts/sync-labels.sh maxiar-org/<repo>` — crea o actualiza los labels del equipo en ese repo.
2. Copiá `github/ISSUE_TEMPLATE/agent-task.md` a `.github/ISSUE_TEMPLATE/` del repo nuevo.
3. Agregá el repo a `REPOS` en `.env` (separado por coma).
4. `docker compose up -d` para que el dispatcher lo recargue.

Si el repo nuevo es de **solo documentación** (como `ai-dev-team`), agregalo también a `DOCS_ONLY_REPOS`: el
dispatcher no va a dejar arrancar `agent:dev` ahí, solo `agent:docs`.

## Si una tarea queda trabada

Si un issue o PR queda con `agent:working` pero no avanza, revisá la conversación en Canvas. Si hace falta
liberarla a mano: quitá el label en GitHub y borrá la tarea de `state.json`
(`docker compose exec dispatcher sh`, el archivo está en `/state/state.json`).

## La oficina

[oficina.maxiar.dev](https://oficina.maxiar.dev) muestra a cada agente que trabaja como un personaje de
[Pixel Agents](https://github.com/maxiar-org/pixel-agents). La página está detrás de Access, con la política
"Solo Eduardo". Funcionan dos servicios del compose:

```mermaid
flowchart LR
  D[dispatcher] -->|state.json| B[oficina-bridge]
  C[Canvas] -->|eventos de herramientas| B
  M[Claude en la Mac] -->|colector + Access| B
  B -->|hooks openhands| O[oficina]
  O -->|túnel + Access| E[Eduardo]
```

- **`oficina`:** Pixel Agents sin terminal, fijado por SHA en `oficina/Dockerfile`. Guarda su configuración y
  su layout en el volumen `oficina-home`.
- **`oficina-bridge`:** lee las tareas activas y los eventos de Canvas y se los manda a la oficina. Solo lee:
  nunca toca GitHub ni Canvas.

**Qué muestra cada personaje** (pasando el mouse): el apodo del puesto y la tarea (`El Code · #11 dev`), la
última herramienta (`Running: flutter test`) y el repo. Si el agente frenó con una pregunta (`needs:human`), el
personaje se queda sentado con la burbuja **Waiting for input** hasta que respondas en GitHub y saques el label
(ver "Cuando un agente pregunta" en el flujo del equipo).

**Responder desde la oficina:** hacé clic en el personaje que espera. El panel muestra la pregunta del agente, un
enlace al issue y un cuadro para responder. **Answer** publica tu respuesta como comentario del bot ("Respuesta de
Eduardo (desde la oficina)") y saca `needs:human`; el dispatcher retoma la tarea en el ciclo siguiente. Es la única
escritura de la oficina: la hace `oficina-bridge` con el token del bot, y solo funciona con
`OFICINA_ACCIONES_TOKEN` en el `.env` (sin esa variable, la oficina es de solo lectura). El resto (hablarle a una
conversación de Canvas, pausarla) sigue sin existir.

**Cómo ver si anda**:

```bash
docker compose logs --since 1h oficina-bridge   # "Terminó <conv> (<repo>): N herramienta(s)" por tarea
docker compose logs oficina-bridge | grep Contadores   # una vez por hora: enviados y errores
```

Si `send_errors` o `canvas_errors` crecen, revisá que `oficina` y `canvas` estén arriba. El bridge se recupera
solo. Cuando la oficina se reinicia, vuelve a presentarle las conversaciones abiertas.

**Las sesiones de la Mac:** las sesiones de Claude Code de la Mac de Eduardo también aparecen, como
**Claude · *título de la conversación*** (o **Eduardo · Claude** mientras no tiene título), cada una en el área
de su repo. El repo sale de la raíz de git del proyecto, así que una sesión
que entró a una subcarpeta sigue en su área. Los proyectos sin área van a la sala común.
Un hook de Claude manda cada evento a `colector.maxiar.dev`, detrás de Access con un *service token*, y
`oficina-bridge` lo pasa a la oficina. Solo viaja el tipo de herramienta y un título corto (el comando, el nombre
del archivo, el patrón o el host) y el título de la conversación; nunca contenidos ni respuestas. Cuando una herramienta espera que la apruebes,
el personaje muestra **Needs approval** hasta que respondas en la Mac. Cuando Claude termina un turno o te hace
una pregunta con opciones, muestra **Waiting for input**: en una sesión de la Mac, le toca a Eduardo. Para activarlo:

1. En el mini-PC: `COLECTOR_TOKEN` en el `.env` y `docker compose up -d --no-deps oficina-bridge`. Sin esa
   variable, el colector no escucha.
2. En la Mac: `~/.config/oficina-colector.env` (permisos 600) con `COLECTOR_URL=https://colector.maxiar.dev`,
   `COLECTOR_TOKEN`, `CF_ACCESS_CLIENT_ID` y `CF_ACCESS_CLIENT_SECRET`, y después
   `scripts/oficina-colector-install.sh`. El instalador agrega el hook al lado de los de Pixel Agents y guarda una
   copia de `~/.claude/settings.json`. Se saca con `scripts/oficina-colector-install.sh --uninstall`.

Una sesión aparece apenas la abrís o la retomás, en **Waiting for input**, aunque todavía no haya hecho nada.
Archivar o cerrar una sesión desde la app de Claude no avisa a la oficina. Por eso una sesión sin actividad por
8 horas se cierra sola (`COLECTOR_INACTIVA_MIN` en el `.env`, en minutos, cambia el plazo). Si la retomás,
vuelve a aparecer en su área con el próximo evento.

El hook nunca frena a Claude: manda en segundo plano y, si falla, no pasa nada. En el log por hora del bridge,
`colector: {'recibidos': N, 'rechazados': M, 'inactivas': K}` cuenta los eventos y las sesiones cerradas por inactividad; si `rechazados` crece, el hook y el colector no
están de acuerdo en el formato.

**Áreas por repo:** al primer arranque se siembran `oficina/layout.json` y `oficina/area-mappings.json`. Cada
repo tiene su área y su agente se sienta ahí. La **sala común** ocupa todo el ancho de abajo, con 8 escritorios,
y no tiene área: ahí se sientan los proyectos sin área, por ejemplo uno local de la Mac, y los que no entran en
la suya. Un personaje que no trabaja pasea solo dentro de su área, o de la sala común si no tiene (parche 7 del
fork). Por eso todo el piso fuera de la sala común, puertas incluidas, tiene que tener área. Si
`oficina/layout.json` trae un `layoutRevision` mayor que el guardado, al arrancar reemplaza al del volumen. Para
un repo nuevo, pintá su área desde la UI de la oficina (**Layout**, con el token del volumen). Para volver al
layout del repo, borrá `layout.json` del volumen y reiniciá:

```bash
docker compose exec oficina rm /home/node/.pixel-agents/layout.json && docker compose restart oficina
```

**Apagarla (rollback):** `docker compose stop oficina oficina-bridge`. El dispatcher y `estado` no dependen de
ella; solo queda sin respuesta el botón "Ver oficina".

**Actualizar Pixel Agents:** se cambia `PIXEL_SHA` en `oficina/Dockerfile` con un PR, siguiendo
`docs/fork-patches.md` del fork. Después se despliega con
`docker compose build oficina && docker compose up -d --no-deps oficina`.

## Siguiente paso

Para ver qué aprendimos del piloto que dio origen a este equipo, seguí con [Lecciones del piloto](/ai-dev-team/piloto/lecciones/).
