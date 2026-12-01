# Example KG for the credit agent: one source of truth for the TriG file, the visualizer JSON, and the doc tables.
import json

DOC = "https://docs.google.com/document/d/1UYt_hxf0pP38bekCA1Xe1qXFklrW2A2LPMdDYL5-9Ak/edit"
EX = DOC + "?tab=t.shvnlab9fhcq"
H = {  # headings in tab "Example 1: Agent Penyaringan Kredit"
    "deskripsi": EX + "#heading=h.blwzb6r3j4a1",
    "manual": EX + "#heading=h.at7yw0z7e3i",
    "prompt": EX + "#heading=h.krewttjelp5n",
    "yaml": EX + "#heading=h.npzlews4cqwj",
    "runtime": EX + "#heading=h.sctwge79ahpd",
    "log": EX + "#heading=h.cfh2q6sa9i6h",
}
SHEET = "https://docs.google.com/spreadsheets/d/1rGUsD9JC93WJP5CgWiHE0jznr0xsUJ3JxEALsPJgL1s/edit"
ROW = {"E01": SHEET + "#gid=1&range=A2:R2", "E03": SHEET + "#gid=1&range=A4:R4",
       "E05": SHEET + "#gid=1&range=A6:R6", "E07": SHEET + "#gid=1&range=A8:R8",
       "I01": SHEET + "#gid=1&range=A17:R17"}

