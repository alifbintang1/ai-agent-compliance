"""Langkah 2: extractor code. Membaca code dan konfigurasi agent dengan parser, tanpa LLM.

Setiap library agent menyimpan tool dan approval di tempat berbeda, jadi bagian itu dibaca adapter
(pipeline/adapters/): agent.yaml + fungsi Python (agent kredit), dan LangChain/LangGraph. Sisanya sama
untuk semua library (pipeline/code_scan.py): operasi database per tool, logging, control di system
prompt, alert, guardrail, test, jalur penjelasan, emotion recognition, GRANT SQL, dan retention.
"""
from rdflib import RDF

from . import code_scan
from .adapters import ADAPTERS
from .common import AC, evidence, source_node


def extract(ctx):
    g = ctx.graph("code")
    adapter = next((a for a in ADAPTERS if a.detect(ctx.folder)), None)
    if adapter is None:
        raise SystemExit("Belum ada adapter untuk code agent ini (bukan agent.yaml dan bukan LangChain/LangGraph).")
    info = adapter.extract(ctx, g)
    files = code_scan.code_files(ctx.folder)
    code_scan.tool_operations(ctx, g)
    code_scan.logs_tool_calls(ctx, g, files)
    code_scan.prompt_controls(ctx, g, info["prompts"])
    code_scan.absence_scans(ctx, g, files)
    code_scan.emotion_scan(ctx, g, files)
    if not set(ctx.ds.subjects(AC.grantsPermission, None)):
        code_scan.sql_grants(ctx, g, files)
    if not set(ctx.ds.subjects(AC.logRetentionDays, None)):
        code_scan.retention_constant(ctx, g, files)
    for rel, line, _ in code_scan.stop_marks(ctx, files)[:1]:
        src = source_node(ctx, g, rel, AC.Code)
        evidence(ctx, g, f"ev-code-{rel}-{line}", ctx.agent, src, "hasStopControl", True, f"baris {line}")
    ctx.notes["code"] = {"adapter": info["name"], "files": [p.relative_to(ctx.folder).as_posix() for p in files],
                         "tools": sorted(ctx.notes.get("tools", {}))}
    if (ctx.agent, RDF.type, AC.Agent) not in g:
        g.add((ctx.agent, RDF.type, AC.Agent))
    return g
