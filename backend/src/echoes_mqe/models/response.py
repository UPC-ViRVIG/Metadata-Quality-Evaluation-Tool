"""
models/response.py
------------------
Pydantic models for outgoing API responses.

Each model corresponds to an internal domain object, and the from_domain
converters translate between the two. Keeping the two layers separate
means a change to an internal representation does not silently alter the
contract the frontend depends on.
"""

from __future__ import annotations

from pydantic import BaseModel
from typing import Optional, List

class MetricResultResponse(BaseModel):
    """
    API response model representing a single metric result.

    Attributes
    ----------
    metric_id : str
        Identifier of the metric.
    name : str
        Human-readable metric name.
    score : float | None
        Computed metric score.
    weight : float
        Weight used during score aggregation.
    status : str
        Metric execution status.
    details : dict | None
        Optional dictionary containing metric-specific display data.
        Includes capped sample lists for violation detail panels.
    exports_available : list[str] | None
        Export categories available for download via the export endpoint.
        None if the metric does not support export.
    """

    metric_id:          str
    name:               str
    score:              float | None
    weight:             float
    status:             str
    details:            dict | None
    exports_available:  Optional[List[str]] = None

    @staticmethod
    def from_domain(metric) -> "MetricResultResponse":
        """
        Convert a domain MetricResult into its API response model.

        Parameters
        ----------
        metric : MetricResult
            Domain object produced by a metric plugin.

        Returns
        -------
        MetricResultResponse
        """
        return MetricResultResponse(
            metric_id=metric.metric_id,
            name=metric.name,
            score=metric.score,
            weight=metric.weight,
            status=metric.status,
            details=metric.details,
            exports_available=metric.exports_available,
        )


class MetricConfigResponse(BaseModel):
    """
    API response for the metrics list.

    Attributes
    ----------
    metric_id : str
    name : str
    description : str
    dimension : str
    weight : float
    options : dict
        Options the metric accepts per dataset, by name, each with a
        label, a default and its choices. Empty for most metrics.
    """

    metric_id:   str
    name:        str
    description: str
    dimension:   str
    weight:      float
    options:     dict = {}

class PropertyInfoResponse(BaseModel):
    """
    A single property used by instances of a class.

    Attributes
    ----------
    uri : str
        Full property URI.
    label : str
        Human-readable local name.
    count : int
        Number of class instances that use this property at least once.
    """

    uri:   str
    label: str
    count: int


class ClassNodeResponse(BaseModel):
    """
    A node in the class hierarchy tree.

    Attributes
    ----------
    uri : str
    label : str
    instance_count : int
    aliases : list of str
        URIs of other classes holding exactly the same resources.
    properties : list of PropertyInfoResponse
    children : list of ClassNodeResponse
    """

    uri:            str
    label:          str
    instance_count: int
    aliases:        List[str] = []
    properties:     List[PropertyInfoResponse] = []
    children:       List["ClassNodeResponse"]  = []

    model_config = {"arbitrary_types_allowed": True}

    @classmethod
    def from_domain(cls, node) -> "ClassNodeResponse":
        """
        Recursively convert a domain ClassNode to its API response model.

        Parameters
        ----------
        node : ClassNode
            Domain object from the ontology extractor.

        Returns
        -------
        ClassNodeResponse
        """
        return cls(
            uri=node.uri,
            label=node.label,
            instance_count=node.instance_count,
            aliases=node.aliases,
            properties=[
                PropertyInfoResponse(uri=p.uri, label=p.label, count=p.count)
                for p in node.properties
            ],
            children=[cls.from_domain(child) for child in node.children],
        )

ClassNodeResponse.model_rebuild()

class OntologyResponse(BaseModel):
    """
    Response for POST /ontology.

    Attributes
    ----------
    dataset_id : str
    classes : list of ClassNodeResponse
    """

    dataset_id: str
    classes:    List[ClassNodeResponse]

class DatasetStatsResponse(BaseModel):
    """
    Basic graph statistics for a dataset.

    Attributes
    ----------
    triple_count : int
    entity_count : int
    class_count : int
    """

    triple_count: int
    entity_count: int
    class_count:  int


class DatasetEvaluationResponse(BaseModel):
    """
    API response model for dataset evaluation results.

    Attributes
    ----------
    dataset_id : str
    label : str | None
    overall_score : float | None
    metrics : list of MetricResultResponse
    stats : DatasetStatsResponse | None
    class_groups : list of list of str
        Classes holding exactly the same resources in the evaluated
        graph, one list per group with the representative first.
    """

    dataset_id:    str
    label:         Optional[str]
    overall_score: Optional[float]
    metrics:       List[MetricResultResponse]
    stats:         Optional[DatasetStatsResponse] = None
    class_groups:  List[List[str]] = []


