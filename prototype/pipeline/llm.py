"""Pemanggil LLM untuk semua extractor: documentation, code, log, dan entity linking.

System prompt setiap task ada di prototype/prompts/<task>.md. Prompt kedua (isi source dan daftar property
dari ontology) dibuat oleh extractor masing-masing. Semua jawaban diminta dalam JSON dengan schema tertentu
(structured output).

Backend:
- ClaudeCLI: model Claude lewat Claude Code CLI dalam mode headless (claude -p), dipakai selama API key
  belum ada. CLI dijalankan dengan --safe-mode, tanpa tool, dari folder kosong. Jadi CLAUDE.md, memory,
  skill, dan MCP tidak ikut dimuat, dan model hanya melihat system prompt dan isi source.
- OpenAICompatible: API format OpenAI chat completions (OpenAI, SEA-LION API, vLLM, Ollama, dan sejenisnya),
  dengan environment variable LLM_BASE_URL, LLM_MODEL, dan LLM_API_KEY.

Rekaman jawaban (llm_cache/, opsional): kuncinya model, system prompt, prompt, dan schema. Run ulang dengan
input yang sama memakai rekaman, jadi hasilnya sama dan tidak ada biaya. cache_tag membuat run baru
(misalnya "run2" untuk mengulang eksperimen). Waktu, token, dan biaya dicatat per task; untuk jawaban dari
rekaman, angka yang dicatat adalah angka saat jawaban itu pertama kali dibuat.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # folder prototype
PROMPTS = HERE / "prompts"
CACHE_DIR = HERE / "llm_cache"


def system_prompt(task):
    return (PROMPTS / f"{task}.md").read_text(encoding="utf-8")


def workers():
    """Jumlah panggilan LLM yang boleh berjalan bersamaan."""
    return max(1, int(os.environ.get("LLM_WORKERS", 6)))


class Usage:
    """Waktu, token, dan biaya panggilan LLM, per task (documentation, code, log, linking)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.tasks = {}
        self.price_in = float(os.environ.get("LLM_PRICE_INPUT", 0))  # USD per 1 juta token input
        self.price_out = float(os.environ.get("LLM_PRICE_OUTPUT", 0))

    def add(self, task, seconds, prompt_tokens, completion_tokens, cost=None, cached=False):
        if cost is None and (self.price_in or self.price_out):
            cost = (prompt_tokens * self.price_in + completion_tokens * self.price_out) / 1e6
        with self.lock:
            t = self.tasks.setdefault(task, {"calls": 0, "cached": 0, "seconds": 0.0, "prompt_tokens": 0,
                                             "completion_tokens": 0, "cost_usd": 0.0, "cost_known": True})
            t["calls"] += 1
            t["cached"] += int(cached)
            t["seconds"] += seconds
            t["prompt_tokens"] += prompt_tokens
            t["completion_tokens"] += completion_tokens
            if cost is None:
                t["cost_known"] = False
            else:
                t["cost_usd"] += cost

    def summary(self, task=None):
        rows = [self.tasks[task]] if task in self.tasks else ([] if task else list(self.tasks.values()))
        out = {k: sum(r[k] for r in rows) for k in ("calls", "cached", "prompt_tokens", "completion_tokens")}
        out["seconds"] = round(sum(r["seconds"] for r in rows), 2)
        known = rows and all(r["cost_known"] for r in rows)
        out["cost_usd"] = round(sum(r["cost_usd"] for r in rows), 6) if known else None
        return out

    def per_task(self):
        return {task: self.summary(task) for task in self.tasks}


