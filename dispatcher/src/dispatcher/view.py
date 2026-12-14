"""Vista de estado del AI Dev Team: build_view(Snapshot) -> View y render(View) -> HTML, ambas puras."""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from .config import DEFAULT_SLOTS
from .decide import parse_dependencies
from .models import CLOSES_RE, LABEL_DEV, LABEL_DOCS, LABEL_FIX, LABEL_HUMAN, LABEL_QA, LABEL_REVIEW, LABEL_WORKING, Item, Slot
from .team_report import (DAY, clean_limits, clean_metrics, daily_hours, decision_alerts, flow_times, hour_strip,
                          project_costs, rework_per_issue, slot_stats)
from .watchdog import Check


@dataclass(frozen=True)
class AppInfo:
    name: str
    repo: str
    url: str
    status: str
    last_deploy: str | None = None
    last_deploy_status: str | None = None
    preview_template: str | None = None
    preview_prs: tuple[int, ...] = ()


AGENT_LABELS = frozenset({LABEL_WORKING, LABEL_REVIEW, LABEL_FIX, LABEL_QA})
ROLE_NAMES = {"dev": "dev", "review": "review", "qa": "QA", "fix": "fix", "docs": "docs"}
LABEL_EPIC = "epic"
COLUMNS = ("Por hacer", "Dev", "Review", "QA", "Fix", "Te espera")
RANGES = (7, 30)


@dataclass(frozen=True)
class PRInfo:
    repo: str
    number: int
    title: str
    url: str
    labels: frozenset[str]
    body: str = ""
    head_ref: str = ""
    mergeable_state: str | None = None
    ci: str = "none"
    files: tuple[str, ...] = ()
    updated_at: str = ""


@dataclass
class Snapshot:
    now: float
    org: str = "maxiar-org"
    issues: list[Item] = field(default_factory=list)
    prs: list[PRInfo] = field(default_factory=list)
    active: dict[str, dict] = field(default_factory=dict)
    ops: list[tuple[int, str, str]] = field(default_factory=list)
    expiries: dict[str, date | None] = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)
    apps: list[AppInfo] = field(default_factory=list)
    metrics: list[dict[str, str]] = field(default_factory=list)
    human_notes: dict[str, str] = field(default_factory=dict)
    summary: dict | None = None
    errors: dict[str, str] = field(default_factory=dict)
    repos: tuple[str, ...] = ()
    limits: list[dict[str, str]] = field(default_factory=list)
    slots: tuple[Slot, ...] = DEFAULT_SLOTS
    slot_costs: dict[str, float] = field(default_factory=dict)
    slot_labels: dict[str, str] = field(default_factory=dict)
    exhausted: dict[str, float] = field(default_factory=dict)
    closed: list[dict] = field(default_factory=list)
    merged: list[dict] = field(default_factory=list)
    unmerged: list[dict] = field(default_factory=list)  # PRs cerrados sin merge
    image_usd: float = 0.04
    tz: str = "America/Argentina/Buenos_Aires"
    repo_projects: dict[str, list[dict]] = field(default_factory=dict)
    health_links: dict[str, str] = field(default_factory=dict)
    activity: dict[str, dict] = field(default_factory=dict)  # "repo#n" -> última herramienta del agente (Canvas)


@dataclass
class View:
    updated: float
    waiting: list[dict] = field(default_factory=list)
    human: list[dict] = field(default_factory=list)
    alerts: list[dict] = field(default_factory=list)
    tokens: list[str] = field(default_factory=list)
    work: dict[str, list[dict]] = field(default_factory=dict)
    apps: list[AppInfo] = field(default_factory=list)
    previews: list[dict] = field(default_factory=list)
    health: list[Check] = field(default_factory=list)
    usage: list[dict] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)
    summary: dict | None = None
    slots: list[dict] = field(default_factory=list)
    projects: list[dict] = field(default_factory=list)
    credentials: list[dict] = field(default_factory=list)
    budget: dict[str, dict] = field(default_factory=dict)
    health_links: dict[str, str] = field(default_factory=dict)


def issue_of(pr: PRInfo) -> int | None:
    m = re.match(r"agent/(\d+)-", pr.head_ref or "")
    if m:
        return int(m.group(1))
    m = CLOSES_RE.search(pr.body or "")
    return int(m.group(1)) if m else None


