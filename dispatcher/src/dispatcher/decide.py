"""Decide qué hacer en cada ciclo. Función pura: no hace I/O."""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Iterable, Mapping

from .config import Config
from .models import (
    LABEL_DEV,
    LABEL_DOCS,
    LABEL_FIX,
    LABEL_HUMAN,
    LABEL_QA,
    LABEL_REVIEW,
    LABEL_WORKING,
    MENTION,
    Action,
    BlockedNotice,
    Comment,
    ConvInfo,
    DocsOnlyNotice,
    EscalateConflict,
    FinishTask,
    Item,
    PauseConversation,
    ReleaseOrphan,
    StartTask,
    UnassignableNotice,
    item_key,
)
from .routing import choose_slot, preferences
from .state import State

DONE_STATUSES = frozenset({"finished", "error", "stuck"})
# Estados que solo cuentan como terminados después del período de gracia.
STALL_STATUSES = frozenset({"idle", "waiting_for_confirmation", "paused"})
MAX_CONFLICT_ATTEMPTS = 2
# Terminar antes de empezar: con un puesto libre, primero lo que destraba trabajo ya hecho.
ROLE_PRIORITY = {"fix": 0, "review": 1, "qa": 2, "dev": 3, "docs": 3}
CONFLICT_INSTRUCTION = (
    "Este PR tiene conflictos con la rama base. Hacé `git fetch origin` y mergeá `origin/main` en "
    "esta rama, resolvé los conflictos preservando la funcionalidad de ambos lados, corré las "
    "verificaciones de AGENTS.md y pusheá. No cambies nada más. "
    "Regla estricta: nunca descartes funcionalidad que ya está en main (pantallas, rutas, campos, "
    "tests): integrala con la de este PR. Si no podés combinar ambos lados sin perder algo, no "
    "elijas uno: explicá el problema en un comentario del PR, agregá el label needs:human y terminá."
)
RESUME_INSTRUCTION = (
    "Eduardo respondió las preguntas que dejaste y sacó `needs:human`. Leé sus comentarios nuevos "
    "(`gh issue view <número> --comments` o `gh pr view <número> --comments`) y seguí con la tarea según "
    "lo que dijo. Si dejaste el PR en borrador, cuando esté completo marcalo listo con `gh pr ready`: "
    "sin eso no pasa a review."
)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_DEPENDS_LINE = re.compile(r"(?im)^.*\b(?:depende de|depends on|bloqueado por|blocked by)\b.*$")


def parse_dependencies(body: str) -> tuple[int, ...]:
    """Números de issue en líneas tipo "Depende de #4 y #6" (ignora comentarios HTML)."""
    text = _HTML_COMMENT.sub("", body or "")
    numbers: list[int] = []
    for line in _DEPENDS_LINE.findall(text):
        for n in re.findall(r"#(\d+)", line):
            if int(n) not in numbers:
                numbers.append(int(n))
    return tuple(numbers)


