"""Métricas del equipo por issue terminado, motor y semana (spec 2026-12-13-tablero-metricas). Función pura."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from datetime import date, datetime, timedelta

from .team_report import DAY, _median, project_costs
from .view import Snapshot, zone

RANGOS = ("7", "30", "90")
REWORK_RESULTS = ("cambios", "qa_falla")


def _ts(text: str | None) -> float | None:
    try:
        return datetime.fromisoformat(text).timestamp() if text else None
    except ValueError:
        return None


def _num(text, cast=float):
    try:
        return cast(text) if text not in (None, "") else cast(0)
    except ValueError:
        return cast(0)


def _start(r: Mapping[str, str]) -> float | None:
    return _ts(r.get("inicio"))


def _end(r: Mapping[str, str]) -> float | None:
    end = _ts(r.get("fin"))
    if end is None and _start(r) is not None:
        end = _start(r) + _num(r.get("duracion_min")) * 60
    return end


def _week(d: date) -> date:
    return d - timedelta(days=d.weekday())


def build_metricas(snap: Snapshot, days: int, repo: str | None) -> dict:
    now, window = snap.now, days * DAY
    rows = [r for r in snap.metrics if _start(r) is not None]
    by_item: dict[tuple[str, str, str], list] = defaultdict(list)
    for r in rows:
        by_item[(r.get("repo", ""), r.get("tipo") or "issue", str(r.get("numero", "")))].append(r)

    def in_repo(p: Mapping) -> bool:
        return repo is None or p.get("repo") == repo

    def issue_rows(p: Mapping) -> list:
        return by_item.get((p["repo"], "issue", str(p["closes"])), [])

    # PRs de cada issue, mergeados o no: sus filas de review, fix y QA cuentan para el issue.
    prs_of: dict[tuple[str, int], list[int]] = defaultdict(list)
    for p in list(snap.merged) + list(snap.unmerged):
        if p.get("closes") is not None:
            prs_of[(p["repo"], p["closes"])].append(p["number"])

    last: dict[tuple[str, int], dict] = {}
    for p in snap.merged:
        merged_at = _ts(p.get("merged_at"))
        if p.get("closes") is None or merged_at is None or merged_at < now - window or not in_repo(p):
            continue
        key = (p["repo"], p["closes"])
        if key not in last or merged_at > _ts(last[key]["merged_at"]):
            last[key] = p

    issues, docs = [], 0
    for (r_repo, number), p in last.items():
        own = issue_rows(p)
        devs = sorted((r for r in own if r.get("rol") == "dev"), key=_start)
        if not devs:
            docs += any(r.get("rol") == "docs" for r in own)
            continue
        all_rows = own + [r for pr in prs_of[(r_repo, number)] for r in by_item.get((r_repo, "pr", str(pr)), [])]
        merged_at = _ts(p["merged_at"])
        first = min(_start(r) for r in all_rows)
        last_end = max(_end(r) for r in all_rows)
        review = sum(r.get("resultado") == "cambios" for r in all_rows)
        qa = sum(r.get("resultado") == "qa_falla" for r in all_rows)
        requests = sum(r.get("disparador") == "comment" for r in all_rows)
        issues.append({
            "repo": r_repo, "number": number, "pr": p["number"], "url": p.get("url", ""), "title": p.get("title", ""),
            "engine": devs[0].get("motor", ""), "merged_at": p["merged_at"],
            "total_s": merged_at - first, "wait_s": max(0.0, merged_at - last_end),
            "dev_min": sum(_num(r.get("duracion_min")) for r in devs),
            "review_rounds": review, "qa_fails": qa, "requests": requests,
            "api_usd": round(sum(_num(r.get("costo_estimado_usd")) for r in all_rows), 4),
            "rework": bool(review or qa or requests),
        })
    issues.sort(key=lambda i: _ts(i["merged_at"]), reverse=True)

    closed_unmerged = 0
    for p in snap.unmerged:
        closed_at = _ts(p.get("closed_at"))
        if (p.get("closes") is None or not in_repo(p) or (closed_at is not None and closed_at < now - window)
                or (p["repo"], p["closes"]) in last):
            continue
        closed_unmerged += any(r.get("rol") == "dev" for r in issue_rows(p))

    costs = project_costs(rows, snap.slots, snap.slot_costs, snap.image_usd, now, window)
    # Con todos los proyectos entra también el fijo "sin asignar" de los puestos que no trabajaron.
    cost = sum(c["cost"] for c in costs.values()) if repo is None else costs.get(repo, {}).get("cost", 0.0)
    done = len(issues)
    api = sum(i["api_usd"] for i in issues)

    by_engine = []
    groups: dict[str, list] = defaultdict(list)
    for i in issues:
        groups[i["engine"]].append(i)
    for engine, its in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        n = len(its)
        by_engine.append({
            "engine": engine, "issues": n, "dev_min_median": _median([i["dev_min"] for i in its]),
            "review_rounds": sum(i["review_rounds"] for i in its) / n, "qa_fails": sum(i["qa_fails"] for i in its) / n,
            "requests": sum(i["requests"] for i in its) / n, "api_per_issue": sum(i["api_usd"] for i in its) / n,
        })

    tz = zone(snap.tz)
    today = datetime.fromtimestamp(now, tz).date()
    first_week, this_week = _week(today - timedelta(days=days - 1)), _week(today)
    weekly = {}
    w = first_week
    while w <= this_week:
        weekly[w] = {"week": w, "merged": 0, "rework": 0}
        w += timedelta(days=7)
    for i in issues:
        wk = _week(datetime.fromtimestamp(_ts(i["merged_at"]), tz).date())
        if wk in weekly:
            weekly[wk]["merged"] += 1
            weekly[wk]["rework"] += i["rework"]

    return {
        "days": days, "repo": repo, "repos": sorted(snap.repos),
        "summary": {
            "done": done, "docs": docs, "closed_unmerged": closed_unmerged,
            "median_total_s": _median([i["total_s"] for i in issues]),
            "median_wait_s": _median([i["wait_s"] for i in issues]),
            "cost": cost, "cost_per_issue": cost / done if done else None,
            "api_per_issue": api / done if done else None,
            "no_rework_pct": 100.0 * sum(not i["rework"] for i in issues) / done if done else None,
        },
        "by_engine": by_engine,
        "weekly": list(weekly.values()),
        "issues": issues,
    }