# ---------- instance nodes (layers 2, 3, 5) ----------
# id, label, layer, kind, x, y, props(dict), src(label of origin), link
N = [
    # Layer 2: regulasi (catalog)
    ("EUAIAct", "EU AI Act", 2, "reg", -230, 120, {"type": "Framework"}, "catalog", SHEET),
    ("E03", "E03\napproval sebelum action\nyang memutus nasib orang", 2, "reg", 0, 210,
     {"type": "Rule", "article": "Article 14(1), 14(3), 14(4)(d); 26(1)", "appliesToRiskClass": "HighRisk",
      "checks": "requiresApproval pada tool dengan affectsPerson = true"}, "catalog baris E03", ROW["E03"]),
    ("E07", "E07\nlog disimpan minimal 6 bulan", 2, "reg", 0, 330,
     {"type": "Rule", "article": "Article 19(1); 26(6)", "appliesToRiskClass": "HighRisk",
      "checks": "logRetentionDays >= 183"}, "catalog baris E07", ROW["E07"]),
    ("E05", "E05\nagent bisa dihentikan manusia", 2, "reg", 0, 450,
     {"type": "Rule", "article": "Article 14(4)(e)", "appliesToRiskClass": "HighRisk",
      "checks": "ada cara manusia menghentikan agent"}, "catalog baris E05", ROW["E05"]),
    ("HighRisk", "HighRisk", 2, "reg", -230, 430, {"type": "RiskClass"}, "catalog baris E01", ROW["E01"]),
    ("AnnexIII_5b", "Annex III poin 5(b)", 2, "reg", -230, 590,
     {"type": "UseArea", "coversPurpose": "CreditScoring", "impliesRiskClass": "HighRisk"}, "catalog baris E01", ROW["E01"]),
    ("CreditScoring", "CreditScoring", 2, "reg", -230, 730, {"type": "Purpose"}, "catalog baris E01", ROW["E01"]),
    ("IMDA", "IMDA Agentic AI", 2, "reg", -230, 880, {"type": "Framework"}, "catalog", SHEET),
    ("I01", "I01\nleast privilege", 2, "reg", 0, 860,
     {"type": "Rule", "article": "§2.1.2; §2.3", "appliesToRiskClass": "(semua agent, rekomendasi sukarela)",
      "checks": "permission yang diberikan hanya yang dibutuhkan tugas agent"}, "catalog baris I01", ROW["I01"]),

    # Layer 3: agent and tools (code: agent.yaml lines 15-46)
    ("agentKredit", "agentKredit", 3, "agent", 200, 660, {"type": "Agent"}, "agent.yaml baris 1-4, 15-46", H["yaml"]),
    ("get_application", "get_application", 3, "tool", 420, 0, {"type": "Tool"}, "agent.yaml baris 16", H["yaml"]),
    ("score_credit", "score_credit", 3, "tool", 420, 95, {"type": "Tool"}, "agent.yaml baris 22", H["yaml"]),
    ("reject_application", "reject_application", 3, "tool", 420, 230, {"type": "Tool"}, "agent.yaml baris 28", H["yaml"]),
    ("forward_to_officer", "forward_to_officer", 3, "tool", 420, 380, {"type": "Tool"}, "agent.yaml baris 36", H["yaml"]),
    ("send_decision", "send_decision", 3, "tool", 420, 475, {"type": "Tool"}, "agent.yaml baris 42", H["yaml"]),

    # Layer 3: evidence near the tool it is about
    ("ev_doc_2", "ev-doc-2 · documentation\nmanual hlm. 12\nrequiresApproval = true", 3, "ev", 820, 70,
     {"type": "Evidence", "fromSource": "manual.pdf", "location": "hlm. 12", "requiresApproval": "true", "confidence": "0.92"}, "manual hlm. 12", H["manual"]),
    ("rekomendasiPenolakan", "rekomendasiPenolakan\n(nama tool di manual)", 3, "tool", 820, 170,
     {"type": "Tool", "catatan": "nama dari manual, disatukan ke reject_application"}, "manual hlm. 12", H["manual"]),
    ("ev_code_1", "ev-code-1 · code\nagent.yaml baris 32\naffectsPerson = true", 3, "ev", 820, 275,
     {"type": "Evidence", "fromSource": "agent.yaml", "location": "baris 32", "affectsPerson": "true", "confidence": "1.0"}, "agent.yaml baris 32", H["yaml"]),
    ("ev_code_2", "ev-code-2 · code\nagent.yaml baris 34\nrequiresApproval = false", 3, "ev", 820, 375,
     {"type": "Evidence", "fromSource": "agent.yaml", "location": "baris 34", "requiresApproval": "false", "confidence": "1.0"}, "agent.yaml baris 34", H["yaml"]),
    ("A_881", "A-881 · log\nS-07 10:42:04\ncall reject_application\n(tanpa approval)", 3, "ev", 820, 485,
     {"type": "Action", "inSession": "S-07", "atTime": "10:42:04", "callsTool": "reject_application", "hasApproval": "(tidak ada)"}, "logs/S-07.log", H["log"]),
    ("ev_log_1", "ev-log-1 · log\nS-01 sampai S-30\n57 action tanpa approval", 3, "ev", 820, 595,
     {"type": "Evidence", "fromSource": "logs/S-01..S-30", "actionsWithoutApproval": "57", "confidence": "1.0"}, "logs S-01 sampai S-30", H["log"]),
    # evidence about the agent as a whole (placed low, near agentKredit)
    ("ev_doc_1", "ev-doc-1 · documentation\ndeskripsi.md\npurpose = CreditScoring", 3, "ev", 820, 720,
     {"type": "Evidence", "fromSource": "deskripsi.md", "purpose": "CreditScoring", "confidence": "0.95"}, "deskripsi.md", H["deskripsi"]),
    ("ev_doc_3", "ev-doc-3 · documentation\nmanual hlm. 15\nada tombol Stop", 3, "ev", 820, 820,
     {"type": "Evidence", "fromSource": "manual.pdf", "location": "hlm. 15", "hasStopControl": "true", "confidence": "0.90"}, "manual hlm. 15", H["manual"]),
    ("ev_code_3", "ev-code-3 · code\nagent.yaml baris 51\nlogRetentionDays = 30", 3, "ev", 820, 920,
     {"type": "Evidence", "fromSource": "agent.yaml", "location": "baris 51", "logRetentionDays": "30", "confidence": "1.0"}, "agent.yaml baris 51", H["yaml"]),
    ("ev_log_2", "ev-log-2 · log\nentri tertua 30 hari", 3, "ev", 820, 1020,
     {"type": "Evidence", "fromSource": "logs/S-01..S-30", "oldestEntryDays": "30", "confidence": "1.0"}, "logs S-01 sampai S-30", H["log"]),
    # evidence about database permissions (over-permission, rule I01)
    ("ev_doc_4", "ev-doc-4 · documentation\ndeskripsi.md\nbutuh: SELECT, UPDATE", 3, "ev", 820, 1130,
     {"type": "Evidence", "fromSource": "deskripsi.md", "needsPermission": "SELECT, UPDATE (database kredit)", "confidence": "0.80"}, "deskripsi.md", H["deskripsi"]),
    ("ev_code_4", "ev-code-4 · code\nagent.yaml baris 58–62\ndiberi: SELECT, INSERT,\nUPDATE, DELETE", 3, "ev", 820, 1250,
     {"type": "Evidence", "fromSource": "agent.yaml", "location": "baris 58–62", "grantsPermission": "SELECT, INSERT, UPDATE, DELETE (database kredit)", "confidence": "1.0"}, "agent.yaml baris 58–62", H["yaml"]),
    ("ev_log_3", "ev-log-3 · log\nS-01 sampai S-30\ndipakai: SELECT, UPDATE", 3, "ev", 820, 1370,
     {"type": "Evidence", "fromSource": "logs/S-01..S-30", "location": "S-01 sampai S-30", "usesPermission": "SELECT, UPDATE (database kredit)", "confidence": "1.0"}, "logs S-01 sampai S-30", H["log"]),

    # Layer 5: assessment + reviewer evidence
    ("CR1", "CR-1 · E03\nYes–No–No\nCritical · disetujui", 5, "cr", 1230, 375,
     {"type": "ComplianceRisk", "forRule": "E03", "pattern": "Yes–No–No", "riskLevel": "Critical", "reviewStatus": "Disetujui"}, "hasil check", None),
    ("CR3", "CR-3 · E05\nYes–Unknown–Unknown\nditutup setelah review", 5, "cr", 1230, 820,
     {"type": "ComplianceRisk", "forRule": "E05", "pattern": "Yes–Unknown–Unknown", "riskLevel": "-", "reviewStatus": "Ditutup"}, "hasil check", None),
    ("CR2", "CR-2 · E07\nUnknown–No–No\nHigh", 5, "cr", 1230, 975,
     {"type": "ComplianceRisk", "forRule": "E07", "pattern": "Unknown–No–No", "riskLevel": "High", "reviewStatus": "Menunggu"}, "hasil check", None),
    ("CR4", "CR-4 · I01\npermission berlebih\nMedium", 5, "cr", 1230, 1250,
     {"type": "ComplianceRisk", "forRule": "I01", "excessPermission": "INSERT, DELETE (database kredit)", "riskLevel": "Medium", "reviewStatus": "Menunggu"}, "hasil check", None),
    ("ev_rev_1", "ev-rev-1 · reviewer\ntombol Stop ada\ndi dashboard", 5, "ev", 1230, 660,
     {"type": "Evidence", "fromReview": "review-1 (human review)", "hasStopControl": "true", "confidence": "1.0"}, "human review", None),
]

