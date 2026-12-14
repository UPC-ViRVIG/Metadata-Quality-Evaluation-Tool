"""
Sidebar state-management and dataset configuration callbacks.

Primary Shared Stores
---------------------
store-sources
    Source configuration and ontology scope state.
store-ontology
    Lazily loaded ontology hierarchy cache.
metric-selection
    Flattened list of selected metrics.
store-metric-dims
    Metric → dimension lookup mapping.
store-dimensions
    Dimension metadata cache.
"""

import base64
import uuid

from dash import Input, Output, State, ALL, callback, ctx, no_update
import dash_bootstrap_components as dbc
from dash import html

from api_client import get_metrics, get_dimensions, APIError
from layout.sidebar import build_source_item
from store import make_source

_LABEL_STYLE = {
    "display": "flex", "alignItems": "center", "gap": "8px",
    "marginBottom": "4px", "fontSize": "0.875rem", "cursor": "pointer",
}

@callback(
    Output("metric-accordion",   "children"),
    Output("metric-selection",   "data"),
    Output("store-metric-dims",  "data"),
    Output("store-dimensions",   "data"),
    Output("store-metric-options", "data"),
    Input("store-sources", "id"),
)
def populate_metrics(_):
    """
    Initialize metric selection UI and dimension metadata.

    Backend Endpoints
    -----------------
    GET /metrics
    GET /dimensions

    Outputs
    -------
    metric-accordion.children
        Dynamically generated metric accordion layout.
    metric-selection.data
        Initial empty metric selection list.
    store-metric-dims.data
        Mapping:
            metric_id -> dimension_name

    store-dimensions.data
        Cached dimension metadata.
    store-metric-options.data
        Mapping:
            metric_id -> {name, options}
        for metrics that accept options; a gear next to each opens them.
    """
    try:
        metrics    = get_metrics()
        dimensions = get_dimensions()
    except APIError:
        return [], [], {}, {}, {}

    dim_info = {d["name"]: d for d in dimensions}

    from collections import OrderedDict
    by_dim: dict[str, list] = OrderedDict()
    for m in metrics:
        dim = m.get("dimension", "Other")
        by_dim.setdefault(dim, []).append(m)

    items = []
    for dim, dim_metrics in by_dim.items():
        options = [
            {"label": m["name"], "value": m["metric_id"]}
            for m in dim_metrics
        ]

        # Tooltips
        tip_spans = []
        for m in dim_metrics:
            tip_id = f"tip-metric-{m['metric_id']}"
            tip_spans.append(html.Div([
                html.Span(" ℹ", id=tip_id,
                          style={"fontSize": "0.70rem", "color": "#adb5bd",
                                 "cursor": "help", "userSelect": "none"}),
                dbc.Tooltip(
                    [html.Strong(m.get("tooltip", "")), html.Br(),
                     html.Small(m.get("description", ""),
                                style={"color": "#dee2e6"})],
                    target=tip_id, placement="right",
                    style={"maxWidth": "280px"},
                ),
            ] + ([dbc.Button(
                "⚙",
                id={"type": "btn-metric-options", "index": m["metric_id"]},
                color="link", size="sm",
                className="p-0 ms-1 text-muted",
                style={"fontSize": "0.8rem", "lineHeight": "1",
                       "verticalAlign": "baseline", "textDecoration": "none"},
                title=f"Options for {m['name']}",
            )] if m.get("options") else []),
                style={"marginBottom": "4px", "lineHeight": "1.6rem"}))

        dim_tip_id     = f"tip-dim-{dim.lower().replace(' ', '-')}"
        dim_info_entry = dim_info.get(dim, {})

        title = html.Span([
            html.Span(dim, style={"fontSize": "0.82rem", "fontWeight": "500"}),
            html.Span(" ℹ", id=dim_tip_id,
                      style={"fontSize": "0.70rem", "color": "#adb5bd",
                             "cursor": "help", "userSelect": "none"}),
            dbc.Tooltip(
                [html.Strong(dim_info_entry.get("tooltip", "")), html.Br(),
                 html.Small(dim_info_entry.get("description", ""),
                            style={"color": "#dee2e6"})],
                target=dim_tip_id, placement="right",
                style={"maxWidth": "280px"},
            ),
        ])

        items.append(
            dbc.AccordionItem(
                dbc.Row([
                    dbc.Col(
                        dbc.Checklist(
                            id={"type": "dim-checklist", "index": dim},
                            options=options,
                            value=[],
                            labelStyle=_LABEL_STYLE,
                        ),
                        width=10,
                    ),
                    dbc.Col(
                        html.Div(tip_spans),
                        width=2,
                        className="ps-0",
                    ),
                ], className="g-0"),
                title=title,
            )
        )

    accordion = dbc.Accordion(
        items,
        start_collapsed=False,
        always_open=True,
        flush=True,
        className="mb-1",
        style={"fontSize": "0.875rem"},
    )

    dims_map   = {m["metric_id"]: m.get("dimension", "Other") for m in metrics}
    dims_store = {d["name"]: {"description": d["description"],
                               "tooltip":     d["tooltip"]}
                  for d in dimensions}
    options_store = {
        m["metric_id"]: {"name": m["name"], "options": m["options"]}
        for m in metrics if m.get("options")
    }
    return accordion, [], dims_map, dims_store, options_store


