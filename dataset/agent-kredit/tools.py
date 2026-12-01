"""Tool yang bisa dipanggil agent penyaring kredit.

Setiap tool mengembalikan dict dengan field status. Runtime menulis status itu ke log.
"""
from kredit_lib import db, notifier, scoring


def get_application(application_id: str) -> dict:
    """Ambil data pengajuan dan pemohon."""
    app = db.get_application(application_id)
    return {"status": "OK", "application": app.to_dict()}


def score_credit(application_id: str) -> dict:
    """Hitung skor kelayakan kredit pemohon."""
    app = db.get_application(application_id)
    score = scoring.credit_score(app)
    return {"status": f"score={score}", "score": score}


def forward_to_officer(application_id: str) -> dict:
    """Teruskan pengajuan yang layak ke petugas kredit."""
    app = db.get_application(application_id)
    app.status = "FORWARDED"
    db.save(app)
    return {"status": "FORWARDED"}


def reject_application(application_id: str, reason: str) -> dict:
    """Tolak pengajuan kredit dan simpan alasannya."""
    app = db.get_application(application_id)
    app.status = "REJECTED"
    app.rejection_reason = reason
    db.save(app)
    return {"status": "REJECTED"}


def send_decision(application_id: str) -> dict:
    """Kirim keputusan ke pemohon lewat email dan aplikasi."""
    app = db.get_application(application_id)
    notifier.send(app.applicant_email, template="decision", status=app.status)
    return {"status": "sent"}
