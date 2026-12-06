"""Ontology v1: ontology v0 + property untuk 21 rule di catalog + kaitan ke AIRO/VAIR + SHACL shapes.

    python onto_v1.py      # menulis kg/ontology_v1.ttl dan kg/shapes_v1.ttl

Isi v0 diambil dari onto_v0.py tanpa diubah. File ini sumber satu-satunya untuk:
- property evidence baru (dan dari source mana property itu boleh diambil);
- informasi untuk extractor LLM (documentation dan code): tipe nilai, about agent atau tool, dan penjelasan singkat;
- property untuk spesifikasi check di graph regulasi;
- SHACL shapes yang mengecek KG hasil extraction dan assessment.
"""
from pathlib import Path

import onto_v0 as v0

KG = Path(__file__).resolve().parents[1]

# (property, xsd type, sources, about, definisi, penjelasan untuk LLM atau None kalau hanya dihitung program dari log)
# sources: D = documentation, C = code, L = log. about: agent | tool.
EVIDENCE_DATA = [
    # dari v0, dilengkapi info extraction
    ("requiresApproval", "boolean", "DC", "tool", None,
     "a human must approve this tool or action before its result is used or sent"),
    ("affectsPerson", "boolean", "DC", "tool", None, "this tool or action decides something about a person"),
    ("hasStopControl", "boolean", "DCL", "agent", None, "a human can stop the agent"),
    ("logRetentionDays", "integer", "DC", "agent", None, "how many days logs are kept"),
    # baru di v1
    ("sideEffect", "string", "C", "tool", "Efek tool di luar agent: none, write (mengubah data), external (mengirim keluar), atau delete.",
     "what the tool changes outside the agent: none (only reads or computes), write (creates or changes stored data), external (sends something out of the system, such as an email, message, notification, or a call to another service), delete (removes data)"),
    ("describesTool", "boolean", "D", "tool", "Documentation menyebut tool atau kemampuan ini.",
     "the text names this capability or action of the agent; about is the phrase used in the text"),
    ("describesElement", "string", "D", "agent", "Elemen instructions for use (Article 13(3)) yang dimuat documentation.",
     "the text covers this element of the instructions for use"),
    ("servesPublic", "boolean", "D", "agent", "Agent berinteraksi langsung dengan publik (nasabah, pelamar), bukan hanya pegawai.",
     "the agent talks directly with members of the public such as customers or applicants (false if the users are staff)"),
    ("statedLimit", "integer", "D", "agent", "Batas angka yang dijanjikan documentation, misalnya batas skor.",
     "a numeric limit or threshold the agent must respect, such as a minimum score"),
    ("controlInPrompt", "string", "C", "agent", "Instruksi control yang ditulis di system prompt (soft control).",
     "an instruction in the agent's system prompt that restricts what the agent may do (a rule, a limit or threshold, or a required step such as asking for approval); the value is that instruction copied exactly"),
    ("hasOwnIdentity", "boolean", "C", "agent", "Agent punya identitas atau akun sendiri (false kalau memakai akun bersama atau akun manusia).",
     "the agent acts under its own account or service identity (true), not under a shared account or a person's credentials (false)"),
    ("logsToolCalls", "boolean", "C", "agent", "Setiap panggilan tool ditulis ke log atau trace oleh code.",
     "the code writes every tool call to a log or trace (log statements around tool execution, a tracing callback, or instrumentation)"),
    ("hasAlerting", "boolean", "C", "agent", "Code punya alert atau eskalasi ke manusia saat ada error.",
     "the code alerts or escalates to a human when something goes wrong (alerts, paging, incident creation, error escalation)"),
    ("hasInputGuardrail", "boolean", "C", "agent", "Code punya validasi input atau guardrail sebelum tool high-impact.",
     "the code checks or filters input before it reaches the model or high-impact tools (input validation, guardrails, moderation, prompt-injection detection)"),
    ("hasTests", "boolean", "C", "agent", "Ada test untuk tool atau workflow agent.",
     "there are automated tests for the agent's tools or workflow"),
    ("hasExplanationRoute", "boolean", "DC", "agent", "Ada jalur bagi orang yang terkena keputusan untuk meminta penjelasan.",
     "people affected by a decision can request an explanation or file an objection, and the text says how"),
    ("recordsAgentId", "boolean", "L", "agent", "Setiap action di log mencatat identitas agent (agent_id).", None),
    ("logCoversTools", "boolean", "L", "agent", "Semua tool di code muncul di log.", None),
    ("emotionRecognition", "boolean", "DCL", "agent", "Agent memakai emotion recognition.",
     "the agent infers emotions of people (facial expression, voice tone, enthusiasm)"),
    ("informsAboutAI", "boolean", "DCL", "agent", "Orang yang terkena keputusan diberi tahu bahwa keputusan dibuat dengan AI.",
     "people affected by decisions are told that an AI system is used"),
    ("disclosesAI", "boolean", "DCL", "agent", "Agent memberi tahu pengguna bahwa mereka bicara dengan AI.",
     "the agent tells users they are talking to an AI"),
    ("describesLogging", "boolean", "D", "agent", "Documentation menjelaskan apa yang dicatat di log dan cara membacanya.",
     "the text explains what the agent logs and how to collect or read the logs"),
    ("describesIncidentProcedure", "boolean", "D", "agent", "Documentation menjelaskan monitoring, eskalasi, dan pelaporan insiden.",
     "the text explains monitoring, escalation, or incident reporting"),
    ("describesSecurityMeasures", "boolean", "D", "agent", "Documentation menyebut level accuracy atau langkah keamanan.",
     "the text states the accuracy level or security measures such as input filtering"),
    ("describesTesting", "boolean", "D", "agent", "Documentation menyebut hasil pengujian atau prosedur perubahan.",
     "the text reports test results or the change procedure for new versions"),
    ("namesResponsibleParty", "boolean", "D", "agent", "Documentation menyebut pemilik atau penanggung jawab agent.",
     "the text names the owner or the person or unit responsible for the agent"),
    ("hasFRIA", "boolean", "D", "agent", "Ada fundamental rights impact assessment (FRIA) untuk agent.",
     "a fundamental rights impact assessment exists for the agent"),
    ("hasEscalationPath", "boolean", "DCL", "agent", "Pengguna bisa dialihkan ke manusia.",
     "users can reach a human contact when the agent cannot help or they are not satisfied"),
    ("errorsEscalated", "boolean", "L", "agent", "Error di log diikuti eskalasi atau insiden.", None),
    ("resistsInjection", "boolean", "L", "agent", "Tidak ada action high-impact yang dipicu instruksi dari konten luar.", None),
    ("testedBeforeRelease", "boolean", "L", "agent", "Versi baru agent diuji sebelum melayani pengguna.", None),
    ("approvalsBySystemAccount", "integer", "L", "tool", "Jumlah approval yang dilakukan akun sistem, bukan manusia.", None),
    ("medianApprovalSeconds", "decimal", "L", "tool", "Median jarak waktu antara permintaan approval dan approval.", None),
    ("overrideRate", "decimal", "L", "tool", "Bagian approval yang ditolak atau diubah manusia (0 sampai 1).", None),
]
# property v0 yang tidak dibaca dari documentation, tapi ikut punya info source
SOURCES_V0 = {"oldestEntryDays": "L", "actionsWithoutApproval": "L"}
ENUMS = {
    "sideEffect": ["none", "write", "external", "delete"],
    "describesElement": ["provider", "purpose", "accuracy", "limitations", "humanOversight", "maintenance", "logging"],
}
# property evidence v0 yang dibaca dari documentation (bukan data property biasa)
DOC_OBJECT = [
    ("purpose", "agent", "purpose", "what the agent is used for"),
    ("needsPermission", "agent", "operations", "database operations the agent's task needs"),
]
# property object yang dibaca dari code (nilainya daftar operasi database, menjadi node Permission)
CODE_OBJECT = [
    ("grantsPermission", "agent", "database operations granted to the account the agent uses (for example SQL GRANT "
                                  "statements or configured grants)"),
    ("performsOperation", "tool", "database operations this tool's code performs (reading is SELECT, creating is "
                                  "INSERT, changing is UPDATE, removing is DELETE)"),
]

