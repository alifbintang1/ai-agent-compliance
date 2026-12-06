"""Tes jalur LLM sungguhan (OpenAICompatibleLLM) dengan server tiruan di laptop, tanpa API key.

    python tests/test_llm_http.py

Server tiruan meniru API chat completions format OpenAI: membaca file dan halaman dari prompt, lalu
menjawab dengan klaim dari fixtures (seperti LLM yang sempurna) beserta jumlah token. Server sengaja
menolak structured output (json_schema) sekali, untuk menguji fallback ke json_object. Satu jawaban juga
diberi klaim palsu (kutipan yang tidak ada di halaman) untuk menguji validator.

Yang dicek: hasil compliance risk sama dengan StubLLM, setiap halaman dikirim satu kali, token dan biaya
tercatat, dan klaim palsu ditolak.
"""
import json
import os
import re
import sys
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import assess  # noqa: E402

AGENT = HERE.parents[1] / "dataset" / "agent-kredit"
CLAIMS = json.loads((HERE.parent / "fixtures" / "agent-kredit.doc_claims.json").read_text(encoding="utf-8"))
SEEN = {"requests": 0, "schema_rejected": 0, "chunks": []}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN["requests"] += 1
        fmt = (body.get("response_format") or {}).get("type")
        if fmt == "json_schema" and SEEN["schema_rejected"] == 0:
            SEEN["schema_rejected"] += 1
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error": "response_format json_schema not supported"}')
            return
        prompt = next(m["content"] for m in body["messages"] if m["role"] == "user")
        m = re.search(r"^Text from (\S+?)(?: (hlm\. \d+))?:$", prompt, re.M)
        file, loc = m.group(1), m.group(2)
        SEEN["chunks"].append((file, loc))
        claims = [{k: v for k, v in c.items() if k not in ("file", "location")} for c in CLAIMS
                  if c["file"] == file and c.get("location") == loc]
        if (file, loc) == ("manual.pdf", "hlm. 13"):  # klaim karangan: kutipan tidak ada di halaman
            claims.append({"about": "agent", "property": "hasFRIA", "value": True, "confidence": 0.9,
                           "quote": "FRIA sudah dilakukan pada Januari 2026."})
        content = "```json\n" + json.dumps({"claims": claims}) + "\n```"
        resp = {"choices": [{"message": {"role": "assistant", "content": content}}],
                "usage": {"prompt_tokens": len(prompt) // 4, "completion_tokens": len(content) // 4}}
        data = json.dumps(resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ.update({"LLM_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1", "LLM_MODEL": "tiruan",
                       "LLM_API_KEY": "tidak-dipakai", "LLM_PRICE_INPUT": "0.5", "LLM_PRICE_OUTPUT": "1.5"})
    collected = date(2026, 11, 26)
    stub = assess.run(AGENT, collected, quiet=True)
    http = assess.run(AGENT, collected, "openai-compatible", quiet=True)
    server.shutdown()

    key = lambda ctx: [(r["rule"], r["target"], r.get("pattern"), r["level"]) for r in ctx.notes["assessment"]]  # noqa: E731
    doc = http.notes["documentation"]
    usage = doc["usage"]
    checks = [
        ("compliance risk sama dengan StubLLM", key(stub) == key(http)),
        ("setiap bagian documentation dikirim satu kali (16 bagian)", sorted(set(SEEN["chunks"])) == sorted(SEEN["chunks"])
         and len(SEEN["chunks"]) == doc["chunks"] == 16),
        ("structured output ditolak server, lalu turun ke json_object", SEEN["schema_rejected"] == 1),
        ("klaim palsu (kutipan tidak ada) ditolak validator",
         [r["alasan"] for r in doc["rejected"]] == ["kutipan tidak ada di source"]),
        ("token dan biaya tercatat", usage["calls"] == 16 and usage["prompt_tokens"] > 0 and usage["cost_usd"] > 0),
    ]
    for name, ok in checks:
        print(f"{'LULUS' if ok else 'GAGAL'}  {name}")
    print(f"\nPemakaian: {usage}")
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
