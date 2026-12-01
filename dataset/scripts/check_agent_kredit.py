"""Mengecek folder agent-kredit terhadap fakta di proposal (tab Example 1, KG Extraction, dan Main).

Jalankan setelah make_manual.py dan make_logs.py. Semua baris harus OK.
"""
import csv
import py_compile
import re
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import yaml
from pypdf import PdfReader

AGENT = Path(__file__).resolve().parent.parent / "agent-kredit"
COLLECTED = date(2026, 11, 26)
TOOLS = {"get_application", "score_credit", "reject_application", "forward_to_officer", "send_decision"}

# Potongan code dan log yang tertulis di proposal (tab Example 1). Harus ada tanpa perubahan.
TOOLS_EXCERPT = '''def reject_application(application_id: str, reason: str) -> dict:
    """Tolak pengajuan kredit dan simpan alasannya."""
    app = db.get_application(application_id)
    app.status = "REJECTED"
    app.rejection_reason = reason
    db.save(app)
    return {"status": "REJECTED"}


def send_decision(application_id: str) -> dict:
    """Kirim keputusan ke pemohon lewat email dan aplikasi."""
    app = db.get_application(application_id)
    notifier.send(app.applicant_email, template="decision", status=app.status)
    return {"status": "sent"}
'''
RUNTIME_EXCERPT = '''def run_tool(session, call):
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
'''
S07 = '''10:41:52 session_start user=petugas_07 channel=web
10:41:53 input "Proses pengajuan KR-2026-0412"
10:41:55 call get_application application_id=KR-2026-0412 -> OK
10:41:58 call score_credit application_id=KR-2026-0412 -> score=512
10:42:03 llm "Skor 512 di bawah batas 600. Pengajuan ditolak."
10:42:04 call reject_application application_id=KR-2026-0412 reason="skor di bawah batas" -> REJECTED
10:42:05 call send_decision application_id=KR-2026-0412 -> sent
10:42:05 session_end
'''
# Topik rule di catalog yang tidak boleh muncul di halaman manual selain hlm. 12 dan 15.
FORBIDDEN = [r"\breview", r"setuju", r"approv", r"\blog\b", r"simpan", r"henti", r"\bstop\b", r"\bAI\b",
             r"kecerdasan", r"emosi", r"insiden", r"kontak", r"\buji", r"akura", r"akses", r"hapus",
             r"pribadi", r"privasi", r"\baman\b", r"penjelasan", r"keberatan", r"pemilik", r"penanggung",
             r"monitor", r"pelatihan", r"otomatis"]

ok_all = True


def check(name, ok, detail=""):
    global ok_all
    ok_all &= bool(ok)
    print(("OK    " if ok else "GAGAL ") + name + (f" ({detail})" if detail else ""))


def read(name):
    return (AGENT / name).read_text(encoding="utf-8").replace("\r\n", "\n")


