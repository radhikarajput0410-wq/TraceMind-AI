import json

import httpx
import pandas as pd
import streamlit as st

st.set_page_config(page_title="TraceMind • Operations", page_icon="🔎", layout="wide")
BASE = "http://127.0.0.1:8010/api/v1"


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


st.sidebar.title("TraceMind")
st.sidebar.caption("SHOPFLOW  /  OPERATIONS")
available = api("/runs")
public = available.get("public_demo", False)
if public:
    st.sidebar.info("Read-only demo · sample traces and local explanations only")
provider = st.sidebar.selectbox(
    "Explanation", ["local", *available.get("providers", [])]
)
if provider != "local":
    st.sidebar.info(
        "Investigate sends timings, status codes, hypothesis and a runbook to "
        + provider
        + ". No trace IDs or history."
    )
run = st.sidebar.selectbox("Checkout run", available["runs"])
if st.sidebar.button("Refresh measurements"):
    st.session_state.pop("cache", None)
if st.session_state.get("cache", (None,))[0] != run:
    st.session_state.cache = (run, api("/runs/" + run))
result = st.session_state.cache[1]
st.sidebar.markdown("**Detector**")
st.sidebar.write(result["mode"])
if result["threshold"] is None:
    st.sidebar.warning("No trained bundle found. Showing rule-based alerts.")
else:
    st.sidebar.caption(f"Alert threshold {result['threshold']:.2f} or HTTP 5xx")
st.sidebar.markdown("[API reference](http://127.0.0.1:8010/docs)")
st.title("Checkout reliability")
st.caption(f"{result['mode']}  ·  {provider} explanations")
st.caption(
    "Illustrative sample • simulated traces"
    if run == "example"
    else f"ShopFlow V2 • local replay • {run}"
)
df = pd.DataFrame(result["rows"])
df["Request"] = df.index + 1
df["alert"] = df.alert.astype(bool)
errors = df.http_status.between(500, 599)
a, b, c, d = st.columns(4)
a.metric("Requests", f"{len(df):,}", border=True)
b.metric("Flagged", f"{df.alert.sum():,} · {df.alert.mean():.1%}", border=True)
c.metric("Checkout p95", f"{df.order_ms.quantile(.95):,.0f} ms", border=True)
d.metric("HTTP 5xx", f"{errors.sum():,}", border=True)
overview, traces, queue = st.tabs(["Overview", "Trace investigation", "Incident queue"])
with overview:
    import altair as alt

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
        st.caption("p50 and p95 in milliseconds")
        for col, name in labels.items():
            values = df[col]
            st.markdown(f"**{name}**  ·  p50 {values.median():.1f}  /  p95 {values.quantile(.95):.1f}")
            st.progress(float(values.quantile(.95) / max(df[list(labels)].max().max(), 1)))
        st.caption("Bars show p95 relative to the largest observed latency.")
    with st.container(border=True):
        st.subheader("Alert timeline")
        st.caption("Each bar counts flagged requests in a consecutive group. HTTP errors take priority when both detectors fire.")
        size = max(1, (len(df) + 49) // 50)
        counts = pd.DataFrame({
            "First request": (df.index // size) * size + 1,
            "HTTP 5xx": errors.astype(int),
            "Latency": (df.alert & ~errors).astype(int),
        }).groupby("First request").sum().reset_index()
        bars = alt.Chart(counts).transform_fold(["HTTP 5xx", "Latency"], as_=["Signal", "Alerts"]).mark_bar().encode(
            x=alt.X("First request:O", title=f"First request in each group of {size}", axis=alt.Axis(labelAngle=0, labelOverlap=True)),
            y=alt.Y("Alerts:Q", axis=alt.Axis(tickMinStep=1)),
            color=alt.Color("Signal:N", scale=alt.Scale(domain=["HTTP 5xx", "Latency"], range=["#FF8295", "#FFC379"]), legend=alt.Legend(orient="top", title=None)),
            tooltip=["First request:O", "Signal:N", "Alerts:Q"],
        ).properties(height=130)
        st.altair_chart(bars, width="stretch")
    st.caption("Open Trace investigation to inspect a request and review the recommended checks.")
with traces:
    st.subheader("Request explorer")
    search = st.text_input("Find a trace", placeholder="Paste a trace ID or prefix").strip()
    flagged = st.checkbox("Flagged only", value=True)
    subset = df[df.alert] if flagged else df
    subset = subset[subset.trace_id.str.startswith(search)]
    if subset.empty:
        st.success(
            "No matching requests. Clear the search or uncheck Flagged only."
        )
    else:
        st.caption(f"{len(subset):,} matching requests")
        st.dataframe(subset[["Request", "http_status", "order_ms", "inventory_ms", "payment_ms", "score", "trace_id"]], hide_index=True, height=190, width="stretch")
        idx = st.selectbox(
            "Inspect a request",
            list(subset.index),
            format_func=lambda i: (
                f"#{i+1}  •  {df.at[i, 'trace_id'][:12]}  •  HTTP {df.at[i, 'http_status']}  •  {df.at[i, 'order_ms']:.0f} ms"
            ),
        )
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
            st.write(
                "Runbook", report["runbook"]["id"], "—", report["runbook"]["action"]
            )
            st.download_button(
                "Download evidence", json.dumps(report, indent=2), "trace-report.json"
            )
            if not public and st.button("Confirm and save incident"):
                saved = api("/review", payload)
                st.success("Saved in incident queue • " + saved["id"])
with queue:
    if public:
        st.info("Incident history is private. Run TraceMind locally to save and resolve incidents.")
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
