"""Combine all report-*.json files into one platform × step table (Markdown)."""
import glob
import json
import os
import sys

files = sorted(glob.glob(os.path.join(sys.argv[1], "**", "report-*.json"), recursive=True))
reports = [json.load(open(f, encoding="utf-8")) for f in files]
if not reports:
    print("No reports found — open each job's log to see why.")
    sys.exit(0)
order = []
for r in reports:
    for s in r["steps"]:
        k = (s["mode"], s["step"])
        if k not in order:
            order.append(k)
mark = {True: "✅", False: "❌", None: "⏭️"}
labels = [r["label"] for r in reports]
print("## Phase 0 — platform × step\n")
print("| mode | step | " + " | ".join(labels) + " |")
print("|---|---|" + "---|" * len(labels))
for mode, step in order:
    cells = []
    for r in reports:
        hit = next((s for s in r["steps"] if s["mode"] == mode and s["step"] == step), None)
        cells.append(mark[hit["ok"]] if hit else "–")
    print(f"| {mode} | {step} | " + " | ".join(cells) + " |")
print("\n### Tools found\n")
print("| tool | " + " | ".join(labels) + " |")
print("|---|" + "---|" * len(labels))
for t in ["augur_version", "mafft", "iqtree2", "iqtree", "FastTree", "bash"]:
    print(f"| {t} | " + " | ".join(("✓ " + str(r["tools"].get(t)).split("\\")[-1].split("/")[-1])
                                     if r["tools"].get(t) else "—" for r in reports) + " |")
