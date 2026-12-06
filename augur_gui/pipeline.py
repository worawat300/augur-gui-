"""
Build the sequence of Augur commands from project settings.
No GUI code here, so it can be tested on its own.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from typing import List

from .datacheck import check_dates, read_fasta_ids
from .smartphylo_bridge import RefineOptions, export_command, refine_command

ROOT_MODES = ["best", "least-squares", "min_dev", "oldest", "mid_point", "outgroup"]
COALESCENT_PRESETS = ["opt", "skyline"]

@dataclass
class Step:
    key: str            # ชื่อภายใน เช่น "filter"
    title: str          # ชื่อที่แสดงบนหน้าจอ
    args: List[str]     # คำสั่งเต็ม (argv)
    outputs: List[str] = field(default_factory=list)


@dataclass
class ProjectSettings:
    # ---- ทั่วไป ----
    name: str = "my_build"
    organism: str = "virus"              # "virus" หรือ "bacteria"
    augur_cmd: str = "augur"             # path ของ augur หรือ "augur"
    output_dir: str = ""
    threads: int = 4

    # ---- ไฟล์นำเข้า ----
    sequences: str = ""                  # FASTA (ไวรัส: ลำดับดิบ / แบคทีเรีย: core-genome SNP alignment)
    metadata: str = ""                   # TSV/CSV ที่มีคอลัมน์ id และ date
    metadata_id_column: str = "strain"
    reference: str = ""                  # GenBank (.gb) ของ reference
    exclude_file: str = ""               # รายชื่อ strain ที่จะตัดออก (ไม่บังคับ)
    auspice_config: str = ""             # auspice_config.json (ไม่บังคับ)
    lat_longs: str = ""                  # lat_longs.tsv (ไม่บังคับ)
    colors: str = ""                     # colors.tsv (ไม่บังคับ)
    clades_file: str = ""                # clades.tsv (ไม่บังคับ)

    # ---- กรองตัวอย่าง ----
    run_filter: bool = True
    min_date: str = ""
    max_date: str = ""
    min_length: int = 0
    group_by: str = ""                   # เช่น "country year month"
    sequences_per_group: int = 0
    subsample_max: int = 0

    # ---- alignment (เฉพาะไวรัส) ----
    fill_gaps: bool = True

    # ---- tree ----
    tree_method: str = "iqtree"          # iqtree / fasttree / raxml
    tree_substitution_model: str = ""    # เช่น "GTR" (ว่าง = ค่าเริ่มต้นของ augur)

    # ---- refine ----
    timetree: bool = True
    clock_rate: str = ""                 # ว่าง = ให้ประมาณค่าเอง
    clock_std_dev: str = ""
    root: str = "best"                   # หนึ่งใน ROOT_MODES
    root_outgroup: str = ""              # ชื่อ tip (คั่นด้วยช่องว่าง) เมื่อ root = "outgroup"
    coalescent: str = "opt"              # opt / skyline / ตัวเลข Tc
    date_inference: str = "marginal"     # marginal (มีช่วงความเชื่อมั่น) / joint
    date_confidence: bool = True
    clock_filter_iqd: int = 4            # 0 = ไม่กรอง

    # ---- ancestral / translate ----
    run_ancestral: bool = True
    inference: str = "joint"
    run_translate: bool = True

    # ---- traits ----
    trait_columns: str = "country"       # คั่นด้วยช่องว่าง
    trait_confidence: bool = True

    # ---- export ----
    title: str = ""
    color_by_metadata: str = ""          # คอลัมน์เพิ่มเติมที่ใช้ระบายสี
    geo_resolutions: str = ""            # คอลัมน์ที่แสดงบนแผนที่ เช่น "division country"

    # ---------- helpers ----------
    @staticmethod
    def defaults_for(organism: str) -> "ProjectSettings":
        s = ProjectSettings(organism=organism)
        if organism == "bacteria":
            # แบคทีเรีย: ลำดับที่ใส่มาคือ alignment แล้ว, วันที่มักไม่แน่นอน
            s.timetree = False
            s.run_translate = False
            s.clock_filter_iqd = 0
            s.fill_gaps = False
        return s

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)

    @staticmethod
    def from_json(text: str) -> "ProjectSettings":
        data = json.loads(text)
        known = {f for f in ProjectSettings.__dataclass_fields__}
        s = ProjectSettings(**{k: v for k, v in data.items() if k in known})
        # โปรเจกต์รุ่นเก่า: ช่อง root เคยพิมพ์ชื่อ outgroup ลงไปตรง ๆ
        if s.root and s.root not in ROOT_MODES:
            s.root_outgroup, s.root = s.root, "outgroup"
        return s


def _split(text: str) -> List[str]:
    return [t for t in text.replace(",", " ").split() if t]


def validate_settings(s: ProjectSettings) -> List[str]:
    """Return a list of problems; empty means ready to run."""
    errs = []
    if not s.output_dir:
        errs.append("No output folder selected")
    if not s.sequences or not os.path.isfile(s.sequences):
        errs.append("Sequence file (FASTA) not found")
    if not s.metadata or not os.path.isfile(s.metadata):
        errs.append("Metadata file not found")
    if s.organism == "virus":
        if not s.reference or not os.path.isfile(s.reference):
            errs.append("Virus mode needs a reference GenBank file for alignment")
    if s.run_translate and (not s.reference or not os.path.isfile(s.reference)):
        errs.append("Translation needs a reference GenBank file (or untick translate)")
    for label, path in [("exclude", s.exclude_file), ("auspice config", s.auspice_config),
                        ("lat_longs", s.lat_longs), ("colors", s.colors), ("clades", s.clades_file)]:
        if path and not os.path.isfile(path):
            errs.append(f"{label} file not found: {path}")
    if s.root == "outgroup":
        tips = _split(s.root_outgroup)
        if not tips:
            errs.append("Root is set to 'outgroup' but no outgroup tip name was entered")
        elif s.sequences and os.path.isfile(s.sequences):
            missing = [t for t in tips if t not in set(read_fasta_ids(s.sequences))]
            if missing:
                errs.append("Outgroup tip(s) not found in the sequence file: " + ", ".join(missing))
    if s.timetree:
        errs += _validate_timetree(s)
    return errs


def _is_number(text: str) -> bool:
    try:
        float(text)
        return True
    except ValueError:
        return False


def _validate_timetree(s: ProjectSettings) -> List[str]:
    errs = []
    if s.clock_rate and not _is_number(s.clock_rate):
        errs.append("Clock rate must be a number in substitutions/site/year, e.g. 0.0008 (or leave it empty "
                    "to estimate it from the data)")
    elif s.clock_rate and float(s.clock_rate) <= 0:
        errs.append("Clock rate must be greater than 0")
    if s.clock_std_dev and not s.clock_rate:
        errs.append("Clock std. dev. is only used with a fixed clock rate — enter a clock rate or clear it")
    elif s.clock_std_dev and not _is_number(s.clock_std_dev):
        errs.append("Clock std. dev. must be a number, e.g. 0.0002")
    if not (s.coalescent in COALESCENT_PRESETS or s.coalescent == "const" or _is_number(s.coalescent)):
        errs.append("Coalescent must be 'opt', 'skyline' or a number (the Tc time scale, e.g. 0.5)")
    if s.metadata and os.path.isfile(s.metadata):
        try:
            has_date, bad = check_dates(s.metadata, s.metadata_id_column,
                                        s.sequences if os.path.isfile(s.sequences) else "",
                                        s.exclude_file if os.path.isfile(s.exclude_file) else "")
        except Exception as e:  # noqa: BLE001
            return errs + [f"Couldn't read the metadata to check dates: {e}"]
        if not has_date:
            errs.append("Time tree needs a 'date' column in the metadata. Add one (Metadata builder → "
                        "Standardise dates) or untick 'Enable time tree'.")
        elif bad:
            shown = ", ".join(n or "(no name)" for n in bad[:10]) + (" …" if len(bad) > 10 else "")
            errs.append(f"{len(bad)} sample(s) have a missing or unreadable date: {shown}. "
                        "Use YYYY-MM-DD, YYYY-MM or a decimal year such as 2024.25 "
                        "(unknown parts can be XX, e.g. 2024-03-XX). Fix them, add them to the exclude "
                        "list, or untick 'Enable time tree'.")
    return errs


def refine_options(s: ProjectSettings) -> RefineOptions:
    """Map project settings to smartphylo_bridge.RefineOptions."""
    id_col = ["--metadata-id-columns", s.metadata_id_column] if s.metadata_id_column else []
    root = " ".join(_split(s.root_outgroup)) if s.root == "outgroup" else s.root
    extra = list(id_col)
    if not s.timetree and root:
        # refine_command() adds --root only for a time tree; keep the earlier behaviour of
        # rooting the divergence tree too
        extra += ["--root", *root.split()]
    return RefineOptions(
        timetree=s.timetree,
        root=root or "best",
        coalescent=s.coalescent or "opt",
        date_inference=s.date_inference or "marginal",
        date_confidence=s.date_confidence,
        clock_rate=float(s.clock_rate) if s.clock_rate else None,
        clock_std_dev=float(s.clock_std_dev) if (s.clock_rate and s.clock_std_dev) else None,
        clock_filter_iqd=s.clock_filter_iqd if s.clock_filter_iqd > 0 else None,
        extra=extra,
    )


def build_steps(s: ProjectSettings) -> List[Step]:
    """Turn settings into augur commands."""
    out = os.path.join(s.output_dir, "results")
    auspice_dir = os.path.join(s.output_dir, "auspice")
    A = s.augur_cmd
    p = lambda name: os.path.join(out, name)
    steps: List[Step] = []
    id_col = ["--metadata-id-columns", s.metadata_id_column] if s.metadata_id_column else []

    seqs = s.sequences
    meta = s.metadata

    # 1) index + filter
    if s.run_filter:
        steps.append(Step("index", "Index sequences",
                          [A, "index", "--sequences", seqs, "--output", p("sequence_index.tsv")],
                          [p("sequence_index.tsv")]))
        args = [A, "filter", "--sequences", seqs, "--sequence-index", p("sequence_index.tsv"),
                "--metadata", meta, *id_col,
                "--output-sequences", p("filtered.fasta"),
                "--output-metadata", p("filtered_metadata.tsv")]
        if s.exclude_file:
            args += ["--exclude", s.exclude_file]
        if s.min_date:
            args += ["--min-date", s.min_date]
        if s.max_date:
            args += ["--max-date", s.max_date]
        if s.min_length > 0:
            args += ["--min-length", str(s.min_length)]
        if s.group_by:
            args += ["--group-by", *_split(s.group_by)]
            if s.sequences_per_group > 0:
                args += ["--sequences-per-group", str(s.sequences_per_group)]
            elif s.subsample_max > 0:
                args += ["--subsample-max-sequences", str(s.subsample_max)]
        elif s.subsample_max > 0:
            args += ["--subsample-max-sequences", str(s.subsample_max)]
        steps.append(Step("filter", "Filter samples", args,
                          [p("filtered.fasta"), p("filtered_metadata.tsv")]))
        seqs = p("filtered.fasta")
        meta = p("filtered_metadata.tsv")

    # 2) align (ไวรัส) / ใช้ alignment ที่ให้มา (แบคทีเรีย)
    if s.organism == "virus":
        args = [A, "align", "--sequences", seqs, "--reference-sequence", s.reference,
                "--output", p("aligned.fasta"), "--nthreads", str(s.threads)]
        if s.fill_gaps:
            args.append("--fill-gaps")
        steps.append(Step("align", "Align", args, [p("aligned.fasta")]))
        alignment = p("aligned.fasta")
    else:
        alignment = seqs

    # 3) tree
    args = [A, "tree", "--alignment", alignment, "--output", p("tree_raw.nwk"),
            "--method", s.tree_method, "--nthreads", str(s.threads)]
    if s.tree_substitution_model:
        args += ["--substitution-model", s.tree_substitution_model]
    steps.append(Step("tree", "Build tree", args, [p("tree_raw.nwk")]))

    # 4) refine (TreeTime) — command from smartphylo_bridge.refine_command
    args = refine_command(alignment, p("tree_raw.nwk"), meta, p("tree.nwk"), p("branch_lengths.json"),
                          refine_options(s), augur=A)
    steps.append(Step("refine", "Refine (time tree)" if s.timetree else "Refine (root)", args,
                      [p("tree.nwk"), p("branch_lengths.json")]))
    node_data = [p("branch_lengths.json")]   # carries num_date + confidence into the Auspice JSON

    # 5) ancestral
    if s.run_ancestral:
        steps.append(Step("ancestral", "Ancestral sequences",
                          [A, "ancestral", "--tree", p("tree.nwk"), "--alignment", alignment,
                           "--output-node-data", p("nt_muts.json"), "--inference", s.inference],
                          [p("nt_muts.json")]))
        node_data.append(p("nt_muts.json"))

        # 6) translate
        if s.run_translate and s.reference:
            steps.append(Step("translate", "Translate",
                              [A, "translate", "--tree", p("tree.nwk"),
                               "--ancestral-sequences", p("nt_muts.json"),
                               "--reference-sequence", s.reference,
                               "--output-node-data", p("aa_muts.json")],
                              [p("aa_muts.json")]))
            node_data.append(p("aa_muts.json"))

        # 7) clades
        if s.clades_file:
            muts = [p("nt_muts.json")] + ([p("aa_muts.json")] if s.run_translate and s.reference else [])
            steps.append(Step("clades", "Assign clades",
                              [A, "clades", "--tree", p("tree.nwk"), "--mutations", *muts,
                               "--clades", s.clades_file, "--output-node-data", p("clades.json")],
                              [p("clades.json")]))
            node_data.append(p("clades.json"))

    # 8) traits
    cols = _split(s.trait_columns)
    if cols:
        args = [A, "traits", "--tree", p("tree.nwk"), "--metadata", meta, *id_col,
                "--output-node-data", p("traits.json"), "--columns", *cols]
        if s.trait_confidence:
            args.append("--confidence")
        steps.append(Step("traits", "Infer traits", args, [p("traits.json")]))
        node_data.append(p("traits.json"))

    # 9) export — command from smartphylo_bridge.export_command (refine node-data included above)
    out_json = auspice_json_path(s)
    args = export_command(p("tree.nwk"), meta, node_data, out_json,
                          color_by=_split(s.color_by_metadata) or None,
                          geo=_split(s.geo_resolutions) or None,
                          lat_longs=s.lat_longs or None, title=s.title or None, augur=A)
    args += id_col
    if s.auspice_config:
        args += ["--auspice-config", s.auspice_config]
    if s.colors:
        args += ["--colors", s.colors]
    steps.append(Step("export", "Export for Auspice", args, [out_json]))
    return steps


def auspice_json_path(s: ProjectSettings) -> str:
    return os.path.join(s.output_dir, "auspice", f"{s.name}.json")


def refine_node_data_path(s: ProjectSettings) -> str:
    return os.path.join(s.output_dir, "results", "branch_lengths.json")


def refine_tree_path(s: ProjectSettings) -> str:
    return os.path.join(s.output_dir, "results", "tree.nwk")


def shell_preview(steps: List[Step]) -> str:
    """All commands as a bash script (to rerun or keep as a record)."""
    import shlex
    lines = ["#!/usr/bin/env bash", "set -euo pipefail", ""]
    for st in steps:
        lines.append(f"# {st.title}")
        lines.append(" \\\n    ".join(shlex.quote(a) for a in st.args))
        lines.append("")
    return "\n".join(lines)