def decide(
    items: Iterable[Item],
    comments: Iterable[Comment],
    convs: Mapping[str, ConvInfo],
    state: State,
    cfg: Config,
    now: float,
) -> list[Action]:
    items = list(items)
    actions: list[Action] = []

    for task in state.active.values():
        conv = convs.get(task.conversation_id)
        elapsed = now - task.started_at
        if conv is None:
            actions.append(FinishTask(task, "missing", None))
        elif conv.status in DONE_STATUSES or (
            conv.status in STALL_STATUSES and elapsed >= cfg.idle_grace_seconds
        ):
            actions.append(FinishTask(task, conv.status, conv))
        elif elapsed >= cfg.task_timeout_min * 60:
            actions.append(PauseConversation(task.conversation_id))
            actions.append(FinishTask(task, "timeout", conv))

    # Las tareas que terminan en este ciclo liberan su puesto recién en el siguiente.
    # Una tarea vieja, de antes de los puestos, ocupa el puesto con el nombre de su motor.
    busy_slots = {t.slot or t.engine for t in state.active.values()}
    busy_items = {t.key for t in state.active.values()}
    started_items: set[str] = set()
    for item in items:
        if LABEL_WORKING in item.labels and item.key not in busy_items:
            actions.append(ReleaseOrphan(item))
            started_items.add(item.key)
    open_issues = {(i.repo, i.number) for i in items if i.kind == "issue"}
    label_candidates = []
    for candidate in _label_candidates(items, cfg):
        if candidate.role == "dev" and candidate.item.repo in cfg.docs_only_repos:
            if candidate.item.key not in state.docs_only_notified:
                actions.append(DocsOnlyNotice(candidate.item))
            continue
        deps = ()
        if candidate.role in ("dev", "docs"):
            deps = tuple(d for d in parse_dependencies(candidate.item.body) if (candidate.item.repo, d) in open_issues)
        if deps:
            if state.blocked_notified.get(candidate.item.key) != list(deps):
                actions.append(BlockedNotice(candidate.item, deps))
            continue
        label_candidates.append(candidate)
    conflict_candidates = []
    for item in items:
        if item.kind != "pr" or item.mergeable_state != "dirty":
            continue
        if item.labels & {LABEL_WORKING, LABEL_HUMAN, LABEL_REVIEW, LABEL_FIX, LABEL_QA} or item.key in busy_items:
            continue
        if state.conflict_attempts.get(item.key, 0) >= MAX_CONFLICT_ATTEMPTS:
            actions.append(EscalateConflict(item))
            started_items.add(item.key)
            continue
        conflict_candidates.append(StartTask(item, "fix", "", "conflict", CONFLICT_INSTRUCTION))
    label_candidates.sort(key=lambda c: (ROLE_PRIORITY[c.role], c.item.repo, c.item.number))
    candidates = [
        *_comment_candidates(items, comments, state, cfg),
        *conflict_candidates,
        *label_candidates,
        *_resume_candidates(items, state),
    ]
    for candidate in candidates:
        key = candidate.item.key
        if key in busy_items or key in started_items:
            continue
        prefs, waits = preferences(candidate.role, candidate.item.labels, candidate.item.kind)
        if not any(s.engine in prefs for s in cfg.slots):
            # Nunca podría arrancar: avisar en vez de saltearla en silencio para siempre.
            actions.append(UnassignableNotice(candidate.item, candidate.role, candidate.comment_id))
            started_items.add(key)
            continue
        slot = choose_slot(prefs, waits, cfg.slots, busy_slots, state.slot_exhausted_until, now)
        if slot is None:
            continue
        actions.append(dataclasses.replace(candidate, engine=slot.engine, slot=slot.name))
        busy_slots.add(slot.name)
        started_items.add(key)
    return actions


def _comment_candidates(
    items: list[Item], comments: Iterable[Comment], state: State, cfg: Config
) -> list[StartTask]:
    by_key = {item.key: item for item in items}
    out: list[StartTask] = []
    for comment in sorted(comments, key=lambda c: c.id):
        if comment.id in state.processed_comments:
            continue
        if comment.author.lower() not in cfg.allowed_users:
            continue
        if MENTION not in comment.body.lower():
            continue
        item = by_key.get(item_key(comment.repo, comment.number))
        if item is None:
            continue
        if item.kind == "pr":
            role = "fix"
        elif item.repo in cfg.docs_only_repos or LABEL_DOCS in item.labels:
            role = "docs"
        else:
            role = "dev"
        out.append(StartTask(item, role, "", "comment", comment.body, comment.id))
    return out


def _label_candidates(items: list[Item], cfg: Config) -> list[StartTask]:
    out: list[StartTask] = []
    for item in sorted(items, key=lambda i: (i.repo, i.number)):
        labels = item.labels
        if LABEL_WORKING in labels or LABEL_HUMAN in labels:
            continue
        if item.kind == "pr" and item.draft and labels & {LABEL_REVIEW, LABEL_QA}:
            continue  # un borrador no se revisa ni se prueba: ocuparía un motor sin nada que revisar
        if item.kind == "issue" and LABEL_DOCS in labels:
            out.append(StartTask(item, "docs", "", "label"))
        elif item.kind == "issue" and LABEL_DEV in labels:
            out.append(StartTask(item, "dev", "", "label"))
        elif item.kind == "pr" and LABEL_FIX in labels:
            out.append(StartTask(item, "fix", "", "label"))
        elif item.kind == "pr" and LABEL_REVIEW in labels:
            out.append(StartTask(item, "review", "", "label"))
        elif item.kind == "pr" and LABEL_QA in labels:
            out.append(StartTask(item, "qa", "", "label"))
    return out


def _resume_candidates(items: list[Item], state: State) -> list[StartTask]:
    """El agente frenó con una pregunta y Eduardo ya sacó needs:human: la tarea sigue sola."""
    out: list[StartTask] = []
    for item in sorted(items, key=lambda i: (i.repo, i.number)):
        role = state.awaiting_answer.get(item.key)
        if role is None or item.labels & {LABEL_WORKING, LABEL_HUMAN}:
            continue
        out.append(StartTask(item, role, "", "resume", RESUME_INSTRUCTION))
    return out
