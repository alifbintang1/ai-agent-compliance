"""Aplikasi web prototype: pilih agent, jalankan assessment, lalu telusuri compliance risk dan evidence-nya.

    streamlit run prototype/app.py        # dari folder induk (supaya .streamlit/config.toml terbaca)
"""
import csv
import html
import json
import re
import sys
import tempfile
import textwrap
from datetime import date
from pathlib import Path

import pandas as pd
from rdflib import URIRef
import streamlit as st
import streamlit.components.v1 as components

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "kg" / "scripts"))

import assess  # noqa: E402
from pipeline import report  # noqa: E402

REPO = "https://github.com/alifbintang1/ai-agent-compliance"
AGENT_LISTS = [ROOT / "dataset" / "agents.csv", HERE / "tests" / "fixtures" / "agents.csv"]
LABELS = {"agent-kredit": "Agent kredit", "agent-kredit-langgraph": "Agent kredit (LangChain)"}
LEVELS = ["Critical", "High", "Medium", "Low", "Human review"]
BADGE = {"Critical": "red", "High": "orange", "Medium": "yellow", "Low": "green", "Human review": "gray"}
SOURCES = ("documentation", "code", "log")
SOURCE_TITLE = {"documentation": "Documentation", "code": "Code", "log": "Log", "human review": "Human review"}
GRAPH_INFO = {
    "ontology": "Class dan property yang boleh dipakai (ontology v1)",
    "regulasi": "21 rule dari EU AI Act dan IMDA, beserta spesifikasi check",
    "code": "Evidence dari code dan konfigurasi agent",
    "documentation": "Evidence dari deskripsi produk dan user manual",
    "log": "Action dan evidence ringkasan dari log",
    "linking": "Nama di documentation yang disamakan dengan tool di code",
    "penalaran": "Risk class agent dan rule yang berlaku",
    "assessment": "Compliance risk dan keputusan human review",
}
# Arti pattern (sheet Pola di catalog). Unknown di documentation dibaca sebagai No.
POLA_TEXT = {
    ("Yes", "Yes", "Yes"): "Ketiga source sama-sama menunjukkan kewajiban ini dipenuhi.",
    ("Yes", "Yes", "No"): "Code sudah mengaturnya, tapi di log ternyata dilewati.",
    ("Yes", "No", "No"): "Documentation menjanjikannya, tapi code tidak mengaturnya dan log menunjukkan hal itu "
                         "tidak pernah terjadi.",
    ("No", "Yes", "Yes"): "Code dan log menunjukkan ini sudah berjalan, tapi documentation tidak menyebutnya.",
    ("No", "No", "No"): "Tidak ada satu source pun yang menunjukkan kewajiban ini ditangani.",
    ("Yes", "No", "Yes"): "Documentation dan log menunjukkan ini terjadi, tapi code agent tidak mengaturnya. "
                          "Mungkin dikerjakan di luar agent.",
    ("No", "Yes", "No"): "Code mengaturnya, tapi tidak terlihat dipakai di log dan tidak disebut di documentation.",
    ("No", "No", "Yes"): "Hanya log yang menunjukkan ini terjadi.",
}
EV_COLOR = {"documentation": "#5F7F99", "code": "#0F4C5C", "log": "#94784A", "human review": "#6B7280"}

st.set_page_config(page_title="AI Agent Compliance", layout="wide", initial_sidebar_state="expanded")

