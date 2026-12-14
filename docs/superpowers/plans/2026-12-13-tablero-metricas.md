# Tablero de métricas: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Agregar al servicio `estado` una página `/metricas` (y `/api/metricas`) que muestre, por rango de 7, 30 o 90 días y por proyecto, cuánto tarda un issue, cuánto retrabajo hay, cuánto cuesta y cómo rinde cada motor.

**Architecture:** El recolector de `estado` amplía la búsqueda de GitHub a 90 días (paginada) y suma los PRs cerrados sin merge. Una función pura, `build_metricas`, cruza esa búsqueda con `metrics.csv`. `Page` guarda el último `Snapshot` y la página se arma en cada pedido con los parámetros de la URL. No toca el dispatcher ni el formato del CSV.

**Tech Stack:** Python 3.12, `http.server`, httpx, pytest con respx. El HTML y el CSS van sin JS, reutilizando `render.CSS` y `charts.py`.

**Spec:** `docs/superpowers/specs/2026-12-13-tablero-metricas-design.md`

## Global Constraints

- Sin servicios nuevos, sin LLM y sin archivos nuevos en disco: todo sale de `metrics.csv` y de las búsquedas en memoria.
- Rangos válidos de `/metricas`: `7`, `30` y `90`. Por defecto, `30`. Un rango o un proyecto desconocidos vuelven al valor por defecto (30 y todos).
- La unidad es el **issue terminado**: un PR mergeado dentro del rango con `closes` = N, donde (repo, N) tiene al menos una fila `rol=dev` en el CSV. Los issues de `rol=docs` se cuentan aparte, solo como total.
- **Inicio:** el menor `inicio` de las filas del issue y de su PR. **Total:** desde el inicio hasta `merged_at`. **Espera tuya:** desde el mayor `fin` de esas filas hasta `merged_at`, con un mínimo de 0.
- **Motor del issue:** el `motor` de la primera fila `rol=dev`, ordenada por `inicio`.
- **Retrabajo:** `resultado=cambios`, `resultado=qa_falla` o `disparador=comment`. «Sin retrabajo» quiere decir que ninguna de las tres aparece en las filas del issue ni en las de su PR.
- **Costo real:** la suma de `project_costs(...)[repo]["cost"]` de los repos filtrados (con todos los proyectos, también entra «sin asignar»). **Costo API equivalente:** la suma de `costo_estimado_usd`.
- Todo el texto va en español rioplatense, sin emojis, y escapando todo lo que venga de afuera, como en `render.py`.
- Para correr los tests: `cd dispatcher && uv run pytest`.

## Review Focus

1. **Filas viejas o incompletas del CSV** (sin `puesto` o `fin`, o con `numero` o `duracion_min` vacíos): se saltean o cuentan 0, y nunca rompen la página. Lo cubre el test `test_metricas_tolera_filas_incompletas` (Task 2).
2. **PRs sin `closes`, o que cierran un issue sin filas en el CSV** (PRs hechos a mano): no cuentan como terminados ni como cerrados sin merge. Lo cubre `test_metricas_ignora_prs_sin_agente` (Task 2).
3. **El mismo issue con dos PRs mergeados:** cuenta una sola vez, con el último merge. Lo cubre `test_metricas_issue_con_dos_prs_cuenta_una_vez` (Task 2).
4. **Rango o proyecto desconocidos en la URL, o texto con HTML en `proyecto`:** vuelve al valor por defecto y nunca se refleja sin escapar. Lo cubre `test_metricas_parametros_invalidos` (Task 4).
5. **Sin datos en el rango, o el `Snapshot` todavía no cargó:** la página dice «Sin issues terminados en este rango» o «Cargando…» (503 en la API), sin dividir por cero. Lo cubren `test_metricas_vacio` (Task 2) y `test_metricas_antes_de_cargar` (Task 4).

---

### Task 1: Búsqueda de 90 días, paginada y con PRs cerrados sin merge

