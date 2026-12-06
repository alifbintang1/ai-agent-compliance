"""Menyusun folder agent open-source dari dataset/repos.yaml.

    python scripts/fetch_agents.py                       # semua agent
    python scripts/fetch_agents.py tau2-airline adk-loan  # sebagian

Setiap repo diambil di commit yang dikunci dengan git (sparse checkout, hanya file yang dipakai) ke
dataset/.sumber/<owner>__<repo>/. Lalu file disalin ke dataset/<agent>/:
- documentation/: file documentation. Knowledge base τ²-bench (JSON) diubah ke Markdown di documentation/kb/,
  isinya tetap: judul dan isi dokumen;
- code/: file code, dengan awalan `base` dibuang dari path-nya;
- logs/: run history τ²-bench dari repo, dipecah satu file per sesi (JSON lines: baris pertama info sesi, lalu
  satu pesan per baris). Nilai dari benchmark (reward_info) dan biaya tidak ikut, karena nilai itu sama dengan
  kunci jawaban;
- LICENSE (dan NOTICE kalau ada): teks lisensi repo asal, karena lisensi MIT dan Apache mewajibkannya ikut
  disebarkan bersama code;
- source.yaml: asal setiap file (repo, commit, lisensi, path asli, sha256) dan transform yang dipakai.
File biner dilewati. Folder agent dihapus dan dibuat ulang setiap kali script ini dijalankan, lalu
dataset/agents.csv diperbarui.
"""
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import yaml

DATASET = Path(__file__).resolve().parents[1]
CACHE = DATASET / ".sumber"
DROP_MESSAGE_KEYS = {"cost", "usage", "raw_data"}


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def _pattern(p):
    return p.split(" -> ")[0].strip()


def fetch(repo, commit, patterns):
    """Checkout repo di commit tertentu, hanya untuk path yang cocok dengan patterns."""
    dest = CACHE / f"{repo.replace('/', '__')}@{commit[:12]}"  # satu folder per commit (repo sama, commit beda)
    if not (dest / ".git").exists():
        dest.mkdir(parents=True, exist_ok=True)
        git(dest, "init", "-q")
        git(dest, "config", "core.autocrlf", "false")  # file sama persis dengan repo asal (tidak jadi CRLF di Windows)
        git(dest, "remote", "add", "origin", f"https://github.com/{repo}.git")
    git(dest, "fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", commit)
    git(dest, "sparse-checkout", "set", "--no-cone", *[f"/{p}" for p in sorted(patterns)])
    git(dest, "checkout", "-q", "--force", commit)
    return dest


def _regex(glob):
    out = ""
    i = 0
    while i < len(glob):
        if glob.startswith("**", i):
            out += ".*"
            i += 2
        elif glob[i] == "*":
            out += "[^/]*"
            i += 1
        else:
            out += re.escape(glob[i])
            i += 1
    return re.compile(out + "$")


def matches(root, pattern):
    rx = _regex(pattern)
    return sorted(p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts
                  and rx.match(p.relative_to(root).as_posix()))


def _text(path):
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def kb_to_markdown(root, folder, out_dir):
    """Knowledge base τ²-bench: satu JSON (id, title, content) menjadi satu file Markdown."""
    n = 0
    for p in sorted((root / folder).glob("*.json")):
        doc = json.loads(p.read_text(encoding="utf-8"))
        out = out_dir / f"{doc['id']}.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(f"# {doc['title']}\n\n{doc['content'].strip()}\n", encoding="utf-8", newline="\n")
        n += 1
    return n