class Cache:
    """Rekaman jawaban LLM: satu file JSON per permintaan."""

    def __init__(self, folder=CACHE_DIR, tag=""):
        self.folder = Path(folder)
        self.tag = tag

    def key(self, model, system, user, schema):
        raw = json.dumps([self.tag, model, system, user, schema], ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _path(self, key):
        return self.folder / key[:2] / f"{key}.json"

    def get(self, key):
        path = self._path(key)
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def put(self, key, entry):
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(entry, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


class BaseLLM:
    name = model = ""

    def __init__(self, cache=None, retries=2):
        self.usage = Usage()
        self.cache = cache
        self.retries = retries

    def complete(self, task, user, schema, effort=None):
        """Satu permintaan: system prompt task + prompt user -> dict JSON sesuai schema (None kalau gagal)."""
        system = system_prompt(task)
        key = self.cache.key(self.model, system, user, schema) if self.cache else None
        hit = self.cache.get(key) if key else None
        if hit:
            self.usage.add(task, hit["seconds"], hit["prompt_tokens"], hit["completion_tokens"], hit.get("cost_usd"),
                           cached=True)
            return hit["data"]
        t = time.time()
        data, prompt_tokens, completion_tokens, cost = self._call(system, user, schema, effort)
        seconds = time.time() - t
        self.usage.add(task, seconds, prompt_tokens, completion_tokens, cost)
        if key and data is not None:
            self.cache.put(key, {"task": task, "model": self.model, "backend": self.name,
                                 "created": datetime.now().isoformat(timespec="seconds"),
                                 "system_prompt_sha256": hashlib.sha256(system.encode("utf-8")).hexdigest(),
                                 "seconds": round(seconds, 2), "prompt_tokens": prompt_tokens,
                                 "completion_tokens": completion_tokens, "cost_usd": cost, "data": data})
        return data

    def _call(self, system, user, schema, effort):
        raise NotImplementedError


def _claude_exe():
    """claude.exe asli. Di Windows, 'claude' dari npm adalah file .cmd; argumen panjang yang berisi tanda kutip
    lebih aman dikirim langsung ke exe-nya, tanpa lewat cmd.exe."""
    exe = os.environ.get("CLAUDE_EXE") or shutil.which("claude")
    if not exe:
        raise SystemExit("Claude CLI tidak ditemukan. Install Claude Code, atau isi CLAUDE_EXE.")
    native = Path(exe).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
    if Path(exe).suffix.lower() in ("", ".cmd", ".ps1") and native.exists():
        return str(native)
    return exe


class ClaudeCLI(BaseLLM):
    """Model Claude lewat Claude Code CLI (claude -p). Model dari --model atau LLM_MODEL (default Opus 5.5)."""

    def __init__(self, model=None, cache=None, retries=2, timeout=900):
        super().__init__(cache, retries)
        self.model = model or os.environ.get("LLM_MODEL") or "claude-opus-5-5"
        self.name = f"{self.model} (Claude CLI)"
        self.exe = _claude_exe()
        self.timeout = timeout
        self.cwd = Path(tempfile.gettempdir()) / "ac-llm-cwd"  # folder kosong: tidak ada CLAUDE.md proyek
        self.cwd.mkdir(exist_ok=True)

    def _call(self, system, user, schema, effort):
        args = [self.exe, "-p", "--safe-mode", "--tools", "", "--strict-mcp-config", "--no-session-persistence",
                "--disable-slash-commands", "--output-format", "json", "--model", self.model,
                "--system-prompt", system, "--json-schema", json.dumps(schema, ensure_ascii=False)]
        if effort:
            args += ["--effort", effort]
        env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
        problem = None
        for attempt in range(self.retries + 1):
            if attempt:
                time.sleep(5 * 2 ** attempt)
            try:
                proc = subprocess.run(args, input=user, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", cwd=self.cwd, env=env, timeout=self.timeout)
            except subprocess.TimeoutExpired:
                problem = f"tidak selesai dalam {self.timeout} detik"
                continue
            try:
                out = json.loads(proc.stdout)
            except json.JSONDecodeError:
                problem = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()[:300]
                continue
            data = out.get("structured_output")
            if out.get("is_error") or not isinstance(data, dict):
                problem = str(out.get("result") or out.get("subtype"))[:300]
                continue
            u = out.get("usage") or {}
            prompt_tokens = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
                             + u.get("cache_read_input_tokens", 0))
            return data, prompt_tokens, u.get("output_tokens", 0), out.get("total_cost_usd")
        raise RuntimeError(f"Claude CLI gagal setelah {self.retries + 1} kali: {problem}")


class OpenAICompatible(BaseLLM):
    """API format OpenAI chat completions. Structured output dicoba dulu (json_schema); kalau server menolak,
    turun ke json_object, lalu ke teks biasa. LLM_TEMPERATURE=none menghilangkan temperature (untuk model yang
    tidak menerimanya)."""

    FORMATS = ("json_schema", "json_object", None)

    def __init__(self, cache=None, retries=2):
        super().__init__(cache, retries)
        self.base = os.environ["LLM_BASE_URL"].rstrip("/")
        self.model = os.environ["LLM_MODEL"]
        self.key = os.environ.get("LLM_API_KEY", "")
        self.name = f"{self.model} ({self.base})"
        self.format = self.FORMATS[0]
        temp = os.environ.get("LLM_TEMPERATURE", "0")
        self.temperature = None if temp.lower() == "none" else float(temp)
        self.lock = threading.Lock()

    def _post(self, body):
        req = urllib.request.Request(f"{self.base}/chat/completions", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json",
                                              "Authorization": f"Bearer {self.key}"})
        with urllib.request.urlopen(req, timeout=600) as resp:
            data = json.load(resp)
        return data["choices"][0]["message"]["content"], data.get("usage") or {}

    def _body(self, system, user, schema, fmt):
        body = {"model": self.model, "messages": [{"role": "system", "content": system},
                                                  {"role": "user", "content": user}]}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if fmt == "json_schema":
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "evidence", "schema": schema}}
        elif fmt == "json_object":
            body["response_format"] = {"type": "json_object"}
        return body

    def _call(self, system, user, schema, effort):
        prompt_tokens = completion_tokens = 0
        for attempt in range(self.retries + 1):
            fmt = self.format
            try:
                text, usage = self._post(self._body(system, user, schema, fmt))
            except urllib.error.HTTPError as e:
                if e.code == 400 and fmt is not None:  # format tidak didukung server
                    with self.lock:
                        if self.format == fmt:
                            self.format = self.FORMATS[self.FORMATS.index(fmt) + 1]
                    continue
                if attempt == self.retries:
                    raise
                time.sleep(2 ** attempt)
                continue
            prompt_tokens += usage.get("prompt_tokens", 0)
            completion_tokens += usage.get("completion_tokens", 0)
            text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
            try:
                return json.loads(text), prompt_tokens, completion_tokens, None
            except json.JSONDecodeError:
                continue
        return None, prompt_tokens, completion_tokens, None


def make(kind, model=None, cache=None):
    if kind == "claude":
        return ClaudeCLI(model, cache)
    if kind == "openai-compatible":
        if model:
            os.environ["LLM_MODEL"] = model
        return OpenAICompatible(cache)
    raise ValueError(f"LLM tidak dikenal: {kind}")
