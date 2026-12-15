# Colector: las sesiones de Claude de la Mac en la oficina del mini-PC (CC-012)

**Fecha:** 2026-12-10 · **Estado:** decisiones de Eduardo tomadas (todas las sesiones, tipo + título corto, service
token de Access)

## Objetivo

Una sola oficina. Las sesiones de Claude Code de la Mac de Eduardo aparecen en `oficina.maxiar.dev` junto al equipo,
cada una en el área de su repo (por el nombre de la carpeta). Hoy solo se ven en la oficina local de la Mac.

## Flujo

```mermaid
flowchart LR
  C[Claude Code en la Mac] -->|hook: evento por stdin| H[oficina-colector.py]
  H -->|HTTPS + service token de Access + token del colector| A[Cloudflare Access<br/>colector.maxiar.dev]
  A -->|túnel| B[oficina-bridge :8093<br/>red publico]
  B -->|valida y reenvía con el token de Pixel| O[oficina]
```

## Piezas

**Mac: `scripts/oficina-colector.py` (hook de Claude Code).** Lee el evento de stdin, lo traduce al protocolo del
provider `openhands` (el mismo que usa el bridge para el equipo) y lo manda en segundo plano con un timeout de 2 s.
Siempre termina con código 0 y en pocos milisegundos: nunca frena a Claude. Si no hay configuración, no hace nada.

| Hook de Claude | Evento a la oficina |
|---|---|
| `SessionStart` | `SessionStart` con `cwd = /mac/<carpeta>` |
| `PreToolUse` | `ToolStart` con `tool_id = tool_use_id`, `tool_kind` y `title` |
| `PostToolUse`, `PostToolUseFailure` | `ToolEnd` |
| `Stop` | `TurnEnd` |
| `Notification` con `idle_prompt` | `TurnEnd` con `awaiting_input` |
| `SessionEnd` | `SessionEnd` |

- `session_id` = `mac-<id de Claude>`, `agent_name` = `Eduardo · Claude`.
- **Detalle (decisión: tipo + título corto):** `Bash` → `execute` con el comando; `Read` → `read`, `Edit`/`Write`/
  `MultiEdit`/`NotebookEdit` → `edit` con el nombre del archivo (sin la ruta); `Grep`/`Glob` → `search` con el
  patrón; `WebFetch`/`WebSearch` → `fetch` con el host o la búsqueda; el resto → `other` con el nombre de la
  herramienta. Máximo 60 caracteres. Nunca el contenido de archivos, la salida de comandos ni el texto del prompt.
- **Alcance (decisión: todas):** cualquier sesión de la Mac. El área es el nombre de la carpeta: los repos del equipo
  caen en su área y el resto, en un asiento libre.
- Configuración en `~/.config/oficina-colector.env` (0600): `COLECTOR_URL`, `CF_ACCESS_CLIENT_ID`,
  `CF_ACCESS_CLIENT_SECRET`, `COLECTOR_TOKEN`.
- `scripts/oficina-colector-install.sh` agrega los hooks a `~/.claude/settings.json` (con copia de respaldo), sin
  tocar los de Pixel. `--uninstall` los saca.

**Mini-PC: colector en `oficina-bridge` (`dispatcher/oficina_colector.py`).** Un segundo servidor en un hilo del
bridge, en la red `publico` (alias `colector-publico`, puerto 8093): la red por la que cloudflared llega a `estado` y
a la oficina.

- `POST /eventos` con `Authorization: Bearer $COLECTOR_TOKEN`.
- Acepta solo los 5 eventos del protocolo, con `session_id` que empiece con `mac-` y solo los campos conocidos;
  recorta los textos. Lo demás, 400. Así nadie puede hacerse pasar por una conversación del equipo.
- Reenvía a la oficina con el token de Pixel, que nunca sale del mini-PC.
- Contadores en el log horario del bridge (`colector`).

