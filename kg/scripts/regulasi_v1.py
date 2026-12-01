"""Graph regulasi v1: 21 rule catalog beserta spesifikasi check-nya, dari kg/check_spec.yaml.

    python regulasi_v1.py     # menulis kg/regulasi_v1.ttl, lalu memvalidasinya dengan shapes_v1.ttl

Prototype membaca graph ini (lapisan 2 KG) untuk penalaran dan check, jadi rule baru cukup ditambah di
check_spec.yaml tanpa mengubah code prototype, selama jenis check-nya sudah ada.
"""
from pathlib import Path

import yaml

KG = Path(__file__).resolve().parents[1]
SPEC = KG / "check_spec.yaml"
OUT = KG / "regulasi_v1.ttl"

PREFIXES = """@prefix ac:   <https://example.org/agent-compliance#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix vair: <https://w3id.org/vair#> .
"""
# Padanan purpose dengan VAIR (Golpayegani dkk., 2023)
PURPOSE_MATCH = {
    "CreditScoring": ["vair:AssessingCreditworthiness", "vair:DeterminingCreditScore"],
    "Recruitment": ["vair:Recruiting", "vair:EvaluatingJobCandidates"],
    "LifeHealthInsurancePricing": ["vair:LifeInsurancePricing", "vair:HealthInsurancePricing"],
}
SOURCE_CLASS = {"documentation": "ac:Documentation", "code": "ac:Code", "log": "ac:Log"}


def esc(s):
    return str(s).replace("\\", "\\\\").replace('"', '\\"')


def props_of(spec):
    """Property per source; 'approval' di log dibaca sebagai actionsWithoutApproval."""
    out = {}
    for source, p in spec.get("property", {}).items():
        names = p if isinstance(p, list) else [p]
        out[source] = ["actionsWithoutApproval" if n == "approval" else n for n in names]
    return out


def rule_lines(rid, r):
    props = props_of(r)
    lines = [f"ac:{rid} a ac:Rule ;",
             f'    rdfs:label "{esc(r["title"])}"@id ;',
             f"    ac:fromFramework ac:{r['framework']} ;",
             f'    ac:article "{esc(r["article"])}" ;',
             f'    ac:checks "{esc(r["checks"])}" ;',
             f'    ac:checkKind "{r["kind"]}" ;',
             f'    ac:scope "{r["scope"]}" ;',
             f'    ac:checkMode "{r["mode"]}" ;',
             f'    ac:levelFrom "{r.get("level_from", "rule")}" ;',
             f"    ac:defaultRiskLevel ac:{r['level']} ;"]
    if r.get("risk_class"):
        lines.append(f"    ac:appliesToRiskClass ac:{r['risk_class']} ;")
    for p in r.get("purpose", []):
        lines.append(f"    ac:appliesToPurpose ac:{p} ;")
    if r.get("raise_to"):
        lines.append(f"    ac:raiseTo ac:{r['raise_to']} ;")
    if "minimum" in r:
        lines.append(f"    ac:minimum {int(r['minimum'])} ;")
    if "minimum_seconds" in r:
        lines.append(f"    ac:minimum {int(r['minimum_seconds'])} ;")
    for e in r.get("required", []):
        lines.append(f'    ac:requiredElement "{e}" ;')
    for s in r.get("silence_no", []):
        lines.append(f"    ac:silenceIsNo {SOURCE_CLASS[s]} ;")
    for source, names in props.items():
        lines.append(f"    ac:{source}Property {' , '.join('ac:' + n for n in names)} ;")
    every = sorted({n for names in props.values() for n in names})
    lines.append(f"    ac:checksProperty {' , '.join('ac:' + n for n in every)} .")
    return lines


def turtle(spec):
    L = ["# Graph regulasi v1: dibuat oleh kg/scripts/regulasi_v1.py dari kg/check_spec.yaml", PREFIXES]
    for fid, label in spec["frameworks"].items():
        L.append(f'ac:{fid} a ac:Framework ; rdfs:label "{esc(label)}"@en .')
    for rc in spec["risk_classes"]:
        L.append(f"ac:{rc} a ac:RiskClass .")
    for area, a in spec["use_areas"].items():
        match = PURPOSE_MATCH.get(a["purpose"], [])
        extra = f" ; skos:closeMatch {' , '.join(match)}" if match else ""
        L.append(f"ac:{a['purpose']} a ac:Purpose{extra} .")
        L.append(f'ac:{area} a ac:UseArea ; rdfs:label "{esc(a["label"])}"@id ; '
                 f"ac:coversPurpose ac:{a['purpose']} ; ac:impliesRiskClass ac:{a['risk_class']} .")
    for rid, r in spec["rules"].items():
        L.append("")
        L += rule_lines(rid, r)
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    import rdflib
    from pyshacl import validate

    spec = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    text = turtle(spec)
    g = rdflib.Graph().parse(data=text, format="turtle")
    onto = rdflib.Graph().parse(KG / "ontology_v1.ttl", format="turtle")
    shapes = rdflib.Graph().parse(KG / "shapes_v1.ttl", format="turtle")
    ok, _, report = validate(g + onto, shacl_graph=shapes, advanced=True)
    if not ok:
        raise SystemExit(report)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"regulasi_v1.ttl: {len(g)} triple, {len(spec['rules'])} rule, lolos SHACL")
