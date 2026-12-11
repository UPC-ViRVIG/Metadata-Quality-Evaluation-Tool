import logging
import re
from collections import defaultdict
from difflib import get_close_matches
from pathlib import Path
from rdflib import Graph, RDF, OWL, RDFS, URIRef, Literal

logging.getLogger("rdflib").setLevel(logging.CRITICAL)

FOLDER = Path(r"C:\Users\victo\PycharmProjects\DataToTest")

# namespace -> (vocabulary file, rdflib format). Add more vocabularies here.
VOCABS = {
    "http://www.europeana.eu/schemas/edm/":  (r"C:\Users\victo\PycharmProjects\DataToTest\Important files\edm.owl", "xml"),
    "http://www.cidoc-crm.org/cidoc-crm/":   (r"C:\Users\victo\PycharmProjects\DataToTest\Important files\CIDOC_CRM_v7.1.1.rdf", "xml"),
}

# Namespaces that look like one of ours but are not written exactly the same
NEAR_MISS = {
    "http://www.cidoc-crm.org/cidoc-crm/": re.compile(
        r"^https?://(?:www\.)?cidoc-crm\.org(?:/cidoc-crm)?[/#]?", re.I
    ),
}

XSD_NS = "http://www.w3.org/2001/XMLSchema#"
XSD_BUILTIN = {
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

# Load the terms each vocabulary defines
defined = {}   # namespace -> set of full IRIs
for ns, (file, fmt) in VOCABS.items():
    onto = Graph().parse(file, format=fmt)
    terms = set()
    for t in (OWL.Class, RDFS.Class, OWL.ObjectProperty, OWL.DatatypeProperty,
              OWL.AnnotationProperty, RDF.Property):
        terms |= {str(s) for s in onto.subjects(RDF.type, t) if str(s).startswith(ns)}
    defined[ns] = terms
    print(len(terms), "terms defined in", ns)

unknown = defaultdict(set)    # (namespace, term) -> files
wrong_ns = defaultdict(set)   # (namespace, term) -> files
unknown_xsd = defaultdict(set)

files = sorted(FOLDER.glob("*.ttl"))
print(len(files), "files found")

for path in files:
    try:
        g = Graph().parse(str(path), format="turtle")
    except Exception as e:
        print("SKIPPED", path.name, "->", e)
        continue

    used = {str(p) for p in g.predicates()}
    used |= {str(o) for o in g.objects(None, RDF.type) if isinstance(o, URIRef)}

    for term in used:
        matched = False
        for ns in VOCABS:
            if term.startswith(ns):
                matched = True
                if term not in defined[ns]:
                    unknown[(ns, term)].add(path.name)
        if not matched:
            for ns, pattern in NEAR_MISS.items():
                if pattern.match(term):
                    wrong_ns[(ns, term)].add(path.name)

    for o in g.objects():
        if isinstance(o, Literal) and o.datatype:
            dt = str(o.datatype)
            if dt.startswith(XSD_NS) and dt[len(XSD_NS):] not in XSD_BUILTIN:
                unknown_xsd[dt].add(path.name)

print("\n--- Terms not defined in the loaded vocabulary ---")
if not unknown:
    print("none")
for (ns, term) in sorted(unknown):
    local = {d[len(ns):]: d for d in defined[ns]}
    hint = get_close_matches(term[len(ns):], local, n=1, cutoff=0.8)
    print(term, "|", len(unknown[(ns, term)]), "file(s)", "| closest:", local[hint[0]] if hint else "-")

# Split the near-miss namespaces into three groups
same_name, case_only, not_defined = [], [], []
for (ns, term), fs in sorted(wrong_ns.items()):
    name = NEAR_MISS[ns].sub("", term, count=1)
    local = {d[len(ns):]: d for d in defined[ns]}
    lower = {k.lower(): k for k in local}
    if name in local:
        same_name.append((term, len(fs), local[name]))
    elif name.lower() in lower:
        case_only.append((term, len(fs), local[lower[name.lower()]]))
    else:
        hint = get_close_matches(name, local, n=1, cutoff=0.8)
        not_defined.append((term, len(fs), local[hint[0]] if hint else "-"))

print("\n--- Valid name, wrong namespace ---")
if not same_name:
    print("none")
for term, n, target in same_name:
    print(term, "|", n, "file(s)", "| should be:", target)

print("\n--- Name differs only in upper/lower case ---")
if not case_only:
    print("none")
for term, n, target in case_only:
    print(term, "|", n, "file(s)", "| should be:", target)

print("\n--- Wrong namespace and name not defined ---")
if not not_defined:
    print("none")
for term, n, hint in not_defined:
    print(term, "|", n, "file(s)", "| closest:", hint)

print("\n--- XSD datatypes that are not built-in XSD types ---")
if not unknown_xsd:
    print("none")
for dt in sorted(unknown_xsd):
    hint = get_close_matches(dt[len(XSD_NS):], XSD_BUILTIN, n=1, cutoff=0.7)
    print(dt, "|", len(unknown_xsd[dt]), "file(s)", "| closest:", hint[0] if hint else "-")