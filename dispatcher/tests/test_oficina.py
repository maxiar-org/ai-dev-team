import json

import httpx
import pytest
import respx

from dispatcher.oficina import Bridge

CONV = "6f1c2d3e000040008000000000000001"
CONV_DASHED = "6f1c2d3e-0000-4000-8000-000000000001"


def tool(event_id, tool_id, status, ts, kind="execute", title="gh pr view 39"):
    return {"id": event_id, "kind": "ACPToolCallEvent", "tool_call_id": tool_id, "status": status,
            "timestamp": ts, "tool_kind": kind, "title": title}


@pytest.fixture
def state(tmp_path):
    path = tmp_path / "state.json"

    def write(active, awaiting=None, slots=None):
        path.write_text(json.dumps({"active": active, "awaiting_answer": awaiting or {}, "awaiting_slot": slots or {}}))

    write({"qr-generator#39": {"repo": "qr-generator", "conversation_id": CONV}})
    return path, write


@pytest.fixture
def bridge(state):
    canvas = httpx.Client(base_url="http://canvas:8000")
    office = httpx.Client(base_url="http://oficina:3100", headers={"Authorization": "Bearer t"})
    return Bridge(canvas, office, state[0])


def sent(route):
    return [json.loads(c.request.content) for c in route.calls]


def mock_canvas(status="running", events=()):
    respx.get("http://canvas:8000/api/conversations").respond(
        json=[{"id": CONV_DASHED, "execution_status": status}])
    return respx.get(f"http://canvas:8000/api/conversations/{CONV}/events/search").respond(
        json={"items": list(events), "next_page_id": None})


@pytest.fixture
def office():
    with respx.mock:
        respx.get("http://oficina:3100/api/health").respond(json={"pid": 1, "uptime": 100})
        yield respx.post("http://oficina:3100/api/hooks/openhands").respond(text="ok")


def test_new_task_starts_a_session_in_the_project_area(bridge, office):
    mock_canvas()
    bridge.run_once()
    assert sent(office) == [{"hook_event_name": "SessionStart", "session_id": CONV, "cwd": "/projects/qr-generator"}]
    assert office.calls.last.request.headers["Authorization"] == "Bearer t"


def test_tool_calls_become_start_and_end_without_duplicates(bridge, office):
    search = mock_canvas(events=[tool("e1", "t1", "in_progress", "2026-12-10T01:00:00")])
    bridge.run_once()
    # El siguiente ciclo vuelve a traer e1 (timestamp__gte) y trae el cierre.
    search.respond(json={"items": [tool("e1", "t1", "in_progress", "2026-12-10T01:00:00"),
                                   tool("e2", "t1", "completed", "2026-12-10T01:00:05")], "next_page_id": None})
    bridge.run_once()
    kinds = [(e["hook_event_name"], e.get("tool_id")) for e in sent(office)]
    assert kinds == [("SessionStart", None), ("ToolStart", "t1"), ("ToolEnd", "t1")]
    assert search.calls.last.request.url.params["timestamp__gte"] == "2026-12-10T01:00:00"
    assert sent(office)[1]["title"] == "gh pr view 39"
    assert sent(office)[1]["tool_kind"] == "execute"


def test_only_tool_call_events_reach_the_office(bridge, office):
    search = mock_canvas(events=[{"id": "p", "kind": "SystemPromptEvent", "timestamp": "2026-12-10T00:59:00"},
                                 tool("e1", "t1", "in_progress", "2026-12-10T01:00:00")])
    bridge.run_once()
    assert [e["hook_event_name"] for e in sent(office)] == ["SessionStart", "ToolStart"]
    assert search.calls.last.request.url.params["source"] == "agent"


def test_a_tool_seen_only_finished_still_shows_its_start(bridge, office):
    mock_canvas(events=[tool("e1", "t1", "failed", "2026-12-10T01:00:00")])
    bridge.run_once()
    assert [e["hook_event_name"] for e in sent(office)] == ["SessionStart", "ToolStart", "ToolEnd"]


def test_resting_conversation_ends_the_turn_once(bridge, office):
    mock_canvas(status="finished")
    bridge.run_once()
    bridge.run_once()
    turn_ends = [e for e in sent(office) if e["hook_event_name"] == "TurnEnd"]
    assert turn_ends == [{"hook_event_name": "TurnEnd", "session_id": CONV, "awaiting_input": False}]


def test_waiting_for_confirmation_is_reported_as_awaiting_input(bridge, office):
    mock_canvas(status="waiting_for_confirmation")
    bridge.run_once()
    assert sent(office)[-1] == {"hook_event_name": "TurnEnd", "session_id": CONV, "awaiting_input": True}


