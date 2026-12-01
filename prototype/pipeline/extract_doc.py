"""Langkah 4: extractor documentation.

Documentation berupa teks bebas, jadi dibaca LLM. Keluaran LLM dibatasi ontology:
- property yang boleh dipakai, tipe nilainya, dan apakah tentang agent atau tool diambil dari ontology
  (ac:readFrom ac:Documentation, ac:valueType, ac:aboutKind, ac:llmHelp), bukan ditulis di code;
- permintaan ke LLM memakai structured output (JSON schema dengan daftar property dari ontology);
- validator menolak klaim yang property-nya di luar ontology, tipe nilainya salah, atau kutipannya tidak
  benar-benar ada di halaman itu. Jadi LLM tidak bisa menambah fakta yang tidak tertulis.
Kutipan disimpan di evidence (ac:quote). Setiap panggilan LLM dicatat: waktu, token, dan biaya.

Pembaca: StubLLM (klaim dari fixtures/<agent>.doc_claims.json, ditulis tangan) atau OpenAICompatibleLLM
(API format OpenAI chat completions: SEA-LION API, vLLM, Ollama, OpenRouter, dan sejenisnya).
"""
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from rdflib import RDF

from .common import AC, camel, evidence, permission, short

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
OPERATIONS = ["SELECT", "INSERT", "UPDATE", "DELETE"]


@dataclass
class Chunk:
    file: str
    location: str | None  # "hlm. 12" untuk PDF; None kalau seluruh file
    text: str


def read_documents(folder):
    """Deskripsi produk (*.md di folder agent) dan user manual (*.pdf, per halaman)."""
    chunks = [Chunk(p.name, None, p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.md"))]
    for path in sorted(folder.glob("*.pdf")):
        for i, page in enumerate(PdfReader(str(path)).pages, start=1):
            chunks.append(Chunk(path.name, f"hlm. {i}", page.extract_text() or ""))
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
    lines = [
        "You read documentation of an AI agent (it may be in Indonesian) and extract claims.",
        "Use only these properties:",
    ]
    for name, p in props.items():
        values = f" One of {p['values']}." if "values" in p else ""
        lines.append(f"- {name} ({p['type']}, about {p['about']}): {p['help']}.{values}")
    lines += [
        'Return JSON: {"claims": [{"about": "agent" or the tool name or phrase exactly as written in the text,',
        ' "property": ..., "value": ..., "quote": the exact sentence from the text, "confidence": 0 to 1}]}.',
        "Only extract what the text states. If nothing matches, return {\"claims\": []}.",
        f"Text from {chunk.file}{' ' + chunk.location if chunk.location else ''}:",
        chunk.text,
    ]
    return "\n".join(lines)


class Usage:
    """Waktu, token, dan biaya semua panggilan LLM dalam satu run."""

    def __init__(self):
        self.calls = self.prompt_tokens = self.completion_tokens = 0
        self.seconds = 0.0
        self.price_in = float(os.environ.get("LLM_PRICE_INPUT", 0))  # USD per 1 juta token input
        self.price_out = float(os.environ.get("LLM_PRICE_OUTPUT", 0))

    def add(self, seconds, usage):
        self.calls += 1
        self.seconds += seconds
        self.prompt_tokens += usage.get("prompt_tokens", 0)
        self.completion_tokens += usage.get("completion_tokens", 0)

    def summary(self):
        cost = (self.prompt_tokens * self.price_in + self.completion_tokens * self.price_out) / 1e6
        return {"calls": self.calls, "seconds": round(self.seconds, 2), "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "cost_usd": round(cost, 6) if (self.price_in or self.price_out) else None}


class StubLLM:
    """Pengganti LLM sampai model dipilih: klaim ditulis tangan di fixtures (diambil dari isi documentation)."""
    name = "stub (fixtures, belum LLM)"

    def __init__(self, agent_name):
        path = FIXTURES / f"{agent_name}.doc_claims.json"
        self.claims = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        self.usage = Usage()

    def claims_for(self, chunk, prompt, props):
        return [c for c in self.claims if c["file"] == chunk.file and c.get("location") == chunk.location]


class OpenAICompatibleLLM:
    """API dengan format OpenAI chat completions. Butuh environment variable LLM_BASE_URL, LLM_MODEL, dan
    LLM_API_KEY (kalau perlu). Structured output dicoba dulu (json_schema); kalau server menolak,
    turun ke json_object, lalu ke teks biasa."""

    FORMATS = ("json_schema", "json_object", None)

    def __init__(self, retries=2):
        self.base = os.environ["LLM_BASE_URL"].rstrip("/")
        self.model = os.environ["LLM_MODEL"]
        self.key = os.environ.get("LLM_API_KEY", "")
        self.name = f"{self.model} ({self.base})"
        self.retries = retries
        self.format = self.FORMATS[0]
        self.usage = Usage()

    def _post(self, body):
        req = urllib.request.Request(f"{self.base}/chat/completions", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json",
                                              "Authorization": f"Bearer {self.key}"})
        t = time.time()
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.load(resp)
        self.usage.add(time.time() - t, data.get("usage") or {})
        return data["choices"][0]["message"]["content"]

    def _body(self, prompt, props):
        body = {"model": self.model, "temperature": 0, "messages": [{"role": "user", "content": prompt}]}
        if self.format == "json_schema":
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "claims", "schema": claims_schema(props)}}
        elif self.format == "json_object":
            body["response_format"] = {"type": "json_object"}
        return body

    def claims_for(self, chunk, prompt, props):
        for attempt in range(self.retries + 1):
            try:
                text = self._post(self._body(prompt, props))
            except urllib.error.HTTPError as e:
                if e.code == 400 and self.format is not None:  # format tidak didukung server
                    self.format = self.FORMATS[self.FORMATS.index(self.format) + 1]
                    continue
                if attempt == self.retries:
                    raise
                time.sleep(2 ** attempt)
                continue
            text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
            try:
                return json.loads(text).get("claims", [])
            except json.JSONDecodeError:
                if attempt == self.retries:
                    return [{"property": None, "quote": text[:200], "alasan_llm": "keluaran bukan JSON"}]
        return []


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
    for chunk in chunks:
        src = ctx.ex[chunk.file]
        g.add((src, RDF.type, AC.Documentation))
        for claim in llm.claims_for(chunk, build_prompt(props, chunk), props):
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
                                  "rejected": rejected, "usage": llm.usage.summary(),
                                  "properties": sorted(props)}
    return g
