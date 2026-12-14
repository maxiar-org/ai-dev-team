# Bitácora del piloto

## 2026-10-03 y 04: configuración de GitHub
- Bot `maxiar-ai-dev-team-bot` creado, miembro de `maxiar-org` y colaborador con permiso de escritura en los repos.
- Token fine-grained con 90 días de vigencia. Vence aproximadamente el 2027-01-01; confirmar la fecha exacta en GitHub y renovarlo antes.
- Repos públicos `ai-dev-team` y `agent-playground`, con `main` protegida (exige PR y la aprobación de Eduardo).
- La organización exige aprobar los tokens fine-grained. Mientras el token estuvo pendiente de aprobación, solo podía leer, y el primer intento falló con 403.

## 2026-10-04: paso 0 (verificación de punta a punta)

| # | Comprobación del spec | Resultado |
|---|---|---|
| 1 | Canvas en `localhost:8000` | ✅ |
| 2 | Claude (Pro) y Codex (ChatGPT) por ACP; `flutter` y `gh` dentro de Canvas | ✅ |
| 3 | El bot clona el repo, crea la rama y abre el PR | ✅ |
| 4 | Issue → PR → review con el otro motor → métricas | ✅ issue #1 → PR #2 → `VEREDICTO: APROBADO` |
| 5 | El bot no puede mergear | ✅ no es admin; merge bloqueado sin la aprobación de Eduardo |

Tiempos: dev (Codex) 2,1 min, review (Claude) 1,1 min, unos 4,5 min en total desde el label hasta el pedido de review.

### Problemas encontrados y corregidos
- **API de Canvas abierta:** el entrypoint no exporta `OH_SESSION_API_KEYS_0` cuando se define `LOCAL_BACKEND_API_KEY`, así que la API aceptaba pedidos sin clave. Se agregó al compose; ahora responde 401 sin clave.
- **Login de Codex:** Canvas no lee `CODEX_AUTH_JSON` del entorno, solo como secreto de conversación o como `~/.codex/auth.json`. Se agregó `init-credentials.sh` y el volumen `codex-home`.
- **Certificados:** la imagen `node:22-slim` no trae `ca-certificates`, y los logins de Codex y Claude fallaban sin ellos.
- **Token de Claude:** se había pegado el código del navegador en lugar del token `sk-ant-oat01-…`.
- **Shell de login:** `flutter` no estaba en el PATH. Se agregaron symlinks en `/usr/local/bin`.

### Limitaciones de las métricas
- Para Codex, Canvas reporta costo 0 (no tiene precios para el modelo) y muy pocos tokens. El consumo real de Codex hay que mirarlo en la página de uso de ChatGPT.

## Pendiente para la fase 4 (mini-PC)
- **Probar las automatizaciones por eventos de Canvas.** Según https://docs.openhands.dev/enterprise/enterprise-vs-oss, Canvas en una VM las admite "si la VM es accesible", es decir, si GitHub puede llegar a ella desde internet. En self-hosted el camino es un webhook propio, porque el built-in de GitHub requiere la GitHub App y una organización de equipo de OpenHands Cloud. Prueba propuesta: Cloudflare Tunnel hacia Canvas, un webhook de GitHub en `agent-playground` y una automatización que se dispare con un label. Si funciona, el dispatcher recibe los eventos por webhook en lugar de consultar GitHub cada minuto.
- **Complemento visual propio para ai-dev-team.** Una vista de estado y resumen por proyecto: qué está hecho, qué está en curso, qué está bloqueado, qué espera a Eduardo y en qué orden mergear, más las métricas de consumo. Hoy ese resumen lo arma Claude Code cuando Eduardo lo pide, y complementa al Kanban de GitHub Projects. Hay que evaluarlo junto con el approach de eventos.

## Decisiones de arquitectura (2026-10-05)
- **Rol de OpenHands:** se usa solo como runtime de agentes (ejecución ACP con suscripciones, entorno de trabajo, historial de conversaciones y métricas de tokens). La orquestación es propia, en el dispatcher.
- **OpenHands Cloud Individual descartado por ahora:** tiene un límite de 10 conversaciones por día y solo funciona con API key o créditos (pago por uso), sin las suscripciones.

## Fase 4: previews por PR (eje propuesto, 2026-10-05)
Necesidad: probar los entregables visuales sin tener que clonar, compilar ni estar frente a la máquina. Para proyectos futuros, eso incluye el stack completo (app, DB, caché, monitoreo).

