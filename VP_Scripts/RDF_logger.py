import logging
from rdflib import Graph, Literal

class Collect(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []
    def emit(self, record):
        self.records.append((record.levelname, record.getMessage()))

h = Collect()
log = logging.getLogger("rdflib")
log.addHandler(h)
log.setLevel(logging.DEBUG)

g=Graph().parse(r"C:\Users\victo\PycharmProjects\DataToTest\To merge\Prado1.rdf", format="xml")
for s, p, o in g:
    if isinstance(o, Literal) and "p102_E35_p3_has_title" in str(p):
        print(repr(o), "| lang:", o.language, "| datatype:", o.datatype)
for level, msg in h.records:
    print(level, msg)