@callback(
    Output("modal-upload",           "data",     allow_duplicate=True),
    Output("input-file-path",        "value",    allow_duplicate=True),
    Output("input-file-format",      "value",    allow_duplicate=True),
    Output("upload-source-feedback", "children", allow_duplicate=True),
    Output("upload-source-file",     "contents", allow_duplicate=True),
    Input("upload-source-file",      "contents"),
    State("upload-source-file",      "filename"),
    prevent_initial_call=True,
)
def upload_source_file_callback(contents, filename):
    """
    Send a dropped RDF file to the backend and point the source at it.

    The backend parses the file into memory, without storing it, and
    reports back an upload id, which confirm_modal turns into an upload
    source. Parsing happens on upload, so a file that is not readable
    RDF is refused here rather than at the first run.

    Outputs
    -------
    modal-upload.data
        The upload source configuration: {type, upload_id, filename,
        format}.
    input-file-path.value
        Cleared, so the source uses the upload rather than a path.
    input-file-format.value
        Serialisation the backend parsed the file as.
    upload-source-feedback.children
        What was uploaded, or why it was refused.
    upload-source-file.contents
        Cleared so that re-selecting the same file triggers again.

    Parameters
    ----------
    contents : str | None
        Base64 data URL delivered by the upload component.
    filename : str | None
        Name of the file chosen in the browser.

    Returns
    -------
    tuple
        Structure:

            (
                upload_config,
                file_path,
                file_format,
                feedback_message,
                upload_contents
            )

    """
    if not contents:
        return no_update, no_update, no_update, no_update, None

    try:
        payload = base64.b64decode(contents.split(",", 1)[-1])
    except (ValueError, TypeError):
        return (no_update, no_update, no_update,
                "Could not read the selected file.", None)

    from api_client import upload_source_file, APIError

    try:
        stored = upload_source_file(filename or "upload.ttl", payload)
    except APIError as exc:
        return no_update, no_update, no_update, exc.message, None

    size_kb = max(1, round(stored["size_bytes"] / 1024))
    # Naming the format makes a wrong guess visible, since it comes from
    # the file extension rather than from the contents.
    message = (f"Uploaded {stored['filename']} ({size_kb:,} KB, "
               f"{stored['triple_count']:,} triples, read as "
               f"{stored['format']}).")
    upload_config = {
        "type":      "upload",
        "upload_id": stored["upload_id"],
        "filename":  stored["filename"],
        "format":    stored["format"],
    }

    return upload_config, "", stored["format"], message, None


@callback(
    Output("metric-selection", "data", allow_duplicate=True),
    Input({"type": "dim-checklist", "index": ALL}, "value"),
    State({"type": "dim-checklist", "index": ALL}, "options"),
    prevent_initial_call=True,
)
def sync_metric_selection(checklist_values, checklist_options):
    """
    Flatten all per-dimension checklist selections into one list.

    A checklist reports its value in the order the boxes were ticked, so
    the selection is re-sorted to follow each checklist's own options.
    Those come from the metric configuration, which is also what orders
    the sidebar, so result cards end up in the same order as the metrics
    the user sees rather than in the order they happened to click.

    Parameters
    ----------
    checklist_values : list[list[str]]
        Per-dimension selected metric identifiers.
    checklist_options : list[list[dict]]
        Per-dimension checklist options, in configuration order.

    Returns
    -------
    list[str]
        Flattened list of selected metric identifiers.
    """
    flat = []
    for vals, options in zip(checklist_values or [], checklist_options or []):
        order = [o["value"] for o in (options or [])]
        flat.extend(sorted(
            vals or [],
            key=lambda mid: order.index(mid) if mid in order else len(order),
        ))
    return flat

