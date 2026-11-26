# AI Agent Compliance

Contoh pendukung tesis tentang compliance risk assessment untuk AI agent berbasis LLM.
Evidence diambil dari documentation, code, dan log agent, lalu disatukan dengan rule dari
beberapa framework (EU AI Act, IMDA, dan lainnya) dalam satu knowledge graph.

Semua agent dan datanya fiktif.

| Isi | Link |
|---|---|
| Visualizer KG agent kredit | https://alifbintang1.github.io/ai-agent-compliance/kg-agent-kredit/ |
| Ontology v0 (Turtle) | [kg-agent-kredit/ontology_v0.ttl](kg-agent-kredit/ontology_v0.ttl) |
| KG agent kredit (TriG, 8 named graph) | [kg-agent-kredit/agent_kredit_kg.trig](kg-agent-kredit/agent_kredit_kg.trig) |
| Competency questions (SPARQL, CQ1 sampai CQ10) | [kg-agent-kredit/cq/](kg-agent-kredit/cq/) |
| Demo log sesi S-07: raw log dan run history (OpenTelemetry) | [kg-agent-kredit/log-demo/](kg-agent-kredit/log-demo/) |
| Gambar skenario latar belakang | [gambar/skenario-latar-belakang.png](gambar/skenario-latar-belakang.png) |
| Gambar lima langkah untuk agent kredit | [gambar/proses-tengah-agent-kredit-v3.png](gambar/proses-tengah-agent-kredit-v3.png) |

Competency questions bisa dijalankan dengan rdflib:

```python
import rdflib
ds = rdflib.Dataset(default_union=True)
ds.parse("kg-agent-kredit/agent_kredit_kg.trig", format="trig")
print(list(ds.query(open("kg-agent-kredit/cq/CQ4.rq").read())))
```