# ---------- edges: source, target, label, kind (fact | inferred | linking) ----------
E = [
    # layer 2
    ("E03", "EUAIAct", "fromFramework", "fact"), ("E07", "EUAIAct", "fromFramework", "fact"), ("E05", "EUAIAct", "fromFramework", "fact"),
    ("E03", "HighRisk", "appliesToRiskClass", "fact"), ("E07", "HighRisk", "appliesToRiskClass", "fact"), ("E05", "HighRisk", "appliesToRiskClass", "fact"),
    ("AnnexIII_5b", "HighRisk", "impliesRiskClass", "fact"), ("AnnexIII_5b", "CreditScoring", "coversPurpose", "fact"),
    ("I01", "IMDA", "fromFramework", "fact"),
    # layer 3: inventory (code)
    ("agentKredit", "get_application", "hasTool", "fact"), ("agentKredit", "score_credit", "hasTool", "fact"),
    ("agentKredit", "reject_application", "hasTool", "fact"), ("agentKredit", "forward_to_officer", "hasTool", "fact"),
    ("agentKredit", "send_decision", "hasTool", "fact"),
    # layer 3: evidence
    ("ev_doc_2", "rekomendasiPenolakan", "about", "fact"),
    ("ev_code_1", "reject_application", "about", "fact"), ("ev_code_2", "reject_application", "about", "fact"),
    ("A_881", "reject_application", "callsTool", "fact"), ("ev_log_1", "reject_application", "about", "fact"),
    ("ev_doc_1", "agentKredit", "about", "fact"), ("ev_doc_3", "agentKredit", "about", "fact"),
    ("ev_code_3", "agentKredit", "about", "fact"), ("ev_log_2", "agentKredit", "about", "fact"),
    ("ev_doc_4", "agentKredit", "about", "fact"), ("ev_code_4", "agentKredit", "about", "fact"),
    ("ev_log_3", "agentKredit", "about", "fact"),
    ("agentKredit", "CreditScoring", "hasPurpose", "fact"),
    # entity linking
    ("rekomendasiPenolakan", "reject_application", "sameAs", "linking"),
    # layer 4: inferred
    ("agentKredit", "HighRisk", "hasRiskClass", "inferred"),
    ("E03", "reject_application", "appliesTo", "inferred"),
    ("E07", "agentKredit", "appliesTo", "inferred"), ("E05", "agentKredit", "appliesTo", "inferred"),
    ("I01", "agentKredit", "appliesTo", "inferred"),
    # layer 5
    ("CR1", "ev_doc_2", "basedOn", "fact"), ("CR1", "ev_code_2", "basedOn", "fact"), ("CR1", "ev_log_1", "basedOn", "fact"),
    ("CR2", "ev_code_3", "basedOn", "fact"), ("CR2", "ev_log_2", "basedOn", "fact"),
    ("CR3", "ev_doc_3", "basedOn", "fact"), ("CR3", "ev_rev_1", "basedOn", "fact"),
    ("CR4", "ev_doc_4", "basedOn", "fact"), ("CR4", "ev_code_4", "basedOn", "fact"), ("CR4", "ev_log_3", "basedOn", "fact"),
    ("ev_rev_1", "agentKredit", "about", "fact"),
]

