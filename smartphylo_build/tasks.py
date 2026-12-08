"""
Small steps that SmartPhylo Build runs itself (in Python) between the external tools:
joining alignments, picking out the new samples, preparing the EPA-ng model, collecting
the UShER tree, marking new samples for SmartPhylo View and reading IQ-TREE reports.

Standard library only.
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
from typing import Dict, Iterator, List, Optional, Tuple

from .datacheck import _open, read_metadata
from . import newick


# ------------------------------------------------------------------ FASTA
def read_fasta(path: str) -> Iterator[Tuple[str, str]]:
    name, seq = None, []
    with _open(path) as fh:
        for line in fh:
            line = line.rstrip("\r\n")
            if line.startswith(">"):
                if name is not None:
                    yield name, "".join(seq)
                name, seq = (line[1:].strip().split() or [""])[0], []
            elif name is not None:
                seq.append(line.strip())
    if name is not None:
        yield name, "".join(seq)


def write_fasta(path: str, records) -> int:
    k = 0
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for name, seq in records:
            fh.write(f">{name}\n")
            for i in range(0, len(seq), 80):
                fh.write(seq[i:i + 80] + "\n")
            k += 1
    return k


def concat_alignments(existing: str, new: str, out: str) -> str:
    """Join an existing alignment and already-aligned new sequences (same length required)."""
    old = list(read_fasta(existing))
    add = list(read_fasta(new))
    if not old or not add:
        raise ValueError("One of the alignments is empty")
    L = len(old[0][1])
    bad = [n for n, s in old + add if len(s) != L]
    if bad:
        raise ValueError(f"Sequences must all be {L} columns long to join the alignments; different length: "
                         + ", ".join(bad[:10]) + (" …" if len(bad) > 10 else "")
                         + ". Choose 'raw' so MAFFT aligns the new sequences instead.")
    dup = sorted({n for n, _ in old} & {n for n, _ in add})
    if dup:
        raise ValueError("These names are already in the existing alignment: " + ", ".join(dup[:10]))
    n = write_fasta(out, old + add)
    return f"Joined {len(old)} + {len(add)} sequences → {out} ({n} sequences, {L} columns)"


def extract_records(src: str, names_from: str, out: str) -> str:
    """Write the sequences of src whose names appear in the FASTA names_from (e.g. new samples)."""
    want = {n for n, _ in read_fasta(names_from)}
    recs = [(n, s) for n, s in read_fasta(src) if n in want]
    if not recs:
        raise ValueError(f"None of the sequences in {os.path.basename(names_from)} were found in {src}")
    write_fasta(out, recs)
    return f"Wrote {len(recs)} aligned new sequences → {out}"


# ------------------------------------------------------------------ IQ-TREE
def read_iqtree_report(path: str) -> Dict[str, object]:
    """Best model, log-likelihood and model parameters from an IQ-TREE .iqtree report."""
    res: Dict[str, object] = {}
    if not os.path.isfile(path):
        return res
    text = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r"Best-fit model according to \w+:\s*(\S+)", text) or re.search(r"Model of substitution:\s*(\S+)", text)
    if m:
        res["model"] = m.group(1)
    m = re.search(r"Log-likelihood of the tree:\s*(-?[\d.]+)", text)
    if m:
        res["logl"] = float(m.group(1))
    rates = {}
    for a, b, v in re.findall(r"^\s*([ACGT])-([ACGT]):\s*([\d.eE+-]+)\s*$", text, re.M):
        rates[a + b] = float(v)
    if rates:
        res["rates"] = rates
    freqs = {}
    for a, v in re.findall(r"^\s*pi\(([ACGT])\)\s*=\s*([\d.eE+-]+)", text, re.M):
        freqs[a] = float(v)
    if freqs:
        res["freqs"] = freqs
    m = re.search(r"Gamma shape alpha:\s*([\d.eE+-]+)", text)
    if m:
        res["alpha"] = float(m.group(1))
    return res


def epa_model_file(iqtree_report: str, out: str, alignment: str = "") -> str:
    """Write the GTR+G model estimated by IQ-TREE as a RAxML-ng .bestModel line, which EPA-ng reads
    (e.g. GTR{1/2/1/1/2/1}+FU{0.25/0.25/0.25/0.25}+G4m{0.5}, noname = 1-10769)."""
    r = read_iqtree_report(iqtree_report)
    rates, freqs, alpha = r.get("rates"), r.get("freqs"), r.get("alpha")
    order = ["AC", "AG", "AT", "CG", "CT", "GT"]
    if isinstance(rates, dict) and all(k in rates for k in order):
        model = "GTR{" + "/".join(f"{rates[k]:.6g}" for k in order) + "}"
        if isinstance(freqs, dict) and all(k in freqs for k in "ACGT"):
            model += "+FU{" + "/".join(f"{freqs[k]:.6g}" for k in "ACGT") + "}"
        if alpha:
            model += "+G4m{" + f"{alpha:.6g}" + "}"
        note = "estimated by IQ-TREE"
    else:
        model, note = "GTR+G", "IQ-TREE parameters not found; EPA-ng will use GTR+G"
    length = 0
    if alignment and os.path.isfile(alignment):
        length = len(next(read_fasta(alignment), ("", ""))[1])
    line = model + (f", noname = 1-{length}" if length else "")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(line + "\n")
    return f"EPA-ng model ({note}): {line}"


# ------------------------------------------------------------------ UShER
def collect_usher_tree(outdir: str, out: str) -> str:
    for name in ("uncondensed-final-tree.nh", "final-tree.nh"):
        p = os.path.join(outdir, name)
        if os.path.isfile(p):
            shutil.copyfile(p, out)
            return f"UShER tree: {name} → {out}"
    found = [f for f in os.listdir(outdir)] if os.path.isdir(outdir) else []
    raise FileNotFoundError(f"UShER didn't write a final tree in {outdir} (found: {', '.join(found) or 'nothing'})")


# ------------------------------------------------------------------ placement results
def read_jplace_lwr(jplace: str) -> Dict[str, float]:
    """Best placement weight ratio (LWR) for each query sequence in an EPA-ng .jplace file."""
    with open(jplace, encoding="utf-8") as fh:
        j = json.load(fh)
    fields = j.get("fields", [])
    try:
        k = fields.index("like_weight_ratio")
    except ValueError:
        return {}
    res: Dict[str, float] = {}
    for pl in j.get("placements", []):
        best = max((p[k] for p in pl.get("p", [])), default=None)
        names = [x if isinstance(x, str) else x[0] for x in pl.get("n", pl.get("nm", []))]
        for nm in names:
            if best is not None:
                res[nm] = round(float(best), 4)
    return res


def mark_new_samples(existing_tree: str, final_tree: str, view_tree: str, node_data: str,
                     jplace: str = "", metadata: str = "", id_column: str = "strain",
                     view_metadata: str = "") -> str:
    """Find the samples that were added, then write
    - view_tree: the final tree with [&new_sample="new"] on new tips (opened in SmartPhylo View),
    - node_data: an Augur node-data JSON (new_sample, placement_lwr) for the Auspice JSON,
    - view_metadata: the user's metadata plus a new_sample column (when metadata is given)."""
    old = set(newick.tip_names(existing_tree))
    tips = newick.tip_names(final_tree)
    new = [t for t in tips if t not in old]
    lwr = read_jplace_lwr(jplace) if jplace and os.path.isfile(jplace) else {}
    attrs: Dict[str, Dict[str, object]] = {}
    for t in tips:
        a: Dict[str, object] = {"new_sample": "new" if t not in old else "existing"}
        if t in lwr:
            a["placement_lwr"] = lwr[t]
        attrs[t] = a
    newick.annotate_tips(final_tree, view_tree, {t: attrs[t] for t in new})
    with open(node_data, "w", encoding="utf-8") as fh:
        json.dump({"nodes": attrs}, fh, indent=1)
    msg = f"{len(new)} new sample(s) placed on a tree of {len(tips)} tips"
    if lwr:
        vals = sorted(lwr.values())
        msg += f"; placement LWR median {vals[len(vals) // 2]:.2f}, lowest {vals[0]:.2f}"
    if metadata and view_metadata and os.path.isfile(metadata):
        cols, rows = read_metadata(metadata)
        idc = id_column if id_column in cols else cols[0]
        seen = set()
        for r in rows:
            r["new_sample"] = "new" if r.get(idc) in new else "existing"
            if r.get(idc) in lwr:
                r["placement_lwr"] = str(lwr[r[idc]])
            seen.add(r.get(idc))
        for t in tips:
            if t not in seen:
                rows.append({idc: t, "new_sample": attrs[t]["new_sample"],
                             "placement_lwr": str(lwr.get(t, ""))})
        out_cols = cols + [c for c in ("new_sample", "placement_lwr") if c not in cols]
        with open(view_metadata, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, out_cols, delimiter="\t", extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    return msg


def placement_summary(node_data: str) -> str:
    if not os.path.isfile(node_data):
        return ""
    with open(node_data, encoding="utf-8") as fh:
        nodes = json.load(fh).get("nodes", {})
    new = [v for v in nodes.values() if v.get("new_sample") == "new"]
    lwr = sorted(v["placement_lwr"] for v in new if "placement_lwr" in v)
    s = f"{len(new)} new sample(s) on {len(nodes)} tips"
    if lwr:
        s += f" · LWR median {lwr[len(lwr) // 2]:.2f}, lowest {lwr[0]:.2f}"
    return s
