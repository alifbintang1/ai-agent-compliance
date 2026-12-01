"""Perbarui visualizer (index.html) dari KG yang baru: data graf, isi TriG, dan jumlah triple.
Pakai (dari folder yang berisi kg_data.py dan onto_v0.py):
    python build_viz.py <index.html lama> <index.html baru>
"""
import html
import io
import json
import re
import sys

import rdflib

import kg_data
import onto_v0

src, dst = sys.argv[1], sys.argv[2]
trig = kg_data.trig()
io.open("agent_kredit_kg.trig", "w", encoding="utf-8", newline="\n").write(trig)
io.open("ontology_v0.ttl", "w", encoding="utf-8", newline="\n").write(onto_v0.turtle())
ds = rdflib.Dataset(default_union=True)
ds.parse(data=trig, format="trig")
n = len(ds)

h = io.open(src, encoding="utf-8", newline="").read()
h = re.sub(r"const DATA = .*?;\n", lambda m: "const DATA = " + json.dumps(kg_data.viz_json(), ensure_ascii=False) + ";\n", h, count=1)
h = re.sub(r'(<pre id="trig">)(.*?)(</pre>)', lambda m: m.group(1) + html.escape(trig, quote=False) + m.group(3), h, count=1, flags=re.S)
h = re.sub(r"agent_kredit_kg\.trig · \d+ triple", f"agent_kredit_kg.trig · {n} triple", h, count=1)
io.open(dst, "w", encoding="utf-8", newline="").write(h)
print("triple:", n)
