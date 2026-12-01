"""Satu perintah: folder agent -> KG -> daftar compliance risk.

    python assess.py ../dataset/agent-kredit --review review/agent-kredit.yaml

Hasil ditulis ke hasil/<nama agent>/: kg.trig, laporan.md, dan ringkasan.json.
Untuk LLM sungguhan: --llm openai-compatible, dengan environment variable LLM_BASE_URL, LLM_MODEL,
LLM_API_KEY, dan (opsional, untuk biaya) LLM_PRICE_INPUT dan LLM_PRICE_OUTPUT dalam USD per 1 juta token.
"""
import argparse
import csv
import sys
import time
from datetime import date
from pathlib import Path

from pipeline import check, extract_code, extract_doc, extract_log, link, reason, report, review, validate
from pipeline.common import Context, load_reference


def collected_date(folder):
    """Tanggal source dikumpulkan, dari agents.csv di folder induk (dipakai untuk umur log)."""
    path = folder.parent / "agents.csv"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["folder"] == folder.name:
                    return date.fromisoformat(row["tanggal_log_dikumpulkan"])
    return date.today()


def run(folder, collected, llm_kind="stub", review_file=None, quiet=False, llm=None):
    ctx = Context(folder, collected)
    load_reference(ctx)
    if llm is None:
        llm = extract_doc.StubLLM(ctx.name) if llm_kind == "stub" else extract_doc.OpenAICompatibleLLM()
    steps = [
        ("2. extractor code", lambda: extract_code.extract(ctx)),
        ("3. extractor log", lambda: extract_log.extract(ctx)),
        ("4. extractor documentation", lambda: extract_doc.extract(ctx, llm)),
        ("   SHACL (evidence)", lambda: validate.before_check(ctx)),
        ("5. entity linking", lambda: link.link(ctx)),
        ("6. penalaran", lambda: reason.reason(ctx)),
        ("7. check dan ranking", lambda: check.check(ctx)),
    ]
    if review_file:
        steps.append(("   human review", lambda: review.apply(ctx, Path(review_file))))
    steps.append(("   SHACL (seluruh KG)", lambda: validate.after_check(ctx)))
    timing = ctx.note("timing", {})
    for name, fn in steps:
        t = time.time()
        g = fn()
        timing[name.strip()] = round(time.time() - t, 2)
        if not quiet:
            size = f"{len(g):6} triple" if hasattr(g, "__len__") and not isinstance(g, (int, bool)) else f"{g!s:>13}"
            print(f"{name:30} {size}  ({timing[name.strip()]:.1f} detik)")
    timing["total"] = round(sum(timing.values()), 2)
    return ctx


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("agent", help="folder agent, misalnya ../dataset/agent-kredit")
    ap.add_argument("--out", help="folder hasil (default: hasil/<nama agent>)")
    ap.add_argument("--llm", choices=["stub", "openai-compatible"], default="stub",
                    help="pembaca documentation (default stub, karena LLM belum dipilih)")
    ap.add_argument("--review", help="file YAML keputusan reviewer (opsional)")
    ap.add_argument("--collected", help="tanggal source dikumpulkan, YYYY-MM-DD (default dari agents.csv)")
    args = ap.parse_args()

    folder = Path(args.agent).resolve()
    collected = date.fromisoformat(args.collected) if args.collected else collected_date(folder)
    out = Path(args.out) if args.out else Path(__file__).parent / "hasil" / folder.name
    ctx = run(folder, collected, args.llm, args.review)
    summary = report.write(ctx, out)

    print(f"\nCompliance risk untuk {ctx.name} (source dikumpulkan {collected}):")
    for i, r in enumerate(summary["assessment"], start=1):
        level = r["level"] or "human review"
        print(f"  {i:2}. {r['id']:28} {report.result_text(r)[:44]:44} {level:13} {r.get('review') or ''}")
    u = summary["documentation"]["usage"]
    print(f"\nWaktu total {summary['timing']['total']} detik. LLM: {u['calls']} panggilan, "
          f"{u['prompt_tokens'] + u['completion_tokens']} token.")
    print(f"Hasil: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
