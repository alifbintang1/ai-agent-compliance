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

Untuk LLM sungguhan: `python assess.py ../dataset/agent-kredit --llm openai-compatible`, dengan environment variable `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, dan (opsional, untuk menghitung biaya) `LLM_PRICE_INPUT` serta `LLM_PRICE_OUTPUT` dalam USD per 1 juta token.

Hasilnya ada di `hasil/<agent>/`:

| File | Isi |
|---|---|
| kg.trig | KG lengkap, 8 named graph (ontology, regulasi, code, documentation, log, linking, penalaran, assessment) |
| laporan.md | Daftar compliance risk yang diurutkan, evidence setiap compliance risk (file, baris atau halaman, kutipan), penalaran, entity linking, hasil SHACL, dan pemakaian LLM |
| ringkasan.json | Isi laporan dalam bentuk data, termasuk waktu per langkah, token, dan biaya |
| skor.json | Hasil score.py |

## Alur

1. **Extraction code** (`pipeline/extract_code.py`). Adapter per library agent (`pipeline/adapters/`) membaca tool, approval, dan konfigurasi. Sisanya sama untuk semua library (`pipeline/code_scan.py`).
2. **Extraction log** (`pipeline/extract_log.py`). Membaca raw log, run history OpenTelemetry, atau run history Langfuse.
3. **Extraction documentation** (`pipeline/extract_doc.py`). Dibaca dengan LLM (atau stub). Property yang boleh dipakai diambil dari ontology.
4. **SHACL** (`pipeline/validate.py`). Evidence yang melanggar shape dibuang sebelum check.
5. **Entity linking** (`pipeline/link.py`).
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
| pipeline/rules.py | Pembaca spesifikasi check dari graph regulasi, dan sheet Pola |
| pipeline/check.py | Sembilan jenis check: pattern, threshold, difference, toolset, checklist, presence, consistency, control, approval_quality |
| compare_manual.py | Tes: semua fakta KG manual (kg/agent_kredit_kg.trig) harus ada di KG prototype; CQ1–CQ10 dijalankan di keduanya |
| score.py | Versi awal script penilaian: precision, recall, dan F1 per source dan untuk compliance risk |
| fixtures/ | Klaim documentation pengganti LLM (stub), ditulis tangan dari isi documentation |
| tests/ | Tes mutasi, tes LLM dengan server tiruan, dan fixture agent kredit versi LangChain + Langfuse |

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

## Batasan saat ini

- LLM belum dipilih, jadi documentation masih dibaca stub. `OpenAICompatibleLLM` baru dites dengan server tiruan.
- Beberapa evidence belum bisa diekstrak karena agent kredit tidak punya datanya: isi pesan keputusan (E10), pesan pertama sesi (E12), prompt injection di log (E14), dan versi agent di log (I05). Rule-rule ini akan diuji dengan agent baru di dataset.
- Pemindaian alert, guardrail, test, dan jalur penjelasan memakai pola kata. Kalau tidak ditemukan, hasilnya false dengan confidence 0,7, dan rule semi-otomatis tetap masuk human review.
- Adapter LangChain menebak "memutus nasib orang" dari nama tool, dan side effect dari isi fungsi tool (confidence 0,7 dan 0,8), karena LangChain tidak punya field untuk itu.
- Langfuse tidak punya field baku untuk approval. Prototype membaca observation EVENT bernama `human_approval` (konvensi dataset ini).
- Check E07 menganggap agent sudah berjalan lebih dari 6 bulan, karena lama agent berjalan belum ada di source.
- Agent kredit adalah agent dev (dipakai untuk membangun prototype). Di eksperimen, hasilnya dilaporkan terpisah dari agent test.
