# Metadata Quality Evaluation Tool

A visualization-driven tool for evaluating and comparing metadata quality in semantic (RDF / Linked Data) collections, with a focus on Digital Cultural Heritage. It supports query-based and file-based selection of collections, restriction of an evaluation to specific RDF classes, and interactive visualization of results both *within* a single collection and *across* several of them.

Built as part of the **ECHOES** European cultural heritage initiative.

---

## Table of Contents

- [Overview](#overview)
- [Quality Model](#quality-model)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Installation](#installation)
- [Running the Application](#running-the-application)
- [Using the Dashboard](#using-the-dashboard)
- [Data Sources](#data-sources)
- [Command-Line Interface](#command-line-interface)
- [REST API Reference](#rest-api-reference)
- [Project Structure](#project-structure)
- [Extending the Tool](#extending-the-tool)
- [Testing](#testing)
- [Deployment](#deployment)
- [Troubleshooting](#troubleshooting)

---

## Overview

The tool answers a practical question for metadata custodians: *given an RDF collection, where is its metadata weak, and how does it compare to another collection?*

It does this in three steps:

1. **Load** — an RDF collection is read either from a local file or from a remote SPARQL endpoint via a `CONSTRUCT` query.
2. **Evaluate** — a set of selected quality metrics is executed over the resulting graph, each producing a normalized score in `[0, 1]` plus metric-specific diagnostic detail.
3. **Visualize** — results are rendered as interactive charts. A single collection opens in *analysis* mode; two or more open in *comparison* mode.

Two entry points share the exact same evaluation pipeline:

- an interactive **web dashboard** (Dash frontend + FastAPI backend), and
- a server-free **CLI** for scripted, reproducible batch runs.

Key capabilities:

- **Scope filtering** — restrict an evaluation to instances of chosen RDF classes, discovered automatically from the data itself (no external schema required).
- **Drill-down** — click a metric card to inspect per-class and per-property breakdowns.
- **CSV export** — download the complete, uncapped violation lists behind any chart.
- **Save & re-import results** — archive any evaluated dataset to a JSON file and load it back later, including comparing a fresh evaluation against an archived one.
- **Graph caching** — a parsed graph is reused across repeated evaluations of the same source, so only the metric computation is paid for on the second run.

---

## Quality Model

Metrics are grouped into four quality dimensions. Dimensions and metrics are both defined in [`backend/src/echoes_mqe/config/metrics_config.json`](backend/src/echoes_mqe/config/metrics_config.json) — the frontend never hardcodes metric names, so the configuration file is the single source of truth.

| Dimension | Question it answers |
| --- | --- |
| **Intrinsic** | Is the metadata correct and trustworthy on its own? |
| **Contextual** | Is the metadata complete and relevant for how it will be used? |
| **Representational** | Is the metadata easy to read and consistently formatted? |
| **Accessibility** | Can the metadata be found, shared, and reused by others? |

### Implemented Metrics

| Metric ID | Name | Dimension | What it measures |
| --- | --- | --- | --- |
| `structural_completeness` | Structural Completeness | Contextual | Share of its own required fields each record has, validated with SHACL against a detected or chosen profile (EDM, a generic core profile, or a SHACL file you add). Each record is scored only against the shapes that target it. |
| `property_coverage` | Property Coverage | Contextual | How consistently properties are used across all instances of each class — data-driven per-class fill rates, weighted by class size. |
| `multilingual_labeling_coverage` | Multilingual Labeling Coverage | Contextual | Presence and distribution of language-tagged literals: how many resources carry multilingual metadata and how evenly languages are represented. |
| `foundational_format_consistency` | Foundational and Format Consistency | Representational | URI validity, datatype correctness, BCP 47 language-tag format, and structural issues (blank nodes, empty literals). Each sub-score is exportable separately. |
| `connectivity` | Connectivity | Accessibility | Whether every distinct URI referenced by the dataset — as a subject, predicate, or object — is dereferenceable over HTTP. Every URI is checked, with no sampling; concurrency (not a cap) is what keeps this tractable.

An **overall score** per dataset is the weighted mean of the metrics that computed successfully. Metrics that failed or were not applicable are excluded rather than counted as zero; if nothing computed, the overall score is `null` rather than a fabricated number.

SHACL shape profiles used by `structural_completeness` live in [`backend/src/echoes_mqe/metrics/shapes/`](backend/src/echoes_mqe/metrics/shapes/) (`edm_profile.ttl`, `core_profile.ttl`).

---

## Architecture

The application is split into two independently runnable services plus a CLI, all sharing one evaluation pipeline.

```
┌──────────────────────────┐          ┌──────────────────────────────────────┐
│  Dash Frontend  :8050    │          │  FastAPI Backend  :8000              │
│                          │  HTTP    │                                      │
│  sidebar / main panel    │ ───────▶ │  API layer                           │
│  charts / callbacks      │ ◀─────── │      ↓                               │
│  dcc.Store state         │   JSON   │  Evaluation Engine (orchestrator)    │
└──────────────────────────┘          │      ↓          ↓          ↓         │
                                      │  Data Source  Scope     Metric       │
┌──────────────────────────┐          │  (Strategy)   Filter    Plugins      │
│  CLI (mqe command)       │ ───────▶ │      ↓                    ↓          │
│  YAML config in,         │  direct  │  Graph Cache        Result           │
│  JSON / CSV out          │  import  │                     Aggregator       │
└──────────────────────────┘          └──────────────────────────────────────┘
```

### Frontend

Implemented with **Dash**, **Plotly**, and **Dash Bootstrap Components**.

Responsibilities: dataset configuration, metric selection, ontology browsing and scope filtering, interactive visualization, and the analysis / comparison views.

State is centralized in `dcc.Store` components — components never talk to each other directly, only through the stores:

| Store | Contents |
| --- | --- |
| `store-sources` | Configured sources (id, label, source config, scope, selection flag). A scope of `null` means every class (no filter), a list means only those classes, and an empty list means none selected, which blocks the run. |
| `store-computed` | Datasets returned by the most recent evaluation run, or the error that stopped it. |
| `store-imported` | Results loaded from saved archive files, keyed by dataset id. Entries start unselected, so an import never alters the current view on its own. |
| `store-results` | Full nested evaluation results, **derived** from the computed run plus the selected saved results. `null` → guide mode, one dataset → analysis mode, several → comparison mode. Written by exactly one callback, `merge_results`. |
| `store-ontology` | Client-side cache of extracted class hierarchies, to avoid redundant `/ontology` calls. |
| `store-ui` | Transient interaction state (active metric, active drill-down class). |
| `store-metric-dims` / `store-dimensions` | Metric and dimension metadata fetched from the backend at startup. |

Dependency direction is strict and one-way: `charts/` → `layout/components/` → `layout/` → `callbacks/`.

### Backend

Implemented with **FastAPI**, **RDFLib**, **pySHACL**, and **Pydantic**.

Responsibilities: data source handling (RDF parsing, SPARQL querying), metric execution, ontology extraction, result aggregation, and CSV export.

Design points worth knowing:

- **The API layer contains no evaluation logic.** It validates requests, delegates, and serializes responses.
- **The Evaluation Engine orchestrates only.** Per request it loads the graph, applies the scope filter, wraps everything in a `DatasetContext`, runs each metric plugin, aggregates, and attaches graph statistics.
- **Scope filtering happens once, at engine level** — never inside individual metrics.
- **Data sources use Strategy + Factory.** `RDFFileSource` and `SPARQLEndpointSource` both implement a single `load()` interface returning an `rdflib.Graph`. New source types are new strategy classes, not new branches.
- **Metrics are plugins.** Each implements `evaluate(context) -> MetricResult`. Adding a metric means a plugin class, a registry entry, and a config entry — nothing else changes.
- **The graph cache is a thread-safe singleton** keyed by a SHA-256 hash of the canonical source configuration (not by dataset id or label), so two differently-named sources pointing at the same data share one parsed graph. Its size is bounded by a total number of triples, set with the `GRAPH_CACHE_MAX_TRIPLES` environment variable (default 5,000,000). The total is split into two budgets that never evict from each other: uploaded files get `UPLOAD_CACHE_MAX_TRIPLES` (default half the total) and file and SPARQL sources get the rest, because the cache holds the only copy of an upload and loading a large source must not push out a file another user uploaded. When a new graph would exceed its budget, the least recently used graphs of that budget are evicted, and a graph larger than its whole budget is evaluated but not cached. Scope-filtered subgraphs are deliberately *not* cached: filtering is cheap in-memory work, while the expensive parsing is already cached at the full-graph level.
- **Recoverable metric failures return an error result rather than raising**, so a single broken metric never discards the results of the others.

---

## Requirements

- **Python 3.11+** (3.12 recommended)
- `pip`
- `venv` / `virtualenv`

The backend and the frontend have separate dependency sets and are intended to run in **two separate virtual environments**.

---

## Installation

**1. Clone the repository**

```bash
git clone <repository-url>
cd "Metadata Quality Evaluation Tool"
```

**2. Set up the backend**

Windows (PowerShell):

```powershell
cd backend
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

Linux / macOS:

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

The backend is a Python package, `echoes_mqe`, with its code under `backend/src/`. `requirements.txt` installs the exact dependency versions the container image uses; `pip install -e .` then installs the package itself in *editable* mode, so changes to the code take effect without reinstalling. It also installs the `mqe` command (see [Command-Line Interface](#command-line-interface)).

**3. Set up the frontend**

Open a *second* terminal, at the repository root.

Windows (PowerShell):

```powershell
cd frontend
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux / macOS:

```bash
cd frontend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## Running the Application

Both services must be running for the dashboard to work. The frontend talks to the backend at `http://127.0.0.1:8000`, configured as `BACKEND_URL` in [`frontend/api_client.py`](frontend/api_client.py).

**Terminal 1 — backend** (from `backend/`, with its venv active):

```bash
uvicorn echoes_mqe.main:app --reload
```

The API is served at `http://127.0.0.1:8000`, with interactive OpenAPI docs at `http://127.0.0.1:8000/docs`.

**Terminal 2 — frontend** (from `frontend/`, with its venv active):

```bash
python app.py
```

The dashboard is served at `http://127.0.0.1:8050`.

---

## Using the Dashboard

**1. Add a data source.** Use *Add source* in the sidebar and choose either a local RDF file or a SPARQL endpoint. Give it a label — this is what appears in the charts and legends.

For a local file you can drag and drop it onto the modal, or select it with a file picker, instead of typing a path. The file is uploaded to the backend, which stores it and fills in the path and the serialisation format for you. The format is guessed from the file name, so check the dropdown if the extension is unusual. Typing a path that already exists on the server still works and is the better option for large files.

**2. (Optional) Narrow the scope.** Expand a source card to browse the class hierarchy extracted from the data itself. The hierarchy is fetched lazily on first expand and cached client-side. Every class starts selected, which means no filter: the whole graph is evaluated, including resources with no `rdf:type`. Untick classes to restrict the evaluation to triples whose subject is an instance of the classes still ticked; unticking a class also unticks its subclasses. *Select all* and *Unselect all* sit above the tree. A source with no class selected cannot be run until at least one is ticked again.

Scoping selects resources, not types. A selected resource keeps all of its `rdf:type` values, so per-class charts can still show other classes those resources belong to, in every metric alike.

Classes that hold exactly the same resources appear as one entry, with the others named beside it, for example *CreativeWork (=Q386724, =Q838948)*. This reflects the loaded data only: the same classes may differ in another dataset.

**3. Select metrics.** Metrics are grouped by quality dimension in the accordion. Each carries a tooltip explaining what it measures.

A metric with options shows a gear (⚙) next to it. Options are chosen per data source: the gear opens a window with one row per source. Structural Completeness uses this to choose its SHACL profile. *Auto* detects the profile from the data, as before, or you can pick one explicitly. The same window explains what each profile checks, and the Structural Completeness detail view names the profile each dataset was scored against, whether it was detected or selected, with a *View* link to its definition. When a selected profile differs from what detection would pick, the result says so. When datasets in a comparison were checked against different profiles, a note says their scores are not directly comparable.

You can also add your own SHACL file in the same window: drag it onto *Add your own SHACL profile*. It is checked first — it must declare at least one shape with a target (`sh:targetClass`, `sh:targetNode`, `sh:targetSubjectsOf`, `sh:targetObjectsOf` or a SPARQL target) and at least one constraint — and then becomes a choice for every source. SPARQL constraints (`sh:sparql`) and SPARQL targets are accepted when their queries only read the data being evaluated: a query using `SERVICE` or `FROM` is refused, since these queries run on the server. SHACL rules and custom constraint components are refused. A refusal names the shapes concerned. Note that a very slow query also slows the evaluation; there is no time limit. Added profiles are kept in memory only, never on disk: they last until the backend restarts, and can be removed from the preview before then. Adding a profile selects it for every source listed in the window; each source's dropdown can change that. An added profile is used only where it is chosen: *Auto* always detects among the built-in profiles (EDM or core), so a profile added once does not decide later runs.

A profile you choose is never replaced. Before each run, the dashboard checks every chosen profile against its source's data. If it targets no resources, leaves typed resources unchecked, or is a built-in profile that differs from what *Auto* would pick, a window lists those facts, with how many resources the profile covers, and asks: *Yes, evaluate* runs with your choice, *Choose another profile* opens the options. The profile *Auto* picks is checked too: if it leaves typed resources unchecked, the same window says how many, and *Auto*'s pick stays unless you change it. A confirmed profile that targets nothing is reported as **Not applicable**, with no score. When a profile covers only part of the data, the result says so on the metric card ("Checked N resources; M of the T typed resources are not covered"), and the summary table lists both counts. The CLI prints the same warnings and continues.

**How Structural Completeness scores a record.** Each record scores the share of its *own* requirements it meets: a sculpture is scored out of what the profile asks of sculptures, not out of everything it asks of every class. A requirement broken by several values counts once, and every severity counts equally. Results saved before this rule was introduced scored higher, because requirements of other classes counted as met; a comparison mixing the two says so.

If a metric fails on a dataset — for example a selected profile that matches none of its records — that metric's card shows *Failed* with the reason, and every other metric is still displayed.

**4. Run the evaluation.** At least one source and one metric must be selected.

**5. Read the results.**

- One selected source → **analysis mode**: an overview chart plus one card per metric.
- Two or more → **comparison mode**: the same metrics rendered side by side across datasets.

**6. Drill down.** Clicking a metric card opens its detail view — per-class breakdowns, per-property fill rates, violation samples, and language distributions, depending on the metric.

The same merging applies to the per-class charts, which show one row per group. A notice under the dataset summary lists every merged group, with each class's full URI on hover, and stays visible whichever metric is open. Merging is worked out on the evaluated data, so after scoping to a class, a broader class holding the same remaining resources merges with it too. In a comparison, classes merge only if every compared result groups them together.

Merging affects display only. Metric details keep a row for every class, and scores are unchanged. Property Coverage and Licensing weight their scores by class size, so resources in equivalent classes count once per class.

**7. Export violations.** Where a metric supports it, the detail view offers per-category CSV downloads — currently *Foundational and Format Consistency* and *Connectivity*. The on-screen samples are capped for readability, but the exported CSV contains the complete, uncapped set of rows.

**8. Save a result.** After a run, a *Save Results* list appears under the Run button with one button per evaluated dataset. **Each export is a single dataset**, never a whole comparison, so saved results stay independent and can be recombined freely later. The archive holds that dataset's scores, all metric detail, the provenance of the run (source configuration, scope, timestamp, metric configuration snapshot), and the complete export rows behind the CSV downloads. For an uploaded file the source configuration keeps the file name but never the `upload_id`, which would let anyone holding the archive evaluate the uploaded graph while the backend still has it.

**9. Load a saved result.** *Import Results* in the **Saved Results** section reads an archive back. Each dataset in the file becomes a card with its own checkbox.

**An import arrives unselected and does not change what is on screen** — a loaded file is not an analysis you have run. Tick a saved result to bring it into the view:

- One saved result ticked → analysis mode, with every chart, drill-down and CSV download intact.
- Two or more ticked → comparison mode between saved results.
- One ticked alongside a completed run → comparison mode. This is how a collection is compared against its own earlier state. When both carry the same label, the saved one is shown as *label (imported)*.

Archives written by the CLI can be imported the same way, and result files from older CLI runs still load as the legacy format. A CLI run that evaluated several datasets produces one archive containing all of them; importing it yields one independently selectable card per dataset.

**Comparing results that measured different metrics.** A saved result and a new run need not cover the same metrics, and the comparison only ever claims what is actually comparable:

- A metric measured by only some of the compared results shows bars for those results alone, with *Not measured in: …* naming the rest. It is never drawn at 0%, which would read as a score rather than an absence.
- The **Overall Score** chart is shown only when all compared results cover the same metrics. An overall score is a weighted mean over whichever metrics ran, so otherwise it is replaced by a note saying the scores are not comparable.
- When the results have **no metric in common** at all, a warning explains that there is nothing to compare directly, and each metric is shown with the one result that measured it.

---

## Data Sources

### Local RDF file

```json
{
  "type": "rdf_file",
  "file_path": "tests/resources/sample.ttl",
  "format": "turtle"
}
```

- `format` is optional — RDFLib attempts auto-detection from the file extension when it is omitted.
- Supported formats include `turtle`, `xml`, `n3`, `nt`, and `json-ld`.
- Relative paths resolve against the process working directory, i.e. `backend/` when the server is started from there. In a CLI config file they resolve against the folder the config file is in instead (see [Configuration format](#configuration-format)).
- A file uploaded through the dashboard is never written to disk: the backend parses it into memory and keeps the graph in the graph cache, and the source becomes an `upload` source that finds it by its `upload_id`. The cached graph is the only copy, so once it is evicted to free memory, or the backend restarts, the source reports that the file has to be uploaded again. Every upload gets a new id, so re-uploading a changed file is never served from the previous cache entry.

### SPARQL endpoint

```json
{
  "type": "sparql_endpoint",
  "endpoint_url": "https://dbpedia.org/sparql",
  "query": "CONSTRUCT { ?s ?p ?o } WHERE { { SELECT DISTINCT ?s WHERE { ?s a <http://dbpedia.org/ontology/Artwork> . } LIMIT 10 } ?s ?p ?o . }"
}
```

Two constraints matter here:

- **Use `CONSTRUCT`, not `SELECT`.** Results are materialized directly into an `rdflib.Graph`; a `SELECT` query has no graph to return and the load fails.
- **Keep the query on a single line inside JSON bodies.** Embedded newlines break several public endpoints (Wikidata and DBpedia respond with 502 / 422). In YAML config files this is not an issue — the folded block scalar (`>`) collapses the query for you, which is why the example configs can span multiple lines.

Bounding the query with `LIMIT` is strongly recommended when exploring a large public endpoint.

---

## Command-Line Interface

The CLI runs the same pipeline as the API without starting a server, which makes it the right tool for reproducible and scripted evaluations. It is the `mqe` command of the backend package, so it needs no clone of the repository:

```bash
pip install ./backend        # from a clone; the server's dependencies are not needed
mqe --help
```

The backend environment from [Installation](#installation) has it already. Where `mqe` is not found (pip warns when it installs commands into a folder that is not on the `PATH`), `python -m echoes_mqe.cli` does the same. The package needs Python 3.11 or newer.

| Command | Description |
| --- | --- |
| `--config FILE`, `-c` | Run a full evaluation from a YAML config file. |
| `--inspect FILE`, `-i` | Print the class hierarchy for every dataset in the config, without running any metrics. Use it to discover class URIs before writing a scoped config. |
| `--benchmark FILE`, `-b` | Run the evaluation twice — cold cache, then warm — and report the parsing cost eliminated by the graph cache, plus per-metric runtimes. |
| `--template`, `-t` | Print an annotated example config to stdout. |
| `--list-metrics`, `-l` | List available metric IDs and their descriptions. |
| `--version`, `-V` | Print the installed version. |
| `--help`, `-h` | Show all commands. |

### Typical workflow

```bash
# 1. Create a config from the annotated template
mqe --template > my_evaluation.yaml

# 2. Discover which classes exist in the data
mqe --inspect my_evaluation.yaml

# 3. Run the evaluation
mqe --config my_evaluation.yaml
```

### Configuration format

The YAML format intentionally mirrors the API's internal request models.

```yaml
datasets:
  - id: europeana_local
    label: "Europeana EDM Export"
    source_config:
      type: rdf_file
      file_path: data/europeana_export.ttl   # relative to this file's folder
      format: turtle
    scope: null            # null = full graph, or a list of class URIs

  - id: wikidata_paintings
    label: "Wikidata Paintings"
    source_config:
      type: sparql_endpoint
      endpoint_url: https://query.wikidata.org/sparql
      query: >
        CONSTRUCT { ?s ?p ?o }
        WHERE {
          ?s <http://www.wikidata.org/prop/direct/P31>
             <http://www.wikidata.org/entity/Q3305213> .
          ?s ?p ?o .
        }
        LIMIT 100
    scope: null

metrics:
  - structural_completeness
  - property_coverage
  - multilingual_labeling_coverage
  - foundational_format_consistency

output:
  path: results/evaluation_output.json
  format: json           # json | csv
```

Notes:

- **Relative paths resolve against the folder the config file is in**, not the current working directory: `file_path`, the files under `profiles:` and the `output` path alike. A config therefore works the same from any folder, and can be moved or shared together with its data. Absolute paths are used as-is, and a `file_path` that is a URL is left as it is. Archives record `file_path` as written in the config, so a shared archive does not reveal the folders of the machine it was made on.
- Omitting the `output` section prints results to stdout; progress and summaries always go to stderr, so `mqe -c config.yaml > results.json` yields clean output. Both are written as UTF-8 on every system.
- `json` produces a **results archive** — the full nested result plus provenance and the complete export rows — which can be imported straight into the dashboard. Because the export rows travel with it, an archive is considerably larger than the old output. `csv` produces one row per (dataset, metric) with score and status, and is a summary only: it cannot be imported back.
- Result files from earlier CLI versions (a bare JSON list with no envelope) still import as the legacy format, so the samples in `backend/examples/results/` remain usable.
- A metric ID that is unknown to the configuration or registry is skipped with a warning rather than aborting the run.
- Each dataset can set `metric_options`, mirroring the API, e.g. `structural_completeness: {profile: edm}`. An invalid option stops the run with an error. `--list-metrics` shows each metric's options and choices.
- A top-level `profiles:` section adds your own SHACL files under the id you give them, e.g. `profiles: {my_model: shapes/my_model.ttl}` (relative to the config file's folder), so `metric_options` can choose `profile: my_model`. They are checked as in the dashboard and kept in memory for that run only.

Ready-made configs are in [`backend/examples/configs/`](backend/examples/configs/), with sample outputs in [`backend/examples/results/`](backend/examples/results/).

---

## REST API Reference

Interactive documentation is available at `http://127.0.0.1:8000/docs` while the backend is running.

When the backend has `BACKEND_API_TOKEN` set, every endpoint below requires the same value in an `X-API-Token` header and answers `401` without it (see [Deployment](#deployment)). When it is unset, nothing is checked.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/metrics` | Implemented metrics with display metadata, from `metrics_config.json`. |
| `GET` | `/dimensions` | The four quality dimensions with descriptions and tooltips. |
| `GET` | `/profiles` | The SHACL profiles Structural Completeness can use, with each profile's target classes and required properties. |
| `POST` | `/profiles/upload` | Add a SHACL file as a profile (raw body, `filename` query parameter). |
| `DELETE` | `/profiles/{profile_id}` | Remove a profile that was added. Built-in profiles cannot be removed. |
| `POST` | `/ontology` | Extract the class hierarchy of a dataset for scope configuration. |
| `POST` | `/evaluate` | Run the selected metrics over the given datasets. |
| `POST` | `/evaluate/preflight` | Same body as `/evaluate`; runs nothing and returns what the user should confirm first, e.g. a chosen SHACL profile that does not fit the data. |
| `GET` | `/export/{dataset_id}/{metric_id}/{category}` | Stream the full export rows for a metric category as CSV. |
| `POST` | `/results/export` | Serialize evaluation results into a portable results archive. |
| `POST` | `/results/import` | Read a results archive back and restore its export rows. |
| `POST` | `/sources/upload` | Store an RDF file uploaded from the dashboard as a local source. |

### `POST /evaluate`

Request:

```json
{
  "datasets": [
    {
      "dataset_id": "local_file_test",
      "label": "Local Turtle Test",
      "source_config": {
        "type": "rdf_file",
        "file_path": "tests/resources/sample.ttl",
        "format": "turtle"
      },
      "scope": null
    },
    {
      "dataset_id": "dbpedia_artworks",
      "label": "DBpedia Artworks",
      "source_config": {
        "type": "sparql_endpoint",
        "endpoint_url": "https://dbpedia.org/sparql",
        "query": "CONSTRUCT { ?s ?p ?o } WHERE { { SELECT DISTINCT ?s WHERE { ?s a <http://dbpedia.org/ontology/Artwork> . } LIMIT 10 } ?s ?p ?o . }"
      }
    }
  ],
  "metrics": [
    { "metric_id": "structural_completeness" },
    { "metric_id": "property_coverage" }
  ]
}
```

Response (abbreviated):

```json
{
  "datasets": [
    {
      "dataset_id": "local_file_test",
      "label": "Local Turtle Test",
      "overall_score": 0.5759,
      "stats": {
        "triple_count": 74125,
        "entity_count": 5835,
        "class_count": 15
      },
      "metrics": [
        {
          "metric_id": "structural_completeness",
          "name": "Structural Completeness",
          "score": 0.9556,
          "weight": 1.0,
          "status": "computed",
          "details": { "profile": "edm", "total_records": 4750, "…": "…" },
          "exports_available": null
        }
      ]
    }
  ]
}
```

### `POST /results/export`

Request body — dataset results as received from `/evaluate`, optionally with the provenance of each run:

```json
{
  "datasets": [
    {
      "dataset_id": "3f1c…",
      "label": "Europeana EDM export",
      "overall_score": 0.68,
      "stats": { "triple_count": 74210, "entity_count": 5835, "class_count": 15 },
      "metrics": [ "… as returned by /evaluate …" ],
      "source_config": { "type": "rdf_file", "file_path": "…", "format": "turtle" },
      "scope": null
    }
  ]
}
```

The endpoint accepts any number of datasets, but the dashboard sends exactly one per archive so that saved results stay independent. CLI runs over several datasets write them into a single archive, which the importer then splits.

The response is the archive itself, as indented JSON with a `Content-Disposition` filename. Its shape:

| Field | Type | Notes |
| --- | --- | --- |
| `schema_version` | int | `1`. A bare top-level list is read as legacy version `0`. |
| `tool` / `tool_version` | str | Which tool and version wrote the file. |
| `created_at` | str | UTC ISO 8601, e.g. `2026-09-25T14:03:11Z`. |
| `created_by` | str | `api` or `cli`. |
| `metrics_config` | object | Snapshot of the configuration entries for the metrics present — names, dimensions and weights as they were at the time of the run. |
| `datasets[]` | array | Per dataset: `dataset_id`, `label`, `overall_score`, `stats`, `class_groups`, `source_config`, `scope`, `metrics[]`, and `exports`. |
| `datasets[].class_groups` | array | Classes holding exactly the same resources in the evaluated graph, one list per group with the representative first. Empty in files written before this was recorded. |
| `datasets[].exports` | object | `{metric_id: {category: [rows]}}` — the complete uncapped export rows read out of the export cache. |

### `POST /results/import`

The body is an archive, sent as-is; a legacy bare list is also accepted. The response carries the archive's provenance plus its datasets in exactly the `/evaluate` response shape, so no separate rendering path is needed:

```json
{
  "schema_version": 1,
  "created_at": "2026-09-25T14:03:11Z",
  "tool_version": "1.0.0",
  "dropped_metrics": [],
  "datasets": [ "… same shape as POST /evaluate …" ]
}
```

Two things happen on import:

- **Dataset IDs are re-keyed** to `imported_<archive digest>_<n>`, so an archive can never collide with a live run's UUID in a merged comparison. The digest is derived from the file contents, so re-importing the same archive is idempotent.
- **Export rows are written back into the export cache** under those new IDs, which is what lets `GET /export/…` serve an imported dataset exactly as it serves a freshly evaluated one.

Metrics that failed or carry no numeric score are kept in the archive file but omitted from the response and named in `dropped_metrics`, because the dashboard treats a failed metric as a whole-view error.

### `POST /sources/upload`

The file is sent as the raw request body, with its name as the `filename` query parameter — no multipart form, and therefore no extra backend dependency:

```
POST /sources/upload?filename=my_dataset.ttl
Content-Type: application/octet-stream

<raw file bytes>
```

```json
{
  "upload_id": "c97b11ac5f5d46c88574f79820a81af1",
  "filename": "my_dataset.ttl",
  "format": "turtle",
  "size_bytes": 3419,
  "triple_count": 52
}
```

The file is parsed on arrival and kept in memory only; nothing is written to disk. Use it as a source with `{"type": "upload", "upload_id": "…", "filename": "my_dataset.ttl"}`. The format is guessed from the extension and the file is parsed as it, so a file that is not readable RDF is refused here rather than at the first run. Only the final component of the supplied name is used and unsafe characters are replaced. The limit is 200 MB, and the file may have no more triples than the graph cache holds for uploads (`UPLOAD_CACHE_MAX_TRIPLES`, by default half of `GRAPH_CACHE_MAX_TRIPLES`).

### Status codes

| Code | Meaning |
| --- | --- |
| `401` | `BACKEND_API_TOKEN` is set and the `X-API-Token` header is missing or different. |
| `400` | A requested metric ID is not defined in the configuration, or a dataset's `metric_options` name an unknown metric, option or choice (user error). |
| `422` | A dataset could not be loaded, or evaluation failed. |
| `500` | A configured metric ID has no registered plugin — a configuration inconsistency, not user error. |
| `404` | *(export only)* No export data exists for the requested combination; run `/evaluate` first. |
| `400` | *(results import/export only)* The payload is not a readable archive, carries no datasets, or declares a schema version this tool does not support. |
| `400` | *(upload only)* The file is empty, its name has nothing usable in it or no recognised extension, it cannot be parsed, or it has more triples than the graph cache holds for uploads. |
| `413` | *(upload only)* The file exceeds the 200 MB upload limit. |

### Export categories

`exports_available` on each metric result lists the categories that can be downloaded, or `null` when the metric does not support export. Currently `foundational_format_consistency` is the only metric that exports; it exposes five categories:

| Category | Contents |
| --- | --- |
| `uri_validity` | Malformed or non-dereferenceable URIs. |
| `datatype_correctness` | Literals whose value does not match their declared datatype. |
| `language_tag_format` | Language tags that are not valid BCP 47, or that use subtags missing from the IANA registry (`english`, `en-UK`), with the reason. |
| `script_mismatch` | Texts mostly written in another alphabet than their language tag implies. A warning only: it does not affect the score. |
| `structural_issues` | Blank nodes and empty literals. |

Export rows are cached in memory during `/evaluate`, keyed by `(dataset_id, metric_id, category)`, and re-running an evaluation overwrites the entries for that dataset. The cache is process-local: it is emptied when the backend restarts, which is what a results archive protects against — importing one writes its rows back into the cache.

---

## Project Structure

```
backend/
  pyproject.toml             package definition: dependencies, the mqe command
  requirements.txt           exact dependency versions of the container image
  examples/
    configs/                 ready-made YAML evaluation configs
    results/                 sample CLI output
  src/echoes_mqe/            the package
    api/                     FastAPI endpoints and request handling
        evaluation_controller.py  the API layer implementation
    cli/                     Command-line interface (the mqe command)
        cli.py                    argument parsing and command dispatch
    config/                  Metric and dimension configuration
        metrics_config.json       single source of truth for metric metadata
        config_loader.py          config access helpers
    datasource/              Data source abstraction (Strategy + Factory)
        datasource_interface.py   the load() strategy interface
        datasource_factory.py     source-type dispatch
        sources/                  RDFFileSource, SPARQLEndpointSource
        upload_store.py           in-memory intake for files uploaded from the dashboard
    engine/
        evaluation_engine.py      pipeline orchestration
    export/                  Export and archive serialisation infrastructure
        export_cache.py           thread-safe in-memory export cache
        csv_writer.py             row serialisation
        result_archive.py         results archive format, shared by API and CLI
    graph/
        graph_cache.py            thread-safe singleton graph cache
        ontology_extractor.py     class/property hierarchy extraction
        scope_filter.py           class-based subgraph filtering, graph stats
    metrics/
        metric_plugin.py          shared plugin interface
        metric_registry.py        identifier -> plugin class registry
        language_tags.py          language tag checks shared by the metrics
        language_subtags.json     registered subtags, built by tools/build_language_subtags.py
        plugins/                  one file per metric
        shapes/                   SHACL profiles (EDM, core)
    models/                  Request, response, and internal models
    results_aggregator/
        result_aggregator.py      weighted score aggregation
    main.py                  FastAPI application entry point
  tests/                     Unit tests and RDF test fixtures

frontend/
    app.py                   Dash entry point + top-level layout
    api_client.py            HTTP client wrapping the backend endpoints
    store.py                 Shared application state (dcc.Store) definitions
    callbacks/               Reactive callback modules
        sources.py                source configuration and ontology loading
        evaluation.py             evaluation triggering, and the merge that
                                  derives store-results
        results_io.py             saved result import, export, and selection
        main_panel.py             view-mode dispatch
        ui.py                     drill-down, export, active-card styling
    layout/
        sidebar.py                data source + metric selection UI
        main_panel.py             guide / analysis / comparison views
        metric_details.py         detail panel composition
        components/
            metric_card.py            metric summary cards
            detail_views*.py          shared detail-view building blocks
            metric_renderers/         one renderer per metric
    charts/                  Pure Plotly chart functions, one file per metric
        palette.py                shared colour definitions
        primitives.py             reusable chart building blocks
```

---

## Extending the Tool

### Adding a metric

Three additive steps — no other component changes:

1. **Create the plugin** in `backend/src/echoes_mqe/metrics/plugins/`, subclassing `MetricPlugin`:

   ```python
   from metrics.metric_plugin import MetricPlugin
   from models.metric_result import MetricResult

   class MyMetric(MetricPlugin):
       id = "my_metric"

       def evaluate(self, context):
           try:
               score = ...  # compute over context.graph
               return MetricResult(
                   metric_id=self.id,
                   name=self.name,
                   score=score,
                   weight=self.weight,
                   details={...},
               )
           except Exception as exc:
               return self.error_result(str(exc))
   ```

   Use `self.error_result(...)` for recoverable failures instead of raising — partial evaluation results must stay available to the user.

2. **Register it** in `backend/src/echoes_mqe/metrics/metric_registry.py`:

   ```python
   METRIC_REGISTRY = {
       ...,
       "my_metric": MyMetric,
   }
   ```

3. **Describe it** in `backend/src/echoes_mqe/config/metrics_config.json`:

   ```json
   "my_metric": {
     "name": "My Metric",
     "description": "…",
     "tooltip": "…",
     "dimension": "Intrinsic",
     "weight": 1.0
   }
   ```

The metric now appears in the sidebar automatically. To visualize it beyond the default score card, add a chart module in `frontend/charts/` and a renderer in `frontend/layout/components/metric_renderers/`.

### Adding a data source type

1. Implement the `DataSource` interface in `backend/src/echoes_mqe/datasource/sources/`, returning an `rdflib.Graph` from `load()` and consulting the graph cache as the existing sources do.
2. Add a `case` for the new `type` value in `DataSourceFactory.create()`.

No engine or API change is required.

---

## Testing

Unit tests live in `backend/tests/`, with RDF fixtures under `backend/tests/resources/` and per-metric evaluation fixtures under `backend/tests/evaluation/`. Three suites exist: the data source layer; the results archive round trip (`test_result_archive.py`), which also checks every result file shipped in `backend/examples/results/` still imports; and the upload store (`test_upload_store.py`), which covers parsing uploads into memory (nothing on disk), format guessing, the handling of client-supplied file names, and the message once an upload has left memory.

From `backend/`, with the virtual environment active and the package installed (see [Installation](#installation)):

```bash
python -m pytest
```

The tests import the installed package, not the files under `src/`, so they check what users get. In CI they also run against the built wheel on Python 3.11 to 3.14 and on Windows, followed by the `mqe` commands run from another folder.

The evaluation fixtures are small, hand-written Turtle files, each isolating one condition — perfect coverage, invalid BCP 47 tags, multi-typed records, unknown classes, and so on — so that metric behaviour can be checked against a known expected outcome.

---

## Deployment

Each application has its own container image, built from `backend/Dockerfile` and `frontend/Dockerfile`. The GitHub Actions workflow `.github/workflows/build.yml` runs the tests and builds both images on every pull request; a push to `master` publishes them tagged `master` and `sha-<commit>`, and a version tag `v1.2.3` publishes `1.2.3` and `1.2`. Images go to `ghcr.io/upc-virvig/metadata-quality-evaluation-tool-backend` and `…-frontend` (set by `IMAGE_PREFIX` in the workflow).

| Image | Port | Environment variables |
| --- | --- | --- |
| backend | 8000 | `GRAPH_CACHE_MAX_TRIPLES` (default 5,000,000, the total), `UPLOAD_CACHE_MAX_TRIPLES` (the part of that total kept for uploads, default half), `BACKEND_API_TOKEN` (shared secret, see below) |
| frontend | 8050 | `BACKEND_URL` (required, e.g. `http://mqe-backend:8000`), `BACKEND_API_TOKEN` (the same secret as the backend's), `PORT`, `GUNICORN_WORKERS` (2), `GUNICORN_THREADS` (4), `GUNICORN_TIMEOUT` (3600 s) |

What a deployment must respect:

- **The backend runs as exactly one replica.** The graph and export caches live in its memory, so a second replica would not see the first one's caches; use a `Recreate` rollout so two never run at once. The frontend keeps its state in the browser and can run several replicas.
- **Evaluations take a long time.** Any proxy or route in front of the frontend needs a timeout of about an hour (on OpenShift, `haproxy.router.openshift.io/timeout: 3600s`), and must accept request bodies of 200 MB for uploads.
- **The backend needs outbound HTTP/HTTPS to any host:** Connectivity requests every URI in a dataset, and SPARQL sources query remote endpoints.
- **Nothing is written to disk**, so no volume is needed. Uploads and added profiles are held in memory and lost when the backend restarts.
- **Only the frontend should be reachable from outside.** The backend has no user accounts. Keep it off any public route, and set the same long random `BACKEND_API_TOKEN` on both images (e.g. from one Secret, generated with `python -c "import secrets; print(secrets.token_urlsafe(32))"`): the backend then refuses any request that does not carry it in `X-API-Token`, so reaching the backend's address is not enough to use it. Unset, nothing is checked, which is what local development needs.

---

## Troubleshooting

**"Cannot reach the backend. Make sure the FastAPI server is running."**
The Dash app is up but `uvicorn` is not, or it is bound to a different port. The frontend expects `http://127.0.0.1:8000`.

**`ModuleNotFoundError: No module named 'echoes_mqe'`.**
The package is not installed in the active environment. From `backend/`, run `pip install -e .` (see [Installation](#installation)).

**A SPARQL endpoint returns 502 or 422.**
Most often the query spans multiple lines inside a JSON body. Collapse it to a single line. If the query still fails, it may be too large or slow for the public endpoint — add or lower a `LIMIT`.

**A SPARQL query fails and the message mentions rate limiting.**
Public endpoints throttle aggressively — Wikidata has answered `429 Aggressively rate-limiting to 1 req / min` during service outages. Wait and retry; the graph cache means a successful load is not repeated. Errors from an endpoint are reported with the status code and the endpoint's own explanation, so the message distinguishes throttling, an unreachable host and a genuinely malformed query. Previously all three produced the same `Failed to query SPARQL endpoint: <url>`, because RDFLib collapses every transport failure into one ValueError about the query and the real cause was only visible in the server traceback.

**`DataSourceLoadError: SPARQL query could not return a CONSTRUCT graph.`**
The query is a `SELECT`. Rewrite it as a `CONSTRUCT` so the results can be materialized into a graph.

**Structural Completeness produces uninformative scores on non-EDM data.**
The metric validates against a detected schema profile. On data with no matching profile (DBpedia, for instance) it falls back to a generic core profile, and the result is of limited value. Prefer the other metrics for such collections, or scope the evaluation to the classes the profile actually targets.

**Results look stale after changing a source file on disk.**
The graph cache is keyed by source configuration, not by file modification time. Restart the backend to clear it.

**A CSV download from an imported result does nothing.**
The export cache is process-local, so a backend restart empties it. Import the archive again — that writes its export rows back into the cache.

**Importing a large archive is slow.**
Dash sends an uploaded file through a callback as a base64 data URL, which adds about a third to its size. Archives carrying the full export rows for a large collection can be several megabytes.

---

## Acknowledgements

Developed within the **ECHOES** European cultural heritage initiative.