**Files:**
- Modify: `dispatcher/src/dispatcher/github.py` (`search_since`)
- Modify: `dispatcher/src/dispatcher/view.py` (`Snapshot`)
- Modify: `dispatcher/src/dispatcher/estado.py` (`Collector.collect.consumo`)
- Test: `dispatcher/tests/test_github.py`, `dispatcher/tests/test_estado.py`

**Interfaces:**
- Produces: `Snapshot.unmerged: list[dict]`, con el mismo formato que `snap.merged` y `merged_at` en `None`. `snap.merged` y `snap.closed` ahora cubren 90 días.
- Produces: `GitHubClient.search_since(query) -> list[dict]`, que sigue el `Link: next` hasta 10 páginas (1000 resultados).

- [ ] **Step 1: Crear la rama y commitear el spec y el plan**

```bash
git checkout -b feat/tablero-metricas
git add docs/superpowers/specs/2026-12-13-tablero-metricas-design.md docs/superpowers/plans/2026-12-13-tablero-metricas.md
git commit -m "docs: spec y plan del tablero de métricas"
```

- [ ] **Step 2: Escribir los tests que fallan**

- `test_search_since_pagina` (test_github): respx con dos respuestas. La primera trae 1 ítem y `Link: <https://api.github.com/search/issues?q=x&page=2>; rel="next"`; la segunda trae 1 ítem sin `Link`. `assert [i["number"] for i in items] == [1, 2]`.
- `test_collector_busca_90_dias_y_no_mergeados` (test_estado): un `RecordingGH` que guarda las consultas. Después de `collect(now=NOW)`, una consulta contiene `is:pr is:closed is:unmerged`, todas las de período usan `>=` con la fecha `NOW - 90*86400` y `snap.unmerged` tiene lo que devolvió esa consulta.
- Actualizar `test_period_searches_are_cached`: ahora son 3 llamadas por recolección (`calls == 3`, después `6`). Además, `SearchGH` tiene que devolver `[]` para `is:unmerged`, así `snap.merged` no se mezcla.

- [ ] **Step 3: Correr los tests y ver que fallan**

Run: `cd dispatcher && uv run pytest tests/test_github.py tests/test_estado.py -q`
Expected: fallan `test_search_since_pagina`, `test_collector_busca_90_dias_y_no_mergeados` y `test_period_searches_are_cached`.

- [ ] **Step 4: Implementar**

- `search_since`: un bucle sobre `resp.links.get("next")`, como en `_paginate`, con un tope de 10 páginas.
- `Snapshot`: `unmerged: list[dict] = field(default_factory=list)`.
- `consumo()`: `since` a 90 días y una tercera búsqueda, `f"org:{self.org} is:pr is:closed is:unmerged closed:>={since}"`. `_period` pasa a ser `(cuándo, cerrados, mergeados, no_mergeados)` y el `finally` copia los tres al `snap`.
- `_budget` y `flow_times` ya filtran por ventana; no se tocan.

- [ ] **Step 5: Correr toda la suite y ver que pasa**

Run: `cd dispatcher && uv run pytest -q`
Expected: todo en verde.

- [ ] **Step 6: Commit**

```bash
git add dispatcher/src/dispatcher/github.py dispatcher/src/dispatcher/view.py dispatcher/src/dispatcher/estado.py dispatcher/tests/test_github.py dispatcher/tests/test_estado.py
git commit -m "feat(estado): búsqueda de 90 días, paginada y con PRs cerrados sin merge"
```

### Task 2: `build_metricas`, el cálculo puro

**Files:**
- Create: `dispatcher/src/dispatcher/metricas.py`
- Test: `dispatcher/tests/test_metricas.py`

**Interfaces:**
- Consumes: `Snapshot` (con `merged`, `unmerged`, `metrics`, `repos`, `slots`, `slot_costs`, `image_usd`, `tz`, `now`) de Task 1; `team_report.project_costs`, `team_report._median` y `team_report._ts`.
- Produces:

