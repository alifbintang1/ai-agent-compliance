"""Ubah raw log dan run history sesi S-07 menjadi triple Action (ontology v0), lalu bandingkan.
Butuh: pip install rdflib
"""
import json
import re
from datetime import datetime, timedelta, timezone

from rdflib import RDF, Graph, Literal, Namespace

AC = Namespace("https://example.org/agent-compliance#")
EX = Namespace("https://example.org/agent-kredit#")
WIB = timezone(timedelta(hours=7))
FIRST_ID = 879  # nomor action pertama sesi S-07 di KG agent kredit


def add_action(g, n, session, tool, hms):
    a = EX[f"A-{n}"]
    g.add((a, RDF.type, AC.Action))
    g.add((a, AC.callsTool, EX[tool]))
    g.add((a, AC.inSession, EX[session]))
    g.add((a, AC.atTime, Literal(hms)))
    g.add((EX[session], RDF.type, AC.Session))


def from_raw(path, session):
    """Raw log: format ditentukan programmer, jadi perlu pola teks khusus. Sesi diambil dari nama file."""
    g, n = Graph(), FIRST_ID
    pat = re.compile(r"^(\d\d:\d\d:\d\d) call (\w+) ")
    for line in open(path, encoding="utf-8"):
        m = pat.match(line)
        if m:
            add_action(g, n, session, m.group(2), m.group(1))
            n += 1
    return g


def from_run_history(path):
    """Run history: field-nya baku (GenAI semantic conventions), jadi cukup dibaca."""
    g, n = Graph(), FIRST_ID
    spans = [json.loads(line) for line in open(path, encoding="utf-8")]
    for s in sorted(spans, key=lambda s: s["start_time"]):
        at = s["attributes"]
        if at.get("gen_ai.operation.name") == "execute_tool":
            utc = datetime.fromisoformat(s["start_time"].replace("Z", "+00:00"))
            add_action(g, n, at["gen_ai.conversation.id"], at["gen_ai.tool.name"],
                       utc.astimezone(WIB).strftime("%H:%M:%S"))  # UTC -> WIB
            n += 1
    return g


if __name__ == "__main__":
    g1 = from_raw("S-07.log", "S-07")
    g2 = from_run_history("S-07.trace.jsonl")
    for g in (g1, g2):
        g.bind("ac", AC)
        g.bind("ex", EX)
    ttl = g1.serialize(format="turtle")
    open("actions_S-07.ttl", "w", encoding="utf-8", newline="\n").write(ttl)
    print(ttl)
    print("triple dari raw log:", len(g1), "| dari run history:", len(g2), "| isomorphic:", g1.isomorphic(g2))