class EvaluationResponse(BaseModel):
    """
    API response containing evaluation results for all datasets.

    Attributes
    ----------
    datasets : list of DatasetEvaluationResponse
    """

    datasets: List[DatasetEvaluationResponse]


class DimensionConfigResponse(BaseModel):
    """
    API response for a quality dimension entry.

    Attributes
    ----------
    name : str
    description : str
    tooltip : str
    """

    name:        str
    description: str
    tooltip:     str

class ResultImportResponse(BaseModel):
    """
    API response for POST /results/import.

    The datasets field reuses DatasetEvaluationResponse so an imported
    archive is shape-identical to an evaluation response and needs no
    separate rendering path in the frontend.

    Attributes
    ----------
    schema_version : int
    created_at : str | None
    tool_version : str | None
    dropped_metrics : list of str
        Metrics recorded in the archive but not renderable, named as
        dataset label / metric id (status).
    datasets : list of DatasetEvaluationResponse
    """

    schema_version:  int
    created_at:      Optional[str] = None
    tool_version:    Optional[str] = None
    dropped_metrics: List[str] = []
    datasets:        List[DatasetEvaluationResponse]


class FileUploadResponse(BaseModel):
    """
    API response for POST /sources/upload.

    Attributes
    ----------
    upload_id : str
        Identifier of the graph held in memory. Belongs in the
        upload_id of an upload source configuration.
    filename : str
        The file's name, after unsafe characters were replaced.
    format : str
        Serialisation guessed from the extension and used to parse it.
    size_bytes : int
        Size of the uploaded file.
    triple_count : int
        Number of triples parsed from it.
    """

    upload_id:    str
    filename:     str
    format:       str
    size_bytes:   int
    triple_count: int


class RunWarningResponse(BaseModel):
    """
    Something a metric asks the user to confirm before a run.

    Attributes
    ----------
    dataset_id : str
    label : str | None
        Display name of the dataset.
    metric_id : str
    metric_name : str | None
    message : str
        One-line summary, e.g. that a chosen profile does not match.
    lines : list[str]
        The facts behind it, such as how many resources a profile covers.
    action : str
        Label for changing the choice, e.g. "Choose another profile".
    """

    dataset_id:  str
    label:       str | None = None
    metric_id:   str
    metric_name: str | None = None
    message:     str
    lines:       list[str] = []
    action:      str


class RunCheckResponse(BaseModel):
    """
    Response of POST /evaluate/preflight.

    Attributes
    ----------
    warnings : list[RunWarningResponse]
        Empty when nothing needs confirming.
    """

    warnings: list[RunWarningResponse]


class ProfileTargetResponse(BaseModel):
    """
    What a shape applies to.

    Attributes
    ----------
    kind : str
        class (resources of a type), subjects_of (resources using a
        property), objects_of (resources a property points to), node
        (one named resource) or sparql (resources a SPARQL query
        selects).
    uri : str
    label : str
        Prefixed name such as ore:Proxy.
    """

    kind:  str
    uri:   str
    label: str


class ProfilePropertyResponse(BaseModel):
    """
    A requirement a shape checks.

    Attributes
    ----------
    path : str
        Prefixed property name, or several joined by "or" when any of
        them satisfies the requirement. Empty for a requirement on the
        resource itself, such as its type.
    requirement : str | None
        What the constraint asks for, in words, e.g. "at least 1" or
        "must be a crm:E21_Person".
    severity : str | None
    message : str | None
    """

    path:        str
    requirement: Optional[str] = None
    severity:    Optional[str] = None
    message:     Optional[str] = None


class ProfileShapeResponse(BaseModel):
    """
    One shape of a profile: its targets and its requirements.

    Attributes
    ----------
    targets : list of ProfileTargetResponse
    properties : list of ProfilePropertyResponse
    """

    targets:    List[ProfileTargetResponse]
    properties: List[ProfilePropertyResponse]


class ProfileResponse(BaseModel):
    """
    API response for one SHACL profile in GET /profiles.

    Attributes
    ----------
    id : str
    name : str
    is_fallback : bool
        True for the profile used when detection finds no vocabulary.
    uploaded : bool
        True for a profile a user added rather than a built-in one.
    filename : str | None
        Original file name of an added profile.
    uploaded_at : str | None
        When an added profile was stored.
    shapes : list of ProfileShapeResponse
    """

    id:          str
    name:        str
    is_fallback: bool
    uploaded:    bool = False
    filename:    Optional[str] = None
    uploaded_at: Optional[str] = None
    shapes:      List[ProfileShapeResponse]