def awaits_human(labels: frozenset[str]) -> bool:
    """Un PR sin labels de agente ni needs:human: candidato a esperar a Eduardo (lo usa el recolector)."""
    return not (labels & AGENT_LABELS) and LABEL_HUMAN not in labels


def _ready(p: PRInfo) -> bool:
    return p.mergeable_state != "dirty" and p.ci in ("success", "none")


def merge_order(waiting: list[PRInfo], issues: list[Item]) -> list[PRInfo]:
    by_issue = {(p.repo, issue_of(p)): p for p in waiting if issue_of(p) is not None}
    bodies = {(i.repo, i.number): i.body for i in issues}
    base = sorted(waiting, key=lambda p: (0 if _ready(p) else 1, p.number, p.repo))

    def blockers(p: PRInfo) -> set[tuple[str, int]]:
        iss = issue_of(p)
        deps = parse_dependencies(bodies.get((p.repo, iss), "")) if iss is not None else ()
        found = (by_issue.get((p.repo, d)) for d in deps)
        return {(b.repo, b.number) for b in found if b is not None and b is not p}

    result: list[PRInfo] = []
    pending = list(base)
    while pending:
        done = {(p.repo, p.number) for p in result}
        pick = next((p for p in pending if blockers(p) <= done), None)
        if pick is None:  # ciclo de dependencias: se respeta el orden base
            result.extend(pending)
            break
        result.append(pick)
        pending.remove(pick)
    return result


def _preview(pr: PRInfo, apps: list[AppInfo], org: str) -> str | None:
    for a in apps:
        if a.repo in (f"{org}/{pr.repo}", pr.repo) and pr.number in a.preview_prs:
            return _preview_url(a, pr.number)
    return None


def _preview_url(app: AppInfo, number: int) -> str | None:
    tpl = app.preview_template or ""
    if "{{pr_id}}" not in tpl or "{{" in tpl.replace("{{pr_id}}", ""):  # p. ej. {{domain}}: no lo resolvemos
        return None
    return "https://" + tpl.replace("{{pr_id}}", str(number))