| Opción | Resumen | Evaluación |
|---|---|---|
| **A. PaaS self-hosted en la mini-PC (Coolify o Dokploy) + Cloudflare Tunnel** | Preview por PR desde el `docker-compose` completo, en `pr-N.<proyecto>.<dominio>` con HTTPS, que se borra al cerrar el PR | **Recomendada.** Cero código propio y costo cero (solo el dominio). El mismo túnel destraba los eventos de Canvas, y trae su propio panel de despliegues |
| B. Nube con contenedores (Cloud Run, Fly.io, Railway) | El CI arma la imagen, la sube a GHCR y despliega una revisión por PR | No depende del hardware, pero las bases de datos por preview cuestan y hay más configuración |
| C. Runner self-hosted + compose a mano | Igual que A, pero construido a mano | Reinventa lo que A ya trae |

Es una decisión de arquitectura: necesita su propio diseño, spec y plan. Se evalúa junto con los eventos de Canvas y el complemento visual.

Solución temporal para el piloto: `cloudflared tunnel --url` desde la Mac, que da una URL HTTPS `*.trycloudflare.com` sin cuenta y dura mientras corre el comando.

## 2026-10-05: fase 2 cerrada (roles QA y Docs)
- **Flujo nuevo:** dev → reviewer (código) → **QA** (comportamiento, con Playwright y capturas en la rama `qa-evidence`) → Eduardo. Un `QA: FALLA` vuelve al dev. El reviewer y el dev ya no usan el navegador.
- **Rol Docs:** se dispara con `agent:docs` y escribe un sitio Starlight publicado en GitHub Pages. `ai-dev-team` se atiende como repo de solo documentación.
- **Estreno:**
  - `ai-dev-team#1` → PR #2. Docs con Claude en 26 min, review y QA OK a la primera. Publicado en https://maxiar-org.github.io/ai-dev-team/
  - `qr-generator#21` → PR #22. **QA detectó que el diagrama Mermaid era ilegible en el celular** (`QA: FALLA` con medición y captura). Lo corrigió el fix y la segunda ronda dio `QA: OK`. QA también corrió una regresión de WhatsApp e Instagram decodificando los QR. Publicado en https://maxiar-org.github.io/qr-generator/
- **La revisión independiente encontró dos problemas importantes antes del despliegue** (el reviewer bloqueaba el workflow de docs, y los comandos de evidencia de QA eran frágiles en el contenedor compartido). Se corrigieron con tests.
- **Pendientes post-piloto en `qr-generator`:** #8 (impresión directa, `needs:human`), #19 (Place ID automático) y #20 (escanear el QR de Mercado Pago).
- **Siguiente:** fase 4, la migración a la mini-PC.

## 2026-10-08: fase 4a cerrada (migración a la mini-PC, autonomía y operador remoto)
- **Todo corre en Docker Compose en la mini-PC** (`ubuntu-labs`, Ubuntu 26.04, 8 vCPU y 15 GB). En el host solo hay Docker. Servicios: `canvas`, `dispatcher`, `cloudflared`, `watchdog` y `operador`. La Mac ya no corre nada.
- **Acceso:** `canvas.maxiar.dev` por Cloudflare Tunnel, con Access (código por email). **Operador:** Claude Code con Remote Control (sesión "operador") y la cuenta de Eduardo, con `/estado` y `/desplegar`.
- **Criterios de éxito:**

  | # | Criterio | Resultado |
  |---|---|---|
  | 1 | Issue de prueba hasta el pedido de review, desde la mini-PC | ✅ agent-playground#3 → PR #4, QA OK |
  | 2 | Canvas desde el celular | ✅ (después de corregir el email en la política de Access) |
  | 3 | `/estado` desde la app de Claude | ✅ |
  | 4 | Alerta `[ops] dispatcher` en menos de 10 min y cierre automático | ✅ 7 min 40 s; cierre 105 s después de recuperarse |
  | 5 | Todo vuelve solo después de un reinicio | ✅ 5 servicios arriba en menos de 1 min, sin alertas falsas |

