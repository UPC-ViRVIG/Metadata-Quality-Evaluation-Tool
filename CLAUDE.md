# ECHOES Metadata Quality Evaluation Tool

A visualization-driven metadata quality evaluation tool for digital cultural heritage Linked Data, built as part of the ECHOES European cultural heritage initiative. This is also the subject of a master's thesis: "A Visualization Tool for Metadata Quality Evaluation in Digital Cultural Heritage."

Two independently runnable applications communicate over HTTP:

- **backend/** — FastAPI, does all evaluation logic
- **frontend/** — Plotly Dash, interactive dashboard
- A **CLI** (`backend/cli/cli.py`) provides a server-free entry point into the same evaluation pipeline for scripted/reproducible workflows.

## Technology Stack

**Backend:** Python, FastAPI (API layer, Pydantic request/response validation), Uvicorn (ASGI server), RDFLib (RDF parsing/serialization/SPARQL), pySHACL (SHACL validation), SPARQLWrapper (remote SPARQL endpoints), PyYAML (CLI config files).

**Frontend:** Plotly Dash, Dash Bootstrap Components (DBC).

## Project Structure

```
backend/
    api/                     FastAPI endpoints and request handling
        evaluation_controller     the API layer implementation
    cli/                     Command-line interface (cli.py)
    config/                  Metric configuration (metrics_config.json)
    datasource/              Data source abstraction (Strategy + Factory)
    engine/                  Evaluation Engine orchestration (evaluation_engine.py)
    graph/                   Ontology extraction, graph caching, scope filtering
        graph_cache.py            thread-safe singleton graph cache
        ontology_extractor.py     class/property hierarchy extraction
    export/                  Metric-specific export infrastructure (CSV) +
                             result_archive.py (archive format, API+CLI shared)
    metrics/                 Plugin interface + metric implementations
        metric_plugin.py          shared plugin interface
        metric_registry.py        identifier -> plugin class registry
        plugins/                  one file per metric (see below)
    models/                  Request, response, and internal (Pydantic) models
    results_aggregator/      Weighted score aggregation (aggregator.py)
frontend/
    app.py                   Dash entry point + top-level layout (2-column grid)
    api_client.py            HTTP client wrapping backend endpoints
    store.py                 Shared application state (dcc.Store) definitions
    callbacks/                All reactive callback modules
        evaluation.py             run trigger + merge_results (sole store-results writer)
        results_io.py             saved-result import/export/selection
        ui.py                     visualization callbacks (store-ui driven)
    layout/                  Layout builder functions
        sidebar.py                data source + metric selection UI
        main_panel.py             build_guide() / build_analysis() / build_comparison()
        components/
            metric_renderers/         one renderer per metric (drilldown UI)
    charts/                  Pure Plotly chart functions, one file per metric,
                             no Dash/UI knowledge
```

Each module maps to a component described in the thesis's System Design chapter. **Dependency direction in the frontend is strict and one-way:** `charts/` -> `layout/components/` -> `layout/{main_panel,sidebar}.py` -> `callbacks/`. No file in a lower layer imports from a higher one. Never introduce a reverse import when adding or refactoring code.

## Backend Architecture

- **API layer** (`api/evaluation_controller`): HTTP interface only — no evaluation logic. Validates/deserializes requests, delegates to the Evaluation Engine or Ontology Extractor, serializes responses. Endpoints:
    - `GET /metrics` — implemented metrics + metadata, sourced from `config/metrics_config.json`. Metric names are **never hardcoded in the frontend**; adding a metric to config alone surfaces it in the UI.
    - `GET /dimensions` — the four quality dimensions (Intrinsic, Contextual, Representational, Accessibility), same config file.
    - `GET /profiles` — the Structural Completeness SHACL profiles, described for display (targets, required properties). `GET /metrics` also returns each metric's declared `options`.
    - `POST /profiles/upload` — adds a user's SHACL file as a profile (raw body + `filename`, like `/sources/upload`); 400 with the reason if refused, 413 over 5 MB. `DELETE /profiles/{id}` removes an added profile; 400 for built-in ones, 404 if unknown.
    - `POST /ontology` — lazy class-hierarchy extraction for scope filtering; reads from graph cache if already loaded.
    - `POST /evaluate/preflight` — same body as `/evaluate`, runs nothing: returns `warnings` from each selected plugin's `check_before_run(context)` (default: none), with dataset and metric ids attached by the engine. Shares `_resolve_request()` with `/evaluate`, and the engine's `_prepare()` (load, scope, context), so a warning is about the graph that would really be evaluated.
    - `POST /evaluate` — runs selected metrics for the given datasets. 400 if a metric identifier is unrecognized; 500 if a registered identifier has no plugin implementation (configuration inconsistency, not user error).
    - `GET /export/{dataset_id}/{metric_id}/{category}` — streams CSV of cached export rows; 404 if no matching export data exists.
    - `POST /results/export` — builds a results archive from results the client already holds; 400 if no datasets given.
    - `POST /results/import` — reads an archive back (body is an untyped `dict | list`, since legacy archives are a bare list); 400 on any unreadable archive.
    - `POST /sources/upload` — stores an uploaded RDF file; raw body + `filename` query param (no multipart, so no `python-multipart` dependency); 400 empty/unusable name, 413 over 200 MB. The **only `async def`** in the module, because it awaits the request body.
- **CLI** (`cli/cli.py`): same pipeline as the API. Commands: `--config` (run a YAML evaluation config), `--inspect` (ontology/class hierarchy), `--benchmark` (cold/warm timing), `--template` (print an annotated example config), `--list-metrics`, `--help`. Config format intentionally mirrors the API's internal request models. Relative output paths resolve against the CLI directory, not the current working directory. `output.format: json` writes a **results archive** via the shared serializer, so CLI runs are importable into the dashboard; `csv` stays a lossy flat summary.
- **Evaluation Engine** (`engine/evaluation_engine.py`): orchestrator only — never implement data loading or metric computation here. Pipeline per request: Data Source loads graph (via `DataSourceFactory`) -> optional scope filter -> wrap in `DatasetContext` -> run each selected metric plugin -> pass results to `ResultAggregator` -> attach graph statistics. **Scope filtering is engine-level, not metric-level** — do not reintroduce per-metric scope logic. Property Coverage used to filter types by scope itself, and showed fewer class rows than every other metric; that was removed. Scoping selects resources and never deletes their other `rdf:type` triples, which would change Structural Completeness targeting (`sh:targetClass`), triple counts and Connectivity.
- **Data Source** (`datasource/`): Strategy + Factory. `RDFFileSource` and `SPARQLEndpointSource` both implement a single `load()` interface and return `rdflib.Graph`. Format inferred from file extension if not explicit. SPARQL side uses CONSTRUCT queries (not SELECT) so results parse directly into a graph; queries must be single-line in JSON bodies (multiline breaks Wikidata/DBpedia with 502/422 errors). **RDFLib collapses every transport failure into one ValueError blaming the query**, so `sparql_endpoint.py` recovers the real cause from the exception chain (`HTTPError`/`URLError`) and names the status plus the endpoint's own reason — never by re-requesting, since rate limiting is one of the failures being diagnosed. Also note an `Accept` header cannot be set through `SPARQLStore`: its connector overwrites given headers with one derived from `returnFormat`. `upload_store.py` is **not** a strategy — an uploaded file becomes an ordinary `rdf_file` source, so uploading is a way of obtaining a file, not a new source type (principle 4 stays intact). It owns naming: only the final component of a client-supplied name is used, unsafe characters are replaced, and a short uuid prefix is added so a re-upload gets a fresh path and therefore a fresh graph-cache key. Format inferred from file extension if not explicit. SPARQL side uses CONSTRUCT queries (not SELECT) so results parse directly into a graph; queries must be single-line in JSON bodies (multiline breaks Wikidata/DBpedia with 502/422 errors).
- **Graph cache** (`graph/graph_cache.py`): thread-safe singleton, keyed by SHA-256 hash of the canonical source config (not dataset id/label), protected by `threading.Lock`. Scope-filtered subgraphs are **intentionally not cached** — filtering is cheap in-memory work; the expensive part (parsing/I/O) is already cached at the full-graph level.
- **Ontology Extractor** (`graph/ontology_extractor.py`): builds `ClassNode`/ `PropertyInfo` hierarchy directly from the RDF graph (rdf:type + rdf:subClassOf), no external schema. Independent of the evaluation pipeline — used only for exploration and scope configuration. Classes with identical instance sets become one node with `aliases`; `group_equivalent_classes()` is the single implementation, and representatives are chosen deterministically (scope, then readable over opaque ids like `Q838948`, then shorter name, then URI). The engine also calls it on the **active** graph to attach `class_groups` to each result, so a broader class merges with a narrower one once scoped. **Merging is display only:** it never alters the evaluated graph, metric `details` or scores. Property Coverage and Licensing therefore still count resources in equivalent classes once per class (`dbpedia_data.ttl` Property Coverage: 0.3792, or 0.3726 counting each group once), a known limitation left unchanged so results stay comparable.
- **Metric Plugins** (`metrics/plugins/`): each implements `evaluate(context)` from `metrics/metric_plugin.py`, returns a `MetricResult` (score in [0,1], status `computed`/`failed`/`not_applicable`, metric-specific `details` dict). Registered in `metrics/metric_registry.py` (id -> class) and `config/metrics_config.json` (id -> display metadata + weight). Adding a metric = new plugin class + registry entry + config entry; no other component changes. Use `error_result()` for recoverable failures instead of raising — partial evaluation results must remain available.
    - **A user's choice is never replaced.** Structural Completeness's `check_before_run` warns (dashboard: confirmation window, "Yes, evaluate" / "Choose another profile"; CLI: stderr, continues) when a *chosen* profile targets no records, leaves typed resources unchecked, or is a built-in profile that differs from what Auto would pick; Auto's own pick is reported only when it leaves typed resources unchecked, and is never replaced. Results record `typed_resources`, `unchecked_resources` and, on partial coverage, a `notice` sentence; any metric's `details.notice` is shown on its analysis card, so the frontend needs no metric-specific code for it. A confirmed profile that targets nothing returns an error result with `details.not_applicable = True` (status stays `error` so every score filter keeps working), rendered as a grey "Not applicable" card. Uploading a profile in the dashboard selects it for every source.
    - **Per-dataset options.** A plugin may declare `options` (name -> label, default, choices of `{id, label}`); `MetricPlugin.resolve_options()` is the single validator, used by the API (400), the CLI (exit 1) and the plugin itself. Choices are ids, **never file paths**. Options travel per dataset as `DatasetRequest.metric_options` -> `DatasetContext.options[metric_id]`; the engine only passes them through. The frontend learns options from `GET /metrics`, so no metric name is hardcoded. Always read options through `get_options()`, never the `options` attribute: Structural Completeness overrides it so profiles added while the backend runs are valid choices at once.
    - `structural_completeness.py` — profiles are registered in `PROFILES` (id, name, file, namespaces); adding one is a TTL file plus an entry. Detection sums namespace counts per profile; the `profile` option (`auto` or a profile id) overrides it, detection still runs, and `details` record `profile`, `profile_name`, `profile_source` and, on a mismatch, `detected_profile` plus a warning. **Scoring (version 2):** each record scores `1 - failed/expected`, counting only the constraints of the shapes that target it, each constraint once however many values break it, every severity equally (`metrics/shacl_shapes.py` resolves targets and constraints for any shapes file). Version 1 divided by all 15 EDM constraints, so other classes' requirements counted as met and scores were inflated (`valid.ttl`: 0.9556 under v1, 0.7098 under v2); `details.scoring_version` lets the comparison view flag results scored differently. **Added profiles** live in `metrics/profile_store.py`, stored as Turtle under `backend/uploads/profiles/` with a JSON record, shared by the dashboard and the CLI (`profiles:` in YAML); they are checked on upload (parses, targeted shapes with constraints, no SHACL rules or custom constraint components). **SHACL-SPARQL is accepted only when it reads nothing but the data:** `shacl_shapes.query_problem()` is the single check (parses each query; SELECT/ASK only; no `FROM`, no `SERVICE`), used on upload and before the scoring runs a SPARQL target itself; `SPARQL_LOAD_GRAPHS` is switched off process-wide as a second guard. A node shape's `sh:sparql` checks count as one constraint, matching how pySHACL reports them against the shape. **Auto never picks an added profile:** it is built-in namespace detection only, so an added profile is used only where it is chosen (uploading in the dashboard chooses it for the current sources). It used to prefer added profiles, which let an old upload with a slow SHACL-SPARQL rule decide every later run. Since detection knows only built-in profiles, a chosen added profile differing from it is never by itself a reason to warn, and its result carries no `detected_profile` mismatch warning. Literal values are never records (`shacl_shapes.shape_targets`). The profile view is built from the same `shacl_shapes` helpers as the scoring, so it lists exactly what is counted, including `sh:targetObjectsOf` targets and constraints placed directly on a node shape. Results record `profile_sha256` of the shapes actually used. (structural-issues score = `max(0, 1 - violations/(len(subject_types)+violations))`)
    - `property_coverage.py` — data-driven, per-class fill rates, weighted by class size
    - `multilingual_labeling_coverage.py` — coverage ratio × language-count multiplier. **Scoring version 3:** resources are the named ones, and text on a blank node counts for the named resource that alone points to it, directly or through a chain of such nodes (`_blank_node_owners`), because CIDOC CRM puts titles, identifiers and descriptions on nodes of their own and version 2 missed all of that text (RCE: 0 tagged literals under v2, 1,004 under v3). A blank node with several parents (or none) belongs to no resource; following it would give every object the shared provenance text of the twin's composition run. Such literals are counted in `general_info.unattributed_literal_count` and named under the chart. Resources with no text at all still score 0, and identifier and date strings count as untagged text — both unchanged.
    - `foundational_format_consistency.py` — URI validity, datatype correctness, BCP 47 language tags, structural issues (blank nodes, empty literals); each sub-score exported separately via the Export cache. Blank nodes count as structural issues even where a delivery uses them on purpose (HDTO files mint no IRIs) — known, deliberately left unchanged for now.
    - `licensing_rights.py` — **scoring version 2:** machine readability and vocabulary conformance are `None` (not applicable) when there is nothing to measure, and the overall score is the mean of the areas that apply. Version 1 scored them 1.0, so a dataset with no rights statements read 0.67 instead of 0.0. The renderer names a check that does not apply, since its chart has no bar for it.
    - `structural_completeness.py` `compute_class_statistics` keys records by their string form, so a blank-node record is looked up again as a `BNode`; it used to fall under "Unknown" (718 of 942 RCE records).
- **Results Aggregator** (`results_aggregator/aggregator.py`): weighted mean of successfully-computed metrics only; returns `None` (not a fabricated score) if nothing is valid. Also computes triple/entity/class counts. Keep aggregation logic isolated from metric implementations.
- **Export infrastructure** (`export/`): thread-safe in-memory cache keyed by `(dataset_id, metric_id, category)`, process-local — re-running an evaluation overwrites a dataset's entries, and a backend restart empties the cache. (`clear_dataset()` and `graph_cache.invalidate()` exist but have no callers; the README previously claimed otherwise.)
- **Result archives** (`export/result_archive.py`): the **single** serializer for the archive format, used by both the API and the CLI — never reimplement archive reading or writing in either entry point. `build_archive()` stamps schema/tool version, timestamp, per-dataset provenance (`source_config`, `scope`) and a `metrics_config` snapshot, and pulls the full export rows out of the export cache. `parse_archive()` accepts schema version 1 and legacy bare lists (version 0), **re-keys dataset ids to `imported_<digest>_<n>`** (deterministic, from the file contents) so imports can't collide with live UUIDs, and `restore_exports()` writes the rows back under those ids so `GET /export/...` serves imported datasets unchanged. Metrics with no numeric score or `status == "error"` stay in the file but are filtered out of the parse result and reported in `dropped_metrics` — the frontend escalates a failed metric to a whole-view error, and does unguarded arithmetic on scores.

## Frontend Architecture

- **Three stores**, defined centrally in `store.py`:
    - `store-sources` — list of source objects (UUID, label, source type/params, scope class URIs, selected flag). Single source of truth for the source list. **Scope has three states:** `None` = every class, no filter (the default, shown as all ticked); a list = only those classes; `[]` = none selected, which blocks the run in both `update_run_button` and the run callback. Never send `[]` to the backend: the API treats it as `None` and evaluates the whole graph. Selecting every class stores `None`, not the full list, because a scope keeps only typed resources. `update_scope` is the only writer of the `scope-checkbox` values, so ticks always match the stored scope.
    - `store-results` — full nested evaluation results. `null` -> guide mode; one dataset -> analysis mode; multiple -> comparison mode.
    - `store-sources` entries also carry `metric_options` (empty = all defaults); only non-default choices are stored and sent. `store-metric-options` and `store-profiles` hold the option schema and profile definitions from the backend.
    - `store-ui` — transient UI state (selected metric, active drilldown class). Kept separate from results so navigation doesn't touch evaluation data.
    - `store-computed` — datasets from the most recent run (or its error message); written only by the run callback.
    - `store-imported` — saved results keyed by their re-keyed dataset id, each with `dataset`, `archive` metadata and a `selected` flag. **Imports arrive with `selected=False`** — loading a file must never change what is on screen, because an archive is not an analysis the user has run. Re-importing an already-present dataset keeps its current selection.
    - (an ontology cache also exists client-side to avoid redundant `/ontology` calls on repeated expand/collapse)

  **`store-results` is derived state with exactly one writer — `merge_results` in `callbacks/evaluation.py`. Never add another Output to it.** It concatenates the computed run (first, so it owns `datasets[0]` and colour index 0) with the selected imported datasets, and returns `None` when nothing is selected. Because `make_results` derives the mode from `len(datasets)`, cross-run comparison needs no mode logic of its own. When a `store-imported` change leaves the visible dataset list identical (the usual case on import, since entries arrive unselected) it returns `no_update`, so the main panel is not re-rendered and the user's drilldown is preserved.
- **Export is per dataset** — `callbacks/results_io.py` renders one `{"type": "btn-export-dataset"}` button per dataset of the latest run and exports that dataset alone, so an archive written by the dashboard always holds exactly one dataset. Multi-dataset archives remain *readable* (older CLI output), and the importer splits them into independent entries.
- **Comparison never fabricates a score.** Compared datasets may cover different metric sets (a saved result vs. a run with different metrics selected). `_comparison_card_body` in `layout/components/metric_card.py` draws a bar only for datasets that actually measured the metric — **never default a missing metric to 0.0**, which renders as a score of 0% rather than an absence — and names the rest under the chart. Colours are keyed to each dataset's index in `datasets`, not to its position among the present bars, so a dataset keeps one colour across all cards. `build_comparison` hides the Overall Score chart unless every dataset covers the same metrics (the mean is over a different set otherwise) and warns when the intersection is empty. `_render_overview` in `detail_views.py` already intersects metrics for the spider chart.
- **Equivalent classes collapse in one place.** `collect_ds_details` in `layout/components/detail_views_helpers.py` removes alias rows, so charts and renderers need no knowledge of merging; don't add merging logic to them. **Merging must never be silent:** `equivalent_classes_notice` lists every merged group under the dataset summary in both analysis and comparison. `shared_class_groups` merges two classes only if every compared dataset groups them, so a real difference keeps its row and older archives without `class_groups` turn merging off. `_without_alias_rows` removes a row only when its representative is present alongside it, so a class can never disappear. `_render_generic` reads details directly, so metrics with no renderer keep alias rows.
- **A failed metric never blanks the dashboard.** `make_results` no longer turns a metric with `status == "error"` into a whole-view error; only a failed request does. Failed metrics render as cards with id type `metric-card-failed` (not clickable, so `update_card_styles` ignores them), comparison cards list "Failed in", and `collect_ds_details` skips them since they have no score.
- **Callbacks** (`callbacks/`) fall into three categories: configuration (sources, metric selection, lazy ontology loading), evaluation (validates >=1 source and >=1 metric, calls the API, normalizes into `store-results`), and visualization (`callbacks/ui.py` — drilldown, CSV export, active-card styling). Callbacks never talk to each other directly; only through the stores.
- **Layout**: `app.py` is the 3/9-column Bootstrap grid root. `layout/sidebar.py` builds data-source cards (`build_source_item()`) and the metric accordion. `layout/ main_panel.py` dispatches on `store-results` via `build_guide()` / `build_analysis()` / `build_comparison()`.
- **Charts** (`charts/`): pure functions, plain Python data in, Plotly `Figure` out, no Dash imports. One file per metric plus `overview.py`. Known gotcha: `fig.add_shape` creates a cartesian axis that clears background fills — use `add_scatter(mode="lines")` for background zone overlays instead.

## Design Principles (do not violate without discussion)

1. **Dual interaction model** — API and CLI share one evaluation pipeline; never fork logic between them.
2. **Layered modular monolith**, not microservices — keep module boundaries clean so it _could_ be split later, but don't add deployment-level separation now.
3. **Plugin-based metrics** — new metrics are additive (plugin + registry + config), never require touching the engine.
4. **Data source abstraction** — Strategy + Factory; new source types are new strategy classes, not branches in existing code.
5. **Evaluation Engine orchestrates only** — no business logic in the engine itself.
6. **Scope filtering is engine-level** — applied once, before metrics run; not duplicated per-metric.
7. **Centralized frontend state** — components communicate only through the three stores, never directly.

## Terminology

RDF terminology should be standardized on **"resource"** (not "entity" or "record") — flagged by a thesis reviewer as inconsistent across the tool. This is agreed direction but the sweep across the codebase has not been completed — check with me before doing a mechanical rename in files I haven't confirmed yet.

## Docstrings

Every function/module in this codebase already has a docstring in an established format. This is a hard constraint:

- **Never rewrite or reformat an existing docstring** unless the code it documents changed. Preserve exact structure/sections/wording style.
- **No backticks** around attribute or parameter names in docstrings — this project's convention writes them plain.
- For **new** functions or new code sections, match the style of the nearest existing docstring in the same file (same section headers, same level of detail, same formatting) rather than introducing a different convention.
- If you're ever unsure what the established pattern is for a given file, show me a draft before applying it broadly.

## Working Style

- **Minimal diffs.** Don't refactor unrelated code, rename things, or "clean up" while fixing something else. Ask first if a change seems to need to grow beyond the reported issue.
- **I test in the running app**, not by reading code — when something's visually wrong I'll usually describe it or share a screenshot rather than pointing at a line number. Fixes should be verifiable the same way.
- **I sometimes make local edits directly** (e.g. a color override) and will tell you to preserve them — don't silently revert local changes you didn't make.
- When a fix creates a new problem, just fix it — don't re-explain the failed approach.
- Explain significant design decisions before implementing them; small/obvious fixes don't need a preamble.
- Avoid over-engineering — prefer the simplest solution that respects the separation of concerns above.