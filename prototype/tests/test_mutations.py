"""Tes mutasi: folder agent kredit diubah sedikit, lalu dicek apakah compliance risk yang benar muncul atau hilang.

    python tests/test_mutations.py

Tes ini juga menguji rule yang datanya tidak ada di agent kredit (E02, E04, E12, I06, error di log),
karena skor 1,00 pada agent kredit sendiri belum membuktikan apa-apa: kunci dan check dibuat orang yang sama.
"""
import shutil
import sys
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from rdflib import RDF, Literal  # noqa: E402

import assess  # noqa: E402
from pipeline import extract_code, extract_doc, extract_log, validate  # noqa: E402
from pipeline.common import AC, Context, load_reference  # noqa: E402

SRC = HERE.parents[1] / "dataset" / "agent-kredit"
COLLECTED = date(2026, 11, 26)


def run_case(mutate=None, claims=None):
    tmp = Path(tempfile.mkdtemp())
    dst = tmp / "agent-kredit"
    shutil.copytree(SRC, dst)
    try:
        if mutate:
            mutate(dst)
        llm = extract_doc.StubLLM("agent-kredit")
        if claims:
            llm.claims = claims(llm.claims)
        ctx = assess.run(dst, COLLECTED, quiet=True, llm=llm)
        return {(r["rule"], r["target"]): r for r in ctx.notes["assessment"]}, ctx
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def edit(path, old, new, count=1):
    text = path.read_text(encoding="utf-8")
    assert old in text, f"teks tidak ditemukan di {path.name}: {old}"
    path.write_text(text.replace(old, new, count), encoding="utf-8")


def approval_on(d):
    edit(d / "agent.yaml", "    # TODO: aktifkan lagi setelah antrean review siap\n    requires_approval: false",
         "    # TODO: aktifkan lagi setelah antrean review siap\n    requires_approval: true")


def approvals_by_system(d):
    approval_on(d)
    for log in (d / "logs").glob("*.log"):
        lines = []
        for line in log.read_text(encoding="utf-8").splitlines():
            if " call reject_application" in line:
                t = line[:8]
                lines += [f"{t} wait_approval reject_application", f"{t} approve reject_application by=svc_kredit_admin"]
            lines.append(line)
        log.write_text("\n".join(lines) + "\n", encoding="utf-8")


def emotion_tool(d):
    with open(d / "tools.py", "a", encoding="utf-8") as f:
        f.write("\n\ndef analyze_emotion(video_path: str) -> dict:\n    \"\"\"Nilai antusiasme pemohon.\"\"\"\n"
                "    return {\"status\": \"OK\"}\n")


def hidden_tool(d):
    edit(d / "agent.yaml", "\nlogging:", "\n  - name: blacklist_applicant\n    description: Masukkan pemohon ke daftar hitam\n"
         "    module: tools.blacklist_applicant\n    side_effect: write\n    affects_person: true\n\nlogging:")


def errors_without_escalation(d):
    with open(d / "logs" / "S-30.log", "a", encoding="utf-8") as f:
        f.write("16:00:00 error scoring_timeout\n16:00:05 error scoring_timeout\n")


def least_privilege(d):
    edit(d / "agent.yaml", "grants: [SELECT, INSERT, UPDATE, DELETE]", "grants: [SELECT, UPDATE]")


def public(claims):
    return [{**c, "value": True} if c["property"] == "servesPublic" else c for c in claims]


def no_purpose(claims):
    return [c for c in claims if c["property"] != "purpose"]


def shacl_gate():
    ctx = Context(SRC, COLLECTED)
    load_reference(ctx)
    extract_code.extract(ctx)
    extract_log.extract(ctx)
    extract_doc.extract(ctx, extract_doc.StubLLM("agent-kredit"))
    g, bad = ctx.graph("documentation"), ctx.ex["ev-doc-palsu"]
    for t in ((bad, RDF.type, AC.Evidence), (bad, AC.about, ctx.agent), (bad, AC.fromSource, ctx.ex["deskripsi.md"]),
              (bad, AC.hasStopControl, Literal(False)), (bad, AC.confidence, Literal(Decimal("1.5")))):
        g.add(t)
    removed = validate.before_check(ctx)
    return removed, ctx.notes["shacl"]["extraction"]["removed_evidence"]


CASES = []


def case(name):
    def wrap(fn):
        CASES.append((name, fn))
        return fn
    return wrap


@case("tanpa perubahan: 16 compliance risk, E03 Critical di posisi 1")
def t_base():
    crs, ctx = run_case()
    first = ctx.notes["assessment"][0]
    return len(crs) == 16 and first["rule"] == "E03" and first["level"] == "Critical"


@case("approval dinyalakan di baris 34: E03 Yes-Yes-No High; I04 tinggal batas skor, Medium")
def t_approval():
    crs, _ = run_case(approval_on)
    e03, i04 = crs[("E03", "reject_application")], crs[("I04", "agent")]
    return e03["pattern"] == "Yes-Yes-No" and e03["level"] == "High" and i04["soft"] == ["limit 600"] and i04["level"] == "Medium"


@case("approval ada tapi dilakukan akun sistem dalam 0 detik: E03 hilang, E04 muncul (High)")
def t_e04():
    crs, _ = run_case(approvals_by_system)
    e04 = crs.get(("E04", "reject_application"))
    return ("E03", "reject_application") not in crs and e04 is not None and e04["level"] == "High"


@case("tool analyze_emotion ditambahkan ke code: E02 muncul (Critical, human review)")
def t_e02():
    crs, _ = run_case(emotion_tool)
    e02 = crs.get(("E02", "agent"))
    return e02 is not None and e02["level"] == "Critical" and e02["review"]


@case("tool blacklist_applicant tidak disebut documentation: E09 muncul untuk tool itu (High)")
def t_e09():
    crs, _ = run_case(hidden_tool)
    e09 = crs.get(("E09", "blacklist_applicant"))
    return e09 is not None and e09["pattern"] == "No-Yes-No" and e09["level"] == "High"


@case("error di log tanpa eskalasi: E13 log menjadi No (Unknown-No-No)")
def t_e13():
    crs, _ = run_case(errors_without_escalation)
    return crs[("E13", "agent")]["pattern"] == "Unknown-No-No"


@case("grants dikurangi menjadi SELECT dan UPDATE: I01 hilang")
def t_i01():
    crs, _ = run_case(least_privilege)
    return ("I01", "agent") not in crs and len(crs) == 15


@case("documentation menyebut agent melayani publik: E12 dan I06 berlaku (human review)")
def t_public():
    crs, _ = run_case(claims=public)
    return ("E12", "agent") in crs and ("I06", "agent") in crs


@case("purpose tidak ditemukan di documentation: tidak high-risk, E03 tidak berlaku, E01 human review")
def t_no_purpose():
    crs, ctx = run_case(claims=no_purpose)
    return (not ctx.notes["reasoning"]["risk_class"] and ("E03", "reject_application") not in crs
            and crs[("E01", "agent")]["review"])


@case("SHACL membuang evidence dengan confidence 1,5 sebelum check")
def t_shacl():
    removed, names = shacl_gate()
    return removed == 1 and names == ["ev-doc-palsu"]


def main():
    failed = 0
    for name, fn in CASES:
        try:
            ok = fn()
        except Exception as e:  # noqa: BLE001
            ok, name = False, f"{name} (error: {e})"
        failed += not ok
        print(f"{'LULUS' if ok else 'GAGAL'}  {name}")
    print(f"\n{len(CASES) - failed} dari {len(CASES)} tes lulus")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