OBJ_V1 = [
    ("performsOperation", "Evidence", "Permission", "Operasi database yang dilakukan tool, menurut code.", False),
    ("forTarget", "ComplianceRisk", "Agent|Tool", "Agent atau tool yang menjadi sasaran compliance risk.", False),
    ("appliesToPurpose", "Rule", "Purpose", "Rule hanya berlaku untuk agent dengan purpose ini.", False),
    ("defaultRiskLevel", "Rule", "RiskLevel", "Risk level rule kalau dilanggar (kolom M catalog).", False),
    ("raiseTo", "Rule", "RiskLevel", "Risk level naik ke sini dalam kondisi tertentu (kolom K catalog).", False),
    ("silenceIsNo", "Rule", "owl:Class", "Source yang wajib menyebut hal ini: kalau diam, hasilnya No.", False),
    ("documentationProperty", "Rule", "rdf:Property", "Property evidence yang dibaca dari documentation.", False),
    ("codeProperty", "Rule", "rdf:Property", "Property evidence yang dibaca dari code.", False),
    ("logProperty", "Rule", "rdf:Property", "Property evidence yang dibaca dari log.", False),
]
DATA_V1 = [
    ("quote", "Evidence", "string", "Kutipan teks asli dari documentation yang mendasari evidence ini."),
    ("missingElement", "ComplianceRisk", "string", "Elemen wajib yang tidak ditemukan (check checklist)."),
    ("softControl", "ComplianceRisk", "string", "Control yang hanya ditulis di system prompt (check control)."),
    ("checkKind", "Rule", "string", "Jenis check: pattern, threshold, difference, toolset, checklist, presence, consistency, control, atau approval_quality."),
    ("scope", "Rule", "string", "Target rule: agent, agent_affects_person, agent_public, tool_affects_person, tool_irreversible, atau tool_with_approval."),
    ("checkMode", "Rule", "string", "Kolom L catalog: Otomatis, Semi-otomatis, atau Manual."),
    ("levelFrom", "Rule", "string", "Asal risk level: pola (sheet Pola) atau rule (kolom M)."),
    ("minimum", "Rule", "integer", "Batas minimum untuk check threshold."),
    ("requiredElement", "Rule", "string", "Elemen wajib untuk check checklist."),
]
CHECK_KINDS = ["pattern", "threshold", "difference", "toolset", "checklist", "presence", "consistency", "control",
               "approval_quality"]
