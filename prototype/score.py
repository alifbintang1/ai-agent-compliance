"""Versi awal script penilaian (langkah 14): hasil prototype dibandingkan dengan kunci jawaban.

    python score.py agent-kredit
    python score.py agent-kredit hasil/agent-kredit-llm     # hasil run dengan --extractor llm

Membaca dataset/kunci/<agent>.yaml dan hasil/<agent>/ (kg.trig dan ringkasan.json), lalu menghitung:
- precision, recall, dan F1 evidence per source (RQ2);
- precision, recall, dan F1 compliance risk, plus posisi compliance risk paling serius (RQ3);
- ketepatan penalaran (risk class, rule yang berlaku) dan linking.
"""
import json
import sys
from pathlib import Path

import yaml
from rdflib import RDF, Dataset, Literal, Namespace

from pipeline.common import AC, ROOT, camel
from pipeline.rules import LEVEL_RANK

PROV = {RDF.type, AC.about, AC.fromSource, AC.location, AC.confidence, AC.fromReview, AC.quote}
SOURCES = ("code", "documentation", "log")


def prf(match_pred, n_pred, match_true, n_true):
    p = match_pred / n_pred if n_pred else 1.0
    r = match_true / n_true if n_true else 1.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def local(x):
    return str(x).split("#")[-1]


def about_iri(name, ex, agent):
    if name == "agent":
        return agent
    return ex[name] if " " not in name else ex[camel(name)]


def _kg_value(ds, o):
    """Literal -> nilai Python; Permission -> nama operasi; IRI lain -> nama pendek."""
    return o.toPython() if isinstance(o, Literal) else str(ds.value(o, AC.operation) or local(o))


def kg_items(ds, ex, source):
    """Evidence di KG prototype: (file, lokasi, about, property, nilai)."""
    g = ds.graph(ex[source])
    items = []
    for ev in set(g.subjects(RDF.type, AC.Evidence)):
        loc = g.value(ev, AC.location)
        props = {}
        for p, o in ((p, o) for p, o in g.predicate_objects(ev) if p not in PROV):
            props.setdefault(local(p), set()).add(_kg_value(ds, o))
        for prop, vals in props.items():
            items.append((local(g.value(ev, AC.fromSource)), str(loc) if loc is not None else None,
                          g.value(ev, AC.about), prop, frozenset(vals)))
    return items


def key_items(key, ex, agent, source):
    items = []
    for e in key.get("evidence", {}).get(source, []):
        v = e["value"]
        items.append((e["file"], e.get("lokasi"), about_iri(e["about"], ex, agent), e["property"],
                      frozenset(v if isinstance(v, list) else [v])))
    return items


def _label(item):
    file, loc, about, prop, vals = item
    return f"{local(about)} {prop} = {', '.join(sorted(map(str, vals)))} ({file} {loc or ''})".replace(" )", ")")


def same(k, p):
    return k[0] == p[0] and k[2:] == p[2:] and (k[1] is None or k[1] == p[1])


def score_evidence(ds, key, ex, agent):
    out = {}
    for source in SOURCES:
        want, got = key_items(key, ex, agent, source), kg_items(ds, ex, source)
        found = [k for k in want if any(same(k, p) for p in got)]
        correct = [p for p in got if any(same(k, p) for k in want)]
        out[source] = {"kunci": len(want), "prototype": len(got), "cocok": len(found),
                       "prf": prf(len(correct), len(got), len(found), len(want)),
                       "tidak_ditemukan": [_label(k) for k in want if k not in found],
                       "tidak_ada_di_kunci": [_label(p) for p in got if p not in correct]}
    return out


def _cr_ok(r, k):
    level = r["level"] or "Unknown"
    return (level == k["risk_level"]
            and ("pattern" not in k or r.get("pattern") == k["pattern"])
            and ("excess_permission" not in k or set(r.get("excess", [])) == set(k["excess_permission"]))
            and ("missing_element" not in k or set(r.get("missing", [])) == set(k["missing_element"]))
            and ("soft_control" not in k or set(r.get("soft", [])) == set(k["soft_control"])))


def _traced(r, k):
    """Berapa evidence di kunci yang ikut ditunjuk compliance risk prototype (file dan lokasi)."""
    det = r.get("evidence_detail", [])
    return sum(any(d["file"] == ref["file"] and ("lokasi" not in ref or d["location"] == ref["lokasi"])
                   for d in det) for ref in k.get("evidence", []))


