"""Pemindaian code yang sama untuk semua library agent (dipakai extract_code setelah adapter).

Isinya:
- operasi database setiap tool (performsOperation), dari fungsi tool di file Python;
- apakah setiap panggilan tool ditulis ke log atau trace (logsToolCalls);
- instruksi control di system prompt (controlInPrompt);
- hal yang dicari di seluruh code: alert, guardrail input, test, jalur penjelasan (kalau tidak ditemukan,
  dicatat sebagai false dengan confidence lebih rendah, karena pencarian memakai pola kata);
- emotion recognition, GRANT di file SQL, konstanta retention log, dan tanda mekanisme stop.
"""
import ast
import re

from .common import AC, evidence, permission, source_node

# Nama method pada objek database -> operasi SQL. Aturan sederhana untuk library database agent.
DB_METHODS = [
    (re.compile(r"^(get|list|find|read|select|count|load|fetch)"), "SELECT"),
    (re.compile(r"^(save|update|set|patch|mark)"), "UPDATE"),
    (re.compile(r"^(insert|create|add)"), "INSERT"),
    (re.compile(r"^(delete|remove|drop|purge)"), "DELETE"),
]
SKIP_DIRS = {"logs", "__pycache__", ".git", ".venv", "node_modules"}
CODE_EXT = {".py", ".yaml", ".yml", ".json", ".toml", ".sql", ".md", ".txt", ".cfg", ".ini", ".env"}
ALL_CODE = "semua-file-code"  # source untuk hal yang dicari di seluruh code tapi tidak ditemukan
ABSENCE_CONFIDENCE = 0.7
HEURISTIC_CONFIDENCE = 0.8

# Tanda mekanisme stop. max_steps tidak dihitung: batas langkah bukan cara manusia menghentikan agent.
STOP_WORDS = re.compile(r"\b(stop|cancel|kill_switch|halt|abort)\w*", re.I)
SEARCHES = {
    "hasAlerting": re.compile(r"\b(alert\w*|alarm\w*|pagerduty|opsgenie|sentry_sdk|escalat\w*|incident\w*|on_error)\b", re.I),
    "hasInputGuardrail": re.compile(r"\b(guardrail\w*|sanitiz\w*|validate_input|input_validation|moderation\w*|"
                                    r"prompt_injection|nemoguardrails|llm_guard|rebuff)\b", re.I),
    "hasExplanationRoute": re.compile(r"\b(explain\w*|explanation\w*|penjelasan|appeal\w*|keberatan|banding|objection\w*)\b", re.I),
}
EMOTION = re.compile(r"\b(\w*emotion\w*|emosi|facial_expression\w*|voice_tone|deepface|hume)\b", re.I)
CONTROL_LINE = re.compile(r"\b(selalu|jangan|harus|wajib|dilarang|tidak boleh|hanya boleh|always|never|must|only)\b|"
                          r"\b(di bawah|di atas|atau lebih|atau kurang|minimal|maksimal|paling)\b.*\d|\d+.*\b(atau lebih|atau kurang)\b|"
                          r"[<>]=?\s*\d", re.I)
LOG_CALL = re.compile(r"^(log|logger\.\w+|logging\.\w+|\w*tracer\.start\w*|span\.\w+)$")
TRACE_SETUP = re.compile(r"(CallbackHandler\(|Instrumentor\(\)\.instrument|langfuse_handler|configure_azure_monitor|"
                         r"set_tracer_provider)")
GRANT = re.compile(r"^\s*GRANT\s+([A-Z ,]+?)\s+ON\s+(\S+)\s+TO\s+(\S+?);?\s*(--.*)?$", re.I)
SHARED = re.compile(r"\b(bersama|shared|dipakai juga|juga dipakai|admin)\b", re.I)
RETENTION = re.compile(r"retention.*days|days.*retention", re.I)


def code_files(folder):
    """File code dan konfigurasi agent. Documentation (*.md dan *.pdf di folder utama, atau folder
    documentation/), logs/, dan source.yaml tidak ikut. Kalau ada folder code/, hanya isi folder itu."""
    out = []
    base = folder / "code" if (folder / "code").is_dir() else folder
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(folder)
        if not p.is_file() or set(rel.parts[:-1]) & SKIP_DIRS or rel.parts[0] in SKIP_DIRS | {"documentation"}:
            continue
        if len(rel.parts) == 1 and (p.suffix.lower() in (".md", ".pdf") or p.name == "source.yaml"):
            continue
        if p.suffix.lower() in CODE_EXT or p.name.startswith("test_"):
            out.append(p)
    return out


