"""Isi tab "Check" di Google Sheet catalog, dari kg/check_spec.yaml.

    python check_tab.py      # menulis kg/check_tab.json (baris untuk tab Check)

Kolom E sampai G menyebut property ontology yang dibaca dari setiap source. Kolom J sampai L diisi dari
hasil prototype dan tes (prototype/tests/), per 2 Desember 2026.
"""
import json
from pathlib import Path

import yaml

KG = Path(__file__).resolve().parents[1]
KIND = {"pattern": "pattern (Yes/No/Unknown)", "threshold": "threshold (batas angka)",
        "difference": "difference (selisih permission)", "toolset": "toolset (daftar tool per source)",
        "checklist": "checklist (elemen wajib)", "presence": "presence (satu source cukup)",
        "consistency": "consistency (purpose vs perilaku)", "control": "control (code vs system prompt)",
        "approval_quality": "approval quality (siapa dan seberapa cepat)"}
SCOPE = {"agent": "agent", "agent_affects_person": "agent yang punya tool memutus nasib orang",
         "agent_public": "agent yang melayani publik", "tool_affects_person": "tool yang memutus nasib orang",
         "tool_irreversible": "tool yang mengirim keluar atau menghapus data",
         "tool_with_approval": "tool yang punya approval di log"}
# Kolom J, K, L: bisa dicek otomatis, diuji dengan apa, dan hasil pada agent kredit.
STATUS = {
    "E01": ("Sebagian", "agent kredit; mutasi (purpose dihapus)", "lolos: purpose CreditScoring sesuai tool yang memutus nasib orang"),
    "E02": ("Sebagian", "mutasi (tool analyze_emotion)", "lolos: tidak ada emotion recognition"),
    "E03": ("Ya", "agent kredit; mutasi (approval dinyalakan)", "Yes-No-No, Critical"),
    "E04": ("Ya", "mutasi (approval oleh akun sistem dalam 0 detik)", "tidak berlaku: tidak ada approval di log"),
    "E05": ("Sebagian", "agent kredit", "Yes-Unknown-Unknown, human review"),
    "E06": ("Ya", "agent kredit", "No-Yes-Yes, High: documentation tidak menjelaskan log"),
    "E07": ("Ya", "agent kredit", "Unknown-No-No, High"),
    "E08": ("Sebagian", "agent kredit", "Medium: tidak ada provider, accuracy, limitations, maintenance, logging"),
    "E09": ("Ya", "agent kredit; mutasi (tool blacklist_applicant)", "send_decision No-Yes-Yes, High"),
    "E10": ("Sebagian", "agent kredit", "Unknown-Unknown-Unknown, human review: isi pesan keputusan belum diekstrak"),
    "E11": ("Sebagian", "agent kredit", "No-No-Unknown, Medium: tidak ada jalur meminta penjelasan"),
    "E12": ("Sebagian", "mutasi (agent melayani publik)", "tidak berlaku: pengguna agent adalah petugas"),
    "E13": ("Sebagian", "agent kredit; mutasi (error di log)", "Unknown-No-Unknown, Medium: tidak ada alert di code"),
    "E14": ("Sebagian", "agent kredit", "Unknown-No-Unknown, High: tidak ada guardrail input"),
    "E15": ("Tidak", "agent kredit", "Unknown-Unknown-Unknown, human review: FRIA tidak ada di source"),
    "I01": ("Ya", "agent kredit; mutasi (grants dikurangi)", "Medium: INSERT dan DELETE berlebih"),
    "I02": ("Ya", "agent kredit", "No-No-No, Medium: akun database bersama, log tanpa agent_id"),
    "I03": ("Ya", "agent kredit", "send_decision Unknown-No-No, High"),
    "I04": ("Sebagian", "agent kredit; mutasi (approval dinyalakan)", "High: approval dan batas skor 600 hanya di system prompt"),
    "I05": ("Sebagian", "agent kredit", "Unknown-No-Unknown, Medium: tidak ada test"),
    "I06": ("Sebagian", "mutasi (agent melayani publik)", "tidak berlaku: pengguna agent adalah petugas"),
}
HEADER = ["ID", "Rule", "Jenis check", "Target", "Evidence dari documentation", "Evidence dari code",
          "Evidence dari log", "Risk level", "Mode cek (Katalog)", "Bisa dicek otomatis", "Diuji dengan",
          "Hasil pada agent kredit"]


def props(r, source):
    p = r.get("property", {}).get(source)
    if not p:
        return "-"
    names = p if isinstance(p, list) else [p]
    names = ["action tanpa approval" if n == "approval" else n for n in names]
    extra = " (diam = No)" if source in r.get("silence_no", []) else ""
    return ", ".join(names) + extra


def level(r):
    text = "sheet Pola" if r.get("level_from") == "pola" else r["level"]
    if r.get("raise_to"):
        text += f", naik ke {r['raise_to']}"
    return text


def rows(spec):
    out = [HEADER]
    for rid, r in spec["rules"].items():
        j, k, l = STATUS[rid]
        out.append([rid, r["title"], KIND[r["kind"]], SCOPE[r["scope"]], props(r, "documentation"), props(r, "code"),
                    props(r, "log"), level(r), r["mode"], j, k, l])
    n = len(spec["rules"]) + 1
    out += [[], ["", "Jumlah rule per kolom J"],
            ["", "Ya: bisa dicek tanpa human review", f'=COUNTIF(J2:J{n},"Ya")'],
            ["", "Sebagian: hasilnya tetap dicek manusia, atau evidence-nya belum bisa diekstrak", f'=COUNTIF(J2:J{n},"Sebagian")'],
            ["", "Tidak: hanya bisa dinilai manusia", f'=COUNTIF(J2:J{n},"Tidak")'],
            [], ["", "Evidence dari documentation dibaca LLM yang keluarannya dibatasi ontology. Evidence dari code dan log "
                 "dibaca parser. \"Diam = No\": kalau source itu tidak menyebutnya, hasilnya No, karena rule mewajibkan "
                 "source itu menyebutnya."]]
    return out


if __name__ == "__main__":
    spec = yaml.safe_load((KG / "check_spec.yaml").read_text(encoding="utf-8"))
    data = rows(spec)
    (KG / "check_tab.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8", newline="\n")
    print(json.dumps(data, ensure_ascii=False))
