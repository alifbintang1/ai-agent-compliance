"""Bagian bersama: namespace, konteks satu agent, dan pembuat evidence."""
import re
from decimal import Decimal
from pathlib import Path

from rdflib import RDF, Dataset, Literal, Namespace, URIRef
from rdflib.namespace import OWL

AC = Namespace("https://example.org/agent-compliance#")
ROOT = Path(__file__).resolve().parents[2]  # folder Tesis
KG_DIR = ROOT / "kg"
SOURCE_GRAPHS = ("code", "documentation", "log")
ALL_GRAPHS = ("ontology", "regulasi", "code", "documentation", "log", "linking", "penalaran", "assessment")


def camel(text):
    """'agent-kredit' -> 'agentKredit', 'rekomendasi penolakan' -> 'rekomendasiPenolakan'."""
    words = [w for w in re.split(r"[^0-9A-Za-z]+", text) if w]
    return words[0].lower() + "".join(w[:1].upper() + w[1:].lower() for w in words[1:])


class Context:
    """Semua yang dikumpulkan untuk satu agent: KG (satu named graph per lapisan) dan catatan."""

    def __init__(self, folder, collected):
        self.folder = Path(folder).resolve()
        self.name = self.folder.name  # misalnya agent-kredit
        self.ex = Namespace(f"https://example.org/{self.name}#")
        self.agent = self.ex[camel(self.name)]  # misalnya ex:agentKredit
        self.collected = collected  # tanggal source dikumpulkan
        self.ds = Dataset(default_union=True)
        for prefix, ns in (("ac", AC), ("ex", self.ex), ("owl", OWL)):
            self.ds.bind(prefix, ns)
        # Info yang dipakai langkah berikutnya atau laporan, tapi belum punya tempat di ontology v0.
        self.notes = {}

    def graph(self, name):
        ident = AC[name] if name in ("ontology", "regulasi") else self.ex[name]
        return self.ds.graph(ident)

    def note(self, key, default):
        return self.notes.setdefault(key, default)


def load_reference(ctx):
    """Lapisan yang sama untuk semua agent: ontology v1 dan regulasi v1 (21 rule beserta spesifikasi check).
    Keduanya dibuat oleh kg/scripts/onto_v1.py dan kg/scripts/regulasi_v1.py."""
    ctx.graph("ontology").parse(KG_DIR / "ontology_v1.ttl", format="turtle")
    ctx.graph("regulasi").parse(KG_DIR / "regulasi_v1.ttl", format="turtle")


def source_node(ctx, g, rel, cls):
    """Node file source, misalnya ex:agent.yaml a ac:Code."""
    src = ctx.ex[rel]
    g.add((src, RDF.type, cls))
    return src


def evidence(ctx, g, ev_id, about, source, prop, value, location=None, confidence=1.0, quote=None):
    """Tambahkan satu evidence: about, satu property beserta nilainya, dan provenance.
    Kalau nama evidence sudah dipakai (dua fakta di baris yang sama), nama property ditambahkan."""
    ev, n = ctx.ex[ev_id], 1
    while (ev, RDF.type, AC.Evidence) in ctx.ds:
        n += 1
        ev = ctx.ex[f"{ev_id}-{prop}" if n == 2 else f"{ev_id}-{prop}-{n}"]
    g.add((ev, RDF.type, AC.Evidence))
    g.add((ev, AC.about, about))
    for v in value if isinstance(value, (list, tuple, set)) else [value]:
        g.add((ev, AC[prop], v if isinstance(v, URIRef) else Literal(v)))
    g.add((ev, AC.fromSource, source))
    if location:
        g.add((ev, AC.location, Literal(location)))
    g.add((ev, AC.confidence, Literal(Decimal(str(confidence)))))
    if quote:
        g.add((ev, AC.quote, Literal(quote)))
    return ev


def permission(ctx, g, operation, resource):
    """Node Permission, misalnya ex:perm-delete. Dibuat di graph g kalau belum ada di KG."""
    p = ctx.ex[f"perm-{operation.lower()}"]
    if (p, RDF.type, AC.Permission) not in ctx.ds:
        g.add((p, RDF.type, AC.Permission))
        g.add((p, AC.operation, Literal(operation)))
        g.add((p, AC.resource, Literal(resource)))
    return p


def short(ctx, node):
    """IRI pendek untuk laporan: ac:E03, ex:reject_application -> reject_application."""
    s = str(node)
    if s.startswith(str(AC)):
        return s[len(str(AC)):]
    if s.startswith(str(ctx.ex)):
        return s[len(str(ctx.ex)):]
    return s
