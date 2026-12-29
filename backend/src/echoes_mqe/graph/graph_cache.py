"""
graph/graph_cache.py
--------------------
Thread-safe, process-wide cache for parsed RDF graphs.

Graphs are keyed by a SHA-256 digest of the canonical source
configuration rather than by dataset id or label, so two differently
named sources that describe the same data share a single parsed graph.

The cache holds at most MAX_CACHED_TRIPLES triples in total (set with
the GRAPH_CACHE_MAX_TRIPLES environment variable), since a parsed graph
takes roughly 1 KB of memory per triple. When a new graph would exceed
the limit, the least recently used graphs are evicted; a graph larger
than the whole limit is returned but not cached. Eviction only drops the
cache's reference: an evaluation that is still using the graph keeps it
until it finishes.

Scope-filtered subgraphs are intentionally not cached — filtering is
cheap in-memory work, while the parsing and I/O it depends on is already
cached here at the full-graph level.

All access is guarded by a module-level lock, since the FastAPI server
may serve concurrent evaluation requests.
"""

import hashlib
import json
import logging
import os
import threading
from collections import OrderedDict
from rdflib import Graph

MAX_CACHED_TRIPLES = int(os.environ.get("GRAPH_CACHE_MAX_TRIPLES", "5000000"))

_logger = logging.getLogger(__name__)

# key -> (graph, triple count), least recently used first
_cache: OrderedDict[str, tuple[Graph, int]] = OrderedDict()
_lock = threading.Lock()


def _make_key(source_config: dict) -> str:
    """
    Return a stable SHA-256 hex digest for a source configuration.
    """
    canonical = json.dumps(source_config, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def get(source_config: dict) -> Graph | None:
    """
    Return the cached Graph for the source configuration, or None if not cached.
    """
    key = _make_key(source_config)
    with _lock:
        entry = _cache.get(key)
        if entry is None:
            return None
        _cache.move_to_end(key)
        return entry[0]


def store(source_config: dict, graph: Graph) -> None:
    """
    Store graph in the cache under the corresponding source_config.

    Evicts the least recently used graphs while the total exceeds
    MAX_CACHED_TRIPLES. A graph larger than the limit is not stored.
    """
    key = _make_key(source_config)
    size = len(graph)
    with _lock:
        if key in _cache:
            return
        if size > MAX_CACHED_TRIPLES:
            _logger.warning(
                "Graph of %d triples exceeds the cache limit of %d; not cached.",
                size, MAX_CACHED_TRIPLES,
            )
            return
        _cache[key] = (graph, size)
        while sum(n for _, n in _cache.values()) > MAX_CACHED_TRIPLES:
            _, (_, evicted) = _cache.popitem(last=False)
            _logger.info("Evicted a cached graph of %d triples.", evicted)


def get_or_load(source_config: dict, loader_fn) -> Graph:
    """
    Return the cached graph, or produces it and stores the 
    result.

    Parameters
    ----------
    source_config : dict
    loader_fn : callable
        Zero-argument callable that returns an rdflib.Graph.
        Called only on cache miss.
    """
    cached = get(source_config)
    if cached is not None:
        return cached

    graph = loader_fn()
    store(source_config, graph)
    return graph


def invalidate(source_config: dict) -> bool:
    """
    Remove source_config from the cache.

    Returns True if an entry was removed, False if nothing was cached.
    """
    key = _make_key(source_config)
    with _lock:
        if key in _cache:
            del _cache[key]
            return True
        return False


def clear() -> None:
    """Evict all cached graphs."""
    with _lock:
        _cache.clear()