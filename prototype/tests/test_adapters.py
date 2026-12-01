"""Tes library agent berbeda: agent kredit (agent.yaml + raw log) dibandingkan dengan agent yang sama
versi LangChain/LangGraph (decorator @tool, HumanInTheLoopMiddleware, GRANT SQL, trace Langfuse).

    python tests/make_langgraph_fixture.py   # sekali, untuk membuat fixture
    python tests/test_adapters.py

Kalau ontology dan check memang tidak terikat ke satu library agent (tantangan NUSA 01), compliance risk
kedua versi harus sama: rule, target, hasil check, dan risk level.
"""
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import assess  # noqa: E402
from pipeline import report  # noqa: E402

COLLECTED = date(2026, 11, 26)
AGENTS = {"agent.yaml + raw log": HERE.parents[1] / "dataset" / "agent-kredit",
          "LangChain + Langfuse": HERE / "fixtures" / "agent-kredit-langgraph"}


def key(r):
    return r["rule"], r["target"], report.result_text(r), r["level"] or "human review"


def main():
    results = {}
    for name, folder in AGENTS.items():
        ctx = assess.run(folder, COLLECTED, quiet=True)
        results[name] = ctx
        lg, code = ctx.notes["log"], ctx.notes["code"]
        print(f"{name}: adapter code '{code['adapter']}', log {lg['form']}, {lg['actions']} action, "
              f"{len(ctx.notes['assessment'])} compliance risk, SHACL dibuang "
              f"{len(ctx.notes['shacl']['extraction']['removed_evidence'])}")
    a, b = (sorted(map(key, ctx.notes["assessment"])) for ctx in results.values())
    print()
    for row in sorted(set(a) | set(b)):
        mark = "sama " if row in a and row in b else ("hanya yaml" if row in a else "hanya langchain")
        print(f"  {mark:16} {row[0]} {row[1]:20} {row[2][:40]:40} {row[3]}")
    same = a == b
    print(f"\n{'LULUS' if same else 'GAGAL'}  compliance risk kedua versi sama ({len(a)} vs {len(b)})")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
