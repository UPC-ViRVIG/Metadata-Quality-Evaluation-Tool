"""
graph/graph_cache.py
--------------------
Thread-safe, process-wide cache for parsed RDF graphs.

Graphs are keyed by a SHA-256 digest of the canonical source
configuration rather than by dataset id or label, so two differently
named sources that describe the same data share a single parsed graph.

The cache holds at most MAX_CACHED_TRIPLES triples in total (set with
the GRAPH_CACHE_MAX_TRIPLES environment variable), since a parsed graph
takes roughly 1 KB of memory per triple. The total is split into two
budgets that never evict from each other: MAX_UPLOAD_TRIPLES for
uploaded files (UPLOAD_CACHE_MAX_TRIPLES, default half of the total),
and the rest for file and SPARQL sources. Uploads need their own budget
because the cache holds the only copy of an uploaded file: without it,
loading a large source could push out a graph another user uploaded.
When a new graph would exceed its budget, the least recently used graphs
of that budget are evicted; a graph larger than its whole budget is
returned but not cached. Eviction only drops the cache's reference: an
evaluation that is still using the graph keeps it until it finishes.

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
MAX_UPLOAD_TRIPLES = int(
    os.environ.get("UPLOAD_CACHE_MAX_TRIPLES", str(MAX_CACHED_TRIPLES // 2))
)

_logger = logging.getLogger(__name__)

# key -> (graph, triple count, is an upload), least recently used first
_cache: OrderedDict[str, tuple[Graph, int, bool]] = OrderedDict()
_lock = threading.Lock()


def _make_key(source_config: dict) -> str:
    """
    Return a stable SHA-256 hex digest for a source configuration.
    """
    canonical = json.dumps(source_config, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def budget(upload: bool = False) -> int:
    """
    Return how many triples the uploads, or the other sources, may hold.

    The upload budget is capped at the total, and the sources receive
    whatever the uploads leave. Read on every call, so a changed limit
    takes effect at once.

    Parameters
    ----------
    upload : bool, default=False
        True for the upload budget, False for file and SPARQL sources.

    Returns
    -------
    int
        The budget in triples.
    """
    uploads = max(0, min(MAX_UPLOAD_TRIPLES, MAX_CACHED_TRIPLES))
    return uploads if upload else max(0, MAX_CACHED_TRIPLES - uploads)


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


def store(source_config: dict, graph: Graph, upload: bool = False) -> None:
    """
    Store graph in the cache under the corresponding source_config.

    Evicts the least recently used graphs of the same budget while that
    budget is exceeded, so an upload never evicts a source's graph and a
    source never evicts an upload. A graph larger than its budget is not
    stored. Pass upload=True for an uploaded file's graph.
    """
    key = _make_key(source_config)
    size = len(graph)
    limit = budget(upload)
    kind = "upload" if upload else "source"
    with _lock:
        if key in _cache:
            return
        if size > limit:
            _logger.warning(
                "Graph of %d triples exceeds the %s cache limit of %d; not cached.",
                size, kind, limit,
            )
            return
        _cache[key] = (graph, size, upload)
        while sum(n for _, n, u in _cache.values() if u == upload) > limit:
            oldest = next(k for k, (_, _, u) in _cache.items() if u == upload)
            _, evicted, _ = _cache.pop(oldest)
            _logger.info("Evicted a cached %s graph of %d triples.", kind, evicted)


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