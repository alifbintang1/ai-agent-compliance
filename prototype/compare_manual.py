"""Tes langkah 2 sampai 7: membandingkan KG prototype dengan KG manual di proposal (kg/agent_kredit_kg.trig).

    python compare_manual.py [hasil/agent-kredit/kg.trig]

Setiap fakta di KG manual harus ditemukan di KG prototype. Evidence dicocokkan dari isinya (about,
property, nilai, file, lokasi), bukan dari namanya, karena nama evidence di prototype dibuat dari
file dan baris (misalnya ev-code-agent.yaml-34 untuk ev-code-2 di KG manual).
Lalu CQ1 sampai CQ10 dijalankan di kedua KG dan jawabannya dibandingkan.
"""
import sys
from decimal import Decimal
from pathlib import Path

from rdflib import RDF, Dataset, Literal, Namespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kg" / "scripts"))
from cq import CQ, PREFIX  # noqa: E402

AC = Namespace("https://example.org/agent-compliance#")
EX = Namespace("https://example.org/agent-kredit#")
PROV = {RDF.type, AC.about, AC.fromSource, AC.location, AC.confidence, AC.fromReview, AC.quote}
LAYERS = ["code", "documentation", "log", "linking", "penalaran", "assessment"]


def load(path):
    ds = Dataset(default_union=True)
    ds.parse(str(path), format="trig")
    return ds


def val(o):
    return o.toPython() if isinstance(o, Literal) else o


def evidences(g):
    out = {}
    for ev in set(g.subjects(RDF.type, AC.Evidence)):
        loc = g.value(ev, AC.location)
        out[ev] = {"about": g.value(ev, AC.about), "source": g.value(ev, AC.fromSource),
                   "location": str(loc) if loc is not None else None,
                   "facts": frozenset((p, val(o)) for p, o in g.predicate_objects(ev) if p not in PROV),
                   "confidence": val(g.value(ev, AC.confidence))}
    return out


def match_evidence(manual_g, proto_g):
    """manual evidence -> prototype evidence yang isinya sama. Lokasi dicek kalau KG manual menulisnya."""
    proto = evidences(proto_g)
    mapping, notes = {}, []
    for ev, m in sorted(evidences(manual_g).items()):
        hit = [p for p, x in proto.items() if x["about"] == m["about"] and x["facts"] == m["facts"]
               and x["source"] == m["source"] and (m["location"] is None or x["location"] == m["location"])]
        if hit:
            mapping[ev] = hit[0]
            if proto[hit[0]]["confidence"] != m["confidence"]:
                notes.append(f"{local(ev)}: confidence {m['confidence']} vs {proto[hit[0]]['confidence']}")
    return mapping, notes, len(proto)


def local(x):
    return str(x).split("#")[-1]


def compare_layer(name, manual, proto, ev_map):
    mg, pg = manual.graph(EX[name]), proto.graph(EX[name])
    m_ev = set(mg.subjects(RDF.type, AC.Evidence))
    mapping, notes, n_proto_ev = match_evidence(mg, pg)
    ev_map.update(mapping)
    missing_ev = sorted(local(e) for e in m_ev if e not in mapping)
    crs = set(mg.subjects(RDF.type, AC.ComplianceRisk))
    plain = [t for t in mg if t[0] not in m_ev and t[0] not in crs]
    missing = [t for t in plain if t not in pg]
    return {"layer": name, "triples": (len(plain) - len(missing), len(plain)),
            "evidence": (len(m_ev) - len(missing_ev), len(m_ev)), "proto_evidence": n_proto_ev,
            "missing": [" ".join(local(x) for x in t) for t in missing] + missing_ev, "notes": notes}


