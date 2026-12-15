"""Bridge Canvas → oficina (Pixel Agents): muestra las conversaciones del equipo como personajes.

Corre aparte (python -m dispatcher.oficina) y solo lee: las tareas activas de state.json y los
eventos de Canvas. Manda eventos normalizados a POST /api/hooks/openhands de la oficina, el provider
`openhands` del fork maxiar-org/pixel-agents. Si la oficina se cae, el dispatcher no se entera.

La única escritura es opcional (OFICINA_ACCIONES_TOKEN): responder la pregunta de un agente desde la
oficina, en oficina_acciones.py.
"""

from __future__ import annotations

import json
import re
import logging
import os
import socket
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from .config import parse_slot_labels, parse_slots

log = logging.getLogger("oficina")

PROVIDER = "openhands"
TOOL_EVENT = "ACPToolCallEvent"
# Estados de Canvas en los que el agente no está trabajando: la oficina lo muestra en espera.
RESTING = frozenset({"idle", "paused", "finished", "error", "stuck", "waiting_for_confirmation"})
# Estados en los que el agente espera una decisión humana (no la tomamos nunca desde acá).
AWAITING = frozenset({"waiting_for_confirmation"})
OFFICE_DOWN = ("down", None)  # el último /api/health falló


@dataclass
class Tracked:
    """Lo que el bridge ya le contó a la oficina sobre una conversación."""

    cwd: str
    key: str = ""  # el item de la tarea ("nikito#7")
    name: str = ""  # el apodo del puesto ("El Code"): la oficina lo muestra sobre la actividad
    since: str | None = None  # timestamp del último evento leído (Canvas filtra con >=)
    seen: set[str] = field(default_factory=set)  # ids de eventos ya procesados
    open_tools: set[str] = field(default_factory=set)
    resting: bool = False
    tools: int = 0  # herramientas que se le mostraron a la oficina
    waiting: bool = False  # el agente frenó con una pregunta (needs:human): se queda hasta la respuesta


