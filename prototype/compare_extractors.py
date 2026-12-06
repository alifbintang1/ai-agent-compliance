"""Membandingkan dua hasil run, misalnya parser vs LLM, untuk agent yang sama.

    python compare_extractors.py hasil/agent-kredit hasil/agent-kredit-llm

Yang dibandingkan:
- evidence per source (about, property, nilai); lokasi dan confidence tidak ikut dibandingkan;
- jumlah action per tool di log;
- daftar compliance risk (rule, target, hasil check, risk level).
"""
import json
import sys
from pathlib import Path

from rdflib import RDF, Dataset, Literal, URIRef

from pipeline.common import AC, SOURCE_GRAPHS

SKIP = {AC.about, AC.fromSource, AC.location, AC.confidence, AC.quote, RDF.type}


def load(folder):
    folder = Path(folder)
    summary = json.loads((folder / "ringkasan.json").read_text(encoding="utf-8"))
    ds = Dataset(default_union=True)
    ds.parse(str(folder / "kg.trig"), format="trig")
    return summary, ds


def local(node):
    s = str(node)
    return s.rsplit("#", 1)[-1]


def evidence(ds, agent):
    out = {}
    for name in SOURCE_GRAPHS:
        g = ds.graph(URIRef(f"https://example.org/{agent}#{name}"))
        rows = set()
        for ev in g.subjects(RDF.type, AC.Evidence):
            about = local(g.value(ev, AC.about))
            for p, o in g.predicate_objects(ev):
                if p in SKIP:
                    continue
                if isinstance(o, Literal):
                    val = str(o)
                else:
                    op = ds.value(o, AC.operation)
                    val = str(op) if op is not None else local(o)
                rows.add((about, local(p), val))
        out[name] = rows
    return out


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    (sa, da), (sb, db) = load(sys.argv[1]), load(sys.argv[2])
    agent = sa["agent"]
    na, nb = Path(sys.argv[1]).name, Path(sys.argv[2]).name
    ea, eb = evidence(da, agent), evidence(db, agent)
    print(f"A = {na}: code {sa['code'].get('adapter')}; documentation {sa['documentation'].get('llm')}")
    print(f"B = {nb}: code {sb['code'].get('adapter')}; documentation {sb['documentation'].get('llm')}\n")
    for name in SOURCE_GRAPHS:
        a, b = ea[name], eb[name]
        print(f"Evidence {name}: A {len(a)}, B {len(b)}, sama {len(a & b)}")
        for row in sorted(a - b):
            print(f"   hanya di A: {row}")
        for row in sorted(b - a):
            print(f"   hanya di B: {row}")
    pa, pb = sa.get("log_per_tool", {}), sb.get("log_per_tool", {})
    print("\nAction per tool di log (A / B):")
    for tool in sorted(set(pa) | set(pb)):
        x, y = pa.get(tool, {}), pb.get(tool, {})
        flag = "" if x.get("actions") == y.get("actions") else "   <- beda"
        print(f"   {tool:22} {x.get('actions', '-'):>5} / {y.get('actions', '-'):<5}{flag}")
    key = lambda r: (r["rule"], r["target"])  # noqa: E731
    ra = {key(r): r for r in sa["assessment"]}
    rb = {key(r): r for r in sb["assessment"]}
    print(f"\nCompliance risk: A {len(ra)}, B {len(rb)}")
    for k in sorted(set(ra) | set(rb)):
        x, y = ra.get(k), rb.get(k)
        fa = f"{x.get('pattern') or ', '.join(x.get('values', []) or [])} {x['level'] or 'human review'}" if x else "-"
        fb = f"{y.get('pattern') or ', '.join(y.get('values', []) or [])} {y['level'] or 'human review'}" if y else "-"
        mark = "sama" if fa == fb else "BEDA"
        print(f"   {mark:4} {k[0]} {k[1]:20} A: {fa:40} B: {fb}")
    order_a = [key(r) for r in sa["assessment"]][:5]
    order_b = [key(r) for r in sb["assessment"]][:5]
    print(f"\nLima teratas A: {order_a}\nLima teratas B: {order_b}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
