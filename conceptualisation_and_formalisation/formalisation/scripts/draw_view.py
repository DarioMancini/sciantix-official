# python3 scripts/draw_view.py                      (all the views)
# python3 scripts/draw_view.py views/view_stage6_comparison_and_judgment.rq
# (from the folder formalisation/; needs Graphviz: sudo apt install graphviz)
#
# Draws a view of the graph as an ordered diagram, left to right, instead
# of the force layout of GraphDB. For each view (a CONSTRUCT query in
# views/) it:
#   1. loads TBox, ABox, case files and derived triples (as run_queries.py);
#   2. runs the view;
#   3. writes a Graphviz file (.dot) and, if Graphviz is installed, the
#      figure (.svg and .png) in results/figures/.
# Each node shows its skos:prefLabel and its class; the colour groups the
# classes by stage of the validation (legend in the figure). rdf:type
# arrows are not drawn: the class is written in the node.
import glob, os, shutil, subprocess, sys
from rdflib import Graph, URIRef, RDF
from rdflib.namespace import SKOS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)

FILES = ([P("ontology", "sciantix_validation_tbox.ttl"),
          P("data", "sciantix_validation_abox.ttl")]
         + sorted(glob.glob(P("data", "cases", "sciantix_validation_abox_*-*.ttl")))
         + [P("data", "derived", "sciantix_validation_abox_derived.ttl")])

PREFIXES = {
    "https://w3id.org/sciantix/validation#": "val:",
    "https://w3id.org/sciantix/validation/data/": "d:",
    "https://w3id.org/nm-kos/sciantix/model#": "model:",
    "http://www.w3.org/ns/prov#": "prov:",
    "http://www.w3.org/ns/sosa/": "sosa:",
    "http://www.w3.org/ns/ssn/systems/": "ssn-system:",
    "http://www.w3.org/ns/ssn/": "ssn:",
    "http://purl.org/net/p-plan#": "p-plan:",
    "http://purl.org/dc/terms/": "dcterms:",
    "http://purl.org/dc/dcmitype/": "dcmitype:",
    "http://www.w3.org/ns/csvw#": "csvw:",
    "http://www.w3.org/ns/dcat#": "dcat:",
    "https://schema.org/": "schema:",
    "http://qudt.org/schema/qudt/": "qudt:",
    "http://qudt.org/vocab/unit/": "unit:",
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf:",
}

# colour of each group of classes (local names)
GROUPS = [
    ("experimental evidence", "#cfe2f3",
     {"ExperimentalObservation", "MeasuredValue", "Text", "Dataset", "Sample"}),
    ("validation case and domain", "#d9ead3",
     {"ValidationCase", "ValidationMatrix", "ValidationDomain", "Range",
      "InfluentialParameter", "VariableOfInterest"}),
    ("code under validation", "#fce5cd",
     {"ScientificComputingTool", "PhysicalModel", "NumericalSolver"}),
    ("input", "#fff2cc",
     {"Input", "InputHistory", "InputSettings", "InitialConditions", "Column"}),
    ("run and result", "#f4cccc",
     {"Simulation", "ComputedObservation", "ComputedValue", "Output"}),
    ("comparison and judgment", "#ead1dc",
     {"Comparison", "Deviation", "Judgment", "Outcome", "AcceptanceCriterion",
      "DeviationAcceptanceCriterion"}),
    ("validation procedure", "#d9d2e9",
     {"ValidationProcedure", "SimulationProcedure", "ComparisonProcedure",
      "AssessmentProcedure"}),
    ("verification", "#e0e0e0",
     {"Verification", "GoldOutput", "RegressionCheck"}),
]
OTHER = "#ffffff"


def short(iri):
    s = str(iri)
    for ns, p in PREFIXES.items():
        if s.startswith(ns):
            return p + s[len(ns):]
    return s


def local(iri):
    s = str(iri)
    for sep in ("#", "/", ":"):
        if sep in s:
            s = s.rsplit(sep, 1)[-1]
    return s


def esc(s):
    return str(s).replace("\\", "\\\\").replace('"', '\\"')


def node_class(g, n):
    """The class to show: the val: class if any, otherwise the first other one."""
    types = [t for t in g.objects(n, RDF.type) if isinstance(t, URIRef)]
    val = [t for t in types if str(t).startswith("https://w3id.org/sciantix/validation#")]
    pick = sorted(val or types, key=str)
    return local(pick[0]) if pick else ""


def colour(cls):
    for _, c, names in GROUPS:
        if cls in names:
            return c
    return OTHER


def label(g, n):
    for l in g.objects(n, SKOS.prefLabel):
        return str(l)
    return short(n)


def draw(g, view):
    name = os.path.splitext(os.path.basename(view))[0]
    sub = g.query(open(view).read()).graph
    nodes, edges = set(), []
    for s, p, o in sub:
        if p == RDF.type or not isinstance(o, URIRef):
            continue
        nodes.update([s, o])
        edges.append((s, p, o))
    if not edges:
        print(f"{name}: no arrows, nothing to draw")
        return
    used = set()
    L = [f'digraph "{name}" {{',
         '  rankdir=LR; nodesep=0.25; ranksep=0.9; concentrate=false;',
         '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=10];',
         '  edge [fontname="Helvetica", fontsize=8, color="#555555"];']
    for n in sorted(nodes, key=str):
        cls = node_class(g, n)
        c = colour(cls)
        used.add(c)
        text = esc(label(g, n)) + (f"\\n«{esc(cls)}»" if cls else "")
        L.append(f'  "{esc(n)}" [label="{text}", fillcolor="{c}"];')
    for s, p, o in sorted(edges, key=lambda e: (str(e[0]), str(e[1]), str(e[2]))):
        L.append(f'  "{esc(s)}" -> "{esc(o)}" [label="{esc(short(p))}"];')
    # legend, only with the colours used
    L.append('  subgraph cluster_legend { label="legend"; fontname="Helvetica"; fontsize=10; color="#bbbbbb";')
    for i, (gname, c, _) in enumerate(GROUPS):
        if c in used:
            L.append(f'    "legend{i}" [label="{gname}", fillcolor="{c}", fontsize=9];')
    L.append("  }")
    L.append("}")
    out = P("results", "figures")
    os.makedirs(out, exist_ok=True)
    dot_path = os.path.join(out, name + ".dot")
    open(dot_path, "w").write("\n".join(L))
    msg = f"{name}: {len(nodes)} nodes, {len(edges)} arrows -> results/figures/{name}.dot"
    if shutil.which("dot"):
        for fmt in ("svg", "png"):
            subprocess.run(["dot", f"-T{fmt}", dot_path, "-o",
                            os.path.join(out, f"{name}.{fmt}")], check=True)
        msg += " , .svg , .png"
    else:
        msg += "  (Graphviz not installed: sudo apt install graphviz)"
    print(msg)


def main():
    views = sys.argv[1:] or sorted(glob.glob(P("views", "*.rq")))
    g = Graph()
    for f in FILES:
        if os.path.exists(f):
            g.parse(f, format="turtle")
    print(f"{len(g)} triples loaded")
    for v in views:
        draw(g, v)


if __name__ == "__main__":
    main()
