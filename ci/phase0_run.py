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
from smartphylo_build.runner import run_step  # noqa: E402

TOOLS = ["augur", "mafft", "iqtree3", "iqtree2", "iqtree", "FastTree", "fasttree", "raxml-ng", "epa-ng", "gappa",
         "usher", "faToVcf", "bash"]
WSL = os.environ.get("AUGUR_GUI_ENGINE") == "wsl"
MODES = [m for m in os.environ.get("SMARTPHYLO_MODES", "").split(",") if m]   # empty = all
SKIP_DONE = os.environ.get("SMARTPHYLO_SKIP_DONE") == "1"


def wanted(mode: str) -> bool:
    return not MODES or mode in MODES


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
        print(f"[{mode}] validate: FAIL " + "; ".join(errs), flush=True)
        return [{"mode": mode, "step": "validate", "ok": False, "seconds": 0, "tail": "; ".join(errs)}]
    failed = False
    if not wanted(mode):
        return []
    for st in build_steps(s):
        if SKIP_DONE and st.outputs and all(os.path.exists(o) and os.path.getsize(o) for o in st.outputs):
            continue
        if failed:
            results.append({"mode": mode, "step": st.key, "ok": None, "seconds": 0, "tail": "skipped"})
            continue
        os.makedirs(os.path.join(s.output_dir, "results"), exist_ok=True)
        os.makedirs(os.path.join(s.output_dir, "auspice"), exist_ok=True)
        t0 = time.time()
        print(f"[{mode}] START {st.key}: {' '.join(st.args)[:300]}", flush=True)
        try:
            wrap = None
            if WSL:
                from smartphylo_build.engine import wsl_wrap
                wrap = wsl_wrap
            ok, log = run_step(st, wrap=wrap, timeout=int(os.environ.get("SMARTPHYLO_STEP_TIMEOUT", 600 if WSL else 1800)))
        except Exception as e:  # noqa: BLE001
            ok, log = False, f"{type(e).__name__}: {e}"
        tail = "\n".join(log.strip().splitlines()[-25:])
        results.append({"mode": mode, "step": st.key, "ok": ok, "seconds": round(time.time() - t0, 1),
                        "cmd": " ".join(st.args), "tail": tail})
        if st.func is not None and ok:
            print(f"[{mode}] {st.key}: {log.strip()[:300]}", flush=True)
        print(f"[{mode}] {st.key}: {'PASS' if ok else 'FAIL'} ({results[-1]['seconds']}s)", flush=True)
        if not ok:
            print(tail, flush=True)
            failed = True
    return results


