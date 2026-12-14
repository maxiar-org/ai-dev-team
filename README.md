# AI Dev Team

Equipo de agentes de IA (dev y reviewer) que trabaja sobre los repos de `maxiar-org`:
toma issues etiquetados, abre PRs, los revisa con otro modelo y te pide la aprobación final.

- **Diseño:** `docs/superpowers/specs/2026-10-03-ai-dev-team-pilot-design.md`
- **Plan:** `docs/superpowers/plans/2026-10-03-ai-dev-team-pilot.md`

## Cómo funciona

| Tú haces | Qué pasa |
|---|---|
| Pones `agent:dev` en un issue | El dev implementa con TDD y abre un PR. Qué puesto lo toma depende de `size:*`, `kind:architecture` y `needs:images` (ver [Puestos del equipo](#puestos-del-equipo)); `engine:*` lo fuerza |
| — | El dispatcher le pone `agent:review` al PR y lo revisa otro motor: Claude revisa a Codex y a Gemini, Codex revisa a Claude |
| — | Si hay `VEREDICTO: CAMBIOS`, el dev corrige (máximo 2 rondas; se reinician cuando la review aprueba, así un PR que vuelve a review tras un conflicto tiene rondas nuevas) |
| — | Si hay `VEREDICTO: APROBADO`, el PR pasa a **QA** (Gemini; si no hay, Codex), que prueba la app con Playwright: `QA: OK` → te llega un pedido de review; `QA: FALLA` → vuelve al dev |
| Pones `agent:docs` en un issue | El agente de docs (Codex por defecto) actualiza el sitio Starlight del repo y abre un PR |
| Comentas `@openhands ...` en un issue o PR (comentario normal o review del PR; no en comentarios sobre líneas de código) | El dev retoma la tarea con tu instrucción; en un PR, el cambio vuelve a pasar por review y QA antes de llegarte |
| — | Si un PR queda con conflictos con `main` (por ejemplo, después de mergear otro), el dev los resuelve solo (máximo 2 intentos) y el PR vuelve a review y QA |
| Escribes `Depende de #N` en un issue | El dispatcher no lo arranca hasta que el #N se cierre, y lo avisa con un comentario |
| Ves `needs:human` | Un agente necesita una decisión tuya: respóndele con `@openhands ...` |
| Apruebas y mergeas | Solo tú puedes hacerlo; `main` está protegida |

Para ver el trabajo en vivo, abre http://localhost:8000/canvas (pide la `CANVAS_API_KEY`).

Para ver al equipo trabajando, abre la **oficina** https://oficina.maxiar.dev (detrás de Access, solo lectura). Cada conversación activa de Canvas aparece como un personaje en el área de su proyecto. Es [Pixel Agents](https://github.com/maxiar-org/pixel-agents) (nuestro fork), alimentado por el bridge `dispatcher/oficina.py`; el diseño está en `docs/architecture/`. Si la oficina se cae, el equipo sigue trabajando igual.

Para ver el estado general, usa el **tablero** https://github.com/orgs/maxiar-org/projects/1. El dispatcher agrega cada issue y PR de los repos en `REPOS` y lo mueve de columna según sus labels: Backlog → Listo para agentes → En curso → En review / Necesita a Eduardo. La columna Hecho la pone la automatización nativa del tablero al cerrar o mergear.

## Puestos del equipo

El dispatcher trabaja por **puestos**. Un puesto es una cuenta de un motor y corre **una tarea a la vez**: varios puestos trabajan en paralelo. Se configuran en `.env`:

```
SLOTS=claude-senior:claude:senior,codex-senior:codex:senior,gemini:gemini:senior   # nombre:motor:nivel
SLOT_COST_CLAUDE_SENIOR=100      # costo fijo mensual en USD, para el presupuesto
SLOT_LABEL_CLAUDE_SENIOR="*El Claudio*: Claude Max 5x · arquitectura"   # opcional, pantalla de estado; *texto* en negrita
LIMIT_TZ=UTC                     # zona en la que Codex escribe "try again at …": la del contenedor de Canvas
GEMINI_IMAGE_USD=0.04
```
Sin `SLOTS` hay un puesto por motor (`claude` y `codex`). Para sumar un puesto, agregalo a `SLOTS` y su `SLOT_COST_<PUESTO>` al servicio `dispatcher` del compose. Dos puestos del mismo motor todavía no se admiten: necesitan credenciales separadas (fase 5a, sección 2.1 del spec).

**Quién toma cada tarea** (spec `docs/superpowers/specs/2026-10-12-fase-5a-equipo-por-puestos-design.md`):

| Tarea | Preferido | Respaldo | ¿Espera al preferido? |
|---|---|---|---|
| Dev con `kind:architecture` o `size:L` | Claude | Codex | Sí; pasa al respaldo si el preferido está sin cupo por más de 2 h |
| Dev `size:S` o `size:M` (sin `size:*` cuenta como M) | Codex | Gemini, Claude | Sí |
| Dev con `needs:images` | Codex | Gemini | Sí |
| Review | Otro motor que el del dev | Cualquier otro motor que no sea el del dev | No |
| QA | Gemini | Codex, Claude | No |
| Fix | El motor que programó | Cualquiera | No |
| Docs | Codex | Gemini, Claude | No |

- **Forzar un motor:** `engine:*` en el issue lo fuerza, y sin respaldo.
- **Prioridad:** con un puesto libre, el dispatcher toma primero los comentarios `@openhands`, después los conflictos, fix, review, QA y, por último, dev y docs nuevos. La idea es terminar antes de empezar.

**Límite de uso:** si una conversación termina con un mensaje de límite (`usage limit`, `session limit`, `RESOURCE_EXHAUSTED`):
- el puesto queda **sin cupo** hasta la hora de reinicio más 5 minutos (1 hora si el mensaje no la dice);
- la tarea **vuelve a la fila** con su label, sin `needs:human` y sin contar una ronda;
- un solo comentario lo avisa;
- nunca se le asigna una tarea a un puesto sin cupo.

**Métricas:**
- `pilot/metrics.csv` suma las columnas `puesto` e `imagenes_gemini`;
- `pilot/limits.csv` registra cada corte;
- `dispatcher.team_report` calcula el consumo por puesto y las alertas de presupuesto (subir o bajar de nivel, retrabajo alto), que muestra la pantalla de estado.

## Arrancar

```bash
cp .env.example .env        # completar (ver Credenciales)
docker compose up -d --build
docker compose logs -f dispatcher
```

## Credenciales

- **Claude (cuenta Pro del piloto):**
  1. En una ventana de incógnito, con sesión iniciada **solo** en la cuenta Pro, ejecuta:
     `docker run --rm -it node:24-slim sh -c "apt-get update -qq >/dev/null && apt-get install -y -qq ca-certificates >/dev/null && npm i -g @anthropic-ai/claude-code >/dev/null && claude setup-token"`
  2. Abre la URL que imprime en esa ventana.
  3. El navegador muestra un **código**: pégalo de vuelta en la terminal.
  4. La terminal imprime el token final (`sk-ant-oat01-…`). Ese va en `CLAUDE_CODE_OAUTH_TOKEN`. Dura 1 año.
- **Codex (ChatGPT):**
  1. Habilita el login por código de dispositivo en la configuración de seguridad de ChatGPT.
  2. Ejecuta (la imagen slim no trae certificados raíz, por eso se instala `ca-certificates`):
     `docker run --rm -it -v "$PWD:/out" node:24-slim sh -c "apt-get update -qq >/dev/null && apt-get install -y -qq ca-certificates >/dev/null && npm i -g @openai/codex >/dev/null && codex login --device-auth && node -e 'process.stdout.write(JSON.stringify(require(\"/root/.codex/auth.json\")))' > /out/codex_auth.json"`
  3. Copia el contenido de `codex_auth.json` en `CODEX_AUTH_JSON` y borra el archivo: `rm codex_auth.json`.
- **Respaldo pagado (API de Anthropic, tope USD 100):**
  1. Agrega `ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY}` al servicio `canvas` del compose.
  2. Agrega la clave en `.env` **y vacía** `CLAUDE_CODE_OAUTH_TOKEN`.
  3. Ejecuta `docker compose up -d`.

## Operación

- **Métricas:** `pilot/metrics.csv`.
- **Resumen:** `docker compose run --rm dispatcher report`.
- **Agregar un proyecto:**
  1. Ejecuta `scripts/sync-labels.sh maxiar-org/<repo>`.
  2. Copia `github/ISSUE_TEMPLATE/agent-task.md` a `.github/ISSUE_TEMPLATE/` del repo.
  3. Agrega el repo a `REPOS` en `.env`.
  4. Ejecuta `docker compose up -d`.
- **Una tarea quedó trabada en `agent:working`:** revisa la conversación en Canvas. Si hace falta, quita el label a mano y borra la tarea de `state.json`: `docker compose exec dispatcher sh`, archivo `/state/state.json`.

## Problemas conocidos

- **Codex deja de autenticar:** el login vive en el volumen `codex-home` y se crea desde `CODEX_AUTH_JSON` solo la primera vez. Para usar un login nuevo: actualiza `.env`, ejecuta `docker compose down`, luego `docker volume rm ai-dev-team_codex-home`, y por último `docker compose up -d`.
- **En Linux, `./pilot` tiene que poder escribirlo el dispatcher (UID 10001) y el usuario `aidev`:** `sudo chown -R 10001:$(id -g aidev) pilot && sudo chmod 2775 pilot && sudo chmod 664 pilot/*`.

## Mini-PC y operador

Todo corre en Docker Compose en la mini-PC. En el host solo está Docker.

- **Entrar:** `ssh ubuntu-labs`, después `sudo -iu aidev`, y `cd /opt/ai-dev-team`.
- **Estado de todo:** https://estado.maxiar.dev (Access). Arriba, qué espera de vos y en qué orden mergear; después el equipo por puesto, los proyectos por etapa, los despliegues y credenciales, y el consumo y presupuesto. Se actualiza cada minuto, sin LLM (servicio `estado`). El botón **"Pedir resumen"** le pide al operador (con `claude -p` y tu cuenta personal) qué pasó desde el resumen anterior y qué hacer y por qué; tarda de 1 a 3 minutos y los resúmenes quedan en `~/resumenes` del volumen `operador-home`.

  **Pantalla (fase 5b):** te esperan, equipo por puesto (estado, franja de 24 h, consumo), proyectos por etapa con la épica en curso y enlaces al repo, sus vistas de GitHub Projects y sus sitios, despliegues y credenciales, consumo y presupuesto (`?rango=7` o `?rango=30`, también por proyecto) y el resumen del operador. `GET /api/estado` devuelve los mismos datos en JSON (detrás de Access).

  Variables del servicio `estado`, además de las de siempre: `SLOTS`, `SLOT_COST_<PUESTO>`, `SLOT_LABEL_<PUESTO>` (la línea de plan bajo el nombre del puesto), `GEMINI_IMAGE_USD`, `LIMITS_PATH`, `ESTADO_TZ` (zona de las horas que se muestran, por defecto `America/Argentina/Buenos_Aires`) y `HEALTH_LINKS` (`canvas=https://…,coolify=https://…`: a dónde llevan las píldoras de salud).

  Costo por proyecto: el fijo de cada puesto se reparte según los minutos que trabajó en cada proyecto en el rango, más las imágenes de sus tareas; el fijo de un puesto sin trabajo queda en "sin asignar".

  **Métricas:** https://estado.maxiar.dev/metricas (botón «Ver métricas» en consumo), con `?rango=7|30|90` (30 por defecto) y `&proyecto=<repo>`; `GET /api/metricas` devuelve lo mismo en JSON. Por issue terminado (un PR de agente mergeado con `Closes #N`): tiempo desde la primera conversación hasta el merge, espera tuya (desde que terminó el último agente hasta el merge), retrabajo (`VEREDICTO: CAMBIOS`, `QA: FALLA` o un pedido tuyo con `@openhands`), costo real y costo equivalente en API, desglosado por el motor que programó y por semana. Diseño: `docs/superpowers/specs/2026-12-13-tablero-metricas-design.md`.

  Para revisar el diseño sin la mini-PC: `cd dispatcher && uv run python ../scripts/estado-demo.py /tmp/estado` y abrir los HTML.
- **Ver a los agentes:** https://canvas.maxiar.dev (login de Cloudflare Access con tu email).
- **Hablar con el operador:** en la app de Claude o en claude.ai/code, abre la sesión de Remote Control **"operador"**. Es Claude Code corriendo en la mini-PC, con el conocimiento de `CLAUDE.md` y los skills `/estado` y `/desplegar`.
- **Primer login del operador:** `docker compose exec -it operador claude` (login por código con tu cuenta personal) y después `docker compose restart operador`. Para `gh`: `docker compose exec -it operador gh auth login` y luego `docker compose exec -it operador gh auth refresh -s read:project` (para leer el tablero).
- **Instrucciones del operador:** viven en `operador/claude/` (`CLAUDE.md` y skills) y se copian a su HOME cada vez que arranca. No van en la raíz del repo, para que no las lean los agentes.
- **Alertas:** el `watchdog` abre issues `[ops]` en `ai-dev-team` si se cae Canvas, el dispatcher, el túnel o el disco pasa el 85 %, y los cierra solo cuando se recuperan. También avisa 14 días antes de que venzan los tokens (`GITHUB_TOKEN_EXPIRES`, `CLAUDE_TOKEN_EXPIRES`).
- **Mudar a otra máquina:** instalar Docker, copiar el repo **exactamente en `/opt/ai-dev-team`**, el `.env` y los volúmenes, y ejecutar `docker compose up -d`. La ruta es fija porque el operador ejecuta `docker compose` desde su contenedor y el daemon del host resuelve los bind mounts con esa ruta. Después, aplica los permisos de `pilot/` (ver Problemas conocidos).

## Proyectos nuevos y forma de trabajo
Para sumar un proyecto y saber dónde va cada conversación y cada cambio (Claude Code en la Mac, el operador o los agentes), ver **[docs/nuevo-proyecto.md](docs/nuevo-proyecto.md)**. Resumen: las conversaciones se abren siempre desde `ai-dev-team`, con el repo del proyecto como directorio adicional (`.claude/settings.local.json` → `additionalDirectories`).

## Skills para los agentes

**Convención:** las skills van en el repo de cada proyecto, en **`.agents/skills/<skill>/`**, y **`.claude/skills` es un enlace simbólico** a `../.agents/skills`. Así hay una sola copia y la ven los dos motores. Ejemplo: [qr-generator#25](https://github.com/maxiar-org/qr-generator/pull/25).

**Por qué (verificado el 2026-10-09 en nuestro Canvas,** con dos skills señuelo, cada una con una palabra secreta):

| Motor | `.agents/skills` | `.claude/skills` | `.claude/skills` → `../.agents/skills` |
|---|---|---|---|
| Claude (`claude-agent-acp` 0.63, carga `settingSources` user, project y local) | ❌ | ✅ | ✅ |
| Codex (`codex-acp`) | ✅ | ❌ | (no aplica) |

**Cómo instalar una skill nueva** (la instalan Eduardo o Claude Code, siempre por PR al proyecto, **nunca los agentes**):
1. **Leer antes de instalar:** licencia, scripts, si trae hooks y si descarga binarios.
2. **Instalar solo en `.agents/skills/`:**
   - Si es un instalador de terceros, elegir el proveedor genérico o de Codex, a nivel proyecto y sin hooks. Ejemplo: `npx impeccable install --providers=codex --scope=project --no-hooks -y`.
   - Si es una skill suelta (por ejemplo de `anthropics/skills`), copiar su carpeta con `SKILL.md` y `LICENSE`.
3. **Si el proyecto todavía no tiene el enlace,** crearlo con `mkdir -p .claude && ln -s ../.agents/skills .claude/skills`.
4. **No versionar binarios:** sumarlos a `.gitignore`.
5. **Sumar `.agents` y `.claude` a `.dockerignore`,** para que no entren en la imagen de la app.
6. **Documentar en el `AGENTS.md` del proyecto,** en una sección **Skills**: para qué sirve cada una y que los agentes no las modifican.
7. **Hooks:** no por defecto. Se ejecutan solos en el contenedor de Canvas en cada edición, y Codex además exige aprobarlos a mano. Si alguna vez hacen falta, va en un PR aparte y con su propio análisis.

**Re-verificar** cuando se actualice la imagen de Canvas (`claude-agent-acp` o `codex-acp`): las rutas que lee cada motor pueden cambiar. La prueba consiste en armar un workspace en `/projects/_skilltest` con una skill señuelo en cada ruta, abrir una conversación por motor con `CanvasClient.create_conversation`, pedir "listá tus skills, sin usar herramientas" y borrar el workspace al terminar.

## MCP para los agentes

Los MCP servers son herramientas extra que reciben los agentes (Claude y Codex) en cada conversación de Canvas. Hoy son tres, y los reciben todos los agentes en todos los proyectos:

| MCP | Comando | Para qué |
|---|---|---|
| `playwright` | `npx -y @playwright/mcp`, con el Chromium del sistema, headless | QA y capturas: navegar la app, hacer clic y sacar capturas |
| `dart` | `dart mcp-server`, que viene con el SDK de la imagen | Análisis, LSP, pub.dev, errores en tiempo de ejecución, árbol de widgets y hot reload en proyectos Dart y Flutter |
| `image` | `mcp-image-gemini`: envoltorio de `mcp-image@0.20.1` con Gemini (ver `canvas/`) | Generar y editar imágenes con cualquier motor, incluido Claude. **Tiene costo por imagen** y necesita `GEMINI_API_KEY` en `.env` |

**Dónde se configuran:** en **`BASE_MCP_CONFIG`**, en [`dispatcher/src/dispatcher/config.py`](dispatcher/src/dispatcher/config.py).
- El dispatcher los manda en cada `create_conversation`.
- Si en el panel de Canvas hay MCP configurados (Customize → MCP Servers), se suman y reemplazan por nombre.
- **No dependas solo del panel de Canvas:** el 2026-10-09 sus ajustes se reescribieron, la lista de MCP quedó vacía y los agentes trabajaron días sin Playwright sin que nadie lo notara.

**Cómo sumar un MCP nuevo** (lo hacen Eduardo o Claude Code, por PR a `ai-dev-team`):
1. **Evaluarlo antes:**
   - licencia y mantenimiento;
   - a qué accede (red, archivos, cuentas);
   - si necesita secretos o API keys pagas.

   Un MCP con acceso a cuentas personales (correo, Drive, etc.) no va: los agentes leen issues que podría escribir cualquiera.
2. **Que el comando exista en Canvas:**
   - si viene con `npx` o con un SDK que ya está en la imagen, no hace falta nada;
   - si no, se instala en [`canvas/Dockerfile`](canvas/Dockerfile) **con versión fijada**.
3. **Probarlo dentro del contenedor** con [`scripts/mcp-probe.py`](scripts/mcp-probe.py), que hace el handshake y lista las herramientas:
   ```bash
   docker compose cp scripts/mcp-probe.py canvas:/tmp/mcp-probe.py
   docker compose exec -T canvas python3 /tmp/mcp-probe.py <comando> <args...>
   ```
   Mirá también cuánto tarda en arrancar: se lanza en cada conversación.
4. **Sumarlo a `BASE_MCP_CONFIG`:**
   - formato: `{"transport": "stdio", "command": ..., "args": [...], "enabled": true}`;
   - con su test en `dispatcher/tests/test_canvas.py`, donde hay que actualizar el conjunto de nombres esperado.
5. **Secretos:** nunca van en el repo. Van en `/opt/ai-dev-team/.env` y llegan al contenedor `canvas` por `docker-compose.yml`. Verificá con el probe que el proceso del MCP los recibe.
6. **Decirles a los agentes cuándo usarlo:** en `roles/*.md` si es general, o en el `AGENTS.md` del proyecto si es de un proyecto. Las herramientas se llaman `mcp__<nombre>__<herramienta>`.
7. **Desplegar** sin tareas activas:
   ```bash
   git pull
   docker compose up -d --no-deps --build dispatcher
   ```
   Si cambió `canvas/Dockerfile`, recompilar también `canvas`.
8. **Verificar** que una conversación nueva lo recibió. En la mini-PC:
   ```bash
   sudo grep -o '"mcp_config":{.\{0,200\}' /var/lib/docker/volumes/ai-dev-team_canvas-state/_data/agent-canvas/conversations/<id>/base_state.json
   ```
   Para encontrar la conversación más reciente, listá esa carpeta con `ls -t`.
9. **Anotarlo** en la tabla de arriba y en `docs/bitacora.md`.

**Re-verificar** cuando se actualice la imagen de Canvas o el SDK: la versión del MCP de Dart viene con el SDK de Flutter (1.2.0 con Dart 3.13.5).

## Generación de imágenes

**Codex genera imágenes con la suscripción de ChatGPT**, sin API key. Usa la skill de sistema `imagegen` (`~/.codex/skills/.system/imagegen` en Canvas), en modo herramienta integrada (`image_gen`).
- **Verificado el 2026-10-09** en Canvas, con `codex-acp` y `features.apps=false`:
  - salió un PNG de 1254×1254 en unos 2 minutos;
  - `auth_mode: chatgpt`, y `OPENAI_API_KEY` vacía tanto en el entorno como en `auth.json`.
- **Las tareas de imágenes van con `engine:codex`:** Claude no tiene esta herramienta. El issue tiene que pedir **explícitamente** el modo integrado, porque el modo CLI de esa skill usa la API de OpenAI, que se paga aparte.
- **Dónde quedan las imágenes:** Codex las guarda en `$CODEX_HOME/generated_images/`. El agente tiene que copiar las que se eligen dentro del repo, por ejemplo en `assets/branding/`.
- **Consumo:** gasta del límite del plan de ChatGPT. Conviene pedir pocas variantes por issue.
- **Logos e íconos:** el generador produce bitmaps. Pedir un concepto y después pasarlo a SVG, y derivar de ahí el favicon y los íconos de la app. Que no se parezca a marcas de terceros.
- **Imágenes de referencia livianas (aprendido el 2026-10-11 en nikito#4):**
  - con un PNG de 1,2 MB (1254 px) como referencia, `image_gen` falla **siempre** con `http 503 … upstream connect error or disconnect/reset before headers`;
  - la misma imagen en JPG de 768 px (unos 70 KB) funciona;
  - antes de pasar referencias, convertilas a **JPG de hasta 768 px y menos de 300 KB** (Pillow está en el contenedor). El mensaje del 503 parece una caída de OpenAI, pero no lo es.
- **Gemini como segundo generador:** el MCP `image` (`mcp-image` con Gemini, ver [MCP para los agentes](#mcp-para-los-agentes)) sirve con cualquier motor, también Claude.
  - **Cuesta** unos USD 0,04 por imagen a 1024 px (precio de Google al 2026-10-11; para este modelo no hay plan gratuito oficial).
  - **Orden de uso:**
    1. el `image_gen` integrado de Codex, que entra en la suscripción;
    2. Gemini, si Codex no tiene cupo, si su herramienta falla o si la tarea es de Claude.
  - **Mantener el mismo personaje:** pasarle las referencias livianas y usar `maintainCharacterConsistency`.
  - **Dónde quedan las imágenes:** en `/tmp/mcp-image` del contenedor; el agente copia al repo las que se eligen.
  - **La key** va solo en `/opt/ai-dev-team/.env`. El contenedor la guarda en un archivo privado, y no aparece ni en la config de MCP ni en las conversaciones.

## Coolify y previews

Coolify (instalado en `/data/coolify`, con su panel en https://coolify.maxiar.dev detrás de Access) despliega cada proyecto:
- **Versión estable:** `https://<proyecto>.maxiar.dev`, que se redespliega en cada merge a `main`.
- **Previews por PR:** `https://<proyecto>-pr-N.maxiar.dev`, detrás de Access. Se crean al abrir el PR y se borran al cerrarlo.

**Sumar un proyecto:**
1. En Coolify, crea la aplicación desde la GitHub App, con el build pack Dockerfile o Docker Compose.
2. Ponle el dominio `http://<p>.maxiar.dev` y activa Preview Deployments con la URL `http://<p>-pr-{{pr_id}}.maxiar.dev`.
3. Si el comodín general de Access no cubre el proyecto, crea en Cloudflare Access la aplicación `<p>-pr-*.maxiar.dev`.

**Reglas aprendidas en la prueba acotada (fase 4b):**
- **Servicios en previews de compose:** Coolify los renombra a `<servicio>-pr-N`. La interpolación del compose (`${...}`) **no** ve el nombre nuevo, así que la app tiene que leer en tiempo de ejecución las variables que inyecta Coolify, `SERVICE_NAME_<SERVICIO>` (por ejemplo `SERVICE_NAME_POSTGRES`), con el nombre normal como valor por defecto. Ejemplo en `maxiar-org/preview-lab` (`app.py`).
- **Autores de PRs:** Coolify solo despliega previews de PRs cuyo autor figura como `OWNER`, `MEMBER` o `COLLABORATOR`. La membresía en `maxiar-org` de Eduardo y del bot tiene que ser **pública**; si no, los PRs se ignoran sin dejar error.
- **Access:** no acepta dos comodines en un nombre (`*-pr-*`), así que se crea una aplicación de Access por proyecto: `<p>-pr-*`.
- **Puertos de Coolify:** se definen en `/data/coolify/source/docker-compose.custom.yml` (Coolify lo incluye en cada actualización) y en `/data/coolify/proxy/docker-compose.yml` (proxy en `127.0.0.1`).

**Mudanza:** copia `/data/coolify` a la máquina nueva y corre el instalador oficial; los puertos de Coolify van solo en `127.0.0.1`.

