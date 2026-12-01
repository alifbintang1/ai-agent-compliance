"""Langkah 7b (opsional): human review. Keputusan reviewer dari file YAML disimpan ke KG.

Status review ditulis ke compliance risk. Kalau reviewer menemukan fakta baru (misalnya tombol Stop
memang ada), fakta itu disimpan sebagai evidence dengan fromReview, lalu ikut menjadi dasar
compliance risk. Pada run berikutnya, evidence ini bisa dipakai lagi (knowledge flywheel).
"""
from decimal import Decimal

import yaml
from rdflib import RDF, Literal

from .common import AC


def apply(ctx, path):
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    g = ctx.graph("assessment")
    records = {(r["rule"], r["target"]): r for r in ctx.notes.get("assessment", [])}
    n_review = n_ev = 0
    applied = []
    for d in data.get("keputusan", []):
        target = d.get("target", "agent")
        rec = records.get((d["rule"], target))
        if rec is None:
            applied.append({**d, "hasil": "compliance risk ini tidak ada di hasil prototype"})
            continue
        cr = ctx.ex[rec["id"]]
        g.set((cr, AC.reviewStatus, Literal(d["status"])))
        rec["review"] = d["status"]
        if d.get("evidence"):
            n_review += 1
            review = ctx.ex[f"review-{n_review}"]
            g.add((review, RDF.type, AC.HumanReview))
            about = ctx.agent if target == "agent" else ctx.ex[target]
            for prop, value in d["evidence"].items():
                n_ev += 1
                ev = ctx.ex[f"ev-rev-{n_ev}"]
                for t in ((ev, RDF.type, AC.Evidence), (ev, AC.about, about), (ev, AC[prop], Literal(value)),
                          (ev, AC.fromReview, review), (ev, AC.confidence, Literal(Decimal("1.0"))),
                          (cr, AC.basedOn, ev)):
                    g.add(t)
                rec["evidence"].append(f"ev-rev-{n_ev}")
        applied.append({**d, "hasil": "diterapkan"})
    ctx.notes["review"] = {"file": path.name, "reviewer": data.get("reviewer"), "keputusan": applied}
    return g