CSS = """
<style>
.block-container {padding-top: 2rem; max-width: 1320px;}
h1 {font-weight: 600; letter-spacing: -0.015em; font-size: 2.1rem !important;}
h2, h3 {font-weight: 600; letter-spacing: -0.01em;}
h3 {font-size: 1.4rem !important; line-height: 1.3 !important;}
h4 {font-size: 1.02rem !important; font-weight: 600;}
.eyebrow {font-size: 0.75rem; letter-spacing: 0.08em; text-transform: uppercase; color: #5B6573; margin-bottom: -0.6rem;}
.lead {color: #4A5563; font-size: 1rem; max-width: 820px; margin-top: -0.3rem;}
.agentline {display: flex; flex-wrap: wrap; gap: 0.4rem 1.4rem; align-items: baseline; margin: 0.6rem 0 1rem;
            padding: 0.7rem 1rem; background: #F7F8FA; border: 1px solid #E1E4E8; border-radius: 4px;}
.agentline .name {font-weight: 600; font-size: 1.02rem;}
.agentline .item {font-size: 0.86rem; color: #4A5563;}
.agentline .item b {color: #1C2430; font-weight: 600;}
.pipe {display: flex; align-items: stretch; margin: 0.2rem 0 1.4rem; flex-wrap: wrap; gap: 0.3rem 0;}
.step {flex: 1 1 150px; border: 1px solid #E1E4E8; border-radius: 4px; padding: 0.6rem 0.8rem; background: #FFFFFF;}
.step .n {font-size: 0.7rem; color: #5B6573; letter-spacing: 0.06em; text-transform: uppercase;}
.step .t {font-weight: 600; font-size: 0.92rem; margin: 0.1rem 0 0.15rem;}
.step .d {font-size: 0.8rem; color: #4A5563; line-height: 1.35;}
.step.last {border-color: #0F4C5C; background: #F3F7F8;}
.arrow {display: flex; align-items: center; color: #9AA3AF; padding: 0 0.35rem; font-size: 0.9rem;}
.levels {font-size: 0.86rem; color: #4A5563; margin: 0 0 0.6rem;}
.lvl {display: inline-block; font-size: 0.74rem; font-weight: 600; padding: 1px 7px; border-radius: 3px;
      border: 1px solid; letter-spacing: 0.02em; vertical-align: 1px;}
.lvl-Critical {color: #9B2C2C; border-color: #E9C9C9; background: #F8EDED;}
.lvl-High {color: #A04E0B; border-color: #EBD3BC; background: #FBF1E6;}
.lvl-Medium {color: #806300; border-color: #E6DBB3; background: #FAF4DE;}
.lvl-Low {color: #2F6B3B; border-color: #C9DCCB; background: #EDF5EE;}
.lvl-Human {color: #4B5563; border-color: #D5DAE1; background: #EEF0F3;}
.status {font-size: 0.8rem; color: #5B6573; margin-left: 0.4rem;}
div[data-testid="stRadio"] > div[role="radiogroup"] {gap: 0;}
div[data-testid="stRadio"] label {padding: 0.55rem 0.6rem; border-bottom: 1px solid #EDEFF2; width: 100%;
      border-left: 3px solid transparent; margin: 0;}
div[data-testid="stRadio"] label:has(input:checked) {background: #F3F7F8; border-left-color: #0F4C5C;}
div[data-testid="stRadio"] label p {font-size: 0.9rem;}
.crid {font-family: 'IBM Plex Mono', monospace; font-size: 0.8rem; color: #5B6573;}
.meaning {border-left: 3px solid #0F4C5C; background: #F7F9FA; padding: 0.6rem 0.9rem; margin: 0.7rem 0 0.9rem;
          font-size: 0.95rem;}
.meaning b {font-weight: 600;}
.triple {display: flex; gap: 0; border: 1px solid #E1E4E8; border-radius: 4px; margin: 0.4rem 0 0.9rem;}
.triple > div {flex: 1; padding: 0.5rem 0.85rem; border-right: 1px solid #E1E4E8;}
.triple > div:last-child {border-right: none;}
.triple .k {font-size: 0.7rem; color: #5B6573; text-transform: uppercase; letter-spacing: 0.06em;}
.triple .v {font-weight: 600; font-size: 0.98rem;}
.v-Yes {color: #2F6B3B;} .v-No {color: #9B2C2C;} .v-Unknown {color: #6B7280;}
.srchead {font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.06em; color: #5B6573; margin: 0.9rem 0 0.2rem;
          font-weight: 600;}
.ev {border-left: 3px solid #D5DAE1; padding: 0.3rem 0 0.3rem 0.8rem; margin: 0.35rem 0;}
.ev .meta {font-size: 0.8rem; color: #4A5563;}
.ev .fact-line {font-family: 'IBM Plex Mono', monospace; font-size: 0.84rem; margin-top: 0.1rem;}
.ev .quote {font-style: italic; color: #333D4A; margin-top: 0.2rem; font-size: 0.92rem;}
.snip {font-family: 'IBM Plex Mono', monospace; font-size: 0.78rem; background: #FAFBFC; border: 1px solid #E1E4E8;
       border-radius: 4px; padding: 0.5rem 0; overflow-x: auto; white-space: pre; line-height: 1.55;}
.snip .ln {display: inline-block; width: 3.2em; text-align: right; color: #9AA3AF; padding-right: 0.9em; user-select: none;}
.snip .hl {background: #FFF3D1; display: inline-block; min-width: 100%;}
.snip mark {background: #FFE9A8; padding: 0;}
.muted {color: #5B6573; font-size: 0.86rem;}
.small {font-size: 0.84rem;}
.chain {font-size: 1rem; margin: 0.3rem 0 0.8rem;}
.chain b {font-weight: 600;}
.chain .arrow {display: inline; padding: 0 0.5rem;}
.legend {font-size: 0.84rem; color: #4A5563; line-height: 1.7;}
[data-testid="stSidebar"] {min-width: 310px; max-width: 310px;}
footer {visibility: hidden;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------- data ----------

def agents():
    out = {}
    for path in AGENT_LISTS:
        if path.exists():
            with open(path, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    folder = path.parent / row["folder"]
                    # Hanya agent dev. Agent test baru boleh dinilai setelah prototype dibekukan.
                    if folder.exists() and row.get("peran", "dev") in ("dev", ""):
                        out[row["folder"]] = {**row, "path": folder}
    return out


@st.cache_data(show_spinner=False)
def run_assessment(folder, collected, use_review):
    from rdflib import RDFS

    from pipeline.common import AC, short
    folder = Path(folder)
    review = HERE / "review" / f"{folder.name}.yaml"
    ctx = assess.run(folder, date.fromisoformat(collected), quiet=True,
                     review_file=review if use_review and review.exists() else None)
    with tempfile.TemporaryDirectory() as tmp:
        summary = report.write(ctx, Path(tmp))
        files = {name: (Path(tmp) / name).read_text(encoding="utf-8") for name in ("kg.trig", "laporan.md", "ringkasan.json")}
    rules = {}
    reg = ctx.graph("regulasi")
    for rule in reg.subjects(AC.checkKind, None):
        rules[short(ctx, rule)] = {"title": str(reg.value(rule, RDFS.label)), "article": str(reg.value(rule, AC.article)),
                                   "framework": short(ctx, reg.value(rule, AC.fromFramework)),
                                   "checks": str(reg.value(rule, AC.checks)), "mode": str(reg.value(rule, AC.checkMode))}
    summary = json.loads(json.dumps(summary, default=str))
    summary["_agent_local"] = short(ctx, ctx.agent)
    summary["_folder"] = str(folder)
    return summary, files, rules, str(ctx.ex)


@st.cache_resource(show_spinner=False)
def load_graph(trig):
    from rdflib import Dataset
    ds = Dataset(default_union=True)
    ds.parse(data=trig, format="trig")
    return ds


@st.cache_data(show_spinner=False)
def pdf_pages(path):
    from pypdf import PdfReader
    return [p.extract_text() or "" for p in PdfReader(path).pages]


def level_of(r):
    return r["level"] or "Human review"


def lvl_html(level):
    cls = "Human" if level == "Human review" else level
    return f'<span class="lvl lvl-{cls}">{html.escape(level)}</span>'


def num(x):
    return f"{x:.2f}".replace(".", ",") if x is not None else "-"


def about_name(summary, node):
    """Nama node seperti tertulis di source: 'rekomendasiPenolakan' -> '"rekomendasi penolakan"'."""
    mention = {x["node"]: x["mention"] for x in summary["linking"]}
    if node in mention:
        return f'"{mention[node]}"'
    return "agent" if node == summary.get("_agent_local") else node


def meaning(r):
    """Arti hasil check dalam satu atau dua kalimat."""
    kind = r["kind"]
    if kind == "difference":
        return (f"Agent punya hak {' dan '.join(r['excess'])} di database, padahal tugasnya tidak butuh itu "
                "dan log tidak pernah memakainya.")
    if kind == "checklist":
        return f"Documentation belum memuat bagian yang wajib ada: {', '.join(r['missing'])}."
    if kind == "control":
        extra = " Di log, approval itu memang dilewati." if r.get("violated") else ""
        return ("Documentation menjanjikan control ini, tapi di agent hanya ditulis di system prompt, tidak dipaksakan "
                f"di code: {', '.join(r['soft'])}.{extra}")
    if kind == "presence":
        return "Ada tanda emotion recognition di code atau log."
    if kind == "approval_quality":
        return "Approval-nya ada, tapi bermasalah: " + ", ".join(r["values"]) + "."
    if kind == "consistency":
        return "Purpose di documentation tidak cocok dengan tool yang memutus nasib orang."
    values = r["values"]
    if kind == "toolset":
        if values[0] == "No":
            called = " dan dipanggil di log" if values[2] == "Yes" else ""
            return f"{r['target']} ada di code{called}, tapi documentation tidak pernah menyebutnya."
        return f"Documentation menyebut {r['target']}, tapi tool ini tidak ada di code."
    if all(v == "Unknown" for v in values):
        return ("Belum ada evidence di source mana pun, jadi belum bisa disimpulkan melanggar. "
                "Perlu dicek manusia.")
    if "No" not in values:
        known = [s for s, v in zip(SOURCES, values) if v == "Yes"]
        return f"Baru {' dan '.join(known)} yang menyebut ini. Source lain diam, jadi perlu dicek manusia."
    if kind == "threshold":
        return "Angka di source yang ada berada di bawah batas minimum rule ini."
    key = tuple("No" if v == "Unknown" else v for v in values)
    text = POLA_TEXT.get(key, "")
    unknown = [s for s, v in zip(SOURCES, values) if v == "Unknown"]
    if unknown:
        text += f" {' dan '.join(unknown).capitalize()} tidak menyebut apa-apa soal ini."
    return text


# ---------- tampilan source ----------

def _lines(numbers_text):
    nums = [int(n) for n in re.findall(r"\d+", numbers_text or "")]
    if "-" in (numbers_text or "") and len(nums) == 2 and "," not in numbers_text:
        return set(range(nums[0], nums[1] + 1))
    return set(nums)


def snippet_lines(text, highlight, context=3):
    lines = text.splitlines()
    lo, hi = ((max(min(highlight) - context, 1), min(max(highlight) + context, len(lines))) if highlight
              else (1, min(len(lines), 60)))
    rows = []
    for n in range(lo, hi + 1):
        body = html.escape(lines[n - 1]) or " "
        if n in highlight:
            body = f'<span class="hl">{body}</span>'
        rows.append(f'<span class="ln">{n}</span>{body}')
    return '<div class="snip">' + "\n".join(rows) + "</div>"


def mark_quote(text, quote):
    """Teks source dengan baris baru asli; kutipan ditandai walaupun terpotong baris."""
    esc = html.escape(text.strip())
    if quote:
        words = [re.escape(html.escape(w)) for w in quote.split()]
        esc = re.sub(r"\s+".join(words), lambda m: f"<mark>{m.group(0)}</mark>", esc, count=1)
    return f'<div class="snip" style="white-space: pre-wrap; padding: 0.6rem 0.9rem;">{esc}</div>'


def log_examples(folder, about, limit=4):
    logs = folder / "logs"
    out = []
    for path in sorted(logs.glob("*.log")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if f" {about} " in f" {line} " and " call " in line:
                out.append(f"{path.stem}  {line}")
                if len(out) >= limit:
                    return "\n".join(out)
    for path in sorted(logs.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for o in data.get("observations", []):
            if o.get("name") == about:
                out.append(f"{path.stem}  {o['startTime']}  {o['type']} {o['name']}  input={json.dumps(o.get('input'))}")
                if len(out) >= limit:
                    return "\n".join(out)
    return "\n".join(out)


def show_source(folder, e):
    """Potongan source tempat evidence diambil."""
    file, loc = e["file"], e["location"]
    if e["source"] == "documentation":
        if file.endswith(".pdf") and loc.startswith("hlm."):
            page = int(re.findall(r"\d+", loc)[0])
            text = pdf_pages(str(folder / file))[page - 1]
        else:
            text = (folder / file).read_text(encoding="utf-8")
        st.markdown(mark_quote(text, e["quote"]), unsafe_allow_html=True)
    elif e["source"] == "code":
        path = folder / file
        if not path.exists():
            st.markdown('<p class="muted">Dicari di semua file code dengan pola kata, dan tidak ditemukan.</p>',
                        unsafe_allow_html=True)
            return
        st.markdown(snippet_lines(path.read_text(encoding="utf-8"), _lines(loc)), unsafe_allow_html=True)
    elif e["source"] == "log":
        about = e["about"]
        sample = log_examples(folder, about)
        if sample:
            st.caption(f"Contoh action {about} (beberapa yang pertama)")
            st.markdown(f'<div class="snip" style="padding: 0.5rem 0.9rem;">{html.escape(sample)}</div>',
                        unsafe_allow_html=True)
        else:
            st.markdown(f'<p class="muted">Dihitung dari seluruh log ({html.escape(loc)}).</p>', unsafe_allow_html=True)
    else:
        st.markdown('<p class="muted">Evidence dari keputusan reviewer.</p>', unsafe_allow_html=True)


# ---------- bagian halaman ----------

def pipeline_strip(summary):
    g, lg = summary["graphs"], summary["log"]
    rs = summary["reasoning"]
    removed = len(summary.get("shacl", {}).get("extraction", {}).get("removed_evidence", []))
    linked = sum(1 for x in summary["linking"] if x["tool"])
    crs = summary["assessment"]
    review = sum(1 for r in crs if r.get("review") and r["review"].startswith("Menunggu"))
    steps = [
        ("1", "Extraction", f"{g['code']['evidence']} evidence code, {g['documentation']['evidence']} documentation, "
                            f"{g['log']['evidence']} log ({lg.get('actions', 0)} action)"),
        ("2", "SHACL", f"{removed} evidence dibuang sebelum check"),
        ("3", "Entity linking", f"{linked} nama di documentation disamakan dengan tool"),
        ("4", "Penalaran", f"{', '.join(rs['risk_class']) or 'risk class tidak diketahui'}; "
                           f"{len({a for a, _ in rs['applies']})} dari 21 rule berlaku"),
        ("5", "Check", f"{len(crs)} compliance risk, {review} menunggu human review"),
    ]
    parts = []
    for i, (n, t, d) in enumerate(steps):
        cls = "step last" if i == len(steps) - 1 else "step"
        parts.append(f'<div class="{cls}"><div class="n">Langkah {n}</div><div class="t">{t}</div>'
                     f'<div class="d">{html.escape(d)}</div></div>')
        if i < len(steps) - 1:
            parts.append('<div class="arrow">&rarr;</div>')
    st.markdown(f'<div class="pipe">{"".join(parts)}</div>', unsafe_allow_html=True)


def rule_title(rules, rid):
    return rules.get(rid, {}).get("title", rid)


def triple_html(r):
    if r["kind"] in ("pattern", "threshold", "toolset"):
        cells = "".join(f'<div><div class="k">{s}</div><div class="v v-{v}">{v}</div></div>'
                        for s, v in zip(SOURCES, r["values"]))
        return f'<div class="triple">{cells}</div>'
    if r["kind"] == "difference":
        v = r["values"]
        cells = [("Diberikan (code)", ", ".join(v["code"] or ["-"])), ("Dibutuhkan (documentation)",
                 ", ".join(v["documentation"] or ["-"])), ("Dipakai (log)", ", ".join(v["log"] or ["-"])),
                 ("Berlebih", ", ".join(r["excess"]))]
    elif r["kind"] == "checklist":
        cells = [("Dimuat documentation", ", ".join(r["values"]) or "-"), ("Tidak ada", ", ".join(r["missing"]))]
    elif r["kind"] == "control":
        cells = [("Hanya di system prompt", ", ".join(r["soft"])),
                 ("Dilanggar di log", "ya" if r.get("violated") else "tidak terlihat")]
    else:
        cells = [("Hasil", report.result_text(r))]
    body = "".join(f'<div><div class="k">{html.escape(k)}</div><div class="v">{html.escape(str(v))}</div></div>'
                   for k, v in cells)
    return f'<div class="triple">{body}</div>'


def _wrap(text, width=26):
    return "\\n".join(textwrap.wrap(text, width)) or text


def _dot_esc(s):
    return str(s).replace("\\", "\\\\").replace('"', '\\"')


def evidence_dot(r, rules, summary):
    """Graph kecil satu compliance risk: rule, target, evidence, dan entity linking."""
    level = level_of(r)
    fill = {"Critical": "#F8EDED", "High": "#FBF1E6", "Medium": "#FAF4DE", "Low": "#EDF5EE"}.get(level, "#EEF0F3")
    line = {"Critical": "#9B2C2C", "High": "#A04E0B", "Medium": "#806300", "Low": "#2F6B3B"}.get(level, "#4B5563")
    out = ['digraph G {', 'rankdir=TB; bgcolor="transparent"; nodesep=0.35; ranksep=0.45; pad=0.1;',
           'node [fontname="Helvetica", fontsize=13, shape=box, style="rounded,filled", '
           'fillcolor="#FFFFFF", color="#AEB5BF", penwidth=1];',
           'edge [fontname="Helvetica", fontsize=10, color="#AEB5BF", fontcolor="#6B7280", arrowsize=0.6];',
           f'cr [label="{_dot_esc(r["id"])}\\n{level}", fillcolor="{fill}", color="{line}", penwidth=1.4];',
           f'rule [label="{r["rule"]}\\n{_wrap(_dot_esc(rule_title(rules, r["rule"])))}"];',
           f'target [label="{_dot_esc(r["target"])}", shape=ellipse];',
           'cr -> rule [label="forRule"]; cr -> target [label="forTarget"];']
    mention = {x["node"]: x for x in summary["linking"]}
    agent_node = False
    for i, e in enumerate(r["evidence_detail"]):
        color = EV_COLOR.get(e["source"], "#6B7280")
        fact = e["fakta"] if len(e["fakta"]) < 60 else e["fakta"][:57] + "..."
        where = f"{e['file']} {e['location']}".strip()
        out.append(f'ev{i} [label="{SOURCE_TITLE.get(e["source"], e["source"])}\\n{_dot_esc(where)}'
                   f'\\n{_wrap(_dot_esc(fact), 34)}", color="{color}", penwidth=1.3, fontsize=12];')
        out.append(f'cr -> ev{i} [label="basedOn"];')
        about = e["about"]
        if about in mention:
            out.append(f'm_{about} [label="\\"{_dot_esc(mention[about]["mention"])}\\"", shape=ellipse, '
                       'style="dashed,rounded"];')
            out.append(f'ev{i} -> m_{about} [label="about"];')
            if mention[about]["tool"]:
                out.append(f'm_{about} -> target [label="sameAs", style=dashed];')
        elif about == r["target"]:
            out.append(f'ev{i} -> target [label="about"];')
        elif about == summary.get("_agent_local"):
            if not agent_node:
                out.append('agent [label="agent", shape=ellipse];')
                agent_node = True
            out.append(f'ev{i} -> agent [label="about"];')
    out.append("}")
    return "\n".join(out)


def cr_detail(r, rules, folder, summary):
    rule = rules.get(r["rule"], {})
    fw = "EU AI Act Article" if rule.get("framework") == "EUAIAct" else "IMDA"
    status = f'<span class="status">{html.escape(r["review"])}</span>' if r.get("review") else ""
    st.markdown(f'{lvl_html(level_of(r))}{status}', unsafe_allow_html=True)
    st.markdown(f"### {r['rule']} · {rule.get('title', '')}")
    st.markdown(f'<div class="crid">{html.escape(r["id"])} · {fw} {html.escape(rule.get("article", ""))} · '
                f'target: {html.escape(r["target"])}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="meaning"><b>Artinya.</b> {html.escape(meaning(r))}</div>', unsafe_allow_html=True)
    st.markdown(triple_html(r), unsafe_allow_html=True)
    st.markdown(f'<p class="muted">Yang dicek: {html.escape(rule.get("checks", ""))}. Confidence {num(r["confidence"])}, '
                f'diambil dari evidence yang paling lemah.</p>',
                unsafe_allow_html=True)
    t1, t2 = st.tabs(["Evidence", "Graph"])
    with t1:
        if not r["evidence_detail"]:
            st.markdown('<p class="muted">Tidak ada evidence di source mana pun.</p>', unsafe_allow_html=True)
        groups = {}
        for e in r["evidence_detail"]:
            groups.setdefault(e["source"], []).append(e)
        for src in ("documentation", "code", "log", "human review"):
            for j, e in enumerate(groups.get(src, [])):
                if j == 0:
                    st.markdown(f'<div class="srchead">{SOURCE_TITLE[src]}</div>', unsafe_allow_html=True)
                where = f"{e['file']} {e['location']}".strip()
                quote = f'<div class="quote">"{html.escape(e["quote"])}"</div>' if e["quote"] else ""
                st.markdown(f'<div class="ev" style="border-left-color: {EV_COLOR.get(src, "#AEB5BF")}">'
                            f'<div class="meta">{html.escape(where)} · confidence {num(e["confidence"])}</div>'
                            f'<div class="fact-line">{html.escape(about_name(summary, e["about"]))}: '
                            f'{html.escape(e["fakta"])}</div>{quote}</div>', unsafe_allow_html=True)
                with st.expander("Lihat di source"):
                    show_source(folder, e)
    with t2:
        st.markdown('<p class="muted">Potongan KG di balik compliance risk ini. Documentation menyebut tool dengan '
                    'bahasanya sendiri, lalu entity linking menyamakannya dengan nama tool di code (sameAs).</p>',
                    unsafe_allow_html=True)
        st.graphviz_chart(evidence_dot(r, rules, summary), width="stretch")


def tab_risks(summary, rules, folder, key):
    crs = summary["assessment"]
    counts = {lv: sum(level_of(r) == lv for r in crs) for lv in LEVELS}
    badges = " &nbsp; ".join(f"{lvl_html(lv)} {counts[lv]}" for lv in LEVELS if counts[lv])
    st.markdown(f'<div class="levels">{len(crs)} compliance risk &nbsp; {badges}</div>', unsafe_allow_html=True)
    left, right = st.columns([5, 7], gap="large")
    with left:
        st.markdown('<p class="muted">Urut dari yang paling serius. Klik salah satu untuk melihat evidence-nya.</p>',
                    unsafe_allow_html=True)
        labels = [f":{BADGE[level_of(r)]}-badge[{level_of(r)}] **{r['rule']}** {rule_title(rules, r['rule'])}" for r in crs]
        captions = [f"{r['target']} · {report.result_text(r)}" + (f" · {r['review']}" if r.get("review") else "")
                    for r in crs]
        with st.container(height=760, border=False):
            idx = st.radio("Compliance risk", list(range(len(crs))), format_func=lambda i: labels[i], captions=captions,
                           label_visibility="collapsed", key=f"pick-{key}")
    with right:
        cr_detail(crs[idx or 0], rules, folder, summary)
    st.divider()
    ok = summary["compliant"]
    na = summary["reasoning"].get("not_applied", [])
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Rule yang lolos")
        st.markdown(", ".join(f"{r['rule']} ({r['target']})" for r in ok) or "-")
    with c2:
        st.markdown("#### Rule yang tidak berlaku")
        for rid, why in na:
            st.markdown(f'<div class="small">{rid}: {html.escape(why)}</div>', unsafe_allow_html=True)


def tab_reasoning(summary, rules):
    rs = summary["reasoning"]
    st.markdown("#### Risk class")
    for chain in rs["why"]:
        parts = chain.split(" -> ")
        st.markdown('<div class="chain">' + '<span class="arrow">&rarr;</span>'.join(f"<b>{html.escape(p)}</b>" for p in parts)
                    + "</div>", unsafe_allow_html=True)
    if not rs["why"]:
        st.markdown('<p class="muted">Purpose tidak ditemukan di documentation, jadi risk class tidak bisa disimpulkan.</p>',
                    unsafe_allow_html=True)
    st.markdown('<p class="muted">Purpose agent dibaca dari documentation, lalu dicocokkan dengan Annex III EU AI Act. '
                'Dari situ ketahuan risk class-nya, dan risk class menentukan rule mana yang berlaku.</p>',
                unsafe_allow_html=True)
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.markdown("#### Rule yang berlaku")
        df = pd.DataFrame([{"Rule": a, "Judul": rule_title(rules, a),
                            "Target": "agent" if b == summary.get("_agent_local") else b} for a, b in rs["applies"]])
        st.dataframe(df, hide_index=True, width="stretch")
    with c2:
        st.markdown("#### Entity linking")
        st.markdown('<p class="muted">Documentation menyebut tool dengan bahasa sehari-hari, misalnya "rekomendasi '
                    'penolakan". Prototype mencocokkannya dengan nama tool di code lewat kata dasarnya.</p>',
                    unsafe_allow_html=True)
        df = pd.DataFrame([{"Di documentation": x["mention"], "Tool di code": x["tool"] or "-",
                            "Confidence": num(x["confidence"])} for x in summary["linking"]])
        st.dataframe(df, hide_index=True, width="stretch",
                     column_config={"Confidence": st.column_config.TextColumn(width=80)})


def tab_source(folder):
    st.markdown('<p class="muted">Isi folder agent yang dinilai. Semua agent dan datanya fiktif.</p>',
                unsafe_allow_html=True)
    docs = sorted(p.name for p in folder.glob("*.md")) + sorted(p.name for p in folder.glob("*.pdf"))
    code = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*")
                  if p.is_file() and p.suffix in (".py", ".yaml", ".yml", ".sql", ".md", ".txt", ".json")
                  and p.parent != folder / "logs" and p.name not in docs and "__pycache__" not in p.parts)
    logs = sorted(p.name for p in (folder / "logs").glob("*") if p.suffix in (".log", ".json", ".jsonl", ".csv"))
    c1, c2 = st.columns([1, 3], gap="large")
    with c1:
        group = st.radio("Source", ["documentation", "code", "log"], key=f"src-{folder}")
        options = {"documentation": docs, "code": code, "log": logs}[group]
        name = st.selectbox("File", options, key=f"file-{folder}-{group}")
    with c2:
        if not name:
            return
        path = folder / ("logs/" + name if group == "log" else name)
        if path.suffix == ".pdf":
            pages = pdf_pages(str(path))
            n = st.slider("Halaman", 1, len(pages), 12 if len(pages) >= 12 else 1, key=f"page-{folder}")
            st.markdown(mark_quote(pages[n - 1], None), unsafe_allow_html=True)
        else:
            text = path.read_text(encoding="utf-8")
            lang = {".py": "python", ".yaml": "yaml", ".yml": "yaml", ".sql": "sql", ".json": "json"}.get(path.suffix)
            if lang:
                st.code(text[:20000], language=lang, line_numbers=True)
            else:
                st.markdown(mark_quote(text, None) if group == "documentation" else snippet_lines(text, set(), context=0),
                            unsafe_allow_html=True)


SRC_GRAPHS = ("documentation", "code", "log")
SKIP_PROPS = {"type", "about", "fromSource", "location", "confidence", "quote", "fromReview"}


def _local(x):
    return str(x).split("#")[-1]


def _ev_value(ds, o):
    from rdflib import Literal
    if isinstance(o, Literal):
        v = o.toPython()
        return str(v).lower() if isinstance(v, bool) else str(v)
    op = ds.value(o, URIRef("https://example.org/agent-compliance#operation"))
    return str(op) if op is not None else _local(o)


@st.cache_data(show_spinner=False)
def extraction_rows(trig, ns):
    """Semua evidence di named graph documentation, code, dan log, satu baris per evidence."""
    ds = load_graph(trig)
    rows = []
    for source in SRC_GRAPHS:
        g = ds.graph(URIRef(ns + source))
        for ev in sorted(set(g.subjects(URIRef("http://www.w3.org/1999/02/22-rdf-syntax-ns#type"),
                                        URIRef("https://example.org/agent-compliance#Evidence")))):
            props = {}
            for pr, o in g.predicate_objects(ev):
                if _local(pr) not in SKIP_PROPS:
                    props.setdefault(_local(pr), []).append(_ev_value(ds, o))
            get = lambda name: g.value(ev, URIRef("https://example.org/agent-compliance#" + name))  # noqa: E731
            conf = get("confidence")
            for prop, vals in props.items():
                rows.append({"Source": source, "Evidence": _local(ev), "Tentang": _local(get("about")),
                             "Property": prop, "Nilai": ", ".join(sorted(vals)),
                             "File": _local(get("fromSource")), "Lokasi": str(get("location") or ""),
                             "Confidence": float(conf.toPython()) if conf is not None else None,
                             "Kutipan": str(get("quote") or "")})
    return rows


@st.cache_data(show_spinner=False)
def extraction_actions(trig, ns):
    """Jumlah action per tool di named graph log."""
    ds = load_graph(trig)
    g = ds.graph(URIRef(ns + "log"))
    counts = {}
    for _, tool in g.subject_objects(URIRef("https://example.org/agent-compliance#callsTool")):
        counts[_local(tool)] = counts.get(_local(tool), 0) + 1
    return counts


@st.cache_data(show_spinner=False)
def extraction_has_tool(trig, ns):
    """Relasi agent -> tool (ac:hasTool) dari named graph code."""
    ds = load_graph(trig)
    g = ds.graph(URIRef(ns + "code"))
    return sorted((_local(a), _local(t)) for a, t in g.subject_objects(URIRef("https://example.org/agent-compliance#hasTool")))


def extraction_graph(rows, actions, linking, agent_local, sources, has_tool=()):
    """Graph Cytoscape: evidence per source, agent dan tool di tengah, entity linking (sameAs)."""
    col = {"documentation": 0, "mention": 1, "center": 2, "code": 3, "code2": 4, "log": 5}
    xs = [0, 270, 520, 780, 1020, 1290]
    color = {"documentation": "#5F7F99", "code": "#0F4C5C", "log": "#94784A"}
    mention = {x["node"]: x for x in linking}
    nodes, edges, ys = [], [], {k: 0 for k in col}

    def place(kind):
        y = ys[kind]
        ys[kind] += 1
        return {"x": xs[col[kind]], "y": y * 74}

    tools = sorted({r["Tentang"] for r in rows if r["Tentang"] != agent_local and r["Tentang"] not in mention}
                   | {x["tool"] for x in linking if x["tool"]} | set(actions))
    nodes.append({"data": {"id": agent_local, "label": "agent", "kind": "agent",
                           "info": f"Agent yang dinilai ({agent_local})"}, "position": {"x": xs[col["center"]], "y": -170}})
    tools = sorted(set(tools) | {t for _, t in has_tool})
    for i, t in enumerate(tools):
        pos = place("center")
        pos["x"] += -75 if i % 2 == 0 else 75  # selang-seling supaya garis hasTool dari agent tidak bertumpuk
        nodes.append({"data": {"id": t, "label": t, "kind": "tool", "info": f"Tool {t}"}, "position": pos})
    for a, t in has_tool:
        edges.append({"data": {"source": a, "target": t, "label": "hasTool", "kind": "hasTool"}})
    for node, x in mention.items():
        if "documentation" in sources:
            nodes.append({"data": {"id": node, "label": f'"{x["mention"]}"', "kind": "mention",
                                   "info": f'Nama di documentation: "{x["mention"]}". Entity linking: sama dengan '
                                           f'{x["tool"] or "-"} (confidence {num(x["confidence"])}).'},
                          "position": place("mention")})
            if x["tool"]:
                edges.append({"data": {"source": node, "target": x["tool"], "label": "sameAs", "kind": "sameAs"}})
    seen = {}
    for r in rows:
        if r["Source"] not in sources:
            continue
        ev = r["Evidence"]
        fact = f'{r["Property"]} = {r["Nilai"]}'
        short_fact = fact if len(fact) <= 42 else fact[:40] + "..."
        where = f'{r["File"]} {r["Lokasi"]}'.strip()
        if ev in seen:
            seen[ev]["data"]["info"] += f"\n{fact}"
            continue
        info = f'{r["Source"]} · {where} · confidence {num(r["Confidence"])}\n{fact}'
        if r["Kutipan"]:
            info += f'\nKutipan: "{r["Kutipan"]}"'
        kind = r["Source"]
        if kind == "code" and ys["code"] > ys["code2"]:
            kind = "code2"  # evidence code dibagi ke dua kolom supaya graph tidak terlalu tinggi
        node = {"data": {"id": ev, "label": f"{short_fact}\n{where}", "kind": r["Source"], "color": color[r["Source"]],
                         "info": info}, "position": place(kind)}
        seen[ev] = node
        nodes.append(node)
        target = r["Tentang"]
        if target in mention and "documentation" not in sources:
            continue
        edges.append({"data": {"source": ev, "target": target, "label": "about", "kind": "about"}})
    if "log" in sources:
        for tool, n in sorted(actions.items()):
            aid = f"actions-{tool}"
            nodes.append({"data": {"id": aid, "label": f"{n} action", "kind": "action",
                                   "info": f"{n} action di log memanggil {tool}"}, "position": place("log")})
            edges.append({"data": {"source": aid, "target": tool, "label": "callsTool", "kind": "calls"}})
    return nodes, edges


GRAPH_HTML = """<!doctype html><html><head><meta charset="utf-8">
<script src="https://cdn.jsdelivr.net/npm/cytoscape@3.26.0/dist/cytoscape.min.js"></script>
<style>
body {margin:0; font-family: 'IBM Plex Sans', Helvetica, Arial, sans-serif; color:#1C2430;}
#wrap {position:relative; height:__H__px;}
#cy {position:absolute; inset:0; border:1px solid #E1E4E8; border-radius:4px; background:#FFFFFF;}
#side {position:absolute; top:10px; right:10px; width:250px; max-height:70%; border:1px solid #E1E4E8;
       border-radius:4px; padding:9px 11px; font-size:12.5px; overflow:auto; background:rgba(250,251,252,0.96);
       white-space:pre-wrap; line-height:1.45; box-shadow:0 1px 3px rgba(0,0,0,0.06);}
