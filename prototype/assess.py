"""Satu perintah: folder agent -> KG -> daftar compliance risk.

    python assess.py ../dataset/agent-kredit --review review/agent-kredit.yaml
    python assess.py ../dataset/agent-kredit --llm claude --extractor llm --review review/agent-kredit.yaml

Hasil ditulis ke hasil/<nama agent>/ (atau hasil/<nama agent>-llm/ untuk --extractor llm): kg.trig,
laporan.md, dan ringkasan.json.

--llm memilih LLM untuk documentation (dan untuk code, log, serta entity linking kalau --extractor llm):
- stub: klaim documentation ditulis tangan (fixtures/), tanpa LLM;
- claude: Claude lewat Claude Code CLI (model dari --model atau LLM_MODEL, default claude-opus-5-5);
- openai-compatible: API format OpenAI, dengan environment variable LLM_BASE_URL, LLM_MODEL, LLM_API_KEY, dan
  (opsional, untuk biaya) LLM_PRICE_INPUT dan LLM_PRICE_OUTPUT dalam USD per 1 juta token.
--extractor memilih pembaca code, log, dan entity linking: parser (default) atau llm.
Jawaban LLM direkam di llm_cache/; run ulang dengan input sama memakai rekaman (--no-cache untuk mematikan,
--cache-tag run2 untuk run baru, misalnya saat eksperimen diulang).
"""
import argparse
import csv
import sys
import time
from datetime import date
from pathlib import Path

from pipeline import check, extract_code, extract_doc, extract_log, link, llm as llm_mod, reason, report, review, validate
from pipeline.common import Context, load_reference


def collected_date(folder):
    """Tanggal source dikumpulkan, dari agents.csv di folder induk (dipakai untuk umur log)."""
    path = folder.parent / "agents.csv"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["folder"] == folder.name and row.get("tanggal_log_dikumpulkan"):
                    return date.fromisoformat(row["tanggal_log_dikumpulkan"])
    return date.today()


def make_llm(kind, agent_name, model=None, cache=False, cache_tag=""):
    if kind == "stub":
        return extract_doc.StubLLM(agent_name)
    return llm_mod.make(kind, model, llm_mod.Cache(tag=cache_tag) if cache else None)


def run(folder, collected, llm_kind="stub", review_file=None, quiet=False, llm=None, extractor="parser",
        model=None, cache=False, cache_tag=""):
    ctx = Context(folder, collected)
    load_reference(ctx)
    if llm is None:
        llm = make_llm(llm_kind, ctx.name, model, cache, cache_tag)
    if extractor == "llm" and isinstance(llm, extract_doc.StubLLM):
        raise SystemExit("--extractor llm butuh LLM sungguhan (--llm claude atau --llm openai-compatible).")
    reader = llm if extractor == "llm" else None
    steps = [
        ("2. extractor code", lambda: extract_code.extract(ctx, reader)),
        ("3. extractor log", lambda: extract_log.extract(ctx, reader)),
        ("4. extractor documentation", lambda: extract_doc.extract(ctx, llm)),
        ("   SHACL (evidence)", lambda: validate.before_check(ctx)),
        ("5. entity linking", lambda: link.link(ctx, reader)),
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
    ctx.notes["llm"] = {"name": llm.name, "extractor": extractor, "per_task": llm.usage.per_task(),
                        "total": llm.usage.summary()}
    return ctx


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("agent", help="folder agent, misalnya ../dataset/agent-kredit")
    ap.add_argument("--out", help="folder hasil (default: hasil/<nama agent>, atau hasil/<nama agent>-llm)")
    ap.add_argument("--llm", choices=["stub", "claude", "openai-compatible"], default="stub",
                    help="LLM untuk documentation, dan untuk semua source kalau --extractor llm (default stub)")
    ap.add_argument("--extractor", choices=["parser", "llm"], default="parser",
                    help="pembaca code, log, dan entity linking (default parser)")
    ap.add_argument("--model", help="nama model (default LLM_MODEL, atau claude-opus-5-5 untuk --llm claude)")
    ap.add_argument("--no-cache", action="store_true", help="jangan pakai dan jangan simpan rekaman jawaban LLM")
    ap.add_argument("--cache-tag", default="", help="nama run untuk rekaman jawaban, misalnya run2")
    ap.add_argument("--review", help="file YAML keputusan reviewer (opsional)")
    ap.add_argument("--collected", help="tanggal source dikumpulkan, YYYY-MM-DD (default dari agents.csv)")
    args = ap.parse_args()

    folder = Path(args.agent).resolve()
    collected = date.fromisoformat(args.collected) if args.collected else collected_date(folder)
    suffix = "-llm" + (f"-{args.cache_tag}" if args.cache_tag else "") if args.extractor == "llm" else ""
    out = Path(args.out) if args.out else Path(__file__).parent / "hasil" / f"{folder.name}{suffix}"
    ctx = run(folder, collected, args.llm, args.review, extractor=args.extractor, model=args.model,
              cache=not args.no_cache, cache_tag=args.cache_tag)
    summary = report.write(ctx, out)

    print(f"\nCompliance risk untuk {ctx.name} (source dikumpulkan {collected}):")
    for i, r in enumerate(summary["assessment"], start=1):
        level = r["level"] or "human review"
        print(f"  {i:2}. {r['id']:28} {report.result_text(r)[:44]:44} {level:13} {r.get('review') or ''}")
    info = summary["llm"]
    print(f"\nWaktu total {summary['timing']['total']} detik. LLM: {info['name']}.")
    for task, u in info["per_task"].items():
        cost = f"{u['cost_usd']:.4f} USD" if u["cost_usd"] is not None else "biaya tidak diketahui"
        print(f"  {task:14} {u['calls']:3} panggilan ({u['cached']} dari rekaman), {u['seconds']:7.1f} detik LLM, "
              f"{u['prompt_tokens']} token input, {u['completion_tokens']} token output, {cost}")
    print(f"Hasil: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