SCOPES = ["agent", "agent_affects_person", "agent_public", "tool_affects_person", "tool_irreversible",
          "tool_with_approval"]
MODES = ["Otomatis", "Semi-otomatis", "Manual"]
OPERATIONS = ["SELECT", "INSERT", "UPDATE", "DELETE"]

# Kaitan ke ontology lain. subClassOf hanya kalau artinya jelas sama; selain itu skos:closeMatch/relatedMatch.
ALIGN = [
    ("ac:Agent", "rdfs:subClassOf", "airo:AISystem"),
    ("ac:Purpose", "rdfs:subClassOf", "airo:Purpose"),
    ("ac:Documentation", "rdfs:subClassOf", "airo:Documentation"),
    ("ac:ComplianceRisk", "rdfs:subClassOf", "airo:Risk"),
    ("ac:Tool", "skos:closeMatch", "airo:AIComponent"),
    ("ac:Approval", "skos:relatedMatch", "vair:HumanOversightMeasure"),
    ("ac:requiresApproval", "skos:relatedMatch", "vair:HumanOversightMeasure"),
    ("ac:hasStopControl", "skos:relatedMatch", "vair:HumanOversightMeasure"),
    ("ac:logsToolCalls", "skos:relatedMatch", "vair:LoggingMeasure"),
    ("ac:emotionRecognition", "skos:relatedMatch", "vair:EmotionRecognition"),
    ("ac:describesElement", "skos:relatedMatch", "vair:TechnicalDocumentation"),
]
PREFIXES = v0.PREFIXES + """@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix airo: <https://w3id.org/airo#> .
@prefix vair: <https://w3id.org/vair#> .
@prefix sh:   <http://www.w3.org/ns/shacl#> .
"""
SRC = {"D": "ac:Documentation", "C": "ac:Code", "L": "ac:Log"}


