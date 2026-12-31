"""
metrics/plugins/multilingual_labeling_coverage.py
-------------------------------------------------
Measures how well the dataset supports multiple languages.

The metric inspects every textual literal in the graph and asks two
separate questions of each resource: how much of its textual content
carries a language tag at all, and whether more than one language is
actually present. A resource can be thoroughly tagged and still monolingual, so
depth and breadth are scored independently and then combined.

Language tags are checked against BCP 47 and its registered subtags
(metrics/language_tags.py); text with an invalid tag, such as "english",
counts as untagged. For display the distribution is capped at
MAX_LANGUAGES columns, with the remaining languages collapsed into a
single "other" bucket.

Score
-----
Each resource scores

    coverage ratio * language breadth multiplier

where the coverage ratio is the proportion of its textual literals
carrying any language tag, and the multiplier is 0.0 for no tags, 0.5 for
exactly one language, and 1.0 for two or more. The metric score is the
mean across resources, so a resource must be both well tagged and
genuinely multilingual to score highly.

Textual literals are those with a language tag, no datatype, or a string
datatype (TEXTUAL_DATATYPES). Numbers, dates, coordinates and other typed
values can never carry a language, so they are not counted. An earlier
rule counted every literal as untagged text, which lowered the score of
any resource with such values. Results carry scoring_version so the two
can be told apart.

Resources are the named ones. Text on a blank node is counted for the
named resource that alone points to it, directly or through other such
nodes: in CIDOC CRM a title, an identifier or a description is a node
of its own, and version 2 missed all of that text. Text on a blank node
pointed to by several resources, or by none, is counted for no
resource; general_info reports how many such literals there are.
"""

from collections import defaultdict

from rdflib import Graph, URIRef, Literal, BNode
from rdflib.namespace import RDF, XSD

from echoes_mqe.metrics.language_tags import language_tag_problem
from echoes_mqe.metrics.metric_plugin import MetricPlugin
from echoes_mqe.models.dataset_context import DatasetContext
from echoes_mqe.models.metric_result import MetricResult
from echoes_mqe.metrics.metrics_exceptions import EmptyGraphError

# Maximum number of distinct language columns before collapsing into "other"
MAX_LANGUAGES = 10

# Version 2 counts textual literals only; version 1 counted every literal.
# Version 3 also counts the text on blank nodes a resource owns.
# Version 4 accepts only language tags made of registered subtags.
SCORING_VERSION = 4

# Datatypes of literals that hold text. Language-tagged literals have no
# datatype in RDFLib, so None covers them as well as plain literals.
TEXTUAL_DATATYPES = {
    None,
    XSD.string,
    XSD.normalizedString,
    XSD.token,
}

def _blank_node_owners(graph: Graph) -> dict:
    """
    Map each blank node to the named resource whose description it is part of.

    A blank node belongs to the resource that alone points to it, such as
    the title node of an object. Ownership follows a chain of such nodes,
    so a title's own nodes belong to the object too. A blank node pointed
    to by more than one subject, or by none, belongs to no resource: it
    is shared, like the record of the run that composed every twin, and
    its text would otherwise be counted once for each resource reaching it.

    Parameters
    ----------
    graph: rdf.Graph:
        RDF graph to be evaluated

    Returns
    -------
    dict
        Blank nodes mapped to the URIRef of their owning resource. Blank
        nodes with no owner are absent.
    """
    parents: dict[BNode, list] = defaultdict(list)
    for subject, predicate, obj in graph:
        if isinstance(obj, BNode) and predicate != RDF.type:
            parents[obj].append(subject)

    owners: dict[BNode, URIRef] = {}
    for node in parents:
        chain = []
        current = node
        # Climb single-parent links until a named resource is reached;
        # the visited chain also stops a cycle of blank nodes.
        while (isinstance(current, BNode) and current not in chain
               and current not in owners and len(parents.get(current, [])) == 1):
            chain.append(current)
            current = parents[current][0]
        owner = owners.get(current) if isinstance(current, BNode) else current
        if isinstance(owner, URIRef):
            for link in chain:
                owners[link] = owner
    return owners


