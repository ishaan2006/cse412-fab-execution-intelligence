"""Small server-side SVG charts, so the app needs no JavaScript libraries or internet."""
from html import escape

PHASE_COLORS = {
    # one data hue: processing (busy) is full teal, moving wafers in and out is its mid tint,
    # transport is the amber, setup a grey step, idle the pale track
    "idle": "#eef1f3", "setup": "#4b5563", "loading": "#8fd0dd", "unloading": "#8fd0dd",
    "transporting": "#d68910", "busy_1": "#0e5a6e", "busy_2": "#0e5a6e", "busy_3": "#0e5a6e",
    "busy_4": "#0e5a6e", "busy_5": "#0e5a6e", "busy_6": "#0e5a6e", "busy": "#0e5a6e",
}
LEGEND = [("busy_1", "Processing (busy, steps 1-6)"), ("loading", "Loading or unloading"),
          ("transporting", "Transporting"), ("setup", "Setup"), ("idle", "Idle")]


def legend_html(keys=None):
    items = LEGEND if keys is None else [x for x in LEGEND if x[0] in keys]
    return "".join(f'<span><i style="background:{PHASE_COLORS[k]}"></i>{v}</span>' for k, v in items)


def utilization_bars(kpis, width=760):
    """One row per machine: busy share in the data hue, other active work in its pale tint, idle as the track."""
    rows = [k for k in kpis if k["events"]]
    if not rows:
        return '<p class="muted">No events in this run.</p>'
    label_w, val_w, row_h, bar_h = 44, 64, 28, 14
    bar_w = width - label_w - val_w
    h = row_h * len(rows)
    out = [f'<svg viewBox="0 0 {width} {h}" class="chart" role="img" aria-label="Utilization by machine" shape-rendering="crispEdges">']
    for i, k in enumerate(rows):
        y = i * row_h + (row_h - bar_h) / 2
        span = float(k["span"]) or 1.0
        busy, other = float(k["busy"]), float(k["other"])
        out.append(f'<text x="0" y="{y + 11}" class="lbl">{escape(k["machine_id"])}</text>')
        out.append(f'<rect x="{label_w}" y="{y}" width="{bar_w}" height="{bar_h}" fill="#eef1f3"/>')
        wb, wo = bar_w * busy / span, bar_w * other / span
        out.append(f'<rect x="{label_w}" y="{y}" width="{wb:.2f}" height="{bar_h}" fill="#0e5a6e">'
                   f'<title>{escape(k["machine_id"])}: busy {busy:,.2f} of {span:,.2f}</title></rect>')
        out.append(f'<rect x="{label_w + wb:.2f}" y="{y}" width="{wo:.2f}" height="{bar_h}" fill="#bfe3ea">'
                   f'<title>{escape(k["machine_id"])}: loading, unloading, transport and setup {other:,.2f}</title></rect>')
        out.append(f'<text x="{width}" y="{y + 11}" text-anchor="end" class="lbl">{100 * busy / span:.2f}%</text>')
    out.append("</svg>")
    return "".join(out)


def gantt(events, machines, t0, t1, width=1000):
    """State timeline: one lane per machine, one rectangle per state interval in [t0, t1]."""
    if t1 <= t0:
        t1 = t0 + 1
    label_w, lane_h, top = 36, 24, 4
    plot_w = width - label_w - 10
    h = top + lane_h * len(machines) + 28
    sx = lambda t: label_w + plot_w * (min(max(t, t0), t1) - t0) / (t1 - t0)
    lane = {m: i for i, m in enumerate(machines)}
    out = [f'<svg viewBox="0 0 {width} {h}" class="chart gantt" role="img" aria-label="Machine state timeline" shape-rendering="crispEdges">']
    for m, i in lane.items():
        y = top + i * lane_h
        out.append(f'<rect x="{label_w}" y="{y}" width="{plot_w}" height="{lane_h - 6}" fill="#eef1f3"/>')
        out.append(f'<text x="0" y="{y + 12}" class="lbl">{escape(m)}</text>')
    for e in events:
        if e["machine_id"] not in lane or e["timestamp_end"] < t0 or e["timestamp_start"] > t1:
            continue
        x0, x1 = round(sx(e["timestamp_start"])), round(sx(e["timestamp_end"]))
        if e["phase"] == "idle":
            continue  # the lane itself is the idle track
        if x1 - x0 < 1:
            x1 = x0 + 1
        y = top + lane[e["machine_id"]] * lane_h
        tip = (f'{e["machine_id"]} {e["phase"]}: {e["timestamp_start"]:,.2f} to {e["timestamp_end"]:,.2f} '
               f'({e["duration"]:,.2f}) event {e["event_id"]}')
        out.append(f'<a href="/events/{e["event_id"]}"><rect x="{x0}" y="{y}" width="{x1 - x0}" '
                   f'height="{lane_h - 6}" fill="{PHASE_COLORS.get(e["phase"], "#999")}"><title>{escape(tip)}</title></rect></a>')
    ay = top + lane_h * len(machines) + 4
    for j in range(6):
        t = t0 + (t1 - t0) * j / 5
        x = sx(t)
        out.append(f'<line x1="{x:.1f}" y1="{ay - 2}" x2="{x:.1f}" y2="{ay + 2}" class="grid"/>')
        anchor = "start" if j == 0 else ("end" if j == 5 else "middle")
        out.append(f'<text x="{x:.1f}" y="{ay + 14}" text-anchor="{anchor}" class="ax">{t:,.0f}</text>')
    out.append("</svg>")
    return "".join(out)


def bar_chart(rows, label_key, value_key, width=760, suffix="", floor=0.0):
    """Simple horizontal bar chart for analytics results."""
    rows = [r for r in rows if r.get(value_key) is not None][:25]
    if not rows:
        return ""
    vmax = max([float(r[value_key]) for r in rows] + [floor]) or 1.0
    label_w, bar_w, row_h = 80, width - 80 - 90, 28
    h = row_h * len(rows)
    out = [f'<svg viewBox="0 0 {width} {h}" class="chart" role="img">']
    for i, r in enumerate(rows):
        y = i * row_h + 6
        v = float(r[value_key])
        w = bar_w * v / vmax
        out.append(f'<text x="0" y="{y + 12}" class="lbl">{escape(str(r[label_key]))}</text>')
        out.append(f'<rect x="{label_w}" y="{y}" width="{max(w, 1):.2f}" height="16" fill="#0e5a6e"/>')
        out.append(f'<text x="{label_w + w + 8:.2f}" y="{y + 12}" class="lbl">{v:,.2f}{suffix}</text>')
    out.append("</svg>")
    return "".join(out)