- **Problemas encontrados:**
  - `pilot/` sin permisos para el dispatcher en Linux: generó un bucle de cierre con labels yendo y viniendo unos 30 minutos. Se corrigió con permisos y con un fix de código (las métricas ya no traban el cierre). Las métricas de agent-playground#3 y #4 quedaron infladas unos 30 minutos.
  - Intervalo del watchdog: de 5 a 2 minutos, para cumplir los 10 minutos de detección.
  - `docker compose up -d watchdog` también levanta el dispatcher: hay que usar `--no-deps` (anotado para el operador).
  - Los tokens de Cloudflare y de Claude quedaron en el historial de la conversación: conviene rotarlos más adelante.
- **Vencimientos registrados:** token del bot el 2027-01-02 y token de Claude el 2027-10-04. El watchdog avisa 14 días antes.
- **Pendiente:** backups de la VM (`vzdump` en Proxmox).
- **Siguiente:** 4b (Coolify y previews), 4c (eventos de GitHub) y 4d (vista de estado).

## 2026-10-08: fase 4b cerrada (Coolify y previews por PR)
- **Coolify 4.4.2** en `/data/coolify` (segundo proyecto Compose). Panel en `coolify.maxiar.dev`, con Access y bypass para `/webhooks`. Todos sus puertos están en `127.0.0.1` (`docker-compose.custom.yml` más el proxy editado). Las apps se crean por la API de Coolify (`COOLIFY_API_TOKEN` en `.env`).
- **Criterios de éxito:**

  | # | Criterio | Resultado |
  |---|---|---|
  | 1 | Prueba acotada `preview-lab` (compose con app, Postgres y Redis) | ✅ estable en `preview-lab.maxiar.dev`; la preview `preview-lab-pr-1` con su propia base (el contador arrancó en 1 contra 8 en `main`); link en el PR; limpieza en 10 s |
  | 2 | `qr.maxiar.dev` sirve `main` | ✅ |
  | 3 | Previews de `qr-generator` | ✅ `qr-pr-23` en 123 s, con Access, link en el PR y limpieza en 10 s |
  | 4 | Nada de Coolify en la LAN | ✅ |
  | 5 | `[ops] coolify` | ✅ alerta en 147 s; `qr.maxiar.dev` siguió respondiendo 200 con Coolify caído; cierre automático 104 s después de levantarlo |

- **Problemas encontrados y resueltos:**
  - El panel de Coolify chocaba con Canvas en el puerto 8000 → pasó al `127.0.0.1:8100` con `docker-compose.custom.yml`.
  - El dominio de Coolify estaba vacío, así que la GitHub App quedó con el webhook apuntando a una URL local → se configuró `https://coolify.maxiar.dev` y se corrigió la URL del webhook en GitHub.
  - **Membresía privada en la organización:** Coolify ignora sin error los PRs cuyo autor no aparece como miembro. La membresía de Eduardo ya es pública; **falta la del bot** (requiere su login web; hay que recuperar su contraseña y activarle el 2FA).
  - **Previews de compose:** los servicios se renombran a `<svc>-pr-N`, y la app tiene que leer `SERVICE_NAME_<SVC>` en tiempo de ejecución (documentado en el README).
  - Access no acepta dos comodines en un nombre → una aplicación de Access por proyecto.
- **Tokens a rotar:** se pegaron en la conversación el `TUNNEL_TOKEN`, el `CLAUDE_CODE_OAUTH_TOKEN` y el `COOLIFY_API_TOKEN`.
- **Siguiente:** 4c (eventos de GitHub) y 4d (vista de estado). QA sobre las previews queda para cuando haya un proyecto con base de datos.

## 2026-10-08: fase 4d cerrada (vista de estado)
- **`estado.maxiar.dev`** (Access): servicio `estado` del compose, con la misma imagen del dispatcher. Junta datos cada 60 s (GitHub, `state.json`, `metrics.csv`, Coolify y los chequeos del watchdog) y arma la página con reglas fijas, sin LLM.
- **Criterios de éxito:**

  | # | Criterio | Resultado |
  |---|---|---|
  | 1 | Abre en el celular detrás de Access, con las cuatro secciones | ✅ la URL pública redirige al login de Access (302); las secciones se ven con datos reales |
  | 2 | PRs para revisar y `needs:human` arriba, con links y orden de merge | ✅ `qr-generator #8` (`needs:human`) arriba, con el último comentario del bot; el orden de merge está cubierto por tests (hoy no hay PRs esperando) |
  | 3 | Se actualiza sola, con datos de menos de 2 minutos | ✅ "actualizado hace 30 a 63 s" |
  | 4 | Una fuente caída no tira la página | ✅ con Coolify apagado: "Despliegues" mostró "sin datos", el chequeo de salud de Coolify dio FALLA y el resto siguió igual; se recuperó solo |
  | 5 | Cero LLM | ✅ |

