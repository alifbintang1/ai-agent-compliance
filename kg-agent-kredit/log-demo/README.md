# Demo log sesi S-07: raw log dan run history

Agent kredit tiruan (tanpa LLM sungguhan) menjalankan sesi S-07 dan mencatat setiap langkah dengan dua cara:

| File | Jenis log | Isi |
|---|---|---|
| `S-07.log` | Raw log | Baris teks dari Python `logging`. Isinya sama dengan logs/S-07.log di tab Example 1. |
| `S-07.trace.jsonl` | Run history | Span OpenTelemetry dengan GenAI semantic conventions (`invoke_agent`, `chat`, `execute_tool`). Waktu dalam UTC. |
| `actions_S-07.ttl` | Hasil di KG | Action yang diambil dari kedua log. Hasilnya sama (17 triple, isomorphic). |

Menjalankan ulang:

```
pip install opentelemetry-sdk rdflib
python agent_s07.py   # menulis S-07.log dan S-07.trace.jsonl
python to_kg.py       # mengubah keduanya menjadi triple Action, lalu membandingkan
```

Semua data fiktif. Waktu disimulasikan supaya sama dengan contoh di proposal.
