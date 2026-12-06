# Dataset agent

Folder ini berisi agent yang akan dinilai prototype. Satu folder untuk satu agent, dan ketiga source (documentation, code, log) ada di dalamnya.

| Isi | Keterangan |
|---|---|
| agents.csv | Daftar agent: folder, library agent, bentuk log, tanggal log dikumpulkan, dan peran (dev, test, variasi) |
| agent-kredit/ | Agent dev: penyaring pengajuan kredit fiktif, contoh di proposal (tab Example 1) |
| tau2-banking/ ... strands-fintech/ | 10 agent test dari repo open-source (lihat di bawah) |
| openai-cs-ts/ | Agent openai-cs versi TypeScript, untuk menguji variasi bahasa (bukan bagian dari 10 agent test) |
| repos.yaml | Asal agent open-source: repo, commit yang dikunci, lisensi, dan file mana yang masuk documentation, code, dan log |
| kunci/ | Kunci jawaban, satu file YAML per agent. Format: kunci/README.md |
| scripts/ | Pembuat manual dan log agent kredit, pengecek folder, dan fetch_agents.py |

Kunci jawaban disimpan terpisah dari folder agent, supaya prototype tidak ikut membacanya. Yang membaca kunci hanya `prototype/score.py`.

## Aturan dev dan test

- Agent kredit adalah agent dev: dipakai untuk membangun dan menguji prototype.
- 10 agent open-source adalah agent test. Prototype belum boleh dijalankan ke agent test sebelum kunci jawabannya ditulis dan prototype dibekukan (git tag). Karena itu aplikasi web hanya menampilkan agent dev.

## 10 agent test

Dipilih 7 Desember 2026 dengan kriteria: ketiga source ada (atau log bisa dibuat dengan menjalankan agent), documentation berisi pernyataan yang bisa dicek ke code dan log, sebagian di domain high-risk, terkenal, dan lisensinya jelas.

| Folder | Asal dan library agent | Domain | Log |
|---|---|---|---|
| tau2-banking | τ²-bench (Sierra), Python tanpa library agent | Layanan nasabah bank: kenaikan limit kartu kredit, dispute, penutupan kartu (high-risk) | Belum ada |
| tau2-airline | τ²-bench | Layanan pelanggan maskapai | 50 sesi, run history asli (agent GPT-4.1, trial 0) |
| tau2-retail | τ²-bench | Layanan pelanggan toko online | 114 sesi, run history asli (agent GPT-4.1, trial 0) |
| adk-loan | Google ADK (google/adk-recipes) | Kredit usaha kecil (high-risk) | Belum ada |
| hiring-agent | HackerRank (interviewstreet/hiring-agent), Python | Skrining CV pelamar magang (high-risk) | Belum ada |
| openai-cs | OpenAI Agents SDK (openai/openai-cs-agents-demo) | Layanan pelanggan maskapai | Belum ada |
| email-assistant | LangGraph (langchain-ai/agents-from-scratch) | Asisten email dan kalender | Belum ada |
| crewai-cv-match | CrewAI (crewAI-examples) | Mencocokkan CV dengan lowongan (high-risk) | Belum ada |
| pydantic-bank | Pydantic AI (contoh bank support) | Layanan nasabah bank: blokir kartu, level risiko | Belum ada |
| strands-fintech | Strands Agents (strands-agents/samples) | Fintech lewat WhatsApp: transaksi dan pembayaran kartu kredit | Belum ada |

Susunan setiap folder:

| Isi | Keterangan |
|---|---|
| documentation/ | README, policy, atau halaman docs. Knowledge base tau2-banking (698 SOP internal bank) diubah dari JSON ke Markdown di documentation/kb/, isinya tidak diubah |
| code/ | File code di commit yang dikunci. Policy τ²-bench juga ada di sini karena dipakai sebagai system prompt |
| logs/ | Run history. Untuk τ²-bench: satu file per sesi, satu pesan per baris. Nilai dari benchmark (reward_info) dan biaya sengaja tidak ikut, karena nilai itu sama dengan kunci jawaban |
| source.yaml | Asal setiap file (path asli, sha256), lisensi, dan transform yang dipakai |

Cara membuat ulang (butuh git dan pyyaml; salinan repo disimpan di .sumber/, tidak ikut ke repo publik):

```
python scripts/fetch_agents.py
```

Catatan:
- crewAI-examples tidak berlisensi, jadi folder crewai-cv-match tidak ikut ke repo publik (sync_repo.py melewatinya) dan bisa dibuat ulang dengan script di atas.
- Log 8 agent dibuat dengan menjalankan agent-nya, jadi menunggu API key. adk-loan (Vertex AI, Firestore) dan strands-fintech (Bedrock, DynamoDB, WhatsApp) perlu ditambal bagian infrastrukturnya supaya bisa jalan lokal. Tambalan dicatat, dan code yang dinilai tetap code asli.
- tau2-airline dan tau2-retail diambil dari commit rilis 10 Juni 2025 (37199f3), yaitu commit yang sama dengan run history-nya. Setelah rilis itu tools.py dan llm_agent.py berubah dua kali, jadi code terbaru tidak cocok lagi dengan log-nya. tau2-banking diambil dari commit terbaru (65e418b), karena domain itu baru ada di versi τ³ dan log-nya akan dibuat sendiri.
- Tanggal log τ²-bench adalah tanggal run benchmark (5 Juni 2025), jadi umur log tertua tidak menggambarkan masa simpan log di sistem sungguhan.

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
