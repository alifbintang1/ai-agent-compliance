"""Langkah 2 versi LLM: code dan konfigurasi dibaca LLM, untuk library agent dan bahasa apa pun.

LLM menerima semua file code (bernomor baris) dan daftar property dari ontology (ac:readFrom ac:Code,
lengkap dengan tipe nilai dan penjelasan). System prompt: prompts/code.md. Keluarannya:
- tools: nama tool, deskripsi, dan tempat tool didefinisikan;
- claims: property, nilai, file, baris, kutipan, dan confidence;
- not_found: property yang dicari di seluruh code tapi tidak ada (alert, guardrail, test, jalur penjelasan).

Program mengecek setiap klaim sebelum menjadi evidence:
- property dan tipe nilai harus sesuai ontology, dan tool harus ada di daftar tool;
- kutipan harus ada di baris yang ditunjuk. Kalau baris meleset sedikit (paling jauh 3 baris), lokasi
  dipindah ke baris terdekat yang berisi kutipan. Kalau tidak ada di dekatnya, kutipan dicari di seluruh
  file dan dipakai hanya kalau muncul tepat sekali. Selain itu klaim ditolak.
Evidence yang dihasilkan sama bentuknya dengan evidence dari parser (pipeline/extract_code.py).
"""
import json

from rdflib import RDF

from .code_scan import ABSENCE_CONFIDENCE, ALL_CODE, SKIP_DIRS
from .common import AC, evidence, permission, short, source_node

OPERATIONS = ["SELECT", "INSERT", "UPDATE", "DELETE"]
ABSENCE_PROPS = ["hasAlerting", "hasInputGuardrail", "hasExplanationRoute", "hasTests"]
MAX_FILE_BYTES = 300_000
MAX_CHUNK_CHARS = 150_000  # code yang lebih besar dibagi ke beberapa permintaan
NEAR = 3


def code_properties(ctx):
    """Property ontology yang boleh diisi dari code, beserta tipe nilai dan penjelasannya."""
    onto = ctx.graph("ontology")
    props = {}
    for p in sorted(onto.subjects(AC.readFrom, AC.Code)):
        vtype = onto.value(p, AC.valueType)
        if vtype is None:
            continue
        spec = {"about": str(onto.value(p, AC.aboutKind)), "type": str(vtype), "help": str(onto.value(p, AC.llmHelp))}
        if spec["type"] == "enum":
            spec["values"] = sorted(str(v) for v in onto.objects(p, AC.allowedValue))
        elif spec["type"] == "operations":
            spec["values"] = OPERATIONS
        props[short(ctx, p)] = spec
    return props


def code_files(folder):
    """Semua file teks code agent. Kalau ada folder code/ (agent open-source di dataset), hanya isi folder itu.
    Kalau tidak (agent kredit), semua file kecuali documentation (*.md dan *.pdf di folder utama), logs/, dan
    source.yaml."""
    out = []
    base = folder / "code" if (folder / "code").is_dir() else folder
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(folder)
        if not p.is_file() or set(rel.parts[:-1]) & SKIP_DIRS or rel.parts[0] in SKIP_DIRS | {"documentation"}:
            continue
        if any(part.startswith(".") and part != ".env.example" for part in rel.parts):
            continue
        if len(rel.parts) == 1 and (p.suffix.lower() in (".md", ".pdf") or p.name == "source.yaml"):
            continue
        if p.stat().st_size > MAX_FILE_BYTES:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # file biner
        out.append((rel.as_posix(), text.splitlines()))
    return out


def chunks_of(files):
    chunks, current, size = [], [], 0
    for rel, lines in files:
        n = sum(len(x) + 8 for x in lines)
        if current and size + n > MAX_CHUNK_CHARS:
            chunks.append(current)
            current, size = [], 0
        current.append((rel, lines))
        size += n
    return chunks + ([current] if current else [])


def schema(props):
    value = {"anyOf": [{"type": "boolean"}, {"type": "integer"}, {"type": "string"},
                       {"type": "array", "items": {"type": "string"}}]}
    tool = {"type": "object", "required": ["name", "description", "file", "line"],
            "properties": {"name": {"type": "string"}, "description": {"type": "string"},
                           "file": {"type": "string"}, "line": {"type": "integer"}}}
    claim = {"type": "object", "required": ["about", "property", "value", "file", "line", "quote", "confidence"],
             "properties": {"about": {"type": "string"}, "property": {"type": "string", "enum": sorted(props)},
                            "value": value, "file": {"type": "string"}, "line": {"type": "integer"},
                            "end_line": {"type": "integer"}, "quote": {"type": "string"},
                            "confidence": {"type": "number", "minimum": 0, "maximum": 1}}}
    absent = {"type": "object", "required": ["property", "confidence"],
              "properties": {"property": {"type": "string", "enum": ABSENCE_PROPS},
                             "confidence": {"type": "number", "minimum": 0, "maximum": 1}}}
    return {"type": "object", "required": ["tools", "claims", "not_found"],
            "properties": {"tools": {"type": "array", "items": tool}, "claims": {"type": "array", "items": claim},
                           "not_found": {"type": "array", "items": absent}}}


