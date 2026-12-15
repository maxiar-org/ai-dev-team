#!/usr/bin/env python3
"""Hook de Claude Code en la Mac: manda la sesión a la oficina del mini-PC (CC-012).

Claude Code lo corre en cada evento con el JSON por stdin. Lo traduce al protocolo del provider
`openhands` (el mismo que usa el bridge para el equipo) y lo manda a colector.maxiar.dev en un proceso
aparte: el hook termina enseguida y siempre con código 0, así nunca frena a Claude.

Solo viaja lo de la tabla del spec: tipo de herramienta, un título corto (comando, nombre de archivo,
patrón o host), el nombre de la carpeta y el título de la conversación. Nunca contenidos, salidas ni prompts.

Configuración: ~/.config/oficina-colector.env (0600) con COLECTOR_URL, CF_ACCESS_CLIENT_ID,
CF_ACCESS_CLIENT_SECRET y COLECTOR_TOKEN. Sin ese archivo, no hace nada.
Diseño: docs/superpowers/specs/2026-12-10-oficina-colector-design.md
Instalación: scripts/oficina-colector-install.sh
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

CONFIG = Path.home() / ".config" / "oficina-colector.env"
AGENT_NAME = "Eduardo · Claude"
TITLED_PREFIX = "Claude · "
MAX_NAME = 40  # el largo máximo de agent_name en la oficina (fork, parche 3)
TITLES = Path.home() / ".cache" / "oficina-colector" / "titles"
MAX_TITLE = 60
# Con el User-Agent de urllib, Cloudflare corta el pedido como bot (error 1010) antes de Access.
USER_AGENT = "oficina-colector/1"

KINDS = {
    "Bash": "execute", "Read": "read", "Edit": "edit", "Write": "edit", "MultiEdit": "edit",
    "NotebookEdit": "edit", "Grep": "search", "Glob": "search", "WebFetch": "fetch", "WebSearch": "fetch",
}


def title_for(tool: str, args: dict[str, Any]) -> str:
    """El título corto de la herramienta: nunca contenidos ni salidas."""
    if tool == "Bash":
        text = str(args.get("command") or "").strip().splitlines()[0:1]
        text = text[0] if text else ""
    elif tool in ("Read", "Edit", "Write", "MultiEdit"):
        text = Path(str(args.get("file_path") or "")).name
    elif tool == "NotebookEdit":
        text = Path(str(args.get("notebook_path") or "")).name
    elif tool in ("Grep", "Glob"):
        text = str(args.get("pattern") or "")
    elif tool == "WebFetch":
        text = urlparse(str(args.get("url") or "")).netloc
    elif tool == "WebSearch":
        text = str(args.get("query") or "")
    else:
        text = tool
    return text[:MAX_TITLE]


ASK_TOOL = "AskUserQuestion"


def project_folder(cwd: str) -> str:
    """El nombre del repo de la sesión, que define su área en la oficina.

    Parte del directorio del proyecto (CLAUDE_PROJECT_DIR) o del cwd, y sube hasta la raíz del repo de git:
    una sesión que hizo `cd dispatcher/src` sigue en el área de su repo. Sin repo, la carpeta misma.
    """
    start = Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd or "")
    if not start.name:
        return "claude"
    for folder in (start, *start.parents):
        if (folder / ".git").exists():
            return folder.name or start.name
    return start.name


def transcript_title(path: str) -> str:
    """El título de la sesión en su transcript: el que le puso Eduardo o, si no, el que generó Claude."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return ""
    for kind, field in ((b"custom-title", "customTitle"), (b"ai-title", "aiTitle")):
        found = [m.start() for m in re.finditer(rb'"type":\s*"' + kind + rb'"', data)]
        if not found:
            continue
        end = found[-1]
        start = data.rfind(b"\n", 0, end) + 1
        stop = data.find(b"\n", end)
        try:
            title = json.loads(data[start:stop if stop >= 0 else None]).get(field)
        except ValueError:
            continue
        if isinstance(title, str) and title.strip():
            return " ".join(title.split())
    return ""


def name_for(title: str) -> str:
    """El nombre del personaje: el título de la conversación, para distinguir dos sesiones del mismo repo."""
    if not title:
        return AGENT_NAME
    name = TITLED_PREFIX + title
    return name if len(name) <= MAX_NAME else name[:MAX_NAME - 1].rstrip() + "…"


def session_name(raw: dict[str, Any], cache: Path = TITLES) -> str:
    """El nombre de la sesión. El título se lee del transcript al empezar y al terminar cada turno, y se guarda
    por sesión para los demás eventos: todos tienen que mandar el mismo nombre."""
    sid = str(raw.get("session_id") or "")
    if not sid or "/" in sid:
        return AGENT_NAME
    file = cache / sid
    name = raw.get("hook_event_name")
    if name in ("SessionStart", "Stop") and raw.get("transcript_path"):
        title = transcript_title(str(raw["transcript_path"]))
        if title:
            cache.mkdir(parents=True, exist_ok=True)
            file.write_text(title, encoding="utf-8")
    try:
        return name_for(file.read_text(encoding="utf-8").strip())
    except OSError:
        return AGENT_NAME
    finally:
        if name == "SessionEnd":
            file.unlink(missing_ok=True)


