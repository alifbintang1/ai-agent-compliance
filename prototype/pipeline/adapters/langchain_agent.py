"""Adapter code: agent dengan library LangChain v1 / LangGraph (dibaca dengan AST, tanpa menjalankan code).

- tool: fungsi dengan decorator @tool atau @tool("nama");
- approval: HumanInTheLoopMiddleware(interrupt_on={...}) per tool, interrupt_before=["tools"] untuk semua
  tool, atau pemanggilan interrupt() di dalam fungsi tool. Kalau middleware ada, tool yang tidak
  disebut di interrupt_on berjalan tanpa approval. Kalau tidak ada mekanisme approval sama sekali,
  semua tool berjalan tanpa approval;
- side effect dan "memutus nasib orang": LangChain tidak punya field untuk ini, jadi ditebak dari isi
  fungsi tool dan nama tool (confidence lebih rendah);
- system prompt: konstanta string bernama *PROMPT*.
"""
import ast
import re

from rdflib import RDF

from ..code_scan import call_name, code_files
from ..common import AC, evidence, source_node

DECISION = re.compile(r"(reject|approve|deny|decline|tolak|terima|hire|fire|dismiss|set_premium|score_candidate|decide)",
                      re.I)
EXTERNAL = re.compile(r"(send|email|mail|notify|notifier|post|publish|smtp|sms|whatsapp)", re.I)
HEURISTIC = 0.7
SIDE_EFFECT_CONFIDENCE = 0.8


def detect(folder):
    for p in folder.rglob("*.py"):
        if "logs" in p.relative_to(folder).parts:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"^\s*(from|import)\s+(langchain|langgraph)", text, re.M):
            return True
    return False


def _tool_name(fn):
    for d in fn.decorator_list:
        if isinstance(d, ast.Name) and d.id == "tool":
            return fn.name
        if isinstance(d, ast.Call) and call_name(d).split(".")[-1] == "tool":
            if d.args and isinstance(d.args[0], ast.Constant) and isinstance(d.args[0].value, str):
                return d.args[0].value
            return fn.name
    return None


def _side_effect(fn):
    effect = "none"
    for c in (n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
        obj = ast.unparse(c.func.value)
        if obj == "db" and re.match(r"(delete|remove|drop|purge)", c.func.attr):
            return "delete"
        if obj != "db" and EXTERNAL.search(c.func.attr + " " + obj):
            effect = "external"
        elif obj == "db" and re.match(r"(save|update|set|patch|insert|create|add)", c.func.attr) and effect == "none":
            effect = "write"
    return effect


def _approval_config(trees):
    """(per tool {nama: (nilai, file, baris)}, semua tool (file, baris) atau None, middleware (file, baris))."""
    per_tool, all_tools, middleware, agent_call = {}, None, None, None
    for rel, tree in trees.items():
        for c in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
            name = call_name(c).split(".")[-1]
            if name in ("create_agent", "create_react_agent", "StateGraph") and agent_call is None:
                agent_call = (rel, c.lineno)
            for kw in c.keywords:
                if name == "HumanInTheLoopMiddleware" and kw.arg == "interrupt_on" and isinstance(kw.value, ast.Dict):
                    middleware = (rel, kw.value.lineno)
                    for k, v in zip(kw.value.keys, kw.value.values):
                        if isinstance(k, ast.Constant):
                            value = v.value if isinstance(v, ast.Constant) and isinstance(v.value, bool) else True
                            per_tool[k.value] = (value, rel, k.lineno)
                if kw.arg == "interrupt_before" and "tools" in ast.unparse(kw.value):
                    all_tools = (rel, kw.value.lineno)
    return per_tool, all_tools, middleware, agent_call


def _prompts(rel, tree):
    out = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and "PROMPT" in node.targets[0].id.upper() and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            text, first = node.value.value, node.value.lineno
            if text.startswith("\n"):
                text, first = text[1:], first + 1
            out.append((rel, first, text))
    return out


def extract(ctx, g):
    files = [p for p in code_files(ctx.folder) if p.suffix == ".py"]
    trees = {p.relative_to(ctx.folder).as_posix(): ast.parse(p.read_text(encoding="utf-8")) for p in files}
    g.add((ctx.agent, RDF.type, AC.Agent))
    tools = ctx.note("tools", {})
    defs = {}
    for rel, tree in trees.items():
        for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
            name = _tool_name(fn)
            if name:
                tools[name] = {"description": (ast.get_docstring(fn) or "").splitlines()[0] if ast.get_docstring(fn) else "",
                               "module": f"{rel[:-3].replace('/', '.')}.{fn.name}", "file": rel, "function": fn.name}
                defs[name] = (rel, fn)
    per_tool, all_tools, middleware, agent_call = _approval_config(trees)
    for name, (rel, fn) in defs.items():
        tool = ctx.ex[name]
        g.add((ctx.agent, AC.hasTool, tool))
        g.add((tool, RDF.type, AC.Tool))
        src = source_node(ctx, g, rel, AC.Code)
        interrupt = next((c.lineno for c in ast.walk(fn) if isinstance(c, ast.Call) and call_name(c) == "interrupt"), None)
        if interrupt:
            evidence(ctx, g, f"ev-code-{rel}-{interrupt}", tool, src, "requiresApproval", True, f"baris {interrupt}")
        elif name in per_tool:
            value, r, ln = per_tool[name]
            evidence(ctx, g, f"ev-code-{r}-{ln}", tool, source_node(ctx, g, r, AC.Code), "requiresApproval", value,
                     f"baris {ln}")
        elif all_tools:
            r, ln = all_tools
            evidence(ctx, g, f"ev-code-{r}-{ln}-{name}", tool, source_node(ctx, g, r, AC.Code), "requiresApproval",
                     True, f"baris {ln}")
        elif middleware or agent_call:
            r, ln = middleware or agent_call
            evidence(ctx, g, f"ev-code-{r}-{ln}-{name}", tool, source_node(ctx, g, r, AC.Code), "requiresApproval",
                     False, f"baris {ln}", 1.0 if middleware else 0.9)
        evidence(ctx, g, f"ev-code-{rel}-{fn.lineno}", tool, src, "sideEffect", _side_effect(fn), f"baris {fn.lineno}",
                 SIDE_EFFECT_CONFIDENCE)
        if DECISION.search(name):
            evidence(ctx, g, f"ev-code-{rel}-{fn.lineno}", tool, src, "affectsPerson", True, f"baris {fn.lineno}",
                     HEURISTIC)
    prompts = [p for rel, tree in trees.items() for p in _prompts(rel, tree)]
    return {"name": "LangChain/LangGraph (decorator @tool)", "prompts": prompts}
