"""Adapter code: konfigurasi agent.yaml + tool berupa fungsi Python (pola agent kredit).

Dari agent.yaml dibaca (dengan nomor baris):
- daftar tool: requires_approval, affects_person, side_effect, dan module fungsi tool-nya;
- owner (penanggung jawab agent), log_retention_days, file system prompt;
- database: grants, dan komentar yang menyebut akun dipakai bersama.
"""
import re

import yaml
from rdflib import RDF

from ..common import AC, evidence, permission, source_node

CONFIG = "agent.yaml"
SHARED = re.compile(r"\b(bersama|shared|juga dipakai|dipakai juga)\b", re.I)


def detect(folder):
    if not (folder / CONFIG).exists():
        return False
    root = yaml.safe_load((folder / CONFIG).read_text(encoding="utf-8")) or {}
    return isinstance(root, dict) and "tools" in root


def _mapping(node):
    """MappingNode YAML -> {key: (key_node, value_node)}."""
    return {k.value: (k, v) for k, v in node.value}


def _line(node):
    return node.start_mark.line + 1


def _last_line(node):
    if isinstance(node, yaml.MappingNode):
        return max(max(_line(k), _last_line(v)) for k, v in node.value)
    if isinstance(node, yaml.SequenceNode):
        return max([_line(node)] + [_last_line(n) for n in node.value])
    return _line(node)


def _bool(node):
    return node.value.strip().lower() in ("true", "yes", "on")


def _tool(ctx, g, src, item):
    """Satu tool di daftar tools: node Tool dan evidence affectsPerson / requiresApproval / sideEffect."""
    m = _mapping(item)
    name = m["name"][1].value
    tool = ctx.ex[name]
    g.add((ctx.agent, AC.hasTool, tool))
    g.add((tool, RDF.type, AC.Tool))
    module = m["module"][1].value if "module" in m else f"tools.{name}"
    ctx.note("tools", {})[name] = {"description": m["description"][1].value if "description" in m else "",
                                   "module": module, "file": module.rsplit(".", 1)[0].replace(".", "/") + ".py",
                                   "function": module.rsplit(".", 1)[-1]}
    for key, prop in (("affects_person", "affectsPerson"), ("requires_approval", "requiresApproval")):
        if key in m:
            ln = _line(m[key][0])
            evidence(ctx, g, f"ev-code-{CONFIG}-{ln}", tool, src, prop, _bool(m[key][1]), f"baris {ln}")
    if "side_effect" in m:
        ln = _line(m["side_effect"][0])
        evidence(ctx, g, f"ev-code-{CONFIG}-{ln}", tool, src, "sideEffect", m["side_effect"][1].value.strip(),
                 f"baris {ln}")


def _retention(ctx, g, src, root):
    log_cfg = _mapping(root["logging"][1]) if "logging" in root else {}
    if "log_retention_days" in log_cfg:
        k, v = log_cfg["log_retention_days"]
        ln = _line(k)
        evidence(ctx, g, f"ev-code-{CONFIG}-{ln}", ctx.agent, src, "logRetentionDays", int(v.value), f"baris {ln}")


def _shared_account(ctx, g, src, user_key, lines):
    """Komentar di baris user atau tepat di atasnya yang menyebut akun dipakai bersama."""
    ln = _line(user_key)
    above = lines[ln - 2].strip() if ln > 1 else ""
    same = lines[ln - 1].split("#", 1)[1] if "#" in lines[ln - 1] else ""
    if SHARED.search(same):
        evidence(ctx, g, f"ev-code-{CONFIG}-{ln}", ctx.agent, src, "hasOwnIdentity", False, f"baris {ln}")
    elif above.startswith("#") and SHARED.search(above):
        evidence(ctx, g, f"ev-code-{CONFIG}-{ln - 1}", ctx.agent, src, "hasOwnIdentity", False, f"baris {ln - 1}-{ln}")


def _database(ctx, g, src, root, lines):
    if "database" not in root:
        return
    k, v = root["database"]
    db = _mapping(v)
    if "grants" in db:
        start, end = _line(k), _last_line(v)
        resource = "database " + ctx.name.replace("agent-", "")
        perms = [permission(ctx, g, n.value.upper(), resource) for n in db["grants"][1].value]
        evidence(ctx, g, f"ev-code-{CONFIG}-{start}-{end}", ctx.agent, src, "grantsPermission", perms,
                 f"baris {start}-{end}")
    if "user" in db:
        ctx.notes["database_user"] = db["user"][1].value
        _shared_account(ctx, g, src, db["user"][0], lines)


def extract(ctx, g):
    text = (ctx.folder / CONFIG).read_text(encoding="utf-8")
    lines = text.splitlines()
    root = _mapping(yaml.compose(text))
    src = source_node(ctx, g, CONFIG, AC.Code)
    g.add((ctx.agent, RDF.type, AC.Agent))
    for key in ("owner", "agent_id"):
        if key in root:
            ln = _line(root[key][0])
            evidence(ctx, g, f"ev-code-{CONFIG}-{ln}", ctx.agent, src, "hasOwnIdentity", True, f"baris {ln}")
            break
    for item in root["tools"][1].value:
        _tool(ctx, g, src, item)
    _retention(ctx, g, src, root)
    _database(ctx, g, src, root, lines)
    prompts = []
    if "prompt" in root:
        for _, (_, v) in _mapping(root["prompt"][1]).items():
            path = ctx.folder / v.value
            if path.exists():
                prompts.append((v.value, 1, path.read_text(encoding="utf-8")))
    return {"name": "agent.yaml + fungsi Python", "prompts": prompts}
