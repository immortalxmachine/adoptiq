"""Run the pipeline, capture its REAL stdout, and render it as a terminal-style PNG.

    python scripts/render_terminal.py   ->  docs/screenshots/06-pipeline-run.png
The text in the image is exactly what `python -m adoptiq.pipeline --regenerate` printed.
"""
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
cmd = [sys.executable, "-m", "adoptiq.pipeline", "--regenerate"]
out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True).stdout
text = "$ python -m adoptiq.pipeline --regenerate\n" + out.rstrip()
lines = text.splitlines()

fig = plt.figure(figsize=(13, 0.19 * len(lines) + 0.4))
fig.patch.set_facecolor("#1e1e1e")
fig.text(0.01, 0.99, text, family="monospace", fontsize=9, color="#d4d4d4", va="top")
dest = ROOT / "docs" / "screenshots" / "06-pipeline-run.png"
fig.savefig(dest, dpi=90, facecolor=fig.get_facecolor())
print("saved", dest)
