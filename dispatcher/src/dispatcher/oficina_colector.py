"""Colector: las sesiones de Claude de la Mac de Eduardo en la oficina del mini-PC (CC-012).

Un servidor HTTP chico en un hilo del bridge, en la red `publico` (cloudflared llega por
colector.maxiar.dev, detrás de un service token de Access). El hook de la Mac
(scripts/oficina-colector.py) ya manda los eventos en el protocolo del provider `openhands`; acá se
validan, se limpian y se reenvían a la oficina con el token de Pixel, que nunca sale del mini-PC.

Solo se aceptan sesiones `mac-*`: el colector no puede tocar las conversaciones del equipo.
Diseño: docs/superpowers/specs/2026-12-10-oficina-colector-design.md
"""

from __future__ import annotations

import hmac
import json
import logging
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

log = logging.getLogger("oficina")

SESSION_PREFIX = "mac-"
CWD_PREFIX = "/mac/"
MAX_BODY = 8192
# Los campos de cada evento del protocolo y su largo máximo (None: booleano).
FIELDS: dict[str, dict[str, int | None]] = {
    "SessionStart": {"cwd": 120},
    "ToolStart": {"tool_id": 100, "tool_kind": 20, "title": 60},
    "ToolEnd": {"tool_id": 100},
    "TurnEnd": {"awaiting_input": None},
    "SessionEnd": {"reason": 40},
}
COMMON = {"agent_name": 40}


class Colector:
    def __init__(self, send: Callable[[dict[str, Any]], None]):
        self.send = send
        self.counters = {"recibidos": 0, "rechazados": 0}

    def receive(self, raw: Any) -> int:
        event = clean(raw)
        if event is None:
            self.counters["rechazados"] += 1
            return 400
        self.counters["recibidos"] += 1
        self.send(event)
        return 202


def clean(raw: Any) -> dict[str, Any] | None:
    """El evento con solo los campos conocidos y recortados, o None si no es un evento válido de la Mac."""
    if not isinstance(raw, dict):
        return None
    name, session = raw.get("hook_event_name"), raw.get("session_id")
    if name not in FIELDS or not isinstance(session, str) or not session.startswith(SESSION_PREFIX):
        return None
    event: dict[str, Any] = {"hook_event_name": name, "session_id": session[:120]}
    for field, limit in {**FIELDS[name], **COMMON}.items():
        value = raw.get(field)
        if limit is None:
            event[field] = value is True
        elif isinstance(value, str) and value:
            event[field] = value[:limit]
    if name == "SessionStart" and not str(event.get("cwd", "")).startswith(CWD_PREFIX):
        return None  # el área sale de /mac/<carpeta>: ninguna ruta real de la Mac
    return event


def serve(colector: Colector, token: str, host: str, port: int) -> ThreadingHTTPServer:
    if not token:
        raise ValueError("Sin COLECTOR_TOKEN el colector no arranca")

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status: int) -> None:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self):  # noqa: N802
            got = self.headers.get("Authorization", "")
            if not hmac.compare_digest(got.encode(), f"Bearer {token}".encode()):
                return self._reply(401)
            if self.path != "/eventos":
                return self._reply(404)
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                return self._reply(400)
            try:
                raw = json.loads(self.rfile.read(length))
            except ValueError:
                return self._reply(400)
            try:
                self._reply(colector.receive(raw))
            except Exception:
                log.exception("Falló el colector")
                self._reply(502)

        def log_message(self, fmt, *args):  # un evento por herramienta: no es noticia
            return

    return ThreadingHTTPServer((host, port), Handler)