def build_prompt(ctx, props, files, part, parts):
    lines = [f"Agent folder: {ctx.name}", "", "Properties you may use:"]
    for name, p in props.items():
        values = f" One of {p['values']}." if "values" in p else ""
        lines.append(f"- {name} ({p['type']}, about {p['about']}): {p['help']}.{values}")
    lines += ["", "Properties you may report as not found: " + ", ".join(ABSENCE_PROPS), ""]
    if parts > 1:
        lines += [f"The code is large, so it is sent in {parts} parts. This is part {part} of {parts}. Report "
                  "not_found only for what is missing from the files in this part.", ""]
    lines.append("Files (each line starts with its line number):")
    for rel, text in files:
        lines += ["", f"=== {rel} ({len(text)} lines) ==="]
        lines += [f"{i}| {x}" for i, x in enumerate(text, start=1)]
    return "\n".join(lines)


def _norm(text):
    return " ".join(str(text).split()).lower()


def _starts_at(lines, i, q):
    """Kutipan q dimulai di baris i (1-based); kutipan boleh menyambung sampai 8 baris."""
    for k in range(1, 9):
        if i - 1 + k > len(lines):
            return False
        if q in _norm(" ".join(lines[i - 1:i - 1 + k])):
            return k == 1 or q not in _norm(" ".join(lines[i:i - 1 + k]))
    return False


def locate(lines, line, quote):
    """(baris, alasan penolakan). Baris yang benar-benar berisi kutipan."""
    q = _norm(quote)
    if not q:
        return None, "kutipan kosong"
    near = sorted(range(max(1, line - NEAR), min(len(lines), line + NEAR) + 1), key=lambda i: (abs(i - line), i))
    found = next((i for i in near if _starts_at(lines, i, q)), None)
    if found:
        return found, None
    everywhere = [i for i in range(1, len(lines) + 1) if _starts_at(lines, i, q)]
    if len(everywhere) == 1:
        return everywhere[0], None
    if everywhere:
        return None, "baris yang ditunjuk salah, dan kutipan ada di beberapa tempat"
    return None, "kutipan tidak ada di file"


def _type_ok(p, v):
    t = p["type"]
    if t == "bool":
        return isinstance(v, bool)
    if t == "int":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "enum":
        return v in p["values"]
    if t == "operations":
        return isinstance(v, list) and bool(v) and {str(x).upper() for x in v} <= set(OPERATIONS)
    if t == "string":
        return isinstance(v, str) and bool(v.strip())
    return False


def check_tool(t, files):
    """Tool diterima kalau namanya tertulis di file yang ditunjuk; baris dipindah ke kemunculan terdekat."""
    name, rel = str(t.get("name", "")).strip(), t.get("file")
    if not name:
        return None, "nama tool kosong"
    if rel not in files:
        return None, "file tidak ada"
    lines = files[rel]
    hits = [i for i, x in enumerate(lines, start=1) if name.lower() in x.lower()]
    if not hits:
        return None, "nama tool tidak tertulis di file itu"
    line = t.get("line") if isinstance(t.get("line"), int) else hits[0]
    return {"name": name, "description": str(t.get("description") or ""), "file": rel,
            "line": min(hits, key=lambda i: (abs(i - line), i))}, None


def check_claim(c, props, tools, files):
    """(klaim yang sudah dibetulkan lokasinya, alasan penolakan)."""
    p = props.get(c.get("property"))
    about, value, conf = c.get("about"), c.get("value"), c.get("confidence")
    if p is None:
        return None, "property di luar ontology"
    if p["about"] == "agent" and about != "agent":
        return None, "property ini hanya untuk agent"
    if p["about"] == "tool" and about not in tools:
        return None, "tool tidak ada di daftar tool"
    if not _type_ok(p, value):
        return None, "tipe nilai salah"
    if not isinstance(conf, (int, float)) or isinstance(conf, bool) or not 0 <= conf <= 1:
        return None, "confidence harus 0 sampai 1"
    rel = c.get("file")
    if rel not in files:
        return None, "file tidak ada"
    lines = files[rel]
    line = c.get("line") if isinstance(c.get("line"), int) else 0
    found, problem = locate(lines, line, c.get("quote", ""))
    if problem:
        return None, problem
    if p["type"] == "string" and _norm(value) not in _norm("\n".join(lines)):
        return None, "nilai tidak tertulis di file"
    end = c.get("end_line")
    end = min(len(lines), end + found - line) if isinstance(end, int) and end > line else None
    fixed = {**c, "line": found, "end_line": end, "moved_from": line if found != line else None}
    if p["type"] == "operations":
        fixed["value"] = sorted({str(x).upper() for x in value}, key=OPERATIONS.index)
    return fixed, None


