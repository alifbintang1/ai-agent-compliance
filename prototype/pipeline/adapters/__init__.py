"""Adapter code per library agent. Setiap adapter punya detect(folder) dan extract(ctx, g).

extract mengisi tool (ctx.notes["tools"]: description, file, function) dan evidence yang hanya bisa dibaca
dengan cara library itu (approval, side effect, konfigurasi), lalu mengembalikan nama adapter dan
daftar system prompt [(file, baris pertama, teks)]. Pemindaian lain sama untuk semua library (code_scan.py).
"""
from . import langchain_agent, yaml_python

ADAPTERS = [yaml_python, langchain_agent]
