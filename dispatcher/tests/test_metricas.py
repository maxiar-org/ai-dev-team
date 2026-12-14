from datetime import date, datetime, timedelta, timezone

from dispatcher.metricas import RANGOS, build_metricas
from dispatcher.models import Slot
from dispatcher.view import Snapshot

NOW_DT = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)  # domingo
NOW = NOW_DT.timestamp()
SLOTS = (Slot("claude-senior", "claude", "senior"), Slot("codex-senior", "codex", "senior"))


def at(hours_ago: float) -> str:
    return (NOW_DT - timedelta(hours=hours_ago)).isoformat(timespec="seconds")


def row(repo, numero, tipo, rol, motor, inicio, fin, resultado, disparador="label", costo="0.5", puesto="claude-senior"):
    dur = (datetime.fromisoformat(fin) - datetime.fromisoformat(inicio)).total_seconds() / 60 if inicio and fin else 0
    return {"repo": repo, "numero": str(numero), "tipo": tipo, "rol": rol, "motor": motor, "disparador": disparador,
            "inicio": inicio, "fin": fin, "duracion_min": f"{dur:.1f}", "estado_final": "finished", "resultado": resultado,
            "costo_estimado_usd": costo, "puesto": puesto, "imagenes_gemini": "0"}


def merged(repo, pr, closes, hours_ago):
    return {"repo": repo, "number": pr, "url": f"https://github.com/maxiar-org/{repo}/pull/{pr}", "closes": closes,
            "created_at": at(hours_ago + 1), "merged_at": at(hours_ago), "title": f"PR {pr}"}


def snap(rows, merged_prs, unmerged=(), repos=("nikito", "qr")):
    return Snapshot(now=NOW, repos=repos, slots=SLOTS, slot_costs={"claude-senior": 100.0, "codex-senior": 0.0},
                    metrics=list(rows), merged=list(merged_prs), unmerged=list(unmerged), tz="UTC")


def issue_rows(repo, n, pr, motor="claude", start=2.0, extra=()):
    """Dev de 30 min desde `start` horas atrás, review y QA aprobados, todo termina 1 h antes del ahora."""
    return [row(repo, n, "issue", "dev", motor, at(start), at(start - 0.5), "pr_abierto"),
            row(repo, pr, "pr", "review", "codex", at(start - 0.5), at(1.5), "aprobado", puesto="codex-senior"),
            row(repo, pr, "pr", "qa", "gemini", at(1.5), at(1.0), "aprobado", puesto=""),
            *extra]


def test_rangos():
    assert RANGOS == ("7", "30", "90")


def test_issue_terminado_basico():
    m = build_metricas(snap(issue_rows("nikito", 5, 20), [merged("nikito", 20, 5, 0)]), 30, None)
    assert m["summary"]["done"] == 1 and m["summary"]["no_rework_pct"] == 100.0
    i = m["issues"][0]
    assert (i["repo"], i["number"], i["pr"], i["engine"]) == ("nikito", 5, 20, "claude")
    assert i["total_s"] == 7200 and i["wait_s"] == 3600 and i["dev_min"] == 30
    assert i["api_usd"] == 1.5 and i["rework"] is False
    assert i["url"] == "https://github.com/maxiar-org/nikito/pull/20"


def test_retrabajo_cuenta_cambios_qa_falla_y_pedidos():
    rows = (issue_rows("qr", 1, 11, extra=[row("qr", 11, "pr", "review", "codex", at(1.9), at(1.8), "cambios")])
            + issue_rows("qr", 2, 12, extra=[row("qr", 12, "pr", "qa", "gemini", at(1.9), at(1.8), "qa_falla")])
            + issue_rows("qr", 3, 13, extra=[row("qr", 3, "issue", "dev", "claude", at(1.9), at(1.8), "pr_abierto",
                                                 disparador="comment")]))
    m = build_metricas(snap(rows, [merged("qr", 11, 1, 0), merged("qr", 12, 2, 0), merged("qr", 13, 3, 0)]), 30, None)
    by = {i["number"]: i for i in m["issues"]}
    assert all(i["rework"] for i in by.values())
    assert (by[1]["review_rounds"], by[2]["qa_fails"], by[3]["requests"]) == (1, 1, 1)
    assert m["summary"]["no_rework_pct"] == 0.0


