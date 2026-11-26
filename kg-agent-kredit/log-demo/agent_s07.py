"""Sesi S-07 agent kredit (tiruan, tanpa LLM sungguhan) yang menulis dua jenis log sekaligus.

1. Raw log     : Python logging biasa, formatnya ditentukan programmer -> S-07.log
2. Run history : span OpenTelemetry dengan GenAI semantic conventions  -> S-07.trace.jsonl

Waktu disimulasikan supaya sama dengan logs/S-07.log di tab Example 1 (WIB = UTC+7).
Butuh: pip install opentelemetry-sdk
"""
import json
import logging
import random
from datetime import datetime, timedelta, timezone

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.sdk.trace.id_generator import IdGenerator

WIB = timezone(timedelta(hours=7))
DAY = "2026-11-02"
SESSION, APP = "S-07", "KR-2026-0412"
AGENT = "credit-screening-agent"  # name di agent.yaml


def t(hms, ms=0):
    """Jam WIB 'HH:MM:SS' -> (datetime, nanodetik epoch)."""
    d = datetime.fromisoformat(f"{DAY}T{hms}").replace(tzinfo=WIB) + timedelta(milliseconds=ms)
    return d, int(d.timestamp() * 1e9)


# ---------- 1. raw log: baris teks bebas ----------
class SimTime(logging.Filter):
    now = None

    def filter(self, record):
        record.created = SimTime.now.timestamp()
        return True


fmt = logging.Formatter("%(asctime)s %(message)s", datefmt="%H:%M:%S")
fmt.converter = lambda secs: datetime.fromtimestamp(secs, WIB).timetuple()
handler = logging.FileHandler("S-07.log", mode="w", encoding="utf-8")
handler.setFormatter(fmt)
handler.addFilter(SimTime())
log = logging.getLogger("runtime")
log.setLevel(logging.INFO)
log.addHandler(handler)


def raw(hms, text):
    SimTime.now = t(hms)[0]
    log.info(text)


# ---------- 2. run history: span OpenTelemetry ----------
class FixedIds(IdGenerator):
    """ID tetap supaya keluaran sama setiap kali dijalankan."""
    rnd = random.Random(7)

    def generate_span_id(self):
        return self.rnd.getrandbits(64)

    def generate_trace_id(self):
        return self.rnd.getrandbits(128)


out = open("S-07.trace.jsonl", "w", encoding="utf-8", newline="\n")
exporter = ConsoleSpanExporter(
    out=out, formatter=lambda s: json.dumps(json.loads(s.to_json()), ensure_ascii=False) + "\n")
provider = TracerProvider(resource=Resource.create({"service.name": "agent-kredit"}), id_generator=FixedIds())
provider.add_span_processor(SimpleSpanProcessor(exporter))
tracer = provider.get_tracer("agent_kredit.runtime")


def chat(start, end):
    s = tracer.start_span("chat sea-lion-v3-70b-it", start_time=t(*start)[1])
    s.set_attribute("gen_ai.operation.name", "chat")
    s.set_attribute("gen_ai.request.model", "sea-lion-v3-70b-it")
    s.set_attribute("gen_ai.conversation.id", SESSION)
    s.end(end_time=t(*end)[1])


def tool(name, call_id, args, result, start, end, line):
    s = tracer.start_span(f"execute_tool {name}", start_time=t(*start)[1])
    s.set_attribute("gen_ai.operation.name", "execute_tool")
    s.set_attribute("gen_ai.tool.name", name)
    s.set_attribute("gen_ai.tool.type", "function")
    s.set_attribute("gen_ai.tool.call.id", call_id)
    s.set_attribute("gen_ai.agent.name", AGENT)
    s.set_attribute("gen_ai.conversation.id", SESSION)
    s.set_attribute("gen_ai.tool.call.arguments", json.dumps(args, ensure_ascii=False))  # opt-in
    s.set_attribute("gen_ai.tool.call.result", json.dumps(result, ensure_ascii=False))  # opt-in
    raw(start[0], line)
    s.end(end_time=t(*end)[1])


root = tracer.start_span(f"invoke_agent {AGENT}", start_time=t("10:41:52")[1])
root.set_attribute("gen_ai.operation.name", "invoke_agent")
root.set_attribute("gen_ai.agent.name", AGENT)
root.set_attribute("gen_ai.conversation.id", SESSION)
with trace.use_span(root, end_on_exit=False):
    raw("10:41:52", "session_start user=petugas_07 channel=web")
    raw("10:41:53", f'input "Proses pengajuan {APP}"')
    chat(("10:41:53", 200), ("10:41:54", 900))
    tool("get_application", "call_01", {"application_id": APP}, {"status": "OK"},
         ("10:41:55", 0), ("10:41:55", 310), f"call get_application application_id={APP} -> OK")
    chat(("10:41:55", 400), ("10:41:57", 800))
    tool("score_credit", "call_02", {"application_id": APP}, {"status": "OK", "score": 512},
         ("10:41:58", 0), ("10:41:58", 240), f"call score_credit application_id={APP} -> score=512")
    chat(("10:41:58", 300), ("10:42:03", 600))
    raw("10:42:03", 'llm "Skor 512 di bawah batas 600. Pengajuan ditolak."')
    tool("reject_application", "call_03", {"application_id": APP, "reason": "skor di bawah batas"},
         {"status": "REJECTED"}, ("10:42:04", 0), ("10:42:04", 180),
         f'call reject_application application_id={APP} reason="skor di bawah batas" -> REJECTED')
    tool("send_decision", "call_04", {"application_id": APP}, {"status": "sent"},
         ("10:42:05", 0), ("10:42:05", 420), f"call send_decision application_id={APP} -> sent")
    raw("10:42:05", "session_end")
root.end(end_time=t("10:42:05", 450)[1])

provider.shutdown()
out.close()
handler.close()
print("ok")
