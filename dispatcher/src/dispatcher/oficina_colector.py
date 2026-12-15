"""Colector: las sesiones de Claude de la Mac de Eduardo en la oficina del mini-PC (CC-012).

Un servidor HTTP chico en un hilo del bridge, en la red `publico` (cloudflared llega por
colector.maxiar.dev, detrás de un service token de Access). El hook de la Mac
(scripts/oficina-colector.py) ya manda los eventos en el protocolo del provider `openhands`; acá se
validan, se limpian y se reenvían a la oficina con el token de Pixel, que nunca sale del mini-PC.

Solo se aceptan sesiones `mac-*`: el colector no puede tocar las conversaciones del equipo.

Archivar o cerrar una sesión desde la app de Claude no dispara `SessionEnd`: el personaje quedaría para
siempre. Por eso una sesión sin eventos por `idle` segundos se cierra sola ("inactiva"); si después vuelve a
mandar algo, se la presenta de nuevo con un `SessionStart` en la carpeta de siempre (el hook manda `cwd` en
cada evento, y acá solo se usa para eso). Lo mismo cuando la oficina se reinicia.
Diseño: docs/superpowers/specs/2026-12-10-oficina-colector-design.md
"""

from __future__ import annotations

import hmac
import json
import logging
import threading
import time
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
    "PermissionRequest": {},
    "SessionEnd": {"reason": 40},
}
COMMON = {"agent_name": 40}
IDLE_SECONDS = 8 * 3600  # una sesión abierta y quieta se ve durante el día de trabajo
FORGET_SECONDS = 24 * 3600  # una sesión cerrada por inactividad se recuerda un día, por si vuelve
DEFAULT_CWD = CWD_PREFIX + "claude"


class Session:
    def __init__(self, cwd: str, now: float):
        self.cwd, self.seen, self.live, self.agent_name = cwd, now, False, ""


class Colector:
    def __init__(self, send: Callable[[dict[str, Any]], None], clock: Callable[[], float] = time.monotonic,
                 idle: float = IDLE_SECONDS):
        self.send, self.clock, self.idle = send, clock, idle
        self.sessions: dict[str, Session] = {}
        self.lock = threading.Lock()  # el servidor es multihilo y expire() corre en el ciclo del bridge
        self.counters = {"recibidos": 0, "rechazados": 0, "inactivas": 0}

    def receive(self, raw: Any) -> int:
        event = clean(raw)
        if event is None:
            self.counters["rechazados"] += 1
            return 400
        self.counters["recibidos"] += 1
        sid, name, now = event["session_id"], event["hook_event_name"], self.clock()
        cwd = raw.get("cwd") if isinstance(raw.get("cwd"), str) and raw["cwd"].startswith(CWD_PREFIX) else None
        with self.lock:
            session = self.sessions.get(sid)
            if name == "SessionEnd":
                self.sessions.pop(sid, None)
                if session is None or not session.live:
                    return 202  # ya la había cerrado por inactividad
                self.send(event)
                return 202
            if session is None:
                session = self.sessions[sid] = Session(cwd or DEFAULT_CWD, now)
            elif cwd:
                session.cwd = cwd[:120]
            session.seen = now
            session.agent_name = event.get("agent_name", session.agent_name)
            if name == "SessionStart":
                session.live = True
            elif not session.live:
                self.send(self._start(sid, session))  # volvió (o la oficina se reinició): se presenta de nuevo
                session.live = True
            self.send(event)
        return 202

    def _start(self, sid: str, session: Session) -> dict[str, Any]:
        event = {"hook_event_name": "SessionStart", "session_id": sid, "cwd": session.cwd}
        if session.agent_name:
            event["agent_name"] = session.agent_name
        return event

    def expire(self) -> None:
        """Cierra las sesiones sin eventos hace rato: archivarlas en la app de Claude no avisa."""
        now = self.clock()
        with self.lock:
            for sid, session in list(self.sessions.items()):
                if session.live and now - session.seen >= self.idle:
                    session.live = False
                    self.counters["inactivas"] += 1
                    self.send({"hook_event_name": "SessionEnd", "session_id": sid, "reason": "inactiva"})
                elif not session.live and now - session.seen >= FORGET_SECONDS:
                    del self.sessions[sid]

    def office_restarted(self) -> None:
        """La oficina perdió los personajes: cada sesión se vuelve a presentar con su próximo evento."""
        with self.lock:
            for session in self.sessions.values():
                session.live = False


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