```python
RANGOS = ("7", "30", "90")

def build_metricas(snap: Snapshot, days: int, repo: str | None) -> dict
# {
#   "days": int, "repo": str | None, "repos": list[str],
#   "summary": {"done": int, "docs": int, "closed_unmerged": int,
#               "median_total_s": float | None, "median_wait_s": float | None,
#               "cost": float, "cost_per_issue": float | None, "api_per_issue": float | None,
#               "no_rework_pct": float | None},          # 0..100
#   "by_engine": [{"engine": str, "issues": int, "dev_min_median": float | None,
#                  "review_rounds": float, "qa_fails": float, "requests": float,
#                  "api_per_issue": float}],             # promedios por issue; orden: issues desc, después engine
#   "weekly": [{"week": date, "merged": int, "rework": int}],  # lunes de cada semana en snap.tz, todas las del rango, en orden
#   "issues": [{"repo": str, "number": int, "pr": int, "url": str, "engine": str,
#               "total_s": float, "wait_s": float, "dev_min": float,
#               "review_rounds": int, "qa_fails": int, "requests": int,
#               "api_usd": float, "rework": bool, "merged_at": str}],  # orden: merged_at desc
# }
```

- [ ] **Step 1: Escribir los tests que fallan**

Fixture: un `Snapshot` con `now = 2026-12-13T12:00:00Z`, `tz="UTC"`, `repos=("nikito", "qr")`, un puesto `claude-senior` con un costo de 100 y otro `codex-senior` con un costo de 0. Filas del CSV armadas con un helper `row(repo, numero, tipo, rol, motor, inicio, fin, resultado, disparador="label", costo="0.5", puesto="claude-senior")`.

- `test_issue_terminado_basico`: nikito#5. Dev de Claude de 10:00 a 10:30 (`pr_abierto`), review de Codex en el PR #20 (`aprobado`), QA en #20 (`aprobado`) hasta las 11:00 y merge del #20 (`closes: 5`) a las 12:00. Se espera:
  - `summary["done"] == 1` y `no_rework_pct == 100.0`;
  - en `issues[0]`: `total_s == 7200`, `wait_s == 3600`, `engine == "claude"`, `dev_min == 30` y `api_usd == 1.5`.
- `test_retrabajo_cuenta_cambios_qa_falla_y_pedidos`: tres issues, uno con `cambios` en el PR, otro con `qa_falla` y otro con una fila `disparador=comment`. Los tres tienen `rework is True` y los contadores en 1, y `no_rework_pct == 0.0`.
- `test_por_motor`: dos issues de Codex y uno de Claude. `by_engine[0]["engine"] == "codex"`, con `issues == 2` y promedios correctos.
- `test_filtro_por_proyecto_y_rango`: con `repo="qr"` solo entran los de qr. Con `days=7`, un merge de hace 10 días no entra.
- `test_cerrados_sin_merge`: un PR en `unmerged` con `closes` de un issue con fila dev da `closed_unmerged == 1`.
- `test_docs_se_cuentan_aparte`: un issue que solo tiene `rol=docs` da `docs == 1` y `done == 0`.
- `test_semanas`: con `days=30` salen 5 semanas cuyo `week` es lunes, y el merge cae en la semana que corresponde.
- `test_metricas_tolera_filas_incompletas` (Review Focus 1).
- `test_metricas_ignora_prs_sin_agente` (Review Focus 2).
- `test_metricas_issue_con_dos_prs_cuenta_una_vez` (Review Focus 3): `done == 1` y `issues[0]["pr"]` es el del último merge.
- `test_metricas_vacio` (Review Focus 5): `done == 0`, las medianas y `cost_per_issue` en `None`, `no_rework_pct is None` y `by_engine == []`.

- [ ] **Step 2: Correr los tests y ver que fallan**

