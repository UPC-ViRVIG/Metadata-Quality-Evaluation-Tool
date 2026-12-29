"""
tests/test_graph_cache.py
-------------------------
Unit tests for the graph cache's size limit and the interning store.

Covers eviction of the least recently used graph when the triple limit
is exceeded, that reading a graph counts as using it, that a graph
larger than the whole limit is returned but never cached, that uploads
and other sources have separate budgets that never evict from each
other, and that a
graph loaded through the interning store has the same contents as one
loaded the ordinary way, with one object per distinct term.
"""

from pathlib import Path

import pytest
from rdflib import BNode, Graph, URIRef

import echoes_mqe.graph.graph_cache as graph_cache
from echoes_mqe.graph.interning_store import InterningMemory


TEST_RESOURCES = Path(__file__).parent / "resources"


def _graph(n: int) -> Graph:
    """Return a graph of n distinct triples."""
    g = Graph()
    for i in range(n):
        g.add((URIRef(f"http://ex.org/s{i}"), URIRef("http://ex.org/p"), URIRef(f"http://ex.org/o{i}")))
    return g


def _config(name: str) -> dict:
    """Return a distinct source configuration."""
    return {"type": "rdf_file", "file_path": name}


@pytest.fixture(autouse=True)
def small_cache(monkeypatch):
    """Run every test against an empty cache: 10 triples each for sources and uploads."""
    monkeypatch.setattr(graph_cache, "MAX_CACHED_TRIPLES", 20)
    monkeypatch.setattr(graph_cache, "MAX_UPLOAD_TRIPLES", 10)
    graph_cache.clear()
    yield
    graph_cache.clear()


# ------------------------------------------------------------------
# SIZE LIMIT
# ------------------------------------------------------------------

def test_graphs_within_limit_stay_cached():
    """Graphs that fit together under the limit are all kept."""
    graph_cache.store(_config("a"), _graph(4))
    graph_cache.store(_config("b"), _graph(6))

    assert graph_cache.get(_config("a")) is not None
    assert graph_cache.get(_config("b")) is not None


def test_least_recently_used_graph_is_evicted():
    """Going over the limit evicts the graph used longest ago."""
    graph_cache.store(_config("a"), _graph(4))
    graph_cache.store(_config("b"), _graph(4))
    graph_cache.store(_config("c"), _graph(4))

    assert graph_cache.get(_config("a")) is None
    assert graph_cache.get(_config("b")) is not None
    assert graph_cache.get(_config("c")) is not None


def test_reading_a_graph_protects_it_from_eviction():
    """A graph read after it was stored counts as recently used."""
    graph_cache.store(_config("a"), _graph(4))
    graph_cache.store(_config("b"), _graph(4))
    graph_cache.get(_config("a"))
    graph_cache.store(_config("c"), _graph(4))

    assert graph_cache.get(_config("a")) is not None
    assert graph_cache.get(_config("b")) is None


def test_graph_larger_than_limit_is_returned_but_not_cached():
    """get_or_load still returns an oversized graph, without caching it."""
    graph_cache.store(_config("a"), _graph(4))
    big = graph_cache.get_or_load(_config("big"), lambda: _graph(11))

    assert len(big) == 11
    assert graph_cache.get(_config("big")) is None
    assert graph_cache.get(_config("a")) is not None


# ------------------------------------------------------------------
# SEPARATE UPLOAD BUDGET
# ------------------------------------------------------------------

def test_uploads_never_evict_a_source_graph():
    """Filling the upload budget evicts the oldest upload, not a source."""
    graph_cache.store(_config("source"), _graph(8))
    graph_cache.store(_config("up1"), _graph(8), upload=True)
    graph_cache.store(_config("up2"), _graph(8), upload=True)

    assert graph_cache.get(_config("source")) is not None
    assert graph_cache.get(_config("up1")) is None
    assert graph_cache.get(_config("up2")) is not None


def test_sources_never_evict_an_upload():
    """The cache holds the only copy of an upload; loading sources keeps it."""
    graph_cache.store(_config("up"), _graph(8), upload=True)
    graph_cache.store(_config("a"), _graph(8))
    graph_cache.store(_config("b"), _graph(8))

    assert graph_cache.get(_config("up")) is not None
    assert graph_cache.get(_config("a")) is None
    assert graph_cache.get(_config("b")) is not None


def test_budgets_split_the_total(monkeypatch):
    """Sources get what uploads leave; an upload budget over the total is capped."""
    assert graph_cache.budget(upload=True) == 10
    assert graph_cache.budget() == 10

    monkeypatch.setattr(graph_cache, "MAX_UPLOAD_TRIPLES", 50)
    assert graph_cache.budget(upload=True) == 20
    assert graph_cache.budget() == 0


# ------------------------------------------------------------------
# INTERNING STORE
# ------------------------------------------------------------------

def test_interning_store_keeps_contents_and_shares_terms():
    """Same triples as an ordinary graph, one object per distinct term."""
    path = TEST_RESOURCES / "sample.ttl"
    plain = Graph()
    plain.parse(path)
    interned = Graph(store=InterningMemory())
    interned.parse(path)

    # Blank nodes get new random ids on every parse, so compare them
    # as anonymous.
    def normalized(g):
        return sorted(
            tuple("_:b" if isinstance(t, BNode) else t for t in triple)
            for triple in g
        )

    assert len(interned) == len(plain)
    assert normalized(interned) == normalized(plain)

    objects = {id(t) for triple in interned for t in triple}
    distinct = {t for triple in interned for t in triple}
    assert len(objects) == len(distinct)
