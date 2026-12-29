"""Create a small, explicitly synthetic corpus for trying the CLI."""
import argparse
from pathlib import Path
import base64

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path)
args = parser.parse_args()
root = args.directory
root.mkdir(parents=True, exist_ok=False)
for name, content in {
    "Sample Packaging/brief.md": "# Synthetic demo\nCreate a visual identity for a fictional tea range.\n",
    "Sample Packaging/notes.txt": "Example notes, not real project evidence.\n",
    "Sample Poster/brief.md": "# Synthetic demo\nDesign an imaginary community event poster.\n",
    "Sample Poster/notes.txt": "Example notes, not real project evidence.\n",
}.items():
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
pixel = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR5sAAAAASUVORK5CYII=")
(root/"Sample Poster"/"sample.png").write_bytes(pixel)
print(f"Created synthetic example in {root}.")
