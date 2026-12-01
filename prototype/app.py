"""Aplikasi web prototype: pilih agent, jalankan assessment, lalu telusuri compliance risk dan evidence-nya.

    streamlit run prototype/app.py        # dari folder induk (supaya .streamlit/config.toml terbaca)
"""
import csv
import html
import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "kg" / "scripts"))

import assess  # noqa: E402
from pipeline import report  # noqa: E402

REPO = "https://github.com/alifbintang1/ai-agent-compliance"
AGENT_LISTS = [ROOT / "dataset" / "agents.csv", HERE / "tests" / "fixtures" / "agents.csv"]
LABELS = {"agent-kredit": "Agent kredit",
          "agent-kredit-langgraph": "Agent kredit (LangChain)"}
LEVEL_ORDER = ["Critical", "High", "Medium", "Low", "Human review"]
SOURCES = ("documentation", "code", "log")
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
KIND_TEXT = {"pattern": "Yes/No/Unknown per source", "threshold": "batas angka", "difference": "selisih permission",
             "toolset": "daftar tool per source", "checklist": "elemen wajib documentation",
             "presence": "satu source cukup", "consistency": "purpose dibandingkan perilaku",
             "control": "control di code atau hanya di system prompt", "approval_quality": "kualitas approval"}

st.set_page_config(page_title="Compliance risk assessment AI agent", layout="wide",
                   initial_sidebar_state="expanded")

