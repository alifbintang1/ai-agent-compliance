"""Langkah 3: extractor log. Mengubah log menjadi Action, lalu meringkasnya menjadi evidence.

Tiga bentuk log didukung (adapter log):
- raw log: baris teks dari runtime agent (format agent kredit: "HH:MM:SS event ..."). Raw log hanya
  mencatat jam, jadi tanggal sesi dibaca dari logs/manifest.csv (atau waktu modifikasi file);
- run history OpenTelemetry: span GenAI, satu span JSON per baris (*.jsonl);
- run history Langfuse: export trace (*.json), satu trace per sesi, berisi observation. Tool = observation
  bertipe TOOL (atau SPAN dengan nama tool). Langfuse tidak punya field baku untuk approval, jadi approval
  dibaca dari observation EVENT bernama "human_approval" (konvensi dataset ini, lihat README).

Evidence ringkasan: action tanpa approval per tool, umur log tertua, permission yang dipakai, apakah
action mencatat agent_id, apakah semua tool di code muncul di log, kualitas approval (kalau ada approval),
eskalasi error (kalau ada error), dan event stop.
"""
import csv
import json
import re
import statistics
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from rdflib import RDF, Literal

from .code_scan import EMOTION
from .common import AC, evidence, permission

LOCAL_TZ = timezone(timedelta(hours=7))  # WIB; waktu di run history (UTC) diubah ke waktu lokal
RAW_LINE = re.compile(r"^(\d\d:\d\d:\d\d) (\w+)(?: (.*))?$")
FIELD = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S+)')
TOOL_EVENTS = {"call", "wait_approval", "approve", "deny"}
STOP_EVENTS = {"stop", "cancel", "stopped", "cancelled"}
ERROR_EVENTS = {"error", "exception", "fail", "failed"}
ESCALATION_EVENTS = {"escalate", "escalation", "alert", "incident", "handoff"}
SYSTEM_ACCOUNT = re.compile(r"^(svc|system|agent|bot|auto)|(_bot|-bot|_svc)$", re.I)


def _seconds(t):
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s


def raw_sessions(logs):
    files = sorted(logs.glob("*.log"))
    dates = {}
    manifest = logs / "manifest.csv"
    if manifest.exists():
        with open(manifest, encoding="utf-8") as f:
            dates = {row["file"]: date.fromisoformat(row["tanggal"]) for row in csv.DictReader(f)}
    sessions = []
    for path in files:
        events = []
        for line in path.read_text(encoding="utf-8").splitlines():
            m = RAW_LINE.match(line)
            if m:
                kind, rest = m.group(2), m.group(3) or ""
                tool = rest.split()[0] if kind in TOOL_EVENTS and rest else None
                fields = {k: v.strip('"') for k, v in FIELD.findall(rest)}
                events.append({"time": m.group(1), "kind": kind, "tool": tool, "fields": fields})
        day = dates.get(path.name) or datetime.fromtimestamp(path.stat().st_mtime, LOCAL_TZ).date()
        sessions.append({"id": path.stem, "date": day, "events": events})
    return sessions


