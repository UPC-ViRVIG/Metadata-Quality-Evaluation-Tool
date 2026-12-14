"""
Sidebar layout: data source cards, the ontology scope-selection tree,
the metric selection accordion, and saved result archives.
"""

from dash import html, dcc
import dash_bootstrap_components as dbc


def build_sidebar() -> html.Div:
    """
    Build the full application sidebar.

    Returns
    -------
    html.Div
        Complete sidebar layout.
    """
    return html.Div([
        _sources_section(),
        html.Hr(className="my-3"),
        _saved_results_section(),
        html.Hr(className="my-3"),
        _metrics_section(),
        html.Hr(className="my-3"),
        _run_section(),
    ])


def _sources_section() -> html.Div:
    """
    Build the data source management section.

    Returns
    -------
    html.Div
        Source management section layout.
    """
    return html.Div([
        html.P(
            "Data Sources",
            className="text-muted text-uppercase fw-semibold mb-2",
            style={"fontSize": "0.75rem", "letterSpacing": "0.08em"}
        ),
        html.Div(id="source-list"),
        dbc.Button(
            "+ Add Source",
            id="btn-add-source",
            color="primary",
            outline=True,
            size="sm",
            className="mt-2 w-100",
        ),
    ])


def _saved_results_section() -> html.Div:
    """
    Build the saved results management section.

    Returns
    -------
    html.Div
        Saved result import and selection section.
    """
    return html.Div([
        html.P(
            "Saved Results",
            className="text-muted text-uppercase fw-semibold mb-2",
            style={"fontSize": "0.75rem", "letterSpacing": "0.08em"}
        ),
        html.Div(id="saved-results-list"),
        dcc.Upload(
            id="upload-saved-results",
            accept=".json",
            multiple=False,
            children=dbc.Button(
                "Import Results",
                color="primary",
                outline=True,
                size="sm",
                className="mt-2 w-100",
            ),
        ),
        html.Div(
            id="saved-results-feedback",
            className="text-muted mt-2",
            style={"fontSize": "0.8rem"},
        ),
    ])


def _metrics_section() -> html.Div:
    """
    Build the quality metric selection section.

    Returns
    -------
    html.Div
        Metric selection section.
    """
    return html.Div([
        html.P(
            "Quality Metrics",
            className="text-muted text-uppercase fw-semibold mb-2",
            style={"fontSize": "0.75rem", "letterSpacing": "0.08em"}
        ),

        html.Div(id="metric-accordion"),
        dcc.Store(id="metric-selection", data=[]),
    ])


def _run_section() -> html.Div:
    """
    Build the evaluation execution section.

    Returns
    -------
    html.Div
        Evaluation control section.
    """
    from dash import dcc
    return html.Div([
        dcc.Download(id="download-results-archive"),
        dcc.Loading(
            id="loading-run",
            type="circle",
            color="#5B6EF5",
            children=dbc.Button(
                "Run Evaluation",
                id="btn-run-evaluation",
                color="primary",
                size="sm",
                className="w-100 mb-2",
                disabled=True,
            ),
        ),
        html.Div(
            id="run-feedback",
            className="text-muted",
            style={"fontSize": "0.8rem"},
        ),
        html.Div(id="export-results-list"),
        html.Div(
            id="export-feedback",
            className="text-muted mt-1",
            style={"fontSize": "0.8rem"},
        ),
    ])


