from pathlib import Path
from rdflib import Graph
from rdflib.util import guess_format

folder = Path(r"C:\Users\victo\PycharmProjects\DataToTest\To merge")     # change this
output = folder.parent / "merged.ttl"

merged = Graph()

for file in folder.iterdir():
    if file.suffix.lower() in {".rdf", ".xml", ".ttl", ".nt", ".jsonld"}:
        fmt = "xml" if file.suffix.lower() == ".rdf" else guess_format(file.name.lower())
        merged.parse(file, format=fmt)
        print(f"Added {file.name}")

merged.serialize(destination=output, format="turtle")
print(f"Saved {len(merged)} triples to {output}")