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
    assert colector.send.sent == [{"hook_event_name": "ToolStart", "session_id": "mac-abc", "tool_id": "toolu_1",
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
    assert colector.send.sent == [{"hook_event_name": "TurnEnd", "session_id": "mac-abc", "awaiting_input": False}]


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
        assert colector.counters == {"recibidos": 1, "rechazados": 0}
    finally:
        server.shutdown()
