"""Render count-proportional bars from numeric request data only."""


def timeline(alerts, statuses):
    n = len(alerts)
    if n != len(statuses):
        raise ValueError("Each alert needs one HTTP status")
    size = max(1, (n + 49) // 50)
    groups = []
    for i in range(0, n, size):
        end = min(i + size, n)
        errors = latency = 0
        for j in range(i, end):
            if 500 <= statuses[j] <= 599:
                errors += 1
            elif alerts[j]:
                latency += 1
        groups.append((i + 1, end, errors, latency))
    peak = max((e + l for _, _, e, l in groups), default=0)
    if not peak:
        return "<p>No alerts in this run.</p>"
    bars = []
    for start, end, errors, latency in groups:
        label = str(start) if start == end else f"{start}–{end}"
        total = errors + latency
        title = f"Request {label} · HTTP 5xx {errors} · Latency {latency}"
        bars.append(f"""
        <div style="flex:1;min-width:{42 if size > 1 else 24}px;text-align:center;font-size:12px"
             role="img" aria-label="{title}" title="{title}">
          <div style="height:144px;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;border-bottom:1px solid #708198">
            <strong>{total or ''}</strong>
            <div style="width:60%;max-width:40px;background:#ff8295;height:{112*errors/peak}px"></div>
            <div style="width:60%;max-width:40px;background:#ffc379;height:{112*latency/peak}px"></div>
          </div>
          <div style="padding:6px 0">{start}</div>
        </div>""")
    return (
        f'<div><span style="color:#ff8295">●</span> HTTP 5xx ({sum(g[2] for g in groups)})'
        f' &nbsp; <span style="color:#ffc379">●</span> Latency ({sum(g[3] for g in groups)})</div>'
        '<div style="display:flex;overflow-x:auto;width:100%">' + "".join(bars) + "</div>"
        + ("Request number" if size == 1 else f"First request in each group of up to {size}")
    )