def extract(ctx, g, llm):
    props = code_properties(ctx)
    files_list = code_files(ctx.folder)
    files = dict(files_list)
    chunks = chunks_of(files_list)
    answers = []
    for i, chunk in enumerate(chunks, start=1):
        data = llm.complete("code", build_prompt(ctx, props, chunk, i, len(chunks)), schema(props))
        answers.append(data or {"tools": [], "claims": [], "not_found": [], "gagal": "keluaran LLM bukan JSON"})

    g.add((ctx.agent, RDF.type, AC.Agent))
    rejected, tools = [], {}
    for data in answers:
        for t in data.get("tools", []):
            ok, problem = check_tool(t, files)
            if problem:
                rejected.append({"tool": t, "alasan": problem})
            elif ok["name"] not in tools:
                tools[ok["name"]] = ok
    for name, t in tools.items():
        tool = ctx.ex[name]
        g.add((ctx.agent, AC.hasTool, tool))
        g.add((tool, RDF.type, AC.Tool))
        ctx.note("tools", {})[name] = {"description": t["description"], "file": t["file"], "line": t["line"]}

    accepted, seen, found_props = [], set(), set()
    resource = "database " + ctx.name.replace("agent-", "")
    for data in answers:
        for c in data.get("claims", []):
            fixed, problem = check_claim(c, props, tools, files)
            if problem:
                rejected.append({**c, "alasan": problem})
                continue
            key = (fixed["about"], fixed["property"], json.dumps(fixed["value"]), fixed["file"], fixed["line"])
            if key in seen:
                continue
            seen.add(key)
            prop, rel, line, end = fixed["property"], fixed["file"], fixed["line"], fixed["end_line"]
            about = ctx.agent if fixed["about"] == "agent" else ctx.ex[fixed["about"]]
            value = fixed["value"]
            if props[prop]["type"] == "operations":
                value = [permission(ctx, g, op, resource) for op in fixed["value"]]
            loc = f"baris {line}-{end}" if end else f"baris {line}"
            ev_id = f"ev-code-{rel}-{line}" + (f"-{end}" if end else "")
            ev = evidence(ctx, g, ev_id, about, source_node(ctx, g, rel, AC.Code), prop, value, loc,
                          round(float(fixed["confidence"]), 2), quote=" ".join(str(fixed["quote"]).split()))
            found_props.add(prop)
            accepted.append({"evidence": short(ctx, ev), **{k: fixed[k] for k in
                             ("about", "property", "value", "file", "line", "quote", "confidence")},
                             "moved_from": fixed["moved_from"]})
            if prop == "performsOperation":
                ops = ctx.note("tool_operations", {}).setdefault(fixed["about"], {"file": rel, "operations": [],
                                                                                  "lines": {}})
                ops["operations"] = sorted(set(ops["operations"]) | set(fixed["value"]))
                for op in fixed["value"]:
                    ops["lines"].setdefault(op, []).append(line)
            elif prop == "hasStopControl" and fixed["value"] is True:
                ctx.note("stop_mechanisms", []).append((rel, line, fixed["quote"]))

    # Tidak ditemukan: hanya kalau semua bagian code menyebutnya tidak ada dan tidak ada klaim untuknya.
    absent = {}
    for data in answers:
        for a in data.get("not_found", []):
            if a.get("property") in ABSENCE_PROPS and isinstance(a.get("confidence"), (int, float)):
                absent.setdefault(a["property"], []).append(float(a["confidence"]))
    not_found = []
    for prop in ABSENCE_PROPS:
        conf = absent.get(prop, [])
        if prop in found_props or len(conf) < len(answers):
            continue
        all_code = source_node(ctx, g, ALL_CODE, AC.Code)
        evidence(ctx, g, f"ev-code-{ALL_CODE}-{prop}", ctx.agent, all_code, prop, False, None,
                 round(min(min(conf), 1.0), 2) if conf else ABSENCE_CONFIDENCE)
        not_found.append({"property": prop, "confidence": round(min(conf), 2)})

    ctx.notes["prompt_controls"] = sum(1 for a in accepted if a["property"] == "controlInPrompt")
    ctx.note("stop_mechanisms", [])
    return {"name": f"LLM ({llm.name})", "files": [rel for rel, _ in files_list], "chunks": len(chunks),
            "accepted": accepted, "rejected": rejected, "not_found": not_found}
