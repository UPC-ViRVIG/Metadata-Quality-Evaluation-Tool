"""
datasource/sources/rdf_file.py
------------------------------
DataSource strategy for local RDF files.

Parses a file from disk into an rdflib.Graph, inferring the
serialisation format from the file extension when none is given.
Results are stored in the shared graph cache, so repeated evaluations of
the same file pay the parsing cost only once.

RDFLib's own logger is silenced during parsing so that malformed input
surfaces as a DataSourceLoadError rather than as unstructured warnings
on the server console.
"""

import re
from difflib import get_close_matches
from functools import lru_cache
from rdflib import Graph, Literal, URIRef, RDF, RDFS, OWL
import logging
from pathlib import Path

from datasource.datasource_interface import DataSource
from datasource.datasource_exceptions import (
    InvalidDataSourceConfiguration,
    DataSourceLoadError
)
import graph.graph_cache as _cache

_log = logging.getLogger(__name__)



_SHAPES = Path(__file__).resolve().parents[2] / "metrics" / "shapes"

_VOCABS = {
    "http://www.europeana.eu/schemas/edm/": (_SHAPES / "edm.owl", "xml"),
    "http://www.cidoc-crm.org/cidoc-crm/":  (_SHAPES / "CIDOC_CRM_v7.1.1.rdf", "xml"),
}

# namespace -> pattern matching its near-miss spellings
_NEAR_MISS = {
    "http://www.cidoc-crm.org/cidoc-crm/": re.compile(
        r"^https?://(?:www\.)?cidoc-crm\.org(?:/cidoc-crm)?[/#]?", re.I
    ),
}

_XSD_NS = "http://www.w3.org/2001/XMLSchema#"
_XSD_BUILTIN = {
    "string", "normalizedString", "token", "language", "Name", "NCName",
    "NMTOKEN", "NMTOKENS", "ID", "IDREF", "IDREFS", "ENTITY", "ENTITIES",
    "boolean", "decimal", "integer", "nonPositiveInteger", "negativeInteger",
    "long", "int", "short", "byte", "nonNegativeInteger", "unsignedLong",
    "unsignedInt", "unsignedShort", "unsignedByte", "positiveInteger",
    "float", "double", "duration", "dayTimeDuration", "yearMonthDuration",
    "dateTime", "dateTimeStamp", "time", "date", "gYearMonth", "gYear",
    "gMonthDay", "gDay", "gMonth", "hexBinary", "base64Binary", "anyURI",
    "QName", "NOTATION", "anySimpleType", "anyType", "anyAtomicType",
}


@lru_cache(maxsize=1)
def _load_defined_terms() -> dict:
    """Load the terms defined by each configured vocabulary, once."""
    defined = {}
    for ns, (path, fmt) in _VOCABS.items():
        onto = Graph().parse(path, format=fmt)
        terms = set()
        for t in (OWL.Class, RDFS.Class, OWL.ObjectProperty,
                  OWL.DatatypeProperty, OWL.AnnotationProperty, RDF.Property):
            terms |= {str(s) for s in onto.subjects(RDF.type, t)
                      if str(s).startswith(ns)}
        defined[ns] = terms
    return defined


def _check_terms(graph: Graph) -> dict:
    """Report vocabulary terms and XSD datatypes that look mistyped."""
    defined = _load_defined_terms()
    used = {str(p) for p in graph.predicates()}
    used |= {str(o) for o in graph.objects(None, RDF.type)
             if isinstance(o, URIRef)}

    findings = {"undefined": [], "wrong_namespace": [], "xsd_datatype": []}

    for term in sorted(used):
        known = False
        for ns in _VOCABS:
            if term.startswith(ns):
                known = True
                if term not in defined[ns]:
                    findings["undefined"].append(term)
        if known:
            continue
        for ns, pattern in _NEAR_MISS.items():
            if pattern.match(term):
                name = pattern.sub("", term, count=1)
                local = {d[len(ns):]: d for d in defined[ns]}
                lower = {k.lower(): k for k in local}
                if name in local:
                    suggestion = local[name]
                elif name.lower() in lower:
                    suggestion = local[lower[name.lower()]]
                else:
                    hint = get_close_matches(name, local, n=1, cutoff=0.8)
                    suggestion = local[hint[0]] if hint else None
                findings["wrong_namespace"].append((term, suggestion))

    for o in set(graph.objects()):
        if isinstance(o, Literal) and o.datatype:
            dt = str(o.datatype)
            if dt.startswith(_XSD_NS) and dt[len(_XSD_NS):] not in _XSD_BUILTIN:
                findings["xsd_datatype"].append(dt)

    return findings


class RDFFileSource(DataSource):
    """
    DataSource strategy that loads RDF data from a local file.
    """

    def __init__(self, file_path: str, rdf_format: str = None):
        """
        Parameters
        ----------
        file_path : str
            Path to the local RDF file.
        rdf_format : str | None
            RDF serialisation format (e.g. 'turtle', 'xml', 'n3').
            If None, rdflib will attempt auto-detection.

        Raises
        ------
        InvalidDataSourceConfiguration
            If file_path is missing.
        """
        if not file_path:
            raise InvalidDataSourceConfiguration("File path is missing.")

        self.file_path = file_path
        self.rdf_format = rdf_format
        self._source_config = {
            "type": "rdf_file",
            "file_path": file_path,
            "format": rdf_format,
        }

    def load(self) -> Graph:
        """
        Returns the parsed RDF graph, loading from disk on first call
        and from cache on subsequent calls.

        Returns
        -------
        rdflib.Graph

        Raises
        ------
        DataSourceLoadError
            If the file cannot be found or parsed.
        """
        cached = _cache.get(self._source_config)
        if cached is not None:
            return cached

        try:
            graph = Graph()
            rdflib_logger = logging.getLogger("rdflib")
            previous_level = rdflib_logger.level
            rdflib_logger.setLevel(logging.CRITICAL)
            try:
                graph.parse(self.file_path, format=self.rdf_format)
            finally:
                rdflib_logger.setLevel(previous_level)
        except FileNotFoundError:
            raise DataSourceLoadError(
                f"RDF file not found: {self.file_path}"
            )
        except Exception as e:
            raise DataSourceLoadError(
                f"Failed to parse RDF file '{self.file_path}': {e}"
            ) from e
        findings = _check_terms(graph)
        graph.term_findings = findings
        for term in findings["undefined"]:
            _log.warning("Term not defined in loaded vocabulary: %s", term)
        for term, suggestion in findings["wrong_namespace"]:
            _log.warning("Term in wrong namespace: %s (should be: %s)", term, suggestion)
        for dt in findings["xsd_datatype"]:
            _log.warning("Datatype in XSD namespace is not a built-in type: %s", dt)


        _cache.store(self._source_config, graph)
        return graph