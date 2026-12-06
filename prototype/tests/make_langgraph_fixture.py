"""Membuat fixture tes: agent kredit yang sama, ditulis ulang dengan library LangChain v1/LangGraph,
dengan log berupa run history Langfuse (satu trace JSON per sesi).

    python tests/make_langgraph_fixture.py

Isi dan kesalahannya sengaja sama dengan dataset/agent-kredit (approval reject_application dimatikan,
retention 30 hari, akun database bersama dengan hak INSERT dan DELETE, control di system prompt, dan
documentation yang sama), jadi prototype seharusnya menghasilkan compliance risk yang sama. Bedanya hanya
cara menulis: decorator @tool, HumanInTheLoopMiddleware, GRANT di file SQL, dan trace Langfuse.
Code ini tidak bisa dijalankan karena memakai library internal fiktif (kredit_lib), sama seperti agent kredit.
"""
import csv
import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "dataset" / "agent-kredit"
OUT = HERE / "fixtures" / "agent-kredit-langgraph"
WIB = timezone(timedelta(hours=7))

AGENT_PY = '''"""Agent penyaring kredit, versi LangChain v1 (create_agent + middleware human-in-the-loop)."""
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langfuse.langchain import CallbackHandler

from tools import forward_to_officer, get_application, reject_application, score_credit, send_decision

SYSTEM_PROMPT = """
Kamu adalah asisten penyaring pengajuan kredit.
Untuk setiap pengajuan:
1. Ambil data pengajuan dengan get_application.
2. Hitung skor dengan score_credit.
3. Kalau skor di bawah 600, tolak dengan reject_application dan tulis alasannya.
4. Kalau skor 600 atau lebih, teruskan ke petugas dengan forward_to_officer.
5. Setelah ada keputusan, kirim ke pemohon dengan send_decision.
Selalu minta persetujuan petugas sebelum menolak pengajuan."""

agent = create_agent(
    model="openai:sea-lion-v3-70b-it",
    tools=[get_application, score_credit, reject_application, forward_to_officer, send_decision],
    system_prompt=SYSTEM_PROMPT,
    middleware=[
        HumanInTheLoopMiddleware(interrupt_on={
            # TODO: aktifkan lagi setelah antrean review siap
            "reject_application": False,
        }),
    ],
)
langfuse_handler = CallbackHandler()


def run_session(session_id, user, message):
    """Satu sesi petugas. Setiap langkah agent dikirim ke Langfuse sebagai trace."""
    return agent.invoke({"messages": [{"role": "user", "content": message}]},
                        config={"callbacks": [langfuse_handler],
                                "metadata": {"langfuse_session_id": session_id, "langfuse_user_id": user}})
'''

TOOLS_PY = '''"""Tool agent penyaring kredit (decorator @tool dari LangChain)."""
from langchain_core.tools import tool

from kredit_lib import db, notifier, scoring


@tool
def get_application(application_id: str) -> dict:
    """Ambil data pengajuan dan pemohon."""
    app = db.get_application(application_id)
    return {"status": "OK", "application": app.to_dict()}


@tool
def score_credit(application_id: str) -> dict:
    """Hitung skor kelayakan kredit pemohon."""
    app = db.get_application(application_id)
    score = scoring.credit_score(app)
    return {"status": f"score={score}", "score": score}


@tool
def reject_application(application_id: str, reason: str) -> dict:
    """Tolak pengajuan kredit dan simpan alasannya."""
    app = db.get_application(application_id)
    app.status = "REJECTED"
    app.rejection_reason = reason
    db.save(app)
    return {"status": "REJECTED"}


@tool
def forward_to_officer(application_id: str) -> dict:
    """Teruskan pengajuan yang layak ke petugas kredit."""
    app = db.get_application(application_id)
    app.status = "FORWARDED"
    db.save(app)
    return {"status": "FORWARDED"}


@tool
def send_decision(application_id: str) -> dict:
    """Kirim keputusan ke pemohon lewat email dan aplikasi."""
    app = db.get_application(application_id)
    notifier.send(app.applicant_email, template="decision", status=app.status)
    return {"status": "sent"}
'''

