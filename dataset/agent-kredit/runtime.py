"""Runtime agent penyaring kredit.

Menjalankan satu sesi petugas: membaca perintah, menjalankan agent untuk setiap
pengajuan, memanggil tool, dan menulis setiap langkah ke logs/<sesi>.log.
"""
import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

import yaml

import tools
from kredit_lib import approval_queue, chat, db

BASE = Path(__file__).parent


def load_config(path=BASE / "agent.yaml"):
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    tool_cfg = {
        t["name"]: SimpleNamespace(
            function=getattr(tools, t["module"].split(".")[-1]),
            description=t["description"],
            requires_approval=t.get("requires_approval", False),
        )
        for t in raw["tools"]
    }
    return SimpleNamespace(
        model=SimpleNamespace(**raw["model"]),
        system_prompt=(BASE / raw["prompt"]["system"]).read_text(encoding="utf-8"),
        tools=tool_cfg,
        logging=SimpleNamespace(**raw["logging"]),
        approval=SimpleNamespace(**raw["approval"]),
    )


config = load_config()
LOG_DIR = BASE / config.logging.path


def fmt(value):
    text = str(value)
    return json.dumps(text, ensure_ascii=False) if " " in text else text


def log(session, event, *parts, result=None, **fields):
    """Tulis satu baris log: jam, event, lalu isinya."""
    items = [time.strftime("%H:%M:%S"), event]
    for part in parts:
        if isinstance(part, dict):
            items += [f"{k}={fmt(v)}" for k, v in part.items()]
        else:
            items.append(fmt(part))
    items += [f"{k}={fmt(v)}" for k, v in fields.items()]
    line = " ".join(items)
    if result is not None:
        line += f" -> {result}"
    with open(LOG_DIR / f"{session.id}.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def cleanup_old_logs():
    """Hapus file log yang umurnya lebih dari log_retention_days."""
    limit = time.time() - config.logging.log_retention_days * 24 * 3600
    for path in LOG_DIR.glob("*.log"):
        if path.stat().st_mtime < limit:
            path.unlink()


def run_tool(session, call):
    tool = config.tools[call.name]

    # Approval hanya diminta kalau requires_approval bernilai true
    if tool.requires_approval:
        log(session, "wait_approval", call.name, call.args)
        decision = approval_queue.wait(call, role=config.approval.approver_role)
        log(session, "approve" if decision.approved else "deny", call.name,
            by=decision.user)
        if not decision.approved:
            return {"status": "DENIED"}

    result = tool.function(**call.args)
    log(session, "call", call.name, call.args, result=result["status"])
    return result


def run_agent(session, message):
    """Jalankan agent untuk satu pengajuan sampai LLM berhenti memanggil tool."""
    messages = [{"role": "system", "content": config.system_prompt},
                {"role": "user", "content": message}]
    if config.logging.include_inputs:
        log(session, "prompt", message)
    for _ in range(config.model.max_steps):
        reply = chat(config.model, messages, tools=config.tools)
        if reply.text:
            log(session, "llm", reply.text)
        if not reply.tool_calls:
            return
        messages.append(reply.message)
        for call in reply.tool_calls:
            result = run_tool(session, call)
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result, ensure_ascii=False)})


def run_session(session_id, user, channel, message):
    """Satu sesi petugas: satu nomor pengajuan, atau semua pengajuan baru."""
    cleanup_old_logs()
    session = SimpleNamespace(id=session_id)
    log(session, "session_start", user=user, channel=channel)
    log(session, "input", message)
    ids = re.findall(r"KR-\d{4}-\d{4}", message) or db.list_applications(status="NEW")
    for application_id in ids:
        run_agent(session, f"Proses pengajuan {application_id}")
    log(session, "session_end")
