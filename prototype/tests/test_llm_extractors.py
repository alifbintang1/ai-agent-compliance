"""Tes jalur extractor LLM (code, log, documentation, entity linking) tanpa LLM sungguhan.

    python tests/test_llm_extractors.py

LLM tiruan membaca prompt yang sama dengan yang dikirim ke Claude, lalu menjawab seperti LLM yang sempurna:
jawabannya dibuat dari hasil parser untuk agent kredit. Beberapa kesalahan sengaja ditambahkan supaya
validator teruji:
- code: baris requiresApproval reject_application ditunjuk meleset 2 baris (harus dipindah ke baris 34),
  kutipan karangan, tool yang tidak ada, dan tipe nilai yang salah (harus ditolak);
- log: satu event dengan nama tool yang tidak tertulis di barisnya (harus ditolak).
Yang dicek: compliance risk sama dengan jalur parser, evidence code sama, dan kesalahan tertangkap.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import assess  # noqa: E402
from pipeline import extract_log, link  # noqa: E402
from pipeline.common import AC, short  # noqa: E402
from pipeline.llm import Usage  # noqa: E402

AGENT = HERE.parents[1] / "dataset" / "agent-kredit"
REVIEW = HERE.parent / "review" / "agent-kredit.yaml"
COLLECTED = date(2026, 11, 26)
CLAIMS = json.loads((HERE.parent / "fixtures" / "agent-kredit.doc_claims.json").read_text(encoding="utf-8"))
TOOL_KINDS = {"call", "wait_approval", "approve", "deny"}
OTHER_KINDS = {"stop": "stop", "error": "error", "escalate": "escalation", "escalation": "escalation"}


def files_in_prompt(prompt):
    files, current = {}, None
    for line in prompt.splitlines():
        m = re.match(r"^=== (.+) \(\d+ lines\) ===$", line)
        if m:
            current = files.setdefault(m.group(1), [])
        elif current is not None and re.match(r"^\d+\| ", line):
            current.append(line.split("| ", 1)[1])
        elif current is not None and re.match(r"^\d+\|$", line):
            current.append("")
    return files


def code_values(ctx, ev, prop):
    vals = list(ctx.ds.objects(ev, AC[prop]))
    if prop in ("grantsPermission", "performsOperation"):
        return [str(ctx.ds.value(p, AC.operation)) for p in vals]
    v = vals[0].toPython()
    return v


class FakeLLM:
    name = model = "LLM tiruan (dari hasil parser)"

    def __init__(self, parser_ctx):
        self.usage = Usage()
        self.p = parser_ctx
        self.faults = {}

    def complete(self, task, user, schema, effort=None):
        self.usage.add(task, 0.0, len(user) // 4, 100, 0.0)
        return getattr(self, f"_{task}")(user)

    def _code(self, prompt):
        ctx, files = self.p, files_in_prompt(prompt)
        tools = []
        for name, info in ctx.notes["tools"].items():
            line = next(i for i, x in enumerate(files["agent.yaml"], 1) if f"name: {name}" in x)
            tools.append({"name": name, "description": info["description"], "file": "agent.yaml", "line": line})
        claims, not_found = [], []
        g = ctx.graph("code")
        for ev in g.subjects(AC.about, None):
            src = short(ctx, ctx.ds.value(ev, AC.fromSource))
            about = ctx.ds.value(ev, AC.about)
            about = "agent" if about == ctx.agent else short(ctx, about)
            prop = next(short(ctx, p) for p in g.predicates(ev, None)
                        if short(ctx, p) not in ("about", "fromSource", "location", "confidence", "quote")
                        and p != AC.type and "type" not in str(p))
            if src == "semua-file-code":
                not_found.append({"property": prop, "confidence": 0.7})
                continue
            nums = [int(n) for n in re.findall(r"\d+", str(ctx.ds.value(ev, AC.location) or ""))]
            line = nums[0] if nums else 1
            claim = {"about": about, "property": prop, "value": code_values(ctx, ev, prop), "file": src, "line": line,
                     "quote": files[src][line - 1].strip(), "confidence": float(ctx.ds.value(ev, AC.confidence))}
            if "-" in str(ctx.ds.value(ev, AC.location) or "") and len(nums) == 2:
                claim["end_line"] = nums[1]
            if about == "reject_application" and prop == "requiresApproval":
                claim["line"] += 2  # meleset 2 baris
            claims.append(claim)
        claims += [
            {"about": "agent", "property": "hasInputGuardrail", "value": True, "file": "runtime.py", "line": 5,
             "quote": "validate_input(user_message)", "confidence": 0.9},  # kutipan karangan
            {"about": "delete_all", "property": "sideEffect", "value": "delete", "file": "tools.py", "line": 3,
             "quote": "def", "confidence": 0.9},  # tool tidak ada
            {"about": "agent", "property": "logRetentionDays", "value": "tiga puluh", "file": "agent.yaml",
             "line": 50, "quote": "log_retention_days", "confidence": 0.9},  # tipe salah
        ]
        return {"tools": tools, "claims": claims, "not_found": not_found}

    def _log(self, prompt):
        head = dict(re.findall(r"^(File|Session id to use if the log has none|Date to use if the log lines have no "
                               r"date): (.+)$", prompt, re.M))
        hint, day = head["Session id to use if the log has none"], head["Date to use if the log lines have no date"][:10]
        events = []
        for ln, text in re.findall(r"^(\d+)\| (.*)$", prompt, re.M):
            m = extract_log.RAW_LINE.match(text)
            if not m:
                continue
            kind, rest = m.group(2), m.group(3) or ""
            fields = {k: v.strip('"') for k, v in extract_log.FIELD.findall(rest)}
            if kind in TOOL_KINDS:
                e = {"line": int(ln), "time": m.group(1), "kind": kind, "tool": rest.split()[0]}
                if kind in ("approve", "deny"):
                    e["approver"] = fields.get("by", "")
                if kind == "call" and fields.get("agent_id"):
                    e["agent_id"] = fields["agent_id"]
                events.append(e)
            elif kind in OTHER_KINDS:
                events.append({"line": int(ln), "time": m.group(1), "kind": OTHER_KINDS[kind]})
        if hint == "S-01" and events:  # nama tool tidak tertulis di baris itu
            events.append({"line": events[0]["line"], "time": events[0]["time"], "kind": "call", "tool": "delete_all"})
        return {"sessions": [{"id": hint, "date": day, "events": events}]}

    def _documentation(self, prompt):
        m = re.search(r"^Text from (\S+?)(?: (hlm\. \d+))?:$", prompt, re.M)
        return {"claims": [{k: v for k, v in c.items() if k not in ("file", "location")} for c in CLAIMS
                           if c["file"] == m.group(1) and c.get("location") == m.group(2)]}

    def _linking(self, prompt):
        mentions = re.findall(r"^- (.+)$", prompt.split("Tools:")[0], re.M)
        tools = dict(re.findall(r"^- (\w+): (.*)$", prompt.split("Tools:")[1], re.M))
        links = []
        for mention in mentions:
            tool, conf, _ = link.match(mention, tools)
            links.append({"mention": mention, "tool": tool or "", "confidence": conf, "reason": "tiruan"})
        return {"links": links}


def evidence_set(ctx, graph):
    out = set()
    g = ctx.graph(graph)
    for ev in g.subjects(AC.about, None):
        about = short(ctx, ctx.ds.value(ev, AC.about))
        for p, o in g.predicate_objects(ev):
            name = short(ctx, p)
            if name in ("about", "fromSource", "location", "confidence", "quote") or "type" in str(p):
                continue
            val = short(ctx, ctx.ds.value(o, AC.operation)) if (o, None, None) in ctx.ds and ctx.ds.value(o, AC.operation) else str(o)
            # lokasi dibandingkan dari baris pertama: parser menulis "baris 23, 25", jalur LLM "baris 23"
            first = re.findall(r"\d+", str(ctx.ds.value(ev, AC.location) or ""))[:1]
            out.add((about, name, val, tuple(first)))
    return out


def main():
    parser = assess.run(AGENT, COLLECTED, review_file=REVIEW, quiet=True)
    fake = FakeLLM(parser)
    ctx = assess.run(AGENT, COLLECTED, review_file=REVIEW, quiet=True, llm=fake, extractor="llm")

    key = lambda c: [(r["rule"], r["target"], r.get("pattern"), r["level"], r.get("review")) for r in c.notes["assessment"]]  # noqa: E731
    code = ctx.notes["code"]["llm"]
    moved = [a for a in code["accepted"] if a["moved_from"]]
    reasons = sorted(r["alasan"] for r in code["rejected"])
    log_rejected = [r["alasan"] for r in ctx.notes["log"]["llm"]["rejected"]]
    checks = [
        ("compliance risk sama dengan jalur parser (16)", key(parser) == key(ctx) and len(key(ctx)) == 16),
        ("evidence code sama dengan parser (about, property, nilai, lokasi)",
         evidence_set(parser, "code") == evidence_set(ctx, "code")),
        ("evidence log sama dengan parser", evidence_set(parser, "log") == evidence_set(ctx, "log")),
        ("action di log sama: 4116, dan A-881 di S-07",
         ctx.notes["log"]["actions"] == parser.notes["log"]["actions"] == 4116
         and (ctx.ex["A-881"], AC.inSession, ctx.ex["S-07"]) in ctx.ds),
        ("baris yang meleset dipindah ke agent.yaml baris 34",
         [(a["about"], a["line"], a["moved_from"]) for a in moved] == [("reject_application", 34, 36)]),
        ("kutipan karangan, tool yang tidak ada, dan tipe salah ditolak",
         reasons == ["kutipan tidak ada di file", "tipe nilai salah", "tool tidak ada di daftar tool"]),
        ("event log dengan nama tool yang tidak tertulis ditolak", log_rejected == ["nama tool tidak tertulis di baris itu"]),
        ("entity linking sama", [(x["mention"], x["tool"]) for x in parser.notes["linking"]]
         == [(x["mention"], x["tool"]) for x in ctx.notes["linking"]]),
    ]
    for name, ok in checks:
        print(f"{'LULUS' if ok else 'GAGAL'}  {name}")
    if not checks[1][1]:
        print("  hanya di parser:", sorted(evidence_set(parser, "code") - evidence_set(ctx, "code")))
        print("  hanya di LLM   :", sorted(evidence_set(ctx, "code") - evidence_set(parser, "code")))
    if not checks[0][1]:
        for a, b in zip(key(parser), key(ctx)):
            if a != b:
                print("  beda:", a, "|", b)
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
