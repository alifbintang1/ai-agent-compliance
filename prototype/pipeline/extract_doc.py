"""Langkah 4: extractor documentation.

Documentation berupa teks bebas, jadi dibaca LLM. Keluaran LLM dibatasi ontology:
- property yang boleh dipakai, tipe nilainya, dan apakah tentang agent atau tool diambil dari ontology
  (ac:readFrom ac:Documentation, ac:valueType, ac:aboutKind, ac:llmHelp), bukan ditulis di code;
- permintaan ke LLM memakai structured output (JSON schema dengan daftar property dari ontology);
- validator menolak klaim yang property-nya di luar ontology, tipe nilainya salah, atau kutipannya tidak
  benar-benar ada di halaman itu. Jadi LLM tidak bisa menambah fakta yang tidak tertulis.
Kutipan disimpan di evidence (ac:quote). Setiap panggilan LLM dicatat: waktu, token, dan biaya.

Pembaca: StubLLM (klaim dari fixtures/<agent>.doc_claims.json, ditulis tangan) atau LLM sungguhan dari
pipeline/llm.py (Claude lewat CLI, atau API format OpenAI). System prompt: prompts/documentation.md.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from rdflib import RDF

from .common import AC, camel, evidence, permission, short
from .llm import OpenAICompatible as OpenAICompatibleLLM  # noqa: F401  (nama lama, dipakai tes)
from .llm import Usage, workers

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
OPERATIONS = ["SELECT", "INSERT", "UPDATE", "DELETE"]


@dataclass
class Chunk:
    file: str
    location: str | None  # "hlm. 12" untuk PDF; None kalau seluruh file
    text: str


DOC_DIR = "documentation"
DOC_EXT = (".md", ".txt")


def read_documents(folder):
    """Documentation agent, satu bagian per file teks atau per halaman PDF. Dua susunan folder:
    - folder documentation/ (agent open-source di dataset): semua *.md, *.txt, dan *.pdf di dalamnya;
    - tanpa folder itu (agent kredit): deskripsi produk (*.md) dan user manual (*.pdf) di folder utama."""
    doc_dir = folder / DOC_DIR
    if doc_dir.is_dir():
        files = sorted(p for p in doc_dir.rglob("*") if p.is_file())
        texts = [p for p in files if p.suffix.lower() in DOC_EXT]
        pdfs = [p for p in files if p.suffix.lower() == ".pdf"]
        name = lambda p: p.relative_to(folder).as_posix()  # noqa: E731
    else:
        texts, pdfs, name = sorted(folder.glob("*.md")), sorted(folder.glob("*.pdf")), lambda p: p.name  # noqa: E731
    chunks = [Chunk(name(p), None, p.read_text(encoding="utf-8")) for p in texts]
    for path in pdfs:
        for i, page in enumerate(PdfReader(str(path)).pages, start=1):
            chunks.append(Chunk(name(path), f"hlm. {i}", page.extract_text() or ""))
    return chunks


def doc_properties(ctx):
    """Property ontology yang boleh diisi dari documentation, beserta tipe nilai dan penjelasannya."""
    onto = ctx.graph("ontology")
    purposes = sorted(short(ctx, p) for p in ctx.graph("regulasi").subjects(RDF.type, AC.Purpose))
    props = {}
    for p in sorted(onto.subjects(AC.readFrom, AC.Documentation)):
        vtype = onto.value(p, AC.valueType)
        if vtype is None:
            continue
        name = short(ctx, p)
        spec = {"about": str(onto.value(p, AC.aboutKind)), "type": str(vtype), "help": str(onto.value(p, AC.llmHelp))}
        if spec["type"] == "enum":
            spec["values"] = sorted(str(v) for v in onto.objects(p, AC.allowedValue))
        elif spec["type"] == "purpose":
            spec["type"], spec["values"] = "enum", purposes
        elif spec["type"] == "operations":
            spec["values"] = OPERATIONS
        props[name] = spec
    return props


def claims_schema(props):
    """JSON schema untuk structured output: property hanya boleh dari ontology."""
    value = {"anyOf": [{"type": "boolean"}, {"type": "integer"}, {"type": "string"},
                       {"type": "array", "items": {"type": "string"}}]}
    claim = {"type": "object", "required": ["about", "property", "value", "quote", "confidence"],
             "properties": {"about": {"type": "string"}, "property": {"type": "string", "enum": sorted(props)},
                            "value": value, "quote": {"type": "string"},
                            "confidence": {"type": "number", "minimum": 0, "maximum": 1}}}
    return {"type": "object", "required": ["claims"], "properties": {"claims": {"type": "array", "items": claim}}}


def build_prompt(props, chunk):
    """Prompt user: daftar property dari ontology, lalu satu bagian documentation."""
    lines = ["Properties you may use:"]
    for name, p in props.items():
        values = f" One of {p['values']}." if "values" in p else ""
        lines.append(f"- {name} ({p['type']}, about {p['about']}): {p['help']}.{values}")
    lines += ["", f"Text from {chunk.file}{' ' + chunk.location if chunk.location else ''}:", chunk.text]
    return "\n".join(lines)


class StubLLM:
    """Pengganti LLM: klaim ditulis tangan di fixtures (diambil dari isi documentation)."""
    name = "stub (fixtures, belum LLM)"
    model = "stub"

    def __init__(self, agent_name):
        path = FIXTURES / f"{agent_name}.doc_claims.json"
        self.claims = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        self.usage = Usage()

    def claims_for(self, chunk):
        return [c for c in self.claims if c["file"] == chunk.file and c.get("location") == chunk.location]


def ask(llm, props, chunk):
    """Klaim untuk satu bagian documentation."""
    if isinstance(llm, StubLLM):
        return llm.claims_for(chunk)
    data = llm.complete("documentation", build_prompt(props, chunk), claims_schema(props))
    if data is None:
        return [{"property": None, "quote": "", "alasan_llm": "keluaran LLM bukan JSON"}]
    return data.get("claims", [])


def _norm(text):
    return " ".join(str(text).split()).lower()


def _type_ok(p, v):
    checks = {
        "bool": lambda: isinstance(v, bool),
        "int": lambda: isinstance(v, int) and not isinstance(v, bool),
        "enum": lambda: v in p["values"],
        "operations": lambda: isinstance(v, list) and bool(v) and set(v) <= set(p["values"]),
    }
    return checks.get(p["type"], lambda: False)()


def validate(claim, chunk, props):
    """None kalau klaim diterima; kalau tidak, alasan penolakannya."""
    p = props.get(claim.get("property"))
    about = claim.get("about")
    conf = claim.get("confidence")
    problems = [
        (p is None, "property di luar ontology"),
        (not claim.get("quote") or _norm(claim.get("quote")) not in _norm(chunk.text), "kutipan tidak ada di source"),
        (p is not None and p["about"] == "agent" and about != "agent", "property ini hanya untuk agent"),
        (p is not None and p["about"] == "tool" and (not about or about == "agent"
                                                     or _norm(about) not in _norm(chunk.text)),
         "nama tool tidak ada di source"),
        (p is not None and not _type_ok(p, claim.get("value")), "tipe nilai salah"),
        (not isinstance(conf, (int, float)) or isinstance(conf, bool) or not 0 <= conf <= 1, "confidence harus 0 sampai 1"),
    ]
    return next((reason for bad, reason in problems if bad), None)


def _value(ctx, g, claim):
    prop, v = claim["property"], claim["value"]
    if prop == "purpose":
        return AC[v]
    if prop == "needsPermission":
        resource = "database " + ctx.name.replace("agent-", "")
        return [permission(ctx, g, op, resource) for op in v]
    return v


def _about(ctx, g, text):
    if text == "agent":
        return ctx.agent
    tool = ctx.ex[camel(text)]  # nama tool seperti tertulis, disamakan dengan tool di code saat entity linking
    g.add((tool, RDF.type, AC.Tool))
    ctx.note("mentions", {})[str(tool)] = text
    return tool


def extract(ctx, llm):
    g = ctx.graph("documentation")
    props = doc_properties(ctx)
    accepted, rejected, counters = [], [], {}
    chunks = read_documents(ctx.folder)
    with ThreadPoolExecutor(max_workers=workers()) as pool:  # urutan hasil tetap sama dengan urutan bagian
        answers = list(pool.map(lambda c: ask(llm, props, c), chunks))
    for chunk, claims in zip(chunks, answers):
        src = ctx.ex[chunk.file]
        g.add((src, RDF.type, AC.Documentation))
        for claim in claims:
            reason = validate(claim, chunk, props)
            if reason:
                rejected.append({**claim, "file": chunk.file, "location": chunk.location, "alasan": reason})
                continue
            key = chunk.file + (f"-{chunk.location.replace('. ', '')}" if chunk.location else "")
            counters[key] = counters.get(key, 0) + 1
            ev_id = f"ev-doc-{key}-{counters[key]}"
            value = _value(ctx, g, claim)
            evidence(ctx, g, ev_id, _about(ctx, g, claim["about"]), src, claim["property"], value,
                     chunk.location, claim["confidence"], quote=" ".join(claim["quote"].split()))
            if claim["property"] == "purpose":
                g.add((ctx.agent, AC.hasPurpose, value))
            accepted.append({"evidence": ev_id, "file": chunk.file, "location": chunk.location,
                             "about": claim["about"], "property": claim["property"], "value": claim["value"],
                             "quote": claim["quote"], "confidence": claim["confidence"]})
    ctx.notes["documentation"] = {"llm": llm.name, "chunks": len(chunks), "accepted": accepted,
                                  "rejected": rejected, "usage": llm.usage.summary("documentation"),
                                  "properties": sorted(props)}
    return g