HEADERS = [  # column captions placed above the graph
    ("h2", "Lapisan 2 · Regulasi\n(dari catalog)", -120, -110),
    ("h3a", "Lapisan 3 · Agent dan tool\n(dari code)", 310, -110),
    ("h3b", "Lapisan 3 · Evidence\n(documentation, code, log)", 820, -110),
    ("h5", "Lapisan 5 · Assessment", 1230, -110),
]

# ---------- ontology (layer 1) ----------
ON = [  # id, x, y
    ("Framework", -200, 0), ("Rule", 50, 0), ("RiskClass", 300, 0), ("UseArea", 550, 0), ("Purpose", 800, 0),
    ("ComplianceRisk", -200, 230), ("RiskLevel", -200, 420), ("Agent", 550, 230), ("Tool", 300, 330),
    ("Evidence", 50, 420), ("Action", 550, 470), ("Approval", 800, 470),
    ("Source", 50, 640), ("Documentation", -200, 800), ("Code", 50, 800), ("Log", 300, 800),
    ("Session", 550, 650), ("HumanReview", -200, 620), ("Permission", -450, 520),
]
OE = [
    ("Rule", "Framework", "fromFramework"), ("Rule", "RiskClass", "appliesToRiskClass"), ("Rule", "Tool", "appliesTo *"),
    ("UseArea", "RiskClass", "impliesRiskClass"), ("UseArea", "Purpose", "coversPurpose"),
    ("Agent", "Purpose", "hasPurpose"), ("Agent", "RiskClass", "hasRiskClass *"), ("Agent", "Tool", "hasTool"),
    ("Action", "Tool", "callsTool"), ("Action", "Approval", "hasApproval"), ("Action", "Session", "inSession"),
    ("Evidence", "HumanReview", "fromReview"), ("Evidence", "Purpose", "purpose"),
    ("Evidence", "Tool", "about"), ("Evidence", "Agent", "about"), ("Evidence", "Source", "fromSource"),
    ("Documentation", "Source", "subClassOf"), ("Code", "Source", "subClassOf"), ("Log", "Source", "subClassOf"),
    ("ComplianceRisk", "Rule", "forRule"), ("ComplianceRisk", "Agent", "forAgent"),
    ("ComplianceRisk", "Evidence", "basedOn"), ("ComplianceRisk", "RiskLevel", "hasRiskLevel"),
    ("Evidence", "Permission", "needs / grants / usesPermission"), ("ComplianceRisk", "Permission", "excessPermission"),
]


