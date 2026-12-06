# AI Agent Compliance

Prototype dan contoh pendukung tesis tentang compliance risk assessment untuk AI agent berbasis LLM.
Evidence diambil dari documentation, code, dan log agent, lalu disatukan dengan rule dari beberapa
framework (EU AI Act dan IMDA Model AI Governance Framework for Agentic AI) dalam satu knowledge graph.
Hasilnya daftar compliance risk yang diurutkan, masing-masing dengan evidence yang bisa ditelusuri
sampai ke baris code, halaman documentation, atau action di log.

Agent kredit (agent dev) dan datanya fiktif. Agent test di [dataset/](dataset/) diambil dari repo open-source,
masing-masing di satu commit yang dikunci dan dengan lisensi aslinya (file LICENSE di setiap folder agent).

## Aplikasi web

Aplikasi Streamlit untuk menjalankan assessment dan menelusuri hasilnya: [prototype/app.py](prototype/app.py).

```
pip install -r prototype/requirements.txt
streamlit run prototype/app.py
```

## Isi repo

| Folder | Isi |
|---|---|
| [prototype/](prototype/) | Pipeline: extraction (code, log, documentation), SHACL, entity linking, penalaran, check 21 rule, dan laporan. Juga tes dan aplikasi web. Lihat [prototype/README.md](prototype/README.md). |
| [dataset/](dataset/) | Agent yang dinilai: agent kredit (dev), 10 agent test dari repo open-source (τ²-bench banking, airline, retail; Google ADK loan agent; HackerRank hiring-agent; OpenAI CS agents demo; LangChain email assistant; CrewAI CV matching; Pydantic AI bank support; Strands fintech), dan kunci jawaban. Asal setiap agent ada di [dataset/repos.yaml](dataset/repos.yaml). Lihat [dataset/README.md](dataset/README.md). |
| [kg/](kg/) | Ontology v1, SHACL shapes, graph regulasi (21 rule beserta spesifikasi check), dan script pembuatnya. |
| [kg-agent-kredit/](kg-agent-kredit/) | Visualizer dan KG manual agent kredit dari proposal (ontology v0, CQ1 sampai CQ10, demo log S-07). |
| [gambar/](gambar/) | Gambar di proposal. |

| Isi | Link |
|---|---|
| Visualizer KG agent kredit | https://alifbintang1.github.io/ai-agent-compliance/kg-agent-kredit/ |
| Spesifikasi check 21 rule | [kg/check_spec.yaml](kg/check_spec.yaml) |
| Ontology v1 (Turtle) | [kg/ontology_v1.ttl](kg/ontology_v1.ttl) |
| SHACL shapes | [kg/shapes_v1.ttl](kg/shapes_v1.ttl) |
| Ontology v0 dan KG manual agent kredit | [kg-agent-kredit/](kg-agent-kredit/) |

## Menjalankan prototype dari command line

```
cd prototype
python assess.py ../dataset/agent-kredit --review review/agent-kredit.yaml
python score.py agent-kredit
python tests/test_mutations.py
```

Dengan LLM untuk ketiga source (system prompt di [prototype/prompts/](prototype/prompts/)):

```
python assess.py ../dataset/agent-kredit --llm claude --extractor llm --review review/agent-kredit.yaml
```

Folder agent test bisa dibuat ulang dari repo asalnya: `python dataset/scripts/fetch_agents.py`. Folder
crewai-cv-match tidak ada di repo ini karena repo asalnya tidak berlisensi; script yang sama membuatnya.

Competency questions untuk KG manual bisa dijalankan dengan rdflib:

```python
import rdflib
ds = rdflib.Dataset(default_union=True)
ds.parse("kg-agent-kredit/agent_kredit_kg.trig", format="trig")
print(list(ds.query(open("kg-agent-kredit/cq/CQ4.rq").read())))
```
