import json

import httpx
import pandas as pd
import streamlit as st

from investigation.timeline import timeline
from investigation.trace_view import render_trace
from investigation.knowledge import PDF, retrieve

st.set_page_config(page_title="TraceMind • Operations", page_icon="🔎", layout="wide")
BASE = "http://127.0.0.1:8010/api/v1"


def source_panel(guide, key):
    st.caption(guide["source"] + " · Suggested checks, cause unconfirmed")
    with st.expander("Follow-up and source PDF"):
        st.write(guide["follow"])
        st.download_button("Download ShopFlow guide", PDF.read_bytes(),
                           "shopflow.pdf", "application/pdf", key=key)


def api(path, payload=None, method=None):
    try:
        response = httpx.request(
            method or ("POST" if payload else "GET"),
            BASE + path,
            json=payload,
            timeout=60,
            trust_env=False,
        )
        if response.is_error:
            st.error(response.text[:600])
            st.stop()
        return response.json()
    except httpx.HTTPError as exc:
        st.error(f"Start the local investigation API on port 8010. {exc}")
        st.stop()


st.html("""
<style>
.block-container {max-width:1440px;padding-top:3.6rem;padding-bottom:3rem}
[data-testid="stMetric"],[data-testid="stVerticalBlockBorderWrapper"]{background:#101b2a;border-color:#263548!important;border-radius:16px}
[data-testid="stMetricValue"]{font-weight:620;letter-spacing:-.04em}
[data-testid="stMetricLabel"] p{color:#b4c6dc;font-size:.88rem}
[data-testid="stMetric"]{border-top:2px solid #49d8c4!important}
[data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"]{border-top-color:#ffc379!important}
[data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"]{border-top-color:#a89aff!important}
[data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"]{border-top-color:#ff8295!important}
.stApp h3{font-size:1.15rem;letter-spacing:-.02em;padding-top:.2rem}
.stApp h1{font-size:clamp(1.65rem,3vw,2.25rem);letter-spacing:-.045em;padding:0}
.tm-head{display:flex;align-items:center;gap:12px;flex-wrap:wrap;color:#9db4cc;font-size:14px}
.tm-logo{font-weight:750;letter-spacing:-.04em;color:#edf7ff;font-size:21px}
.tm-tag{margin-left:auto;border-radius:20px;background:#133638;color:#75e5d1;padding:5px 12px;font-size:12px}
.tm-row{display:flex;justify-content:space-between;gap:12px;font-size:14px;margin:9px 0}
.tm-track{height:8px;border-radius:6px;background:#253248;margin-bottom:19px;overflow:hidden}
.tm-track div{height:100%;border-radius:6px}
</style>""")
available = api("/runs")
public = available.get("public_demo", False)
if public:
    provider, run = "local", "example"
else:
    st.sidebar.title("Workspace")
    provider = st.sidebar.selectbox("Explanation", ["local", *available.get("providers", [])])
    if provider != "local":
        st.sidebar.info("Investigate sends timings, status codes, hypothesis and runbook guidance to "
                        + provider + ". No trace IDs or history.")
    run = st.sidebar.selectbox("Checkout run", available["runs"])
    if st.sidebar.button("Refresh measurements"):
        st.session_state.pop("cache", None)
    st.sidebar.markdown("[API reference](http://127.0.0.1:8010/docs)")
if st.session_state.get("cache", (None,))[0] != run:
    st.session_state.pop("report", None)
    st.session_state.pop("focus_report", None)
    st.session_state.cache = (run, api("/runs/" + run))
result = st.session_state.cache[1]
badge = "Read-only demo" if public else "Local workspace"
st.html(f"""<div class="tm-head"><svg width="34" height="34" viewBox="0 0 34 34">
<rect width="34" height="34" rx="10" fill="#4ce0c5"/>
<path d="M5 18h6l4-10 5 18 3-10h6" stroke="#09232a" stroke-width="3" fill="none" stroke-linejoin="round"/>
</svg><span class="tm-logo">TraceMind</span> / ShopFlow <span class="tm-tag">{badge}</span></div>""")
heading, monitor_switch = st.columns([3, 1], vertical_alignment="center")
heading.title("Checkout reliability")
if monitor_switch.toggle("Live monitor · simulated traffic"):
    from investigation.monitor import render as render_monitor
    render_monitor(st, api)
    st.stop()
