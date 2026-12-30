"""Bounded trace Q&A. Questions and conversation stay in the UI session."""
import re

from investigation.knowledge import MODEL, PDF, retrieve


def answer(report, question, previous=None):
    words = set(re.findall(r"[a-z0-9]+", question.lower()))
    trace = report["trace"]
    guide = report["runbook"]
    scope = "trace"
    if words & {"inventory", "stock", "payment", "gateway", "card"}:
        inv = bool(words & {"inventory", "stock"})
        pay = bool(words & {"payment", "gateway", "card"})
        if inv and pay:
            scope = "both"
        elif inv:
            scope = "inventory"
            guide = retrieve("inventory latency slow")
        else:
            scope = "payment"
            guide = retrieve("payment failure 503" if trace.get("payment_status") == 503
                             else "payment latency slow")
    elif previous and not words & {"checkout", "trace", "request", "order", "503"}:
        scope, guide = previous["scope"], previous["guide"]

    observed = " · ".join(report["evidence"])
    note = ""
    if guide["id"] != report["runbook"]["id"]:
        note = "This guide covers a different symptom. The trace does not establish that condition. "
    if words & {"check", "checks", "next", "fix", "verify", "troubleshoot", "karu", "kare"}:
        text = note + guide["action"] + " " + guide["check"]
    elif words & {"then", "else", "escalate", "after", "follow", "aur"}:
        text = note + guide["follow"]
    elif words & {"source", "pdf", "citation", "guide", "runbook"}:
        text = guide["title"] + ". Download the PDF below for the procedure."
    elif words & {"evidence", "proof", "timings", "breakdown", "compare", "numbers", "data"}:
        text = observed
    elif (words & {"why", "slow", "latency", "failed", "failure", "error", "503", "cause",
                   "explain", "happened", "kyu", "kyun", "delay", "status", "time", "long",
                   "checkout", "trace", "bottleneck", "summary", "overhead"}
          or words & {"payment", "inventory", "gateway", "stock", "card"}):
        text = report["reason"] + ". " + observed + ". The underlying cause is unconfirmed."
        if scope in {"payment", "inventory"}:
            text = f"{scope.title()} took {trace[scope + '_ms']:.1f} ms. " + text
        text += " " + note + guide["action"]
    else:
        return None
    return {"scope": scope, "guide": guide, "text": text}


def render(st, api, run, provider, result, idx):
    st.subheader("Investigation copilot")
    st.caption(("MiniLM" if MODEL else "LSA") + " + keyword search · SQLite · 18 PDF passages")
    if idx is None:
        st.info("Select a matching request in Trace investigation first.")
        return
    row = result["rows"][idx]
    payload = {k: v for k, v in row.items() if k not in ("alert", "score")}
    generate = provider == "groq" and st.checkbox(
        "Ask Groq about this trace",
        help="Sends the current and up to three prior questions, timings, status and guide to Groq. Keep secrets out of chat."
    )
    context = (run, provider, payload, generate)
    if st.session_state.get("copilot_context") != context:
        st.session_state.copilot_context = context
        st.session_state.turns = []
        st.session_state.brief = None
    turns = st.session_state.turns
    left, right = st.columns([4, 1])
    left.markdown(f"**Request #{idx+1}** · HTTP {row['http_status']} · {row['order_ms']:.1f} ms")
    left.caption("Change the request in Trace investigation. Chat resets when the selection changes.")
    if right.button("Clear chat"):
        turns.clear()
        st.session_state.brief = None
    if generate:
        st.warning("Groq receives this question, up to three earlier questions, measurements and PDF guidance. Avoid sensitive input.")
    else:
        st.caption("Guided answers from trace measurements and the ShopFlow PDF. Questions stay in this session.")
    suggestion = None
    prompts = ["Why is checkout slow?", "Show evidence", "What should I check next?"]
    for col, prompt in zip(st.columns(3), prompts):
        if col.button(prompt, width="stretch"):
            suggestion = prompt
    history = st.container()
    question = st.chat_input("Ask about timings, a service, or next checks", max_chars=300)
    question = (question or suggestion or "").strip()
    if question:
        if generate:
            reply = api("/copilot", {"trace": payload, "question": question,
                                      "previous": [q for q, _ in turns[-3:]]})
        else:
            if st.session_state.brief is None:
                st.session_state.brief = api("/investigate?provider=" + provider, payload)
            brief = st.session_state.brief
            previous = next((a for _, a in reversed(turns) if a), None)
            reply = grounded_reply(brief, question, previous)
        turns.append((question, reply))
        del turns[:-8]
    with history:
        if not turns:
            st.info("Start with a question above. Try “And payment?” followed by “What should I check next?”")
        for question, reply in turns:
            with st.chat_message("user"):
                st.text(question)
            with st.chat_message("assistant"):
                if not reply:
                    st.write("I can help with this request’s timing, HTTP status and runbook checks. Try “Show evidence”.")
                    continue
                if reply.get("draft"):
                    st.caption("Groq draft · verify against the trace")
                    st.text(reply["draft"])
                    with st.expander("Check against measurements and guide"):
                        st.write(reply["text"])
                else:
                    if "draft" in reply:
                        st.caption("Groq unavailable · guided answer")
                    st.write(reply["text"])
                st.caption(reply["guide"]["source"] + " · " + reply["guide"]["title"])
        if turns:
            brief = st.session_state.brief
            if brief and brief["generation"] != "Evidence template":
                with st.expander("Trace summary · " + brief["generation"]):
                    st.text(brief["summary"])
            st.download_button("Download source PDF", PDF.read_bytes(), "shopflow.pdf",
                               "application/pdf", key="copilot_pdf")


def grounded_reply(report, question, previous=None):
    """Use a specific passage match for new topics and retain context for follow-ups."""
    reply = answer(report, question, previous)
    if re.search(r"\b(next|then|else|after|follow|source|evidence|checkout|trace)\b",
                 question, re.I):
        return reply
    guide = retrieve(question)
    if guide["id"] == "UNKNOWN" or (reply and reply["guide"]["id"] == guide["id"]):
        return reply
    caveat = ("This guide describes a different symptom. "
              if guide["id"] != report["runbook"]["id"] else "")
    return {"scope": "guide", "guide": guide,
            "text": report["reason"] + ". " + caveat + guide["action"] + " " + guide["check"]}