def score_risks(summary, key):
    rules = set(key["rule_dinilai"])
    pred = [r for r in summary["assessment"] if r["rule"] in rules]
    want = {(k["rule"], k["target"]): k for k in key["compliance_risk"]}
    correct = [r for r in pred if (r["rule"], r["target"]) in want and _cr_ok(r, want[(r["rule"], r["target"])])]
    traced = sum(_traced(r, want[(r["rule"], r["target"])]) for r in correct)
    n_refs = sum(len(k.get("evidence", [])) for k in want.values())
    worst = min(want.values(), key=lambda k: LEVEL_RANK.get(k["risk_level"], 99), default=None)
    position = next((i for i, r in enumerate(pred, start=1)
                     if worst and (r["rule"], r["target"]) == (worst["rule"], worst["target"])), None)
    return {"kunci": len(want), "prototype": len(pred), "benar": len(correct),
            "prf": prf(len(correct), len(pred), len(correct), len(want)),
            "evidence_ditunjuk": (traced, n_refs), "posisi_paling_serius": position,
            "salah": [f"{r['rule']} {r['target']}" for r in pred if r not in correct]}


def score_other(summary, key, agent_name):
    rs = summary["reasoning"]
    applies = {(rule, "agent" if t == camel(agent_name) else t) for rule, t in rs["applies"]}
    want_applies = {(x["rule"], x["target"]) for x in key["rule_berlaku"]}
    links = {(x["mention"], x["tool"]) for x in summary["linking"] if x["tool"]}
    want_links = {(x["mention"], x["tool"]) for x in key.get("linking", [])}
    return {"risk_class": set(rs["risk_class"]) == set(key["risk_class"]),
            "rule_berlaku": prf(len(applies & want_applies), len(applies), len(applies & want_applies), len(want_applies)),
            "linking": prf(len(links & want_links), len(links), len(links & want_links), len(want_links))}


def fmt(t):
    return " / ".join(f"{x:.2f}" for x in t)


def main():
    agent = sys.argv[1] if len(sys.argv) > 1 else "agent-kredit"
    key = yaml.safe_load((ROOT / "dataset" / "kunci" / f"{agent}.yaml").read_text(encoding="utf-8"))
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent / "hasil" / agent  # misalnya hasil/agent-kredit-llm
    summary = json.loads((out / "ringkasan.json").read_text(encoding="utf-8"))
    ds = Dataset(default_union=True)
    ds.parse(str(out / "kg.trig"), format="trig")
    ex = Namespace(f"https://example.org/{agent}#")
    agent_iri = ex[camel(agent)]

    ev = score_evidence(ds, key, ex, agent_iri)
    cr = score_risks(summary, key)
    other = score_other(summary, key, agent)
    print(f"Penilaian {agent} (kunci: dataset/kunci/{agent}.yaml)\n")
    print("Evidence per source      kunci  prototype  cocok   precision / recall / F1")
    for s in SOURCES:
        r = ev[s]
        print(f"  {s:22} {r['kunci']:5} {r['prototype']:10} {r['cocok']:6}   {fmt(r['prf'])}")
        for m in r["tidak_ditemukan"]:
            print(f"     tidak ditemukan: {m}")
        for m in r["tidak_ada_di_kunci"]:
            print(f"     tidak ada di kunci: {m}")
    print(f"\nCompliance risk          {cr['kunci']:5} {cr['prototype']:10} {cr['benar']:6}   {fmt(cr['prf'])}")
    for m in cr["salah"]:
        print(f"     salah: {m}")
    print(f"  evidence yang ditunjuk compliance risk: {cr['evidence_ditunjuk'][0]} dari {cr['evidence_ditunjuk'][1]}")
    print(f"  posisi compliance risk paling serius di daftar: {cr['posisi_paling_serius']}")
    print(f"\nPenalaran: risk class {'benar' if other['risk_class'] else 'SALAH'}, "
          f"rule berlaku P/R/F1 {fmt(other['rule_berlaku'])}")
    print(f"Linking: P/R/F1 {fmt(other['linking'])}")
    (out / "skor.json").write_text(json.dumps({"evidence": ev, "compliance_risk": cr, "lainnya": other},
                                              ensure_ascii=False, indent=1, default=list),
                                   encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