Run: `cd dispatcher && uv run pytest tests/test_metricas.py -q`
Expected: FAIL con `ModuleNotFoundError: dispatcher.metricas`.

- [ ] **Step 3: Implementar `build_metricas` en `dispatcher/src/dispatcher/metricas.py`**

Enfoque:
1. Agrupar los merges en rango por (repo, closes) y quedarse con el último.
2. Las filas del issue son las de `tipo=issue, numero=N` más las de `tipo=pr, numero=<pr>`. Se usan todos los PRs, mergeados y no mergeados, que cierran ese issue.
3. Saltear las filas sin `inicio` válido.
4. El costo real sale de `project_costs(snap.metrics, snap.slots, snap.slot_costs, snap.image_usd, snap.now, days*86400)`.

- [ ] **Step 4: Correr los tests y ver que pasan**

Run: `cd dispatcher && uv run pytest tests/test_metricas.py -q`
Expected: todo en verde.

- [ ] **Step 5: Commit**

```bash
git add dispatcher/src/dispatcher/metricas.py dispatcher/tests/test_metricas.py
git commit -m "feat(estado): cálculo de métricas por issue, motor y semana"
```

### Task 3: Página HTML de métricas

**Files:**
- Create: `dispatcher/src/dispatcher/render_metricas.py`
- Modify: `dispatcher/src/dispatcher/render.py` (`_budget`: el enlace)
- Test: `dispatcher/tests/test_render_metricas.py`, `dispatcher/tests/test_render.py`

**Interfaces:**
- Consumes: el dict de `build_metricas` (Task 2); `render.CSS`, `render.FONTS`, `render._usd`, `render._dur` y `charts.fmt_hours`.
- Produces: `render_metricas(m: dict, updated: float) -> str` (documento HTML completo).

- [ ] **Step 1: Escribir los tests que fallan**

- `test_metricas_muestra_tiles_motor_y_tabla`:
  - las tiles «Issues terminados», «Hasta el merge», «Costo por issue» y «Sin retrabajo» con sus valores formateados (`_dur`, `_usd`, `64 %`);
  - una fila por motor;
  - una fila por issue, con un enlace al PR.
- `test_metricas_controles`: los enlaces a `?rango=7`, `30` y `90` conservan `&proyecto=` y el actual lleva `aria-current="page"`; hay una opción por repo más «Todos»; hay un enlace «Volver al estado» a `/`.
- `test_metricas_escapa_y_sin_emoji`: un título o un repo con `<b>` sale escapado y no hay emojis (usar el `EMOJI` de test_render).
- `test_metricas_vacio_render`: «Sin issues terminados en este rango».
- En test_render, `test_budget_enlaza_metricas`: `render(view, "30")` contiene `href="/metricas?rango=30"`.

- [ ] **Step 2: Correr los tests y ver que fallan**

Run: `cd dispatcher && uv run pytest tests/test_render_metricas.py tests/test_render.py -q`
Expected: FAIL.

- [ ] **Step 3: Implementar**

- La estructura sigue el boceto del spec: encabezado con el rango y el proyecto, cuatro tiles, una tabla por motor, barras semanales y una tabla por issue.
- Las barras semanales son dos `hbars` por semana (mergeados y con retrabajo), con `engine="claude"` y `engine="codex"` para tomar los colores existentes.
- El filtro de proyecto se arma con enlaces (`<nav class="seg-ctl">`), no con `<select>`, porque la página no usa JS.
- El enlace a métricas va en `_budget`, como `<a class="btn-line" href="/metricas?rango={rango}">Ver métricas</a>`, al lado de los botones de período.

- [ ] **Step 4: Correr toda la suite y ver que pasa**

Run: `cd dispatcher && uv run pytest -q`
Expected: todo en verde.

- [ ] **Step 5: Commit**

