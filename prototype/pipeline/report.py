"""Langkah 7c: laporan. Menulis kg.trig, laporan.md (untuk dibaca), dan ringkasan.json (untuk script lain)."""
import json
from datetime import date

from rdflib import RDF, URIRef

from .common import AC, ALL_GRAPHS, short

SKIP = {RDF.type, AC.about, AC.fromSource, AC.location, AC.confidence, AC.fromReview, AC.quote}
SOURCE_NAME = {"documentation": "documentation", "code": "code", "log": "log", "assessment": "human review"}


def _value(ctx, o):
    if isinstance(o, URIRef):
        op = ctx.ds.value(o, AC.operation)
        return str(op) if op is not None else short(ctx, o)
    return str(o.toPython()).lower() if isinstance(o.toPython(), bool) else str(o)


def describe(ctx, ev_name):
    """Satu evidence dalam bentuk yang bisa dibaca: source, file, lokasi, isi, confidence, kutipan."""
    ev = ctx.ex[ev_name]
    graph = next(n for n in SOURCE_NAME if (ev, RDF.type, AC.Evidence) in ctx.graph(n))
    g = ctx.graph(graph)
    props = {}
    for p, o in g.predicate_objects(ev):
        if p not in SKIP:
            props.setdefault(short(ctx, p), []).append(_value(ctx, o))
    src = g.value(ev, AC.fromSource)
    conf = g.value(ev, AC.confidence)
    quote = g.value(ev, AC.quote)
    return {"id": ev_name, "source": SOURCE_NAME[graph],
            "file": short(ctx, src) if src is not None else "reviewer",
            "location": str(g.value(ev, AC.location) or ""), "about": short(ctx, g.value(ev, AC.about)),
            "fakta": "; ".join(f"{k} = {', '.join(sorted(v))}" for k, v in props.items()),
            "confidence": float(conf.toPython()) if conf is not None else None,
            "quote": str(quote) if quote is not None else None}


def _num(x):
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",") if x is not None else "-"


def result_text(r):
    """Hasil check dalam satu baris, sesuai jenis check."""
    kind = r["kind"]
    if kind == "difference":
        return "berlebih: " + ", ".join(r["excess"])
    if kind == "checklist":
        return "tidak ada: " + ", ".join(r["missing"])
    if kind == "control":
        return "hanya di prompt: " + ", ".join(r["soft"])
    if kind in ("presence", "approval_quality"):
        return ", ".join(map(str, r["values"])) or "-"
    if kind == "consistency":
        return f"purpose {', '.join(r['values']['purpose']) or '-'}"
    return r["pattern"]


def _detail_lines(r):
    kind, v = r["kind"], r["values"]
    if kind == "difference":
        return [f"- Permission diberikan (code): {', '.join(v['code'] or ['-'])}; dibutuhkan (documentation): "
                f"{', '.join(v['documentation'] or ['-'])}; dipakai (log): {', '.join(v['log'] or ['-'])}. "
                f"Berlebih: {', '.join(r['excess'])}."]
    if kind == "checklist":
        return [f"- Elemen yang dimuat documentation: {', '.join(v) or '-'}. Tidak ada: {', '.join(r['missing'])}."]
    if kind == "control":
        extra = " Control approval terbukti dilanggar di log, jadi risk level dinaikkan." if r.get("violated") else ""
        return [f"- Control yang hanya ada di system prompt, tidak di code: {', '.join(r['soft'])}.{extra}"]
    if kind in ("pattern", "threshold", "toolset"):
        return ["- Hasil per source: " + ", ".join(f"{s} {x}" for s, x in zip(("documentation", "code", "log"), v))]
    return [f"- Hasil: {v}"]