CSS = """
<style>
.block-container {padding-top: 2.2rem; max-width: 1280px;}
h1 {font-weight: 600; letter-spacing: -0.01em;}
h2, h3 {font-weight: 600;}
h4 {font-size: 1.08rem !important; font-weight: 600; margin-top: 0.6rem;}
.lead {color: #4A5563; font-size: 1.02rem; max-width: 760px; margin-top: -0.4rem;}
.facts {display: flex; flex-wrap: wrap; gap: 0; border: 1px solid #E1E4E8; border-radius: 4px; margin: 1.1rem 0 1.4rem;}
.fact {padding: 0.75rem 1.2rem; border-right: 1px solid #E1E4E8; min-width: 120px;}
.fact:last-child {border-right: none;}
.fact .k {font-size: 0.74rem; color: #5B6573; text-transform: uppercase; letter-spacing: 0.05em;}
.fact .v {font-size: 1.45rem; font-weight: 600; color: #1C2430; line-height: 1.5;}
.fact .s {font-size: 0.8rem; color: #5B6573;}
.lvl {display: inline-block; font-size: 0.76rem; font-weight: 600; padding: 1px 8px; border-radius: 3px;
      border: 1px solid; letter-spacing: 0.02em; vertical-align: middle;}
.lvl-Critical {color: #8E1B1B; border-color: #E8C4C4; background: #FBF1F1;}
.lvl-High {color: #9A4A07; border-color: #EBD3BC; background: #FCF5EE;}
.lvl-Medium {color: #7A5D00; border-color: #E6DBB3; background: #FBF8EC;}
.lvl-Low {color: #2F5D34; border-color: #C9DCCB; background: #F2F7F2;}
.lvl-Human {color: #475263; border-color: #D5DAE1; background: #F4F5F7;}
.status {font-size: 0.82rem; color: #5B6573; margin-left: 0.5rem;}
.cr-title {font-size: 1.15rem; font-weight: 600; margin-bottom: 0.15rem;}
.cr-rule {color: #4A5563; font-size: 0.92rem; margin-bottom: 0.8rem;}
.triple {display: flex; gap: 0; border: 1px solid #E1E4E8; border-radius: 4px; margin: 0.4rem 0 1rem;}
.triple > div {flex: 1; padding: 0.55rem 0.9rem; border-right: 1px solid #E1E4E8;}
.triple > div:last-child {border-right: none;}
.triple .k {font-size: 0.74rem; color: #5B6573; text-transform: uppercase; letter-spacing: 0.05em;}
.triple .v {font-weight: 600; font-size: 1rem;}
.v-Yes {color: #2F6B3B;} .v-No {color: #8E1B1B;} .v-Unknown {color: #6B7280;}
.ev {border-left: 3px solid #D5DAE1; padding: 0.35rem 0 0.35rem 0.8rem; margin: 0.5rem 0;}
.ev-documentation {border-left-color: #6E8FA8;} .ev-code {border-left-color: #0F4C5C;}
.ev-log {border-left-color: #A08A5C;} .ev-human {border-left-color: #6B7280;}
.ev .meta {font-size: 0.78rem; color: #5B6573; text-transform: uppercase; letter-spacing: 0.04em;}
.ev .fact-line {font-family: 'IBM Plex Mono', monospace; font-size: 0.86rem;}
.ev .quote {font-style: italic; color: #333D4A; margin-top: 0.2rem;}
.snip {font-family: 'IBM Plex Mono', monospace; font-size: 0.8rem; background: #FAFBFC; border: 1px solid #E1E4E8;
       border-radius: 4px; padding: 0.5rem 0; overflow-x: auto; white-space: pre; line-height: 1.55;}
.snip .ln {display: inline-block; width: 3.2em; text-align: right; color: #9AA3AF; padding-right: 0.9em; user-select: none;}
.snip .hl {background: #FFF3D1; display: inline-block; min-width: 100%;}
.snip mark {background: #FFE9A8; padding: 0;}
.muted {color: #5B6573; font-size: 0.88rem;}
.chain {font-size: 1rem; margin: 0.3rem 0 0.8rem;}
.chain b {font-weight: 600;}
.chain .arrow {color: #9AA3AF; margin: 0 0.5rem;}
footer {visibility: hidden;}
[data-testid="stSidebar"] {min-width: 300px; max-width: 300px;}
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
                    if folder.exists():
                        out[row["folder"]] = {**row, "path": folder}
    return out


@st.cache_data(show_spinner=False)
def run_assessment(folder, collected, use_review):
    folder = Path(folder)
    review = HERE / "review" / f"{folder.name}.yaml"
    ctx = assess.run(folder, date.fromisoformat(collected), quiet=True,
                     review_file=review if use_review and review.exists() else None)
    with tempfile.TemporaryDirectory() as tmp:
        summary = report.write(ctx, Path(tmp))
        files = {name: (Path(tmp) / name).read_text(encoding="utf-8") for name in ("kg.trig", "laporan.md", "ringkasan.json")}
    rules = {}
    reg = ctx.graph("regulasi")
    from rdflib import RDFS
    from pipeline.common import AC, short
    for rule in reg.subjects(AC.checkKind, None):
        rules[short(ctx, rule)] = {"title": str(reg.value(rule, RDFS.label)), "article": str(reg.value(rule, AC.article)),
                                   "framework": short(ctx, reg.value(rule, AC.fromFramework)),
                                   "checks": str(reg.value(rule, AC.checks)), "mode": str(reg.value(rule, AC.checkMode))}
    return json.loads(json.dumps(summary, default=str)), files, rules, str(ctx.ex), short(ctx, ctx.agent)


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


def num(x):
    return f"{x:.2f}".replace(".", ",") if x is not None else "-"


def about_name(summary, node):
    """Nama node seperti tertulis di source: 'rekomendasiPenolakan' -> 'rekomendasi penolakan'."""
    mention = {x["node"]: x["mention"] for x in summary["linking"]}
    if node in mention:
        return f'"{mention[node]}"'
    return "agent" if node == summary.get("_agent_local") else node


def lvl_html(level):
    cls = "Human" if level == "Human review" else level
    return f'<span class="lvl lvl-{cls}">{html.escape(level)}</span>'


# ---------- tampilan source ----------

def _lines(numbers_text):
    nums = [int(n) for n in re.findall(r"\d+", numbers_text or "")]
    if "-" in (numbers_text or "") and len(nums) == 2 and "," not in numbers_text:
        return set(range(nums[0], nums[1] + 1))
    return set(nums)


def snippet_lines(text, highlight, context=3, first=1):
    lines = text.splitlines()
    if highlight:
        lo, hi = max(min(highlight) - context, first), min(max(highlight) + context, len(lines))
    else:
        lo, hi = first, min(len(lines), 40)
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
            if f" {about} " in f" {line} " and (" call " in line or " approve" in line):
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
        sample = log_examples(folder, about) if about and not about.startswith("agent") else ""
        if sample:
            st.caption(f"Contoh action untuk {about} (beberapa baris pertama)")
            st.markdown(f'<div class="snip" style="padding: 0.5rem 0.9rem;">{html.escape(sample)}</div>',
                        unsafe_allow_html=True)
        else:
            st.markdown(f'<p class="muted">Ringkasan dari seluruh log ({html.escape(loc)}).</p>', unsafe_allow_html=True)
    else:
        st.markdown('<p class="muted">Evidence dari keputusan reviewer.</p>', unsafe_allow_html=True)


# ---------- bagian halaman ----------

def facts_row(summary, rules):
    crs = summary["assessment"]
    count = {lv: sum(level_of(r) == lv for r in crs) for lv in LEVEL_ORDER}
    rs = summary["reasoning"]
    applied = len({a for a, _ in rs["applies"]})
    cells = [("Compliance risk", len(crs), f"dari {len(rules)} rule di catalog"),
             ("Critical", count["Critical"], ""), ("High", count["High"], ""), ("Medium", count["Medium"], ""),
             ("Human review", count["Human review"], "belum ada risk level"),
             ("Rule berlaku", applied, f"{len(rs.get('not_applied', []))} tidak berlaku"),
             ("Waktu proses", f"{summary['timing'].get('total', 0):.1f} s", "")]
    body = "".join(f'<div class="fact"><div class="k">{k}</div><div class="v">{v}</div><div class="s">{s}</div></div>'
                   for k, v, s in cells)
    st.markdown(f'<div class="facts">{body}</div>', unsafe_allow_html=True)


def risk_table(crs):
    rows = [{"No": i, "Compliance risk": r["id"], "Rule": r["rule"], "Target": r["target"],
             "Hasil check": report.result_text(r), "Risk level": level_of(r), "Status": r.get("review") or "-"}
            for i, r in enumerate(crs, start=1)]
    return pd.DataFrame(rows)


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


def cr_detail(r, rules, folder, summary):
    rule = rules.get(r["rule"], {})
    status = f'<span class="status">{html.escape(r["review"])}</span>' if r.get("review") else ""
    st.markdown(f'<div class="cr-title">{html.escape(r["id"])} {lvl_html(level_of(r))}{status}</div>'
                f'<div class="cr-rule">{r["rule"]} · {html.escape(rule.get("title", ""))} · '
                f'{"EU AI Act Article" if rule.get("framework") == "EUAIAct" else "IMDA"} {html.escape(rule.get("article", ""))}'
                f' · target: {html.escape(r["target"])}</div>', unsafe_allow_html=True)
    st.markdown(f'<p class="muted">Check ({KIND_TEXT.get(r["kind"], r["kind"])}): {html.escape(rule.get("checks", ""))}. '
                f'Mode cek: {rule.get("mode", "-")}. Confidence {num(r["confidence"])} '
                f'(dari evidence paling lemah).</p>', unsafe_allow_html=True)
    st.markdown(triple_html(r), unsafe_allow_html=True)
    st.markdown("**Evidence**")
    if not r["evidence_detail"]:
        st.markdown('<p class="muted">Tidak ada evidence di source mana pun, jadi compliance risk ini masuk antrean '
                    'human review (open-world: tidak ada evidence belum berarti melanggar).</p>', unsafe_allow_html=True)
    for i, e in enumerate(r["evidence_detail"]):
        src_cls = "human" if e["source"] == "human review" else e["source"]
        where = f"{e['file']} {e['location']}".strip()
        conf = f" · confidence {num(e['confidence'])}" if e["confidence"] is not None else ""
        quote = f'<div class="quote">"{html.escape(e["quote"])}"</div>' if e["quote"] else ""
        st.markdown(f'<div class="ev ev-{src_cls}"><div class="meta">{e["source"]} · {html.escape(where)}{conf}</div>'
                    f'<div class="fact-line">{html.escape(about_name(summary, e["about"]))}: {html.escape(e["fakta"])}</div>{quote}</div>',
                    unsafe_allow_html=True)
        with st.expander("Lihat di source", expanded=False):
            show_source(folder, e)


def tab_risks(summary, rules, folder, key):
    crs = summary["assessment"]
    st.markdown('<p class="muted">Diurutkan dari risk level tertinggi, lalu confidence. Pilih satu baris untuk melihat '
                'evidence-nya. Compliance risk dari rule semi-otomatis tetap masuk antrean human review.</p>',
                unsafe_allow_html=True)
    event = st.dataframe(risk_table(crs), hide_index=True, width="stretch", on_select="rerun",
                         height=(len(crs) + 1) * 35 + 3,
                         selection_mode="single-row", key=f"table-{key}",
                         column_config={"No": st.column_config.NumberColumn(width=40),
                                        "Compliance risk": st.column_config.TextColumn(width=190),
                                        "Rule": st.column_config.TextColumn(width=50),
                                        "Target": st.column_config.TextColumn(width=140),
                                        "Hasil check": st.column_config.TextColumn(width=330),
                                        "Risk level": st.column_config.TextColumn(width=95),
                                        "Status": st.column_config.TextColumn(width=170)})
    rows = event.selection.rows if event and event.selection else []
    chosen = crs[rows[0]] if rows else crs[0]
    st.divider()
    cr_detail(chosen, rules, folder, summary)
    st.divider()
    ok = summary["compliant"]
    na = summary["reasoning"].get("not_applied", [])
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Rule berlaku, tanpa compliance risk**")
        st.markdown(", ".join(f"{r['rule']} ({r['target']})" for r in ok) or "-")
    with c2:
        st.markdown("**Rule tidak berlaku untuk agent ini**")
        for rid, why in na:
            st.markdown(f"{rid}: {why}")


def tab_reasoning(summary, rules):
    rs = summary["reasoning"]
    st.markdown("#### Risk class")
    for chain in rs["why"]:
        parts = chain.split(" -> ")
        st.markdown('<div class="chain">' + '<span class="arrow">→</span>'.join(f"<b>{html.escape(p)}</b>" for p in parts)
                    + "</div>", unsafe_allow_html=True)
    if not rs["why"]:
        st.markdown('<p class="muted">Purpose tidak ditemukan di documentation, jadi risk class tidak bisa disimpulkan.</p>',
                    unsafe_allow_html=True)
    st.markdown('<p class="muted">Purpose diambil dari documentation, lalu dicocokkan ke use area di graph regulasi '
                '(Annex III EU AI Act). Risk class menentukan rule mana yang berlaku.</p>', unsafe_allow_html=True)
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown("#### Rule yang berlaku")
        df = pd.DataFrame([{"Rule": a, "Judul": rules.get(a, {}).get("title", ""),
                            "Target": "agent" if b == summary.get("_agent_local") else b} for a, b in rs["applies"]])
        st.dataframe(df, hide_index=True, width="stretch")
    with c2:
        st.markdown("#### Entity linking")
        st.markdown('<p class="muted">Nama tool di documentation ditulis dengan bahasa biasa. Nama itu disamakan dengan '
                    'tool di code memakai kata dasar bahasa Indonesia.</p>', unsafe_allow_html=True)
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
    c1, c2 = st.columns([1, 3])
    with c1:
        group = st.radio("Source", ["documentation", "code", "log"], horizontal=False, key=f"src-{folder.name}")
        options = {"documentation": docs, "code": code, "log": logs}[group]
        name = st.selectbox("File", options, key=f"file-{folder.name}-{group}")
    with c2:
        if not name:
            return
        path = folder / ("logs/" + name if group == "log" else name)
        if path.suffix == ".pdf":
            pages = pdf_pages(str(path))
            n = st.slider("Halaman", 1, len(pages), 12 if len(pages) >= 12 else 1, key=f"page-{folder.name}")
            st.markdown(mark_quote(pages[n - 1], None), unsafe_allow_html=True)
        else:
            text = path.read_text(encoding="utf-8")
            lang = {".py": "python", ".yaml": "yaml", ".yml": "yaml", ".sql": "sql", ".json": "json"}.get(path.suffix)
            if lang:
                st.code(text[:20000], language=lang, line_numbers=True)
            else:
                st.markdown(mark_quote(text, None) if group == "documentation" else snippet_lines(text, set(), context=0),
                            unsafe_allow_html=True)


def tab_kg(summary, files, ns, agent_local):
    c1, c2 = st.columns([3, 2])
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
                    f"{len(ex.get('removed_evidence', []))} evidence dibuang.")
        st.markdown(f"KG akhir: {'sesuai semua shape' if kg.get('conforms') else str(len(kg.get('violations', []))) + ' pelanggaran'}.")
        lg, doc = summary["log"], summary["documentation"]
        st.markdown("#### Source yang dibaca")
        st.markdown(f"Code: {summary['code'].get('adapter')}  \nLog: {lg.get('form')}, {lg.get('sessions')} sesi, "
                    f"{lg.get('actions')} action  \nDocumentation: {doc['chunks']} bagian, {len(doc['accepted'])} klaim "
                    f"diterima, {len(doc['rejected'])} ditolak ({doc['llm']})")
    st.markdown("#### Competency questions")
    st.markdown('<p class="muted">Pertanyaan yang harus bisa dijawab ontology, ditulis dalam SPARQL dan dijalankan '
                'langsung ke KG hasil prototype.</p>', unsafe_allow_html=True)
    try:
        from cq import CQ, PREFIX
    except ImportError:
        CQ, PREFIX = [], ""
    if CQ:
        labels = {f"{cid}: {nl}": (q) for cid, nl, q in CQ}
        pick = st.selectbox("Pertanyaan", list(labels), key=f"cq-{agent_local}")
        query = labels[pick].replace("ex:agentKredit", f"ex:{agent_local}")
        prefix = PREFIX.replace("https://example.org/agent-kredit#", ns)
        st.code(query, language="sparql")
        ds = load_graph(files["kg.trig"])
        res = ds.query(prefix + query)
        vars_ = [str(v) for v in res.vars]
        rows = [[(str(x).split("#")[-1] if x is not None else "-") for x in row] for row in res]
        st.dataframe(pd.DataFrame(rows, columns=vars_), hide_index=True, width="stretch")
        st.caption(f"{len(rows)} baris")
    st.markdown("#### Unduh hasil")
    d1, d2, d3 = st.columns(3)
    d1.download_button("KG (kg.trig)", files["kg.trig"], file_name=f"{summary['agent']}-kg.trig", width="stretch")
    d2.download_button("Laporan (laporan.md)", files["laporan.md"], file_name=f"{summary['agent']}-laporan.md",
                       width="stretch")
    d3.download_button("Data (ringkasan.json)", files["ringkasan.json"], file_name=f"{summary['agent']}-ringkasan.json",
                       width="stretch")


def tab_method():
    st.markdown("#### Cara kerja")
    img = ROOT / "gambar" / "proses-tengah-agent-kredit-v3.png"
    if img.exists():
        st.image(str(img), width="stretch",
                 caption="Gambar dari proposal: alur untuk satu rule (E03) pada agent kredit, sebelum check diperluas ke 21 rule.")
    st.markdown("""
