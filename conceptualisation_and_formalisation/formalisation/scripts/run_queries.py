# python3 scripts/run_queries.py   (from the folder formalisation/)
# Run scripts/run_rule.py first: it writes data/derived/.
# Runs the queries of the competency questions (queries/) and writes each
# table also as CSV (results/).
import csv, glob, os
from rdflib import Graph

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)

FILES = ([P("ontology", "sciantix_validation_tbox.ttl"),
          P("data", "sciantix_validation_abox.ttl")]
         + sorted(glob.glob(P("data", "cases", "sciantix_validation_abox_*-*.ttl")))
         + [P("data", "derived", "sciantix_validation_abox_derived.ttl")])
QUERIES = sorted(glob.glob(P("queries", "cq*.rq")))

g = Graph()
for f in FILES:
    if os.path.exists(f):
        g.parse(f, format="turtle")
    else:
        print(f"missing (skipped): {os.path.relpath(f, ROOT)}")
print(f"{len(g)} triples loaded\n")

os.makedirs(P("results"), exist_ok=True)

def fmt(x):
    if x is None:
        return ""
    if getattr(x, "datatype", None):
        if str(x.datatype).endswith(("integer", "int", "long")):
            return str(x)
        try:
            v = float(x)
            return f"{v:.3f}" if abs(v) < 1e6 else f"{v:.3e}"
        except ValueError:
            pass
    return str(x)

for q in QUERIES:
    name = os.path.basename(q)
    res = g.query(open(q).read())
    head = [str(v) for v in res.vars]
    rows = [[fmt(x) for x in row] for row in res]
    print(f"== {name}  ({len(rows)} rows)")
    print(" | ".join(head))
    for r in rows:
        print(" | ".join(r))
    print()
    with open(P("results", name.replace(".rq", ".csv")), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
print("CSV tables written in results/")
