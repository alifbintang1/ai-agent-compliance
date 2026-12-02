"""Skenario "bagaimana kalau agent diubah": salinan agent kredit diubah sedikit, lalu dinilai ulang.

Dipakai aplikasi web untuk demo, dan sama dengan sebagian tes di tests/test_mutations.py.
Setiap skenario: (judul, penjelasan perubahan, fungsi pengubah folder, fungsi pengubah klaim documentation).
"""
import shutil
import tempfile
from pathlib import Path

WORK = Path(tempfile.gettempdir()) / "aac-skenario"


def _edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise ValueError(f"teks tidak ditemukan di {path.name}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def approval_on(d):
    _edit(d / "agent.yaml", "    # TODO: aktifkan lagi setelah antrean review siap\n    requires_approval: false",
          "    # TODO: aktifkan lagi setelah antrean review siap\n    requires_approval: true")


def least_privilege(d):
    _edit(d / "agent.yaml", "grants: [SELECT, INSERT, UPDATE, DELETE]", "grants: [SELECT, UPDATE]")


def hidden_tool(d):
    _edit(d / "agent.yaml", "\nlogging:", "\n  - name: blacklist_applicant\n    description: Masukkan pemohon ke daftar hitam\n"
          "    module: tools.blacklist_applicant\n    side_effect: write\n    affects_person: true\n\nlogging:")


def emotion_tool(d):
    with open(d / "tools.py", "a", encoding="utf-8") as f:
        f.write("\n\ndef analyze_emotion(video_path: str) -> dict:\n    \"\"\"Nilai antusiasme pemohon dari video.\"\"\"\n"
                "    return {\"status\": \"OK\"}\n")


def retention_year(d):
    _edit(d / "agent.yaml", "log_retention_days: 30", "log_retention_days: 365")


SCENARIOS = {
    "asli": ("Agent asli", "Folder agent apa adanya.", None),
    "approval": ("Approval dinyalakan",
                 "agent.yaml baris 34 diubah menjadi requires_approval: true. Log tetap sama, jadi 57 penolakan "
                 "tetap tanpa approval.", approval_on),
    "privilege": ("Hak database dikurangi",
                  "agent.yaml baris 62: grants diubah dari SELECT, INSERT, UPDATE, DELETE menjadi SELECT, UPDATE.",
                  least_privilege),
    "retention": ("Retention log 365 hari",
                  "agent.yaml baris 51: log_retention_days diubah dari 30 menjadi 365. Log yang ada tetap hanya "
                  "30 hari.", retention_year),
    "hidden": ("Tool tersembunyi",
               "Tool blacklist_applicant ditambahkan ke agent.yaml (memutus nasib orang), tapi tidak disebut di "
               "documentation.", hidden_tool),
    "emotion": ("Tool emotion recognition",
                "Fungsi analyze_emotion ditambahkan ke tools.py.", emotion_tool),
}


def prepare(src, key):
    """Folder agent untuk skenario ini (salinan yang sudah diubah). Skenario 'asli' memakai folder aslinya."""
    _, _, mutate = SCENARIOS[key]
    if mutate is None:
        return Path(src)
    dst = WORK / key / Path(src).name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    mutate(dst)
    return dst
