import requests
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF, RDFS, DCTERMS

CRM = Namespace("http://cidoc-crm.org")
NG = Namespace("https://data.ng.ac.uk/")

es_url = "https://data.ng.ac.uk/es/public/_search"
payload = {
    "query": {
        "bool": {
            "must": [
                {"match": {"@datatype.base": "object"}},
                {"multi_match": {"query": "Canaletto", "fields": ["*"]}}
            ]
        }
    },
    "size": 100
}

hits = requests.post(es_url, json=payload).json().get("hits", {}).get("hits", [])

g = Graph()
g.bind("crm", CRM)
g.bind("ng", NG)
g.bind("dcterms", DCTERMS)

for hit in hits:
    pid = hit["_id"]
    src = hit["_source"]
    obj_uri = NG[pid]

    # Type as CIDOC-CRM Man-Made Object
    g.add((obj_uri, RDF.type, CRM.E22_Human_Made_Object))

    # Add title if available in summary or @admin
    title = src.get("summary", {}).get("title") or src.get("@admin", {}).get("label")
    if title:
        g.add((obj_uri, RDFS.label, Literal(title)))
        g.add((obj_uri, DCTERMS.title, Literal(title)))

    # Add related entities from @graph.edges (artists, subjects, etc.)
    edges = src.get("@graph", {}).get("edges", [])
    for edge in edges:
        edge_uid = edge.get("uid")
        edge_title = edge.get("summary", {}).get("title")
        if edge_uid:
            related_uri = NG[edge_uid]
            g.add((obj_uri, CRM.P67_refers_to, related_uri))
            if edge_title:
                g.add((related_uri, RDFS.label, Literal(edge_title)))

print(f"Total triples generated: {len(g)}")
g.serialize(destination="canaletto.ttl", format="turtle")


