"""Session-scoped synthetic checkout stream. No outbound traffic or ticket writes."""
import random
from datetime import datetime, timedelta, timezone
from time import monotonic
from uuid import uuid4

SCENARIOS = ("Mixed traffic", "Normal load", "Payment outage", "Slow inventory", "Traffic burst")
WINDOW = 120
INTERVAL = 3


def batch(start, stamp, scenario, size, rng):
    rows = []
    for seq in range(start, start + size):
        inv, pay = rng.randint(24, 52), rng.randint(30, 65)
        gap, status = rng.randint(85, 145), 200
        kind = scenario
        if kind == "Mixed traffic":
            kind = {5: "Slow inventory", 9: "Payment outage", 10: "Payment outage",
                    11: "Payment outage", 15: "Traffic burst", 16: "Traffic burst",
                    17: "Traffic burst"}.get(seq % 24, "Normal load")
        if kind == "Payment outage":
            status, pay = 503, rng.randint(180, 370)
        elif kind == "Slow inventory":
            inv = rng.randint(190, 320)
        elif kind == "Traffic burst":
            inv += rng.randint(10, 45)
            pay += rng.randint(10, 45)
            gap = rng.randint(1, 18)
        stamp += timedelta(milliseconds=gap)
        rows.append(dict(trace_id=str(uuid4()), timestamp=stamp.isoformat(),
                         order_ms=inv + pay + rng.randint(12, 24), inventory_ms=inv,
                         payment_ms=pay, http_status=status, payment_status=status))
    return rows, stamp


def severity(row, streak):
    if 500 <= row["http_status"] < 600:
        return "Critical" if streak >= 3 else "High"
    return "Medium" if row["alert"] else "Normal"


def advance(state, scenario, detect):
    start = state.get("total", 0) + 1
    rows, stamp = batch(start, state.get("stamp", datetime.now(timezone.utc)),
                        scenario, 6 if start > 1 else 24, random)
    inputs = state.get("tail", []) + rows
    result = detect("/detect", {"rows": inputs})
    samples = state.get("samples", []).copy()
    streak = state.get("streak", 0)
    for seq, row in enumerate(result["rows"][-len(rows):], start):
        streak = streak + 1 if row["http_status"] >= 500 else 0
        samples.append(dict(row, request=seq, severity=severity(row, streak)))
    state.update(stamp=stamp, total=start + len(rows) - 1, tail=inputs[-20:],
                 samples=samples[-WINDOW:], streak=streak, mode=result["mode"],
                 threshold=result["threshold"], updated=monotonic())


def render(st, api):
    import altair as alt
    import pandas as pd

    st.caption("SIMULATED TRAFFIC   /   Session only · Synthetic request timing · No ticket writes")
    controls, play, reset = st.columns([3, 1, 1], vertical_alignment="bottom")
    scenario = controls.selectbox("Traffic profile", SCENARIOS)
    running = play.toggle("Auto-refresh", value=False)
    if reset.button("Restart stream", width="stretch"):
        st.session_state.pop("stream", None)
    state = st.session_state.setdefault("stream", {})
    if state.get("scenario") != scenario:
        state.clear()
        state["scenario"] = scenario

    @st.fragment(run_every=INTERVAL if running else None)
    def panel():
        if not state.get("samples") or (running and monotonic() - state["updated"] >= INTERVAL - .25):
            advance(state, scenario, api)
        df = pd.DataFrame(state["samples"])
        flagged = df[df.alert].iloc[::-1]
        label = "🟢 Streaming" if running else "Paused"
        st.caption(f"{label}  ·  6 requests every 3 seconds when active  ·  {state['mode']}  ·  Latest {len(df)} of {state['total']} requests")
        a, b, c, d = st.columns(4)
        a.metric("Alerts", len(flagged), border=True)
        b.metric("Critical", int((df.severity == "Critical").sum()), border=True)
        c.metric("Checkout p95", f"{df.order_ms.quantile(.95):.0f} ms", border=True)
        d.metric("HTTP 5xx", f"{(df.http_status >= 500).mean():.1%}", border=True)
        with st.container(border=True):
            st.subheader("Checkout latency")
            base = alt.Chart(df).encode(
                x=alt.X("request:Q", title="Request", scale=alt.Scale(zero=False),
                        axis=alt.Axis(tickMinStep=1, format="d")),
                y=alt.Y("order_ms:Q", title="Milliseconds"),
                tooltip=["request", "order_ms", "inventory_ms", "payment_ms", "http_status", "severity"])
            line = base.mark_line(color="#48d9c2", strokeWidth=2)
            dots = base.transform_filter("datum.alert").mark_circle(size=72).encode(
                color=alt.Color("severity:N", title=None, legend=alt.Legend(orient="top"),
                                scale=alt.Scale(domain=["Critical", "High", "Medium"],
                                                range=["#ff657f", "#ffb55f", "#b2a1ff"])))
            st.altair_chart((line + dots).properties(height=215), width="stretch")
        st.subheader("Alert feed")
        st.caption("Medium · detector flag   /   High · HTTP 5xx   /   Critical · third consecutive 5xx onward")
        if flagged.empty:
            st.success("No alerts in this window.")
            return
        st.dataframe(flagged[["request", "severity", "http_status", "order_ms",
                              "inventory_ms", "payment_ms", "score"]].rename(columns={
            "request": "Request", "severity": "Severity", "http_status": "HTTP",
            "order_ms": "Checkout ms", "inventory_ms": "Inventory ms",
            "payment_ms": "Payment ms", "score": "Score"}),
            hide_index=True, height=210, width="stretch")
        if running:
            st.caption("Pause auto-refresh to investigate any alert or export this window.")
            return
        st.download_button("Export alerts CSV", flagged.to_csv(index=False),
                           "simulated-alerts.csv", "text/csv")
        options = {r["request"]: r for r in state["samples"] if r["alert"]}
        number = st.selectbox("Inspect alert", list(reversed(options)),
                              format_func=lambda n: f"#{n} · {options[n]['severity']} · HTTP {options[n]['http_status']}")
        row = options[number]
        from investigation.trace_view import render_trace
        render_trace(st, row, number, "monitor_compare")
        if st.button("Investigate alert", type="primary"):
            state["report"] = api("/investigate", {k: v for k, v in row.items()
                if k not in ("alert", "score", "request", "severity")})
        report = state.get("report")
        if report and report["trace"]["trace_id"] == row["trace_id"]:
            with st.container(border=True):
                st.subheader(report["reason"])
                st.caption(" · ".join(report["evidence"]))
                st.write(report["runbook"]["action"])
                st.caption(report["runbook"]["source"] + " · Cause unconfirmed")
    panel()