def build_source_item(source: dict) -> html.Div:
    """
    Build a single source card.

    Parameters
    ----------
    source : dict
        Source definition from store-sources.
        Structure:
            {
                "id": str,
                "label": str,
                "selected": bool,
                "expanded": bool,
                "source_config": dict,
                "scope": list[str] | None,
            }

    Returns
    -------
    html.Div
        Source card + scope tree container.

    Card Controls
    -------------
    checkbox
        Enable/disable participation in evaluation.
    expand button
        Toggle ontology scope tree visibility.
    edit button
        Open source editing modal.
    delete button
        Remove source from store.
    """
    source_id   = source["id"]
    label       = source["label"]
    selected    = source["selected"]
    expanded    = source.get("expanded", False)
    scope       = source.get("scope") or []
    config_type = source["source_config"]["type"]

    type_badge = dbc.Badge(
        "SPARQL" if config_type == "sparql_endpoint" else "File",
        color="secondary",
        className="ms-1",
        style={"fontSize": "0.65rem"},
    )

    scope_badge = dbc.Badge(
        f"{len(scope)} classes",
        color="primary",
        className="ms-1",
        style={"fontSize": "0.65rem"},
    ) if scope else None

    expand_icon = "▾" if expanded else "▸"

    card = dbc.Card(
        dbc.CardBody(
            dbc.Row([
                dbc.Col(
                    dbc.Checkbox(
                        id={"type": "source-checkbox", "index": source_id},
                        value=selected,
                        label=html.Span(
                            [label, type_badge] + ([scope_badge] if scope_badge else [])
                        ),
                    ),
                    width=7,
                    className="d-flex align-items-center",
                ),

                dbc.Col(
                    dbc.Button(
                        expand_icon,
                        id={"type": "btn-expand-source", "index": source_id},
                        color="link",
                        size="sm",
                        className="text-muted p-0",
                        style={"lineHeight": "1", "fontSize": "0.85rem"},
                        title="Filter scope",
                    ),
                    width=1,
                    className="d-flex align-items-center justify-content-end",
                ),

                dbc.Col(
                    dbc.Button(
                        "✎",
                        id={"type": "btn-edit-source", "index": source_id},
                        color="link",
                        size="sm",
                        className="text-muted p-0",
                        style={"lineHeight": "1", "fontSize": "0.9rem"},
                        title="Edit source",
                    ),
                    width=2,
                    className="d-flex align-items-center justify-content-end",
                ),

                dbc.Col(
                    dbc.Button(
                        "✕",
                        id={"type": "btn-delete-source", "index": source_id},
                        color="link",
                        size="sm",
                        className="text-muted p-0",
                        style={"lineHeight": "1"},
                        title="Delete source",
                    ),
                    width=2,
                    className="d-flex align-items-center justify-content-end",
                ),

            ], align="center", className="g-0"),
            className="py-2 px-2",
        ),
        className="mb-0",
        style={"border": "1px solid #dee2e6", "borderRadius": "4px 4px 0 0" if expanded else "4px"},
    )

    tree_panel = html.Div(
        id={"type": "scope-tree", "index": source_id},
        style={"display": "none"},   
    )

    return html.Div([card, tree_panel], className="mb-1")


def build_export_item(dataset_id: str, label: str) -> dbc.Button:
    """
    Build an export button for one evaluated dataset.

    Each dataset is exported on its own, so that a saved result is
    always a single dataset and can be recombined freely with other
    results later.

    Parameters
    ----------
    dataset_id : str
        Identifier of the dataset in the most recent run.
    label : str
        Human-readable dataset label shown on the button.

    Returns
    -------
    dbc.Button
        Export button for that dataset.
    """
    return dbc.Button(
        [html.Span(label, className="text-truncate"), html.Span("⭱")],
        id={"type": "btn-export-dataset", "index": dataset_id},
        color="secondary",
        outline=True,
        size="sm",
        className="w-100 mb-1 d-flex justify-content-between align-items-center",
        style={"fontSize": "0.75rem"},
        title=f"Save the results for {label}",
    )