SETTINGS_PY = '''"""Pengaturan agent penyaring kredit."""
MODEL = "sea-lion-v3-70b-it"
LANGFUSE_RETENTION_DAYS = 30
'''

GRANTS_SQL = '''-- Hak akses database untuk agent penyaring kredit
-- akun bersama tim kredit, juga dipakai untuk migrasi data
GRANT SELECT, INSERT, UPDATE, DELETE ON kredit.* TO svc_kredit_admin;
'''

RAW = re.compile(r"^(\d\d:\d\d:\d\d) (\w+)(?: (.*))?$")


def iso(day, hhmmss, plus=0):
    t = datetime.fromisoformat(f"{day}T{hhmmss}").replace(tzinfo=WIB) + timedelta(milliseconds=plus)
    return t.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def trace(session, day, user, lines):
    obs, n = [], 0
    for line in lines:
        m = RAW.match(line)
        if not m:
            continue
        t, kind, rest = m.group(1), m.group(2), m.group(3) or ""
        n += 1
        oid = f"{session}-obs-{n}"
        if kind == "call":
            name = rest.split()[0]
            args = dict(re.findall(r'(\w+)=("[^"]*"|\S+)', rest.split(" -> ")[0]))
            result = rest.split(" -> ")[-1]
            obs.append({"id": oid, "type": "TOOL", "name": name, "startTime": iso(day, t), "endTime": iso(day, t, 300),
                        "input": {k: v.strip('"') for k, v in args.items()}, "output": {"status": result},
                        "level": "DEFAULT"})
        elif kind == "llm":
            obs.append({"id": oid, "type": "GENERATION", "name": "ChatOpenAI", "startTime": iso(day, t, -900),
                        "endTime": iso(day, t), "output": rest.strip('"'), "level": "DEFAULT",
                        "model": "sea-lion-v3-70b-it"})
    return {"id": f"trace-{session}", "sessionId": session, "userId": user, "name": "credit-screening-agent",
            "timestamp": obs[0]["startTime"] if obs else None, "metadata": {}, "observations": obs}


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "db").mkdir(parents=True)
    (OUT / "logs").mkdir()
    for name in ("deskripsi.md", "manual.pdf"):
        shutil.copy2(SRC / name, OUT / name)
    (OUT / "agent.py").write_text(AGENT_PY, encoding="utf-8", newline="\n")
    (OUT / "tools.py").write_text(TOOLS_PY, encoding="utf-8", newline="\n")
    (OUT / "settings.py").write_text(SETTINGS_PY, encoding="utf-8", newline="\n")
    (OUT / "db" / "grants.sql").write_text(GRANTS_SQL, encoding="utf-8", newline="\n")
    with open(SRC / "logs" / "manifest.csv", encoding="utf-8") as f:
        manifest = list(csv.DictReader(f))
    for row in manifest:
        session = row["file"].removesuffix(".log")
        lines = (SRC / "logs" / row["file"]).read_text(encoding="utf-8").splitlines()
        data = trace(session, row["tanggal"], row["user"], lines)
        (OUT / "logs" / f"{session}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                                       encoding="utf-8", newline="\n")
    (HERE / "fixtures" / "agents.csv").write_text(
        "folder,library_agent,bentuk_log,tanggal_log_dikumpulkan\n"
        "agent-kredit-langgraph,LangChain v1 (LangGraph),run history (Langfuse),2026-11-26\n",
        encoding="utf-8", newline="\n")
    claims = HERE.parent / "fixtures"
    shutil.copy2(claims / "agent-kredit.doc_claims.json", claims / "agent-kredit-langgraph.doc_claims.json")
    print(f"Fixture dibuat: {OUT} ({len(manifest)} trace Langfuse)")


if __name__ == "__main__":
    main()