class Bridge:
    def __init__(self, canvas: httpx.Client, office: httpx.Client, state_path: Path,
                 projects_dir: str = "/projects", clock: Callable[[], float] = time.time,
                 slot_names: dict[str, str] | None = None):
        self.canvas, self.office, self.state_path = canvas, office, state_path
        self.slot_names = dict(slot_names or {})
        self.projects_dir = projects_dir.rstrip("/")
        self.clock = clock
        self.tracked: dict[str, Tracked] = {}
        self.awaiting_slot: dict[str, str] = {}  # item → puesto de la pregunta (state.json)
        self.office_seen: tuple[Any, Any] | None = None  # (pid, uptime) del último /api/health
        self.counters = {"sent": 0, "send_errors": 0, "canvas_errors": 0}
        self.on_office_restart: list[Callable[[], None]] = []  # el colector de la Mac

    # ── Oficina ──

    def _send(self, event: dict[str, Any]) -> None:
        t = self.tracked.get(event["session_id"])
        if t and t.name:
            event = {**event, "agent_name": t.name}  # el fork lo toma desde que adopta la sesión
        try:
            resp = self.office.post(f"/api/hooks/{PROVIDER}", json=event)
            resp.raise_for_status()
            self.counters["sent"] += 1
        except httpx.HTTPError as exc:
            self.counters["send_errors"] += 1
            log.warning("La oficina no recibió %s de %s: %s", event["hook_event_name"], event["session_id"][:8], exc)

    def _office_restarted(self) -> bool:
        """True si la oficina arrancó de nuevo desde el último ciclo: hay que volver a presentarle todo.

        En el contenedor el PID es siempre 1: el reinicio se nota porque el uptime baja."""
        try:
            health = self.office.get("/api/health").json()
        except (httpx.HTTPError, ValueError):
            # Caída (o todavía arrancando): lo que se mande ahora se pierde, así que cuando vuelva a
            # responder cuenta como reinicio. Pasó al desplegar: el bridge arrancó antes que la oficina.
            self.office_seen = OFFICE_DOWN
            return False
        pid, uptime = health.get("pid"), health.get("uptime")
        previous = self.office_seen
        self.office_seen = (pid, uptime)
        if previous is OFFICE_DOWN:
            return True
        if previous is None:
            return False
        if pid != previous[0]:
            return True
        return isinstance(uptime, (int, float)) and isinstance(previous[1], (int, float)) and uptime < previous[1]

    # ── Ciclo ──

    def _state(self) -> tuple[dict[str, tuple[str, dict[str, Any]]], dict[str, str]]:
        """Las tareas activas (conversación → (item, tarea)) y las preguntas sin responder (item → rol)."""
        if not self.state_path.exists():
            return {}, {}
        data = json.loads(self.state_path.read_text(encoding="utf-8"))
        active = {t["conversation_id"]: (key, t) for key, t in data.get("active", {}).items()}
        self.awaiting_slot = dict(data.get("awaiting_slot", {}))
        return active, dict(data.get("awaiting_answer", {}))

    def _nickname(self, slot: str) -> str:
        return self.slot_names.get(slot, slot)

    def _ask(self, session_id: str) -> None:
        """La burbuja de "Waiting for input": el agente espera la respuesta de Eduardo en GitHub."""
        self._send({"hook_event_name": "TurnEnd", "session_id": session_id, "awaiting_input": True})

    def run_once(self) -> None:
        active, awaiting = self._state()
        if self._office_restarted():
            log.info("La oficina se reinició: vuelvo a presentar %d conversación(es)", len(self.tracked))
            for conv_id, t in self.tracked.items():
                t.open_tools.clear()
                t.resting = t.waiting
                self._send({"hook_event_name": "SessionStart", "session_id": conv_id, "cwd": t.cwd})
                if t.waiting:
                    self._ask(conv_id)
            for listener in self.on_office_restart:
                listener()

        for conv_id in [c for c in self.tracked if c not in active]:
            t = self.tracked[conv_id]
            if t.key in awaiting:
                if not t.waiting:
                    # Terminó con una pregunta: el personaje se queda, esperando la respuesta.
                    t.waiting = t.resting = True
                    t.open_tools.clear()
                    self._ask(conv_id)
                    log.info("Pregunta %s (%s): espera la respuesta de Eduardo", t.key, conv_id[:8])
                continue
            self._send({"hook_event_name": "SessionEnd", "session_id": conv_id, "reason": "task_finished"})
            self.tracked.pop(conv_id)
            log.info("Terminó %s (%s): %d herramienta(s)", conv_id[:8], t.cwd.rsplit("/", 1)[-1], t.tools)

        for conv_id, (key, task) in active.items():
            if conv_id not in self.tracked:
                # El área de la oficina es el proyecto (repo), no la carpeta de la tarea.
                slot = task.get("slot") or ""
                t = self.tracked[conv_id] = Tracked(cwd=f"{self.projects_dir}/{task['repo']}", key=key,
                                                    name=agent_label(self.slot_names.get(slot, slot), task))
                self._send({"hook_event_name": "SessionStart", "session_id": conv_id, "cwd": t.cwd})

        # Preguntas de antes de que arrancara el bridge: un personaje con el item y el apodo del puesto.
        shown = {t.key for t in self.tracked.values()}
        for key, role in awaiting.items():
            repo, _, number = key.rpartition("#")
            if key in shown or not repo:
                continue
            session_id = f"pregunta-{repo}-{number}"
            name = agent_label(self._nickname(self.awaiting_slot.get(key, "")), {"number": number, "role": role})
            self.tracked[session_id] = Tracked(cwd=f"{self.projects_dir}/{repo}", key=key, waiting=True,
                                               resting=True, name=name)
            self._send({"hook_event_name": "SessionStart", "session_id": session_id, "cwd": f"{self.projects_dir}/{repo}"})
            self._ask(session_id)

        live = [c for c, t in self.tracked.items() if not t.waiting]
        if not live:
            return
        try:
            statuses = self._statuses(live)
        except httpx.HTTPError as exc:
            self.counters["canvas_errors"] += 1
            log.warning("No pude leer el estado de las conversaciones: %s", exc)
            return
        for conv_id, t in self.tracked.items():
            if t.waiting:
                continue
            try:
                self._sync_tools(conv_id, t)
            except httpx.HTTPError as exc:
                self.counters["canvas_errors"] += 1
                log.warning("No pude leer los eventos de %s: %s", conv_id[:8], exc)
                continue
            status = statuses.get(conv_id)
            if status == "idle" and not t.seen:
                continue  # recién creada: Canvas la muestra idle hasta arrancar; no es un fin de turno
            if status in RESTING and not t.resting and not t.open_tools:
                self._send({"hook_event_name": "TurnEnd", "session_id": conv_id,
                            "awaiting_input": status in AWAITING})
                t.resting = True

    def _statuses(self, ids: list[str]) -> dict[str, str]:
        resp = self.canvas.get("/api/conversations", params=[("ids", i) for i in ids])
        resp.raise_for_status()
        return {str(c["id"]).replace("-", ""): str(c.get("execution_status", "")) for c in resp.json() if c}

    def _sync_tools(self, conv_id: str, t: Tracked) -> None:
        page: str | None = None
        while True:
            # Canvas 1.24 no encuentra ACPToolCallEvent con el filtro `kind`: se filtra por fuente y acá.
            params: dict[str, Any] = {"source": "agent", "sort_order": "TIMESTAMP", "limit": 100}
            if t.since:
                params["timestamp__gte"] = t.since
            if page:
                params["page_id"] = page
            resp = self.canvas.get(f"/api/conversations/{conv_id}/events/search", params=params)
            resp.raise_for_status()
            data = resp.json()
            for e in data.get("items", []):
                self._tool_event(conv_id, t, e)
            page = data.get("next_page_id")
            if not page:
                return

    def _tool_event(self, conv_id: str, t: Tracked, e: dict[str, Any]) -> None:
        event_id = e.get("id") or ""
        if event_id in t.seen:
            return  # timestamp__gte vuelve a traer el último evento del ciclo anterior
        t.seen.add(event_id)
        t.since = max(t.since or "", e.get("timestamp") or "") or None
        if e.get("kind") != TOOL_EVENT:
            return
        tool_id, status = e.get("tool_call_id"), e.get("status")
        if not tool_id:
            return
        if status == "in_progress" and tool_id not in t.open_tools:
            self._tool_start(conv_id, t, tool_id, e)
        elif status in ("completed", "failed"):
            if tool_id not in t.open_tools:  # terminó antes de que lo viéramos empezar
                self._tool_start(conv_id, t, tool_id, e)
            self._send({"hook_event_name": "ToolEnd", "session_id": conv_id, "tool_id": tool_id})
            t.open_tools.discard(tool_id)

    def _tool_start(self, conv_id: str, t: Tracked, tool_id: str, e: dict[str, Any]) -> None:
        # Solo el título (la línea de comando o el archivo): nunca la salida ni el contenido.
        self._send({"hook_event_name": "ToolStart", "session_id": conv_id, "tool_id": tool_id,
                    "tool_kind": e.get("tool_kind") or "other", "title": (e.get("title") or "")[:200]})
        t.open_tools.add(tool_id)
        t.resting = False
        t.tools += 1


