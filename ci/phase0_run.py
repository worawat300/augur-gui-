"""
Phase 0 feasibility test: run every Augur step the GUI would run, one by one, and record pass/fail.

Usage:  python ci/phase0_run.py <zika-tutorial dir> <output dir> <label>

Writes <output dir>/report-<label>.json and appends a Markdown table to $GITHUB_STEP_SUMMARY.
Exit code is 0 even when steps fail (the report is the result); 2 only if the script itself breaks.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _s in (sys.stdout, sys.stderr):   # Windows consoles default to cp1252
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
sys.path.insert(0, ROOT)

from smartphylo_build.datacheck import check_inputs          # noqa: E402
from smartphylo_build.pipeline import ProjectSettings, build_steps, validate_settings  # noqa: E402

TOOLS = ["augur", "mafft", "iqtree2", "iqtree", "FastTree", "fasttree", "raxml-ng", "bash"]


def tool_versions() -> dict:
    out = {}
    for t in TOOLS:
        p = shutil.which(t)
        out[t] = p or None
    try:
        cmd = ["augur", "--version"]
        if os.environ.get("AUGUR_GUI_ENGINE") == "wsl":
            from smartphylo_build.engine import wsl_wrap
            cmd = wsl_wrap(cmd)
        out["augur_version"] = subprocess.run(cmd, capture_output=True, text=True, timeout=120).stdout.strip()
    except Exception:  # noqa: BLE001
        out["augur_version"] = None
    return out


def run_steps(mode: str, s: ProjectSettings) -> list:
    results = []
    errs = validate_settings(s)
    if errs:
        return [{"mode": mode, "step": "validate", "ok": False, "seconds": 0, "tail": "; ".join(errs)}]
    failed = False
    for st in build_steps(s):
        if failed:
            results.append({"mode": mode, "step": st.key, "ok": None, "seconds": 0, "tail": "skipped"})
            continue
        os.makedirs(os.path.join(s.output_dir, "results"), exist_ok=True)
        os.makedirs(os.path.join(s.output_dir, "auspice"), exist_ok=True)
        t0 = time.time()
        try:
            args = st.args
            if os.environ.get("AUGUR_GUI_ENGINE") == "wsl":
                from smartphylo_build.engine import wsl_wrap
                args = wsl_wrap(st.args)
            p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=1800)
            ok = p.returncode == 0 and all(os.path.exists(o) for o in st.outputs)
            log = (p.stdout or "") + (p.stderr or "")
        except Exception as e:  # noqa: BLE001
            ok, log = False, f"{type(e).__name__}: {e}"
        tail = "\n".join(log.strip().splitlines()[-25:])
        results.append({"mode": mode, "step": st.key, "ok": ok, "seconds": round(time.time() - t0, 1),
                        "cmd": " ".join(st.args), "tail": tail})
        print(f"[{mode}] {st.key}: {'PASS' if ok else 'FAIL'} ({results[-1]['seconds']}s)", flush=True)
        if not ok:
            print(tail, flush=True)
            failed = True
    return results


def validate_export(json_path: str) -> dict:
    if not os.path.isfile(json_path):
        return {"mode": "virus", "step": "validate-json", "ok": None, "seconds": 0, "tail": "skipped"}
    args = ["augur", "validate", "export-v2", json_path]
    if os.environ.get("AUGUR_GUI_ENGINE") == "wsl":
        from smartphylo_build.engine import wsl_wrap
        args = wsl_wrap(args)
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {"mode": "virus", "step": "validate-json", "ok": p.returncode == 0, "seconds": 0,
            "tail": "\n".join(((p.stdout or "") + (p.stderr or "")).strip().splitlines()[-10:])}


def smartphylo_checks(s: ProjectSettings) -> list:
    """Read the real refine output and build a SmartPhylo page from the real Auspice JSON."""
    from smartphylo_build.pipeline import auspice_json_path, refine_node_data_path, refine_tree_path
    from smartphylo_build.refine_results import read_refine_summary
    from smartphylo_build.resources import smartphylo_path
    from smartphylo_build.smartphylo_bridge import open_in_smartphylo
    res = []
    node = refine_node_data_path(s)
    if os.path.isfile(node):
        try:
            r = read_refine_summary(node, refine_tree_path(s))
            ok = r.timetree and r.clock_rate is not None and r.root_ci is not None
            res.append({"mode": "virus", "step": "refine-summary", "ok": ok, "seconds": 0,
                        "tail": f"clock {r.clock_text()} | root {r.root_text()} ({r.root_name})"})
            print("refine summary:", res[-1]["tail"], flush=True)
        except Exception as e:  # noqa: BLE001
            res.append({"mode": "virus", "step": "refine-summary", "ok": False, "seconds": 0, "tail": repr(e)})
    js = auspice_json_path(s)
    if os.path.isfile(js):
        try:
            with open(js, encoding="utf-8") as fh:
                tree = json.load(fh)["tree"]
            has_ci = "confidence" in tree.get("node_attrs", {}).get("num_date", {})
            page = open_in_smartphylo(smartphylo_path(), js, out_dir=s.output_dir, metadata_file=s.metadata,
                                      open_browser=False)
            res.append({"mode": "virus", "step": "smartphylo-page", "ok": has_ci and page.is_file(), "seconds": 0,
                        "tail": f"num_date confidence in JSON: {has_ci}; page {page.stat().st_size} bytes"})
        except Exception as e:  # noqa: BLE001
            res.append({"mode": "virus", "step": "smartphylo-page", "ok": False, "seconds": 0, "tail": repr(e)})
    return res


def main():
    zika, out, label = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
    os.makedirs(out, exist_ok=True)
    data, cfg = os.path.join(zika, "data"), os.path.join(zika, "config")
    report = {"label": label, "platform": platform.platform(), "python": sys.version.split()[0],
              "tools": tool_versions(), "steps": []}

    # data check (pure Python)
    r = check_inputs(os.path.join(data, "sequences.fasta"), os.path.join(data, "metadata.tsv"), "strain")
    report["steps"].append({"mode": "data", "step": "datacheck", "ok": r.n_matched > 0, "seconds": 0,
                            "tail": r.to_text()})

    # 1) virus mode: full pipeline including align + translate
    v = ProjectSettings.defaults_for("virus")
    v.name, v.output_dir, v.threads = "zika", os.path.join(out, f"{label}-virus"), 2
    v.sequences, v.metadata = os.path.join(data, "sequences.fasta"), os.path.join(data, "metadata.tsv")
    v.reference = os.path.join(cfg, "zika_outgroup.gb")
    v.exclude_file = os.path.join(cfg, "dropped_strains.txt")
    v.auspice_config = os.path.join(cfg, "auspice_config.json")
    v.lat_longs, v.colors = os.path.join(cfg, "lat_longs.tsv"), os.path.join(cfg, "colors.tsv")
    v.group_by, v.sequences_per_group, v.min_date = "country year month", 20, "2012"
    v.trait_columns, v.geo_resolutions = "region country", "region country"
    report["steps"] += run_steps("virus", v)
    report["steps"].append(validate_export(os.path.join(v.output_dir, "auspice", "zika.json")))
    report["steps"] += smartphylo_checks(v)
    for x in report["steps"][-3:]:
        if x["step"] in ("validate-json", "refine-summary", "smartphylo-page"):
            print(f"[virus] {x['step']}: {'PASS' if x['ok'] else 'FAIL' if x['ok'] is False else 'SKIP'} {x['tail'][:300]}",
                  flush=True)

    # 2) bacteria mode: reuse the virus alignment as a ready-made alignment (no align / translate)
    aln = os.path.join(v.output_dir, "results", "aligned.fasta")
    if os.path.isfile(aln):
        b = ProjectSettings.defaults_for("bacteria")
        b.name, b.output_dir, b.threads = "zika_aln", os.path.join(out, f"{label}-bacteria"), 2
        b.sequences, b.metadata = aln, os.path.join(data, "metadata.tsv")
        b.tree_method = "fasttree" if (shutil.which("FastTree") or shutil.which("fasttree")) else "iqtree"
        b.trait_columns = "country"
        report["steps"] += run_steps("bacteria", b)
    else:
        report["steps"].append({"mode": "bacteria", "step": "all", "ok": None, "seconds": 0,
                                "tail": "skipped: no alignment from virus run"})

    with open(os.path.join(out, f"report-{label}.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        mark = {True: "✅", False: "❌", None: "⏭️"}
        lines = [f"### {label}", f"`{report['platform']}` · Python {report['python']} · "
                 f"{report['tools'].get('augur_version')}", "", "| mode | step | result | s |", "|---|---|---|---|"]
        lines += [f"| {x['mode']} | {x['step']} | {mark[x['ok']]} | {x['seconds']} |" for x in report["steps"]]
        fails = [x for x in report["steps"] if x["ok"] is False]
        for x in fails[:3]:
            lines += ["", f"<details><summary>{x['mode']} / {x['step']} output</summary>", "",
                      "```", x["tail"][-3000:], "```", "</details>"]
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        sys.exit(2)
