import json
import threading
import urllib.request
from urllib.error import HTTPError

import pytest

from dispatcher.oficina_colector import Colector, serve


class Office:
    def __init__(self):
        self.sent = []

    def __call__(self, event):
        self.sent.append(event)


@pytest.fixture
def colector():
    return Colector(Office())


def test_forwards_a_clean_mac_event(colector):
    status = colector.receive({"hook_event_name": "ToolStart", "session_id": "mac-abc", "tool_id": "toolu_1",
                               "tool_kind": "execute", "title": "npm test", "agent_name": "Eduardo · Claude"})
    assert status == 202
    assert colector.send.sent[1:] == [{"hook_event_name": "ToolStart", "session_id": "mac-abc", "tool_id": "toolu_1",
                                   "tool_kind": "execute", "title": "npm test", "agent_name": "Eduardo · Claude"}]


def test_drops_unknown_fields_and_trims_text(colector):
    colector.receive({"hook_event_name": "SessionStart", "session_id": "mac-abc", "cwd": "/mac/ai-dev-team",
                      "transcript_path": "/Users/x/.claude/…", "agent_name": "E" * 100})
    [event] = colector.send.sent
    assert set(event) == {"hook_event_name", "session_id", "cwd", "agent_name"}
    assert len(event["agent_name"]) == 40


def test_rejects_what_is_not_a_mac_session_of_the_protocol(colector):
    assert colector.receive({"hook_event_name": "ToolStart", "session_id": "6f1c2d3e"}) == 400  # del equipo
    assert colector.receive({"hook_event_name": "PreToolUse", "session_id": "mac-abc"}) == 400  # formato de Claude
    assert colector.receive({"hook_event_name": "SessionStart", "session_id": "mac-abc", "cwd": "/Users/eduardo/x"}) == 400
    assert colector.receive(["no", "es", "un", "objeto"]) == 400
    assert colector.send.sent == []


def test_awaiting_input_is_a_boolean(colector):
    colector.receive({"hook_event_name": "TurnEnd", "session_id": "mac-abc", "awaiting_input": "sí"})
    assert colector.send.sent[-1] == {"hook_event_name": "TurnEnd", "session_id": "mac-abc", "awaiting_input": False}


def test_forwards_a_tool_waiting_for_approval(colector):
    assert colector.receive({"hook_event_name": "PermissionRequest", "session_id": "mac-abc",
                             "agent_name": "Eduardo · Claude", "message": "secreto"}) == 202
    assert colector.send.sent[-1] == {"hook_event_name": "PermissionRequest", "session_id": "mac-abc",
                                      "agent_name": "Eduardo · Claude"}


def test_http_needs_the_collector_token(colector):
    server = serve(colector, "secreto", "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/eventos"
    body = json.dumps({"hook_event_name": "TurnEnd", "session_id": "mac-abc"}).encode()
    try:
        with pytest.raises(HTTPError) as exc:
            urllib.request.urlopen(urllib.request.Request(url, data=body, method="POST"))
        assert exc.value.code == 401
        ok = urllib.request.Request(url, data=body, method="POST", headers={"Authorization": "Bearer secreto"})
        assert urllib.request.urlopen(ok).status == 202
        assert colector.counters == {"recibidos": 1, "rechazados": 0, "inactivas": 0}
    finally:
        server.shutdown()


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def mac(name, **fields):
    return {"hook_event_name": name, "session_id": "mac-abc", "agent_name": "Eduardo · Claude", **fields}


def test_archived_session_expires_and_comes_back_in_its_area():
    clock, office = Clock(), Office()
    colector = Colector(office, clock=clock, idle=60)
    colector.receive(mac("SessionStart", cwd="/mac/nikito"))
    colector.receive(mac("TurnEnd", cwd="/mac/nikito"))
    clock.now = 59
    colector.expire()
    assert [e["hook_event_name"] for e in office.sent] == ["SessionStart", "TurnEnd"]

    clock.now = 120  # archivada en la app: nunca llega SessionEnd
    colector.expire()
    assert office.sent[-1] == {"hook_event_name": "SessionEnd", "session_id": "mac-abc", "reason": "inactiva"}
    colector.expire()
    assert len(office.sent) == 3  # una sola vez

    office.sent.clear()  # la retomó: vuelve a aparecer en su área antes del evento
    colector.receive(mac("ToolStart", cwd="/mac/nikito", tool_id="t1", tool_kind="execute", title="ls"))
    assert [e["hook_event_name"] for e in office.sent] == ["SessionStart", "ToolStart"]
    assert office.sent[0]["cwd"] == "/mac/nikito" and office.sent[0]["agent_name"] == "Eduardo · Claude"
    assert "cwd" not in office.sent[1]  # solo SessionStart lleva cwd hacia la oficina


def test_session_end_after_expiry_is_not_sent_twice():
    clock, office = Clock(), Office()
    colector = Colector(office, clock=clock, idle=60)
    colector.receive(mac("SessionStart", cwd="/mac/x"))
    clock.now = 100
    colector.expire()
    colector.receive(mac("SessionEnd", reason="exit"))
    assert [e["hook_event_name"] for e in office.sent] == ["SessionStart", "SessionEnd"]
    assert colector.sessions == {}


def test_unknown_session_is_presented_first():
    office = Office()  # el bridge se reinició a mitad de una sesión
    colector = Colector(office, clock=Clock())
    colector.receive(mac("TurnEnd", cwd="/mac/ai-dev-team"))
    assert [(e["hook_event_name"], e.get("cwd")) for e in office.sent] == [("SessionStart", "/mac/ai-dev-team"),
                                                                           ("TurnEnd", None)]


def test_office_restart_presents_sessions_again_on_next_event():
    office = Office()
    colector = Colector(office, clock=Clock())
    colector.receive(mac("SessionStart", cwd="/mac/x"))
    colector.office_restarted()
    colector.receive(mac("TurnEnd"))
    assert [e["hook_event_name"] for e in office.sent] == ["SessionStart", "SessionStart", "TurnEnd"]
