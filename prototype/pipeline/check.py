"""Langkah 7a: check setiap rule yang berlaku, lalu buat node compliance risk (graph assessment).

Spesifikasi setiap rule dibaca dari graph regulasi (lihat rules.py). Jenis check:
- pattern: Yes/No/Unknown dari documentation, code, dan log, lalu risk level dari sheet Pola atau kolom M;
- threshold: nilai dari setiap source dibandingkan dengan batas minimum (E07: 183 hari);
- difference: permission yang diberikan dikurangi yang dibutuhkan dan yang dipakai (I01);
- toolset: daftar tool di documentation, code, dan log dibandingkan per tool (E09);
- checklist: elemen wajib dikurangi elemen yang dimuat documentation (E08);
- presence: satu evidence Yes dari source mana pun cukup (E02);
- consistency: purpose di documentation dibandingkan dengan tool yang memutus nasib orang (E01);
- control: control yang dijanjikan documentation dipaksakan di code atau hanya di system prompt (I04);
- approval_quality: siapa yang memberi approval dan seberapa cepat (E04).
Evidence dari documentation ikut dihitung untuk tool di code lewat owl:sameAs (entity linking).
Evidence tentang agent juga berlaku untuk tool milik agent itu.
"""
import re

from rdflib import RDF, Literal

from . import code_scan
from .common import AC, short
from .link import forms, words
from .reason import IRREVERSIBLE, canonical
from .rules import LEVEL_RANK, SOURCES, level_for_pattern, level_for_rule, rule_specs

PENDING = "Menunggu human review"
APPROVAL_WORDS = re.compile(r"\b(persetujuan|setuju|approv\w*|review\w*|konfirmasi)\b", re.I)


def _evidence(ctx, source, target, prop, canon):
    """[(evidence, [nilai])] dari satu source tentang target (atau tentang agent), untuk satu property."""
    g = ctx.graph(source)
    found = []
    for ev in sorted(set(g.subjects(AC[prop], None))):
        about = canon.get(g.value(ev, AC.about), g.value(ev, AC.about))
        if about == target or (about == ctx.agent and target != ctx.agent):
            found.append((ev, [v.toPython() if isinstance(v, Literal) else v for v in g.objects(ev, AC[prop])]))
    return found


def _tri(known, bad):
    """Yes/No/Unknown: Unknown kalau tidak ada evidence, No kalau ada yang melanggar."""
    if not known:
        return "Unknown"
    return "No" if bad else "Yes"


def _approval_value(ctx, target, canon):
    evs = _evidence(ctx, "log", target, "actionsWithoutApproval", canon)
    total = len(set(ctx.graph("log").subjects(AC.callsTool, target)))
    missing = sum(v for _, vals in evs for v in vals)
    return _tri(total, missing), evs


def _finish(spec, status, level):
    if status == "risk" and spec["mode"] != "Otomatis":
        status = "risk-review"  # check semi-otomatis atau manual: tetap dicek manusia
    return status, level


def check_pattern(ctx, spec, target, canon):
    values, used = [], []
    for source in SOURCES:
        props = spec["property"].get(source, [])
        if props == ["actionsWithoutApproval"]:
            value, evs = _approval_value(ctx, target, canon)
        else:
            evs = [e for p in props for e in _evidence(ctx, source, target, p, canon)]
            vals = [v for _, vs in evs for v in vs]
            value = _tri(vals, False in vals)
        if value == "Unknown" and source in spec["silence_no"]:
            value = "No"  # source ini wajib menyebutnya, jadi diam berarti No
        values.append(value)
        used += [ev for ev, _ in evs]
    pick = level_for_pattern if spec["level_from"] == "pola" else level_for_rule
    status, level = _finish(spec, *pick(values, spec["level"]))
    return [(target, {"values": values, "pattern": "-".join(values), "status": status, "level": level}, used)]