threshold = result["threshold"]
policy = f"score ≥ {threshold:.2f} or HTTP 5xx" if threshold is not None else "demo rules"
st.caption(f"{'Simulated sample' if run == 'example' else 'Replay ' + run}   ·   {result['mode']}   ·   {policy}   ·   {provider} explanations")
df = pd.DataFrame(result["rows"])
df["Request"] = df.index + 1
df["alert"] = df.alert.astype(bool)
errors = df.http_status.between(500, 599)
a, b, c, d = st.columns(4)
a.metric("Requests", f"{len(df):,}", border=True)
b.metric("Flagged", f"{df.alert.sum():,} · {df.alert.mean():.1%}", border=True)
c.metric("Checkout p95", f"{df.order_ms.quantile(.95):,.0f} ms", border=True)
d.metric("HTTP 5xx", f"{errors.sum():,}", border=True)
overview, traces, queue, chat = st.tabs(["Overview", "Trace investigation", "Runbook search" if public else "Incident queue", "Copilot"])
with overview:
    import altair as alt

    priority = df[df.alert].assign(server=errors).sort_values(["server", "order_ms"], ascending=False)
    if not priority.empty:
        focus = int(priority.index[0])
        row = result["rows"][focus]
        with st.container(border=True):
            summary, action = st.columns([3, 1], vertical_alignment="center")
            signal = "Server error" if errors.iloc[focus] else "Latency alert"
            summary.markdown(f"**{signal}**  ·  Request **#{focus+1}**  ·  HTTP **{row['http_status']}**  ·  {row['order_ms']:.0f} ms")
            summary.caption(f"Inventory {row['inventory_ms']:.1f} ms   ·   Payment {row['payment_ms']:.1f} ms   ·   Server errors prioritized")
            if action.button("Review alert", type="primary", width="stretch"):
                st.session_state.focus_report = api("/investigate", {
                    k:v for k,v in row.items() if k not in ("alert", "score")
                })
            quick = st.session_state.get("focus_report")
            if quick and quick["trace"]["trace_id"] == row["trace_id"]:
                st.markdown("**" + quick["reason"] + "**")
                st.caption(" · ".join(quick["evidence"]))
                st.write(quick["runbook"]["action"])
                st.caption(quick["runbook"]["source"] + "  ·  Local preview")
                render_trace(st, row, focus + 1, "overview_compare")
    else:
        st.success("No flagged requests in this run.")
    left, right = st.columns([2, 1])
    with left.container(border=True):
        st.subheader("Latency by request")
        st.caption("Completion order  /  milliseconds")
        labels = {"order_ms": "Checkout", "inventory_ms": "Inventory", "payment_ms": "Payment"}
        chart_df = df.rename(columns=labels)
        trend = (
            alt.Chart(chart_df[["Request", *labels.values()]])
            .transform_fold(list(labels.values()), as_=["Service", "Latency"])
            .mark_line(strokeWidth=2, point=len(df) <= 30)
            .encode(
                x=alt.X("Request:Q", scale=alt.Scale(zero=False), axis=alt.Axis(tickMinStep=1, format="d", labelOverlap=True)),
                y=alt.Y("Latency:Q", title="ms"),
                color=alt.Color("Service:N", scale=alt.Scale(
                    domain=list(labels.values()), range=["#42DAC4", "#A89AFF", "#FFC379"]
                ), legend=alt.Legend(orient="top", title=None)),
                tooltip=["Request:Q", "Service:N", alt.Tooltip("Latency:Q", format=".1f")],
            ).properties(height=265)
        )
        st.altair_chart(trend, width="stretch")
    with right.container(border=True):
        st.subheader("Service latency")
        st.caption("Median and 95th percentile, in milliseconds")
        ceiling = max(df[list(labels)].quantile(.95).max(), 1)
        for (col, name), color in zip(labels.items(), ["#42DAC4", "#A89AFF", "#FFC379"]):
            values = df[col]
            p95 = values.quantile(.95)
            st.html(f"""<div class="tm-row"><b>{name}</b><span>{values.median():.1f} / <b>{p95:.1f} ms</b></span></div>
            <div class="tm-track"><div style="width:{100*p95/ceiling:.2f}%;background:{color}"></div></div>""")
        st.caption(f"Bars show p95 on a shared 0–{ceiling:.0f} ms scale.")
    with st.container(border=True):
        st.subheader("Alert timeline")
        st.caption("Each bar counts flagged requests in a consecutive group. HTTP errors take priority when both detectors fire.")
        st.html(timeline(df.alert.tolist(), df.http_status.tolist()))
    st.caption("Open Trace investigation to inspect a request and review the recommended checks.")
