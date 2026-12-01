"""Langkah 5: linking. Menyamakan nama tool di documentation dengan tool di code (owl:sameAs).

Documentation menyebut tool dengan bahasa biasa ("rekomendasi penolakan"), code memakai nama fungsi
(reject_application). Nama di documentation dicocokkan dengan nama dan deskripsi tool di code
memakai kata dasar bahasa Indonesia. Kata yang muncul di banyak tool (misalnya "pengajuan")
diberi bobot kecil. Tool dipilih kalau skornya tertinggi dan tidak seri.
"""
import re

from rdflib import OWL, URIRef

from .common import short

STOP = {"dan", "atau", "yang", "ke", "di", "dari", "untuk", "dengan", "lewat", "menjadi", "jadi", "agent",
        "the", "a", "an", "of", "to", "and"}
PREFIXES = ("meng", "meny", "mem", "men", "me", "peng", "peny", "pem", "pen", "pe", "ber", "be", "ter", "di", "ke", "se")
SUFFIXES = ("nya", "kan", "an", "i")
RESTORE = {"meny": "s", "peny": "s", "men": "t", "pen": "t", "mem": "p", "pem": "p", "meng": "k", "peng": "k"}


def forms(word):
    """Kemungkinan kata dasar (stemmer sederhana): 'penolakan' -> {..., 'tolak'}, 'diteruskan' -> {..., 'terus'}."""
    out = {word.lower()}
    for _ in range(2):
        out |= {f[:-len(s)] for f in out for s in SUFFIXES if f.endswith(s) and len(f) - len(s) >= 3}
    for f in list(out):
        for p in PREFIXES:
            if f.startswith(p) and len(f) - len(p) >= 3:
                rest = f[len(p):]
                out.add(rest)
                if p in RESTORE and rest[0] in "aiueo":
                    out.add(RESTORE[p] + rest)
    return out


def words(text):
    return [w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP]


def match(mention, tools):
    """tools: {nama: deskripsi}. Mengembalikan (tool terpilih atau None, confidence, rincian)."""
    vocab = {name: set().union(*(forms(w) for w in words(name.replace("_", " ") + " " + desc)))
             for name, desc in tools.items()}
    scores, matched = {name: 0.0 for name in tools}, {}
    content = words(mention)
    for w in content:
        hits = [name for name, v in vocab.items() if forms(w) & v]
        for name in hits:
            scores[name] += 1 / len(hits)
            matched.setdefault(name, []).append(f"{w} ~ {sorted(forms(w) & vocab[name])[0]}")
    best = max(scores.values(), default=0)
    winners = [n for n, s in scores.items() if s == best]
    if best == 0 or len(winners) > 1:
        return None, 0.0, {"skor": scores}
    tool = winners[0]
    return tool, round(best / max(len(content), 1), 2), {"skor": scores, "cocok": matched[tool]}


def link(ctx):
    g = ctx.graph("linking")
    tools = {name: info["description"] for name, info in ctx.notes.get("tools", {}).items()}
    results = []
    for iri, mention in ctx.notes.get("mentions", {}).items():
        if mention in tools:  # nama sama persis dengan tool di code
            tool, conf, detail = mention, 1.0, {}
        else:
            tool, conf, detail = match(mention, tools)
        if tool:
            g.add((URIRef(iri), OWL.sameAs, ctx.ex[tool]))
        results.append({"mention": mention, "node": short(ctx, URIRef(iri)), "tool": tool, "confidence": conf,
                        "cocok": detail.get("cocok", [])})
    ctx.notes["linking"] = results
    return g