def test_por_motor():
    rows = issue_rows("qr", 1, 11, motor="codex") + issue_rows("qr", 2, 12, motor="codex") + issue_rows("qr", 3, 13)
    m = build_metricas(snap(rows, [merged("qr", 11, 1, 0), merged("qr", 12, 2, 0), merged("qr", 13, 3, 0)]), 30, None)
    assert [(e["engine"], e["issues"]) for e in m["by_engine"]] == [("codex", 2), ("claude", 1)]
    codex = m["by_engine"][0]
    assert codex["dev_min_median"] == 30 and codex["review_rounds"] == 0 and codex["api_per_issue"] == 1.5


def test_filtro_por_proyecto_y_rango():
    old = 10 * 24
    rows = issue_rows("qr", 1, 11) + issue_rows("nikito", 2, 12) + issue_rows("qr", 3, 13, start=old + 2)
    prs = [merged("qr", 11, 1, 0), merged("nikito", 12, 2, 0), merged("qr", 13, 3, old)]
    assert [i["number"] for i in build_metricas(snap(rows, prs), 30, "qr")["issues"]] == [1, 3]
    assert {i["number"] for i in build_metricas(snap(rows, prs), 7, None)["issues"]} == {1, 2}


def test_cerrados_sin_merge():
    rows = issue_rows("qr", 1, 11) + [row("qr", 4, "issue", "dev", "codex", at(5), at(4), "pr_abierto")]
    unmerged = [{"repo": "qr", "number": 14, "closes": 4, "merged_at": None, "closed_at": at(3)},
                {"repo": "qr", "number": 15, "closes": 99, "merged_at": None, "closed_at": at(3)}]
    m = build_metricas(snap(rows, [merged("qr", 11, 1, 0)], unmerged), 30, None)
    assert m["summary"]["closed_unmerged"] == 1


def test_docs_se_cuentan_aparte():
    rows = [row("qr", 7, "issue", "docs", "codex", at(3), at(2), "pr_abierto")]
    m = build_metricas(snap(rows, [merged("qr", 17, 7, 0)]), 30, None)
    assert m["summary"]["docs"] == 1 and m["summary"]["done"] == 0


def test_semanas():
    m = build_metricas(snap(issue_rows("qr", 1, 11), [merged("qr", 11, 1, 0)]), 30, None)
    weeks = [w["week"] for w in m["weekly"]]
    assert len(weeks) == 5 and all(w.weekday() == 0 for w in weeks) and weeks == sorted(weeks)
    assert m["weekly"][-1] == {"week": date(2026, 12, 7), "merged": 1, "rework": 0}


def test_metricas_tolera_filas_incompletas():
    rows = issue_rows("qr", 1, 11) + [
        {"repo": "qr", "numero": "", "rol": "dev", "inicio": "", "fin": ""},
        {"repo": "qr", "numero": "1", "tipo": "issue", "rol": "fix", "inicio": at(1.8), "duracion_min": "",
         "costo_estimado_usd": ""},
    ]
    m = build_metricas(snap(rows, [merged("qr", 11, 1, 0)]), 30, None)
    assert m["summary"]["done"] == 1 and m["issues"][0]["api_usd"] == 1.5


def test_metricas_ignora_prs_sin_agente():
    prs = [merged("qr", 30, None, 0), merged("qr", 31, 42, 0)]  # sin "Closes" y un issue sin filas en el CSV
    m = build_metricas(snap(issue_rows("qr", 1, 11), prs, [{"repo": "qr", "number": 32, "closes": None}]), 30, None)
    assert m["summary"]["done"] == 0 and m["summary"]["closed_unmerged"] == 0


def test_metricas_issue_con_dos_prs_cuenta_una_vez():
    rows = issue_rows("qr", 1, 11) + [row("qr", 1, "issue", "dev", "claude", at(0.9), at(0.8), "pr_abierto")]
    m = build_metricas(snap(rows, [merged("qr", 11, 1, 0.5), merged("qr", 12, 1, 0)]), 30, None)
    assert m["summary"]["done"] == 1 and m["issues"][0]["pr"] == 12


def test_metricas_vacio():
    m = build_metricas(snap([], []), 30, None)
    s = m["summary"]
    assert s["done"] == 0 and s["median_total_s"] is None and s["median_wait_s"] is None
    assert s["cost_per_issue"] is None and s["api_per_issue"] is None and s["no_rework_pct"] is None
    assert m["by_engine"] == [] and m["issues"] == [] and m["repos"] == ["nikito", "qr"]