with traces:
    st.subheader("Request explorer")
    finder, filters = st.columns([3, 1], vertical_alignment="bottom")
    search = finder.text_input("Find a trace", placeholder="Paste a trace ID or prefix").strip()
    flagged = filters.checkbox("Flagged only", value=True)
    subset = df[df.alert] if flagged else df
    subset = subset[subset.trace_id.str.startswith(search)].copy()
    subset["Signal"] = ["HTTP 5xx" if code >= 500 else "Latency" if alert else "Normal"
                        for code, alert in zip(subset.http_status, subset.alert)]
    subset = subset.sort_values(["http_status", "order_ms"], ascending=False)
    if subset.empty:
        st.info(
            "No matching requests. Clear the search or uncheck Flagged only."
        )
    else:
        with st.expander(f"{len(subset):,} matching requests · View model scores"):
            st.dataframe(subset[["Request", "Signal", "http_status", "order_ms", "inventory_ms", "payment_ms", "score", "trace_id"]], hide_index=True, height=190, width="stretch")
        idx = st.selectbox(
            "Inspect a request",
            list(subset.index),
            format_func=lambda i: (
                f"#{i+1}  •  {df.at[i, 'trace_id'][:12]}  •  HTTP {df.at[i, 'http_status']}  •  {df.at[i, 'order_ms']:.0f} ms"
            ),
        )
        render_trace(st, result["rows"][idx], idx + 1, "trace_compare")
        score_value = df.at[idx, "score"]
        if threshold is not None and pd.notna(score_value):
            st.caption(f"Model score {score_value:.3f}  ·  threshold {threshold:.2f}  ·  HTTP {df.at[idx, 'http_status']}")
        payload = {
            k: v for k, v in result["rows"][idx].items() if k not in ("alert", "score")
        }
        if st.button("Investigate trace", type="primary"):
            with st.spinner("Checking spans and searching runbooks…"):
                st.session_state.report = api(
                    "/investigate?provider=" + provider, payload
                )
        report = st.session_state.get("report")
        if (
            report
            and report.get("provider", "local") == provider
            and report["trace"]["trace_id"] == payload["trace_id"]
        ):
            st.subheader(report["reason"])
            st.caption("Hypothesis • " + report["generation"])
            st.write(" · ".join(report["evidence"]))
            with st.container(border=True):
                st.markdown("**Investigation brief**")
                st.text(report["summary"])
            if not public:
                with st.expander(
                    "Related resolved incidents", expanded=bool(report.get("similar"))
                ):
                    if not report.get("similar"):
                        st.caption(
                            "No close same-service matches among the latest 100 resolved incidents."
                        )
                    for match in report.get("similar", []):
                        st.text(f"{match['title']} • similarity {match['similarity']:.2f}")
                        st.caption(match["id"])
            guide = report["runbook"]
            st.markdown("**Next checks**")
            st.write(guide["action"])
            st.write(guide["check"])
            source_panel(guide, "trace_pdf")
            st.download_button(
                "Download evidence", json.dumps(report, indent=2), "trace-report.json"
            )
            if not public and st.button("Confirm and save incident"):
                saved = api("/review", payload)
                st.success("Saved in incident queue • " + saved["id"])
with chat:
    from investigation.copilot import render

    render(st, api, run, provider, result, None if subset.empty else idx)
with queue:
    if public:

        st.subheader("Find a troubleshooting guide")
        st.caption("Search six ShopFlow guides by symptom. Try “stock lookup delayed” or “gateway unavailable”.")
        symptom = st.text_input("Describe a symptom", max_chars=200, placeholder="What happened during checkout?")
        if symptom.strip():
            guide = retrieve(symptom)
            with st.container(border=True):
                st.markdown("**" + guide["title"] + "**")
                st.write(guide["action"])
                st.write(guide["check"])
                source_panel(guide, "search_pdf")
        st.stop()
    st.subheader("Incident history")
    status = st.selectbox("Incident status", ["All", "OPEN", "RESOLVED"])
    tickets = api("/incidents?limit=100" + ("" if status == "All" else "&status=" + status))
    if not tickets["items"]:
        st.info("No incidents in this view. Confirm a trace investigation to save an incident.")
    st.caption(f"{tickets['total']} incidents • most recent 100")
    for item in tickets["items"]:
        with st.expander(
            f"{item['status']}  /  {item['severity']}  /  {item['title']}"
        ):
            st.text(item["description"])
            if item["status"] not in ("RESOLVED", "CLOSED") and st.button(
                "Resolve", key=item["id"]
            ):
                api("/incidents/" + item["id"], {"status": "RESOLVED"}, "PATCH")
                st.rerun()