def test_finished_task_ends_the_session(bridge, office, state):
    mock_canvas()
    bridge.run_once()
    state[1]({})
    bridge.run_once()
    assert sent(office)[-1] == {"hook_event_name": "SessionEnd", "session_id": CONV, "reason": "task_finished"}
    assert bridge.tracked == {}


def test_office_restart_presents_open_sessions_again(bridge, office):
    mock_canvas()
    bridge.run_once()
    respx.get("http://oficina:3100/api/health").respond(json={"pid": 2})
    bridge.run_once()
    assert [e["hook_event_name"] for e in sent(office)] == ["SessionStart", "SessionStart"]


def test_office_restart_tells_the_mac_collector(bridge, office):
    mock_canvas()
    calls = []
    bridge.on_office_restart.append(lambda: calls.append("restart"))
    bridge.run_once()
    assert calls == []
    respx.get("http://oficina:3100/api/health").respond(json={"pid": 2})
    bridge.run_once()
    assert calls == ["restart"]


def test_office_restart_in_a_container_is_seen_by_its_uptime(bridge, office):
    mock_canvas()
    bridge.run_once()
    respx.get("http://oficina:3100/api/health").respond(json={"pid": 1, "uptime": 3})  # PID 1 siempre
    bridge.run_once()
    assert [e["hook_event_name"] for e in sent(office)] == ["SessionStart", "SessionStart"]


def test_office_running_on_does_not_repeat_sessions(bridge, office):
    mock_canvas()
    bridge.run_once()
    respx.get("http://oficina:3100/api/health").respond(json={"pid": 1, "uptime": 105})
    bridge.run_once()
    assert [e["hook_event_name"] for e in sent(office)] == ["SessionStart"]


def test_office_down_never_breaks_the_cycle(bridge):
    with respx.mock:
        respx.get("http://oficina:3100/api/health").mock(side_effect=httpx.ConnectError("down"))
        respx.post("http://oficina:3100/api/hooks/openhands").mock(side_effect=httpx.ConnectError("down"))
        mock_canvas()
        bridge.run_once()
    assert bridge.counters["send_errors"] == 1
    assert CONV in bridge.tracked


def test_no_state_file_means_nothing_to_show(tmp_path, office):
    canvas = httpx.Client(base_url="http://canvas:8000")
    b = Bridge(canvas, httpx.Client(base_url="http://oficina:3100"), tmp_path / "missing.json")
    b.run_once()
    assert office.calls == []


def test_new_idle_conversation_is_not_a_turn_end_until_it_works(bridge, office):
    mock_canvas(status="idle")
    bridge.run_once()
    assert [e["hook_event_name"] for e in sent(office)] == ["SessionStart"]
    mock_canvas(status="idle", events=[tool("e1", "t1", "completed", "2026-12-10T04:00:00")])
    bridge.run_once()
    assert [e["hook_event_name"] for e in sent(office)][-1] == "TurnEnd"


def test_slot_names_come_from_the_bold_part_of_the_label():
    from dispatcher.oficina import slot_names
    assert slot_names({"codex-senior": "*El Code*: Codex Pro · dev S/M", "gemini": "La Jeni: Gemini Pro",
                       "otro": "   "}) == {"codex-senior": "El Code", "gemini": "La Jeni"}


def test_events_carry_the_slot_nickname(state, office):
    state[1]({"qr-generator#39": {"repo": "qr-generator", "number": 39, "role": "fix", "conversation_id": CONV,
                                  "slot": "codex-senior"},
              "qr-generator#40": {"repo": "qr-generator", "conversation_id": "otra", "slot": "sin-apodo"}})
    canvas = httpx.Client(base_url="http://canvas:8000")
    bridge = Bridge(canvas, httpx.Client(base_url="http://oficina:3100"), state[0], slot_names={"codex-senior": "El Code"})
    respx.get("http://canvas:8000/api/conversations").respond(json=[{"id": CONV_DASHED, "execution_status": "running"}])
    respx.get(f"http://canvas:8000/api/conversations/{CONV}/events/search").respond(
        json={"items": [tool("e1", "t1", "in_progress", "2026-12-10T04:00:00")], "next_page_id": None})
    respx.get("http://canvas:8000/api/conversations/otra/events/search").respond(json={"items": [], "next_page_id": None})
    bridge.run_once()
    names = {(e["session_id"], e["hook_event_name"]): e.get("agent_name") for e in sent(office)}
    assert names[(CONV, "SessionStart")] == "El Code · #39 fix" and names[(CONV, "ToolStart")] == "El Code · #39 fix"
    assert names[("otra", "SessionStart")] == "sin-apodo"  # sin apodo, el nombre del puesto