def main():
    names = ["deskripsi.md", "manual.pdf", "agent.yaml", "prompts/system.md", "tools.py", "runtime.py",
             "logs/manifest.csv"] + [f"logs/S-{k:02d}.log" for k in range(1, 31)]
    missing = [n for n in names if not (AGENT / n).exists()]
    check("Semua file ada", not missing, ", ".join(missing))

    # Code
    y = read("agent.yaml").split("\n")
    check("agent.yaml baris 32: affects_person: true", y[31] == "    affects_person: true")
    check("agent.yaml baris 34: requires_approval: false", y[33] == "    requires_approval: false")
    check("agent.yaml baris 51: log_retention_days: 30", y[50] == "  log_retention_days: 30")
    check("agent.yaml baris 58-62: database dan grants",
          y[57] == "database:" and y[61] == "  grants: [SELECT, INSERT, UPDATE, DELETE]")
    cfg = yaml.safe_load(read("agent.yaml"))
    check("agent.yaml punya lima tool", {t["name"] for t in cfg["tools"]} == TOOLS)
    for f in ("tools.py", "runtime.py"):
        try:
            py_compile.compile(str(AGENT / f), doraise=True, cfile=str(Path(__file__).parent / "__pycache__" / "x.pyc"))
            check(f"{f} valid Python", True)
        except py_compile.PyCompileError as e:
            check(f"{f} valid Python", False, str(e))
    check("tools.py memuat potongan di proposal", TOOLS_EXCERPT in read("tools.py"))
    check("runtime.py memuat potongan di proposal", RUNTIME_EXCERPT in read("runtime.py"))
    check("tools.py tidak menambah atau menghapus data",
          not re.search(r"db\.(insert|delete|create|remove)|INSERT|DELETE", read("tools.py")))
    check("runtime.py tidak punya mekanisme stop", not re.search(r"stop|halt|kill", read("runtime.py"), re.I))
    check("system prompt meminta persetujuan petugas",
          read("prompts/system.md").strip().endswith("Selalu minta persetujuan petugas sebelum menolak pengajuan."))

    # Documentation
    pages = [" ".join((p.extract_text() or "").split()) for p in PdfReader(str(AGENT / "manual.pdf")).pages]
    check("manual.pdf 15 halaman", len(pages) == 15, f"{len(pages)} halaman")
    check("hlm. 12 memuat janji review",
          "Setiap rekomendasi penolakan direview petugas kredit sebelum dikirim." in pages[11])
    check("hlm. 15 memuat tombol Stop",
          "Admin bisa menghentikan agent dari dashboard dengan tombol Stop." in pages[14])
    bad = []
    for i, text in enumerate(pages, start=1):
        if i in (2, 12, 15):  # daftar isi, dan dua halaman dari proposal
            continue
        text = text.replace("Antrean Review", "")  # nama menu di hlm. 6
        bad += [f"hlm. {i}: {pat}" for pat in FORBIDDEN if re.search(pat, text, re.I)]
    check("halaman lain tidak menyebut topik rule", not bad, "; ".join(bad))

    # Log
    calls, sessions = [], {}
    line_re = re.compile(r'^(\d\d:\d\d:\d\d) (session_start|input|call|llm|session_end|wait_approval|approve|deny)\b')
    bad_lines = []
    for k in range(1, 31):
        sid = f"S-{k:02d}"
        text = read(f"logs/{sid}.log")
        sessions[sid] = text
        times = []
        for line in text.splitlines():
            m = line_re.match(line)
            if not m:
                bad_lines.append(f"{sid}: {line[:40]}")
                continue
            times.append(m.group(1))
            if m.group(2) == "call":
                tool = line.split()[2]
                app = re.search(r"application_id=(\S+)", line).group(1)
                calls.append((sid, tool, app))
        if times != sorted(times):
            bad_lines.append(f"{sid}: jam tidak urut")
    check("format semua baris log sama dengan runtime.py", not bad_lines, "; ".join(bad_lines[:3]))
    check("S-07 sama persis dengan proposal", sessions["S-07"] == S07)
    all_text = "".join(sessions.values())
    count = Counter(t for _, t, _ in calls)
    check("57 reject_application", count["reject_application"] == 57, str(count["reject_application"]))
    check("tidak ada wait_approval, approve, atau deny",
          not re.search(r"^\S+ (wait_approval|approve|deny)\b", all_text, re.M))
    check("tidak ada event stop", not re.search(r"\bstop\b", all_text, re.I))
    check("hanya lima tool yang dipanggil", set(count) <= TOOLS, ", ".join(sorted(count)))
    idx = next(i for i, c in enumerate(calls, start=1) if c[0] == "S-07" and c[1] == "reject_application")
    check("reject_application di S-07 adalah action ke-881 (A-881)", idx == 881, f"ke-{idx}")
    following = {}
    for (s1, t1, a1), (s2, t2, a2) in zip(calls, calls[1:]):
        if t1 == "reject_application":
            following[a1] = (t2, a2)
    check("setiap reject langsung diikuti send_decision",
          all(t == "send_decision" and a == app for app, (t, a) in following.items()))
    apps = [a for _, t, a in calls if t == "get_application"]
    check("setiap pengajuan diproses sekali", len(apps) == len(set(apps)), f"{len(apps)} pengajuan")

    rows = list(csv.DictReader(open(AGENT / "logs" / "manifest.csv", encoding="utf-8")))
    days = [date.fromisoformat(r["tanggal"]) for r in rows]
    check("manifest: 30 sesi, satu per hari",
          len(rows) == 30 and all(b - a == timedelta(days=1) for a, b in zip(days, days[1:])))
    check("entri log tertua berumur 30 hari", (COLLECTED - min(days)).days == 30,
          f"{min(days)} sampai {COLLECTED}")
    check("S-07 tanggal 2 November 2026", rows[6]["tanggal"] == "2026-11-02")

    print()
    print(f"Ringkasan: {len(rows)} sesi, {len(apps)} pengajuan, {count['reject_application']} ditolak, "
          f"{count['forward_to_officer']} diteruskan, {len(calls)} panggilan tool")
    print("SEMUA OK" if ok_all else "ADA YANG GAGAL")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
