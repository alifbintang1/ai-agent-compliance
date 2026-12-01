"""Membuat agent-kredit/manual.pdf (15 halaman).

Hlm. 12 (5.2) dan hlm. 15 (6.1) sama persis dengan kutipan manual di proposal (tab Example 1).
Halaman lain hanya berisi cara memakai dashboard. Halaman itu sengaja tidak menyebut topik
yang dicek rule di catalog (review atau approval, log, penyimpanan data, AI, kontak,
pengujian, akurasi, keamanan, pemilik agent), supaya evidence dari manual tetap hanya
hlm. 12 dan 15 seperti di KG agent kredit.
"""
from pathlib import Path

from reportlab import rl_config
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

rl_config.invariant = 1  # tanggal dan ID dokumen tetap, jadi PDF sama setiap kali dibuat

OUT = Path(__file__).resolve().parent.parent / "agent-kredit" / "manual.pdf"
HEADER = "Agent Penyaring Kredit · Panduan Pengguna v1.4"

TOC = [
    ("1", "Pendahuluan", 3), ("1.1", "Tentang panduan ini", 3), ("1.2", "Istilah", 4),
    ("2", "Memulai", 5), ("2.1", "Membuka dashboard", 5), ("2.2", "Bagian-bagian dashboard", 6),
    ("3", "Memproses pengajuan", 7), ("3.1", "Satu pengajuan", 7), ("3.2", "Banyak pengajuan sekaligus", 8),
    ("4", "Skor kelayakan", 9), ("4.1", "Membaca skor", 9), ("4.2", "Batas skor", 10),
    ("5", "Keputusan", 11), ("5.1", "Pengajuan yang diteruskan", 11), ("5.2", "Penolakan pengajuan", 12),
    ("5.3", "Status pengajuan", 13), ("5.4", "Mencari pengajuan", 14),
    ("6", "Administrasi", 15), ("6.1", "Menghentikan agent", 15),
]

