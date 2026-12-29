"""Graph handling: caching, ontology extraction, and class-based scope filtering."""

from echoes_mqe.graph.graph_cache import get_or_load, invalidate, clear
from echoes_mqe.graph.ontology_extractor import extract, ClassNode, PropertyInfo
from echoes_mqe.graph.scope_filter import apply as apply_scope, stats as graph_stats
 
__all__ = [
    "get_or_load",
    "invalidate",
    "clear",
    "extract",
    "ClassNode",
    "PropertyInfo",
    "apply_scope",
    "graph_stats",
]