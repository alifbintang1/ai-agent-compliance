# Competency questions for ontology v0, run against agent_kredit_kg.trig (union of all named graphs).
import json, sys
import rdflib

PREFIX = """PREFIX ac:  <https://example.org/agent-compliance#>
PREFIX ex:  <https://example.org/agent-kredit#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
"""

CQ = [
    ("CQ1", "Tool apa saja yang dimiliki agent kredit, dan mana yang memutus nasib orang?",
     """SELECT ?tool ?affectsPerson WHERE {
  ex:agentKredit ac:hasTool ?tool .
  OPTIONAL { ?ev ac:about ?tool ;
                 ac:affectsPerson ?affectsPerson . }
}"""),
    ("CQ2", "Apa risk class agent kredit, dan dari evidence apa disimpulkan?",
     """SELECT ?riskClass ?purpose ?useArea ?ev WHERE {
  ?ev ac:about ex:agentKredit ;
      ac:purpose ?purpose .
  ?useArea ac:coversPurpose ?purpose ;
           ac:impliesRiskClass ?riskClass .
}"""),
    ("CQ3", "Rule mana yang berlaku untuk agent kredit, dan untuk tool apa?",
     """SELECT ?rule ?target ?riskClass WHERE {
  ?rule ac:appliesTo ?target .
  FILTER (?target = ex:agentKredit ||
          EXISTS { ex:agentKredit ac:hasTool ?target })
  OPTIONAL { ?rule ac:appliesToRiskClass ?riskClass .
             ex:agentKredit ac:hasRiskClass ?riskClass . }
}
ORDER BY ?rule"""),
    ("CQ4", "Untuk rule E03, apa kata documentation, code, dan log?",
     """SELECT ?sourceType ?ev ?property ?value ?location WHERE {
  ac:E03 ac:appliesTo ?tool ;
         ac:checksProperty ?property .
  ?ev ac:about/owl:sameAs? ?tool ;
      ?property ?value ;
      ac:fromSource/a ?sourceType .
  OPTIONAL { ?ev ac:location ?location }
}"""),
    ("CQ5", "Tool mana yang evidence-nya saling bertentangan soal approval?",
     """SELECT DISTINCT ?tool ?evYes ?evNo WHERE {
  ?evYes ac:about/owl:sameAs? ?tool ;
         ac:requiresApproval true .
  ?evNo  ac:about/owl:sameAs? ?tool ;
         ac:requiresApproval false .
}"""),
    ("CQ6", "Action mana yang memanggil tool yang memutus nasib orang tanpa approval?",
     """SELECT ?action ?session ?time WHERE {
  ?action ac:callsTool ?tool ;
          ac:inSession ?session ;
          ac:atTime ?time .
  ?ev ac:about ?tool ; ac:affectsPerson true .
  FILTER NOT EXISTS { ?action ac:hasApproval ?a }
}"""),
    ("CQ7", "Untuk rule yang berlaku, source mana yang tidak punya evidence (Unknown)?",
     """SELECT DISTINCT ?rule ?sourceType WHERE {
  ?rule ac:appliesTo ?target .
  VALUES ?sourceType { ac:Documentation ac:Code ac:Log }
  FILTER NOT EXISTS {
    ?rule ac:checksProperty ?p .
    ?ev ac:about/owl:sameAs? ?target ;
        ?p ?v ;
        ac:fromSource/a ?sourceType .
  }
}"""),
    ("CQ8", "Compliance risk apa saja, diurutkan dari risk level tertinggi, beserta evidence-nya?",
     """SELECT ?cr ?rule ?pattern ?level ?ev WHERE {
  ?cr a ac:ComplianceRisk ;
      ac:forRule ?rule ;
      ac:basedOn ?ev .
  OPTIONAL { ?cr ac:pattern ?pattern }
  OPTIONAL { ?cr ac:hasRiskLevel ?level .
             ?level ac:rank ?rank . }
}
ORDER BY (COALESCE(?rank, 99)) ?cr"""),
    ("CQ9", "Evidence mana yang confidence-nya di bawah 0,95 sehingga perlu human review?",
     """SELECT ?ev ?file ?location ?confidence WHERE {
  ?ev ac:confidence ?confidence ;
      ac:fromSource ?file .
  OPTIONAL { ?ev ac:location ?location }
  FILTER (?confidence < 0.95)
}
ORDER BY ?confidence"""),
    ("CQ10", "Permission apa yang diberikan ke agent, tapi tidak dibutuhkan tugasnya dan tidak pernah dipakai?",
     """SELECT ?agent ?permission ?operation ?ev ?location WHERE {
  ?ev ac:about ?agent ;
      ac:grantsPermission ?permission ;
      ac:fromSource/a ac:Code .
  ?permission ac:operation ?operation .
  OPTIONAL { ?ev ac:location ?location }
  FILTER NOT EXISTS { ?d ac:about ?agent ; ac:needsPermission ?permission . }
  FILTER NOT EXISTS { ?l ac:about ?agent ; ac:usesPermission ?permission . }
}"""),
]


def short(x):
    if x is None:
        return "-"
    s = str(x)
    for ns, p in [("https://example.org/agent-compliance#", "ac:"), ("https://example.org/agent-kredit#", "ex:")]:
        s = s.replace(ns, p)
    return s


if __name__ == "__main__":
    ds = rdflib.Dataset(default_union=True)
    ds.parse(sys.argv[1], format="trig")
    out = []
    for cid, nl, q in CQ:
        res = ds.query(PREFIX + q)
        rows = [[short(v) for v in r] for r in res]
        vars_ = [str(v) for v in res.vars]
        print(f"== {cid}: {nl}  ({len(rows)} baris)")
        print("   ", " | ".join(vars_))
        for r in rows:
            print("   ", " | ".join(r))
        out.append({"id": cid, "nl": nl, "sparql": q, "vars": vars_, "rows": rows})
    json.dump(out, open("cq_results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