def translate(raw: dict[str, Any], agent_name: str = AGENT_NAME) -> dict[str, Any] | None:
    """El evento de Claude en el protocolo de la oficina, o None si no se manda."""
    name, sid = raw.get("hook_event_name"), raw.get("session_id")
    if not isinstance(sid, str) or not sid:
        return None
    folder = project_folder(str(raw.get("cwd") or ""))
    # cwd va en todos: si el colector cerró la sesión por inactividad, la vuelve a presentar en su área.
    base = {"session_id": f"mac-{sid}", "agent_name": agent_name, "cwd": f"/mac/{folder}"}
    tool_id = str(raw.get("tool_use_id") or f"t-{sid}")
    if name == "SessionStart":
        return {"hook_event_name": "SessionStart", **base}
    if name == "PreToolUse" and raw.get("tool_name") == ASK_TOOL:
        # Una pregunta con opciones: Claude espera la respuesta de Eduardo, no corre una herramienta.
        return {"hook_event_name": "TurnEnd", "awaiting_input": True, **base}
    if name in ("PostToolUse", "PostToolUseFailure") and raw.get("tool_name") == ASK_TOOL:
        return None  # la respuesta llegó; lo próximo que haga Claude lo saca de la espera
    if name == "PreToolUse":
        tool = str(raw.get("tool_name") or "")
        args = raw.get("tool_input") if isinstance(raw.get("tool_input"), dict) else {}
        return {"hook_event_name": "ToolStart", "tool_id": tool_id, "tool_kind": KINDS.get(tool, "other"),
                "title": title_for(tool, args), **base}
    if name in ("PostToolUse", "PostToolUseFailure"):
        return {"hook_event_name": "ToolEnd", "tool_id": tool_id, **base}
    if name == "Stop":
        # En una sesión interactiva, todo turno que termina espera a Eduardo, haya preguntado o no.
        # La notificación idle_prompt no llega en todos los clientes (la extensión de VS Code no la manda).
        return {"hook_event_name": "TurnEnd", "awaiting_input": True, **base}
    if name == "Notification" and raw.get("notification_type") == "idle_prompt":
        return {"hook_event_name": "TurnEnd", "awaiting_input": True, **base}
    if name == "Notification" and raw.get("notification_type") == "permission_prompt":
        # Una herramienta espera que Eduardo la apruebe: el personaje muestra "Needs approval".
        return {"hook_event_name": "PermissionRequest", **base}
    if name == "SessionEnd":
        return {"hook_event_name": "SessionEnd", "reason": str(raw.get("reason") or "exit")[:40], **base}
    return None


def read_config(path: Path = CONFIG) -> dict[str, str]:
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            values[key.strip()] = value.strip().strip('"')
    return values


def post(event: dict[str, Any], cfg: dict[str, str]) -> None:
    req = urllib.request.Request(
        cfg["COLECTOR_URL"].rstrip("/") + "/eventos", data=json.dumps(event).encode(), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT,
                 "Authorization": f"Bearer {cfg['COLECTOR_TOKEN']}",
                 "CF-Access-Client-Id": cfg["CF_ACCESS_CLIENT_ID"],
                 "CF-Access-Client-Secret": cfg["CF_ACCESS_CLIENT_SECRET"]})
    urllib.request.urlopen(req, timeout=3).close()


def follow_up(raw: dict[str, Any], event: dict[str, Any]) -> dict[str, Any] | None:
    """Lo que se manda después del evento, o None.

    Al abrir, retomar o limpiar una sesión, Claude espera a Eduardo. La oficina deja pendiente una sesión
    que solo mandó SessionStart, y sin esto una sesión abierta y quieta no se veía. Al compactar, Claude
    sigue trabajando: no se manda nada.
    """
    if event["hook_event_name"] != "SessionStart" or raw.get("source") == "compact":
        return None
    keep = {k: event[k] for k in ("session_id", "agent_name", "cwd")}
    return {"hook_event_name": "TurnEnd", "awaiting_input": True, **keep}


def main() -> None:
    try:
        raw = json.load(sys.stdin)
        event = translate(raw)
        cfg = read_config()
        if event is None or not all(cfg.get(k) for k in
                                    ("COLECTOR_URL", "COLECTOR_TOKEN", "CF_ACCESS_CLIENT_ID", "CF_ACCESS_CLIENT_SECRET")):
            return
        if os.fork() != 0:
            return  # Claude sigue sin esperar la red
        os.setsid()
        devnull = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(devnull, fd)  # sin esto, Claude esperaría a que se cierre la salida
        try:
            event["agent_name"] = session_name(raw)  # acá, en segundo plano: leer el transcript lleva tiempo
        except Exception:
            pass
        if event["hook_event_name"] == "ToolEnd":
            time.sleep(0.3)  # que no le gane al ToolStart, que va en otro proceso
        try:
            post(event, cfg)
            after = follow_up(raw, event)
            if after:
                post(after, cfg)
        finally:
            os._exit(0)
    except Exception:
        return  # nunca frenar a Claude


if __name__ == "__main__":
    main()
    sys.exit(0)