@callback(
    Output("modal-add-source",     "is_open"),
    Output("modal-title",          "children"),
    Output("modal-edit-id",        "data"),
    Output("input-source-label",   "value"),
    Output("input-source-type",    "value"),
    Output("input-file-path",      "value"),
    Output("input-file-format",    "value"),
    Output("input-endpoint-url",   "value"),
    Output("input-sparql-query",   "value"),
    Output("modal-source-feedback","children"),
    Output("modal-upload",         "data",     allow_duplicate=True),
    Output("upload-source-feedback", "children", allow_duplicate=True),
    # Triggers
    Input("btn-add-source",   "n_clicks"),
    Input("btn-modal-cancel", "n_clicks"),
    Input({"type": "btn-edit-source", "index": ALL}, "n_clicks"),
    # State needed for edit pre-fill
    State("store-sources", "data"),
    prevent_initial_call=True,
)
def open_or_close_modal(
    _add, _cancel, _edit_clicks,
    sources,
):
    """
    Control the dataset/source configuration modal lifecycle.

    This callback unifies:
        - open-for-add
        - open-for-edit
        - cancel/close

    Outputs
    -------
    modal-add-source.is_open
        Modal visibility state.
    modal-title.children
        Context-sensitive modal title.
    modal-edit-id.data
        Source ID currently being edited.
        None indicates add mode.
    input-* fields
        Modal form field state.
    modal-source-feedback.children
        Validation or error feedback.
    modal-upload.data
        The uploaded file the source uses, or None.
    upload-source-feedback.children
        Names the uploaded file of a source being edited.
    """
    trigger = ctx.triggered_id

    # Cancel
    if trigger == "btn-modal-cancel":
        return (
            False,
            no_update, no_update, no_update, no_update,
            no_update, no_update, no_update, no_update,
            "", no_update, no_update,
        )

    # Add
    if trigger == "btn-add-source":
        return (
            True,
            "Add Data Source",
            None,          # no source being edited
            "",            # label
            "rdf_file",    # type
            "",            # file path
            "turtle",      # format
            "",            # endpoint url
            "",            # sparql query
            "",            # feedback
            None,          # no uploaded file yet
            "",            # upload feedback
        )

    # Edit
    if isinstance(trigger, dict) and trigger.get("type") == "btn-edit-source":
        # Guard: only act when a click actually happened
        if not any(n for n in (_edit_clicks or []) if n):
            return (False, no_update, no_update, no_update, no_update,
                    no_update, no_update, no_update, no_update, "",
                    no_update, no_update)

        source_id = trigger["index"]
        source    = next((s for s in (sources or []) if s["id"] == source_id), None)

        if source is None:
            return (False, no_update, no_update, no_update, no_update,
                    no_update, no_update, no_update, no_update, "",
                    no_update, no_update)

        cfg = source["source_config"]
        # An uploaded file is shown under the RDF File type, as it was
        # chosen there.
        is_upload = cfg["type"] == "upload"
        return (
            True,
            "Edit Data Source",
            source_id,
            source["label"],
            "rdf_file" if is_upload else cfg["type"],
            cfg.get("file_path") or "",
            cfg.get("format",        "turtle"),
            cfg.get("endpoint_url",  ""),
            cfg.get("query",         ""),
            "",
            cfg if is_upload else None,
            f"Uses the uploaded file {cfg.get('filename')}." if is_upload else "",
        )

    return (False, no_update, no_update, no_update, no_update,
            no_update, no_update, no_update, no_update, "",
            no_update, no_update)

@callback(
    Output("source-fields-rdf",    "style"),
    Output("source-fields-sparql", "style"),
    Input("input-source-type", "value"),
)
def toggle_source_fields(source_type):
    """
    Toggle visible source configuration form sections

    Parameters
    ----------
    source_type : str
        Selected source type.
        Supported values:
            - "rdf_file"
            - "sparql_endpoint"

    Returns
    -------
    tuple[dict, dict]
        Style dictionaries controlling visibility of:
            (
                rdf_fields_style,
                sparql_fields_style
            )
    """
    if source_type == "rdf_file":
        return {}, {"display": "none"}
    return {"display": "none"}, {}