def _stage(labels: frozenset[str], kind: str, task: dict | None, open_deps: list[int], now: float) -> str:
    if LABEL_HUMAN in labels:
        return "necesita a Eduardo"
    if task:
        mins = int((now - float(task.get("started_at", now))) // 60)
        return f"{ROLE_NAMES.get(task.get('role'), task.get('role'))} · {task.get('engine')} · hace {mins} min"
    for label, name in ((LABEL_FIX, "fix"), (LABEL_QA, "QA"), (LABEL_REVIEW, "review")):
        if label in labels:
            return f"{name} (en cola)"
    if kind == "issue":
        if labels & {LABEL_DEV, LABEL_DOCS}:
            if open_deps:
                return "bloqueado (depende de " + ", ".join(f"#{d}" for d in open_deps) + ")"
            return "listo para agentes"
        return "backlog"
    return "espera a Eduardo"


def _usage(rows: list[dict[str, str]], now: float) -> list[dict]:
    acc: dict[str, dict] = defaultdict(lambda: {"tasks_24h": 0, "minutes_24h": 0.0, "tasks_7d": 0, "minutes_7d": 0.0})
    for r in rows:
        try:
            age = now - datetime.fromisoformat(r["inicio"]).timestamp()
            minutes = float(r.get("duracion_min") or 0)
        except (KeyError, TypeError, ValueError):  # fila incompleta (el dispatcher la está escribiendo)
            continue
        if age > 7 * 86400:
            continue
        e = acc[r.get("motor") or "?"]
        e["tasks_7d"] += 1
        e["minutes_7d"] += minutes
        if age <= 86400:
            e["tasks_24h"] += 1
            e["minutes_24h"] += minutes
    return [{"engine": k, **v} for k, v in sorted(acc.items())]


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except Exception:
        return ZoneInfo("UTC")


def _age(now: float, iso_text: str) -> float | None:
    try:
        return max(0.0, now - datetime.fromisoformat(iso_text).timestamp())
    except (TypeError, ValueError):
        return None


def _hhmm(ts: float, tz: ZoneInfo) -> str:
    return datetime.fromtimestamp(ts, tz).strftime("%H:%M")


WEEKDAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")


def _until_text(until: float, now: float, tz: ZoneInfo) -> str:
    """HH:MM si es hoy; con el día adelante si no (un límite semanal puede durar días)."""
    when = datetime.fromtimestamp(until, tz)
    if when.date() == datetime.fromtimestamp(now, tz).date():
        return when.strftime("%H:%M")
    return f"{WEEKDAYS[when.weekday()]} {when.day} {when:%H:%M}"


def _column(stage: str) -> str:
    if stage in ("necesita a Eduardo", "espera a Eduardo"):
        return "Te espera"
    head = stage.split(" ", 1)[0]
    return {"fix": "Fix", "QA": "QA", "review": "Review", "dev": "Dev", "docs": "Dev"}.get(head, "Por hacer")


TOOL_VERBS = {"execute": "Ejecuta", "read": "Lee", "edit": "Edita", "delete": "Borra", "move": "Mueve",
              "search": "Busca", "fetch": "Descarga", "think": "Piensa"}


def _activity_text(last: dict | None, now: float) -> str:
    """La última herramienta del agente en una línea: "Ahora: Ejecuta flutter test" o "Hace 3 min: Lee pubspec.yaml"."""
    if not last:
        return ""
    title = (last.get("title") or "").split("\n", 1)[0].strip()
    if len(title) > 80:
        title = title[:79] + "…"
    what = f'{TOOL_VERBS.get(last.get("tool_kind"), "Trabaja")}{": " + title if title else ""}'
    if last.get("status") == "in_progress":
        return f"Ahora: {what}"
    try:  # Canvas guarda la hora en UTC, sin zona
        ts = datetime.fromisoformat(last.get("timestamp") or "").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return f"Último: {what}"
    return f"Hace {max(0, int((now - ts) // 60))} min: {what}"


def _task_links(snap: Snapshot, key: str, task: dict) -> list[dict]:
    """Inspector: el issue o PR, la conversación en Canvas y la oficina."""
    repo, number = key.split("#", 1)
    kind = "pull" if task.get("kind") == "pr" else "issues"
    links = [{"title": f"{'PR' if kind == 'pull' else 'Issue'} #{number}",
              "url": f"https://github.com/{snap.org}/{repo}/{kind}/{number}"}]
    canvas, conv = snap.health_links.get("canvas"), task.get("conversation_id")
    if canvas and conv:
        try:
            links.append({"title": "Conversación", "url": f"{canvas.rstrip('/')}/canvas/conversations/{uuid.UUID(conv)}"})
        except ValueError:
            pass
    if snap.health_links.get("oficina"):
        links.append({"title": "Oficina", "url": snap.health_links["oficina"]})
    return links


def _slot_cards(snap: Snapshot, rows: list, limits: list) -> list[dict]:
    tz, now = zone(snap.tz), snap.now
    day = slot_stats(rows, limits, snap.slots, {}, 0.0, now, DAY)
    week = slot_stats(rows, limits, snap.slots, {}, 0.0, now, 7 * DAY)
    cards = []
    for s in snap.slots:
        task = next(((k, t) for k, t in snap.active.items() if t.get("slot") == s.name), None)
        until = snap.exhausted.get(s.name, 0.0)
        active_since = None
        if task:
            key, t = task
            active_since = float(t.get("started_at", now))
            status, status_text = "trabajando", "Trabajando"
            role = ROLE_NAMES.get(t.get("role"), t.get("role"))
            detail = f"{role} de {key.replace('#', ' #')} · hace {int((now - active_since) // 60)} min"
            activity, links = _activity_text(snap.activity.get(key), now), _task_links(snap, key, t)
        else:
            activity, links = "", []
            status, status_text = ("sin_cupo", f"Sin cupo hasta {_until_text(until, now, tz)}") if until > now else ("libre", "Libre")
            done = [r for r in rows if r.get("puesto") == s.name]
            if done:
                last = max(done, key=lambda r: r["inicio"])
                end = datetime.fromisoformat(last.get("fin") or last["inicio"]).timestamp()
                role = ROLE_NAMES.get(last["rol"], last["rol"])
                detail = f"Terminó {role} de {last['repo']} #{last['numero']} a las {_hhmm(end, tz)}"
            else:
                detail = "Sin tareas registradas"
        strip = hour_strip(rows, limits, s.name, now, active_since, until if until > now else None)
        cells = [{"state": st, "title": f"{_hhmm(now - DAY + i * 3600, tz)} · {st.replace('_', ' ')}"}
                 for i, st in enumerate(strip)]
        hits = week[s.name].limit_hits
        footer = f"Uso en 7 días: {week[s.name].utilization:.0%} · {hits} {'corte' if hits == 1 else 'cortes'} en 7 días"
        if s.engine == "gemini":
            imgs = sum(int(r.get("imagenes_gemini") or 0) for r in rows if r.get("puesto") == s.name
                       and now - datetime.fromisoformat(r["inicio"]).timestamp() <= DAY)
            footer += f" · {imgs} imágenes en 24 h (USD {imgs * snap.image_usd:.2f})".replace(".", ",")
        cards.append({"name": s.name, "engine": s.engine, "label": snap.slot_labels.get(s.name) or f"{s.engine} · {s.tier}",
                      "status": status, "status_text": status_text, "detail": detail, "cells": cells,
                      "activity": activity, "links": links,
                      "tasks": day[s.name].tasks, "hours": round(day[s.name].minutes / 60, 2),
                      "exhausted": round(day[s.name].exhausted_hours, 2), "footer": footer})
    return cards


def _budget(snap: Snapshot, rows: list, limits: list, days: int) -> dict:
    window, now = days * DAY, snap.now
    start = now - window
    stats = slot_stats(rows, limits, snap.slots, snap.slot_costs, snap.image_usd, now, window)
    in_window = [r for r in rows if datetime.fromisoformat(r["inicio"]).timestamp() >= start]
    images = sum(int(r.get("imagenes_gemini") or 0) for r in in_window)
    closed = [c for c in snap.closed if LABEL_EPIC not in (c.get("labels") or [])
              and (_age(now, c.get("closed_at")) or window + 1) <= window]
    cost = sum(s.cost_usd for s in stats.values())
    by_project = []
    for repo, pc in sorted(project_costs(rows, snap.slots, snap.slot_costs, snap.image_usd, now, window).items(),
                           key=lambda kv: -kv[1]["cost"]):
        n = sum(1 for c in closed if c.get("repo") == repo)
        by_project.append({"repo": repo, "hours": round(pc["minutes"] / 60, 2), "images": pc["images"], "cost": pc["cost"],
                           "closed": n, "cost_per_issue": pc["cost"] / n if n else None})
    return {
        "days": days,
        "cost": cost,
        "fixed": sum(snap.slot_costs.get(s.name, 0.0) for s in snap.slots) * window / (30 * DAY),
        "images": images,
        "image_cost": images * snap.image_usd,
        "closed": len(closed),
        "cost_per_issue": cost / len(closed) if closed else None,
        "rework": rework_per_issue(in_window),
        "cuts": sum(1 for r in limits if datetime.fromisoformat(r["detectado"]).timestamp() >= start),
        "exhausted_hours": round(sum(s.exhausted_hours for s in stats.values()), 2),
        "daily": daily_hours(rows, [s.name for s in snap.slots], now, days, zone(snap.tz)),
        "exhausted": [{"slot": s.name, "engine": s.engine, "hours": round(stats[s.name].exhausted_hours, 2),
                       "cuts": stats[s.name].limit_hits} for s in snap.slots],
        "flow": flow_times(snap.merged, rows, now, window),
        "alerts": decision_alerts(limits, rows, snap.slots, now),
        "by_project": by_project,
    }


def build_view(snap: Snapshot) -> View:
    v = View(updated=snap.now, apps=snap.apps, health=snap.checks, errors=dict(snap.errors), summary=snap.summary)
    working = {(i.repo, i.number) for i in snap.issues if LABEL_WORKING in i.labels}
    active = {(r, int(n)) for r, _, n in (k.rpartition("#") for k in snap.active) if n.isdigit()}
    busy = working | active

    def in_agent_flow(p: PRInfo) -> bool:  # el agente sigue trabajando en el PR o en su issue
        return (p.repo, p.number) in busy or (p.repo, issue_of(p)) in busy

    waiting = [p for p in snap.prs if awaits_human(p.labels) and not in_agent_flow(p)]
    ordered = merge_order(waiting, snap.issues)
    seen_files: list[tuple[str, int, set[str]]] = []
    for p in ordered:
        warnings = [f"puede generar conflicto con #{n} (tocan {', '.join(sorted(f & set(p.files)))})"
                    for r, n, f in seen_files if r == p.repo and f & set(p.files)]
        seen_files.append((p.repo, p.number, set(p.files)))
        iss = issue_of(p)
        v.waiting.append({"repo": p.repo, "number": p.number, "title": p.title, "url": p.url, "ci": p.ci,
                          "clean": p.mergeable_state != "dirty", "preview": _preview(p, snap.apps, snap.org),
                          "issue": iss, "issue_url": f"https://github.com/{snap.org}/{p.repo}/issues/{iss}" if iss else None,
                          "warnings": warnings, "age": _age(snap.now, p.updated_at)})
    for it in [*snap.issues, *snap.prs]:
        if LABEL_HUMAN in it.labels:
            url = it.url if isinstance(it, PRInfo) else f"https://github.com/{snap.org}/{it.repo}/issues/{it.number}"
            v.human.append({"repo": it.repo, "number": it.number, "title": it.title, "url": url,
                            "note": snap.human_notes.get(f"{it.repo}#{it.number}", ""), "age": _age(snap.now, it.updated_at),
                            "kind": "pr" if isinstance(it, PRInfo) else "issue"})
    v.alerts = [{"title": t, "url": u} for _, t, u in snap.ops]
    today = datetime.fromtimestamp(snap.now, tz=timezone.utc).date()
    for name, exp in sorted(snap.expiries.items()):
        if exp is not None and (exp - today).days <= 30:
            v.tokens.append(f"{name} vence el {exp.isoformat()} (en {(exp - today).days} días)")
    open_issues = {(i.repo, i.number) for i in snap.issues}
    for it in sorted([*snap.issues, *snap.prs], key=lambda x: (x.repo, x.number)):
        if LABEL_EPIC in it.labels:
            continue
        kind = "pr" if isinstance(it, PRInfo) else "issue"
        deps = [d for d in parse_dependencies(it.body) if (it.repo, d) in open_issues] if kind == "issue" else []
        stage = _stage(it.labels, kind, snap.active.get(f"{it.repo}#{it.number}"), deps, snap.now)
        url = it.url if isinstance(it, PRInfo) else f"https://github.com/{snap.org}/{it.repo}/issues/{it.number}"
        v.work.setdefault(it.repo, []).append({"number": it.number, "kind": kind, "title": it.title, "url": url,
                                               "stage": stage, "column": _column(stage)})
    open_prs = {(p.repo, p.number) for p in snap.prs}
    for a in snap.apps:
        repo = a.repo.split("/")[-1]
        for n in a.preview_prs:
            url = _preview_url(a, n)
            if (repo, n) in open_prs and url:
                v.previews.append({"repo": repo, "number": n, "url": url})
    v.usage = _usage(snap.metrics, snap.now)
    for name, exp in sorted(snap.expiries.items()):
        if exp is None:
            continue
        days = (exp - today).days
        level = "critico" if days < 7 else "advertencia" if days <= 30 else "ok"
        text = f"vencido hace {-days} días" if days < 0 else f"vence en {days} días ({exp.isoformat()})"
        v.credentials.append({"name": name, "level": level, "text": text})
    repos = list(snap.repos) or sorted(v.work)
    for repo in repos:
        epics = sorted((i for i in snap.issues if i.repo == repo and LABEL_EPIC in i.labels and i.sub_issues),
                       key=lambda i: i.number)
        epic = None
        if epics:
            e = epics[0]
            epic = {"number": e.number, "title": e.title, "url": f"https://github.com/{snap.org}/{repo}/issues/{e.number}",
                    "done": e.sub_issues[0], "total": e.sub_issues[1]}
        items = v.work.get(repo, [])
        counts = dict.fromkeys(COLUMNS, 0)
        for w in items:
            counts[w["column"]] += 1
        sites = [{"name": a.name, "url": a.url, "status": a.status} for a in snap.apps
                 if a.repo in (f"{snap.org}/{repo}", repo) and a.url]
        v.projects.append({"repo": repo, "url": f"https://github.com/{snap.org}/{repo}",
                           "views": list(snap.repo_projects.get(repo, [])), "sites": sites,
                           "epic": epic, "counts": counts, "items": items})
    rows, limits = clean_metrics(snap.metrics), clean_limits(snap.limits)
    v.slots = _slot_cards(snap, rows, limits)
    v.budget = {str(d): _budget(snap, rows, limits, d) for d in RANGES}
    v.health_links = dict(snap.health_links)
    return v


AGE_MARK = "__EDAD__"  # el servidor lo reemplaza por los segundos desde la recolección
