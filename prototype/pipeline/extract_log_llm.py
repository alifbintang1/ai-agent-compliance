"""Langkah 3 versi LLM: log dalam format apa pun diubah LLM menjadi daftar event, lalu program yang menghitung.

Setiap file di logs/ dikirim per bagian (paling banyak MAX_LINES baris, bernomor). System prompt:
prompts/log.md. LLM mengembalikan sesi dan event: call, wait_approval, approve, deny, stop, error, escalation.
Program mengecek setiap event: nomor baris harus ada di bagian itu, dan untuk event tool, nama tool harus
tertulis di baris itu (untuk approval boleh di baris dekatnya). Event yang lolos diberikan ke bagian yang sama
dengan parser (extract_log.add_actions), jadi jumlah action, approval, dan evidence lain dihitung program,
bukan LLM.

Tanggal: kalau baris log tidak punya tanggal, LLM diberi tanggal dari logs/manifest.csv (konvensi dataset)
atau dari waktu modifikasi file.
"""
import csv
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from .llm import workers

MAX_LINES = 250
KINDS = ["call", "wait_approval", "approve", "deny", "stop", "error", "escalation"]
TOOL_KINDS = {"call", "wait_approval", "approve", "deny"}
TIME = re.compile(r"^\d{2}:\d{2}:\d{2}$")
MANIFEST = "manifest.csv"
LOCAL_TZ = timezone(timedelta(hours=7))


def schema():
    event = {"type": "object", "required": ["line", "time", "kind"],
             "properties": {"line": {"type": "integer"}, "time": {"type": "string"},
                            "kind": {"type": "string", "enum": KINDS}, "tool": {"type": "string"},
                            "approver": {"type": "string"}, "approver_is_system": {"type": "boolean"},
                            "agent_id": {"type": "string"}}}
    session = {"type": "object", "required": ["id", "date", "events"],
               "properties": {"id": {"type": "string"}, "date": {"type": "string"},
                              "events": {"type": "array", "items": event}}}
    return {"type": "object", "required": ["sessions"],
            "properties": {"sessions": {"type": "array", "items": session}}}


def log_files(logs):
    out = []
    for p in sorted(logs.rglob("*")):
        if not p.is_file() or p.name == MANIFEST:
            continue
        try:
            out.append((p, p.read_text(encoding="utf-8").splitlines()))
        except UnicodeDecodeError:
            continue
    return out


def date_hints(logs):
    hints = {}
    manifest = logs / MANIFEST
    if manifest.exists():
        with open(manifest, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                day = row.get("tanggal") or row.get("date")
                if row.get("file") and day:
                    hints[row["file"]] = (day, MANIFEST)
    return hints


def build_prompt(rel, session_hint, date_hint, lines, start, end):
    head = [f"File: {rel}", f"Session id to use if the log has none: {session_hint}",
            f"Date to use if the log lines have no date: {date_hint[0]} (from {date_hint[1]})",
            f"Lines {start}-{end} of {len(lines)}:"]
    return "\n".join(head + [f"{i}| {x}" for i, x in enumerate(lines[start - 1:end], start=start)])


def _norm(text):
    return " ".join(str(text).split()).lower()


def check_event(e, lines, start, end):
    """Alasan penolakan, atau None kalau event diterima."""
    ln, kind, tool = e.get("line"), e.get("kind"), e.get("tool")
    if not isinstance(ln, int) or not start <= ln <= end:
        return "nomor baris di luar bagian ini"
    if kind not in KINDS:
        return "jenis event di luar daftar"
    if not lines[ln - 1].strip():
        return "baris kosong"
    if kind in TOOL_KINDS:
        if not tool:
            return "nama tool kosong"
        reach = 0 if kind == "call" else 3
        near = " ".join(lines[max(0, ln - 1 - reach):ln + reach])
        if _norm(tool) not in _norm(near):
            return "nama tool tidak tertulis di baris itu"
    if e.get("time") and not TIME.match(str(e["time"])):
        return "format waktu bukan HH:MM:SS"
    return None


def _date(text, fallback):
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return fallback


def read_file(llm, path, lines, rel, hint):
    """Satu file log, bagian demi bagian. Sesi yang berlanjut ke bagian berikutnya memakai id yang sama."""
    sessions, rejected, seen = {}, [], set()
    session_hint = path.stem
    for start in range(1, max(len(lines), 1) + 1, MAX_LINES):
        end = min(len(lines), start + MAX_LINES - 1)
        if end < start:
            break
        data = llm.complete("log", build_prompt(rel, session_hint, hint, lines, start, end), schema(), effort="low")
        if data is None:
            rejected.append({"file": rel, "baris": f"{start}-{end}", "alasan": "keluaran LLM bukan JSON"})
            continue
        for s in data.get("sessions", []):
            sid = str(s.get("id") or session_hint)
            day = _date(s.get("date"), _date(hint[0], None))
            sess = sessions.setdefault(sid, {"id": sid, "date": day, "events": [], "file": rel})
            for e in s.get("events", []):
                problem = check_event(e, lines, start, end)
                key = (e.get("line"), e.get("kind"), e.get("tool"))
                if not problem and key in seen:
                    problem = "event ganda (baris yang sama)"
                if problem:
                    rejected.append({"file": rel, **e, "alasan": problem})
                    continue
                seen.add(key)
                fields = {}
                if e["kind"] == "call" and e.get("agent_id"):
                    fields["agent_id"] = e["agent_id"]
                if e["kind"] in ("approve", "deny"):
                    fields["by"] = e.get("approver", "")
                sess["events"].append({"time": e.get("time") or None, "kind": e["kind"], "tool": e.get("tool"),
                                       "fields": fields, "line": e["line"],
                                       "system_approver": e.get("approver_is_system")})
            session_hint = sid
    for sess in sessions.values():
        sess["events"].sort(key=lambda e: e["line"])
    return list(sessions.values()), rejected


def llm_sessions(ctx, llm):
    logs = ctx.folder / "logs"
    if not logs.exists():
        return [], {"files": 0, "rejected": []}
    files = log_files(logs)
    hints = date_hints(logs)
    jobs = []
    for path, lines in files:
        rel = path.relative_to(ctx.folder).as_posix()
        hint = hints.get(path.name) or (datetime.fromtimestamp(path.stat().st_mtime, LOCAL_TZ).date().isoformat(),
                                        "file modification time")
        jobs.append((path, lines, rel, hint))
    with ThreadPoolExecutor(max_workers=workers()) as pool:
        results = list(pool.map(lambda j: read_file(llm, *j), jobs))
    merged, rejected = {}, []
    for sessions, rej in results:
        rejected += rej
        for s in sessions:
            if s["id"] in merged:  # sesi yang sama di beberapa file
                merged[s["id"]]["events"] += s["events"]
            else:
                merged[s["id"]] = s
    sessions = [s for s in merged.values() if s["date"] is not None]
    return sessions, {"files": len(files), "rejected": rejected,
                      "events": sum(len(s["events"]) for s in sessions)}
