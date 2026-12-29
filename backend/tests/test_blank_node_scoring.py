"""
tests/test_blank_node_scoring.py
--------------------------------
Unit tests for how metrics treat blank nodes and checks with nothing to
measure.

In CIDOC CRM data a title, an identifier or an acquisition is usually a
nameless node of its own. Structural Completeness must still group such
a node under its class, and Multilingual Labeling must count its text
for the object it describes. Licensing must not score a check that has
nothing to measure.
"""

from rdflib import Graph

from echoes_mqe.metrics.plugins.licensing_rights import LicensingRightsMetric
from echoes_mqe.metrics.plugins.multilingual_labeling_coverage import (
    SCORING_VERSION as MLC_VERSION,
    MultilingualLabelingCoverageMetric,
)
from echoes_mqe.metrics.plugins.structural_completeness import compute_class_statistics
from echoes_mqe.metrics.shacl_shapes import record_constraints
from echoes_mqe.models.dataset_context import DatasetContext


OBJECT_WITH_TITLE_NODES = """
@prefix crm: <http://www.cidoc-crm.org/cidoc-crm/> .
@prefix ex:  <http://example.org/> .

ex:chair a crm:E22_Human-Made_Object ;
    crm:P1_is_identified_by [
        a crm:E33_E41_Linguistic_Appellation ;
        crm:P190_has_symbolic_content "Stoel"@nl, "Chair"@en
    ] .

# Shared by two resources: belongs to neither.
ex:a crm:P2_has_type _:shared .
ex:b crm:P2_has_type _:shared .
_:shared a crm:E55_Type ; crm:P190_has_symbolic_content "gedeeld"@nl .
"""

IDENTIFIER_SHAPES = """
@prefix sh:  <http://www.w3.org/ns/shacl#> .
@prefix crm: <http://www.cidoc-crm.org/cidoc-crm/> .
@prefix ex:  <http://example.org/> .

ex:IdentifierShape a sh:NodeShape ;
    sh:targetClass crm:E42_Identifier ;
    sh:property [ sh:path crm:P190_has_symbolic_content ; sh:minCount 1 ] .
"""

NAMELESS_IDENTIFIER = """
@prefix crm: <http://www.cidoc-crm.org/cidoc-crm/> .
@prefix ex:  <http://example.org/> .

ex:chair crm:P1_is_identified_by [
    a crm:E42_Identifier ; crm:P190_has_symbolic_content "RV-1"
] .
"""

NO_RIGHTS = """
@prefix crm: <http://www.cidoc-crm.org/cidoc-crm/> .
@prefix ex:  <http://example.org/> .

ex:chair a crm:E22_Human-Made_Object .
"""


def _graph(ttl: str) -> Graph:
    """Parse inline Turtle."""

    graph = Graph()
    graph.parse(data=ttl, format="turtle")
    return graph


def test_structural_completeness_groups_a_blank_node_under_its_class():
    """A nameless identifier is counted under E42, not under Unknown."""

    graph = _graph(NAMELESS_IDENTIFIER)
    records = record_constraints(_graph(IDENTIFIER_SHAPES), graph)
    stats = compute_class_statistics({r: 1.0 for r in records}, graph)

    assert set(stats) == {"http://www.cidoc-crm.org/cidoc-crm/E42_Identifier"}


def test_multilingual_counts_the_text_on_a_node_the_resource_owns():
    """The title node's two languages belong to the chair."""

    result = MultilingualLabelingCoverageMetric().evaluate(
        DatasetContext("d", "d", _graph(OBJECT_WITH_TITLE_NODES))
    )
    info = result.details["general_info"]

    assert info["tagged_literal_count"] == 2
    assert info["resource_language_distribution"]["2+"] == 1
    assert info["unattributed_literal_count"] == 1
    assert result.details["scoring_version"] == MLC_VERSION


def test_licensing_with_no_rights_scores_its_coverage_alone():
    """No statements: the two quality checks do not apply, so 0%."""

    result = LicensingRightsMetric().evaluate(
        DatasetContext("d", "d", _graph(NO_RIGHTS))
    )
    scores = result.details["scores"]

    assert scores["rights_coverage"] == 0.0
    assert scores["machine_readability"] is None
    assert scores["vocabulary_conformance"] is None
    assert result.score == 0.0
