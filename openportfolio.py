"""OpenPortfolio Kit: read-only design asset inventories."""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import html
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

VERSION = "0.1.0"
GROUPS = {
    "Image": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".tif", ".tiff", ".avif", ".heic", ".bmp"},
    "Design source": {".ai", ".psd", ".psb", ".indd", ".fig", ".sketch", ".afdesign", ".afphoto", ".cdr", ".xcf", ".blend", ".svg", ".eps"},
    "Document": {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".md", ".txt", ".rtf"},
    "Video": {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"},
    "Audio": {".mp3", ".wav", ".m4a", ".ogg", ".flac"},
    "Support": {".ttf", ".otf", ".woff", ".woff2", ".ico", ".zip", ".rar", ".7z"},
}
MIME = {".png":"image/png", ".jpg":"image/jpeg", ".jpeg":"image/jpeg",
        ".gif":"image/gif", ".webp":"image/webp"}
EXCLUDED = {".git", ".svn", "node_modules", "__pycache__", ".venv", ".DS_Store"}


def category(suffix: str) -> str:
    return next((label for label, extensions in GROUPS.items() if suffix in extensions), "Other")


def is_link(path: Path) -> bool:
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def scan(root: Path) -> tuple[list[dict], list[str]]:
    """Scan metadata only. Never follow symlinks or Windows junctions."""
    if os.name == "nt" and sys.version_info < (3, 12):
        raise ValueError("Python 3.12 or newer is required on Windows to skip junctions safely.")
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Input must be a directory.")
    records, warnings = [], []

    def error(exc):
        location = Path(exc.filename or root)
        warnings.append(f"Could not read: {location.name}")

    for folder, dirs, names in os.walk(root, topdown=True, followlinks=False, onerror=error):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED and not is_link(base / d))
        for name in sorted(names):
            path = base / name
            if name in EXCLUDED or is_link(path):
                continue
            try:
                if not path.is_file():
                    continue
                stat = path.stat()
                rel = path.relative_to(root)
                ext = path.suffix.lower()
                records.append({"path": rel.as_posix(),
                                "project": rel.parts[0] if len(rel.parts) > 1 else "(root)",
                                "type": category(ext), "extension": ext or "(none)",
                                "bytes": stat.st_size, "duplicate_group": ""})
            except OSError:
                warnings.append(f"Could not read: {path.relative_to(root).as_posix()}")
    records.sort(key=lambda item: item["path"])
    return records, warnings


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def mark_duplicates(root: Path, records: list[dict], warnings: list[str]) -> None:
    sizes = defaultdict(list)
    for record in records:
        sizes[record["bytes"]].append(record)
    groups = defaultdict(list)
    for same_size in sizes.values():
        if len(same_size) < 2:
            continue
        for record in same_size:
            path = root / record["path"]
            try:
                if is_link(path) or not inside(path.resolve(strict=True), root):
                    continue
                before = path.stat()
                fingerprint = digest(path)
                after = path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or before.st_size != record["bytes"]:
                    warnings.append(f"Changed during scan: {record['path']}")
                    continue
                groups[(before.st_size, fingerprint)].append(record)
            except OSError:
                warnings.append(f"Could not hash: {record['path']}")
    number = 0
    for matching in sorted(groups.values(), key=lambda r: r[0]["path"]):
        if len(matching) > 1:
            number += 1
            for record in matching:
                record["duplicate_group"] = f"D{number:04d}"


def safe_csv(value):
    # Prevent spreadsheet formula evaluation when opening filenames in a CSV.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + value
    return value


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return str(size)


def optional_preview(root: Path, record: dict, remaining: int) -> tuple[str, int]:
    ext = record["extension"]
    if ext not in MIME or not 0 < record["bytes"] <= min(256_000, remaining):
        return "", 0
    path = root / record["path"]
    try:
        if is_link(path) or not inside(path.resolve(strict=True), root):
            return "", 0
        with path.open("rb") as stream:
            data = stream.read(min(256_000, remaining) + 1)
        if len(data) != record["bytes"]:
            return "", 0
        valid = {
            ".png": data.startswith(b"\x89PNG\r\n\x1a\n"),
            ".jpg": data.startswith(b"\xff\xd8\xff"),
            ".jpeg": data.startswith(b"\xff\xd8\xff"),
            ".gif": data.startswith((b"GIF87a", b"GIF89a")),
            ".webp": data.startswith(b"RIFF") and data[8:12] == b"WEBP",
        }
        if not valid[ext]:
            return "", 0
        encoded = base64.b64encode(data).decode("ascii")
        return f'<img loading="lazy" alt="" src="data:{MIME[ext]};base64,{encoded}">', len(data)
    except OSError:
        return "", 0