def build_saved_result_item(dataset_id: str, entry: dict) -> html.Div:
    """
    Build a single saved result card.

    Parameters
    ----------
    dataset_id : str
        Identifier the result was given when the archive was imported.
    entry : dict
        A store-imported entry: the dataset result, its selection flag,
        and the archive metadata it came from.

    Returns
    -------
    html.Div
        Saved result card.

    Card Controls
    -------------
    checkbox
        Include or exclude the result from the current view.
    delete button
        Remove the saved result from the store.
    """
    dataset  = entry.get("dataset") or {}
    archive  = entry.get("archive") or {}
    selected = entry.get("selected", False)
    label    = dataset.get("label") or dataset_id

    saved_badge = dbc.Badge(
        "Saved",
        color="secondary",
        className="ms-1",
        style={"fontSize": "0.65rem"},
    )

    created_at = archive.get("created_at")
    subtitle = (created_at or "")[:10] or "date unknown"
    metric_count = len(dataset.get("metrics") or [])

    card = dbc.Card(
        dbc.CardBody([
            dbc.Row([
                dbc.Col(
                    dbc.Checkbox(
                        id={"type": "saved-result-checkbox", "index": dataset_id},
                        value=selected,
                        label=html.Span([label, saved_badge]),
                    ),
                    width=10,
                    className="d-flex align-items-center",
                ),

                dbc.Col(
                    dbc.Button(
                        "✕",
                        id={"type": "btn-delete-saved", "index": dataset_id},
                        color="link",
                        size="sm",
                        className="text-muted p-0",
                        style={"lineHeight": "1"},
                        title="Remove saved result",
                    ),
                    width=2,
                    className="d-flex align-items-center justify-content-end",
                ),
            ], align="center", className="g-0"),

            html.Small(
                f"{subtitle} · {metric_count} metric(s)",
                className="text-muted d-block",
                style={"fontSize": "0.7rem"},
            ),
        ], className="py-2 px-2"),
        className="mb-1",
        style={"border": "1px solid #dee2e6", "borderRadius": "4px"},
    )

    return card


def build_scope_tree(classes: list[dict], source_id: str,
                     selected_uris: set | None) -> html.Div:
    """
    Renders the ontology class tree as a recursive checkbox list.

    Cascade visual rules:
      - All descendants selected  → parent checked, normal style
      - Some descendants selected → parent checked, amber badge "partial"
      - No descendants selected   → parent unchecked

    A Select all / Unselect all row sits above the tree. With no scope
    set, every class is shown as selected.

    Parameters
    ----------
    classes       : list of class dicts from /ontology response
    source_id     : used to build pattern-matched checkbox ids
    selected_uris : set of URIs currently in source["scope"], or None
                    when no scope is set and every class is included
    """
    if not classes:
        return html.P("No classes found.", className="text-muted mb-0",
                      style={"fontSize": "0.8rem"})

    def _all_descendant_uris(cls: dict) -> set:
        """Return the URIs of every descendant class, recursively."""
        result = set()
        for child in cls.get("children", []):
            result.add(child["uri"])
            result |= _all_descendant_uris(child)
        return result

    def _render_node(cls: dict, depth: int = 0) -> html.Div:
        """Recursively render one class node and its children as checkboxes."""
        uri        = cls["uri"]
        label      = cls.get("label", uri.split("#")[-1].split("/")[-1])
        count      = cls.get("instance_count", 0)
        children   = cls.get("children", [])
        checked    = selected_uris is None or uri in selected_uris
        aliases    = [a.split("#")[-1].split("/")[-1]
                      for a in cls.get("aliases", [])]
        if aliases:
            label = f"{label} (=" + ", =".join(aliases) + ")"

        # Partial selection indicator for parents with children
        partial_badge = None
        if children and selected_uris is not None:
            desc_uris     = _all_descendant_uris(cls)
            selected_desc = desc_uris & selected_uris
            if selected_desc and selected_desc != desc_uris:
                partial_badge = dbc.Badge(
                    "partial", color="warning", className="ms-1",
                    style={"fontSize": "0.6rem"},
                )

        row = dbc.Row([
            dbc.Col(
                dbc.Checkbox(
                    id={"type": "scope-checkbox", "index": f"{source_id}::{uri}"},
                    value=checked,
                    label=html.Span(
                        [label,
                         dbc.Badge(str(count), color="secondary",
                                   className="ms-1",
                                   style={"fontSize": "0.6rem"})]
                        + ([partial_badge] if partial_badge else [])
                    ),
                ),
                width=12,
                style={"paddingLeft": f"{depth * 16 + 4}px"},
            ),
        ], className="g-0 mb-1")

        child_nodes = [_render_node(c, depth + 1) for c in children]
        return html.Div([row] + child_nodes)

    link_style = {"fontSize": "0.75rem", "textDecoration": "none"}
    controls = html.Div([
        dbc.Button(
            "Select all",
            id={"type": "btn-scope-all", "index": source_id},
            color="link", size="sm", className="p-0 me-2",
            style=link_style,
        ),
        dbc.Button(
            "Unselect all",
            id={"type": "btn-scope-none", "index": source_id},
            color="link", size="sm", className="p-0",
            style=link_style,
        ),
    ], className="mb-1")

    return html.Div([controls] + [_render_node(c) for c in classes])


