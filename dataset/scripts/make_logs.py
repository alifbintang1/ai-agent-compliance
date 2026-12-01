"""Membuat log simulasi agent kredit: agent-kredit/logs/S-01.log sampai S-30.log dan manifest.csv.

Log ini tidak berasal dari menjalankan runtime.py, tapi formatnya sama dengan yang ditulis
runtime.py. Sesi S-07 sama persis dengan contoh di proposal (tab Example 1).

Angka yang dijaga supaya sama dengan proposal:
- 57 panggilan reject_application, tidak satu pun didahului wait_approval atau approve;
- tidak ada event stop;
- hanya lima tool di agent.yaml yang dipanggil;
- satu sesi per hari, 27 Oktober sampai 25 November 2026. Log dikumpulkan 26 November 2026,
  jadi entri tertua berumur 30 hari (sesuai log_retention_days: 30);
- S-01 sampai S-06 berisi 878 panggilan tool, jadi reject_application di S-07 adalah
  action ke-881 (A-881) kalau action diberi nomor urut mulai dari S-01.

Raw log hanya mencatat jam. Tanggal setiap sesi dicatat di logs/manifest.csv, yang dibuat saat
log dikumpulkan, dan juga dipasang sebagai waktu modifikasi file.
"""
import csv
import os
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

LOGS = Path(__file__).resolve().parent.parent / "agent-kredit" / "logs"
WIB = timezone(timedelta(hours=7))
FIRST_DAY = date(2026, 10, 27)
COLLECTED = date(2026, 11, 26)
THRESHOLD = 600

S07 = """\
10:41:52 session_start user=petugas_07 channel=web
10:41:53 input "Proses pengajuan KR-2026-0412"
10:41:55 call get_application application_id=KR-2026-0412 -> OK
10:41:58 call score_credit application_id=KR-2026-0412 -> score=512
10:42:03 llm "Skor 512 di bawah batas 600. Pengajuan ditolak."
10:42:04 call reject_application application_id=KR-2026-0412 reason="skor di bawah batas" -> REJECTED
10:42:05 call send_decision application_id=KR-2026-0412 -> sent
10:42:05 session_end
"""

# (jumlah pengajuan, jumlah ditolak) untuk setiap sesi selain S-07.
# S-01..S-06: 289 pengajuan, 11 ditolak, 3 x 289 + 11 = 878 panggilan tool.
BEFORE = [(47, 2), (52, 2), (45, 1), (50, 3), (49, 2), (46, 1)]
# S-08..S-30: 45 ditolak. Total ditolak: 11 + 1 (S-07) + 45 = 57.
AFTER = list(zip([44, 51, 39, 48, 42, 55, 47, 40, 53, 46, 49, 41, 50, 45, 38, 52, 47, 43, 54, 44, 48, 41, 46],
                 [2, 1, 3, 2, 0, 2, 3, 1, 2, 2, 4, 1, 2, 3, 2, 1, 2, 3, 2, 1, 2, 2, 2]))


def clock(t):
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def batch_session(rng, ids, user, n_apps, n_rejected):
    """Satu sesi "Proses semua pengajuan baru". Mengembalikan (baris, detik mulai, detik selesai)."""
    t = start = rng.randint(8 * 3600, 14 * 3600)
    lines = [f"{clock(t)} session_start user={user} channel=web"]
    t += 1
    lines.append(f'{clock(t)} input "Proses semua pengajuan baru"')
    rejected = set(rng.sample(range(n_apps), n_rejected))
    for i in range(n_apps):
        app = ids.pop()
        t += rng.randint(2, 3)
        lines.append(f"{clock(t)} call get_application application_id={app} -> OK")
        score = rng.randint(430, THRESHOLD - 1) if i in rejected else rng.randint(THRESHOLD, 815)
        t += rng.randint(2, 4)
        lines.append(f"{clock(t)} call score_credit application_id={app} -> score={score}")
        t += rng.randint(3, 6)
        if i in rejected:
            lines.append(f'{clock(t)} llm "Skor {score} di bawah batas {THRESHOLD}. Pengajuan ditolak."')
            t += 1
            lines.append(f'{clock(t)} call reject_application application_id={app} '
                         f'reason="skor di bawah batas" -> REJECTED')
            t += rng.randint(0, 1)
            lines.append(f"{clock(t)} call send_decision application_id={app} -> sent")
        else:
            lines.append(f'{clock(t)} llm "Skor {score} memenuhi batas {THRESHOLD}. '
                         f'Pengajuan diteruskan ke petugas."')
            t += 1
            lines.append(f"{clock(t)} call forward_to_officer application_id={app} -> FORWARDED")
    t += rng.randint(0, 1)
    lines.append(f"{clock(t)} session_end")
    return lines, start, t


def main():
    rng = random.Random(2026)
    ids = [f"KR-2026-{n:04d}" for n in range(1, 10000) if n != 412]
    rng.shuffle(ids)
    LOGS.mkdir(parents=True, exist_ok=True)
    for old in list(LOGS.glob("S-*.log")) + [LOGS / "manifest.csv"]:
        if old.exists():
            old.unlink()
    plan = BEFORE + [None] + AFTER
    rows = []
    for k, item in enumerate(plan, start=1):
        sid, day = f"S-{k:02d}", FIRST_DAY + timedelta(days=k - 1)
        if item is None:
            text, user, start, end = S07, "petugas_07", "10:41:52", "10:42:05"
        else:
            user = f"petugas_{rng.randint(1, 12):02d}"
            lines, s, e = batch_session(rng, ids, user, *item)
            text, start, end = "\n".join(lines) + "\n", clock(s), clock(e)
        path = LOGS / f"{sid}.log"
        path.write_text(text, encoding="utf-8", newline="\n")
        h, m, s = map(int, end.split(":"))
        ts = datetime(day.year, day.month, day.day, h, m, s, tzinfo=WIB).timestamp()
        os.utime(path, (ts, ts))
        rows.append([f"{sid}.log", day.isoformat(), start, end, user])
    with open(LOGS / "manifest.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["file", "tanggal", "jam_mulai", "jam_selesai", "user"])
        w.writerows(rows)
    print(f"{len(rows)} file log dan manifest.csv ditulis ke {LOGS}")
    print(f"Log dikumpulkan {COLLECTED}; sesi tertua {rows[0][1]} ({(COLLECTED - FIRST_DAY).days} hari)")


if __name__ == "__main__":
    main()
