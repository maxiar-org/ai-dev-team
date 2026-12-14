#!/usr/bin/env python3
"""Hook de Claude Code en la Mac: manda la sesión a la oficina del mini-PC (CC-012).

Claude Code lo corre en cada evento con el JSON por stdin. Lo traduce al protocolo del provider
`openhands` (el mismo que usa el bridge para el equipo) y lo manda a colector.maxiar.dev en un proceso
aparte: el hook termina enseguida y siempre con código 0, así nunca frena a Claude.

Solo viaja lo de la tabla del spec: tipo de herramienta, un título corto (comando, nombre de archivo,
patrón o host) y el nombre de la carpeta. Nunca contenidos, salidas ni prompts.

Configuración: ~/.config/oficina-colector.env (0600) con COLECTOR_URL, CF_ACCESS_CLIENT_ID,
CF_ACCESS_CLIENT_SECRET y COLECTOR_TOKEN. Sin ese archivo, no hace nada.
Diseño: docs/superpowers/specs/2026-12-10-oficina-colector-design.md
Instalación: scripts/oficina-colector-install.sh
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

CONFIG = Path.home() / ".config" / "oficina-colector.env"
AGENT_NAME = "Eduardo · Claude"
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


def translate(raw: dict[str, Any]) -> dict[str, Any] | None:
    """El evento de Claude en el protocolo de la oficina, o None si no se manda."""
    name, sid = raw.get("hook_event_name"), raw.get("session_id")
    if not isinstance(sid, str) or not sid:
        return None
    folder = project_folder(str(raw.get("cwd") or ""))
    # cwd va en todos: si el colector cerró la sesión por inactividad, la vuelve a presentar en su área.
    base = {"session_id": f"mac-{sid}", "agent_name": AGENT_NAME, "cwd": f"/mac/{folder}"}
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


def main() -> None:
    try:
        event = translate(json.load(sys.stdin))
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
        if event["hook_event_name"] == "ToolEnd":
            time.sleep(0.3)  # que no le gane al ToolStart, que va en otro proceso
        try:
            post(event, cfg)
        finally:
            os._exit(0)
    except Exception:
        return  # nunca frenar a Claude


if __name__ == "__main__":
    main()
    sys.exit(0)