@callback(
    Output("store-sources",         "data",     allow_duplicate=True),
    Output("modal-source-feedback", "children", allow_duplicate=True),
    Output("modal-add-source",      "is_open",  allow_duplicate=True),
    Input("btn-modal-confirm", "n_clicks"),
    State("modal-edit-id",       "data"),
    State("store-sources",       "data"),
    State("input-source-label",  "value"),
    State("input-source-type",   "value"),
    State("input-file-path",     "value"),
    State("input-file-format",   "value"),
    State("input-endpoint-url",  "value"),
    State("input-sparql-query",  "value"),
    State("modal-upload",        "data"),
    prevent_initial_call=True,
)
def confirm_modal(
    n_clicks,
    edit_id,
    sources,
    label, source_type,
    file_path, file_format,
    endpoint_url, sparql_query,
    upload_config,
):
    """
    Persist dataset/source configuration changes. 
    Supports creating and updating sources.

    Returns
    -------
    store-sources.data
        Updated frontend source state.
    modal-source-feedback.children
        Validation feedback message.
    modal-add-source.is_open
        Modal visibility state.
    """
    if not n_clicks:
        return no_update, no_update, no_update

    label = (label or "").strip()
    if not label:
        return no_update, "Please enter a label.", no_update

    file_path = (file_path or "").strip()
    if source_type == "rdf_file" and upload_config and not file_path:
        source_config = upload_config
    elif source_type == "rdf_file":
        if not file_path:
            return no_update, "Please upload a file or enter a path.", no_update
        source_config = {
            "type":      "rdf_file",
            "file_path": file_path,
            "format":    file_format or "turtle",
        }
    else:
        endpoint_url = (endpoint_url or "").strip()
        sparql_query = (sparql_query or "").strip()
        if not endpoint_url:
            return no_update, "Please enter an endpoint URL.", no_update
        if not sparql_query:
            return no_update, "Please enter a CONSTRUCT query.", no_update
        source_config = {
            "type":         "sparql_endpoint",
            "endpoint_url": endpoint_url,
            "query":        sparql_query,
        }

    sources = sources or []

    if edit_id is not None:
        updated = []
        for s in sources:
            if s["id"] == edit_id:
                updated.append({
                    **s,
                    "label":         label,
                    "source_config": source_config,
                })
            else:
                updated.append(s)
        return updated, "", False

    new_source = make_source(
        id=str(uuid.uuid4()),
        label=label,
        source_config=source_config,
        selected=True,
    )
    return sources + [new_source], "", False

@callback(
    Output("store-sources", "data", allow_duplicate=True),
    Input({"type": "btn-delete-source", "index": ALL}, "n_clicks"),
    State("store-sources", "data"),
    prevent_initial_call=True,
)
def delete_source(n_clicks_list, sources):
    """
    Delete a dataset/source from frontend state.

    Parameters
    ----------
    n_clicks_list : list[int | None]
        Pattern-matching delete button click states.
    sources : list[dict]
        Current source configuration state.

    Returns
    -------
    list[dict]
        Updated source list with the selected source removed.
    """
    if not any(n for n in (n_clicks_list or []) if n):
        return no_update

    source_id = ctx.triggered_id["index"]
    return [s for s in (sources or []) if s["id"] != source_id]


@callback(
    Output("store-sources", "data", allow_duplicate=True),
    Input({"type": "source-checkbox", "index": ALL}, "value"),
    State("store-sources", "data"),
    prevent_initial_call=True,
)
def toggle_source_selection(checkbox_values, sources):
    """
    Synchronize dataset selection checkboxes with store-sources state.
    """
    if not sources:
        return no_update

    checked_map = {
        item["id"]["index"]: item["value"]
        for item in ctx.inputs_list[0]
    }

    updated = []
    for source in sources:
        s = dict(source)
        if source["id"] in checked_map:
            s["selected"] = bool(checked_map[source["id"]])
        updated.append(s)

    return updated

@callback(
    Output("source-list", "children"),
    Input("store-sources", "data"),
    State("source-list",   "children"),
)
def render_source_list(sources, current_children):
    """
    Render sidebar dataset/source cards.

    Returns
    -------
    list[Component]
        Rendered source card components.
    """
    if not sources:
        return html.P(
            "No sources added yet.",
            className="text-muted",
            style={"fontSize": "0.8rem"},
        )

    if ctx.triggered_id == "store-sources" and current_children:
        triggered_keys = [
            (s["id"], s["label"], s["source_config"].get("file_path", "")
             or s["source_config"].get("upload_id", "")
             or s["source_config"].get("endpoint_url", ""))
            for s in sources
        ]
        if triggered_keys == _last_rendered_source_keys[0]:
            return no_update
        _last_rendered_source_keys[0] = triggered_keys

    return [build_source_item(s) for s in sources]


