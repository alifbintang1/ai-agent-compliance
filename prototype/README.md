# Prototype

Prototype compliance risk assessment untuk AI agent: folder agent (documentation, code, log) diubah menjadi KG, lalu setiap rule di catalog di-check, dan hasilnya berupa daftar compliance risk yang diurutkan beserta evidence-nya. Langkah-langkahnya mengikuti "Urutan implementasi" di CLAUDE.md.

## Menjalankan

Butuh Python 3.10+ (`pip install -r requirements.txt`).

```
cd prototype
python assess.py ../dataset/agent-kredit --review review/agent-kredit.yaml
python compare_manual.py          # tes: KG prototype vs KG manual di proposal
python score.py agent-kredit      # penilaian: hasil prototype vs kunci jawaban
python tests/test_mutations.py    # tes mutasi: folder agent diubah, compliance risk harus ikut berubah
python tests/test_llm_http.py     # tes jalur LLM sungguhan dengan server tiruan (tanpa API key)
python tests/make_langgraph_fixture.py && python tests/test_adapters.py   # tes library agent berbeda
```

Dengan LLM untuk ketiga source (code, log, documentation) dan entity linking:

```
python assess.py ../dataset/agent-kredit --llm claude --extractor llm --review review/agent-kredit.yaml
python compare_extractors.py hasil/agent-kredit hasil/agent-kredit-llm   # parser vs LLM
python score.py agent-kredit hasil/agent-kredit-llm
python tests/test_llm_extractors.py    # tes jalur LLM dengan LLM tiruan (tanpa memanggil Claude)
```