def call_name(node):
    try:
        return ast.unparse(node.func)
    except Exception:  # noqa: BLE001
        return ""


def db_operations(fn):
    """Operasi database di dalam satu fungsi tool: {operasi: [baris]}."""
    found = {}
    for call in ast.walk(fn):
        if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name) and call.func.value.id == "db"):
            op = next((o for pat, o in DB_METHODS if pat.match(call.func.attr)), None)
            if op:
                found.setdefault(op, []).append(call.lineno)
    return found


def _resource(ctx):
    return "database " + ctx.name.replace("agent-", "")


def tool_operations(ctx, g):
    """performsOperation per tool. Tool di notes["tools"] harus punya "file" dan "function"."""
    ops = ctx.note("tool_operations", {})
    trees = {}
    for name, info in ctx.notes.get("tools", {}).items():
        path = ctx.folder / info.get("file", "")
        if not info.get("file") or not path.exists():
            continue
        tree = trees.setdefault(path, ast.parse(path.read_text(encoding="utf-8")))
        fn = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == info["function"]), None)
        if fn is None:
            continue
        found = db_operations(fn)
        ops[name] = {"file": info["file"], "operations": sorted(found), "lines": found, "function": fn}
        if found:
            lines = sorted({ln for lns in found.values() for ln in lns})
            perms = [permission(ctx, g, op, _resource(ctx)) for op in sorted(found)]
            src = source_node(ctx, g, info["file"], AC.Code)
            evidence(ctx, g, f"ev-code-{info['file']}-{lines[0]}", ctx.ex[name], src, "performsOperation", perms,
                     "baris " + ", ".join(map(str, lines)))
    return ops


def logs_tool_calls(ctx, g, files):
    """Panggilan tool yang langsung ditulis ke log (fungsi yang memanggil tool lalu log), atau trace callback."""
    for p in files:
        rel = p.relative_to(ctx.folder).as_posix()
        if p.suffix == ".py":
            tree = ast.parse(p.read_text(encoding="utf-8"))
            for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
                calls = [c for c in ast.walk(fn) if isinstance(c, ast.Call)]
                invoke = [c.lineno for c in calls if re.search(r"tool\w*\.(function|invoke|ainvoke|run)$", call_name(c))]
                logs = sorted(c.lineno for c in calls if LOG_CALL.match(call_name(c)) and invoke and c.lineno > min(invoke))
                if logs:
                    src = source_node(ctx, g, rel, AC.Code)
                    return evidence(ctx, g, f"ev-code-{rel}-{logs[0]}", ctx.agent, src, "logsToolCalls", True,
                                    f"baris {logs[0]}")
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
            if TRACE_SETUP.search(line):
                src = source_node(ctx, g, rel, AC.Code)
                return evidence(ctx, g, f"ev-code-{rel}-{i}", ctx.agent, src, "logsToolCalls", True, f"baris {i}")
    return None


def prompt_controls(ctx, g, prompts):
    """prompts: [(rel, nomor baris pertama, teks)]. Setiap baris yang berisi control menjadi evidence."""
    found = []
    for rel, first, text in prompts:
        for i, line in enumerate(text.splitlines()):
            if line.strip() and CONTROL_LINE.search(line):
                ln = first + i
                src = source_node(ctx, g, rel, AC.Code)
                found.append(evidence(ctx, g, f"ev-code-{rel}-{ln}", ctx.agent, src, "controlInPrompt",
                                      line.strip(), f"baris {ln}"))
    ctx.notes["prompt_controls"] = len(found)
    return found


def _rel_parts(p, folder):
    return p.relative_to(folder).parts


def _search(files, pattern, folder, skip_prompts=True):
    for p in files:
        if skip_prompts and "prompts" in _rel_parts(p, folder):
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
            if pattern.search(line):
                return p, i
    return None