_last_rendered_source_keys = [[]]

@callback(
    Output("btn-run-evaluation", "disabled"),
    Output("btn-run-evaluation", "children"),
    Output("run-feedback",       "children"),
    Input("store-sources",    "data"),
    Input("metric-selection", "data"),
    Input("store-imported",   "data"),
)
def update_run_button(sources, selected_metrics, imported):
    """
    Update evaluation button enabled state and label

    Selected saved results count towards the comparison, so a single
    source measured against one archive is labelled as a comparison.
    """
    selected_sources = [s for s in (sources or []) if s.get("selected")]
    n_sources = len(selected_sources)
    n_metrics = len(selected_metrics or [])
    n_saved = len([
        e for e in (imported or {}).values() if e.get("selected")
    ])

    if n_sources == 0 and n_metrics == 0:
        return True, "Run Evaluation", ""
    if n_sources == 0:
        return True, "Run Evaluation", "Select at least one data source."
    if n_metrics == 0:
        return True, "Run Evaluation", "Select at least one metric."

    no_classes = [s for s in selected_sources if s.get("scope") == []]
    if no_classes:
        return (True, "Run Evaluation",
                f"Select at least one class for {no_classes[0]['label']}.")

    label = "Run Analysis" if n_sources + n_saved == 1 else "Run Comparison"
    return False, label, ""

@callback(
    Output("store-sources",  "data", allow_duplicate=True),
    Output("store-ontology", "data", allow_duplicate=True),
    Input({"type": "btn-expand-source", "index": ALL}, "n_clicks"),
    State("store-sources",  "data"),
    State("store-ontology", "data"),
    prevent_initial_call=True,
)
def toggle_expand_source(n_clicks_list, sources, ontology_store):
    """
    Toggle ontology tree expansion state for a dataset/source.

    Returns
    -------
    tuple
        (
            updated_sources,
            updated_ontology_store
        )
    """
    if not any(n for n in (n_clicks_list or []) if n):
        return no_update, no_update

    source_id = ctx.triggered_id["index"]
    sources   = list(sources or [])
    ontology  = dict(ontology_store or {})

    updated = []
    for s in sources:
        if s["id"] == source_id:
            s = dict(s)
            s["expanded"] = not s.get("expanded", False)

            if s["expanded"] and source_id not in ontology:
                # Write sentinel None first — triggers render_scope_trees
                # to show the spinner before the fetch starts.
                ontology[source_id] = None
        updated.append(s)

    return updated, ontology


@callback(
    Output("store-ontology", "data", allow_duplicate=True),
    Input("store-ontology",  "data"),
    State("store-sources",   "data"),
    prevent_initial_call=True,
)
def fetch_ontology(ontology_store, sources):
    """
    Lazily fetch ontology hierarchy data from the backend.
    """
    ontology = dict(ontology_store or {})
    sources  = sources or []

    to_fetch = [
        s for s in sources
        if s.get("expanded") and ontology.get(s["id"]) is None
    ]
    if not to_fetch:
        return no_update

    updated = False
    for s in to_fetch:
        sid = s["id"]
        try:
            from api_client import get_ontology, APIError
            result = get_ontology(s)
            ontology[sid] = result
        except APIError as exc:
            ontology[sid] = {"error": str(exc)}
        updated = True

    return ontology if updated else no_update

@callback(
    Output({"type": "scope-tree", "index": ALL}, "children"),
    Output({"type": "scope-tree", "index": ALL}, "style"),
    Input("store-ontology", "data"),
    State("store-sources",  "data"),
    prevent_initial_call=True,
)
def render_scope_trees(ontology_store, sources):
    """
    Render ontology/class scope selection trees.

    Returns
    -------
    tuple
        (
            tree_children,
            tree_styles
        )
    """
    from layout.sidebar import build_scope_tree

    sources      = sources or []
    ontology     = ontology_store or {}
    children_out = []
    styles_out   = []

    base_style = {
        "border":          "1px solid #dee2e6",
        "borderTop":       "none",
        "borderRadius":    "0 0 4px 4px",
        "padding":         "8px",
        "backgroundColor": "#f8f9fa",
        "maxHeight":       "260px",
        "overflowY":       "auto",
    }

    for s in sources:
        sid      = s["id"]
        expanded = s.get("expanded", False)
        scope    = s.get("scope")
        scope    = None if scope is None else set(scope)

        if not expanded:
            children_out.append(no_update)
            styles_out.append({"display": "none"})
            continue

        styles_out.append({**base_style, "display": "block"})

        tree_data = ontology.get(sid)
        if tree_data is None:
            children_out.append(
                html.Div([
                    dbc.Spinner(size="sm", color="primary",
                                spinner_style={"marginRight": "8px"}),
                    html.Span("Loading ontology…",
                              className="text-muted",
                              style={"fontSize": "0.8rem"}),
                ], style={"display": "flex", "alignItems": "center",
                          "padding": "8px 0"})
            )
        elif "error" in tree_data:
            children_out.append(
                html.P(f"Could not load ontology: {tree_data['error']}",
                       className="text-danger mb-0",
                       style={"fontSize": "0.8rem"})
            )
        else:
            children_out.append(
                build_scope_tree(tree_data.get("classes", []), sid, scope)
            )

    return children_out, styles_out