def generate_html(root: Path, records: list[dict], warnings: list[str], previews: bool) -> str:
    esc = html.escape
    by_project = defaultdict(list)
    for row in records:
        by_project[row["project"]].append(row)
    cards = []
    budget = 8_000_000
    for project, rows in sorted(by_project.items()):
        counts = Counter(row["type"] for row in rows)
        tags = "".join(f'<span class="tag">{esc(label)} · {count}</span>' for label, count in sorted(counts.items()))
        lines = []
        for row in rows:
            preview, used = optional_preview(root, row, budget) if previews else ("", 0)
            budget -= used
            duplicate = f' · {esc(row["duplicate_group"])}' if row["duplicate_group"] else ""
            lines.append(f'<li data-type="{esc(row["type"], quote=True)}">{preview}<div><strong>{esc(row["path"])}</strong>'
                         f'<small>{esc(row["type"])} · {human_size(row["bytes"])}{duplicate}</small></div></li>')
        cards.append(f'<section class="project"><details open><summary><div><h2>{esc(project)}</h2>'
                     f'<p>{len(rows)} files · {human_size(sum(row["bytes"] for row in rows))}</p></div></summary>'
                     f'<div class="tags">{tags}</div><ul>{"".join(lines)}</ul></details></section>')
    counts = Counter(item["type"] for item in records)
    options = "".join(f'<option>{esc(label)}</option>' for label in sorted(counts))
    warning_block = ""
    if warnings:
        warning_block = '<aside><b>Scan warnings</b><ul>' + "".join(f'<li>{esc(w)}</li>' for w in warnings) + '</ul></aside>'
    duplicate_count = len({i["duplicate_group"] for i in records if i["duplicate_group"]})
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<title>OpenPortfolio Kit · Asset audit</title><style>
*{{box-sizing:border-box}} body{{margin:0;background:#f5f3ef;color:#272724;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1050px;margin:auto;padding:36px 22px 64px}} header{{border-bottom:1px solid #c9c6bf;padding-bottom:30px}}
.kicker{{font-size:.75rem;letter-spacing:.15em;text-transform:uppercase;color:#625f55;font-weight:700}} h1{{font-size:clamp(2.5rem,6vw,5rem);line-height:1;letter-spacing:-.065em;margin:14px 0}} h2{{margin:0;overflow-wrap:anywhere}}
p{{margin:6px 0}} .stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:22px 0}}
.stat,.project,aside{{background:white;border:1px solid #dedad0;border-radius:14px;padding:20px}} .stat b{{display:block;font-size:1.65rem}}
.controls{{display:flex;flex-wrap:wrap;gap:12px;align-items:end;margin:22px 0}} label{{display:grid;gap:5px;font-size:.85rem;font-weight:700}} input,select{{font:inherit;border:1px solid #777;border-radius:8px;padding:10px;background:white;color:#272724}} input{{width:min(45vw,350px)}} .project{{margin:12px 0}}
summary{{cursor:pointer}} summary div{{display:inline-block;vertical-align:middle}} .tags{{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0}} .tag{{font-size:.8rem;background:#eeeae3;padding:4px 8px;border-radius:7px}} ul{{list-style:none;padding:0;margin:0}} li{{border-top:1px solid #eee;padding:12px 0;display:flex;gap:12px;align-items:center}} li div{{min-width:0}} li strong{{display:block;overflow-wrap:anywhere;font-weight:600}} small{{display:block;color:#605b53}} img{{width:90px;height:70px;object-fit:contain;background:#eee;border-radius:6px;flex:none}} [hidden]{{display:none!important}} :focus-visible{{outline:3px solid #086fa1;outline-offset:3px}} footer{{margin-top:30px;font-size:.85rem;color:#605b53}}
</style></head><body><main><header><p class="kicker">OpenPortfolio Kit / v{VERSION}</p><h1>Your work,<br>in view.</h1><p>Read-only inventory · Local report. One group per top-level directory.</p></header>
<div class="stats"><div class="stat"><b>{len(by_project)}</b>Groups</div><div class="stat"><b>{len(records)}</b>Files</div><div class="stat"><b>{human_size(sum(r["bytes"] for r in records))}</b>Total size</div><div class="stat"><b>{duplicate_count}</b>Exact duplicate groups</div></div>
<div class="controls"><label>Search filenames<input id="query" type="search" placeholder="Packaging, logo, PDF…"></label><label>Asset type<select id="type"><option value="">All types</option>{options}</select></label><p id="matches" aria-live="polite">{len(records)} matching files</p></div>
{warning_block}{"".join(cards)}<footer>Classification uses file extensions, not authorship or quality. Duplicate flags are informational; no original files were modified. Keep this report private if the scanned file names or previews are confidential.</footer></main>
<script>
const q=document.getElementById('query'),t=document.getElementById('type'),m=document.getElementById('matches');
function filter(){{let n=0;for(const p of document.querySelectorAll('.project')){{let count=0;for(const item of p.querySelectorAll('li[data-type]')){{const show=(!q.value||item.textContent.toLowerCase().includes(q.value.toLowerCase()))&&(!t.value||item.dataset.type===t.value);item.hidden=!show;if(show)count++;}}p.hidden=count===0;n+=count;}}m.textContent=n+' matching files';}}
q.addEventListener('input',filter);t.addEventListener('change',filter);
</script></body></html>"""


CASE_TEMPLATE = """# [Project title]

## Context and brief
- Client or context:
- Audience:
- What was asked for:
- Constraints:

## My role and evidence
- What I personally created:
- Existing work or collaborator contributions:
- Source asset paths (private notes):
- Permission to show publicly: Unconfirmed

## Design decisions
1. Decision:
   - Evidence available at the time:
   - Alternative considered:
   - Why I chose this:
2. Decision:
   - Evidence:
   - Why:

## Deliverables
- List final outputs with exact source references.
- Select a hero visual and full artwork views.

## Outcome
- Verified result:
- Launch, metrics or feedback (if confirmed):
- Unknowns: Do not invent research, credit, or impact.

## Private review
- [ ] Attribution verified
- [ ] Confidential material excluded
- [ ] Original assets preserved
- [ ] Final presentation approved
"""


def run(root: Path, output: Path, duplicates=False, previews=False) -> tuple[int, int]:
    root = root.resolve(strict=True)
    output = output.resolve()
    if inside(output, root):
        raise ValueError("Output must be outside the source directory to protect originals.")
    if output.exists():
        raise FileExistsError("Output directory already exists; choose a fresh path.")
    records, warnings = scan(root)
    if duplicates:
        mark_duplicates(root, records, warnings)
    html_doc = generate_html(root, records, warnings, previews)
    output.mkdir(parents=True, exist_ok=False)
    fields = ["path", "project", "type", "extension", "bytes", "duplicate_group"]
    with (output / "inventory.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k:safe_csv(v) for k,v in row.items()} for row in records)
    summary = {"version": VERSION, "file_count": len(records),
               "group_count": len({r["project"] for r in records}),
               "total_bytes": sum(r["bytes"] for r in records),
               "duplicate_check": duplicates, "warnings": warnings, "files": records}
    (output / "inventory.json").write_text(json.dumps(summary, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    (output / "report.html").write_text(html_doc, encoding="utf-8", errors="backslashreplace")
    (output / "case-study-template.md").write_text(CASE_TEMPLATE, encoding="utf-8")
    return len(records), len(warnings)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("source", type=Path, help="Existing design assets folder (read-only)")
    parser.add_argument("--out", type=Path, required=True, help="New directory outside source")
    parser.add_argument("--duplicates", action="store_true", help="Hash same-sized files to flag exact duplicates")
    parser.add_argument("--previews", action="store_true", help="Embed small raster images in private HTML (may retain metadata)")
    args = parser.parse_args(argv)
    try:
        count, warnings = run(args.source, args.out, args.duplicates, args.previews)
    except (OSError, ValueError) as exc:
        print(f"OpenPortfolio Kit: {exc}", file=sys.stderr)
        return 1
    print(f"Inventoried {count} files · {warnings} warnings\nOpen {args.out / 'report.html'} in a browser.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