def _collect_resource_data(graph: Graph) -> tuple[dict, int]:
    """
    Single pass over the graph collecting per-resource literal stats.

    Text on a blank node is counted for the named resource that owns it
    (see _blank_node_owners): in CIDOC CRM a title or a description is a
    node of its own, and its text belongs to the object it describes.
    Text on a blank node with no owner is not counted for any resource;
    the number of such literals is returned so it can be reported.

    Parameters
    ----------
    graph: rdf.Graph:
        RDF graph to be evaluated

    Returns
    -------
    tuple
        Structure:

            (
                resources,
                unattributed_count
            )

        resources is a dict keyed by subject URI string:
        {
            "types": set[str],
            "tagged_count": int
                Number of literals with any language tag
            "untagged_count": int
                Number of plain string literals (no lang tag)
            "lang_literal_counts": {lang: int}
                Number of literals of each language
        }
        unattributed_count is the number of textual literals on blank
        nodes that belong to no resource.
    """
    resources: dict[str, dict] = {}
    owners = _blank_node_owners(graph)
    unattributed = 0

    for subject, predicate, obj in graph:
        if isinstance(subject, BNode):
            if predicate == RDF.type:
                continue
            if not isinstance(obj, Literal) or obj.datatype not in TEXTUAL_DATATYPES:
                continue
            if subject not in owners:
                unattributed += 1
                continue
            subject = owners[subject]
        if not isinstance(subject, URIRef):
            continue
        if predicate == RDF.type:
            # Collect type information
            uri = str(subject)
            if uri not in resources:
                resources[uri] = {
                    "types": set(),
                    "tagged_count": 0,
                    "untagged_count": 0,
                    "lang_literal_counts": defaultdict(int),
                }
            if isinstance(obj, URIRef):
                resources[uri]["types"].add(str(obj))
            continue

        if not isinstance(obj, Literal):
            continue
        if obj.datatype not in TEXTUAL_DATATYPES:
            continue

        uri = str(subject)
        if uri not in resources:
            resources[uri] = {
                "types": set(),
                "tagged_count": 0,
                "untagged_count": 0,
                "lang_literal_counts": defaultdict(int),
            }

        lang = obj.language 
        if lang:
            if language_tag_problem(lang):
                resources[uri]["untagged_count"] += 1 
                continue
            resources[uri]["tagged_count"] += 1
            resources[uri]["lang_literal_counts"][lang.lower()] += 1
        else:
            resources[uri]["untagged_count"] += 1

    return resources, unattributed


def _compute_general_info(resources: dict) -> dict:
    """
    Computes dataset-level multilingual statistics.

    Parameters
    ----------
    resources : dict
        Resource statistics produced by _collect_resource_data().

    Returns
    -------
    dict:
        {
            resource_language_distribution: dict[str, int]
                How many resources have 0, 1, or 2+ distinct language tags.
            tagged/untagged literal counts: int
                Totals across all resources.
            dominant_language: str
                The language tag appearing in the most resources
            dominant_language_ratio: int
                Fraction of all resources have at least one literal in the
                dominant language
        }
    """
    dist = {"0": 0, "1": 0, "2+": 0}
    total_tagged = 0
    total_untagged = 0
    lang_resource_count: dict[str, int] = defaultdict(int)

    for data in resources.values():
        n_langs = len(data["lang_literal_counts"])
        if n_langs == 0:
            dist["0"] += 1
        elif n_langs == 1:
            dist["1"] += 1
        else:
            dist["2+"] += 1

        total_tagged += data["tagged_count"]
        total_untagged += data["untagged_count"]

        for lang in data["lang_literal_counts"]:
            lang_resource_count[lang] += 1

    n_resources = len(resources)

    if lang_resource_count:
        dominant = max(lang_resource_count, key=lambda l: lang_resource_count[l])
        dominant_ratio = round(
            lang_resource_count[dominant] / n_resources, 4
        ) if n_resources else 0.0
    else:
        dominant = None
        dominant_ratio = 0.0

    return {
        "resource_language_distribution": dist,
        "tagged_literal_count":   total_tagged,
        "untagged_literal_count": total_untagged,
        "dominant_language":      dominant,
        "dominant_language_ratio": dominant_ratio,
    }


def _compute_language_distribution(resources: dict) -> list[dict]:
    """
    Per-language stats sorted descending by resource count.

    Parameters
    ----------
    resources : dict
        Resource statistics produced by _collect_resource_data().

    Returns
    -------
    Each entry: {language, resource_count, literal_count}
    """
    lang_resource_count: dict[str, int] = defaultdict(int)
    lang_literal_count: dict[str, int] = defaultdict(int)

    for data in resources.values():
        for lang, count in data["lang_literal_counts"].items():
            lang_resource_count[lang] += 1
            lang_literal_count[lang] += count

    return sorted(
        [
            {
                "language":       lang,
                "resource_count": lang_resource_count[lang],
                "literal_count":  lang_literal_count[lang],
            }
            for lang in lang_resource_count
        ],
        key=lambda x: x["resource_count"],
        reverse=True,
    )


def _select_top_languages(
    language_distribution: list[dict],
    max_languages: int,
) -> tuple[list[str], bool]:
    """
    Returns the top-N language tags and whether an "other" column
    is needed.
    """
    all_langs = [e["language"] for e in language_distribution]
    if len(all_langs) <= max_languages:
        return all_langs, False
    return all_langs[:max_languages], True


