# OpenPortfolio Kit

A local-first, read-only inventory tool for designers working with scattered visual assets. Turn a directory of project files into a searchable HTML report, machine-readable inventory and an evidence-led case study template.

## Why

Creative work often arrives as hundreds of source files, exports, mockups, fonts and documents. Selecting a portfolio case should start with knowing what exists, without moving or renaming originals or making unsupported claims. This first release makes that inventory repeatable.

## Quick start

Requirements: Python 3.10+ on Linux/macOS; Python 3.12+ on Windows for safe junction handling. No third-party packages; no account or network connection required.

```bash
python openportfolio.py "/path/to/Projects" --out "/path/to/portfolio-audit"
```

On Windows:
```powershell
py -3 openportfolio.py "D:\Portfolio_Workspace\Projects" --out "D:\Portfolio_Workspace\Audit-01"
```

Choose an output directory that does not yet exist and is outside the source directory. Open its `report.html` in a browser.

Options:
- `--duplicates` computes SHA-256 hashes only among files with matching sizes and flags identical content. It never deletes duplicates or considers similar images identical.
- `--previews` embeds small PNG, JPEG, GIF and WebP originals (up to 256 KB each, 8 MB total raw bytes) in the report. Previews can include private image metadata. Off by default.

## Outputs

| File | Purpose |
|---|---|
| report.html | Offline searchable asset groups and file classifications |
| inventory.csv | Spreadsheet-friendly asset list |
| inventory.json | Structured data and scan warnings |
| case-study-template.md | Editable template for role, evidence, decisions, outcomes and permission |

Groups are first-level folders, not automatically verified projects. Classification is extension-based; it cannot tell whether an image is final, original, licensed or suitable for a portfolio. The root's path is omitted from reports; filenames and folder names can still be private. Do not publish confidential inventories.

## Design guarantees

- No writes to the source directory. Output must be a new directory outside it.
- No telemetry or automatic uploads. Reports are generated and viewed locally.
- Symbolic links and Windows junctions are skipped (junction detection on Python 3.12+).
- Reports include readable warnings when files cannot be scanned.
- Spreadsheet formula-like filenames are escaped in CSV; HTML text is escaped.
- No automatic claims about research, authorship, permission or business results.

## Development

```bash
python -m unittest discover -s tests -v
```

## Status

Version 0.1.0 is an early usable release. Adoption, downloads and ecosystem impact have not been independently measured. Contributions and real-world feedback are welcome. Ideas: optional thumbnail generation for large source images, additional design-file formats, richer filtering, and accessible case study export.

License: MIT.