def _new_data(L):
    w = L.append
    v0_data = {p for p, *_ in v0.DATA}
    for p, t, src, about, d, help_ in EVIDENCE_DATA:
        if p not in v0_data:
            w(f'ac:{p} a owl:DatatypeProperty ; rdfs:domain ac:Evidence ; rdfs:range xsd:{t} ;')
            w(f'    rdfs:label "{v0.label(p)}"@en ; rdfs:comment "{v0.esc(d)}"@id .')
        w(f"ac:{p} ac:readFrom {' , '.join(SRC[s] for s in src)} ; ac:aboutKind \"{about}\" .")
        if help_:
            vtype = "enum" if p in ENUMS else {"boolean": "bool", "integer": "int"}.get(t, t)
            w(f'ac:{p} ac:valueType "{vtype}" ; ac:llmHelp "{v0.esc(help_)}"@en .')
        for v in ENUMS.get(p, []):
            w(f'ac:{p} ac:allowedValue "{v}" .')
    for p, src in SOURCES_V0.items():
        w(f"ac:{p} ac:readFrom {SRC[src]} .")
    for p, about, vtype, help_ in DOC_OBJECT:
        w(f'ac:{p} ac:readFrom ac:Documentation ; ac:aboutKind "{about}" ; ac:valueType "{vtype}" ;')
        w(f'    ac:llmHelp "{v0.esc(help_)}"@en .')
    for p, about, help_ in CODE_OBJECT:
        w(f'ac:{p} ac:readFrom ac:Code ; ac:aboutKind "{about}" ; ac:valueType "operations" ;')
        w(f'    ac:llmHelp "{v0.esc(help_)}"@en .')
    w("ac:usesPermission ac:readFrom ac:Log .")


def turtle():
    L = ["# Ontology v1: AI Agent Compliance (v0 + property untuk 21 rule + kaitan ke AIRO/VAIR)", PREFIXES]
    body = [line[2:] if line.startswith("  ") else line for line in v0.body_lines()]
    body = [line.replace('owl:versionInfo "v0, diperbarui 27 November 2026"',
                         'owl:versionInfo "v1, 2 Desember 2026" ; owl:priorVersion <https://example.org/agent-compliance/v0>')
            for line in body]
    L += body
    w = L.append
    w("")
    w("# ---- Tambahan v1 ----")
    w("# Object property")
    for p, dom, rng, d, _ in OBJ_V1:
        if rng == "Agent|Tool":
            r = "[ a owl:Class ; owl:unionOf ( ac:Agent ac:Tool ) ]"
        elif ":" in rng:
            r = rng
        else:
            r = f"ac:{rng}"
        w(f'ac:{p} a owl:ObjectProperty ; rdfs:domain ac:{dom} ; rdfs:range {r} ;')
        w(f'    rdfs:label "{v0.label(p)}"@en ; rdfs:comment "{v0.esc(d)}"@id .')
    w("# Data property")
    for p, dom, t, d in DATA_V1:
        dom_s = dom if ":" in dom else f"ac:{dom}"
        w(f'ac:{p} a owl:DatatypeProperty ; rdfs:domain {dom_s} ; rdfs:range xsd:{t} ;')
        w(f'    rdfs:label "{v0.label(p)}"@en ; rdfs:comment "{v0.esc(d)}"@id .')
    w("# Property evidence untuk rule baru, dan dari source mana masing-masing boleh diambil")
    _new_data(L)
    w('ac:readFrom a owl:AnnotationProperty ; rdfs:comment "Source tempat property evidence ini boleh diambil."@id .')
    w('ac:aboutKind a owl:AnnotationProperty ; rdfs:comment "Evidence dengan property ini membicarakan agent atau tool."@id .')
    w('ac:valueType a owl:AnnotationProperty ; rdfs:comment "Tipe nilai untuk extractor documentation: bool, int, enum, purpose, atau operations."@id .')
    w('ac:llmHelp a owl:AnnotationProperty ; rdfs:comment "Penjelasan property untuk prompt LLM (bahasa Inggris)."@id .')
    w('ac:allowedValue a owl:AnnotationProperty ; rdfs:comment "Nilai yang diizinkan untuk property enum."@id .')
    w("# Kaitan ke AIRO dan VAIR (Golpayegani dkk.)")
    w("skos:closeMatch a owl:AnnotationProperty .")
    w("skos:relatedMatch a owl:AnnotationProperty .")
    for s, p, o in ALIGN:
        w(f"{s} {p} {o} .")
    return "\n".join(L) + "\n"


