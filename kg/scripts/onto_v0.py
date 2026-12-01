# Ontology v0 for AI agent compliance: single source of truth for ontology_v0.ttl, the TriG ontology graph,
# and the tables in the doc tab.

# (group, class, definition)
CLASSES = [
    ("Sistem", "Agent", "Sistem AI berbasis LLM yang bisa memanggil tool untuk bertindak. Inilah yang dinilai."),
    ("Sistem", "Tool", "Kemampuan yang bisa dipanggil agent untuk melakukan sesuatu di luar dirinya."),
    ("Sistem", "Purpose", "Untuk apa agent dipakai. Purpose menentukan risk class."),
    ("Sistem", "Permission", "Hak akses yang diberikan ke agent, misalnya hak membaca atau menghapus data di database."),
    ("Operasi", "Action", "Satu kali agent memanggil tool. Setiap action tercatat di log."),
    ("Operasi", "Session", "Satu sesi agent berjalan, berisi beberapa action."),
    ("Operasi", "Approval", "Persetujuan manusia sebelum action dijalankan."),
    ("Evidence", "Evidence", "Satu pernyataan tentang agent atau tool yang diambil dari source, lengkap dengan provenance dan confidence."),
    ("Evidence", "Source", "Tempat evidence diambil: documentation, code, atau log."),
    ("Evidence", "Documentation", "Deskripsi produk dan panduan pengguna."),
    ("Evidence", "Code", "Kode program dan file konfigurasi agent."),
    ("Evidence", "Log", "Catatan aktivitas agent saat berjalan."),
    ("Evidence", "HumanReview", "Pemeriksaan compliance risk oleh manusia. Hasilnya disimpan sebagai evidence baru."),
    ("Regulasi", "Framework", "Dokumen acuan yang memuat kewajiban, misalnya EU AI Act dan IMDA."),
    ("Regulasi", "Rule", "Satu kewajiban dari framework yang ditulis ulang supaya bisa di-check."),
    ("Regulasi", "UseArea", "Area penggunaan yang menentukan risk class, misalnya Annex III poin 5(b)."),
    ("Regulasi", "RiskClass", "Golongan agent menurut framework, misalnya high-risk di EU AI Act."),
    ("Penilaian", "ComplianceRisk", "Satu masalah pada satu agent untuk satu rule, beserta evidence-nya."),
    ("Penilaian", "RiskLevel", "Tingkat keparahan compliance risk: Critical, High, Medium, atau Low."),
]
SUBCLASS = [("Documentation", "Source"), ("Code", "Source"), ("Log", "Source")]

# (property, domain, range, definition, inferred?)  range "Agent|Tool" = union
OBJ = [
    ("hasTool", "Agent", "Tool", "Agent punya tool ini.", False),
    ("hasPurpose", "Agent", "Purpose", "Purpose agent, diambil dari evidence documentation.", False),
    ("hasRiskClass", "Agent", "RiskClass", "Risk class agent. Disimpulkan dari purpose dan UseArea.", True),
    ("callsTool", "Action", "Tool", "Action ini memanggil tool tersebut.", False),
    ("inSession", "Action", "Session", "Action ini terjadi di sesi tersebut.", False),
    ("hasApproval", "Action", "Approval", "Action ini punya approval. Kalau tidak ada, berarti tanpa approval.", False),
    ("about", "Evidence", "Agent|Tool", "Evidence ini membicarakan agent atau tool tersebut.", False),
    ("fromSource", "Evidence", "Source", "File asal evidence. Bersama location membentuk provenance.", False),
    ("fromReview", "Evidence", "HumanReview", "Evidence ini berasal dari human review, bukan dari source.", False),
    ("purpose", "Evidence", "Purpose", "Purpose agent menurut evidence ini.", False),
    ("needsPermission", "Evidence", "Permission", "Permission yang dibutuhkan tugas agent, menurut evidence ini. Biasanya dari documentation.", False),
    ("grantsPermission", "Evidence", "Permission", "Permission yang diberikan ke agent, menurut evidence ini. Biasanya dari code.", False),
    ("usesPermission", "Evidence", "Permission", "Permission yang benar-benar dipakai agent, menurut evidence ini. Biasanya dari log.", False),
    ("fromFramework", "Rule", "Framework", "Framework asal rule.", False),
    ("appliesToRiskClass", "Rule", "RiskClass", "Rule berlaku untuk agent dengan risk class ini.", False),
    ("checksProperty", "Rule", "rdf:Property", "Properti evidence yang dibaca saat check rule ini.", False),
    ("appliesTo", "Rule", "Agent|Tool", "Rule berlaku untuk agent atau tool ini. Disimpulkan saat penalaran.", True),
    ("coversPurpose", "UseArea", "Purpose", "UseArea ini mencakup purpose tersebut.", False),
    ("impliesRiskClass", "UseArea", "RiskClass", "Agent di UseArea ini mendapat risk class tersebut.", False),
    ("forAgent", "ComplianceRisk", "Agent", "Agent yang dinilai.", False),
    ("forRule", "ComplianceRisk", "Rule", "Rule yang di-check.", False),
    ("basedOn", "ComplianceRisk", "Evidence", "Evidence yang mendasari compliance risk ini.", False),
    ("hasRiskLevel", "ComplianceRisk", "RiskLevel", "Risk level compliance risk ini.", False),
    ("excessPermission", "ComplianceRisk", "Permission", "Permission yang diberikan, tapi tidak dibutuhkan tugas agent dan tidak pernah dipakai.", False),
]

