"""Writes SOFTWARE_LIST.html and SOFTWARE_LIST.md into the software folder.

Both files work offline: the HTML opens in any browser, the Markdown in any text editor.
"""
from __future__ import annotations

import html
import os
import re
import time

from .core import LIST_BASENAME, PLATFORMS, guess_version, list_subfolders, load_state, scan_all

STUB_HINT = re.compile(r"(web.?setup|web.?install|online|stub|bootstrap|downloader|netinst)", re.I)


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def build_rows(folder: str, entries: list, subs=()) -> tuple[list, list, list, list, list]:
    files = scan_all(folder, entries, subs)
    by_file = {(sub, rec.get("filename")): rec for sub in ("", *subs)
               for rec in load_state(os.path.join(folder, sub)).values() if isinstance(rec, dict)}
    known, web_only, unknown, paid = [], [], [], []
    for lf in files:
        if lf.entry is None:
            hint = "Looks like a web/stub installer (needs internet)" if STUB_HINT.search(lf.name) else ""
            unknown.append({"file": lf.rel, "size": human_size(lf.size), "hint": hint})
            continue
        e = lf.entry
        rec = by_file.get((lf.sub, lf.name), {})
        is_beta = rec.get("channel") == "beta" or (lf.target is not None and lf.target.channel == "beta")
        row = {
            "name": e.name + (" (beta)" if is_beta else ""), "category": e.category or "Other", "description": e.description,
            "file": lf.rel, "size": human_size(lf.size),
            "platform": ", ".join(PLATFORMS.get(p, p) for p in (lf.target.platforms if lf.target else [])) or "-",
            "version": (rec.get("version") or guess_version(lf.name) or "-") + (" BETA" if is_beta else ""),
            "date": rec.get("downloaded") or time.strftime("%Y-%m-%d", time.localtime(lf.mtime)),
            "homepage": e.homepage, "install": e.install, "note": e.note,
            "opensrc": e.open_source_text,
        }
        (paid if e.paid else known if e.offline else web_only).append(row)
    known.sort(key=lambda r: (r["category"].lower(), r["name"].lower(), r["platform"]))
    folders = [{"name": sf.name, "size": human_size(sf.size), "files": sf.files,
                "what": (f"{sf.entry.name} ({'paid' if sf.entry.paid else sf.entry.open_source_text})"
                         if sf.entry else "")}
               for sf in list_subfolders(folder, entries) if sf.name not in subs]
    return known, web_only, unknown, paid, folders


def write_inventory(folder: str, entries: list, subs=()) -> str:
    known, web_only, unknown, paid, folders = build_rows(folder, entries, subs)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    _write_md(folder, known, web_only, unknown, paid, folders, stamp)
    return _write_html(folder, known, web_only, unknown, paid, folders, stamp)