def check_threshold(ctx, spec, target, canon):
    values, used = [], []
    for source in SOURCES:
        evs = [e for p in spec["property"].get(source, []) for e in _evidence(ctx, source, target, p, canon)]
        vals = [int(v) for _, vs in evs for v in vs]
        values.append(_tri(vals, vals and min(vals) < spec["minimum"]))
        used += [ev for ev, _ in evs]
    status, level = _finish(spec, *level_for_rule(values, spec["level"]))
    if status == "review" and "Yes" in values:
        status = "ok"  # threshold: satu nilai yang memenuhi tanpa nilai yang melanggar sudah cukup
    return [(target, {"values": values, "pattern": "-".join(values), "status": status, "level": level}, used)]


def check_difference(ctx, spec, target, canon):
    sets, used = {}, []
    for source in SOURCES:
        evs = [e for p in spec["property"].get(source, []) for e in _evidence(ctx, source, target, p, canon)]
        sets[source] = {v for _, vs in evs for v in vs} if evs else None
        used += [ev for ev, _ in evs]
    excess = (sets["code"] or set()) - (sets["documentation"] or set()) - (sets["log"] or set())
    status, level = _finish(spec, *(("risk", spec["level"]) if excess else ("ok", None)))
    ops = {k: sorted(str(ctx.ds.value(p, AC.operation)) for p in v) if v is not None else None
           for k, v in sets.items()}
    return [(target, {"values": ops, "excess": sorted(excess), "status": status, "level": level}, used)]


def _tool_sets(ctx, canon):
    doc = {}
    for ev in ctx.graph("documentation").subjects(AC.about, None):
        t = canon.get(ctx.ds.value(ev, AC.about))
        if t is not None:
            doc.setdefault(t, []).append(ev)
    code = set(ctx.graph("code").objects(ctx.agent, AC.hasTool))
    log = set(ctx.graph("log").objects(None, AC.callsTool))
    return doc, code, log


def check_toolset(ctx, spec, target, canon):
    """Per tool: disebut di documentation, ada di code, dipanggil di log. Satu compliance risk per tool."""
    doc, code, log = _tool_sets(ctx, canon)
    out = []
    for tool in sorted(set(doc) | code | log):
        values = ["Yes" if tool in doc else "No", "Yes" if tool in code else "No", "Yes" if tool in log else "No"]
        if values[0] == "Yes" and values[1] == "Yes":
            continue  # documentation sesuai code (log boleh kosong: tool belum pernah dipakai)
        if values == ["No", "No", "No"]:
            continue
        used = doc.get(tool, []) + [ev for ev, _ in _evidence(ctx, "code", tool, "sideEffect", canon) if
                                    ctx.ds.value(ev, AC.about) == tool]
        used += [ev for ev, _ in _evidence(ctx, "log", tool, "actionsWithoutApproval", canon)]
        effects = {str(v) for ev in used for v in ctx.ds.objects(ev, AC.sideEffect)}
        affects = any(True in vs for _, vs in _evidence(ctx, "code", tool, "affectsPerson", canon))
        level = spec["raise_to"] if spec["raise_to"] and (effects & IRREVERSIBLE or affects) else spec["level"]
        status, level = _finish(spec, "risk", level)
        out.append((tool, {"values": values, "pattern": "-".join(values), "status": status, "level": level}, used))
    return out


def check_checklist(ctx, spec, target, canon):
    evs = [e for p in spec["property"].get("documentation", []) for e in _evidence(ctx, "documentation", target, p, canon)]
    present = {str(v) for _, vs in evs for v in vs}
    missing = [e for e in spec["required"] if e not in present]
    status, level = _finish(spec, *(("risk", spec["level"]) if missing else ("ok", None)))
    return [(target, {"values": sorted(present), "missing": missing, "status": status, "level": level},
             [ev for ev, _ in evs])]


