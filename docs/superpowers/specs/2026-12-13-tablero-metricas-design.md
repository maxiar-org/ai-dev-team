# Tablero de métricas del equipo

Fecha: 2026-12-13 · Estado: propuesta

## Para qué

Responder con datos si el equipo funciona y si conviene: cuánto tarda un issue, cuánto retrabajo hay, cuánto cuesta y cómo rinde cada motor. Sirve para dos decisiones pendientes:

- comparar Claude contra Codex, y ver si conviene usar Sonnet para los fixes;
- tener números para mostrar si el proyecto se usa en el trabajo o se ofrece como consultoría.

## Qué hay hoy

- `metrics.csv` tiene una fila por conversación: repo, número, rol, motor, puesto, disparador (`label`, `comment`, `conflict`, `resume`), duración, tokens, costo estimado y resultado (`pr_abierto`, `aprobado`, `cambios`, `qa_falla`, `needs_human`, `limite`, …).
- `estado` ya busca cada 10 minutos los PRs mergeados y los issues cerrados de los últimos 30 días (`search_since`, sin paginar, 100 resultados como máximo).
- La sección de consumo ya calcula costo por issue, retrabajo por issue, tiempos de flujo (`flow_times`) y costo por proyecto. El tablero reutiliza esas funciones en vez de duplicarlas.

## Enfoques considerados

- **A. Todo dentro de `estado` (elegido).** Una función pura cruza el CSV con los PRs mergeados y una página nueva lo muestra. No suma servicios ni datos guardados, y se calcula con todo el historial del CSV.
- B. El dispatcher anota una fila por issue al mergear o cerrar. Los datos quedan congelados, pero hay que seguir los merges y el registro arranca vacío.
- C. Exportar a Grafana. Es mucho para unas diez preguntas fijas y suma un servicio y otro acceso.

## Diseño

**Dónde se ve:** `https://estado.maxiar.dev/metricas`, con un enlace «Ver métricas» en la sección de consumo y presupuesto. Parámetros: `?rango=7|30|90` (30 por defecto) y `?proyecto=<repo>` (todos por defecto). El JSON sale por `GET /api/metricas` con los mismos parámetros. Está detrás de Access, como el resto.

```
Métricas · últimos 30 días · [todos ▾ nikito · agent-playground]   [7 | 30 | 90]
┌──────────────┬────────────────┬──────────────┬──────────────────────┐
│ 14 issues    │ 6,2 h mediana  │ USD 9,80     │ 64 % sin retrabajo   │
│ terminados   │ hasta el merge │ por issue    │ (2 cerrados sin merge)│
└──────────────┴────────────────┴──────────────┴──────────────────────┘
Por motor (quién programó)
         issues  dev (med)  rondas review  QA falla  pedidos tuyos  costo API eq.
Claude      5     38 min        0,4          0,2         0,6          USD 3,10
Codex       8     22 min        1,1          0,5         0,9          USD 1,40
Por semana:  ▇▇ mergeados   ▃ con retrabajo
Issues del rango (tabla): issue · motor · tiempo total · espera tuya · rondas · costo
```

**Definiciones** (la unidad es el issue terminado, es decir, un issue con un PR de agente mergeado dentro del rango):

- El PR se vincula a su issue con `closes` o con la rama `agent/<n>-`. Las filas del CSV del PR (review, fix, QA) se suman a ese issue.
- **Inicio:** la primera conversación del issue en el CSV, no la fecha en que se creó. Un issue que estuvo semanas en Backlog no infla el tiempo.
- **Tiempo hasta el merge:** desde el inicio hasta `merged_at`. Se muestra la mediana. **Espera tuya:** desde que termina la última conversación hasta el merge.
- **Motor del issue:** el del primer `dev`.
- **Retrabajo:** cualquier resultado `cambios`, cualquier `qa_falla` o cualquier conversación con disparador `comment` (un pedido tuyo con `@openhands`). «Sin retrabajo» quiere decir que no hubo ninguno de los tres.
- **Cerrados sin merge:** PRs de agente (rama `agent/`) cerrados sin mergear. Necesita una búsqueda nueva: `is:pr is:closed is:unmerged`.
- **Costo:** se muestran dos.
  - El real: el fijo de cada puesto repartido por minutos, como hoy en `project_costs`, más las imágenes.
  - El equivalente en API: la suma de `costo_estimado_usd`. Sirve para estimar cuánto costaría sin suscripciones.

**Cambios técnicos:**

- La búsqueda de `estado` pasa a 90 días y pagina (hasta 1000 resultados). Suma la de PRs cerrados sin merge. Sigue cacheada 10 minutos.
- Un módulo nuevo y puro, `dispatcher/metricas.py` (`build_metricas(merged, unmerged, rows, now, days, repo) -> dict`), con sus tests en `tests/test_metricas.py`. El HTML va a `render.py`, con gráficos de `charts.py` sin JS.
- El cálculo sale del CSV y de las búsquedas que ya están en memoria. No usa LLM ni guarda nada nuevo.

## Fuera de alcance

- Histórico más allá de lo que tengan el CSV y la búsqueda de GitHub (90 días).
- Métricas de docs (`agent:docs`): por ahora se cuentan aparte, solo como total.
- Alertas nuevas. Las de presupuesto siguen como están.
- Tocar el dispatcher o el formato del CSV.

## Queda para quien lo construya

El estilo visual (sigue el de la pantalla de estado), cómo se ven los vacíos (sin datos en el rango) y si la tabla por issue se pagina.
