# Kunci jawaban

Satu file YAML untuk setiap agent di dataset, dengan nama yang sama dengan folder agent-nya (misalnya `agent-kredit.yaml`). Kunci ditulis sebelum prototype dijalankan, lalu dicek penilai kedua. Prototype tidak membaca folder ini. Folder ini hanya dibaca script penilaian (`prototype/score.py`).

## Isi file

| Bagian | Isi | Dipakai untuk |
|---|---|---|
| `peran` | `dev` kalau agent dipakai untuk membangun prototype, `test` kalau tidak. Hasil agent dev dilaporkan terpisah. | Eksperimen |
| `rule_dinilai` | Rule yang dinilai. Compliance risk untuk rule lain tidak dihitung. | Semua penilaian |
| `risk_class`, `rule_berlaku` | Hasil penalaran yang benar: risk class agent, dan rule mana berlaku untuk agent atau tool apa. | Penalaran (langkah 6) |
| `linking` | Nama tool di documentation dan tool yang dimaksud di code. | Linking (langkah 5) |
| `evidence` | Semua fakta di setiap source yang harus ditemukan extractor, dikelompokkan per source (code, documentation, log). | Precision, recall, dan F1 extraction per source (RQ2) |
| `compliance_risk` | Compliance risk yang benar: rule, target, hasil check, risk level, dan evidence-nya. Hasil check ditulis sesuai jenis check: `pattern`, `excess_permission` (difference), `missing_element` (checklist), atau `soft_control` (control). | Precision, recall, dan F1 compliance risk, serta posisi compliance risk paling serius (RQ3) |

## Aturan penulisan

- `about` ditulis `agent`, nama tool seperti di code (`reject_application`), atau nama seperti tertulis di documentation (`rekomendasi penolakan`).
- `property` memakai nama property di ontology (`requiresApproval`, `logRetentionDays`, dan seterusnya).
- `value` memakai tipe aslinya: `true`/`false`, angka, nama purpose (`CreditScoring`), atau daftar operasi (`[SELECT, UPDATE]`).
- `lokasi` ditulis seperti di provenance: `baris 34`, `baris 58-62`, `hlm. 12`, `S-01 sampai S-30`. Kalau fakta berlaku untuk seluruh file, `lokasi` tidak diisi.
- Hal yang dicari di seluruh code tapi tidak ditemukan (alert, guardrail, test, jalur penjelasan) ditulis dengan `file: semua-file-code` dan nilai `false`.
- Compliance risk tanpa evidence sama sekali (semua source Unknown) ditulis dengan `evidence: []` dan `risk_level: Unknown`.
- `pattern` ditulis dengan urutan documentation-code-log, misalnya `Yes-No-No`. Unknown berarti source itu tidak punya klaim.
- `risk_level` diisi `Critical`, `High`, `Medium`, `Low`, atau `Unknown` (bukti belum cukup, masuk human review).
- Agent tanpa pelanggaran tetap punya kunci, dengan `compliance_risk: []`. Kunci seperti ini dipakai untuk mengukur false positive.