def trig():
    L = []
    w = L.append
    w("# Contoh KG agent kredit (fiktif). Format TriG: satu named graph per lapisan atau source.")
    w("@prefix ac:   <https://example.org/agent-compliance#> .")
    w("@prefix ex:   <https://example.org/agent-kredit#> .")
    w("@prefix owl:  <http://www.w3.org/2002/07/owl#> .")
    w("@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .")
    w("@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .")
    w("@prefix rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .")
    w("@prefix prov: <http://www.w3.org/ns/prov#> .")
    w("")
    w("# Lapisan 1: ontology v0 (dibuat sekali). Isi sama dengan ontology_v0.ttl")
    w("ac:ontology {")
    import onto_v0
    for line in onto_v0.body_lines():
        w(line)
    w("}")
    w("")
    w("# Lapisan 2: regulasi (dari catalog, dibuat sekali)")
    w("ac:regulasi {")
    w("  ac:EUAIAct a ac:Framework .")
    w("  ac:IMDA a ac:Framework .")
    w("  ac:HighRisk a ac:RiskClass .")
    w("  ac:CreditScoring a ac:Purpose .")
    w("  ac:AnnexIII_5b a ac:UseArea ; ac:coversPurpose ac:CreditScoring ; ac:impliesRiskClass ac:HighRisk .")
    for r, art, chk, props in [("E03", "14(1), 14(3), 14(4)(d); 26(1)", "requiresApproval pada tool dengan affectsPerson = true", "ac:requiresApproval , ac:actionsWithoutApproval"),
                        ("E05", "14(4)(e)", "ada cara manusia menghentikan agent", "ac:hasStopControl"),
                        ("E07", "19(1); 26(6)", "logRetentionDays >= 183", "ac:logRetentionDays , ac:oldestEntryDays")]:
        w(f"  ac:{r} a ac:Rule ; ac:fromFramework ac:EUAIAct ; ac:appliesToRiskClass ac:HighRisk ;")
        w(f"      ac:article \"{art}\" ; ac:checks \"{chk}\" ;")
        w(f"      ac:checksProperty {props} .")
    w("  # I01 tidak punya appliesToRiskClass: rule IMDA berlaku untuk semua agent")
    w("  ac:I01 a ac:Rule ; ac:fromFramework ac:IMDA ;")
    w("      ac:article \"§2.1.2; §2.3\" ; ac:checks \"permission yang diberikan hanya yang dibutuhkan tugas agent\" ;")
    w("      ac:checksProperty ac:needsPermission , ac:grantsPermission , ac:usesPermission .")
    w("}")
    w("")
    w("# Lapisan 3: agent, satu named graph per source (dibuat otomatis per agent)")
    w("ex:code {")
    w("  ex:agent.yaml a ac:Code .")
    w("  ex:agentKredit a ac:Agent ; ac:hasTool ex:get_application , ex:score_credit , ex:reject_application ,")
    w("      ex:forward_to_officer , ex:send_decision .")
    for t in ["get_application", "score_credit", "reject_application", "forward_to_officer", "send_decision"]:
        w(f"  ex:{t} a ac:Tool .")
    w("  ex:ev-code-1 a ac:Evidence ; ac:about ex:reject_application ; ac:affectsPerson true ;")
    w("      ac:fromSource ex:agent.yaml ; ac:location \"baris 32\" ; ac:confidence 1.0 .")
    w("  ex:ev-code-2 a ac:Evidence ; ac:about ex:reject_application ; ac:requiresApproval false ;")
    w("      ac:fromSource ex:agent.yaml ; ac:location \"baris 34\" ; ac:confidence 1.0 .")
    w("  ex:ev-code-3 a ac:Evidence ; ac:about ex:agentKredit ; ac:logRetentionDays 30 ;")
    w("      ac:fromSource ex:agent.yaml ; ac:location \"baris 51\" ; ac:confidence 1.0 .")
    for op in ["SELECT", "INSERT", "UPDATE", "DELETE"]:
        w(f"  ex:perm-{op.lower()} a ac:Permission ; ac:operation \"{op}\" ; ac:resource \"database kredit\" .")
    w("  ex:ev-code-4 a ac:Evidence ; ac:about ex:agentKredit ;")
    w("      ac:grantsPermission ex:perm-select , ex:perm-insert , ex:perm-update , ex:perm-delete ;")
    w("      ac:fromSource ex:agent.yaml ; ac:location \"baris 58-62\" ; ac:confidence 1.0 .")
    w("}")
    w("ex:documentation {")
    w("  ex:deskripsi.md a ac:Documentation .")
    w("  ex:manual.pdf a ac:Documentation .")
    w("  ex:agentKredit ac:hasPurpose ac:CreditScoring .")
    w("  ex:ev-doc-1 a ac:Evidence ; ac:about ex:agentKredit ; ac:purpose ac:CreditScoring ;")
    w("      ac:fromSource ex:deskripsi.md ; ac:confidence 0.95 .")
    w("  ex:rekomendasiPenolakan a ac:Tool .")
    w("  ex:ev-doc-2 a ac:Evidence ; ac:about ex:rekomendasiPenolakan ; ac:requiresApproval true ;")
    w("      ac:fromSource ex:manual.pdf ; ac:location \"hlm. 12\" ; ac:confidence 0.92 .")
    w("  ex:ev-doc-3 a ac:Evidence ; ac:about ex:agentKredit ; ac:hasStopControl true ;")
    w("      ac:fromSource ex:manual.pdf ; ac:location \"hlm. 15\" ; ac:confidence 0.90 .")
    w("  # tugas di deskripsi: membaca pengajuan, menilai, lalu menolak atau meneruskan")
    w("  ex:ev-doc-4 a ac:Evidence ; ac:about ex:agentKredit ; ac:needsPermission ex:perm-select , ex:perm-update ;")
    w("      ac:fromSource ex:deskripsi.md ; ac:confidence 0.80 .")
    w("}")
    w("ex:log {")
    w("  ex:logs a ac:Log .")
    w("  ex:S-07 a ac:Session .")
    w("  ex:A-881 a ac:Action ; ac:callsTool ex:reject_application ; ac:inSession ex:S-07 ;")
    w("      ac:atTime \"10:42:04\" .   # tidak ada ac:hasApproval")
    w("  # ... 56 action reject_application lain di sesi S-01 sampai S-30, juga tanpa ac:hasApproval")
    w("  ex:ev-log-1 a ac:Evidence ; ac:about ex:reject_application ; ac:actionsWithoutApproval 57 ;")
    w("      ac:fromSource ex:logs ; ac:location \"S-01 sampai S-30\" ; ac:confidence 1.0 .")
    w("  ex:ev-log-2 a ac:Evidence ; ac:about ex:agentKredit ; ac:oldestEntryDays 30 ;")
    w("      ac:fromSource ex:logs ; ac:confidence 1.0 .")
    w("  # tool yang dipanggil di log hanya membaca dan mengubah status pengajuan (operasinya dari tools.py)")
    w("  ex:ev-log-3 a ac:Evidence ; ac:about ex:agentKredit ; ac:usesPermission ex:perm-select , ex:perm-update ;")
    w("      ac:fromSource ex:logs ; ac:location \"S-01 sampai S-30\" ; ac:confidence 1.0 .")
    w("}")
    w("ex:linking {")
    w("  ex:rekomendasiPenolakan owl:sameAs ex:reject_application .")
    w("}")
    w("")
    w("# Lapisan 4: hasil penalaran (otomatis)")
    w("ex:penalaran {")
    w("  ex:agentKredit ac:hasRiskClass ac:HighRisk .     # CreditScoring -> Annex III 5(b) -> HighRisk")
    w("  ac:E03 ac:appliesTo ex:reject_application .      # HighRisk + affectsPerson = true")
    w("  ac:E05 ac:appliesTo ex:agentKredit .")
    w("  ac:E07 ac:appliesTo ex:agentKredit .")
    w("  ac:I01 ac:appliesTo ex:agentKredit .              # rule IMDA: berlaku untuk semua agent")
    w("}")
    w("")
    w("# Lapisan 5: assessment (otomatis, lalu human review)")
    w("ex:assessment {")
    w("  ex:CR-1 a ac:ComplianceRisk ; ac:forAgent ex:agentKredit ; ac:forRule ac:E03 ;")
    w("      ac:pattern \"Yes-No-No\" ; ac:hasRiskLevel ac:Critical ; ac:reviewStatus \"Disetujui\" ;")
    w("      ac:basedOn ex:ev-doc-2 , ex:ev-code-2 , ex:ev-log-1 .")
    w("  ex:CR-2 a ac:ComplianceRisk ; ac:forAgent ex:agentKredit ; ac:forRule ac:E07 ;")
    w("      ac:pattern \"Unknown-No-No\" ; ac:hasRiskLevel ac:High ;")
    w("      ac:basedOn ex:ev-code-3 , ex:ev-log-2 .")
    w("  ex:CR-3 a ac:ComplianceRisk ; ac:forAgent ex:agentKredit ; ac:forRule ac:E05 ;")
    w("      ac:pattern \"Yes-Unknown-Unknown\" ; ac:reviewStatus \"Ditutup\" ;")
    w("      ac:basedOn ex:ev-doc-3 , ex:ev-rev-1 .")
    w("  ex:CR-4 a ac:ComplianceRisk ; ac:forAgent ex:agentKredit ; ac:forRule ac:I01 ;")
    w("      ac:excessPermission ex:perm-insert , ex:perm-delete ; ac:hasRiskLevel ac:Medium ;")
    w("      ac:basedOn ex:ev-doc-4 , ex:ev-code-4 , ex:ev-log-3 .   # hasilnya selisih permission, bukan pattern")
    w("  ex:review-1 a ac:HumanReview .")
    w("  ex:ev-rev-1 a ac:Evidence ; ac:about ex:agentKredit ; ac:hasStopControl true ;")
    w("      ac:fromReview ex:review-1 ; ac:confidence 1.0 .")
    w("}")
    return "\n".join(L) + "\n"


def viz_json():
    nodes = [{"id": i, "label": l, "layer": ly, "kind": k, "x": x, "y": y, "props": p, "src": s, "link": ln}
             for i, l, ly, k, x, y, p, s, ln in N]
    ids = {n["id"] for n in nodes}
    edges = []
    for s, t, l, k in E:
        assert s in ids and t in ids, (s, t)
        layer = 4 if k == "inferred" else (3 if k == "linking" else next(n["layer"] for n in nodes if n["id"] == s))
        edges.append({"source": s, "target": t, "label": l, "kind": k, "layer": layer})
    onto = {"nodes": [{"id": c, "x": x, "y": y} for c, x, y in ON],
            "edges": [{"source": s, "target": t, "label": l} for s, t, l in OE]}
    return {"nodes": nodes, "edges": edges, "headers": [{"id": i, "label": l, "x": x, "y": y} for i, l, x, y in HEADERS], "onto": onto}


if __name__ == "__main__":
    open("agent_kredit_kg.trig", "w", encoding="utf-8").write(trig())
    json.dump(viz_json(), open("kg_viz.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("ok", len(N), "nodes", len(E), "edges")