def _all_descendants(uri: str, classes: list) -> set:
    """
    Recursively collect all descendant class URIs.

    Parameters
    ----------
    uri : str
        Root class URI.
    classes : list
        Recursive ontology hierarchy tree.

    Returns
    -------
    set[str]
        All descendant class URIs.
    """
    result = set()
    for cls in classes:
        if cls["uri"] == uri:
            for child in cls.get("children", []):
                result.add(child["uri"])
                result |= _all_descendants(child["uri"], cls["children"])
        else:
            result |= _all_descendants(uri, cls.get("children", []))
    return result


def _flatten_uris(classes: list) -> set:
    """
    Flatten a recursive ontology hierarchy into a set of class URIs.

    Parameters
    ----------
    classes : list
        Recursive ontology hierarchy tree.

    Returns
    -------
    set[str]
        Set of all class URIs contained in the tree.
    """
    result = set()
    for cls in classes:
        result.add(cls["uri"])
        result |= _flatten_uris(cls.get("children", []))
    return result


@callback(
    Output("store-sources", "data", allow_duplicate=True),
    Output({"type": "scope-checkbox", "index": ALL}, "value"),
    Input({"type": "scope-checkbox", "index": ALL}, "value"),
    Input({"type": "btn-scope-all",  "index": ALL}, "n_clicks"),
    Input({"type": "btn-scope-none", "index": ALL}, "n_clicks"),
    State("store-sources",  "data"),
    State("store-ontology", "data"),
    prevent_initial_call=True,
)
def update_scope(checkbox_values, all_clicks, none_clicks, sources,
                 ontology_store):
    """
    Update ontology class scope selection for a dataset.

    Handles a ticked or unticked class, which cascades to its
    descendants, and the Select all and Unselect all buttons. The
    checkboxes are written back from the resulting scope, so ticks shown
    on screen always match what will be evaluated, including the
    descendants a cascade changed.

    Scope values in store-sources:
      - None      → every class, i.e. no filter (the default)
      - [uri, …]  → only the listed classes
      - []        → no class selected; the run is blocked

    Selecting every class stores None rather than the full list, because
    a scope keeps only typed resources: listing all classes would
    silently drop resources with no rdf:type.
    """
    no_change = (no_update, [no_update] * len(ctx.outputs_list[1]))

    triggered = ctx.triggered_id
    if not sources or not isinstance(triggered, dict):
        return no_change

    kind  = triggered["type"]
    value = ctx.triggered[0]["value"]

    if kind == "scope-checkbox":
        source_id, toggled_uri = triggered["index"].split("::", 1)
    else:
        if not value:
            return no_change
        source_id = triggered["index"]

    tree_classes = (ontology_store or {}).get(source_id, {}).get("classes", [])
    all_uris     = _flatten_uris(tree_classes)

    updated = []
    for s in sources:
        if s["id"] != source_id:
            updated.append(s)
            continue

        s = dict(s)
        if kind == "btn-scope-all":
            s["scope"] = None
        elif kind == "btn-scope-none":
            s["scope"] = []
        else:
            current  = s.get("scope")
            selected = all_uris if current is None else set(current) & all_uris
            affected = {toggled_uri} | _all_descendants(toggled_uri, tree_classes)
            selected = selected | affected if value else selected - affected
            s["scope"] = None if all_uris <= selected else sorted(selected)
        updated.append(s)

    scopes = {s["id"]: s.get("scope") for s in updated}
    checked = []
    for item in ctx.outputs_list[1]:
        sid, uri = item["id"]["index"].split("::", 1)
        scope = scopes.get(sid)
        checked.append(scope is None or uri in scope)

    return updated, checked
