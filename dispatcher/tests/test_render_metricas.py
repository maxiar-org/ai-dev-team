import re
from datetime import date

from dispatcher.render_metricas import render_metricas

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def metricas(**over):
    m = {
        "days": 30, "repo": None, "repos": ["nikito", "q<b>r"],
        "summary": {"done": 14, "docs": 2, "closed_unmerged": 2, "median_total_s": 6.2 * 3600, "median_wait_s": 1800.0,
                    "cost": 137.2, "cost_per_issue": 9.8, "api_per_issue": 0.35, "no_rework_pct": 64.3},
        "by_engine": [{"engine": "codex", "issues": 8, "dev_min_median": 22.0, "review_rounds": 1.1, "qa_fails": 0.5,
                       "requests": 0.9, "api_per_issue": 0.18},
                      {"engine": "claude", "issues": 5, "dev_min_median": 38.0, "review_rounds": 0.4, "qa_fails": 0.2,
                       "requests": 0.6, "api_per_issue": 0.62}],
        "weekly": [{"week": date(2026, 11, 30), "merged": 3, "rework": 1}, {"week": date(2026, 12, 7), "merged": 5, "rework": 2}],
        "issues": [{"repo": "nikito", "number": 5, "pr": 20, "url": "https://github.com/maxiar-org/nikito/pull/20",
                    "title": "PR <b>veinte</b>", "engine": "claude", "merged_at": "2026-12-13T12:00:00+00:00",
                    "total_s": 7200.0, "wait_s": 3600.0, "dev_min": 30.0, "review_rounds": 1, "qa_fails": 0, "requests": 0,
                    "api_usd": 1.5, "rework": True}],
    }
    m.update(over)
    return m


def test_metricas_muestra_tiles_motor_y_tabla():
    html = render_metricas(metricas(), 0.0)
    for text in ("Issues terminados", "Hasta el merge", "Costo por issue", "Sin retrabajo", "64 %", "USD 9,80", "6,2 h"):
        assert text in html
    assert html.count('<tr class="engine">') == 2
    assert 'href="https://github.com/maxiar-org/nikito/pull/20"' in html and "nikito#5" in html


def test_metricas_controles():
    html = render_metricas(metricas(repo="nikito"), 0.0)
    for r in ("7", "30", "90"):
        assert f'href="/metricas?rango={r}&amp;proyecto=nikito"' in html
    assert 'href="/metricas?rango=30&amp;proyecto=nikito" aria-current="page"' in html
    assert 'href="/metricas?rango=30">Todos</a>' in html
    assert 'href="/metricas?rango=30&amp;proyecto=q%3Cb%3Er"' in html
    assert 'href="/">Volver al estado</a>' in html


def test_metricas_escapa_y_sin_emoji():
    html = render_metricas(metricas(), 0.0)
    assert "<b>veinte</b>" not in html and "q<b>r" not in html
    assert not EMOJI.search(html)


def test_metricas_vacio_render():
    empty = metricas(summary={"done": 0, "docs": 0, "closed_unmerged": 0, "median_total_s": None, "median_wait_s": None,
                              "cost": 0.0, "cost_per_issue": None, "api_per_issue": None, "no_rework_pct": None},
                     by_engine=[], issues=[], weekly=[])
    assert "Sin issues terminados en este rango" in render_metricas(empty, 0.0)