# (property, domain, xsd type, definition, example)
DATA = [
    ("requiresApproval", "Evidence", "boolean", "Tool perlu approval atau tidak, menurut evidence ini.", "false (agent.yaml baris 34)"),
    ("affectsPerson", "Evidence", "boolean", "Tool memutus nasib orang atau tidak, menurut evidence ini.", "true (agent.yaml baris 32)"),
    ("hasStopControl", "Evidence", "boolean", "Ada cara bagi manusia untuk menghentikan agent.", "true (manual hlm. 15)"),
    ("logRetentionDays", "Evidence", "integer", "Berapa hari log disimpan.", "30 (agent.yaml baris 51)"),
    ("oldestEntryDays", "Evidence", "integer", "Umur entri log tertua, dalam hari.", "30 (logs)"),
    ("actionsWithoutApproval", "Evidence", "integer", "Jumlah action tanpa approval yang ditemukan di log.", "57 (logs S-01 sampai S-30)"),
    ("location", "Evidence", "string", "Bagian dari provenance: halaman, baris, atau sesi di dalam file.", "\"baris 34\""),
    ("confidence", "Evidence", "decimal", "Seberapa yakin extraction benar, dari 0 sampai 1.", "0.92 (manual hlm. 12)"),
    ("atTime", "Action", "string", "Waktu action terjadi.", "\"10:42:04\""),
    ("operation", "Permission", "string", "Operasi yang diizinkan, misalnya SELECT atau DELETE.", "\"DELETE\""),
    ("resource", "Permission", "string", "Tempat operasi itu berlaku, misalnya database atau API.", "\"database kredit\""),
    ("article", "Rule", "string", "Article atau bagian framework asal rule.", "\"14(1), 14(3), 14(4)(d); 26(1)\""),
    ("checks", "Rule", "string", "Isi check dalam bahasa biasa.", "\"logRetentionDays >= 183\""),
    ("pattern", "ComplianceRisk", "string", "Gabungan hasil check documentation, code, dan log.", "\"Yes-No-No\""),
    ("reviewStatus", "ComplianceRisk", "string", "Status human review.", "\"Disetujui\""),
    ("rank", "RiskLevel", "integer", "Urutan keparahan. 1 paling serius.", "1 (Critical)"),
]
RISK_LEVELS = [("Critical", 1), ("High", 2), ("Medium", 3), ("Low", 4)]

PREFIXES = """@prefix ac:   <https://example.org/agent-compliance#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
"""


def esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def label(name):
    # camelCase / PascalCase -> words, lowercase (term as written in the Glosarium)
    out = ""
    for i, ch in enumerate(name):
        if ch.isupper() and i > 0 and not name[i - 1].isupper():
            out += " "
        out += ch
    return out.lower()


def body_lines(indent="  "):
    L = []
    w = lambda s: L.append(indent + s)
    w('<https://example.org/agent-compliance> a owl:Ontology ;')
    w('    rdfs:label "Ontology AI Agent Compliance"@id ;')
    w('    owl:versionInfo "v0, diperbarui 27 November 2026" ;')
    w('    rdfs:comment "Ontology untuk compliance risk assessment AI agent dari documentation, code, dan log."@id .')
    w("")
    w("# Class")
    for g, c, d in CLASSES:
        w(f'ac:{c} a owl:Class ; rdfs:label "{label(c)}"@en ; rdfs:comment "{esc(d)}"@id ; ac:group "{g}" .')
    for s, o in SUBCLASS:
        w(f"ac:{s} rdfs:subClassOf ac:{o} .")
    w("# Kaitan ke PROV-O")
    w("ac:Evidence rdfs:subClassOf prov:Entity .")
    w("ac:Source rdfs:subClassOf prov:Entity .")
    w("ac:Action rdfs:subClassOf prov:Activity .")
    w("ac:fromSource rdfs:subPropertyOf prov:wasDerivedFrom .")
    w("")
    w("# Object property")
    for p, dom, rng, d, inf in OBJ:
        if rng == "Agent|Tool":
            r = "[ a owl:Class ; owl:unionOf ( ac:Agent ac:Tool ) ]"
        elif rng.startswith("rdf:"):
            r = rng
        else:
            r = f"ac:{rng}"
        extra = ' ; ac:inferred true' if inf else ''
        w(f'ac:{p} a owl:ObjectProperty ; rdfs:domain ac:{dom} ; rdfs:range {r} ;')
        w(f'    rdfs:label "{label(p)}"@en ; rdfs:comment "{esc(d)}"@id{extra} .')
    w("")
    w("# Data property")
    for p, dom, t, d, ex in DATA:
        w(f'ac:{p} a owl:DatatypeProperty ; rdfs:domain ac:{dom} ; rdfs:range xsd:{t} ;')
        w(f'    rdfs:label "{label(p)}"@en ; rdfs:comment "{esc(d)}"@id .')
    w("ac:group a owl:AnnotationProperty ; rdfs:comment \"Kelompok konsep di proposal.\"@id .")
    w("ac:inferred a owl:AnnotationProperty ; rdfs:comment \"Hubungan ini diisi oleh penalaran, bukan dari source.\"@id .")
    w("")
    w("# Risk level")
    for n, r in RISK_LEVELS:
        w(f"ac:{n} a ac:RiskLevel ; ac:rank {r} .")
    return L


def turtle():
    return "# Ontology v0: AI Agent Compliance\n" + PREFIXES + "\n" + "\n".join(l[2:] if l.startswith("  ") else l for l in body_lines()) + "\n"


if __name__ == "__main__":
    import rdflib
    t = turtle()
    g = rdflib.Graph().parse(data=t, format="turtle")
    print("triples", len(g), "classes", len(CLASSES), "obj", len(OBJ), "data", len(DATA))
