"""
tests/test_connectivity_check.py
--------------------------------
Unit tests for the check Connectivity makes before a run.

Connectivity requests every http(s) URI in the graph, so the user is
asked to confirm a run that could take long. The check sends no
request: it counts the URIs per host and warns only when the slowest
case reaches SLOW_RUN_WARNING_SECONDS.
"""

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDFS

from echoes_mqe.metrics.plugins import connectivity
from echoes_mqe.metrics.plugins.connectivity import ConnectivityMetric, _estimate_check
from echoes_mqe.models.dataset_context import DatasetContext


def _graph(uris: list[str]) -> Graph:
    """Build a graph with one rdfs:label triple per subject URI."""

    graph = Graph()
    for uri in uris:
        graph.add((URIRef(uri), RDFS.label, Literal("x")))
    return graph


def _check(graph: Graph) -> list[dict]:
    """Run the metric's check on a graph."""

    return ConnectivityMetric().check_before_run(DatasetContext("d", "d", graph))


def test_small_dataset_is_quiet():
    """A handful of URIs is checked quickly: nothing to confirm."""

    assert _check(_graph([f"http://example.org/r{i}" for i in range(5)])) == []


def test_many_uris_on_one_host_warn():
    """Requests to one host are limited, so many of them warn."""

    graph = _graph([f"http://example.org/r{i}" for i in range(200)])

    [warning] = _check(graph)

    assert "Connectivity" in warning["message"]
    assert warning["action"]
    assert any("example.org (200)" in line for line in warning["lines"])


def test_same_count_spread_over_hosts_is_quiet():
    """The per-host limit sets the time, so spread URIs are quicker."""

    graph = _graph([f"http://host{i}.org/r" for i in range(200)])

    assert _check(graph) == []


def test_uris_without_a_request_are_not_counted():
    """Invalid and non-http URIs are scored without any request."""

    estimate = _estimate_check({"urn:isbn:123", "mailto:a@b.org",
                                "http://example.org/a", "https://Example.org/b"})

    assert estimate["request_count"] == 2
    assert estimate["host_counts"] == {"example.org": 2}


def test_threshold_is_the_worst_case(monkeypatch):
    """The warning follows SLOW_RUN_WARNING_SECONDS exactly."""

    graph = _graph([f"http://example.org/r{i}" for i in range(5)])
    worst = _estimate_check({str(s) for s in graph.subjects()} | {str(RDFS.label)})

    monkeypatch.setattr(connectivity, "SLOW_RUN_WARNING_SECONDS", worst["worst_seconds"])
    assert len(_check(graph)) == 1

    monkeypatch.setattr(connectivity, "SLOW_RUN_WARNING_SECONDS", worst["worst_seconds"] + 1)
    assert _check(graph) == []