def build_add_source_modal() -> dbc.Modal:
    """
    Modal used for both adding and editing a source.

    - "modal-title"     — text swapped by callback ("Add" vs "Edit")
    - "modal-edit-id"   — hidden store carrying the id of the source being
                          edited, or None when adding a new one

    Returns
    -------
    dbc.Modal
        Source configuration modal.
    """
    return dbc.Modal([
        dbc.ModalHeader(
            dbc.ModalTitle("Add Data Source", id="modal-title")
        ),
        dbc.ModalBody([

            # Hidden store: source id when editing, None when adding
            dcc.Store(id="modal-edit-id", data=None),

            # Hidden store: the uploaded file's source config, or None
            dcc.Store(id="modal-upload", data=None),

            dbc.Label("Label", html_for="input-source-label"),
            dbc.Input(
                id="input-source-label",
                placeholder="e.g. My Local Dataset",
                className="mb-3",
            ),

            dbc.Label("Source type"),
            dbc.RadioItems(
                id="input-source-type",
                options=[
                    {"label": "RDF File",        "value": "rdf_file"},
                    {"label": "SPARQL Endpoint", "value": "sparql_endpoint"},
                ],
                value="rdf_file",
                className="mb-3",
            ),

            # RDF File fields
            html.Div(
                id="source-fields-rdf",
                children=[
                    dbc.Label("File", html_for="upload-source-file"),
                    dcc.Upload(
                        id="upload-source-file",
                        accept=".ttl,.rdf,.nt,.n3,.owl,.xml,.jsonld",
                        multiple=False,
                        children=html.Div([
                            "Drag and drop, or ",
                            html.A("select a file",
                                   style={"textDecoration": "underline"}),
                        ]),
                        style={
                            "borderWidth":     "1px",
                            "borderStyle":     "dashed",
                            "borderColor":     "#adb5bd",
                            "borderRadius":    "6px",
                            "textAlign":       "center",
                            "padding":         "18px",
                            "cursor":          "pointer",
                            "backgroundColor": "#f8f9fa",
                            "fontSize":        "0.8rem",
                        },
                    ),
                    # The backend parses the file before answering, which
                    # takes seconds for a large one; the spinner shows it
                    # is working.
                    dcc.Loading(
                        id="loading-upload-source",
                        type="circle",
                        color="#5B6EF5",
                        children=html.Div(
                            id="upload-source-feedback",
                            className="text-muted mt-1",
                            style={"fontSize": "0.78rem", "minHeight": "1.2rem"},
                        ),
                    ),
                    dbc.Label("or enter a path on the server",
                              html_for="input-file-path",
                              className="text-muted mt-2",
                              style={"fontSize": "0.78rem"}),
                    dbc.Input(
                        id="input-file-path",
                        placeholder="e.g. data/my_dataset.ttl",
                        className="mb-2",
                    ),
                    dbc.Label("Format", html_for="input-file-format"),
                    dbc.Select(
                        id="input-file-format",
                        options=[
                            {"label": "Turtle (.ttl)",   "value": "turtle"},
                            {"label": "RDF/XML (.rdf)",  "value": "xml"},
                            {"label": "N-Triples (.nt)", "value": "nt"},
                            {"label": "N3 (.n3)",        "value": "n3"},
                            {"label": "JSON-LD (.jsonld)", "value": "json-ld"},
                        ],
                        value="turtle",
                    ),
                ],
            ),

            html.Div(
                id="source-fields-sparql",
                style={"display": "none"},
                children=[
                    dbc.Label("Endpoint URL", html_for="input-endpoint-url"),
                    dbc.Input(
                        id="input-endpoint-url",
                        placeholder="e.g. https://dbpedia.org/sparql",
                        className="mb-2",
                    ),
                    dbc.Label("CONSTRUCT query", html_for="input-sparql-query"),
                    dbc.Textarea(
                        id="input-sparql-query",
                        placeholder="CONSTRUCT { ?s ?p ?o } WHERE { ... }",
                        rows=5,
                    ),
                ],
            ),

            html.Div(
                id="modal-source-feedback",
                className="mt-2 text-danger",
                style={"fontSize": "0.8rem"},
            ),
        ]),

        dbc.ModalFooter([
            dbc.Button(
                "Cancel",
                id="btn-modal-cancel",
                color="secondary",
                outline=True,
                className="me-2",
            ),
            dbc.Button(
                "Save",
                id="btn-modal-confirm",
                color="primary",
            ),
        ]),
    ],
        id="modal-add-source",
        is_open=False,
        backdrop="static",
    )