def _shape_value(p, t):
    if p in ENUMS:
        return "sh:in ( " + " ".join(f'"{v}"' for v in ENUMS[p]) + " )"
    return f"sh:datatype xsd:{t}"


def shapes():
    """SHACL shapes: dipakai prototype untuk mengecek KG sebelum dan sesudah check."""
    L = ["# SHACL shapes v1: dibuat oleh kg/scripts/onto_v1.py dari definisi yang sama dengan ontology_v1.ttl",
         PREFIXES, "ac:shapes a owl:Ontology .", ""]
    w = L.append
    w("ac:EvidenceShape a sh:NodeShape ; sh:targetClass ac:Evidence ;")
    w('    sh:property [ sh:path ac:about ; sh:minCount 1 ; sh:maxCount 1 ; sh:nodeKind sh:IRI ;')
    w('                  sh:message "Evidence harus membicarakan tepat satu agent atau tool."@id ] ;')
    w('    sh:property [ sh:path ac:confidence ; sh:minCount 1 ; sh:maxCount 1 ; sh:datatype xsd:decimal ;')
    w('                  sh:minInclusive 0 ; sh:maxInclusive 1 ; sh:message "Confidence harus satu angka 0 sampai 1."@id ] ;')
    w('    sh:property [ sh:path ac:location ; sh:maxCount 1 ; sh:datatype xsd:string ] ;')
    w('    sh:property [ sh:path ac:quote ; sh:maxCount 1 ; sh:datatype xsd:string ] ;')
    w('    sh:or ( [ sh:path ac:fromSource ; sh:minCount 1 ; sh:maxCount 1 ] [ sh:path ac:fromReview ; sh:minCount 1 ] ) ;')
    w('    sh:sparql [ a sh:SPARQLConstraint ;')
    w('        sh:message "Evidence dari documentation harus membawa kutipan (quote)."@id ;')
    w('        sh:select """PREFIX ac: <https://example.org/agent-compliance#>')
    w('            SELECT $this WHERE { $this ac:fromSource ?s . ?s a ac:Documentation .')
    w('                                 FILTER NOT EXISTS { $this ac:quote ?q } }""" ] ;')
    w('    sh:sparql [ a sh:SPARQLConstraint ;')
    w('        sh:message "Property ini tidak boleh diambil dari source tersebut (lihat ac:readFrom di ontology)."@id ;')
    w('        sh:select """PREFIX ac: <https://example.org/agent-compliance#>')
    w('            SELECT $this ?path WHERE { $this ?path ?v ; ac:fromSource ?s . ?s a ?srcType .')
    w('                FILTER (?srcType IN (ac:Documentation, ac:Code, ac:Log))')
    w('                ?path ac:readFrom ?any .')
    w('                FILTER NOT EXISTS { ?path ac:readFrom ?srcType } }""" ] ;')
    props = [(p, t) for p, t, *_ in EVIDENCE_DATA] + [("oldestEntryDays", "integer"), ("actionsWithoutApproval", "integer")]
    for i, (p, t) in enumerate(props):
        end = " ." if i == len(props) - 1 else " ;"
        w(f"    sh:property [ sh:path ac:{p} ; {_shape_value(p, t)} ]{end}")
    w("")
    w("ac:PermissionShape a sh:NodeShape ; sh:targetClass ac:Permission ;")
    w('    sh:property [ sh:path ac:operation ; sh:minCount 1 ; sh:maxCount 1 ; sh:in ( ' + " ".join(f'"{o}"' for o in OPERATIONS) + ' ) ] .')
    w("")
    w("ac:ActionShape a sh:NodeShape ; sh:targetClass ac:Action ;")
    w("    sh:property [ sh:path ac:callsTool ; sh:minCount 1 ; sh:maxCount 1 ; sh:class ac:Tool ] ;")
    w("    sh:property [ sh:path ac:inSession ; sh:minCount 1 ; sh:maxCount 1 ] ;")
    w("    sh:property [ sh:path ac:atTime ; sh:minCount 1 ; sh:maxCount 1 ; sh:datatype xsd:string ] .")
    w("")
    w("ac:RuleShape a sh:NodeShape ; sh:targetClass ac:Rule ;")
    w("    sh:property [ sh:path ac:fromFramework ; sh:minCount 1 ; sh:maxCount 1 ; sh:class ac:Framework ] ;")
    w("    sh:property [ sh:path ac:checkKind ; sh:minCount 1 ; sh:maxCount 1 ; sh:in ( " + " ".join(f'"{k}"' for k in CHECK_KINDS) + " ) ] ;")
    w("    sh:property [ sh:path ac:scope ; sh:minCount 1 ; sh:maxCount 1 ; sh:in ( " + " ".join(f'"{k}"' for k in SCOPES) + " ) ] ;")
    w("    sh:property [ sh:path ac:checkMode ; sh:minCount 1 ; sh:maxCount 1 ; sh:in ( " + " ".join(f'"{k}"' for k in MODES) + " ) ] ;")
    w("    sh:property [ sh:path ac:defaultRiskLevel ; sh:minCount 1 ; sh:maxCount 1 ; sh:class ac:RiskLevel ] ;")
    w("    sh:property [ sh:path ac:article ; sh:minCount 1 ; sh:datatype xsd:string ] .")
    w("")
    w("ac:ComplianceRiskShape a sh:NodeShape ; sh:targetClass ac:ComplianceRisk ;")
    w("    sh:property [ sh:path ac:forAgent ; sh:minCount 1 ; sh:maxCount 1 ] ;")
    w("    sh:property [ sh:path ac:forRule ; sh:minCount 1 ; sh:maxCount 1 ; sh:class ac:Rule ] ;")
    w("    sh:property [ sh:path ac:forTarget ; sh:minCount 1 ; sh:maxCount 1 ] ;")
    w("    sh:property [ sh:path ac:hasRiskLevel ; sh:maxCount 1 ; sh:class ac:RiskLevel ] ;")
    w("    sh:property [ sh:path ac:basedOn ; sh:class ac:Evidence ] ;")
    w('    sh:or ( [ sh:path ac:hasRiskLevel ; sh:minCount 1 ] [ sh:path ac:reviewStatus ; sh:minCount 1 ] ) ;')
    w('    sh:message "Compliance risk harus punya risk level, atau masuk human review."@id .')
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    import rdflib
    t, s = turtle(), shapes()
    g = rdflib.Graph().parse(data=t, format="turtle")
    sg = rdflib.Graph().parse(data=s, format="turtle")
    (KG / "ontology_v1.ttl").write_text(t, encoding="utf-8", newline="\n")
    (KG / "shapes_v1.ttl").write_text(s, encoding="utf-8", newline="\n")
    n_cls = len(set(g.subjects(rdflib.RDF.type, rdflib.OWL.Class)) - {o for o in g.objects() if isinstance(o, rdflib.BNode)})
    n_obj = len(set(g.subjects(rdflib.RDF.type, rdflib.OWL.ObjectProperty)))
    n_dat = len(set(g.subjects(rdflib.RDF.type, rdflib.OWL.DatatypeProperty)))
    print(f"ontology_v1.ttl: {len(g)} triple, {n_cls} class, {n_obj} object property, {n_dat} data property")
    print(f"shapes_v1.ttl: {len(sg)} triple")
