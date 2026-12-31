"""
tests/test_language_tags.py
---------------------------
Unit tests for the language tag checks and the two metrics using them.

Tags are checked against the registered subtags, not only their shape.
Text in an unexpected alphabet is reported as a warning, so these tests
also pin that it never changes a score.
"""

import pytest
from fastapi.testclient import TestClient
from rdflib import Graph, Literal, URIRef

from echoes_mqe import main
from echoes_mqe.export import export_cache
from echoes_mqe.metrics.language_tags import (
    has_script_mismatch,
    language_tag_problem,
)
from echoes_mqe.metrics.plugins.foundational_format_consistency import (
    METRIC_ID,
    FoundationalFormatConsistencyMetric,
)
from echoes_mqe.metrics.plugins.multilingual_labeling_coverage import (
    MultilingualLabelingCoverageMetric,
)
from echoes_mqe.models.dataset_context import DatasetContext


TITLE = URIRef("http://purl.org/dc/elements/1.1/title")


def _context(*literals: Literal) -> DatasetContext:
    """Build a dataset holding one resource with the given titles."""

    graph = Graph()
    for literal in literals:
        graph.add((URIRef("http://example.org/r"), TITLE, literal))
    return DatasetContext("lang", "lang", graph)


@pytest.mark.parametrize("tag", [
    "en", "EN", "fr-BE", "zh-Hant-TW", "sr-Cyrl", "grc", "und", "de-1996",
    "es-419", "zh-yue", "qaa", "en-x-museum", "x-local", "i-klingon",
    "en-u-ca-gregory",
])
def test_valid_tags(tag):
    """Registered, private-use and grandfathered tags are accepted."""

    assert language_tag_problem(tag) is None


@pytest.mark.parametrize("tag, reason", [
    ("english", "Unknown language 'english'"),
    ("ENG", "Unknown language 'eng'"),
    ("en-UK", "Unknown region 'uk'"),
    ("en-Abcd", "Unknown script 'abcd'"),
    ("en-abcde", "Unknown variant 'abcde'"),
    ("en_US", "Not well-formed"),
    ("x", "Not well-formed"),
    ("", "Not well-formed"),
])
def test_invalid_tags(tag, reason):
    """Tags that only look valid are refused, with the reason."""

    assert language_tag_problem(tag) == reason


@pytest.mark.parametrize("tag, text, expected", [
    ("en", "浮世絵", True),
    ("ru", "Deutschland", True),
    ("ja", "浮世絵", False),
    ("ja-Latn", "Ukiyo-e", False),
    ("ru", "XVIII век", False),
    ("ru", "XVIII", False),
    ("en", "Musée d'Orsay", False),
    ("en", "A print titled 浮世絵", False),
    ("zh", "Beijing", False),
    ("en", "1889", False),
])
def test_script_mismatch(tag, text, expected):
    """Only text mostly in another alphabet is reported."""

    assert has_script_mismatch(tag, text) is expected


def test_script_mismatch_is_a_warning_only():
    """A mismatch is listed and exported but leaves the score alone."""

    result = FoundationalFormatConsistencyMetric().evaluate(
        _context(Literal("浮世絵", lang="en"), Literal("Chair", lang="en"))
    )
    details = result.details["language_tag_format"]

    assert details["script_mismatch"]["count"] == 1
    assert details["invalid_count"] == 0
    assert result.details["scores"]["language_tag_format"] == 1.0
    assert export_cache.get("lang", METRIC_ID, "language_tag_format") == []
    assert len(export_cache.get("lang", METRIC_ID, "script_mismatch")) == 1


def test_both_metrics_refuse_the_same_tag():
    """An unregistered tag is a violation and counts as untagged text."""

    context = _context(Literal("Chair", lang="eng"), Literal("Chaise", lang="fr"))

    details = FoundationalFormatConsistencyMetric().evaluate(
        context).details["language_tag_format"]
    assert details["invalid_tags"] == [
        {"tag": "eng", "count": 1, "reason": "Unknown language 'eng'"}
    ]

    info = MultilingualLabelingCoverageMetric().evaluate(
        context).details["general_info"]
    assert info["tagged_literal_count"] == 1
    assert info["untagged_literal_count"] == 1


def test_csv_download_opens_in_excel():
    """The download starts with the mark Excel needs to read UTF-8."""

    FoundationalFormatConsistencyMetric().evaluate(
        _context(Literal("浮世絵", lang="en"))
    )
    response = TestClient(main.app).get(f"/export/lang/{METRIC_ID}/script_mismatch")

    assert response.content.startswith(b"\xef\xbb\xbf")
    assert "浮世絵" in response.content.decode("utf-8-sig")