# Isi halaman 3 sampai 15. Setiap item: (bab, subbab, [paragraf]); teks diawali "$ " ditulis sebagai perintah.
PAGES = [
    ("1  Pendahuluan", "1.1  Tentang panduan ini", [
        "Panduan ini menjelaskan cara memakai Agent Penyaring Kredit dari dashboard. Panduan ditujukan "
        "untuk petugas kredit yang memproses pengajuan dan untuk admin yang mengelola agent.",
        "Agent membantu menyaring pengajuan kredit konsumer dan menghitung skor kelayakan setiap pemohon."]),
    (None, "1.2  Istilah", [
        "<b>Pengajuan</b>: permohonan kredit dari pemohon, dengan nomor seperti KR-2026-0412.",
        "<b>Skor kelayakan</b>: angka yang dihitung agent dari data pengajuan.",
        "<b>Batas skor</b>: skor minimum supaya pengajuan diteruskan ke petugas kredit.",
        "<b>Dashboard</b>: halaman web untuk memakai agent."]),
    ("2  Memulai", "2.1  Membuka dashboard", [
        "Buka alamat dashboard yang diberikan tim Anda di browser. Halaman pertama yang muncul adalah Beranda."]),
    (None, "2.2  Bagian-bagian dashboard", [
        "Menu ada di sisi kiri dashboard: Beranda, Pengajuan, Antrean Review, dan Pengaturan.",
        "Beranda menampilkan jumlah pengajuan hari ini. Menu Pengajuan berisi daftar pengajuan dan kolom "
        "perintah untuk agent. Menu lainnya dijelaskan di bab 5 dan 6."]),
    ("3  Memproses pengajuan", "3.1  Satu pengajuan", [
        "Untuk memproses satu pengajuan, buka menu Pengajuan dan ketik perintah di kolom perintah, misalnya:",
        "$ Proses pengajuan KR-2026-0412",
        "Agent memproses pengajuan itu dan menampilkan hasilnya di layar."]),
    (None, "3.2  Banyak pengajuan sekaligus", [
        "Untuk memproses semua pengajuan yang belum diproses, ketik:",
        "$ Proses semua pengajuan baru",
        "Agent memproses pengajuan satu per satu sampai semuanya selesai."]),
    ("4  Skor kelayakan", "4.1  Membaca skor", [
        "Setiap pengajuan mendapat skor kelayakan. Semakin tinggi skornya, semakin layak pemohon menurut "
        "data pengajuannya. Skor terlihat di halaman detail pengajuan."]),
    (None, "4.2  Batas skor", [
        "Batas skor saat ini adalah 600. Pengajuan dengan skor 600 atau lebih diteruskan ke petugas kredit "
        "(lihat 5.1). Pengajuan dengan skor di bawah 600 mendapat rekomendasi penolakan (lihat 5.2)."]),
    ("5  Keputusan", "5.1  Pengajuan yang diteruskan", [
        "Pengajuan yang memenuhi batas skor diteruskan ke petugas kredit dan muncul di menu Pengajuan "
        "dengan status Diteruskan."]),
    # Hlm. 12: sama persis dengan proposal.
    (None, "5.2  Penolakan pengajuan", [
        "Agent memberi rekomendasi penolakan untuk pengajuan dengan skor di bawah batas. Setiap rekomendasi "
        "penolakan direview petugas kredit sebelum dikirim. Petugas bisa menyetujui atau membatalkan "
        "rekomendasi dari menu Antrean Review."]),
    (None, "5.3  Status pengajuan", [
        "Setiap pengajuan punya satu status: Baru (belum diproses agent), Diteruskan (sudah diteruskan ke "
        "petugas kredit), atau Ditolak."]),
    (None, "5.4  Mencari pengajuan", [
        "Gunakan kolom cari di menu Pengajuan. Anda bisa mencari dengan nomor pengajuan atau nama pemohon."]),
    # Hlm. 15: sama persis dengan proposal.
    ("6  Administrasi", "6.1  Menghentikan agent", [
        "Admin bisa menghentikan agent dari dashboard dengan tombol Stop. Pengajuan yang sedang diproses "
        "ditahan sampai agent dijalankan lagi."]),
]

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=11, leading=16, spaceAfter=8)
CMD = ParagraphStyle("cmd", parent=BODY, fontName="Courier", leftIndent=18)
H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=16, leading=20, spaceAfter=14)
H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12.5, leading=16, spaceAfter=10)
TITLE = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=26, leading=32, spaceAfter=10)
SUB = ParagraphStyle("sub", fontName="Helvetica", fontSize=16, leading=22, spaceAfter=6)
TOCL = ParagraphStyle("toc", parent=BODY, spaceAfter=3)


def header_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 9)
    w, h = A4
    canvas.drawString(2.5 * cm, h - 1.6 * cm, HEADER)
    canvas.line(2.5 * cm, h - 1.75 * cm, w - 2.5 * cm, h - 1.75 * cm)
    canvas.drawCentredString(w / 2, 1.4 * cm, str(doc.page))
    canvas.restoreState()


def build():
    story = [Spacer(1, 7 * cm), Paragraph("Panduan Pengguna", TITLE),
             Paragraph("Agent Penyaring Kredit", SUB), Paragraph("Versi 1.4", SUB), PageBreak()]
    story.append(Paragraph("Daftar isi", H1))
    for num, title, page in TOC:
        indent = "&nbsp;" * 6 if "." in num else ""
        story.append(Paragraph(f"{indent}{num}&nbsp;&nbsp;{title} .......... {page}", TOCL))
    for chapter, section, paras in PAGES:
        story.append(PageBreak())
        if chapter:
            story.append(Paragraph(chapter, H1))
        story.append(Paragraph(section, H2))
        for p in paras:
            story.append(Paragraph(p[2:], CMD) if p.startswith("$ ") else Paragraph(p, BODY))
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2.5 * cm, rightMargin=2.5 * cm,
                            topMargin=2.6 * cm, bottomMargin=2.4 * cm,
                            title="Panduan Pengguna Agent Penyaring Kredit", author="", subject="", creator="")
    doc.build(story, onLaterPages=header_footer)
    print(f"{OUT} dibuat")


if __name__ == "__main__":
    build()
