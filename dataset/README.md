# Dataset agent

Folder ini berisi agent yang akan dinilai prototype. Satu folder untuk satu agent, dan ketiga source (documentation, code, log) ada di dalamnya. Semua agent dan datanya fiktif.

| Isi | Keterangan |
|---|---|
| agents.csv | Daftar agent: folder, framework, bentuk log, dan tanggal log dikumpulkan |
| agent-kredit/ | Agent 1: penyaring pengajuan kredit, contoh di proposal (tab Example 1) |
| kunci/ | Kunci jawaban, satu file YAML per agent. Format: kunci/README.md |
| scripts/ | Pembuat manual dan log agent kredit, serta pengecek folder |

Kunci jawaban disimpan terpisah dari folder agent, supaya prototype tidak ikut membacanya. Yang membaca kunci hanya `prototype/score.py`.

## Agent kredit

| File | Asal |
|---|---|
| deskripsi.md, prompts/system.md, agent.yaml | Disalin persis dari tab Example 1. Nomor baris agent.yaml sama dengan yang dirujuk di KG (baris 32, 34, 51, dan 58–62). |
| tools.py, runtime.py | Dilengkapi dari potongan di tab Example 1, dan potongan itu ada di file tanpa diubah. Code ini tidak bisa dijalankan karena memakai library internal fiktif (kredit_lib). |
| manual.pdf | Dibuat oleh scripts/make_manual.py. Hlm. 12 dan 15 sama dengan proposal. Halaman lain hanya berisi cara memakai dashboard dan sengaja tidak menyebut topik rule di catalog, jadi evidence dari manual tetap hanya hlm. 12 dan 15. |
| logs/ | Dibuat dengan simulasi oleh scripts/make_logs.py, dengan format yang sama seperti tulisan runtime.py. S-07 sama persis dengan proposal. Raw log hanya mencatat jam, jadi tanggal setiap sesi dicatat di logs/manifest.csv. |

Angka yang dijaga supaya sama dengan proposal (dicek oleh scripts/check_agent_kredit.py):

- 30 sesi, satu per hari, 27 Oktober sampai 25 November 2026. Log dikumpulkan 26 November 2026, jadi entri tertua berumur 30 hari.
- 1.353 pengajuan: 57 ditolak dan 1.296 diteruskan ke petugas.
- 57 action reject_application, tidak satu pun punya approval. Tidak ada event stop, dan hanya lima tool di agent.yaml yang dipanggil.
- reject_application di S-07 adalah action ke-881 (A-881) kalau action diberi nomor urut mulai dari S-01.

Cara membuat ulang (butuh reportlab, pypdf, dan pyyaml):

```
python scripts/make_manual.py
python scripts/make_logs.py
python scripts/check_agent_kredit.py
```