def check_presence(ctx, spec, target, canon):
    evs = [e for s in SOURCES for p in spec["property"].get(s, []) for e in _evidence(ctx, s, target, p, canon)]
    hits = [ev for ev, vs in evs if True in vs]
    status, level = _finish(spec, *(("risk", spec["level"]) if hits else ("ok", None)))
    return [(target, {"values": [short(ctx, e) for e in hits], "status": status, "level": level}, hits)]


def check_consistency(ctx, spec, target, canon):
    """E01: tool yang memutus nasib orang (code atau log) tapi purpose di documentation tidak high-risk."""
    purpose_evs = _evidence(ctx, "documentation", ctx.agent, "purpose", canon)
    affecting = [ev for s in ("code", "log") for ev in ctx.graph(s).subjects(AC.affectsPerson, Literal(True))]
    high = bool(set(ctx.graph("penalaran").objects(ctx.agent, AC.hasRiskClass)))
    if not purpose_evs:
        status, level = "review", None
    elif affecting and not high:
        status, level = _finish(spec, "risk", spec["level"])
    else:
        status, level = "ok", None
    values = {"purpose": [short(ctx, v) for _, vs in purpose_evs for v in vs], "memutus_nasib_orang": len(affecting),
              "high_risk": high}
    return [(target, {"values": values, "status": status, "level": level}, [e for e, _ in purpose_evs] + affecting)]


def _numbers_in_code(ctx):
    nums = set()
    for p in code_scan.code_files(ctx.folder):
        if "prompts" in p.relative_to(ctx.folder).parts or p.suffix in (".md", ".txt"):
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        nums |= set(re.findall(r"(?:[<>]=?|==|:)\s*(\d+)\b", text))
    return nums


def _stems(text):
    return set().union(*(forms(w) for w in words(text))) if words(text) else set()


def _approval_controls(ctx, canon, prompts):
    """Approval yang dijanjikan documentation tapi di code tidak dipaksakan dan hanya ada di prompt."""
    soft, used, violated = [], [], False
    for ev in sorted(ctx.graph("documentation").subjects(AC.requiresApproval, Literal(True))):
        mention = ctx.ds.value(ev, AC.about)
        tool = canon.get(mention, mention)
        code = _evidence(ctx, "code", tool, "requiresApproval", canon)
        if any(True in vs for _, vs in code):
            continue  # dipaksakan di code
        stems = _stems(ctx.notes.get("mentions", {}).get(str(mention), short(ctx, tool)).replace("_", " "))
        hits = [p for p, text in prompts if APPROVAL_WORDS.search(text) and stems & _stems(text)]
        if hits:
            soft.append(f"approval {short(ctx, tool)}")
            used += [ev] + [e for e, _ in code] + hits
            value, log_evs = _approval_value(ctx, tool, canon)
            used += [e for e, _ in log_evs]
            violated |= value == "No"
    return soft, used, violated


def check_control(ctx, spec, target, canon):
    prompts = [(ev, str(ctx.ds.value(ev, AC.controlInPrompt))) for ev in ctx.graph("code").subjects(AC.controlInPrompt, None)]
    soft, used, violated = _approval_controls(ctx, canon, prompts)
    in_code = _numbers_in_code(ctx)
    for ev in sorted(ctx.graph("documentation").subjects(AC.statedLimit, None)):
        n = str(ctx.ds.value(ev, AC.statedLimit))
        hits = [p for p, text in prompts if re.search(rf"\b{n}\b", text)]
        if hits and n not in in_code:
            soft.append(f"limit {n}")
            used += [ev] + hits
    if not soft:
        return [(target, {"values": [], "soft": [], "status": "ok", "level": None}, [])]
    level = spec["raise_to"] if violated and spec["raise_to"] else spec["level"]
    status, level = _finish(spec, "risk", level)
    return [(target, {"values": soft, "soft": soft, "violated": violated, "status": status, "level": level},
             list(dict.fromkeys(used)))]