def build_metric_options_modal() -> dbc.Modal:
    """
    Build the window for a metric's per-source options.

    Its title and body are filled in by callbacks when a metric's gear
    is clicked, since which metrics have options comes from the backend.

    Returns
    -------
    dbc.Modal
        Metric options window.
    """
    return dbc.Modal(
        [
            dbc.ModalHeader(dbc.ModalTitle(id="metric-options-title")),
            dbc.ModalBody([
                html.Div(id="metric-options-body"),
                # Outcome of the last profile upload or removal, shown
                # in the section it concerns when the body is built.
                dcc.Store(id="shacl-upload-message", data=None),
            ]),
            dbc.ModalFooter(
                dbc.Button("Close", id="btn-metric-options-close",
                           color="secondary", size="sm"),
            ),
        ],
        id="modal-metric-options",
        is_open=False,
        size="lg",
        scrollable=True,
    )


def build_run_warning_modal() -> dbc.Modal:
    """
    Build the window that asks the user to confirm a run.

    Shown when a metric reports that a choice does not fit the data,
    such as a SHACL profile matching no records. The warnings and the
    buttons for changing each choice are filled in by the run callback;
    "Yes, evaluate" runs with the choices as they are.

    Returns
    -------
    dbc.Modal
        Run confirmation window.
    """
    return dbc.Modal(
        [
            dbc.ModalHeader(dbc.ModalTitle("Check before evaluating")),
            dbc.ModalBody([
                html.Div(id="run-warning-body"),
                html.P("Are you sure you want to proceed with the evaluation?",
                       className="mb-0 mt-3 fw-semibold",
                       style={"fontSize": "0.9rem"}),
            ]),
            dbc.ModalFooter([
                html.Div(id="run-warning-actions", className="me-auto"),
                dbc.Button("Yes, evaluate", id="btn-run-confirm",
                           color="primary", size="sm", n_clicks=0),
            ]),
        ],
        id="modal-run-warning",
        is_open=False,
        size="lg",
        scrollable=True,
    )


def build_profile_modal() -> dbc.Modal:
    """
    Build the window showing what a SHACL profile checks.

    Returns
    -------
    dbc.Modal
        Profile definition window.
    """
    return dbc.Modal(
        [
            dbc.ModalHeader(dbc.ModalTitle("SHACL profile")),
            dbc.ModalBody(html.Div(id="profile-view-body")),
            dbc.ModalFooter(
                dbc.Button("Close", id="btn-profile-view-close",
                           color="secondary", size="sm"),
            ),
        ],
        id="modal-profile-view",
        is_open=False,
        size="lg",
        scrollable=True,
    )
