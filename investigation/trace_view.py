"""Visualize measured durations without inventing span timestamps or statuses."""
from math import isfinite

STYLE = """
<style>
.tm-path{container-type:inline-size;font-variant-numeric:tabular-nums;color:#e8f1fb}
.tm-graph{display:grid;grid-template-columns:42% 14% 44%;align-items:center;row-gap:14px;padding:12px 0}
.tm-service{background:#142339;border:1px solid #34465b;border-left:4px solid var(--ink);border-radius:11px;padding:12px 14px;min-width:0}
.tm-service:first-child{grid-row:1/3}
.tm-service b,.tm-service small,.tm-service strong{display:block}
.tm-service b{font-size:14px;color:var(--ink)}
.tm-service small{font-size:12px;color:#b7c9df}
.tm-service strong{font-size:20px;font-weight:600;letter-spacing:-.4px;margin:3px 0}
.tm-service .tm-bad{color:#ff94a4;font-weight:650}
.tm-links{grid-column:2;grid-row:1/3;align-self:stretch;position:relative}
.tm-links:before,.tm-links:after{content:"";position:absolute;border-color:#7291af;border-style:solid}
.tm-links:before{top:50%;width:45%;border-width:1px 0 0}
.tm-links:after{top:24%;bottom:24%;left:45%;right:0;border-width:1px 0 1px 1px;border-radius:7px 0 0 7px}
.tm-line{display:grid;grid-template-columns:104px 1fr 86px;align-items:center;gap:10px;font-size:13px;padding:9px 0}
.tm-line>span:last-child{text-align:right}
.tm-rail{background:repeating-linear-gradient(to right,#33455b 0 1px,#1a293c 1px 25%);border-radius:5px;overflow:hidden}
.tm-bar{height:17px;background:var(--ink);border-radius:4px}
.tm-scale{display:flex;justify-content:space-between;color:#b6c7dd;font-size:11px}
.tm-path details{border-top:1px solid #2b3d53}
.tm-path summary{cursor:pointer;list-style:none}
.tm-path summary:hover,.tm-path summary:focus-visible{background:#17263a}
.tm-path summary b:before{content:"› ";color:#90adca}
.tm-path details[open] summary b:before{content:"⌄ "}
.tm-note{font-size:13px;color:#bbcee5;padding:0 6px 10px}
@container(max-width:390px){
.tm-line{grid-template-columns:85px 1fr 65px;gap:5px;font-size:11px}
.tm-service{padding:8px}.tm-service strong{font-size:16px}.tm-service small{font-size:11px}
.tm-service b{font-size:12px}.tm-scale span:nth-child(even){display:none}}
</style>"""


def breakdown(row):
    total, inv, pay = (float(row[k]) for k in ("order_ms", "inventory_ms", "payment_ms"))
    if not all(isfinite(x) and x >= 0 for x in (total, inv, pay)):
        raise ValueError("Durations must be finite and nonnegative")
    residual = round(total - inv - pay, 9)
    return total, inv, pay, residual


def node(label, ms, code, color):
    badge = "Status unavailable" if code is None else f"HTTP {int(code)}"
    style = "tm-bad" if code is not None and int(code) >= 400 else ""
    return (f'<div class="tm-service" style="--ink:{color}"><b>{label}</b>'
            f'<strong>{ms:,.1f} ms</strong><small class="{style}">{badge}</small></div>')


def dependency_map(row):
    total, inv, pay, _ = breakdown(row)
    return ('<div class="tm-path"><div class="tm-graph">'
            + node("Checkout", total, row["http_status"], "#42dac4")
            + '<div class="tm-links"></div>'
            + node("1 · Inventory", inv, None, "#bba6ff")
            + node("2 · Payment", pay, row.get("payment_status"), "#ffc379")
            + '</div></div>')


def waterfall(row, compare=False):
    total, inv, pay, residual = breakdown(row)
    compare = compare or residual < 0
    scale = max(total, inv, pay) or 1
    lanes = [
        ("Checkout", 0, total, "#42dac4", "End-to-end duration. This includes both child calls."),
        ("Inventory", 0, inv, "#a89aff", "First downstream call in ShopFlow."),
        ("Payment", 0 if compare else inv, pay, "#ffc379", "Second downstream call in ShopFlow."),
    ]
    if residual > 0:
        lanes.append(("Other", 0 if compare else inv + pay, residual, "#8fa6c2",
                      "Time outside the two measured calls. It may occur before, between or after them."))
    ticks = "".join(f"<span>{scale*i/4:.1f}</span>" for i in range(5))
    html = f'<div class="tm-path"><div class="tm-line"><span>Time (ms)</span><div class="tm-scale">{ticks}</div><span>Duration</span></div>'
    for label, offset, ms, color, hint in lanes:
        share = f"{ms / total:.1%} of checkout. " if total and residual >= 0 else ""
        html += f"""<details><summary><div class="tm-line"><b>{label}</b>
        <div class="tm-rail"><div class="tm-bar" style="--ink:{color};margin-left:{100*offset/scale:.5f}%;width:{100*ms/scale:.5f}%"></div></div>
        <span>{ms:,.1f} ms</span></div></summary><div class="tm-note">{share}{hint}</div></details>"""
    return html + "</div>"


def render_trace(st, row, number, key):
    total, inv, pay, residual = breakdown(row)
    st.html(STYLE)
    left, right = st.columns([4, 6])
    with left.container(border=True):
        st.subheader(f"Service map · #{number}")
        st.caption("Checkout calls Inventory first, then Payment.")
        st.html(dependency_map(row))
    with right.container(border=True):
        st.subheader("Trace waterfall")
        if residual < 0:
            st.warning("Child durations exceed checkout. Showing separate durations only.")
            compare = True
        else:
            compare = st.toggle("Align starts to compare durations", key=key)
        st.html(waterfall(row, compare))
        st.caption(("Bars aligned for length comparison." if compare else
                    "Estimated layout from durations. Exact start times are unavailable.") +
                   " Expand a row for details.")