def compare_assessment(manual, proto, ev_map):
    mg, pg = manual.graph(EX.assessment), proto.graph(EX.assessment)
    cr_map, rows = {}, []
    for cr in sorted(mg.subjects(RDF.type, AC.ComplianceRisk)):
        rule = mg.value(cr, AC.forRule)
        hits = list(pg.subjects(AC.forRule, rule))
        if not hits:
            rows.append((local(cr), local(rule), ["tidak ada di prototype"]))
            continue
        p = hits[0]
        cr_map[p] = cr
        diffs = []
        for prop in (AC.pattern, AC.hasRiskLevel, AC.reviewStatus):
            a, b = mg.value(cr, prop), pg.value(p, prop)
            if a != b:
                diffs.append(f"{local(prop)}: {a} vs {b}")
        if set(mg.objects(cr, AC.excessPermission)) != set(pg.objects(p, AC.excessPermission)):
            diffs.append("excessPermission beda")
        want = {ev_map.get(e, e) for e in mg.objects(cr, AC.basedOn)}
        got = set(pg.objects(p, AC.basedOn))
        if want != got:
            diffs.append(f"basedOn beda: kurang {sorted(local(x) for x in want - got)}, lebih {sorted(local(x) for x in got - want)}")
        rows.append((local(cr), f"{local(rule)} = {local(p)}", diffs))
    return rows, cr_map


def cell(v, rename):
    """Satu sel jawaban CQ. Angka dibandingkan sebagai nilai, jadi 0.90 sama dengan 0.9."""
    if v is None:
        return "-"
    if isinstance(v, Literal):
        py = v.toPython()
        return str(py.normalize()) if isinstance(py, Decimal) else str(py)
    return rename.get(v, local(v))


def run_cq(ds, rename):
    return {cid: {tuple(cell(v, rename) for v in row) for row in ds.query(PREFIX + q)} for cid, _, q in CQ}


def print_layers(manual, proto, ev_map):
    ok = True
    print("Graph          Fakta lain   Evidence manual   Evidence prototype")
    for name in LAYERS:
        r = compare_layer(name, manual, proto, ev_map)
        print(f"{name:14} {r['triples'][0]:>4}/{r['triples'][1]:<4}    {r['evidence'][0]:>3}/{r['evidence'][1]:<3}"
              f"             {r['proto_evidence']}")
        for m in r["missing"]:
            ok = False
            print(f"   TIDAK ADA: {m}")
        for n in r["notes"]:
            print(f"   catatan: {n}")
    return ok


def print_cq(manual, proto, rename):
    ok = True
    m_res, p_res = run_cq(manual, {}), run_cq(proto, rename)
    print("\nCompetency questions (jawaban KG manual vs KG prototype):")
    for cid, _, _ in CQ:
        a, b = m_res[cid], p_res[cid]
        if a == b:
            status = f"sama ({len(a)} baris)"
        elif a <= b:
            status = f"semua jawaban manual ada, prototype lebih lengkap ({len(a)} vs {len(b)} baris)"
        else:
            ok = False
            status = f"BEDA: tidak ada di prototype {sorted(a - b)[:3]}"
        print(f"  {cid:5} {status}")
    return ok


def main():
    proto_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "hasil" / "agent-kredit" / "kg.trig"
    manual, proto = load(ROOT / "kg" / "agent_kredit_kg.trig"), load(proto_path)
    ev_map = {}
    ok = print_layers(manual, proto, ev_map)

    print("\nCompliance risk (manual = prototype):")
    rows, cr_map = compare_assessment(manual, proto, ev_map)
    for cr, pair, diffs in rows:
        ok &= not diffs
        print(f"  {cr}: {pair}  {'SAMA' if not diffs else '; '.join(diffs)}")

    print("\nEvidence manual = prototype:")
    for m, p in sorted(ev_map.items(), key=lambda x: local(x[0])):
        print(f"  {local(m):10} = {local(p)}")

    # CQ: nama evidence dan compliance risk di prototype diganti dengan nama di KG manual.
    rename = {p: local(m) for m, p in ev_map.items()}
    rename.update({p: local(m) for p, m in cr_map.items()})
    ok &= print_cq(manual, proto, rename)

    print("\nHASIL: semua fakta KG manual ditemukan di KG prototype" if ok else "\nHASIL: ADA YANG BEDA")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