def _compute_class_heatmap(
    resources: dict,
    top_languages: list[str],
    has_other: bool,
) -> list[dict]:
    """
    Builds the class-level heatmap data.
    """
    top_lang_set = set(top_languages)

    class_data: dict[str, dict] = defaultdict(lambda: {
        "instances": set(),
        "lang_resource_sets": defaultdict(set),   
        "other_resource_set": set(),
        "lang_densities": defaultdict(list),      
        "other_densities": [],
    })

    for uri, data in resources.items():
        total_literals = data["tagged_count"] + data["untagged_count"]

        for class_uri in (data["types"] or {"Unknown"}):
            cd = class_data[class_uri]
            cd["instances"].add(uri)

            for lang, count in data["lang_literal_counts"].items():
                ratio = round(count / total_literals, 4) if total_literals else 0.0

                if lang in top_lang_set:
                    cd["lang_resource_sets"][lang].add(uri)
                    cd["lang_densities"][lang].append(ratio)
                else:
                    cd["other_resource_set"].add(uri)
            
            if has_other:
                other_count = sum(
                    count for lang, count in data["lang_literal_counts"].items()
                    if lang not in top_lang_set
                )
                other_ratio = round(
                    other_count / total_literals, 4
                ) if total_literals else 0.0
                cd["other_densities"].append(other_ratio)

    result = []

    for class_uri, cd in class_data.items():
        n = len(cd["instances"])
        if n == 0:
            continue

        coverage = {}
        density_data = {}

        for lang in top_languages:
            resource_set = cd["lang_resource_sets"].get(lang, set())
            coverage[lang] = round(len(resource_set) / n, 4)
            density_data[lang] = cd["lang_densities"].get(lang, [])

        if has_other:
            coverage["other"] = round(len(cd["other_resource_set"]) / n, 4)
            density_data["other"] = cd["other_densities"]

        label = class_uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1]

        result.append({
            "class_uri":   class_uri,
            "class_label": label,
            "total":       n,
            "coverage":    coverage,
            "density_data": density_data,
        })

    # Sort by instance count descending
    result.sort(key=lambda x: x["total"], reverse=True)
    return result


def _compute_score(resources: dict) -> float:
    """
    Overall multilingual coverage score.

    For each resource, score is the product of two factors:

    Coverage ratio — the proportion of its literals that carry any
    language tag (tagged_count / total_literals). This measures depth:
    how much of the resource's content is actually tagged.

    Language breadth multiplier — 0.0 for no language tags, 0.5 for
    exactly one language, 1.0 for two or more languages. This measures
    breadth: whether the resource is genuinely multilingual.

    The overall score is the mean of per-resource scores. A resource
    must have both substantial literal coverage and multiple languages
    to score well.
    """
    if not resources:
        return 0.0

    total = len(resources)
    score_sum = 0.0

    for data in resources.values():
        total_literals = data["tagged_count"] + data["untagged_count"]
        if total_literals == 0:
            continue

        coverage_ratio = data["tagged_count"] / total_literals
        n_langs = len(data["lang_literal_counts"])

        if n_langs >= 2:
            multiplier = 1.0
        elif n_langs == 1:
            multiplier = 0.5
        else:
            multiplier = 0.0

        score_sum += coverage_ratio * multiplier

    return round(score_sum / total, 4)


class MultilingualLabelingCoverageMetric(MetricPlugin):
    """
    Scores the presence and distribution of language-tagged literals,
    rewarding resources that are both well tagged and multilingual.
    """

    id          = "multilingual_labeling_coverage"

    def evaluate(self, context: DatasetContext) -> MetricResult:
        """
        Evaluates multilingual literal coverage across the dataset.

        Parameters
        ----------
        context : DatasetContext

        Returns
        -------
        MetricResult
            Score: proportion of resources with multilingual content,
            with partial credit for monolingual-tagged resources.
        """
        graph = context.graph

        if len(graph) == 0:
            raise EmptyGraphError(
                f"Dataset '{context.dataset_id}' contains an empty graph."
            )

        resources, unattributed = _collect_resource_data(graph)

        if not resources:
            return self.error_result(
                f"No named resources found in dataset '{context.dataset_id}'."
            )

        general_info = _compute_general_info(resources)
        general_info["unattributed_literal_count"] = unattributed
        language_distribution = _compute_language_distribution(resources)
        top_languages, has_other = _select_top_languages(
            language_distribution, MAX_LANGUAGES
        )
        class_heatmap = _compute_class_heatmap(
            resources, top_languages, has_other
        )

        score = _compute_score(resources)

        details = {
            "scoring_version":      SCORING_VERSION,
            "total_resources":      len(resources),
            "general_info":         general_info,
            "language_distribution": language_distribution,
            "heatmap": {
                "languages": top_languages + (["other"] if has_other else []),
                "classes":   class_heatmap,
            },
        }

        return MetricResult(
            metric_id=self.id,
            name=self.name,
            score=score,
            weight=self.weight,
            status="computed",
            details=details,
        )