def agent_label(nickname: str, task: dict[str, Any]) -> str:
    """El nombre del personaje: el apodo del puesto y la tarea, p. ej. "El Code · #11 dev".

    El repo ya lo muestra la oficina (es el área), así que alcanza con el número y el rol.
    """
    if task.get("number") and task.get("role"):
        return f"{nickname} · #{task['number']} {task['role']}".strip(" ·")
    return nickname


def slot_names(labels: dict[str, str]) -> dict[str, str]:
    """El apodo de cada puesto a partir de SLOT_LABEL_*: "*El Code*: Codex Pro · …" → "El Code"."""
    names = {}
    for slot, label in labels.items():
        bold = re.match(r"\s*\*([^*]+)\*", label)
        name = bold.group(1) if bold else label.split(":", 1)[0]
        if name.strip():
            names[slot] = name.strip()
    return names


def start_acciones(bridge: Bridge, env: Mapping[str, str]) -> None:
    """Responder desde la oficina (oficina_acciones), solo si hay token: sin él, el bridge solo lee."""
    token = env.get("OFICINA_ACCIONES_TOKEN", "")
    if not token:
        return
    from .github import GitHubClient
    from .oficina_acciones import Acciones, serve

    org = env.get("GITHUB_ORG", "maxiar-org")
    acciones = Acciones(bridge.tracked, GitHubClient(env["GITHUB_TOKEN"], org), org,
                        env.get("BOT_LOGIN", "maxiar-ai-dev-team-bot"))
    # Solo en la red interna `oficina`: los agentes de Canvas no llegan a este puerto.
    host = socket.gethostbyname(env.get("OFICINA_ACCIONES_HOST", "bridge-oficina"))
    port = int(env.get("OFICINA_ACCIONES_PORT", "8092"))
    threading.Thread(target=serve(acciones, token, host, port).serve_forever, daemon=True).start()
    log.info("Respuestas desde la oficina en %s:%d", host, port)


