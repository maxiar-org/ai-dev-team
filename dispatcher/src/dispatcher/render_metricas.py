"""HTML de /metricas, a partir del dict de metricas.build_metricas. Sin JS; los estilos son los de render.CSS."""

from __future__ import annotations

from html import escape
from urllib.parse import quote

from .charts import day_label, hbars
from .metricas import RANGOS
from .render import CSS, FONTS, _dur, _usd


def _url(rango: str, repo: str | None) -> str:
    return f"/metricas?rango={rango}" + (f"&proyecto={quote(repo, safe='')}" if repo else "")


def _link(rango: str, repo: str | None, text: str, current: bool) -> str:
    cur = ' aria-current="page"' if current else ""
    return f'<a href="{escape(_url(rango, repo), quote=True)}"{cur}>{escape(text)}</a>'


def _num(x: float | None, digits: int = 1) -> str:
    return "—" if x is None else f"{x:.{digits}f}".replace(".", ",")


def _controls(m: dict) -> str:
    rango, repo = str(m["days"]), m["repo"]
    periods = "".join(_link(r, repo, f"{r} días", r == rango) for r in RANGOS)
    projects = _link(rango, None, "Todos", repo is None) + "".join(_link(rango, r, r, r == repo) for r in m["repos"])
    return (f'<nav class="seg-ctl" aria-label="Proyecto">{projects}</nav>'
            f'<nav class="seg-ctl" aria-label="Período">{periods}</nav>')


def _tiles(s: dict) -> str:
    pct = "—" if s["no_rework_pct"] is None else f'{round(s["no_rework_pct"])} %'
    tiles = [
        ("Issues terminados", str(s["done"]), f'{s["docs"]} de docs aparte · {s["closed_unmerged"]} cerrados sin merge'),
        ("Hasta el merge", _dur(s["median_total_s"]), f'mediana · espera tuya {_dur(s["median_wait_s"])}'),
        ("Costo por issue", _usd(s["cost_per_issue"]) if s["cost_per_issue"] is not None else "—",
         f'real (fijo prorrateado) · API equivalente {_usd(s["api_per_issue"]) if s["api_per_issue"] is not None else "—"}'),
        ("Sin retrabajo", pct, "sin cambios de review, QA falla ni pedidos tuyos"),
    ]
    return '<div class="tiles">' + "".join(
        f'<div class="tile"><span class="lbl">{t}</span><b>{escape(v)}</b><span>{escape(sub)}</span></div>'
        for t, v, sub in tiles) + "</div>"


def _engines(m: dict) -> str:
    rows = "".join(
        f'<tr class="engine"><th scope="row" class="l mono">{escape(e["engine"])}</th><td>{e["issues"]}</td>'
        f'<td>{_dur(e["dev_min_median"] * 60 if e["dev_min_median"] is not None else None)}</td>'
        f'<td>{_num(e["review_rounds"])}</td><td>{_num(e["qa_fails"])}</td><td>{_num(e["requests"])}</td>'
        f'<td>{_usd(e["api_per_issue"])}</td></tr>' for e in m["by_engine"])
    return ('<div style="display:flex;flex-direction:column;gap:10px"><h3>Por motor <span class="muted">· quién programó; '
            'promedios por issue</span></h3><div class="scroll"><table style="min-width:620px"><thead><tr>'
            '<th scope="col" class="l">Motor</th><th scope="col">Issues</th><th scope="col">Dev (mediana)</th>'
            '<th scope="col">Rondas de review</th><th scope="col">QA falla</th><th scope="col">Pedidos tuyos</th>'
            f'<th scope="col">API equivalente</th></tr></thead><tbody>{rows}</tbody></table></div></div>')


def _weekly(m: dict) -> str:
    top = max((w["merged"] for w in m["weekly"]), default=0) or 1
    bars = []
    for w in m["weekly"]:
        label = "Semana del " + day_label(w["week"], False)
        bars.append(hbars([
            {"label": label, "value": f'{w["merged"]} mergeados', "fraction": w["merged"] / top, "engine": "claude",
             "title": f'{label}: {w["merged"]} mergeados'},
            {"label": "", "value": f'{w["rework"]} con retrabajo', "fraction": w["rework"] / top, "engine": "codex",
             "title": f'{label}: {w["rework"]} con retrabajo'},
        ]))
    return f'<figure><figcaption>Por semana</figcaption>{"".join(bars)}</figure>'


def _issues(m: dict) -> str:
    rows = "".join(
        f'<tr><th scope="row" class="l"><a href="{escape(i["url"], quote=True)}">{escape(i["repo"])}#{i["number"]}</a>'
        f' <span class="muted">{escape(i.get("title", ""))}</span></th><td class="mono">{escape(i["engine"])}</td>'
        f'<td>{_dur(i["total_s"])}</td><td>{_dur(i["wait_s"])}</td><td>{i["review_rounds"]}</td><td>{i["qa_fails"]}</td>'
        f'<td>{i["requests"]}</td><td>{_usd(i["api_usd"])}</td></tr>' for i in m["issues"])
    return ('<div style="display:flex;flex-direction:column;gap:10px"><h3>Issues del rango</h3><div class="scroll">'
            '<table style="min-width:760px"><thead><tr><th scope="col" class="l">Issue</th><th scope="col">Motor</th>'
            '<th scope="col">Total</th><th scope="col">Espera tuya</th><th scope="col">Rondas</th><th scope="col">QA falla</th>'
            f'<th scope="col">Pedidos</th><th scope="col">API eq.</th></tr></thead><tbody>{rows}</tbody></table></div></div>')


def render_metricas(m: dict, updated: float) -> str:
    scope = escape(m["repo"]) if m["repo"] else "todos los proyectos"
    if m["summary"]["done"]:
        body = _tiles(m["summary"]) + _engines(m) + _weekly(m) + _issues(m)
    else:
        body = _tiles(m["summary"]) + '<p class="muted">Sin issues terminados en este rango.</p>'
    return "".join([
        '<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        f'<title>Métricas · AI Dev Team</title><link rel="preconnect" href="https://fonts.googleapis.com">'
        f'<link rel="stylesheet" href="{FONTS}"><style>{CSS}</style></head><body><div class="wrap">',
        f'<header class="top"><div><div class="eyebrow">maxiar-org · AI Dev Team</div><h1>Métricas</h1>'
        f'<div class="muted">Últimos {m["days"]} días · {scope}</div></div>'
        f'<div class="pills"><a class="btn-line" href="/">Volver al estado</a></div></header>',
        f'<section class="card" aria-labelledby="h-metricas"><div class="sec-head"><h2 id="h-metricas">Rendimiento del equipo</h2>'
        f'{_controls(m)}</div>{body}</section>',
        '<footer>AI Dev Team · métricas de metrics.csv y GitHub</footer></div></body></html>',
    ])