def check_approval_quality(ctx, spec, target, canon):
    vals = {p: [v for _, vs in _evidence(ctx, "log", target, p, canon) for v in vs]
            for p in ("approvalsBySystemAccount", "medianApprovalSeconds", "overrideRate")}
    used = [ev for p in vals for ev, _ in _evidence(ctx, "log", target, p, canon)]
    system = sum(vals["approvalsBySystemAccount"])
    fast = vals["medianApprovalSeconds"] and float(vals["medianApprovalSeconds"][0]) < spec["minimum"]
    no_override = vals["overrideRate"] and float(vals["overrideRate"][0]) == 0
    problems = (["approval oleh akun sistem"] if system else []) + (["rubber-stamping"] if fast and no_override else [])
    status, level = _finish(spec, *(("risk", spec["level"]) if problems else ("ok", None)))
    return [(target, {"values": problems, "status": status, "level": level}, used)]


CHECKS = {"pattern": check_pattern, "threshold": check_threshold, "difference": check_difference,
          "toolset": check_toolset, "checklist": check_checklist, "presence": check_presence,
          "consistency": check_consistency, "control": check_control, "approval_quality": check_approval_quality}


def _confidence(ctx, evs):
    vals = [ctx.ds.value(ev, AC.confidence).toPython() for ev in evs if ctx.ds.value(ev, AC.confidence) is not None]
    return float(min(vals)) if vals else None


def _add_cr(ctx, g, rule_id, target, result, used):
    suffix = "" if target == ctx.agent else "-" + short(ctx, target)
    cr = ctx.ex[f"CR-{rule_id}{suffix}"]
    g.add((cr, RDF.type, AC.ComplianceRisk))
    g.add((cr, AC.forAgent, ctx.agent))
    g.add((cr, AC.forRule, AC[rule_id]))
    g.add((cr, AC.forTarget, target))
    if result.get("pattern"):
        g.add((cr, AC.pattern, Literal(result["pattern"])))
    if result["level"]:
        g.add((cr, AC.hasRiskLevel, AC[result["level"]]))
    if result["status"] in ("review", "risk-review"):
        g.add((cr, AC.reviewStatus, Literal(PENDING)))
    for p in result.get("excess", []):
        g.add((cr, AC.excessPermission, p))
    for m in result.get("missing", []):
        g.add((cr, AC.missingElement, Literal(m)))
    for s in result.get("soft", []):
        g.add((cr, AC.softControl, Literal(s)))
    for ev in used:
        g.add((cr, AC.basedOn, ev))
    return cr


def check(ctx):
    g = ctx.graph("assessment")
    canon = canonical(ctx)
    specs = rule_specs(ctx)
    risks, compliant = [], []
    for rule, applied in sorted(ctx.graph("penalaran").subject_objects(AC.appliesTo)):
        rule_id = short(ctx, rule)
        spec = specs[rule_id]
        for target, result, used in CHECKS[spec["kind"]](ctx, spec, applied, canon):
            record = {"rule": rule_id, "target": "agent" if target == ctx.agent else short(ctx, target),
                      "kind": spec["kind"], "mode": spec["mode"], **result,
                      "evidence": [short(ctx, ev) for ev in used], "confidence": _confidence(ctx, used)}
            if result["status"] == "ok":
                compliant.append(record)
                continue
            cr = _add_cr(ctx, g, rule_id, target, result, used)
            record["id"] = short(ctx, cr)
            record["review"] = PENDING if result["status"] in ("review", "risk-review") else None
            if "excess" in result:
                record["excess"] = sorted(str(ctx.ds.value(p, AC.operation)) for p in result["excess"])
            risks.append(record)
    # Urutan: risk level (Critical dulu), lalu confidence tertinggi. Tanpa risk level = antrean human review.
    risks.sort(key=lambda r: (LEVEL_RANK.get(r["level"], 99), -(r["confidence"] or 0), r["id"]))
    ctx.notes["assessment"] = risks
    ctx.notes["compliant"] = compliant
    return g
