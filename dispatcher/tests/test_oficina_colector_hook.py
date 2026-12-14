"""El hook de la Mac (scripts/oficina-colector.py) y su instalador: la traducción y la instalación."""

import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

from dispatcher.oficina_colector import clean

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
spec = importlib.util.spec_from_file_location("hook", SCRIPTS / "oficina-colector.py")
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


@pytest.fixture(autouse=True)
def outside_claude(monkeypatch):
    # Si los tests corren desde una sesión de Claude, su directorio de proyecto no tiene que colarse.
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)


def test_session_start_sends_only_the_folder_name():
    event = hook.translate({"hook_event_name": "SessionStart", "session_id": "abc", "cwd": "/Users/eduardo/dev/nikito"})
    assert event == {"hook_event_name": "SessionStart", "session_id": "mac-abc", "cwd": "/mac/nikito",
                     "agent_name": "Eduardo · Claude"}
    assert clean(event) is not None  # el colector lo acepta


def test_area_is_the_repo_even_from_a_subfolder(tmp_path):
    repo = tmp_path / "ai-dev-team"
    (repo / ".git").mkdir(parents=True)
    (repo / "dispatcher" / "src").mkdir(parents=True)
    assert hook.project_folder(str(repo / "dispatcher" / "src")) == "ai-dev-team"
    loose = tmp_path / "notas"
    loose.mkdir()
    assert hook.project_folder(str(loose)) == "notas"  # sin repo, la carpeta misma
    assert hook.project_folder("") == "claude"


def test_project_dir_wins_over_the_current_folder(tmp_path, monkeypatch):
    repo = tmp_path / "fs-search"
    (repo / ".git").mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo))
    event = hook.translate({"hook_event_name": "Stop", "session_id": "s", "cwd": "/tmp"})
    assert event["cwd"] == "/mac/fs-search"


def test_tool_titles_never_carry_contents():
    def start(tool, args):
        return hook.translate({"hook_event_name": "PreToolUse", "session_id": "s", "tool_use_id": "tu1",
                               "tool_name": tool, "tool_input": args})
    assert start("Bash", {"command": "npm test\nrm -rf x"})["title"] == "npm test"
    edit = start("Edit", {"file_path": "/a/b/secret.py", "old_string": "x", "new_string": "TOKEN=1"})
    assert edit["title"] == "secret.py" and "TOKEN" not in json.dumps(edit)
    assert start("WebFetch", {"url": "https://example.com/x?token=1"})["title"] == "example.com"
    assert start("Grep", {"pattern": "def main"})["tool_kind"] == "search"
    assert len(start("Bash", {"command": "x" * 500})["title"]) == 60
    assert start("mcp__foo__bar", {"a": 1})["tool_kind"] == "other"
    assert clean(edit) is not None


def test_turns_and_ends():
    base = {"session_id": "s"}
    assert hook.translate({**base, "hook_event_name": "PostToolUse", "tool_use_id": "tu1"})["tool_id"] == "tu1"
    assert hook.translate({**base, "hook_event_name": "Stop"})["awaiting_input"] is True  # le toca a Eduardo
    idle = hook.translate({**base, "hook_event_name": "Notification", "notification_type": "idle_prompt"})
    assert idle["awaiting_input"] is True
    assert hook.translate({**base, "hook_event_name": "Notification", "notification_type": "other"}) is None
    approval = hook.translate({**base, "hook_event_name": "Notification", "notification_type": "permission_prompt",
                               "message": "Claude needs your permission to use Bash"})
    assert approval == {"hook_event_name": "PermissionRequest", "session_id": "mac-s",
                        "agent_name": hook.AGENT_NAME, "cwd": "/mac/claude"}
    assert hook.translate({**base, "hook_event_name": "SessionEnd", "reason": "logout"})["reason"] == "logout"
    assert hook.translate({"hook_event_name": "Stop"}) is None  # sin sesión, nada


def test_a_question_with_options_waits_for_eduardo():
    base = {"session_id": "s", "tool_name": "AskUserQuestion", "tool_use_id": "tu9",
            "tool_input": {"questions": [{"question": "¿Seguimos?"}]}}
    asked = hook.translate({**base, "hook_event_name": "PreToolUse"})
    assert asked == {"hook_event_name": "TurnEnd", "awaiting_input": True, "session_id": "mac-s",
                     "agent_name": hook.AGENT_NAME, "cwd": "/mac/claude"}
    assert hook.translate({**base, "hook_event_name": "PostToolUse"}) is None


def test_config_parsing(tmp_path):
    path = tmp_path / "c.env"
    assert hook.read_config(path) == {}
    path.write_text('# comentario\nCOLECTOR_URL="https://colector.example"\nCOLECTOR_TOKEN=abc\n')
    assert hook.read_config(path) == {"COLECTOR_URL": "https://colector.example", "COLECTOR_TOKEN": "abc"}


def test_hook_without_config_exits_clean(tmp_path):
    result = subprocess.run(["python3", str(SCRIPTS / "oficina-colector.py")], input='{"hook_event_name":"Stop",'
                            '"session_id":"s"}', capture_output=True, text=True, env={**os.environ, "HOME": str(tmp_path)},
                            timeout=10)
    assert result.returncode == 0 and result.stdout == ""


def test_installer_keeps_other_hooks_and_is_idempotent(tmp_path):
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    pixel = {"matcher": "", "hooks": [{"type": "command", "command": "node pixel.js", "timeout": 5}]}
    settings.write_text(json.dumps({"model": "x", "hooks": {"PreToolUse": [pixel]}}))
    env = {**os.environ, "HOME": str(tmp_path)}
    for _ in range(2):
        subprocess.run(["bash", str(SCRIPTS / "oficina-colector-install.sh")], env=env, check=True, capture_output=True)
    data = json.loads(settings.read_text())
    assert data["model"] == "x"
    assert data["hooks"]["PreToolUse"][0] == pixel and len(data["hooks"]["PreToolUse"]) == 2
    assert len(data["hooks"]["SessionEnd"]) == 1
    assert (tmp_path / ".local/share/oficina-colector/oficina-colector.py").exists()

    subprocess.run(["bash", str(SCRIPTS / "oficina-colector-install.sh"), "--uninstall"], env=env, check=True,
                   capture_output=True)
    assert json.loads(settings.read_text()) == {"model": "x", "hooks": {"PreToolUse": [pixel]}}
    assert not (tmp_path / ".local/share/oficina-colector").exists()


def test_post_sends_its_own_user_agent(monkeypatch):
    sent = []

    class Done:
        def close(self):
            pass

    monkeypatch.setattr(hook.urllib.request, "urlopen", lambda req, timeout: sent.append(req) or Done())
    hook.post({"hook_event_name": "Stop"}, {"COLECTOR_URL": "https://c.example/", "COLECTOR_TOKEN": "t",
                                            "CF_ACCESS_CLIENT_ID": "i", "CF_ACCESS_CLIENT_SECRET": "s"})
    req = sent[0]
    assert req.full_url == "https://c.example/eventos"
    assert req.get_header("User-agent") == "oficina-colector/1"  # con el de urllib, Cloudflare corta con 1010
    assert req.get_header("Cf-access-client-id") == "i" and req.get_header("Authorization") == "Bearer t"