def validate_export(json_path: str, mode: str = "virus") -> dict:
    if not os.path.isfile(json_path):
        return {"mode": mode, "step": "validate-json", "ok": None, "seconds": 0, "tail": "skipped"}
    args = ["augur", "validate", "export-v2", json_path]
    if os.environ.get("AUGUR_GUI_ENGINE") == "wsl":
        from smartphylo_build.engine import wsl_wrap
        args = wsl_wrap(args)
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {"mode": mode, "step": "validate-json", "ok": p.returncode == 0, "seconds": 0,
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


def _check(mode: str, name: str, ok: bool, tail: str) -> dict:
    print(f"[{mode}] {name}: {'PASS' if ok else 'FAIL'} {tail[:300]}", flush=True)
    return {"mode": mode, "step": name, "ok": bool(ok), "seconds": 0, "tail": tail}


def _json_attrs(path: str) -> dict:
    """attribute name → number of nodes carrying it, in an Auspice JSON."""
    cnt: dict = {}
    with open(path, encoding="utf-8") as fh:
        stack = [json.load(fh)["tree"]]
    while stack:
        n = stack.pop()
        for k in n.get("node_attrs", {}):
            cnt[k] = cnt.get(k, 0) + 1
        stack.extend(n.get("children", []))
    return cnt


def new_workflows(v: ProjectSettings, out: str, label: str, data: str) -> list:
    from smartphylo_build import newick, tasks
    from smartphylo_build.pipeline import auspice_json_path, iqtree_report_path, view_paths
    res = []
    aln = os.path.join(v.output_dir, "results", "aligned.fasta")
    raw = os.path.join(v.output_dir, "results", "filtered.fasta")
    recs = list(tasks.read_fasta(aln))
    held = [n for n, _ in recs[-3:]]                     # three samples become the "new" ones
    base = os.path.join(out, f"{label}-wf")
    os.makedirs(base, exist_ok=True)
    old_aln = os.path.join(base, "old_aligned.fasta")
    tasks.write_fasta(old_aln, recs[:-3])
    new_raw = os.path.join(base, "new_raw.fasta")
    tasks.write_fasta(new_raw, [(n, q) for n, q in tasks.read_fasta(raw) if n in held])

    # IQ-TREE only, raw input (MAFFT --auto), with outgroup
    q = ProjectSettings(workflow="iqtree", name="iq_raw", output_dir=os.path.join(base, "iq_raw"), threads=2,
                        sequences=raw, iq_outgroup=next(tasks.read_fasta(raw))[0])
    res += run_steps("iqtree-raw", q)
    rep = tasks.read_iqtree_report(iqtree_report_path(q))
    res.append(_check("iqtree-raw", "report", "model" in rep and "logl" in rep, json.dumps(rep)[:200]))

    # IQ-TREE only on the old samples (aligned) → the "existing tree" with SH-aLRT/UFBoot
    q = ProjectSettings(workflow="iqtree", name="old", output_dir=os.path.join(base, "iq_old"), threads=2,
                        sequences=old_aln, iq_aligned=True, iq_model="GTR+G")
    res += run_steps("iqtree-aln", q)
    old_tree = view_paths(q)[0]
    if not os.path.isfile(old_tree):
        return res + [_check("existing", "all", False, "no existing tree")]
    labels = [nd.name for nd in newick.read(old_tree).walk() if not nd.is_tip() and nd.name]
    res.append(_check("iqtree-aln", "support-labels", len(labels) > 5 and "/" in labels[0], ", ".join(labels[:5])))

    meta = os.path.join(data, "metadata.tsv")
    engines = ["iqtree", "epa-ng"] + ([] if os.environ.get("SMARTPHYLO_SKIP_USHER") == "1" else ["usher"])
    for engine in engines:
        e = ProjectSettings(workflow="existing", existing_mode="add", name=f"add_{engine}",
                            output_dir=os.path.join(base, f"add_{engine}"), threads=2,
                            existing_tree=old_tree, existing_alignment=old_aln, new_sequences=new_raw,
                            placement=engine, metadata=meta)
        mode = f"add-{engine}"
        res += run_steps(mode, e)
        vt = view_paths(e)[0]
        if os.path.isfile(vt):
            tips = newick.tip_names(vt)
            marked = open(vt, encoding="utf-8").read().count('new_sample="new"')
            res.append(_check(mode, "new-samples", set(held) <= set(tips) and marked == 3 and
                              len(tips) == len(recs), f"{len(tips)} tips, {marked} marked new"))
            if engine == "epa-ng":
                nd = json.load(open(os.path.join(e.output_dir, "results", "new_samples.json")))["nodes"]
                res.append(_check(mode, "lwr", all("placement_lwr" in nd[h] for h in held),
                                  str({h: nd[h].get("placement_lwr") for h in held})))

    # add (IQ-TREE, fixed) and continue with time tree, traits and map; support values kept
    e = ProjectSettings.defaults_for("virus")
    e.workflow, e.existing_mode, e.name = "existing", "add", "add_dated"
    e.output_dir, e.threads, e.reference = os.path.join(base, "add_dated"), 2, v.reference
    e.existing_tree, e.existing_alignment, e.new_sequences, e.metadata = old_tree, old_aln, new_raw, meta
    e.continue_dating, e.keep_support, e.trait_columns = True, True, "country"
    e.iq_model = "GTR+G"
    res += run_steps("add-dated", e)
    js = auspice_json_path(e)
    res.append(validate_export(js, "add-dated"))
    if os.path.isfile(js):
        a = _json_attrs(js)
        res.append(_check("add-dated", "json-attrs", a.get("new_sample", 0) >= len(recs) - 5 and a.get("ufboot", 0) > 5
                          and a.get("sh_alrt", 0) > 5 and a.get("num_date", 0) > 0,
                          json.dumps({k: a.get(k) for k in ("new_sample", "ufboot", "sh_alrt", "num_date")})))

    # re-analyse the existing tree (no rebuilding), support values carried over
    r = ProjectSettings.defaults_for("virus")
    r.workflow, r.existing_mode, r.name = "existing", "reanalyse", "reanalyse"
    r.output_dir, r.threads, r.reference = os.path.join(base, "reanalyse"), 2, v.reference
    r.existing_tree, r.existing_alignment, r.metadata = old_tree, old_aln, meta
    r.keep_support, r.trait_columns = True, "country"
    res += run_steps("reanalyse", r)
    js = auspice_json_path(r)
    res.append(validate_export(js, "reanalyse"))
    if os.path.isfile(js):
        a = _json_attrs(js)
        res.append(_check("reanalyse", "json-attrs", a.get("ufboot", 0) > 5 and a.get("num_date", 0) > 0,
                          json.dumps({k: a.get(k) for k in ("ufboot", "sh_alrt", "num_date")})))

    # Nextstrain pipeline with IQ-TREE support values
    k = ProjectSettings.defaults_for("bacteria")
    k.name, k.output_dir, k.threads = "aug_support", os.path.join(base, "aug_support"), 2
    k.sequences, k.metadata, k.keep_support, k.trait_columns = aln, meta, True, "country"
    k.iq_model = "GTR+G"
    res += run_steps("augur-support", k)
    js = auspice_json_path(k)
    if os.path.isfile(js):
        a = _json_attrs(js)
        res.append(_check("augur-support", "json-attrs", a.get("ufboot", 0) > 5,
                          json.dumps({x: a.get(x) for x in ("ufboot", "sh_alrt")})))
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

    # 3) the new workflows: IQ-TREE only, existing tree (add with each engine, re-analyse)
    if os.path.isfile(aln) and (os.name != "nt" or WSL):      # native Windows lacks EPA-ng / UShER
        report["steps"] += new_workflows(v, out, label, data)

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