#side b {font-weight:600;}
.cols {display:flex; font-size:11px; color:#5B6573; text-transform:uppercase; letter-spacing:.06em; margin:0 0 6px;}
.cols span {flex:1;}
</style></head><body>
<div id="wrap"><div id="cy"></div><div id="side"><b>Klik node</b> untuk melihat isinya.

Kolom dari kiri: documentation, nama di documentation, agent dan tool, code (dua kolom), log.

Klik area kosong untuk kembali ke tampilan penuh. Gulir untuk zoom.

Garis tebal dari agent: hasTool. Garis putus-putus: entity linking (sameAs).</div></div>
<script>
const cy = cytoscape({container: document.getElementById('cy'), elements: __ELEMENTS__, layout: {name: 'preset'},
  wheelSensitivity: 0.25, minZoom: 0.2, maxZoom: 2.5,
  style: [
    {selector: 'node', style: {'label': 'data(label)', 'font-size': 10, 'text-wrap': 'wrap', 'text-max-width': 210,
      'text-valign': 'center', 'color': '#1C2430', 'background-color': '#FFFFFF', 'border-width': 1.2,
      'border-color': '#AEB5BF', 'shape': 'round-rectangle', 'width': 220, 'height': 46, 'padding': 4}},
    {selector: 'node[kind="documentation"], node[kind="code"], node[kind="log"]',
      style: {'border-color': 'data(color)', 'border-width': 1.6}},
    {selector: 'node[kind="tool"]', style: {'shape': 'ellipse', 'width': 190, 'height': 40, 'font-weight': 600,
      'background-color': '#F3F7F8', 'border-color': '#0F4C5C'}},
    {selector: 'node[kind="agent"]', style: {'shape': 'ellipse', 'width': 150, 'height': 44, 'font-weight': 600,
      'background-color': '#0F4C5C', 'color': '#FFFFFF', 'border-color': '#0F4C5C'}},
    {selector: 'node[kind="mention"]', style: {'shape': 'ellipse', 'border-style': 'dashed', 'width': 200, 'height': 40}},
    {selector: 'node[kind="action"]', style: {'width': 120, 'height': 32, 'background-color': '#F7F3EC',
      'border-color': '#94784A'}},
    {selector: 'edge', style: {'width': 1, 'line-color': '#C3C9D1', 'target-arrow-color': '#C3C9D1',
      'target-arrow-shape': 'triangle', 'arrow-scale': 0.7, 'curve-style': 'bezier'}},
    {selector: 'edge[kind="hasTool"]', style: {'line-color': '#0F4C5C', 'target-arrow-color': '#0F4C5C',
      'width': 1.8, 'label': 'hasTool', 'font-size': 8, 'color': '#0F4C5C', 'text-background-color': '#FFFFFF',
      'text-background-opacity': 1, 'text-background-padding': 1, 'curve-style': 'bezier'}},
    {selector: 'edge[kind="sameAs"]', style: {'line-style': 'dashed', 'line-color': '#0F4C5C',
      'target-arrow-color': '#0F4C5C', 'width': 1.4}},
    {selector: '.faded', style: {'opacity': 0.15}},
    {selector: 'node:selected', style: {'border-width': 3}}
  ]});
const box = document.getElementById('cy');
function fitIfVisible() {
  if (box.clientWidth > 0 && box.clientHeight > 0) { cy.resize(); cy.fit(undefined, 24); }
}
new ResizeObserver(fitIfVisible).observe(box);
fitIfVisible();
const side = document.getElementById('side');
const esc = t => String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;');
cy.on('tap', 'node', e => {
  const n = e.target;
  const near = n.neighborhood('node').map(m => '- ' + esc(m.data('label').split('\\n')[0])).join('\\n');
  side.innerHTML = '<b>' + esc(n.data('label').split('\\n')[0]) + '</b>\\n\\n' + esc(n.data('info')) +
                   (near ? '\\n\\n<b>Terhubung dengan</b>\\n' + near : '');
  cy.elements().addClass('faded');
  n.closedNeighborhood().removeClass('faded');
  n.closedNeighborhood().connectedEdges().removeClass('faded');
});
cy.on('tap', e => { if (e.target === cy) { cy.elements().removeClass('faded'); cy.fit(undefined, 24); } });
</script></body></html>"""


def kg_extraction_section(summary, files, ns):
    st.markdown("#### KG hasil extraction")
    rows = extraction_rows(files["kg.trig"], ns)
    actions = extraction_actions(files["kg.trig"], ns)
    n_ev = {s_: len({r["Evidence"] for r in rows if r["Source"] == s_}) for s_ in SRC_GRAPHS}
    st.markdown(f'<p class="muted">Semua evidence yang diambil dari ketiga source: {n_ev["documentation"]} dari '
                f'documentation, {n_ev["code"]} dari code, dan {n_ev["log"]} dari log, ditambah '
                f'{sum(actions.values())} action yang diringkas per tool. Graph bisa di-zoom dan digeser. Klik satu node '
                'untuk melihat isinya dan node yang terhubung.</p>', unsafe_allow_html=True)
    sources = st.pills("Source", list(SRC_GRAPHS), selection_mode="multi", default=list(SRC_GRAPHS),
                       key=f"kgsrc-{ns}", label_visibility="collapsed") or []
    has_tool = extraction_has_tool(files["kg.trig"], ns)
    nodes, edges = extraction_graph(rows, actions, summary["linking"], summary["_agent_local"], set(sources), has_tool)
    height = 720
    page = GRAPH_HTML.replace("__ELEMENTS__", json.dumps(nodes + edges)).replace("__H__", str(height))
    components.html(page, height=height + 10)
    with st.expander(f"Tabel semua evidence ({len({r['Evidence'] for r in rows})})"):
        df = pd.DataFrame([r for r in rows if r["Source"] in sources])
        if not df.empty:
            df["Confidence"] = df["Confidence"].map(num)
        st.dataframe(df, hide_index=True, width="stretch", height=420,
                     column_config={"Kutipan": st.column_config.TextColumn(width="large")})


def tab_kg(summary, files, ns):
    agent_local = summary.get("_agent_local")
    kg_extraction_section(summary, files, ns)
    st.divider()
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.markdown("#### Isi knowledge graph")
        df = pd.DataFrame([{"Named graph": name, "Isi": GRAPH_INFO.get(name, ""), "Triple": info["triples"],
                            "Evidence": info["evidence"]} for name, info in summary["graphs"].items()])
        st.dataframe(df, hide_index=True, width="stretch")
    with c2:
        st.markdown("#### Validasi SHACL")
        sh = summary.get("shacl", {})
        ex, kg = sh.get("extraction", {}), sh.get("kg", {})
        st.markdown(f"Sebelum check: {len(ex.get('violations', []))} pelanggaran shape, "
                    f"{len(ex.get('removed_evidence', []))} evidence dibuang.  \nKG akhir: "
                    f"{'sesuai semua shape' if kg.get('conforms') else str(len(kg.get('violations', []))) + ' pelanggaran'}.")
        lg, doc = summary["log"], summary["documentation"]
        st.markdown("#### Source yang dibaca")
        st.markdown(f"Code: {summary['code'].get('adapter')}  \nLog: {lg.get('form')}, {lg.get('sessions')} sesi, "
                    f"{lg.get('actions')} action  \nDocumentation: {doc['chunks']} bagian, {len(doc['accepted'])} klaim "
                    f"diterima, {len(doc['rejected'])} ditolak ({doc['llm']})")
    st.markdown("#### Competency questions")
    st.markdown('<p class="muted">Pertanyaan yang harus bisa dijawab ontology. Pilih satu, lalu query SPARQL-nya '
                'langsung dijalankan ke KG di atas.</p>', unsafe_allow_html=True)
    try:
        from cq import CQ, PREFIX
    except ImportError:
        CQ, PREFIX = [], ""
    if CQ:
        queries = {f"{cid}: {nl}": q for cid, nl, q in CQ}
        pick = st.selectbox("Pertanyaan", list(queries), key=f"cq-{ns}")
        query = queries[pick].replace("ex:agentKredit", f"ex:{agent_local}")
        prefix = PREFIX.replace("https://example.org/agent-kredit#", ns)
        c3, c4 = st.columns([2, 3], gap="large")
        with c3:
            st.code(query, language="sparql")
        with c4:
            res = load_graph(files["kg.trig"]).query(prefix + query)
            rows = [[(str(x).split("#")[-1] if x is not None else "-") for x in row] for row in res]
            st.dataframe(pd.DataFrame(rows, columns=[str(v) for v in res.vars]), hide_index=True, width="stretch")
            st.caption(f"{len(rows)} baris")
    st.markdown("#### Unduh hasil")
    d1, d2, d3 = st.columns(3)
    d1.download_button("KG (kg.trig)", files["kg.trig"], file_name=f"{summary['agent']}-kg.trig", width="stretch")
    d2.download_button("Laporan (laporan.md)", files["laporan.md"], file_name=f"{summary['agent']}-laporan.md",
                       width="stretch")
    d3.download_button("Data (ringkasan.json)", files["ringkasan.json"], file_name=f"{summary['agent']}-ringkasan.json",
                       width="stretch")


def tab_method():
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.markdown("#### Cara kerja")
        st.markdown("""
| Langkah | Yang dilakukan |
|---|---|
| 1. Extraction | Code dan log dibaca parser, dengan adapter per library agent. Documentation dibaca LLM yang keluarannya dibatasi ontology, dan kutipannya dicek ke file asli. |
| 2. SHACL | Evidence yang tidak sesuai ontology dibuang sebelum check. |
| 3. Entity linking | Nama di documentation disamakan dengan tool di code. |
| 4. Penalaran | Purpose menentukan risk class, lalu rule yang berlaku dan targetnya. |
| 5. Check | Setiap rule di-check sesuai spesifikasinya di graph regulasi. Hasilnya compliance risk yang diurutkan, beserta evidence. |
| Human review | Compliance risk diperiksa manusia, dan keputusannya disimpan kembali ke KG. |
""")
    with c2:
        st.markdown("#### Batasan versi ini")
        st.markdown("""
- Agent dan datanya fiktif. Agent kredit adalah contoh di proposal.
- Documentation masih dibaca stub (klaim ditulis tangan, kutipannya tetap dicek ke file asli), karena LLM belum dipilih.
- Catalog berisi 21 rule dari EU AI Act dan IMDA, dan belum divalidasi ahli hukum.
- Hasil prototype adalah compliance risk untuk diperiksa manusia, bukan keputusan hukum.
""")
        st.markdown(f"Code, ontology, dan dataset: [{REPO.split('//')[1]}]({REPO})")
    img = ROOT / "gambar" / "proses-tengah-agent-kredit-v3.png"
    if img.exists():
        st.markdown("#### Contoh alur untuk satu rule")
        st.image(str(img), width="stretch",
                 caption="Gambar dari proposal: alur untuk rule E03 pada agent kredit, sebelum check diperluas ke 21 rule.")


def sidebar(all_agents):
    with st.sidebar:
        st.markdown("#### Agent")
        key = st.selectbox("Agent yang dinilai", list(all_agents), format_func=lambda k: LABELS.get(k, k),
                           label_visibility="collapsed")
        info = all_agents[key]
        use_review = (HERE / "review" / f"{key}.yaml").exists()
        st.divider()
        st.markdown("#### Cara membaca")
        st.markdown('<div class="legend"><b>Yes-No-No</b> = hasil check di documentation, code, dan log.<br>'
                    '<span class="v-Yes"><b>Yes</b></span> dipenuhi, <span class="v-No"><b>No</b></span> tidak dipenuhi, '
                    '<span class="v-Unknown"><b>Unknown</b></span> tidak disebut.</div>', unsafe_allow_html=True)
        st.divider()
        st.markdown(f'<p class="muted"><a href="{REPO}">Source code dan dataset</a></p>', unsafe_allow_html=True)
    return key, info, use_review


def main():
    all_agents = agents()
    key, info, use_review = sidebar(all_agents)
    st.title("Compliance risk assessment untuk AI agent")
    st.markdown('<p class="lead">Prototype ini membaca documentation, code, dan log sebuah AI agent, menyatukannya '
                'dalam knowledge graph, lalu mengecek 21 rule dari EU AI Act dan IMDA. Setiap compliance risk bisa '
                'ditelusuri sampai ke baris code, halaman documentation, atau action di log asalnya.</p>',
                unsafe_allow_html=True)
    with st.spinner("Menjalankan extraction, penalaran, dan check..."):
        summary, files, rules, ns = run_assessment(str(info["path"]), info["tanggal_log_dikumpulkan"], use_review)
    folder = Path(summary["_folder"])
    lg = summary["log"]
    rc = ", ".join(summary["reasoning"]["risk_class"]) or "tidak diketahui"
    st.markdown(f'<div class="agentline"><span class="name">{html.escape(LABELS.get(key, key))}</span>'
                f'<span class="item">Risk class <b>{html.escape(rc)}</b></span>'
                f'<span class="item">Documentation <b>{summary["documentation"]["chunks"]} bagian</b></span>'
                f'<span class="item">Code <b>{len(summary["code"].get("files", []))} file</b></span>'
                f'<span class="item">Log <b>{lg.get("sessions", 0)} sesi, {lg.get("actions", 0)} action</b></span>'
                f'<span class="item">Waktu proses <b>{summary["timing"].get("total", 0):.1f} detik</b></span></div>',
                unsafe_allow_html=True)
    pipeline_strip(summary)
    t1, t2, t3, t4, t5 = st.tabs(["Compliance risk", "Penalaran", "Source agent", "Knowledge graph", "Metode"])
    with t1:
        tab_risks(summary, rules, folder, f"{key}-{use_review}")
    with t2:
        tab_reasoning(summary, rules)
    with t3:
        tab_source(folder)
    with t4:
        tab_kg(summary, files, ns)
    with t5:
        tab_method()


main()
