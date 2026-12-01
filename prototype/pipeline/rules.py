"""Spesifikasi check, dibaca dari graph regulasi (kg/regulasi_v1.ttl), bukan ditulis di code.

Setiap rule di graph regulasi punya checkKind, scope, property per source, silenceIsNo, levelFrom,
defaultRiskLevel, dan checkMode. Sumbernya kg/check_spec.yaml, yang juga menjadi tab "Check" di catalog.
"""
from rdflib import RDF, RDFS

from .common import AC, short

SOURCES = ("documentation", "code", "log")
SOURCE_CLASS = {AC.Documentation: "documentation", AC.Code: "code", AC.Log: "log"}

# Sheet Pola di catalog: (documentation, code, log) -> risk level awal. None = tidak ada compliance risk.
POLA = {
    ("Yes", "Yes", "Yes"): None,
    ("Yes", "Yes", "No"): "High",
    ("Yes", "No", "No"): "Critical",
    ("No", "Yes", "Yes"): "Medium",
    ("No", "No", "No"): "High",
    ("Yes", "No", "Yes"): "Medium",
    ("No", "Yes", "No"): "High",
    ("No", "No", "Yes"): "Medium",
}
LEVEL_RANK = {"Critical": 1, "High": 2, "Medium": 3, "Low": 4}


def rule_specs(ctx):
    """{rule_id: spec} dari graph regulasi."""
    reg = ctx.graph("regulasi")
    specs = {}
    for rule in sorted(reg.subjects(RDF.type, AC.Rule)):
        rid = short(ctx, rule)
        props = {s: sorted(short(ctx, p) for p in reg.objects(rule, AC[f"{s}Property"])) for s in SOURCES}
        raise_to = reg.value(rule, AC.raiseTo)
        minimum = reg.value(rule, AC.minimum)
        specs[rid] = {
            "kind": str(reg.value(rule, AC.checkKind)),
            "scope": str(reg.value(rule, AC.scope)),
            "mode": str(reg.value(rule, AC.checkMode)),
            "level_from": str(reg.value(rule, AC.levelFrom)),
            "level": short(ctx, reg.value(rule, AC.defaultRiskLevel)),
            "raise_to": short(ctx, raise_to) if raise_to is not None else None,
            "minimum": int(minimum) if minimum is not None else None,
            "required": sorted(str(e) for e in reg.objects(rule, AC.requiredElement)),
            "silence_no": {SOURCE_CLASS[c] for c in reg.objects(rule, AC.silenceIsNo)},
            "property": {s: v for s, v in props.items() if v},
            "risk_class": set(reg.objects(rule, AC.appliesToRiskClass)),
            "purpose": set(reg.objects(rule, AC.appliesToPurpose)),
            "title": str(reg.value(rule, RDFS.label) or reg.value(rule, AC.checks)),
        }
    return specs


def level_for_pattern(values, default):
    """Risk level dari sheet Pola (rule dengan levelFrom = pola, misalnya E03 dan I03).

    - Tidak ada No: kalau ada Unknown, compliance risk masuk human review tanpa risk level
      (open-world, sheet Pola baris terakhir); kalau semua Yes, tidak ada compliance risk.
    - Ada No: documentation yang diam (Unknown) dianggap No, lalu dicocokkan ke sheet Pola.
      Kalau code atau log masih Unknown, pakai risk level rule (kolom M) dan minta human review.
    """
    if "No" not in values:
        return ("review", None) if "Unknown" in values else ("ok", None)
    doc, code, log = values
    key = ("No" if doc == "Unknown" else doc, code, log)
    if key in POLA:
        return ("risk", POLA[key])
    return ("risk-review", default)


def level_for_rule(values, default):
    """Risk level dari kolom M catalog (rule lain): ada No = compliance risk dengan risk level rule."""
    if "No" in values:
        return ("risk", default)
    return ("review", None) if "Unknown" in values else ("ok", None)