```bash
git add dispatcher/src/dispatcher/render_metricas.py dispatcher/src/dispatcher/render.py dispatcher/tests/test_render_metricas.py dispatcher/tests/test_render.py
git commit -m "feat(estado): página de métricas y enlace desde consumo"
```

### Task 4: Rutas `/metricas` y `/api/metricas`, y documentación

**Files:**
- Modify: `dispatcher/src/dispatcher/estado.py` (`Page`, `refresh`, `serve.Handler.do_GET`)
- Modify: `README.md` (sección «Estado de todo»), `docs/src/content/docs/guia/operacion.md` y `docs/bitacora.md`
- Test: `dispatcher/tests/test_estado.py`

**Interfaces:**
- Consumes: `build_metricas` y `RANGOS` (Task 2); `render_metricas` (Task 3).
- Produces: `Page.update(html, generated_at, view=None, snap=None)`, que guarda `self.snap` solo si viene; `Page.metricas(rango: str, proyecto: str | None) -> tuple[int, str]` y `Page.metricas_api(rango, proyecto) -> tuple[int, bytes]`. `refresh` pasa `snap=` y, si falla, deja `page.snap = None`.

- [ ] **Step 1: Escribir los tests que fallan**

- `test_metricas_render_desde_snapshot`: un `Page` con `update(..., snap=snap)` y `page.metricas("30", None)` devuelve `(200, html)` con «Métricas».
- `test_metricas_api_json`: `metricas_api("90", "qr")` da 200, y el JSON trae `days == 90` y `repo == "qr"`. Las fechas se serializan con `default=str`.
- `test_metricas_parametros_invalidos` (Review Focus 4):
  - `metricas("365", "<script>")` se comporta como `("30", None)`;
  - la salida no contiene `<script>`.
- `test_metricas_antes_de_cargar` (Review Focus 5): sin `snap`, el HTML da `(200, …Cargando…)` y la API da `(503, …)`.
- `test_refresh_guarda_snapshot`: después de `refresh(page, collector, now)`, `page.snap` no es `None`.

- [ ] **Step 2: Correr los tests y ver que fallan**

Run: `cd dispatcher && uv run pytest tests/test_estado.py -q`
Expected: fallan los nuevos.

- [ ] **Step 3: Implementar**

- En `do_GET`, antes del HTML general: `/metricas` usa `rango = query.get("rango", ["30"])[0]` y `proyecto = query.get("proyecto", [None])[0]`, y `/api/metricas` hace lo mismo con JSON. Un proyecto vale solo si está en `snap.repos`.
- Se renderiza en cada pedido, porque es barato. `Page.lock` protege la lectura de `snap`.

- [ ] **Step 4: Documentar**

- `README.md`: en «Estado de todo», una línea sobre `/metricas?rango=7|30|90&proyecto=<repo>` y `/api/metricas`, con las definiciones de retrabajo y de espera en una frase.
- `operacion.md`: lo mismo, en la sección del estado.
- `bitacora.md`: una entrada «2026-12-13: tablero de métricas» con el enlace al spec.

- [ ] **Step 5: Verificar**

Run: `cd dispatcher && uv run pytest -q && uv run python ../scripts/estado-demo.py /tmp/estado`
Expected: todo en verde y la demo se genera sin errores. Si el script de demo no cubre `/metricas`, agregarle que escriba `metricas.html` con `render_metricas(build_metricas(snap, 30, None), now)`.

Run: `cd docs && npm ci && npm run build`
Expected: el build termina sin errores.

- [ ] **Step 6: Commit**

```bash
git add dispatcher/src/dispatcher/estado.py dispatcher/tests/test_estado.py README.md docs/src/content/docs/guia/operacion.md docs/bitacora.md scripts/estado-demo.py
git commit -m "feat(estado): rutas /metricas y /api/metricas, y documentación"
```

Después del merge, el despliegue en el mini-PC se hace como siempre (skill `/desplegar` del operador). No forma parte de este plan.
