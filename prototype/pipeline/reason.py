"""Langkah 6: penalaran. Menyimpulkan risk class agent dan rule yang berlaku.

- risk class: purpose agent (dari documentation) -> UseArea yang mencakup purpose itu -> risk class
  (graph regulasi), misalnya CreditScoring -> Annex III 5(b) -> HighRisk;
- rule berlaku kalau risk class agent cocok dengan appliesToRiskClass rule (rule tanpa appliesToRiskClass,
  misalnya rule IMDA, berlaku untuk semua agent) dan purpose cocok dengan appliesToPurpose (E15);
- target rule mengikuti scope di graph regulasi: agent, atau tool tertentu (memutus nasib orang,
  tidak bisa dibatalkan, atau punya approval di log).
"""
from rdflib import OWL, Literal

from .common import AC, short
from .rules import rule_specs

IRREVERSIBLE = {"external", "delete"}
NO_TARGET = {"agent_affects_person": "agent tidak punya tool yang memutus nasib orang",
             "agent_public": "agent tidak melayani publik",
             "tool_affects_person": "agent tidak punya tool yang memutus nasib orang",
             "tool_irreversible": "agent tidak punya tool yang mengirim keluar atau menghapus data",
             "tool_with_approval": "tidak ada approval di log"}


def canonical(ctx):
    """owl:sameAs dari entity linking: nama di documentation -> tool di code."""
    return dict(ctx.graph("linking").subject_objects(OWL.sameAs))


def _tools_with(ctx, canon, prop, values):
    return sorted({canon.get(t, t) for v in values for ev in ctx.ds.subjects(AC[prop], Literal(v))
                   for t in ctx.ds.objects(ev, AC.about) if t != ctx.agent})


def scope_targets(ctx, canon):
    affecting = _tools_with(ctx, canon, "affectsPerson", [True])
    public = any(ctx.ds.value(ev, AC.about) == ctx.agent for ev in ctx.ds.subjects(AC.servesPublic, Literal(True)))
    return {
        "agent": [ctx.agent],
        "agent_affects_person": [ctx.agent] if affecting else [],
        "agent_public": [ctx.agent] if public else [],
        "tool_affects_person": affecting,
        "tool_irreversible": _tools_with(ctx, canon, "sideEffect", IRREVERSIBLE),
        "tool_with_approval": sorted({t for ev in ctx.graph("log").subjects(AC.approvalsBySystemAccount, None)
                                      for t in ctx.graph("log").objects(ev, AC.about)}),
    }


def _risk_classes(ctx, g, purposes):
    reg = ctx.graph("regulasi")
    risk_classes, why = set(), []
    for purpose in purposes:
        for area in reg.subjects(AC.coversPurpose, purpose):
            for rc in reg.objects(area, AC.impliesRiskClass):
                g.add((ctx.agent, AC.hasRiskClass, rc))
                risk_classes.add(rc)
                why.append(f"{short(ctx, purpose)} -> {short(ctx, area)} -> {short(ctx, rc)}")
    return risk_classes, why


def reason(ctx):
    g = ctx.graph("penalaran")
    purposes = set(ctx.ds.objects(ctx.agent, AC.hasPurpose))
    risk_classes, why = _risk_classes(ctx, g, purposes)
    canon = canonical(ctx)
    targets = scope_targets(ctx, canon)
    applies, not_applied = [], []
    for rule_id, spec in rule_specs(ctx).items():
        rule = AC[rule_id]
        if spec["risk_class"] and not spec["risk_class"] & risk_classes:
            not_applied.append((rule_id, "agent bukan " + " atau ".join(short(ctx, x) for x in spec["risk_class"])))
            continue
        if spec["purpose"] and not spec["purpose"] & purposes:
            not_applied.append((rule_id, "purpose agent bukan " + " atau ".join(short(ctx, p) for p in spec["purpose"])))
            continue
        if not targets[spec["scope"]]:
            not_applied.append((rule_id, NO_TARGET.get(spec["scope"], f"tidak ada target ({spec['scope']})")))
            continue
        for t in targets[spec["scope"]]:
            g.add((rule, AC.appliesTo, t))
            applies.append((rule_id, short(ctx, t)))
    ctx.notes["reasoning"] = {"risk_class": [short(ctx, rc) for rc in risk_classes], "why": why,
                              "applies": applies, "not_applied": not_applied}
    return g