**Cloudflare (lo hace Eduardo).** Un service token; el hostname público `colector.maxiar.dev` en el túnel hacia
`http://colector-publico:8093`; una aplicación de Access para ese hostname con una política *Service Auth* que solo
acepta ese token.

## Seguridad

- Dos llaves: el service token de Access (Cloudflare corta antes del túnel) y el token del colector (lo valida el
  bridge). El token de Pixel queda en el mini-PC.
- El colector solo crea personajes `mac-*`: no puede tocar las sesiones del equipo ni responder preguntas (el panel de
  respuesta solo existe para sesiones que el bridge sigue).
- Lo que sale de la Mac es lo de la tabla: tipo, título corto y nombre de carpeta.

## Fuera de alcance

- Responder o controlar las sesiones de la Mac desde la oficina.
- Otras máquinas o Codex local (el protocolo lo permitiría después).

## Addendum (2026-12-10): sesiones archivadas

En la prueba en vivo, dos sesiones archivadas desde la app de Claude quedaron como personajes: archivar no dispara
`SessionEnd`. El colector ahora recuerda cada sesión (carpeta y último evento):

- Sin eventos por `COLECTOR_INACTIVA_MIN` (30 por defecto), manda `SessionEnd` con `reason: inactiva`.
- Si una sesión cerrada (o desconocida, porque el bridge se reinició) vuelve a mandar algo, primero se presenta de
  nuevo con un `SessionStart` en su carpeta. Para eso el hook manda `cwd` (`/mac/<carpeta>`) en todos los eventos;
  hacia la oficina solo lo lleva `SessionStart`.
- Cuando la oficina se reinicia, el bridge avisa al colector y cada sesión se vuelve a presentar con su próximo evento.
- Una sesión cerrada por inactividad se olvida a las 24 horas.

## Addendum (2026-12-13): título de la conversación, área por repo y sala común

- **Nombre del personaje:** `agent_name` pasa a ser `Claude · <título de la conversación>`, cortado a 40 caracteres (el límite del parche 3 del fork). El título es el que Eduardo le puso a la sesión (`custom-title` en el transcript) o, si no, el que generó Claude (`ai-title`). Sin título, sigue `Eduardo · Claude`. Sirve para distinguir dos sesiones del mismo repo.
- **Qué viaja:** el título es un resumen de la conversación, así que esto amplía la regla de «nunca contenidos». Eduardo lo aprobó el 2026-12-13: va a su oficina, detrás de Access, y solo él la ve. El texto de los prompts, las respuestas y las salidas sigue sin viajar.
- **Cómo se lee:** el hook lee el transcript (`transcript_path`) en `SessionStart` y en cada `Stop`, en el proceso de segundo plano. Guarda el título por sesión en `~/.cache/oficina-colector/titles/` para que todos los eventos manden el mismo nombre, y lo borra en `SessionEnd`.
- **Área por repo:** `cwd = /mac/<repo>`, con la raíz de git del proyecto (`CLAUDE_PROJECT_DIR` o el `cwd`) y no la carpeta actual. Una sesión que entró a una subcarpeta sigue en su área.
- **Sala común:** los proyectos sin área, como uno local de la Mac, se sientan en la sala común del layout: asientos sin área, que la oficina prefiere para los directorios sin área.

## Addendum (2026-12-15): sesiones abiertas y quietas

- **Al abrir, retomar o limpiar una sesión** (`SessionStart` con `source` distinto de `compact`), el hook manda después un `TurnEnd` con `awaiting_input`. La oficina deja pendiente una sesión que solo mandó `SessionStart`, así que una sesión abierta y quieta no se veía. Al compactar, Claude sigue trabajando y no se manda.
- **Inactividad:** el plazo pasa de 30 minutos a 8 horas, para que una sesión que espera a Eduardo se vea durante el día de trabajo. `docker-compose.yml` ahora pasa `COLECTOR_INACTIVA_MIN` al bridge; antes, el valor del `.env` no llegaba.

