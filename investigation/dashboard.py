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
st.caption(
    "Illustrative sample • simulated traces"
    if run == "example"
    else f"ShopFlow V2 • local replay • {run}"
)
df = pd.DataFrame(result["rows"])
a, b, c, d = st.columns(4)
a.metric("Requests", f"{len(df):,}")
b.metric("Flagged requests", result["alerts"])
c.metric("Order p95", f"{df.order_ms.quantile(0.95):.0f} ms")
d.metric("Server errors", int((df.http_status >= 500).sum()))
traces, queue = st.tabs(["Trace investigation", "Incident queue"])
with traces:
    st.caption("Latency in milliseconds by request completion order")
    st.line_chart(
        df[["order_ms", "inventory_ms", "payment_ms"]],
        color=["#5642C9", "#008375", "#D36523"],
        height=220,
    )
    flagged = st.checkbox("Flagged only", value=True)
    subset = df[df.alert] if flagged else df
    if subset.empty:
        st.success(
            "No alerts in this run. Uncheck Flagged only to inspect all requests."
        )
    else:
        st.dataframe(subset, hide_index=True, height=190, width="stretch")
        idx = st.selectbox(
            "Inspect a request",
            list(subset.index),
            format_func=lambda i: (
                f"{df.at[i, 'trace_id'][:12]}  •  HTTP {df.at[i, 'http_status']}  •  {df.at[i, 'order_ms']:.0f} ms"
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
            if st.button("Confirm and save incident"):
                saved = api("/review", payload)
                st.success("Saved in incident queue • " + saved["id"])
with queue:
    tickets = api("/incidents?limit=100")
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
