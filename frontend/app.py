"""
Main Dash application entry point.

This module initializes the frontend application, defines the global
layout structure, registers shared client-side state stores, and loads
all callback modules.

Main Layout Structure
---------------------
Top Bar
    Application title/header.
Sidebar
    Dataset management, metric selection, ontology browsing.
Main Panel
    Dynamic metric visualizations and evaluation results.
Modal Layer
    Source/dataset configuration dialogs.

Shared State Stores
-------------------
store-sources
    User-configured dataset sources.
store-computed
    Results of the most recent evaluation run.
store-imported
    Results loaded from saved archive files, keyed by dataset id.
store-results
    Evaluation results shown in the main panel, derived from the
    computed and imported stores.
store-ontology
    Cached ontology/class hierarchy data.
store-ui
    Transient UI interaction state.
store-metric-dims
    Metric-to-dimension mapping metadata.
store-dimensions
    Quality dimension descriptions and tooltips.
store-metric-options
    Options each configurable metric accepts, from GET /metrics.
store-profiles
    SHACL profile definitions, from GET /profiles.
"""
import dash
from dash import html, dcc
import dash_bootstrap_components as dbc

from layout.sidebar import build_sidebar, build_add_source_modal, build_metric_options_modal, build_profile_modal, build_run_warning_modal


app = dash.Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP],
    suppress_callback_exceptions=True,
)

server = app.server

app.layout = dbc.Container(
    fluid=True,
    children=[

        # ── Stores ────────────────────────────────────────────────────────
        dcc.Store(id="store-sources", data=[]),
        dcc.Store(id="store-computed", data=None),
        dcc.Store(id="store-imported", data={}),
        dcc.Store(id="store-results",  data=None),
        dcc.Store(id="store-ontology", data={}),
        dcc.Store(id="store-ui", data={
            "active_metric": None,
            "active_class":  None
        }),

        dcc.Store(id="store-metric-dims",  data={}),

        dcc.Store(id="store-dimensions",  data={}),
        dcc.Store(id="store-metric-options", data={}),
        dcc.Store(id="store-profiles",       data=[]),
        dcc.Store(id="metric-options-active"),
        dcc.Store(id="metric-options-preview"),

        # ── Modal ─────────────────────────────────────────────────────────
        build_add_source_modal(),
        build_metric_options_modal(),
        build_profile_modal(),
        build_run_warning_modal(),

        # ── Top bar ───────────────────────────────────────────────────────
        dbc.Row(
            dbc.Col(
                html.H4(
                    "Metadata Quality Evaluator",
                    className="my-3 text-muted fw-light",
                )
            )
        ),

        # ── Main area ─────────────────────────────────────────────────────
        dbc.Row([
            dbc.Col(build_sidebar(), width=3),
            dbc.Col(id="main-panel", width=9, children=[]),
        ]),
    ]
)


import callbacks.sources      # noqa: F401, E402
import callbacks.evaluation   # noqa: F401, E402
import callbacks.results_io   # noqa: F401, E402
import callbacks.metric_options  # noqa: F401, E402
import callbacks.main_panel   # noqa: F401, E402
import callbacks.ui            # noqa: F401, E402

if __name__ == "__main__":
    app.run(debug=True, port=8050,use_reloader=False)