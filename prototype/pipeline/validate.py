"""Validasi KG dengan SHACL (kg/shapes_v1.ttl, dibuat dari ontology v1).

- Sebelum check: evidence hasil extraction yang melanggar shape (misalnya confidence di luar 0-1,
  evidence documentation tanpa kutipan, atau property yang tidak boleh diambil dari source itu) dibuang
  dari KG dan dicatat. Jadi check hanya memakai evidence yang sesuai ontology.
- Sesudah check: seluruh KG (rule, action, compliance risk) divalidasi, dan hasilnya ditulis di laporan.
"""
from pyshacl import validate as shacl_validate
from rdflib import RDF, Graph, Namespace

from .common import AC, KG_DIR, SOURCE_GRAPHS, short

SH = Namespace("http://www.w3.org/ns/shacl#")
_SHAPES = None


def shapes():
    global _SHAPES
    if _SHAPES is None:
        _SHAPES = Graph().parse(KG_DIR / "shapes_v1.ttl", format="turtle")
    return _SHAPES


def _run(ctx, names):
    data = Graph()
    for name in names:
        data += ctx.graph(name)
    ok, report, _ = shacl_validate(data, shacl_graph=shapes(), advanced=True, inference="none")
    results = []
    for r in report.subjects(RDF.type, SH.ValidationResult):
        focus = report.value(r, SH.focusNode)
        path = report.value(r, SH.resultPath)
        results.append({"focus": focus, "node": short(ctx, focus), "path": short(ctx, path) if path is not None else None,
                        "message": str(report.value(r, SH.resultMessage))})
    return ok, results


def before_check(ctx):
    """Buang evidence extraction yang melanggar shape."""
    ok, results = _run(ctx, ("ontology",) + SOURCE_GRAPHS)
    removed = set()
    for r in results:
        if (r["focus"], RDF.type, AC.Evidence) not in ctx.ds:
            continue
        for name in SOURCE_GRAPHS:
            g = ctx.graph(name)
            for t in list(g.triples((r["focus"], None, None))):
                g.remove(t)
        removed.add(r["node"])
    ctx.notes["shacl"] = {"extraction": {"conforms": ok, "violations": [{k: v for k, v in r.items() if k != "focus"}
                                                                         for r in results],
                                         "removed_evidence": sorted(removed)}}
    return len(removed)


def after_check(ctx):
    ok, results = _run(ctx, ("ontology", "regulasi") + SOURCE_GRAPHS + ("linking", "penalaran", "assessment"))
    ctx.notes.setdefault("shacl", {})["kg"] = {"conforms": ok, "violations": [{k: v for k, v in r.items() if k != "focus"}
                                                                             for r in results]}
    return ok