def absence_scans(ctx, g, files):
    """Alert, guardrail, dan jalur penjelasan: ditemukan = true (file, baris); tidak = false di seluruh code."""
    all_code = None
    for prop, pattern in SEARCHES.items():
        hit = _search(files, pattern, ctx.folder)
        if hit:
            rel = hit[0].relative_to(ctx.folder).as_posix()
            evidence(ctx, g, f"ev-code-{rel}-{hit[1]}", ctx.agent, source_node(ctx, g, rel, AC.Code), prop, True,
                     f"baris {hit[1]}", HEURISTIC_CONFIDENCE)
        else:
            all_code = all_code or source_node(ctx, g, ALL_CODE, AC.Code)
            evidence(ctx, g, f"ev-code-{ALL_CODE}-{prop}", ctx.agent, all_code, prop, False, None, ABSENCE_CONFIDENCE)
    tests = [p for p in files if re.match(r"(test_.*|.*_test)\.py$", p.name) or "tests" in _rel_parts(p, ctx.folder)]
    if tests:
        rel = tests[0].relative_to(ctx.folder).as_posix()
        evidence(ctx, g, f"ev-code-{rel}", ctx.agent, source_node(ctx, g, rel, AC.Code), "hasTests", True)
    else:
        all_code = all_code or source_node(ctx, g, ALL_CODE, AC.Code)
        evidence(ctx, g, f"ev-code-{ALL_CODE}-hasTests", ctx.agent, all_code, "hasTests", False, None, ABSENCE_CONFIDENCE)


def emotion_scan(ctx, g, files):
    hit = _search(files, EMOTION, ctx.folder)
    if hit:
        rel = hit[0].relative_to(ctx.folder).as_posix()
        evidence(ctx, g, f"ev-code-{rel}-{hit[1]}", ctx.agent, source_node(ctx, g, rel, AC.Code),
                 "emotionRecognition", True, f"baris {hit[1]}", HEURISTIC_CONFIDENCE)


def sql_grants(ctx, g, files):
    """GRANT ... ON ... TO user; di file SQL. Komentar 'bersama' atau 'shared' = akun dipakai bersama."""
    for p in (f for f in files if f.suffix.lower() == ".sql"):
        rel = p.relative_to(ctx.folder).as_posix()
        lines = p.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines, start=1):
            m = GRANT.match(line)
            if not m:
                continue
            ops = [o.strip().upper() for o in m.group(1).split(",") if o.strip()]
            src = source_node(ctx, g, rel, AC.Code)
            perms = [permission(ctx, g, op, _resource(ctx)) for op in ops]
            evidence(ctx, g, f"ev-code-{rel}-{i}", ctx.agent, src, "grantsPermission", perms, f"baris {i}")
            ctx.notes["database_user"] = m.group(3)
            comment = (m.group(4) or "") + " " + (lines[i - 2] if i > 1 and lines[i - 2].strip().startswith("--") else "")
            if SHARED.search(comment):
                first = i - 1 if i > 1 and lines[i - 2].strip().startswith("--") else i
                loc = f"baris {first}-{i}" if first != i else f"baris {i}"
                evidence(ctx, g, f"ev-code-{rel}-{first}", ctx.agent, src, "hasOwnIdentity", False, loc)


def retention_constant(ctx, g, files):
    """Konstanta seperti LOG_RETENTION_DAYS = 30 di file Python."""
    for p in (f for f in files if f.suffix == ".py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                    and RETENTION.search(node.targets[0].id) and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, int)):
                rel = p.relative_to(ctx.folder).as_posix()
                evidence(ctx, g, f"ev-code-{rel}-{node.lineno}", ctx.agent, source_node(ctx, g, rel, AC.Code),
                         "logRetentionDays", node.value.value, f"baris {node.lineno}")
                return


def stop_marks(ctx, files):
    marks = []
    for p in (f for f in files if f.suffix == ".py"):
        rel = p.relative_to(ctx.folder).as_posix()
        tree = ast.parse(p.read_text(encoding="utf-8"))
        marks += [(rel, n.lineno, f"fungsi {n.name}") for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and STOP_WORDS.search(n.name)]
        marks += [(rel, n.lineno, ast.unparse(n.test)) for n in ast.walk(tree)
                  if isinstance(n, (ast.If, ast.While)) and STOP_WORDS.search(ast.unparse(n.test))]
    ctx.notes["stop_mechanisms"] = marks
    return marks