def _write_md(folder, known, web_only, unknown, paid, folders, stamp):
    out = [f"# Offline software list\n\nFolder: `{folder}`  \nUpdated: {stamp}\n"]
    cat = None
    for r in known:
        if r["category"] != cat:
            cat = r["category"]
            out.append(f"\n## {cat}\n")
        out.append(f"### {r['name']} {r['version'] if r['version'] != '-' else ''}".rstrip())
        out.append(f"{r['description']}\n")
        out.append(f"- File: `{r['file']}` ({r['size']}, {r['platform']})")
        out.append(f"- Open source: {r['opensrc']}")
        if r["install"]:
            out.append(f"- Install: {r['install']}")
        if r["homepage"]:
            out.append(f"- Website: {r['homepage']}")
        out.append("")
    if web_only:
        out.append("\n## Web installers only (these need internet to install)\n")
        for r in web_only:
            out.append(f"- **{r['name']}**: `{r['file']}`. {r['note']}")
    if paid:
        out.append("\n## Paid software (never updated or deleted by this app)\n")
        for r in paid:
            out.append(f"- **{r['name']}**: `{r['file']}` ({r['size']}). {r['description']}")
    if folders:
        out.append("\n## Other subfolders (never scanned, updated or deleted)\n")
        for r in folders:
            out.append(f"- `{r['name']}/`: {r['files']} file(s), {r['size']}" + (f". {r['what']}" if r["what"] else ""))
    if unknown:
        out.append("\n## Not recognized\n\nAdd these to the custom catalog to get descriptions and updates.\n")
        for r in unknown:
            out.append(f"- `{r['file']}` ({r['size']}) {r['hint']}".rstrip())
    path = os.path.join(folder, LIST_BASENAME + ".md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    return path


def _write_html(folder, known, web_only, unknown, paid, folders, stamp):
    e = html.escape

    def link(url):
        return f'<a href="{e(url)}">{e(url)}</a>' if url else ""

    rows = "".join(
        f"<tr><td>{e(r['category'])}</td><td><b>{e(r['name'])}</b><div class=d>{e(r['description'])}"
        f"{'<div class=i>' + e(r['install']) + '</div>' if r['install'] else ''}</div></td>"
        f"<td>{e(r['opensrc'])}</td><td>{e(r['version'])}</td><td>{e(r['platform'])}</td><td><code>{e(r['file'])}</code></td>"
        f"<td>{e(r['size'])}</td><td>{e(r['date'])}</td><td>{link(r['homepage'])}</td></tr>"
        for r in known)
    web = "".join(f"<li><b>{e(r['name'])}</b>: <code>{e(r['file'])}</code>. {e(r['note'])}</li>" for r in web_only)
    paid_h = "".join(f"<li><b>{e(r['name'])}</b>: <code>{e(r['file'])}</code> ({e(r['size'])}). {e(r['description'])}</li>" for r in paid)
    fold = "".join(f"<li><code>{e(r['name'])}/</code>: {r['files']} file(s), {e(r['size'])}"
                   f"{'. ' + e(r['what']) if r['what'] else ''}</li>" for r in folders)
    unk = "".join(f"<li><code>{e(r['file'])}</code> ({e(r['size'])}) <i>{e(r['hint'])}</i></li>" for r in unknown)
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Offline software list</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{{font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;margin:2rem;color:#1d1d1f;background:#fafafa}}
h1{{margin:0 0 .2rem}} .meta{{color:#666;margin-bottom:1rem}}
input{{padding:.5rem .7rem;width:min(420px,100%);font:inherit;border:1px solid #bbb;border-radius:6px}}
table{{border-collapse:collapse;width:100%;margin-top:1rem;background:#fff}}
th,td{{text-align:left;vertical-align:top;padding:.5rem .6rem;border-bottom:1px solid #e5e5e5}}
th{{background:#f0f0f0;position:sticky;top:0}} .d{{color:#444;font-size:.92em;margin-top:.15rem}}
.i{{color:#0a6;font-family:ui-monospace,monospace;font-size:.85em;margin-top:.2rem}}
code{{font-size:.85em;word-break:break-all}} .warn{{background:#fff4e5;border:1px solid #f0c27a;padding:.6rem 1rem;border-radius:6px}}
@media (prefers-color-scheme:dark){{body{{background:#161616;color:#eee}}table{{background:#1f1f1f}}th{{background:#2a2a2a}}
td,th{{border-color:#333}}.d{{color:#bbb}}.warn{{background:#3a2c12;border-color:#7a5a20}}a{{color:#7ab7ff}}}}
</style></head><body>
<h1>Offline software list</h1>
<div class="meta">{e(folder)} &middot; updated {e(stamp)} &middot; {len(known)} installer(s)</div>
<input id="q" placeholder="Filter by name, description or file..." oninput="f()">
<table id="t"><thead><tr><th>Category</th><th>Software</th><th>Open source</th><th>Version</th><th>Platform</th>
<th>File</th><th>Size</th><th>Date</th><th>Website</th></tr></thead><tbody>{rows}</tbody></table>
{'<h2>Web installers only</h2><div class="warn"><p>These need an internet connection to install, so they will not work offline.</p><ul>' + web + '</ul></div>' if web else ''}
{'<h2>Paid software</h2><p>Never updated or deleted by this app.</p><ul>' + paid_h + '</ul>' if paid_h else ''}
{'<h2>Other subfolders</h2><p>Never scanned, updated or deleted. Listed for reference only.</p><ul>' + fold + '</ul>' if fold else ''}
{'<h2>Not recognized</h2><p>Add these to the custom catalog to get descriptions and automatic updates.</p><ul>' + unk + '</ul>' if unk else ''}
<script>function f(){{var q=document.getElementById('q').value.toLowerCase();
document.querySelectorAll('#t tbody tr').forEach(function(r){{r.style.display=r.textContent.toLowerCase().indexOf(q)>-1?'':'none'}})}}</script>
</body></html>"""
    path = os.path.join(folder, LIST_BASENAME + ".html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path