def start_colector(bridge: Bridge, env: Mapping[str, str]):
    """Las sesiones de Claude de la Mac (oficina_colector), solo si hay COLECTOR_TOKEN."""
    token = env.get("COLECTOR_TOKEN", "")
    if not token:
        return None
    from .oficina_colector import Colector, serve

    colector = Colector(bridge._send, idle=float(env.get("COLECTOR_INACTIVA_MIN", "480")) * 60)
    bridge.on_office_restart.append(colector.office_restarted)
    # Solo en la red `publico`, por donde entra cloudflared (colector.maxiar.dev, con service token de Access).
    host = socket.gethostbyname(env.get("COLECTOR_HOST", "colector-publico"))
    port = int(env.get("COLECTOR_PORT", "8093"))
    threading.Thread(target=serve(colector, token, host, port).serve_forever, daemon=True).start()
    log.info("Colector de la Mac en %s:%d", host, port)
    return colector


def read_token(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # un request cada 5 s no es noticia
    env = os.environ
    canvas = httpx.Client(base_url=env.get("CANVAS_URL", "http://canvas:8000"), timeout=30,
                          headers={"X-Session-API-Key": env["CANVAS_API_KEY"]})
    token_path = Path(env.get("OFICINA_TOKEN_PATH", "/oficina/standalone-token"))
    interval = float(env.get("OFICINA_INTERVAL", "5"))
    report_every = float(env.get("OFICINA_REPORT_EVERY", "3600"))
    bridge: Bridge | None = None
    colector = None
    last_report = time.time()
    while True:
        try:
            if bridge is None:
                # El token lo crea la oficina al primer arranque: hasta que exista, se espera.
                office = httpx.Client(base_url=env.get("OFICINA_URL", "http://oficina:3100"), timeout=10,
                                      headers={"Authorization": f"Bearer {read_token(token_path)}"})
                bridge = Bridge(canvas, office, Path(env.get("STATE_PATH", "/state/state.json")),
                                env.get("PROJECTS_DIR", "/projects"),
                                slot_names=slot_names(parse_slot_labels(env, parse_slots(env))))
                log.info("Bridge listo: Canvas → %s", office.base_url)
                start_acciones(bridge, env)
                colector = start_colector(bridge, env)
            bridge.run_once()
            if colector:
                colector.expire()
            if time.time() - last_report >= report_every:
                log.info("Contadores: %s · %d conversación(es) en la oficina%s", bridge.counters, len(bridge.tracked),
                         f" · colector: {colector.counters}" if colector else "")
                last_report = time.time()
        except FileNotFoundError:
            log.warning("Todavía no existe el token de la oficina en %s", token_path)
        except Exception:
            log.exception("Ciclo del bridge fallido")
        time.sleep(interval)


if __name__ == "__main__":
    main()