def tau2_logs(root, results, trial, out_dir):
    """Run history τ²-bench: satu sesi per task untuk satu trial."""
    data = json.loads((root / results).read_text(encoding="utf-8"))
    sims = [s for s in data["simulations"] if s["trial"] == trial]
    key = lambda s: (int(s["task_id"]) if str(s["task_id"]).isdigit() else 10**9, str(s["task_id"]))  # noqa: E731
    out_dir.mkdir(parents=True, exist_ok=True)
    days = []
    for s in sorted(sims, key=key):
        head = {"type": "session", "session_id": s["id"], "task_id": s["task_id"], "start_time": s["start_time"],
                "end_time": s["end_time"], "termination_reason": s.get("termination_reason")}
        lines = [json.dumps(head, ensure_ascii=False)]
        for m in s["messages"]:
            lines.append(json.dumps({k: v for k, v in m.items() if k not in DROP_MESSAGE_KEYS}, ensure_ascii=False))
        name = f"task-{int(s['task_id']):03d}.jsonl" if str(s["task_id"]).isdigit() else f"task-{s['task_id']}.jsonl"
        (out_dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        days.append(s["end_time"][:10])
    agent_model = (data.get("info") or {}).get("agent_info", {}).get("llm")
    return {"sesi": len(sims), "trial": trial, "model_agent": agent_model, "tanggal_terakhir": max(days) if days else None}


def build(name, spec, root):
    out = DATASET / name
    if out.exists():
        shutil.rmtree(out)
    files, skipped = [], []
    base = spec.get("base", "").strip("/")
    excludes = [_regex(e) for e in spec.get("exclude", [])]
    for entry in spec.get("documentation", []):
        src_pat, _, to = entry.partition(" -> ")
        for src in matches(root, src_pat.strip()):
            dst = out / "documentation" / (to.strip() or src.name)
            if _text(src) is None:
                skipped.append({"dari": src.relative_to(root).as_posix(), "alasan": "biner"})
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            files.append({"source": "documentation", "dari": src.relative_to(root).as_posix(),
                          "ke": dst.relative_to(out).as_posix(), "sha256": sha(dst)})
    transforms = []
    if spec.get("kb_documents"):
        n = kb_to_markdown(root, spec["kb_documents"], out / "documentation" / "kb")
        transforms.append(f"{n} dokumen knowledge base (JSON: id, title, content) dari {spec['kb_documents']} "
                          "diubah ke Markdown di documentation/kb/, isinya tidak diubah")
    for pat in spec.get("code", []):
        found = matches(root, pat)
        if not found:
            print(f"  peringatan: {name}: pola code tidak cocok dengan file apa pun: {pat}")
        for src in found:
            rel = src.relative_to(root).as_posix()
            if any(rx.match(rel) for rx in excludes):
                continue
            inner = rel[len(base) + 1:] if base and rel.startswith(base + "/") else rel
            dst = out / "code" / inner
            if _text(src) is None:
                skipped.append({"dari": rel, "alasan": "biner"})
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            files.append({"source": "code", "dari": rel, "ke": dst.relative_to(out).as_posix(), "sha256": sha(dst)})
    for lic in sorted(p for p in root.iterdir() if p.is_file() and re.match(r"(LICEN[CS]E|NOTICE)", p.name, re.I)):
        shutil.copyfile(lic, out / lic.name)  # syarat lisensi MIT/Apache: teks lisensi ikut disebarkan
        files.append({"source": "lisensi", "dari": lic.name, "ke": lic.name, "sha256": sha(out / lic.name)})
    logs = None
    if spec.get("logs", {}).get("tau2_results"):
        lg = spec["logs"]
        logs = tau2_logs(root, lg["tau2_results"], lg.get("trial", 0), out / "logs")
        transforms.append(f"run history {lg['tau2_results']} (trial {logs['trial']}, {logs['sesi']} sesi) dipecah "
                          "satu file per sesi, satu pesan per baris; reward_info, agent_cost, user_cost, dan biaya "
                          "per pesan tidak ikut")
    meta = {"agent": name, "repo": f"https://github.com/{spec['repo']}", "commit": spec["commit"],
            "license": spec["license"], "publish": spec.get("publish", True), "peran": spec.get("role", "test"),
            "library_agent": spec["library_agent"], "domain": spec["domain"],
            "diambil": date.today().isoformat(), "transform": transforms, "log": logs or "belum ada, dijalankan nanti",
            "file": files, "dilewati": skipped}
    (out / "source.yaml").write_text(yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=120),
                                     encoding="utf-8", newline="\n")
    n_doc = sum(1 for f in files if f["source"] == "documentation")
    print(f"  {name}: documentation {n_doc} file{' + kb' if spec.get('kb_documents') else ''}, "
          f"code {sum(1 for f in files if f['source'] == 'code')} file, "
          f"log {logs['sesi'] if logs else 0} sesi, dilewati {len(skipped)}")
    return meta


def update_agents_csv(metas):
    path = DATASET / "agents.csv"
    with open(path, encoding="utf-8") as f:
        rows = {r["folder"]: r for r in csv.DictReader(f)}
    for m in metas:
        log = m["log"]
        rows[m["agent"]] = {
            "folder": m["agent"], "library_agent": m["library_agent"],
            "bentuk_log": "run history τ²-bench (JSON lines)" if isinstance(log, dict) else "belum ada",
            "tanggal_log_dikumpulkan": log["tanggal_terakhir"] if isinstance(log, dict) else "",
            "peran": m["peran"]}
    cols = ["folder", "library_agent", "bentuk_log", "tanggal_log_dikumpulkan", "peran"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows.values():
            r.setdefault("library_agent", r.get("framework", ""))  # nama kolom lama
            r["peran"] = r.get("peran") or "dev"  # baris lama (agent kredit) adalah agent dev
            w.writerow({c: r.get(c, "") for c in cols})


def main():
    spec = yaml.safe_load((DATASET / "repos.yaml").read_text(encoding="utf-8"))["agents"]
    chosen = sys.argv[1:] or list(spec)
    unknown = [a for a in chosen if a not in spec]
    if unknown:
        raise SystemExit(f"Agent tidak ada di repos.yaml: {unknown}")
    by_repo = {}
    for name in chosen:
        s = spec[name]
        pats = by_repo.setdefault((s["repo"], s["commit"]), set())
        pats |= {_pattern(p) for p in s.get("documentation", []) + s.get("code", [])} | {"LICENSE*", "NOTICE*"}
        if s.get("kb_documents"):
            pats.add(s["kb_documents"].rstrip("/") + "/*.json")
        if s.get("logs", {}).get("tau2_results"):
            pats.add(s["logs"]["tau2_results"])
    roots = {}
    for (repo, commit), pats in by_repo.items():
        print(f"Mengambil {repo} @ {commit[:7]} ({len(pats)} pola)")
        roots[(repo, commit)] = fetch(repo, commit, pats)
    metas = [build(name, spec[name], roots[(spec[name]["repo"], spec[name]["commit"])]) for name in chosen]
    update_agents_csv(metas)
    print(f"Selesai. agents.csv diperbarui ({len(metas)} agent).")


if __name__ == "__main__":
    main()