- **Revisión final:** encontró 7 hallazgos importantes, todos corregidos con tests (202 en total):
  - el PR de un issue que todavía está en dev no aparece como "para revisar";
  - solo `dirty` cuenta como conflicto;
  - el orden de merge y los avisos de archivos se calculan por repo;
  - con GitHub caído nunca dice "Nada pendiente";
  - se pide el detalle solo de los PRs que pueden esperar a Eduardo, para cuidar el límite de la API.
- **Membresía del bot:** Eduardo la hizo pública. Queda pendiente rotar los tokens y activarle el 2FA al bot.
- **Siguiente:** el botón "Resumen del operador" a pedido (opción C), y la fase futura de mejoras.

## 2026-10-09: fase 4e cerrada (resumen del operador a pedido)
- **Botón "Pedir resumen"** en `estado.maxiar.dev`: el operador (`claude -p` con la cuenta de Eduardo) escribe "Qué pasó" desde el resumen anterior y "Qué hacer y por qué". `estado` junta los datos del período sin LLM y los manda por la red interna `resumen`, con token. Los resúmenes quedan en `~/resumenes` del volumen `operador-home`.
- **Criterios de éxito:**

  | # | Criterio | Resultado |
  |---|---|---|
  | 1 | Resumen en 3 minutos o menos, con fecha y período | ✅ unos 30 s; 309 palabras; Eduardo lo encontró "útil y preciso" |
  | 2 | El segundo cubre solo desde el primero | ✅ el segundo cubre desde las 01:03:18Z, la hora del primero |
  | 3 | "generando…" sin permitir otro pedido | ✅ lo cubren tests; además hay una pausa mínima de 120 s |
  | 4 | Con el operador caído, la página sigue | ✅ `estado` muestra el error; el servidor se relanza solo en menos de 8 s (después del arreglo del PR #9) |
  | 5 | Los agentes no llegan; `claude -p` no escribe ni usa `docker` ni lee archivos | ✅ desde Canvas, `estado` y el operador no resuelven ni conectan; el log del filtro muestra bloqueados `docker ps`, la comprobación del `.env`, `echo` y `gh api` |

- **Seguridad:**
  - Una prueba real mostró que `claude -p`, en modo `dontAsk`, aprueba por su cuenta comandos que considera de lectura (`docker ps`). Por eso la lista blanca efectiva es nuestro hook `PreToolUse` (`operador/resumen_guard.py`): solo `gh issue|pr|run` de lectura sobre `maxiar-org`, sin metacaracteres. Cada decisión queda en `~/resumenes/guard.log`.
  - En el uso real, el operador intentó comandos compuestos (`--jq` y `;`), el filtro los bloqueó y siguió con comandos simples.
  - `estado` ahora escucha solo en la red `publico`, compartida con `cloudflared`; la ruta del túnel apunta a `estado-publico:8090`.
- **Problemas encontrados en el despliegue y resueltos:**
  - GitHub exige `is:issue` o `is:pr` en la búsqueda: la de `[ops]` daba 422 (PR #8).
  - `set -e` de `start.sh` cortaba el bucle que relanza el servidor (PR #9).
- **Siguiente:** la fase futura de mejoras.

## 2026-10-09: skills para los agentes
- **Hallazgo:** cada motor lee una sola ruta de skills. Claude (`claude-agent-acp` 0.63) lee `.claude/skills` y Codex (`codex-acp`) lee `.agents/skills`. Con `.claude/skills` como enlace simbólico a `../.agents/skills`, los dos ven la misma copia. Lo verificamos con skills señuelo en Canvas.
- **Convención:** las skills van en el repo del proyecto, se instalan por PR y sin hooks. El procedimiento está en el README ("Skills para los agentes").
- **Primeras skills:** `frontend-design` (Anthropic) e `impeccable` 4.5.1 en qr-generator (qr-generator#25), para un issue de diseño. Son skills pensadas para web, aplicadas a Flutter como experimento.

## 2026-10-09: generación de imágenes
- **Prueba de factibilidad:** Codex en Canvas generó un ícono de 1254×1254 con la skill de sistema `imagegen` en modo herramienta integrada. Usó la suscripción de ChatGPT, sin `OPENAI_API_KEY`.
- **Decisión:** por ahora alcanza con esta capacidad, y las tareas de imágenes van con `engine:codex`. Lo que no cubra (video, volumen o calidad) queda para `mcp-image`, que trabaja con APIs pagas.
- **Primer uso:** el logo de qr-generator, y de ahí el favicon, los íconos de la app y la estructura de app (cabecera, menú, pantalla de carga e instalación en el celular).

## Fase futura de mejoras (backlog)
- **4c, eventos de GitHub por webhook** (en lugar del polling cada 60 s): se posterga por decisión de Eduardo (2026-10-08), porque la latencia actual no molesta. Hay base para hacerlo: el túnel y los webhooks ya funcionan con Coolify.
- **Gemini como tercer motor, para QA y review** (idea de Eduardo, 2026-10-10; para analizar):
  - **Por qué:** hoy el reviewer es "el otro motor" y bloquea a ese motor para programar. Con Gemini en QA y review, Claude y Codex quedan libres para programar. Además, Gemini es fuerte comparando imágenes, útil para la fidelidad a los mockups en nikito.
  - **Por qué no como dev:** la Fase 1 de nikito es casi una cadena de dependencias, y el cuello de botella son las revisiones y los merges de Eduardo. Se reevalúa si aparecen muchas tareas independientes (Fases 2 y 3).
  - **Escalonado:**
    1. Solo QA (`qa_engine` ya es configurable), probado con 3 o 4 PRs de nikito y comparado con el QA actual.
    2. Después, reviewer: `other_engine` hoy es binario y habría que generalizarlo.
  - **Regla:** **las decisiones de arquitectura las toma siempre Claude.**
    - Los ADR los escribe Claude Code al planificar, o van como issues con `engine:claude`.
    - El reviewer y el QA de otro motor no deciden arquitectura: si ven un problema de diseño, marcan `needs:human`.
  - **A verificar:**
    - que Gemini CLI funcione por ACP dentro de Canvas;
    - que el login con la suscripción Gemini Pro persista en el contenedor;
    - que los términos de la suscripción permitan este uso automatizado.
- **Gemini para generar imágenes** (idea de Eduardo, 2026-10-11; para analizar junto con Gemini para QA y review):
  - **El caso:** si la suscripción Gemini Pro incluye generación de imágenes usable desde Gemini CLI (o un MCP) sin API key paga, sería un segundo motor de imágenes además del `image_gen` de Codex. Serviría de respaldo cuando Codex no tiene cupo o su herramienta falla, como pasó con nikito#4 (HTTP 503).
  - **A verificar:**
    - si la generación de imágenes de la app Gemini (Imagen o "Nano Banana") está disponible desde la CLI con el login de la suscripción, o si exige una API key de Google AI Studio o de Vertex, que se pagan aparte;
    - los términos de uso para un flujo automatizado.
- **QA sobre las previews desplegadas** (service token de Access), cuando haya un proyecto con base de datos.
- **Resumen del operador, ideas:** un resumen programado (por ejemplo, cada mañana) e historial navegable.
- **Resumen del operador, menores:**
  - el `?error=` muestra texto libre (escapado): conviene usar códigos;
  - un timeout de `claude` puede dejar procesos hijos huérfanos (los recoge `init`);
  - si el alias de red no resuelve al arrancar, se reintenta cada 5 s con trazas en los logs.
- **Vista de estado, menores:**
  - si no hay token de Coolify, "Despliegues" aparece vacía sin explicar por qué;
  - con `take=30`, la preview de un PR abierto hace mucho puede quedar fuera del historial de Coolify;
  - un PR huérfano con `agent:working` aparece como "espera a Eduardo";
  - faltan los estados de CI `action_required` y `neutral`;
  - los logs de httpx en nivel INFO llenan los logs (unas 20 líneas por minuto).
- **Dispatcher, PR mergeado durante una tarea:** si Eduardo mergea un PR mientras corre el fix, la tarea sigue y al terminar le pone `agent:review` a un PR ya cerrado. Pasó con nikito#15 y se resolvió a mano: se reabrió el issue y se abrió el PR #16 desde la misma rama. Conviene detectar el merge y avisar, o abrir el PR de seguimiento solo.
- **Mejoras menores diferidas** de las revisiones de código (ver ledgers y bitácoras de cada fase).

## Fase 5a: equipo por puestos (2026-10-12)

- **Desplegada** (PR #24): el dispatcher corre una tarea por puesto, asigna por rol y `size:*`/`kind:architecture`/`needs:images`, prioriza terminar antes de empezar, y una tarea cortada por límite de uso vuelve a la fila sola.
- **Puestos activos:** `claude-senior` (Max 5x, `CLAUDE_CODE_OAUTH_TOKEN` de `claude setup-token`), `codex-senior` (servicios@falconsoft.cl; hoy Plus, pasa a Pro) y `gemini` (Gemini Pro, login con Google).
- **Prueba de Gemini CLI (tarea 1 del plan):**
  - **Lo que funcionó:** Canvas ya trae Gemini CLI 0.46.0 y lo reconoce como `acp_server: "gemini-cli"`. Una conversación de prueba en nikito leyó `AGENTS.md`, vio los MCP `playwright`, `dart` e `image` y corrió Flutter.
  - **Lección 1, hostname fijo (PR #26):** Gemini CLI cifra su login con una clave derivada de `os.hostname()`. Con el hostname aleatorio de Docker, el login se pierde en cada recreación de Canvas; por eso Canvas usa `hostname: ai-dev-team-canvas`.
  - **Lección 2, el volumen (PR #25):** `~/.gemini` vive en el volumen `gemini-home`.
  - **Para volver a iniciar sesión:** `docker compose exec -it -e NO_BROWSER=true canvas gemini` → "Login with Google". Si quedó un `gemini-credentials.json` ilegible (de otro hostname), hay que borrarlo antes, porque el login nuevo no lo reemplaza.
- **Credenciales:** al `.env` de la mini-PC se pasaron solo las dos credenciales nuevas, con un backup antes. El `.env` local de la Mac tenía `REPOS` desactualizado.
- **Pruebas en vivo (tarea 10), aprobadas:**
  - **De punta a punta:** agent-playground #5 (`size:S`): dev en codex (1,3 min), review en claude (1,3 min), QA en gemini (4,9 min). Cada fila de `metrics.csv` quedó con su puesto.
  - **Respaldo:** con `codex-senior` marcado sin cupo, el dev de agent-playground #7 lo tomó gemini (PR #8 en 2,5 min) y lo revisó claude.
  - **Zona horaria de Codex:** escribe "try again at …" en la zona del contenedor de Canvas, que es UTC. Un corte a las 18:37 UTC decía "10:38 PM", 4 h después. `LIMIT_TZ` pasó a `UTC` (PR #28 y `.env`); con Buenos Aires bloqueaba el puesto unas 3 h de más.
- **Menores diferidos de la review final:** ver el ledger del PR #24.

## Fase 5b: pantalla de estado nueva (2026-10-12)

- **Desplegada** (PR #29): `estado.maxiar.dev` pasa a ser el tablero diseñado en Claude Design (canvas "Estado AI Dev Team"): te esperan, equipo por puesto con franja de 24 h, proyectos por etapa con épica y enlaces (repo, vistas de GitHub Projects, sitios), despliegues y credenciales, consumo y presupuesto en 7 o 30 días (también por proyecto) y el resumen.
- **Sin framework de frontend:** HTML y CSS renderizados en el servidor. El diseño se revisó con capturas de Playwright en claro, oscuro y 390 px contra el canvas (`scripts/estado-demo.py` lo genera con datos de ejemplo).
- **Variables nuevas en el `.env` de la mini-PC:** `HEALTH_LINKS` (Canvas y Coolify) y `SLOT_LABEL_*` con los apodos del equipo: **El Claudio** (claude-senior), **El Code** (codex-senior) y **La Jeni** (gemini). `*texto*` sale en negrita.
- **A tener en cuenta los primeros días:** las filas de `metrics.csv` anteriores a la fase 5a no tienen puesto, así que los gráficos y el costo por proyecto se van llenando desde el 12 de octubre. Mientras tanto, todo el fijo se reparte entre los pocos proyectos con tareas registradas.
- **Regla ruidosa de la fase 5a:** "menos de 20 % de uso → bajar de nivel" se dispara siempre, porque el uso se mide sobre 24 h. Revisarla con dos semanas de datos reales.
- **Menores diferidos de la review final:** vencimientos contados en UTC, conteo de imágenes de puestos ya no configurados, URL de Coolify sin chequeo de esquema, una carrera rara en `/api/estado` mientras se genera un resumen, errores de GraphQL silenciosos, y el gráfico diario por día local contra la ventana móvil de las cifras.

## Control Center, fase 0: la oficina (2026-12-10)

- **Desplegada:** `oficina.maxiar.dev`, detrás de Access con la política "Solo Eduardo", en modo solo lectura. Es Pixel Agents desde el fork [maxiar-org/pixel-agents](https://github.com/maxiar-org/pixel-agents), fijado en `2c2b06c`, sin terminal.
- **Bridge:** el servicio `oficina-bridge` (`dispatcher/oficina.py`) muestra cada conversación activa de Canvas como un personaje en el área de su repo. Solo lee. En `estado` hay un botón "Ver oficina" (`HEALTH_LINKS`).
- **Diseño y decisiones:** `docs/architecture/` (propuesta, informe de descubrimiento y ADR 0001). Los parches del fork están en su `docs/fork-patches.md`: el provider `openhands` y `ws` 8.23.2.
- **Lecciones:**
  - La ruta del túnel tiene que quedar **antes** de `*.maxiar.dev`: gana la primera que coincide. Las rutas nuevas se agregan al final, así que después hay que arrastrarlas.
  - Primero se crea la aplicación de Access y después la ruta, para que el hostname nunca quede expuesto.
  - Para el bridge hubo que reconstruir la imagen del dispatcher (`docker compose build dispatcher`); el contenedor del dispatcher no se recreó.
  - En el contenedor la oficina corre con PID 1: el bridge detecta un reinicio porque baja el uptime.
  - En Canvas 1.24, `events/search?kind=ACPToolCallEvent` devuelve vacío: hay que filtrar por `source=agent`.
- **Inspector en `estado`** (CC-009, PR #40): la tarjeta del puesto que trabaja muestra la última herramienta del agente y enlaces al issue o PR, a la conversación en Canvas y a la oficina.
- **Prueba en vivo:** agent-playground #9 pasó por dev (El Code), review (El Claudio) y QA (La Jeni) en unos 13 minutos. Cada uno se vio en la oficina como un personaje que entra, trabaja y se va. El reposo inicial que apareció al entrar se corrigió en el PR #41. Detalle en `docs/architecture/control-center-discovery.md` §11.
- **Licencias** (CC-002b): los muebles son originales del upstream y quedan bajo el MIT; la fuente está bajo la Open Font License.
- **Pendiente:**
  - CC-005: áreas por repo y nombres de los puestos en la oficina;
  - CC-004: Claude de la Mac, con una oficina local por ahora.

## 2026-12-10: Control Center, cierre de CC-007

- **ADR definitivo y matriz de producción:** [ADR 0001](architecture/adr/0001-control-center-integracion.md) y [backlog del descubrimiento](architecture/control-center-discovery.md#8-backlog-ajustado) actualizados con el issue #49. Fork `integration` fijado en `9891d9d`, con tres parches: provider `openhands`, auditoría de dependencias y apodos por `agent_name`. Confirmado con `agent-playground#9` y `agent-playground#11`.
- **CC-004, CC-005 y CC-011 hechos:** oficina local y hooks en la Mac (#46), áreas por repo (#43), apodos de puestos (#45 y #47), contadores, logs y guía de operación (#44). Resuelve los pendientes de la entrada anterior; CC-010 y CC-012 siguen en P1.
- **Límite conocido:** al conectarte a mitad de una tarea podés ver «Idle» hasta la próxima herramienta. La oficina sigue siendo de solo lectura; las respuestas a `needs:human` van por GitHub.

## 2026-12-10: responder desde la oficina, prueba de punta a punta

En [agent-playground#13](https://github.com/maxiar-org/agent-playground/issues/13), el dev preguntó en qué idioma debía saludar `greet.sh`. Eduardo respondió «ingles por favor» desde la oficina: el bot publicó la respuesta firmada y sacó `needs:human`. La tarea se retomó sola y terminó en el [PR #14 mergeado](https://github.com/maxiar-org/agent-playground/pull/14).

El fork en producción es `6ec9058`, con cinco parches: el 4 resuelve el «Idle» al conectarse tarde y el 5 permite responder desde la oficina. Quedan superadas esas limitaciones de la entrada anterior. Detalles en el [ADR 0001](architecture/adr/0001-control-center-integracion.md) y el [backlog actualizado](architecture/control-center-discovery.md#8-backlog-ajustado).

## 2026-12-10: Control Center, MVP cerrado

- **Hecho:** CC-001 a CC-009 y CC-011 a CC-013. CC-010 (historial) queda en espera hasta que el uso diario muestre qué hace falta. Estado en el [backlog ajustado](architecture/control-center-discovery.md#8-backlog-ajustado).
- **Sesiones de la Mac en la oficina del mini-PC:** un hook de Claude manda cada evento a `colector.maxiar.dev` (Access con *service token*) y `oficina-bridge` lo pasa a la oficina, en el área de cada repo ([#60](https://github.com/maxiar-org/ai-dev-team/pull/60)). Las sesiones archivadas se cierran solas a los 30 minutos sin actividad ([#62](https://github.com/maxiar-org/ai-dev-team/pull/62)) y las que esperan una aprobación muestran «Needs approval» ([#63](https://github.com/maxiar-org/ai-dev-team/pull/63), parche 6 del fork). Cómo activarlo: [La oficina](src/content/docs/guia/operacion.md#la-oficina) en la guía de operación.
- **Lecciones:**
  - Cloudflare bloquea el User-Agent `Python-urllib` con el error 1010: el hook manda el suyo ([#61](https://github.com/maxiar-org/ai-dev-team/pull/61)).
  - Archivar una sesión en la app de Claude no dispara `SessionEnd`; por eso el cierre por inactividad.
  - Claude carga los hooks al abrir la sesión: las sesiones ya abiertas no toman un hook nuevo.
- **Upstream:** se propusieron la corrección de «Waiting for input» ([pixel-agents#512](https://github.com/pixel-agents-hq/pixel-agents/pull/512)) y un provider push genérico ([pixel-agents#513](https://github.com/pixel-agents-hq/pixel-agents/issues/513)). Si los aceptan, el fork se achica.

## 2026-12-11: Canvas 1.24.0 → 1.53.0

- **Por qué:** 29 versiones de atraso, con fixes de seguridad (DNS rebinding y CSWSH en los servidores locales, session key fuera de argv, parches de Debian) y adaptadores ACP más nuevos (agent-server 1.49.6 → 1.68.0). El repo `OpenHands/agent-canvas` está archivado; Canvas ahora sale de `OpenHands/OpenHands`, pero la imagen sigue en `ghcr.io/openhands/agent-canvas`.
- **Compatibilidad comprobada** con un Canvas de prueba en el mini-PC, en la red del stack y llamado desde el contenedor del dispatcher:
  - mismo usuario (`openhands`, 10001), entrypoint, `tini`, `chromium` y variables (`LOCAL_BACKEND_API_KEY`, `OH_SESSION_API_KEYS_0`, `OH_SECRET_KEY`, `AGENT_CANVAS_DISABLE_TELEMETRY`);
  - el nuevo filtro de `Host` acepta `canvas:8000`, y los pedidos sin clave siguen dando 401;
  - con `CanvasClient` se crearon conversaciones de Claude y Gemini: llegaron a `finished`, crearon el archivo, devolvieron la respuesta final y los `ACPToolCallEvent`, y cargaron los MCP `dart` y `playwright`.
- **Cambios observados:**
  - en 1.53 el filtro `kind=ACPToolCallEvent` de `events/search` ya funciona; el workaround por `source=agent` se mantiene porque sigue andando;
  - el esquema de settings pasa de v6 a v10: antes de desplegar hay que respaldar el volumen `canvas-state`, por si hace falta volver a 1.24;
  - la imagen pasa de 8,3 GB a 2,8 GB.
- **Codex no se probó en el Canvas de prueba:** su refresh token rota, y usar una copia del login podía invalidar el de producción. Se prueba después del despliegue.

## 2026-12-13: tablero de métricas

- **Qué:** página `/metricas` en estado.maxiar.dev, con rango de 7, 30 o 90 días y filtro por proyecto. Responde cuánto tarda un issue, cuánto retrabajo hay, cuánto cuesta y cómo rinde cada motor. Sirve para decidir Claude contra Codex y para tener números si el equipo se muestra afuera.
- **Cómo:** sale de `metrics.csv` y de la búsqueda de GitHub que ya hacía `estado`, ahora de 90 días, paginada y con los PRs cerrados sin merge. No usa LLM ni guarda nada nuevo. Diseño en [el spec](superpowers/specs/2026-12-13-tablero-metricas-design.md).