def test_finished_session_logs_how_many_tools_it_showed(bridge, office, state, caplog):
    mock_canvas(events=[tool("e1", "t1", "completed", "2026-12-10T04:00:00"), tool("e2", "t2", "in_progress", "2026-12-10T04:00:01")])
    bridge.run_once()
    state[1]({})
    with caplog.at_level("INFO", logger="oficina"):
        bridge.run_once()
    assert "Terminó 6f1c2d3e (qr-generator): 2 herramienta(s)" in caplog.text


def events_of(route, session):
    return [(e["hook_event_name"], e.get("awaiting_input"), e.get("agent_name")) for e in sent(route)
            if e["session_id"] == session]


def test_agent_that_asks_stays_waiting_until_answered(state, office):
    state[1]({"qr-generator#39": {"repo": "qr-generator", "number": 39, "role": "dev", "conversation_id": CONV,
                                  "slot": "codex-senior"}})
    bridge = Bridge(httpx.Client(base_url="http://canvas:8000"), httpx.Client(base_url="http://oficina:3100"),
                    state[0], slot_names={"codex-senior": "El Code"})
    mock_canvas(events=[tool("e1", "t1", "completed", "2026-12-10T04:00:00")])
    bridge.run_once()
    # Terminó con needs:human: el dispatcher la saca de active y la anota en awaiting_answer.
    state[1]({}, {"qr-generator#39": "dev"})
    bridge.run_once()
    bridge.run_once()  # sigue esperando: no se repite nada
    assert events_of(office, CONV)[-1] == ("TurnEnd", True, "El Code · #39 dev")
    assert [e[0] for e in events_of(office, CONV)].count("TurnEnd") == 1
    assert "SessionEnd" not in [e[0] for e in events_of(office, CONV)]

    state[1]({}, {})  # Eduardo respondió: el dispatcher la retoma (o se cerró)
    bridge.run_once()
    assert events_of(office, CONV)[-1][0] == "SessionEnd"


def test_question_from_before_the_bridge_started_gets_a_character(state, office):
    state[1]({}, {"agent-playground#11": "dev"})
    bridge = Bridge(httpx.Client(base_url="http://canvas:8000"), httpx.Client(base_url="http://oficina:3100"), state[0])
    bridge.run_once()
    session = "pregunta-agent-playground-11"
    assert [e["cwd"] for e in sent(office) if e["hook_event_name"] == "SessionStart"] == ["/projects/agent-playground"]
    assert events_of(office, session) == [("SessionStart", None, "#11 dev"), ("TurnEnd", True, "#11 dev")]


def test_office_restart_brings_back_the_waiting_characters(state, office):
    state[1]({}, {"agent-playground#11": "dev"})
    bridge = Bridge(httpx.Client(base_url="http://canvas:8000"), httpx.Client(base_url="http://oficina:3100"), state[0])
    bridge.run_once()
    respx.get("http://oficina:3100/api/health").respond(json={"pid": 1, "uptime": 5})
    bridge.run_once()
    assert [e[0] for e in events_of(office, "pregunta-agent-playground-11")] == [
        "SessionStart", "TurnEnd", "SessionStart", "TurnEnd"]


def test_office_that_was_down_when_the_bridge_started_gets_everything_once_up(state, office):
    """Pasó al desplegar: el bridge arrancó antes que la oficina y la pregunta pendiente nunca llegó."""
    state[1]({}, {"agent-playground#13": "dev"})
    bridge = Bridge(httpx.Client(base_url="http://canvas:8000"), httpx.Client(base_url="http://oficina:3100"), state[0])
    health = respx.get("http://oficina:3100/api/health")
    health.side_effect = httpx.ConnectError("Connection refused")
    office.side_effect = httpx.ConnectError("Connection refused")
    bridge.run_once()
    health.side_effect = None
    health.respond(json={"pid": 1, "uptime": 2})
    office.side_effect = None
    office.respond(text="ok")
    before = len(office.calls)
    bridge.run_once()
    after = [json.loads(c.request.content) for c in office.calls[before:]]
    assert [(e["session_id"], e["hook_event_name"]) for e in after] == [
        ("pregunta-agent-playground-13", "SessionStart"), ("pregunta-agent-playground-13", "TurnEnd")]


def test_question_from_before_the_bridge_keeps_the_slot_nickname(state, office):
    state[1]({}, {"agent-playground#13": "dev"}, {"agent-playground#13": "codex-senior"})
    bridge = Bridge(httpx.Client(base_url="http://canvas:8000"), httpx.Client(base_url="http://oficina:3100"),
                    state[0], slot_names={"codex-senior": "El Code"})
    bridge.run_once()
    assert events_of(office, "pregunta-agent-playground-13")[0] == ("SessionStart", None, "El Code · #13 dev")