- `--llm claude`: Claude lewat Claude Code CLI (`claude -p`), dipakai selama API key belum ada. Model dari `--model` atau `LLM_MODEL` (default `claude-opus-5-5`). CLI dijalankan dengan `--safe-mode`, tanpa tool, dari folder kosong, jadi CLAUDE.md, memory, dan MCP tidak ikut dimuat.
- `--llm openai-compatible`: API format OpenAI, dengan environment variable `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, dan (opsional, untuk menghitung biaya) `LLM_PRICE_INPUT` serta `LLM_PRICE_OUTPUT` dalam USD per 1 juta token.
- `--extractor llm`: code, log, dan entity linking dibaca LLM. Default `parser`, dan documentation selalu dibaca LLM (atau stub).
- Jawaban LLM direkam di `llm_cache/`. Run ulang dengan input yang sama memakai rekaman (hasil sama, tanpa biaya). `--cache-tag run2` membuat run baru (untuk mengulang eksperimen), `--no-cache` mematikan rekaman. `LLM_WORKERS` mengatur jumlah panggilan bersamaan (default 6).
- System prompt untuk setiap task ada di `prompts/`: `documentation.md`, `code.md`, `log.md`, `linking.md`.

Hasilnya ada di `hasil/<agent>/`:

| File | Isi |
|---|---|
| kg.trig | KG lengkap, 8 named graph (ontology, regulasi, code, documentation, log, linking, penalaran, assessment) |
| laporan.md | Daftar compliance risk yang diurutkan, evidence setiap compliance risk (file, baris atau halaman, kutipan), penalaran, entity linking, hasil SHACL, dan pemakaian LLM |
| ringkasan.json | Isi laporan dalam bentuk data, termasuk waktu per langkah, token, dan biaya |
| skor.json | Hasil score.py |

## Alur

1. **Extraction code** (`pipeline/extract_code.py`). Parser: adapter per library agent (`pipeline/adapters/`) membaca tool, approval, dan konfigurasi, dan sisanya sama untuk semua library (`pipeline/code_scan.py`). Versi LLM (`pipeline/extract_code_llm.py`): LLM membaca semua file code; program mengecek setiap kutipan ke baris yang ditunjuk.
2. **Extraction log** (`pipeline/extract_log.py`). Parser: raw log, run history OpenTelemetry, atau run history Langfuse. Versi LLM (`pipeline/extract_log_llm.py`): LLM mengubah log format apa pun menjadi event, lalu program yang menghitung.
3. **Extraction documentation** (`pipeline/extract_doc.py`). Dibaca dengan LLM (atau stub). Property yang boleh dipakai diambil dari ontology.
4. **SHACL** (`pipeline/validate.py`). Evidence yang melanggar shape dibuang sebelum check.
5. **Entity linking** (`pipeline/link.py`). Parser: stemmer bahasa Indonesia sederhana. Versi LLM: membandingkan arti, untuk bahasa apa pun.
6. **Penalaran** (`pipeline/reason.py`). Risk class, lalu rule yang berlaku beserta targetnya.
7. **Check** (`pipeline/check.py`). Spesifikasi setiap rule dibaca dari graph regulasi.
8. **Human review** (`pipeline/review.py`), lalu laporan (`pipeline/report.py`).

Ontology, graph regulasi, dan SHACL shapes dibuat di `kg/scripts/`:
- `onto_v1.py` → `kg/ontology_v1.ttl` dan `kg/shapes_v1.ttl`;
- `regulasi_v1.py` → `kg/regulasi_v1.ttl`, dari `kg/check_spec.yaml`;
- `check_tab.py` → isi tab "Check" di Google Sheet catalog.

## Isi folder

| File | Isi |
|---|---|
| pipeline/adapters/yaml_python.py | Adapter code: agent.yaml + fungsi Python (agent kredit) |
| pipeline/adapters/langchain_agent.py | Adapter code: LangChain v1 / LangGraph (decorator @tool, HumanInTheLoopMiddleware, interrupt) |
| pipeline/code_scan.py | Pemindaian code untuk semua library: operasi database per tool, logging, control di system prompt, alert, guardrail, test, jalur penjelasan, emotion recognition, GRANT SQL, retention |
| pipeline/llm.py | Pemanggil LLM untuk semua task: Claude lewat CLI atau API format OpenAI, rekaman jawaban, dan pencatatan waktu, token, dan biaya per task |
| pipeline/extract_code_llm.py | Extraction code versi LLM: daftar tool, klaim per property, dan property yang tidak ditemukan; kutipan dicek ke baris yang ditunjuk |
| pipeline/extract_log_llm.py | Extraction log versi LLM: log dikirim per bagian (paling banyak 250 baris), event dicek ke barisnya, lalu dihitung program |
| prompts/ | System prompt untuk documentation, code, log, dan entity linking (bahasa Inggris, supaya sama untuk Claude dan model lain) |
| llm_cache/ | Rekaman jawaban LLM (satu file JSON per permintaan) |
| compare_extractors.py | Membandingkan dua hasil run (misalnya parser vs LLM): evidence per source, action per tool, dan compliance risk |
| pipeline/rules.py | Pembaca spesifikasi check dari graph regulasi, dan sheet Pola |
| pipeline/check.py | Sembilan jenis check: pattern, threshold, difference, toolset, checklist, presence, consistency, control, approval_quality |
| compare_manual.py | Tes: semua fakta KG manual (kg/agent_kredit_kg.trig) harus ada di KG prototype; CQ1–CQ10 dijalankan di keduanya |
| score.py | Versi awal script penilaian: precision, recall, dan F1 per source dan untuk compliance risk |
| fixtures/ | Klaim documentation pengganti LLM (stub), ditulis tangan dari isi documentation |
| tests/ | Tes mutasi, tes LLM dengan server tiruan, tes extractor LLM dengan LLM tiruan, dan fixture agent kredit versi LangChain + Langfuse |

## Hasil untuk agent kredit (2 Desember 2026)

- 21 rule di-check. 16 menghasilkan compliance risk: 1 Critical, 6 High, 6 Medium, dan 3 tanpa risk level (human review). E01 dan E02 lolos. E04, E12, dan I06 tidak berlaku.
- `score.py`: precision, recall, dan F1 1,00 untuk evidence (28 code, 13 documentation, 9 log) dan untuk 16 compliance risk. Angka ini belum membuktikan apa-apa, karena kunci jawaban dan check dibuat orang yang sama, dan documentation masih dibaca stub.
- `compare_manual.py`: semua fakta KG manual di proposal tetap ditemukan, dan jawaban CQ1–CQ10 sama atau lebih lengkap.
- `tests/test_mutations.py`: 10 dari 10 lulus. Mutasi yang diuji:
  - approval dinyalakan;
  - approval oleh akun sistem (E04);
  - tool emotion recognition (E02);
  - tool yang tidak didokumentasikan (E09);
  - error tanpa eskalasi (E13);
  - grants dikurangi (I01);
  - agent melayani publik (E12, I06);
  - purpose hilang (E01);
  - evidence dengan confidence 1,5 dibuang SHACL.
- `tests/test_llm_http.py`: jalur LLM sungguhan memberi hasil yang sama dengan stub. Isi tes lainnya:
  - fallback structured output jalan;
  - klaim dengan kutipan palsu ditolak validator;
  - token dan biaya tercatat.
- `tests/test_adapters.py`: agent kredit versi LangChain + Langfuse menghasilkan 16 compliance risk yang sama dengan versi agent.yaml + raw log.

## Hasil dengan LLM untuk semua source (7 Desember 2026)

`python assess.py ../dataset/agent-kredit --llm claude --extractor llm --review review/agent-kredit.yaml`, model claude-opus-5-5 lewat Claude CLI. Waktu 4,8 menit, 48 panggilan, biaya sekitar 5,9 USD (log 5,0; documentation 0,68; code 0,15; linking 0,05).

- Log: sama persis dengan parser. 5.559 baris raw log menjadi 4.116 action tanpa event yang ditolak, dan semua evidence log sama.
- Code: 32 dari 33 evidence parser ditemukan. Beda: baris owner tidak dianggap identitas agent, tiga langkah kerja di system prompt ikut dihitung sebagai control, dan score_credit dinilai affectsPerson = true. Tiga klaim barisnya meleset 1–3 baris dan dipindah program ke baris yang benar.
- Documentation: 33 evidence (stub 13). Dari "lalu menolak pengajuan" (deskripsi.md) Claude menyimpulkan requiresApproval = false (confidence 0,6), sehingga E03 reject_application menjadi No-No-No (High), bukan Yes-No-No (Critical).
- Entity linking: tiga frasa tugas agent ("memproses pengajuan" dan sejenisnya) tidak cocok dengan tool mana pun, lalu ikut menjadi target check. Total 26 compliance risk (parser 16).
- Perbaikan yang diusulkan: system prompt documentation diperketat, frasa yang tidak cocok dengan tool tidak dijadikan target, dan evidence yang bertentangan dalam satu source diselesaikan dengan confidence tertinggi.

## Batasan saat ini

- LLM belum dipilih, jadi documentation masih dibaca stub. `OpenAICompatibleLLM` baru dites dengan server tiruan.
- Beberapa evidence belum bisa diekstrak karena agent kredit tidak punya datanya: isi pesan keputusan (E10), pesan pertama sesi (E12), prompt injection di log (E14), dan versi agent di log (I05). Rule-rule ini akan diuji dengan agent baru di dataset.
- Pemindaian alert, guardrail, test, dan jalur penjelasan memakai pola kata. Kalau tidak ditemukan, hasilnya false dengan confidence 0,7, dan rule semi-otomatis tetap masuk human review.
- Adapter LangChain menebak "memutus nasib orang" dari nama tool, dan side effect dari isi fungsi tool (confidence 0,7 dan 0,8), karena LangChain tidak punya field untuk itu.
- Langfuse tidak punya field baku untuk approval. Prototype membaca observation EVENT bernama `human_approval` (konvensi dataset ini).
- Check E07 menganggap agent sudah berjalan lebih dari 6 bulan, karena lama agent berjalan belum ada di source.
- Agent kredit adalah agent dev (dipakai untuk membangun prototype). Di eksperimen, hasilnya dilaporkan terpisah dari agent test.