def _cr_section(ctx, i, r):
    reg = ctx.graph("regulasi")
    rule = AC[r["rule"]]
    lines = ["", f"### {i}. {r['id']}", "",
             f"- Rule: {r['rule']} ({reg.value(rule, AC.fromFramework).split('#')[-1]} {reg.value(rule, AC.article)}). "
             f"Check ({r['kind']}): {reg.value(rule, AC.checks)}.",
             f"- Target: {r['target']}"]
    lines += _detail_lines(r)
    lines.append(f"- Risk level: {r['level'] or 'belum ada (human review)'}; confidence {_num(r['confidence'])} "
                 "(dari evidence paling lemah)")
    if r.get("review"):
        lines.append(f"- Status review: {r['review']}")
    lines.append("- Evidence:" if r["evidence_detail"] else "- Evidence: tidak ada di source mana pun.")
    for e in r["evidence_detail"]:
        where = f"{e['file']} {e['location']}".strip()
        quote = f" Kutipan: \"{e['quote']}\"" if e["quote"] else ""
        lines.append(f"  - {e['source']}: {where}. {e['about']}: {e['fakta']} "
                     f"(confidence {_num(e['confidence'])}).{quote}")
    return lines


def write_markdown(ctx, out, summary):
    doc = summary["documentation"]
    lines = [f"# Laporan compliance risk: {ctx.name}", "",
             f"Dibuat prototype pada {date.today().isoformat()}. Source dikumpulkan {ctx.collected}.",
             f"Code dibaca dengan: {summary['code'].get('adapter')}. Log: {summary['log'].get('form')}. "
             f"Documentation dibaca dengan: {doc['llm']}.", "",
             "## Daftar compliance risk", "",
             "| No | Compliance risk | Hasil check | Risk level dan status |", "|---|---|---|---|"]
    for i, r in enumerate(summary["assessment"], start=1):
        status = r["level"] or "belum ada"
        if r.get("review"):
            status += f" ({r['review']})"
        lines.append(f"| {i} | {r['id']}: {r['rule']} pada {r['target']} | {result_text(r)} | {status} |")
    if summary["compliant"]:
        lines += ["", "Rule yang berlaku tapi tidak menghasilkan compliance risk: "
                  + ", ".join(f"{r['rule']} ({r['target']})" for r in summary["compliant"]) + "."]
    rs = summary["reasoning"]
    if rs.get("not_applied"):
        lines += ["", "Rule yang tidak berlaku: " + "; ".join(f"{a} ({b})" for a, b in rs["not_applied"]) + "."]
    lines += ["", "Urutan: risk level dulu (Critical paling atas), lalu confidence tertinggi. "
              "Compliance risk tanpa risk level masuk antrean human review. Rule dengan mode cek semi-otomatis "
              "atau manual tetap masuk antrean human review walaupun punya risk level."]
    for i, r in enumerate(summary["assessment"], start=1):
        lines += _cr_section(ctx, i, r)
    lines += ["", "## Penalaran", "",
              f"- Risk class: {', '.join(rs['risk_class']) or '-'} ({'; '.join(rs['why']) or 'purpose tidak ditemukan'})",
              "- Rule yang berlaku: " + ", ".join(f"{a} untuk {b}" for a, b in rs["applies"]), "",
              "## Entity linking", ""]
    lines += [f"- \"{x['mention']}\" (documentation) = {x['tool'] or 'tidak ditemukan'} "
              f"(confidence {_num(x['confidence'])}{'; ' + ', '.join(x['cocok']) if x['cocok'] else ''})"
              for x in summary["linking"]] or ["- Tidak ada nama tool dari documentation."]
    lg = summary["log"]
    lines += ["", "## Isi KG", "", "| Bagian KG | Isi |", "|---|---|"]
    for name, info in summary["graphs"].items():
        lines.append(f"| {name} | {info['triples']} triple, {info['evidence']} evidence |")
    if lg.get("form"):
        lines += ["", f"Log: {lg['form']}, {lg['sessions']} sesi ({lg['span']}), {lg['actions']} action, "
                  f"{lg['approvals']} approval, {lg['stop_events']} event stop, {lg.get('errors', 0)} error. "
                  f"Entri tertua: {lg['oldest']}."]
    lines += [f"Documentation: {doc['chunks']} bagian dibaca, {len(doc['accepted'])} klaim diterima, "
              f"{len(doc['rejected'])} ditolak validator."]
    code_llm, log_llm = summary["code"].get("llm"), (lg.get("llm") or {})
    if code_llm:
        moved = sum(1 for a in code_llm["accepted"] if a.get("moved_from"))
        lines.append(f"Code (LLM): {len(code_llm['accepted'])} klaim diterima ({moved} dipindah ke baris yang "
                     f"benar), {len(code_llm['rejected'])} ditolak, {len(code_llm['not_found'])} property tidak "
                     "ditemukan di seluruh code.")
    if log_llm:
        lines.append(f"Log (LLM): {log_llm['files']} file, {log_llm['events']} event diterima, "
                     f"{len(log_llm['rejected'])} ditolak.")
    for task, u in (summary.get("llm") or {}).get("per_task", {}).items():
        cost = f"{u['cost_usd']:.4f} USD" if u["cost_usd"] is not None else "biaya -"
        lines.append(f"LLM untuk {task}: {u['calls']} panggilan ({u['cached']} dari rekaman), {u['seconds']} detik, "
                     f"{u['prompt_tokens']} token input, {u['completion_tokens']} token output, {cost}.")
    sh = summary.get("shacl", {})
    if sh:
        ex, kg = sh.get("extraction", {}), sh.get("kg", {})
        lines.append(f"SHACL: sebelum check {len(ex.get('violations', []))} pelanggaran shape "
                     f"({len(ex.get('removed_evidence', []))} evidence dibuang); KG akhir "
                     f"{'sesuai shape' if kg.get('conforms') else str(len(kg.get('violations', []))) + ' pelanggaran'}.")
    lines += ["", "## Catatan", ""] + [f"- {n}" for n in summary["catatan"]]
    (out / "laporan.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def _notes(ctx):
    notes = ["Documentation dibaca stub, belum LLM: klaimnya ditulis tangan (fixtures/), tapi kutipannya tetap "
             "dicek ke file asli."] if ctx.notes["documentation"]["llm"].startswith("stub") else []
    notes += [
        "Spesifikasi check dibaca dari graph regulasi (kg/regulasi_v1.ttl, dari kg/check_spec.yaml).",
        "max_steps di code tidak dihitung sebagai mekanisme stop (sesuai proposal untuk E05).",
    ]
    if ctx.notes.get("code", {}).get("llm"):
        notes.append("Code, log, dan entity linking dibaca LLM (" + ctx.notes["llm"]["name"] + "). Evidence dari "
                     "'semua-file-code' artinya LLM membaca seluruh code dan tidak menemukan hal itu.")
    else:
        notes.append("Evidence dari file 'semua-file-code' artinya hal itu dicari di seluruh code dengan pola kata "
                     "dan tidak ditemukan (confidence 0,7).")
    if ctx.notes.get("database_user"):
        notes.append(f"Akun database agent: {ctx.notes['database_user']}.")
    missing = ctx.notes.get("log", {}).get("tools_not_in_log")
    if missing:
        notes.append("Tool di code yang tidak pernah muncul di log: " + ", ".join(missing) + ".")
    return notes


def write(ctx, out):
    out.mkdir(parents=True, exist_ok=True)
    ctx.ds.serialize(destination=str(out / "kg.trig"), format="trig")
    for r in ctx.notes.get("assessment", []):
        r["evidence_detail"] = [describe(ctx, ev) for ev in r["evidence"]]
    graphs = {}
    for name in ALL_GRAPHS:
        g = ctx.graph(name)
        graphs[name] = {"triples": len(g), "evidence": len(set(g.subjects(RDF.type, AC.Evidence)))}
    log = {k: v for k, v in ctx.notes.get("log", {}).items() if k != "per_tool"}
    summary = {"agent": ctx.name, "collected": str(ctx.collected), "graphs": graphs,
               "assessment": ctx.notes.get("assessment", []), "compliant": ctx.notes.get("compliant", []),
               "reasoning": ctx.notes.get("reasoning", {}), "linking": ctx.notes.get("linking", []),
               "documentation": ctx.notes.get("documentation", {}), "code": ctx.notes.get("code", {}), "log": log,
               "log_per_tool": ctx.notes.get("log", {}).get("per_tool", {}),
               "tool_operations": {t: v["operations"] for t, v in ctx.notes.get("tool_operations", {}).items()},
               "shacl": ctx.notes.get("shacl", {}), "timing": ctx.notes.get("timing", {}),
               "review": ctx.notes.get("review"), "llm": ctx.notes.get("llm"), "catatan": _notes(ctx)}
    (out / "ringkasan.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str),
                                        encoding="utf-8", newline="\n")
    write_markdown(ctx, out, summary)
    return summary