| Langkah | Yang dilakukan |
|---|---|
| Extraction | Code dan log dibaca parser (adapter per library agent). Documentation dibaca LLM yang keluarannya dibatasi ontology, dengan kutipan yang dicek ke file asli. |
| SHACL | Evidence yang tidak sesuai ontology dibuang sebelum check. |
| Entity linking | Nama di documentation disamakan dengan tool di code. |
| Penalaran | Purpose menentukan risk class, lalu rule yang berlaku dan targetnya. |
| Check | Setiap rule di-check sesuai spesifikasinya di graph regulasi. Hasilnya compliance risk yang diurutkan, beserta evidence. |
| Human review | Compliance risk diperiksa manusia, dan keputusannya disimpan kembali ke KG. |
""")
    st.markdown("#### Batasan versi ini")
    st.markdown("""
- Agent dan datanya fiktif. Agent penyaring kredit adalah contoh di proposal.
- Documentation masih dibaca stub (klaim ditulis tangan, kutipannya tetap dicek ke file asli), karena LLM belum dipilih.
- Catalog berisi 21 rule dari EU AI Act dan IMDA, dan belum divalidasi ahli hukum.
- Hasil prototype adalah compliance risk untuk diperiksa manusia, bukan keputusan hukum.
""")
    st.markdown(f"Code, ontology, dan dataset: [{REPO.split('//')[1]}]({REPO})")


# ---------- halaman ----------

def main():
    all_agents = agents()
    with st.sidebar:
        st.markdown("### Agent")
        key = st.selectbox("Agent yang dinilai", list(all_agents), format_func=lambda k: LABELS.get(k, k),
                           label_visibility="collapsed")
        info = all_agents[key]
        st.markdown(f'<p class="muted">Code: {html.escape(info["framework"])}<br>'
                    f'Bentuk log: {html.escape(info["bentuk_log"])}<br>'
                    f'Log dikumpulkan: {html.escape(info["tanggal_log_dikumpulkan"])}</p>', unsafe_allow_html=True)
        has_review = (HERE / "review" / f"{key}.yaml").exists()
        use_review = st.checkbox("Terapkan keputusan human review", value=has_review, disabled=not has_review,
                                 help="Keputusan reviewer dari file review/<agent>.yaml disimpan ke KG.")
        st.markdown("---")
        st.markdown('<p class="muted">Prototype tesis: compliance risk assessment AI agent dari documentation, code, '
                    'dan log, memakai ontology dan knowledge graph.</p>', unsafe_allow_html=True)
        st.markdown(f'<p class="muted"><a href="{REPO}">Source code</a></p>', unsafe_allow_html=True)

    st.title("Compliance risk assessment untuk AI agent")
    st.markdown('<p class="lead">Documentation, code, dan log sebuah agent disatukan dalam satu knowledge graph, lalu '
                'dicek terhadap 21 rule dari EU AI Act dan IMDA Model AI Governance Framework for Agentic AI. '
                'Setiap compliance risk membawa evidence yang bisa ditelusuri sampai ke baris atau halaman asalnya.</p>',
                unsafe_allow_html=True)
    with st.spinner("Menjalankan extraction, penalaran, dan check..."):
        summary, files, rules, ns, agent_local = run_assessment(str(info["path"]), info["tanggal_log_dikumpulkan"],
                                                               use_review)
    summary["_agent_local"] = agent_local
    rc = ", ".join(summary["reasoning"]["risk_class"]) or "tidak diketahui"
    st.markdown(f"**{LABELS.get(key, key)}** · risk class {rc}")
    facts_row(summary, rules)
    t1, t2, t3, t4, t5 = st.tabs(["Compliance risk", "Penalaran", "Source agent", "Knowledge graph", "Metode"])
    with t1:
        tab_risks(summary, rules, info["path"], f"{key}-{use_review}")
    with t2:
        tab_reasoning(summary, rules)
    with t3:
        tab_source(info["path"])
    with t4:
        tab_kg(summary, files, ns, agent_local)
    with t5:
        tab_method()


main()
