"""Responder desde la oficina: la única escritura del bridge.

Un servidor HTTP chico, en un hilo del bridge y solo en la red interna `oficina`. La oficina (Pixel) le
reenvía lo que Eduardo escribe en el panel de un personaje que espera respuesta. Acá se publica como
comentario del bot en el issue o el PR y se saca `needs:human`: el dispatcher retoma la tarea solo (ver
`awaiting_answer`). GitHub sigue siendo la fuente de verdad; nada de esto toca Canvas.

Diseño: docs/superpowers/specs/2026-12-10-oficina-responder-design.md
"""

from __future__ import annotations

import hmac
import json
import logging
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .models import LABEL_HUMAN

log = logging.getLogger("oficina")

MAX_TEXT = 4000
MAX_BODY = 16_384


class Acciones:
    def __init__(self, tracked: Mapping[str, Any], github, org: str, bot_login: str):
        self.tracked, self.github, self.org, self.bot_login = tracked, github, org, bot_login

    def _waiting(self, session: str) -> tuple[str, int] | None:
        t = self.tracked.get(session)
        if t is None or not t.waiting:
            return None
        repo, _, number = t.key.rpartition("#")
        return (repo, int(number)) if repo and number.isdigit() else None

    def _url(self, repo: str, number: int) -> str:
        return f"https://github.com/{self.org}/{repo}/issues/{number}"  # GitHub redirige a /pull/ si es un PR

    def question(self, session: str) -> tuple[int, dict[str, Any]]:
        item = self._waiting(session)
        if item is None:
            return 404, {"error": "Esta sesión no espera respuesta"}
        repo, number = item
        return 200, {"key": f"{repo}#{number}", "url": self._url(repo, number),
                     "question": self.github.last_comment_by(repo, number, self.bot_login) or ""}

    def answer(self, session: str, text: str) -> tuple[int, dict[str, Any]]:
        item = self._waiting(session)
        if item is None:
            return 404, {"error": "Esta sesión no espera respuesta"}
        text = (text or "").strip()
        if not text or len(text) > MAX_TEXT:
            return 400, {"error": f"La respuesta tiene que tener entre 1 y {MAX_TEXT} caracteres"}
        repo, number = item
        if LABEL_HUMAN not in self.github.get_labels(repo, number):
            return 409, {"error": "Ya se respondió (falta needs:human)"}
        quoted = "\n".join(f"> {line}" if line else ">" for line in text.splitlines())
        self.github.comment(repo, number, f"**Respuesta de Eduardo** (desde la oficina):\n\n{quoted}")
        self.github.remove_label(repo, number, LABEL_HUMAN)
        log.info("Respuesta desde la oficina en %s#%d", repo, number)
        return 200, {"url": self._url(repo, number)}


def serve(acciones: Acciones, token: str, host: str, port: int) -> ThreadingHTTPServer:
    if not token:
        raise ValueError("Sin OFICINA_ACCIONES_TOKEN no se puede escribir desde la oficina")

    class Handler(BaseHTTPRequestHandler):
        def _authorized(self) -> bool:
            got = self.headers.get("Authorization", "")
            return hmac.compare_digest(got.encode(), f"Bearer {token}".encode())

        def _reply(self, status: int, body: dict[str, Any]) -> None:
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            if not self._authorized():
                return self._reply(401, {"error": "Sin autorización"})
            url = urlparse(self.path)
            if url.path != "/pregunta":
                return self._reply(404, {"error": "No existe"})
            session = parse_qs(url.query).get("session", [""])[0]
            self._safely(lambda: acciones.question(session))

        def do_POST(self):  # noqa: N802
            if not self._authorized():
                return self._reply(401, {"error": "Sin autorización"})
            if urlparse(self.path).path != "/responder":
                return self._reply(404, {"error": "No existe"})
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                return self._reply(400, {"error": "Cuerpo inválido"})
            try:
                body = json.loads(self.rfile.read(length))
                session, text = str(body["session"]), str(body["text"])
            except (ValueError, KeyError, TypeError):
                return self._reply(400, {"error": "Cuerpo inválido"})
            self._safely(lambda: acciones.answer(session, text))

        def _safely(self, action) -> None:
            try:
                status, body = action()
            except Exception:
                log.exception("Falló una acción de la oficina")
                status, body = 502, {"error": "GitHub no respondió; probá de nuevo"}
            self._reply(status, body)

        def log_message(self, fmt, *args):  # el texto de Eduardo no va a los logs
            return

    return ThreadingHTTPServer((host, port), Handler)
