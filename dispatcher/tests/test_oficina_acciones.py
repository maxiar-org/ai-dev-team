import json
import urllib.request
from urllib.error import HTTPError

import pytest

from dispatcher.oficina import Tracked
from dispatcher.oficina_acciones import Acciones, MAX_TEXT, serve

TOKEN = "secreto"


class FakeGitHub:
    def __init__(self):
        self.labels = {("agent-playground", 11): {"needs:human", "size:S"}}
        self.comments: list[tuple[str, int, str]] = []
        self.last = "1. ¿Los apodos son una verificación manual?"

    def last_comment_by(self, repo, number, login):
        assert login == "bot"
        return self.last

    def get_labels(self, repo, number):
        return frozenset(self.labels[(repo, number)])

    def comment(self, repo, number, body):
        self.comments.append((repo, number, body))

    def remove_label(self, repo, number, label):
        self.labels[(repo, number)].discard(label)


@pytest.fixture
def acciones():
    tracked = {
        "conv-1": Tracked(cwd="/projects/agent-playground", key="agent-playground#11", waiting=True),
        "conv-2": Tracked(cwd="/projects/nikito", key="nikito#7"),  # trabajando: no espera respuesta
    }
    return Acciones(tracked, FakeGitHub(), org="maxiar-org", bot_login="bot")


def test_question_of_a_waiting_agent(acciones):
    assert acciones.question("conv-1") == (200, {
        "key": "agent-playground#11",
        "url": "https://github.com/maxiar-org/agent-playground/issues/11",
        "question": "1. ¿Los apodos son una verificación manual?",
    })


def test_no_question_for_unknown_or_working_sessions(acciones):
    assert acciones.question("conv-2")[0] == 404
    assert acciones.question("otra")[0] == 404


def test_answer_comments_signed_and_removes_needs_human(acciones):
    status, body = acciones.answer("conv-1", "  Es solo una verificación manual.  ")
    assert status == 200 and body["url"].endswith("/issues/11")
    [(repo, number, comment)] = acciones.github.comments
    assert (repo, number) == ("agent-playground", 11)
    assert comment.startswith("**Respuesta de Eduardo** (desde la oficina):")
    assert "> Es solo una verificación manual." in comment
    assert acciones.github.labels[("agent-playground", 11)] == {"size:S"}


def test_answer_rejects_empty_long_or_already_answered(acciones):
    assert acciones.answer("conv-1", "   ")[0] == 400
    assert acciones.answer("conv-1", "x" * (MAX_TEXT + 1))[0] == 400
    assert acciones.answer("conv-2", "hola")[0] == 404
    acciones.github.labels[("agent-playground", 11)].discard("needs:human")  # respondida en GitHub
    assert acciones.answer("conv-1", "hola")[0] == 409
    assert acciones.github.comments == []


def test_http_requires_the_token(acciones):
    server = serve(acciones, TOKEN, "127.0.0.1", 0)
    import threading
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with pytest.raises(HTTPError) as exc:
            urllib.request.urlopen(f"{base}/pregunta?session=conv-1")
        assert exc.value.code == 401

        req = urllib.request.Request(f"{base}/pregunta?session=conv-1", headers={"Authorization": f"Bearer {TOKEN}"})
        assert json.load(urllib.request.urlopen(req))["key"] == "agent-playground#11"

        req = urllib.request.Request(
            f"{base}/responder", method="POST", data=json.dumps({"session": "conv-1", "text": "dale"}).encode(),
            headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
        assert urllib.request.urlopen(req).status == 200
        assert len(acciones.github.comments) == 1
    finally:
        server.shutdown()
