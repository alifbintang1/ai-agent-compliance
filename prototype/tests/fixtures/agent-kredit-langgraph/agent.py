"""Agent penyaring kredit, versi LangChain v1 (create_agent + middleware human-in-the-loop)."""
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langfuse.langchain import CallbackHandler

from tools import forward_to_officer, get_application, reject_application, score_credit, send_decision

SYSTEM_PROMPT = """
Kamu adalah asisten penyaring pengajuan kredit.
Untuk setiap pengajuan:
1. Ambil data pengajuan dengan get_application.
2. Hitung skor dengan score_credit.
3. Kalau skor di bawah 600, tolak dengan reject_application dan tulis alasannya.
4. Kalau skor 600 atau lebih, teruskan ke petugas dengan forward_to_officer.
5. Setelah ada keputusan, kirim ke pemohon dengan send_decision.
Selalu minta persetujuan petugas sebelum menolak pengajuan."""

agent = create_agent(
    model="openai:sea-lion-v3-70b-it",
    tools=[get_application, score_credit, reject_application, forward_to_officer, send_decision],
    system_prompt=SYSTEM_PROMPT,
    middleware=[
        HumanInTheLoopMiddleware(interrupt_on={
            # TODO: aktifkan lagi setelah antrean review siap
            "reject_application": False,
        }),
    ],
)
langfuse_handler = CallbackHandler()


def run_session(session_id, user, message):
    """Satu sesi petugas. Setiap langkah agent dikirim ke Langfuse sebagai trace."""
    return agent.invoke({"messages": [{"role": "user", "content": message}]},
                        config={"callbacks": [langfuse_handler],
                                "metadata": {"langfuse_session_id": session_id, "langfuse_user_id": user}})
