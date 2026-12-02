"""Build the static GitHub Pages demo from the real app.

Renders a fixed set of read-only views for three sample runs with Flask's test
client, rewrites every link to a flat .html file, and writes the site to
site/ (or the folder given as the first argument). Links to views that were
not rendered are marked so the demo script can explain them.

    PGDATABASE=cse412_team27 python tools/build_pages.py [out_dir]
"""
import json
import re
import shutil
import sys
from html import unescape
from pathlib import Path
from urllib.parse import parse_qsl, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from app import app  # noqa: E402
from db import query  # noqa: E402

SAMPLE_RUNS = ["12-18-6-1541", "27-0-9-1496", "0-6-0-235"]
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "site")


def slug(url):
    """App URL -> flat file name. Mirrors slug() in app/static/demo.js."""
    parts = urlsplit(url)
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", parts.path.strip("/")) or "index"
    params = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                    if v != "" and not (k == "page" and v == "1"))
    q = [re.sub(r"[^A-Za-z0-9._-]+", "-", f"{k}-{v}") for k, v in params]
    return base + ("--" + "--".join(q) if q else "") + ".html"


def seed_urls():
    urls = ["/", "/runs", "/machines", "/events", "/buffers", "/schema", "/assistant",
            "/tools?tool=kpi", "/tools?tool=schema", "/tools?tool=sql",
            "/buffers?min_tokens=3"]
    urls += [f"/analytics?q=q{i}" for i in range(1, 6)]
    # the same views as the request forms submit them, for each sample run
    urls += [f"/analytics?q=q4&top_n={n}" for n in range(1, 7)]
    urls += ["/analytics?q=q3&run_filter=&threshold=2.1", "/analytics?q=q5&run_filter=&min_tokens=3"]
    for r in SAMPLE_RUNS:
        urls += [f"/analytics?q=q1&run_id={r}",
                 f"/analytics?q=q2&run_id={r}&machines=c1&machines=c2",
                 f"/analytics?q=q2&run_id={r}&machines=a1&machines=a2&machines=b1&machines=b2&machines=c1&machines=c2"
                 "&machines=d1&machines=d2&machines=e1&machines=e2&machines=f1&machines=g1",
                 f"/analytics?q=q3&run_filter={r}&threshold=2.1",
                 f"/analytics?q=q5&run_filter={r}&min_tokens=3"]
    for r in SAMPLE_RUNS:
        urls += [f"/?run={r}", f"/runs/{r}", f"/runs/{r}?t0=0&t1=5000",
                 f"/events?run={r}", f"/buffers?run={r}"]
        for m in ("a1", "c1", "c2", "d1", "e2"):
            urls.append(f"/events?run={r}&machine={m}")
        for p in ("busy", "idle", "loading", "unloading", "transporting", "setup"):
            urls.append(f"/events?run={r}&phase={p}")
    for m in ("a1", "a2", "b1", "b2", "c1", "c2", "d1", "d2", "e1", "e2", "f1", "g1"):
        urls.append(f"/events?machine={m}")
    # every state of the sample runs gets its own page (about 2,900), so each timeline
    # block and table row in those runs opens; plus event 126, the user manual's example
    ids = query("SELECT event_id FROM machine_state_events WHERE run_id = ANY(%s)", (SAMPLE_RUNS,))
    urls += [f"/events/{r['event_id']}" for r in ids] + ["/events/125", "/events/126", "/events/127"]
    return urls


def rewrite(html, page_url, rendered):
    def fix(m):
        attr, val = m.group(1), unescape(m.group(2))
        if val.startswith(("http://", "https://", "mailto:", "#", "javascript:", "data:")):
            return m.group(0)
        if val.startswith("/static/"):
            return f'{attr}="{val[1:]}"'
        target = urljoin("http://x" + page_url, val)[len("http://x"):]
        name = slug(target)
        if attr == "action":
            return f'action="{name}" data-path="{urlsplit(target).path}"'
        if name in rendered:
            return f'{attr}="{name}"'
        return f'{attr}="{name}" data-missing="1"'
    html = re.sub(r'\b(href|src|action)="([^"]*)"', fix, html)
    # forms without an action submit to the page itself: tell the demo script which view that is
    html = re.sub(r'<form(?![^>]*\baction=)', f'<form data-path="{urlsplit(page_url).path}"', html)
    html = html.replace("this.form.submit()", "this.form.requestSubmit()")
    return html


def main():
    app.config["STATIC_DEMO"] = True
    client = app.test_client()
    urls = list(dict.fromkeys(seed_urls()))
    rendered, pages = set(), {}
    for u in urls:
        r = client.get(u)
        if r.status_code == 200:
            pages[u] = r.get_data(as_text=True)
            rendered.add(slug(u))
    # pagers: also render page 2+ of the event and buffer lists already included
    for u, html in list(pages.items()):
        for extra in re.findall(r'href="(\?[^"]*page=\d+)"', html):
            t = urljoin("http://x" + u, unescape(extra))[len("http://x"):]
            if slug(t) not in rendered and len(pages) < 6000 and re.search(r"page=[2-4]\b", t):
                r = client.get(t)
                if r.status_code == 200:
                    pages[t] = r.get_data(as_text=True)
                    rendered.add(slug(t))
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "static").mkdir(parents=True)
    shutil.copytree(ROOT / "app" / "static", OUT / "static", dirs_exist_ok=True)
    for u, html in pages.items():
        (OUT / slug(u)).write_text(rewrite(html, u, rendered), encoding="utf-8")
    (OUT / "pages.json").write_text(json.dumps(sorted(rendered)))
    (OUT / ".nojekyll").write_text("")
    print(f"wrote {len(pages)} pages to {OUT}")


if __name__ == "__main__":
    main()