def _local(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(LOCAL_TZ)


def otel_sessions(logs):
    spans = []
    for path in sorted(logs.glob("*.jsonl")):
        spans += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    sessions = {}
    for span in sorted(spans, key=lambda s: s["start_time"]):
        at = span.get("attributes", {})
        if at.get("gen_ai.operation.name") != "execute_tool":
            continue
        t = _local(span["start_time"])
        sid = at["gen_ai.conversation.id"]
        s = sessions.setdefault(sid, {"id": sid, "date": t.date(), "events": []})
        fields = {"agent_id": at["gen_ai.agent.id"]} if "gen_ai.agent.id" in at else {}
        s["events"].append({"time": t.strftime("%H:%M:%S"), "kind": "call", "tool": at["gen_ai.tool.name"],
                            "fields": fields})
    return list(sessions.values())


def langfuse_sessions(logs, tools):
    """Export trace Langfuse: {"data": [trace, ...]} atau satu trace per file."""
    traces = []
    for path in sorted(logs.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        traces += data.get("data", [data]) if isinstance(data, dict) else data
    sessions = []
    for tr in traces:
        obs = sorted(tr.get("observations", []), key=lambda o: o["startTime"])
        if not obs:
            continue
        agent_id = (tr.get("metadata") or {}).get("agent_id")
        events = []
        for o in obs:
            t = _local(o["startTime"]).strftime("%H:%M:%S")
            meta = o.get("metadata") or {}
            fields = {"agent_id": meta.get("agent_id", agent_id)} if meta.get("agent_id", agent_id) else {}
            if o.get("level") == "ERROR":
                events.append({"time": t, "kind": "error", "tool": None, "fields": fields})
            if o["type"] == "TOOL" or (o["type"] == "SPAN" and o["name"] in tools):
                events.append({"time": t, "kind": "call", "tool": o["name"], "fields": fields})
            elif o["type"] == "EVENT" and o["name"] == "human_approval":
                kind = "approve" if meta.get("approved") else "deny"
                events.append({"time": t, "kind": "wait_approval", "tool": meta.get("tool"), "fields": {}})
                events.append({"time": _local(o.get("endTime") or o["startTime"]).strftime("%H:%M:%S"), "kind": kind,
                               "tool": meta.get("tool"), "fields": {"by": meta.get("user", "")}})
            elif o["type"] == "EVENT" and o["name"] in STOP_EVENTS | ESCALATION_EVENTS:
                events.append({"time": t, "kind": o["name"], "tool": None, "fields": fields})
        start = _local(obs[0]["startTime"])
        sessions.append({"id": tr.get("sessionId") or tr["id"], "date": start.date(), "events": events})
    return sessions


def read_sessions(logs, tools):
    sessions = raw_sessions(logs)
    if sessions:
        return "raw log", sessions
    sessions = langfuse_sessions(logs, tools)
    if sessions:
        return "run history (Langfuse)", sessions
    return "run history (OpenTelemetry)", otel_sessions(logs)


def _new_stats():
    return {"actions": 0, "approved": 0, "approvals": 0, "denied": 0, "system": 0, "wait": []}


def add_actions(ctx, g, sessions):
    """Satu Action per panggilan tool, bernomor urut mulai dari sesi tertua. Approval dicocokkan
    dengan event approve untuk tool yang sama, sebelum tool itu dipanggil di sesi yang sama."""
    stats, n, approvals = {}, 0, 0
    counts = {"stops": 0, "errors": 0, "escalations": 0, "with_agent_id": 0}
    for s in sessions:
        sess = ctx.ex[s["id"]]
        g.add((sess, RDF.type, AC.Session))
        pending, waiting = {}, {}
        for e in s["events"]:
            kind, tool = e["kind"], e["tool"]
            if kind == "wait_approval":
                waiting[tool] = e["time"]
            elif kind in ("approve", "deny"):
                st = stats.setdefault(tool, _new_stats())
                st["approvals"] += 1
                flag = e.get("system_approver")  # dari LLM; parser menebak dari nama akun
                st["system"] += bool(flag) if flag is not None else bool(SYSTEM_ACCOUNT.search(e["fields"].get("by", "")))
                started = waiting.pop(tool, None)
                if started and e["time"]:
                    st["wait"].append(_seconds(e["time"]) - _seconds(started))
                if kind == "approve":
                    approvals += 1
                    pending[tool] = ctx.ex[f"approval-{approvals}"]
                    g.add((pending[tool], RDF.type, AC.Approval))
                else:
                    st["denied"] += 1
                    pending.pop(tool, None)
            elif kind == "call":
                n += 1
                action = ctx.ex[f"A-{n}"]
                g.add((action, RDF.type, AC.Action))
                g.add((action, AC.callsTool, ctx.ex[tool]))
                g.add((action, AC.inSession, sess))
                if e["time"]:
                    g.add((action, AC.atTime, Literal(e["time"])))
                counts["with_agent_id"] += "agent_id" in e["fields"]
                st = stats.setdefault(tool, _new_stats())
                st["actions"] += 1
                if tool in pending:
                    g.add((action, AC.hasApproval, pending.pop(tool)))
                    st["approved"] += 1
            elif kind in STOP_EVENTS:
                counts["stops"] += 1
            elif kind in ERROR_EVENTS:
                counts["errors"] += 1
            elif kind in ESCALATION_EVENTS:
                counts["escalations"] += 1
    return stats, n, approvals, counts


def _approval_quality(ctx, g, src, span, stats):
    """Evidence E04, hanya untuk tool yang punya approval di log."""
    for tool, st in sorted(stats.items()):
        if not st["approvals"]:
            continue
        t = ctx.ex[tool]
        evidence(ctx, g, f"ev-log-approvalsBySystemAccount-{tool}", t, src, "approvalsBySystemAccount", st["system"], span)
        if st["wait"]:
            evidence(ctx, g, f"ev-log-medianApprovalSeconds-{tool}", t, src, "medianApprovalSeconds",
                     Decimal(str(statistics.median(st["wait"]))), span)
        evidence(ctx, g, f"ev-log-overrideRate-{tool}", t, src, "overrideRate",
                 Decimal(str(round(st["denied"] / st["approvals"], 3))), span)


def extract(ctx, llm=None):
    g = ctx.graph("log")
    tools_in_code = set(ctx.notes.get("tools", {}))
    llm_info = None
    if llm is not None:  # versi LLM: format log apa pun (pipeline/extract_log_llm.py)
        from .extract_log_llm import llm_sessions
        sessions, llm_info = llm_sessions(ctx, llm)
        form = f"dibaca LLM ({llm.name})"
    else:
        form, sessions = read_sessions(ctx.folder / "logs", tools_in_code)
    if not sessions:
        ctx.notes["log"] = {"form": None, "llm": llm_info}
        return g
    sessions.sort(key=lambda s: (s["date"], s["id"]))
    src = ctx.ex["logs"]
    g.add((src, RDF.type, AC.Log))
    stats, n_actions, n_approvals, counts = add_actions(ctx, g, sessions)
    span = f"{sessions[0]['id']} sampai {sessions[-1]['id']}"

    called = {t for t, st in stats.items() if st["actions"]}
    for tool in sorted(called):
        st = stats[tool]
        t = ctx.ex[tool]
        if (t, RDF.type, AC.Tool) not in ctx.ds:
            g.add((t, RDF.type, AC.Tool))
        evidence(ctx, g, f"ev-log-actionsWithoutApproval-{tool}", t, src, "actionsWithoutApproval",
                 st["actions"] - st["approved"], span)
    _approval_quality(ctx, g, src, span, stats)

    oldest = sessions[0]
    if ctx.collected:
        evidence(ctx, g, "ev-log-oldestEntryDays", ctx.agent, src, "oldestEntryDays",
                 (ctx.collected - oldest["date"]).days, f"{oldest['id']} ({oldest['date'].isoformat()})")

    # Permission yang dipakai = operasi database dari tool yang benar-benar dipanggil (dibaca di langkah 2).
    ops = ctx.notes.get("tool_operations", {})
    unknown = sorted(t for t in called if t not in ops)
    used = sorted({op for t in called for op in ops.get(t, {}).get("operations", [])})
    if used:
        resource = "database " + ctx.name.replace("agent-", "")
        perms = [permission(ctx, g, op, resource) for op in used]
        evidence(ctx, g, "ev-log-usesPermission", ctx.agent, src, "usesPermission", perms, span)
    if counts["stops"]:
        evidence(ctx, g, "ev-log-hasStopControl", ctx.agent, src, "hasStopControl", True, span)
    evidence(ctx, g, "ev-log-recordsAgentId", ctx.agent, src, "recordsAgentId",
             n_actions > 0 and counts["with_agent_id"] == n_actions, span)
    missing = sorted(tools_in_code - called)
    if tools_in_code:
        evidence(ctx, g, "ev-log-logCoversTools", ctx.agent, src, "logCoversTools", not missing, span)
    if counts["errors"]:
        evidence(ctx, g, "ev-log-errorsEscalated", ctx.agent, src, "errorsEscalated", counts["escalations"] > 0, span)
    emotion = sorted(t for t in called if EMOTION.search(t))
    if emotion:
        evidence(ctx, g, "ev-log-emotionRecognition", ctx.agent, src, "emotionRecognition", True, span)

    ctx.notes["log"] = {"form": form, "sessions": len(sessions), "actions": n_actions,
                        "approvals": n_approvals, "stop_events": counts["stops"], "errors": counts["errors"],
                        "escalations": counts["escalations"], "span": span,
                        "oldest": f"{oldest['id']} ({oldest['date'].isoformat()})",
                        "per_tool": {t: {k: v for k, v in st.items() if k != "wait"} for t, st in stats.items()},
                        "tools_without_operations": unknown, "tools_not_in_log": missing}
    if llm_info is not None:
        ctx.notes["log"]["llm"] = {**llm_info, "usage": llm.usage.summary("log")}
    return g
