"""
Build the sequence of Augur commands from project settings.
No GUI code here, so it can be tested on its own.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from typing import Callable, List, Optional

from .datacheck import check_dates, read_fasta_ids
from .smartphylo_bridge import RefineOptions, export_command, refine_command
from . import newick, tasks

ROOT_MODES = ["best", "least-squares", "min_dev", "oldest", "mid_point", "outgroup"]
COALESCENT_PRESETS = ["opt", "skyline"]
WORKFLOWS = ["augur", "iqtree", "existing"]
EXISTING_MODES = ["add", "reanalyse"]
PLACEMENT_ENGINES = ["iqtree", "epa-ng", "usher"]
UFBOOT_REPS = 1000          # ค่าเริ่มต้น; IQ-TREE ต้องการ UFBoot อย่างน้อย 1000
ALRT_REPS = 1000
MODEL_AUTO = "Auto (ModelFinder)"


def iqtree_model(text: str) -> str:
    """Model text from the GUI → IQ-TREE -m value: 'Auto (ModelFinder)', 'auto', 'MFP' or empty → MFP."""
    t = (text or "").strip()
    return "MFP" if not t or t.lower().startswith(("auto", "mfp")) else t

@dataclass
class Step:
    key: str            # ชื่อภายใน เช่น "filter"
    title: str          # ชื่อที่แสดงบนหน้าจอ
    args: List[str]     # คำสั่งเต็ม (argv); args[0] เป็นชื่อเครื่องมือ (augur, mafft, iqtree, ...)
    outputs: List[str] = field(default_factory=list)
    stdout: str = ""    # เขียน stdout ลงไฟล์นี้ (เช่น mafft)
    func: Optional[Callable[[], str]] = None   # ขั้นตอนที่โปรแกรมทำเองใน Python (ไม่เรียกเครื่องมือภายนอก)


@dataclass
class ProjectSettings:
    # ---- ทั่วไป ----
    name: str = "my_build"
    workflow: str = "augur"              # augur / iqtree / existing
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

    # ---- IQ-TREE (โหมด IQ-TREE only, การวางตัวอย่างด้วย IQ-TREE และ support values) ----
    iq_aligned: bool = False             # ลำดับที่ใส่มาจัดเรียงแล้ว (ไม่ต้องใช้ MAFFT)
    iq_model: str = MODEL_AUTO           # Auto = ModelFinder เลือกให้ (-m MFP)
    iq_ufboot: bool = True               # UFBoot
    iq_ufboot_reps: int = UFBOOT_REPS
    iq_alrt: bool = True                 # SH-aLRT
    iq_alrt_reps: int = ALRT_REPS
    iq_outgroup: str = ""
    keep_support: bool = False           # Nextstrain pipeline: สร้าง tree ด้วย IQ-TREE โดยตรงและเก็บ support ไว้

    # ---- existing tree ----
    existing_mode: str = "add"           # add / reanalyse
    existing_tree: str = ""
    existing_alignment: str = ""
    new_sequences: str = ""
    new_aligned: bool = False
    add_keep: str = "fixed"              # fixed (-g) / start (-t)
    placement: str = "iqtree"            # iqtree / epa-ng / usher
    usher_reference: str = ""            # ชื่อลำดับอ้างอิงสำหรับ faToVcf (ว่าง = ลำดับแรก)
    continue_dating: bool = False        # ต่อด้วย time tree, traits และแผนที่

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
            s.iq_aligned = True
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
        if s.workflow not in WORKFLOWS:
            s.workflow = "augur"
        return s

    def uses_augur_tail(self) -> bool:
        """True when refine → … → export runs (a time tree / traits / map is made)."""
        if self.workflow == "augur":
            return True
        if self.workflow == "existing":
            return self.existing_mode == "reanalyse" or self.continue_dating
        return False


def _split(text: str) -> List[str]:
    return [t for t in text.replace(",", " ").split() if t]


def _isfile(path: str) -> bool:
    return bool(path) and os.path.isfile(path)


def validate_settings(s: ProjectSettings) -> List[str]:
    """Return a list of problems; empty means ready to run."""
    errs = []
    if not s.output_dir:
        errs.append("No output folder selected")
    if s.workflow == "iqtree":
        errs += _validate_iqtree(s)
    elif s.workflow == "existing":
        errs += _validate_existing(s)
    else:
        errs += _validate_augur(s)
    for label, path in [("exclude", s.exclude_file), ("auspice config", s.auspice_config),
                        ("lat_longs", s.lat_longs), ("colors", s.colors), ("clades", s.clades_file)]:
        if path and not os.path.isfile(path):
            errs.append(f"{label} file not found: {path}")
    return errs


def _validate_tail(s: ProjectSettings, ids: Optional[List[str]]) -> List[str]:
    """Checks for refine → export (time tree, traits, map). ids = sample names in the tree, if known."""
    errs = []
    if not _isfile(s.metadata):
        errs.append("Metadata file not found (needed for the time tree, traits and map)")
    if s.run_translate and not _isfile(s.reference):
        errs.append("Translation needs a reference GenBank file (or untick translate)")
    if s.root == "outgroup":
        tips = _split(s.root_outgroup)
        if not tips:
            errs.append("Root is set to 'outgroup' but no outgroup tip name was entered")
        elif ids is not None:
            missing = [t for t in tips if t not in set(ids)]
            if missing:
                errs.append("Outgroup tip(s) not found in the sequence file: " + ", ".join(missing))
    if s.timetree:
        errs += _validate_timetree(s)
    return errs


def _validate_support(s: ProjectSettings) -> List[str]:
    errs = []
    if s.iq_ufboot and int(s.iq_ufboot_reps or 0) < UFBOOT_REPS:
        errs.append(f"UFBoot needs at least {UFBOOT_REPS} replicates (an IQ-TREE requirement)")
    if s.iq_alrt and int(s.iq_alrt_reps or 0) < 1:
        errs.append("SH-aLRT needs at least 1 replicate")
    return errs


def _validate_augur(s: ProjectSettings) -> List[str]:
    errs = []
    if not _isfile(s.sequences):
        errs.append("Sequence file (FASTA) not found")
    if s.organism == "virus" and not _isfile(s.reference):
        errs.append("Virus mode needs a reference GenBank file for alignment")
    if s.keep_support and s.tree_method == "iqtree":
        if not (s.iq_ufboot or s.iq_alrt):
            errs.append("'Keep support values' needs UFBoot or SH-aLRT ticked")
        errs += _validate_support(s)
    errs += _validate_tail(s, read_fasta_ids(s.sequences) if _isfile(s.sequences) else None)
    return errs


def _validate_iqtree(s: ProjectSettings) -> List[str]:
    errs = []
    if not _isfile(s.sequences):
        errs.append("Sequence file (FASTA) not found")
        return errs
    ids = read_fasta_ids(s.sequences)
    if len(ids) < 4:
        errs.append("IQ-TREE needs at least 4 sequences")
    dup = sorted({i for i in ids if ids.count(i) > 1}) if len(ids) < 20000 else []
    if dup:
        errs.append("Duplicate sequence names: " + ", ".join(dup[:10]))
    out = _split(s.iq_outgroup)
    missing = [t for t in out if t not in set(ids)]
    if missing:
        errs.append("Outgroup not found in the sequences: " + ", ".join(missing))
    errs += _validate_support(s)
    if s.metadata and not os.path.isfile(s.metadata):
        errs.append(f"Metadata file not found: {s.metadata}")
    return errs


def _validate_existing(s: ProjectSettings) -> List[str]:
    errs = []
    tips: List[str] = []
    if not _isfile(s.existing_tree):
        errs.append("Existing tree file not found")
    else:
        try:
            tips = newick.tip_names(s.existing_tree)
        except (ValueError, OSError) as e:
            errs.append(f"Couldn't read the existing tree: {e}")
    if not _isfile(s.existing_alignment):
        errs.append("The alignment of the existing tree was not found")
    elif tips:
        aln = set(read_fasta_ids(s.existing_alignment))
        missing = [t for t in tips if t not in aln]
        if missing:
            errs.append(f"{len(missing)} tip(s) of the tree are not in its alignment: " + ", ".join(missing[:10])
                        + (" …" if len(missing) > 10 else "") + ". Tip names must match the alignment exactly.")
    ids = list(tips)
    if s.existing_mode == "add":
        if not _isfile(s.new_sequences):
            errs.append("New sequences file not found")
        else:
            new = read_fasta_ids(s.new_sequences)
            if not new:
                errs.append("The new sequences file has no sequences")
            clash = sorted(set(new) & set(tips))
            if clash:
                errs.append("These new sequences are already in the tree (rename or remove them): "
                            + ", ".join(clash[:10]))
            ids += new
        if s.placement not in PLACEMENT_ENGINES:
            errs.append(f"Unknown placement engine: {s.placement}")
        if s.placement == "usher" and s.usher_reference and tips and s.usher_reference not in set(tips):
            errs.append(f"UShER reference '{s.usher_reference}' is not a tip of the existing tree")
        if s.placement == "iqtree":
            errs += _validate_support(s)
    if s.uses_augur_tail():
        errs += _validate_tail(s, ids or None)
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
            fasta = s.sequences if s.workflow == "augur" and os.path.isfile(s.sequences) else ""
            has_date, bad = check_dates(s.metadata, s.metadata_id_column, fasta,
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


def _threads(s: ProjectSettings) -> str:
    """CPU threads for IQ-TREE / EPA-ng / UShER: IQ-TREE 3 refuses more threads than CPU cores."""
    return str(max(1, min(s.threads, os.cpu_count() or 1)))


def _iqtree_args(s: ProjectSettings, alignment: str, prefix: str, model: str = "",
                 support: bool = True) -> List[str]:
    args = ["iqtree", "-s", alignment, "-m", iqtree_model(model or s.iq_model)]
    if support and s.iq_ufboot:
        args += ["-B", str(max(UFBOOT_REPS, int(s.iq_ufboot_reps or UFBOOT_REPS)))]
    if support and s.iq_alrt:
        args += ["-alrt", str(max(1, int(s.iq_alrt_reps or ALRT_REPS)))]
    return args + ["-T", _threads(s), "--prefix", prefix, "-redo"]


def _paths(s: ProjectSettings):
    out = os.path.join(s.output_dir, "results")
    return out, (lambda *name: os.path.join(out, *name))


def build_steps(s: ProjectSettings) -> List[Step]:
    """Turn settings into the list of commands for the chosen workflow."""
    if s.workflow == "iqtree":
        return _steps_iqtree(s)
    if s.workflow == "existing":
        return _steps_existing(s)
    return _steps_augur(s)


def _steps_augur(s: ProjectSettings) -> List[Step]:
    """Nextstrain pipeline: index → filter → align → tree → refine → … → export."""
    out, p = _paths(s)
    A = s.augur_cmd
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
    support_from = ""
    if s.keep_support and s.tree_method == "iqtree":
        # IQ-TREE directly, so the tree has UFBoot / SH-aLRT values; Augur gets a plain copy
        pre = p("iqtree", "tree_raw")
        steps.append(Step("tree", "Build tree (IQ-TREE with support)",
                          _iqtree_args(s, alignment, pre, s.tree_substitution_model or s.iq_model),
                          [pre + ".treefile"]))
        steps.append(Step("tree-plain", "Prepare tree for Augur", ["(internal)", "strip-labels"],
                          [p("tree_raw.nwk")],
                          func=lambda: newick.strip_internal_labels(pre + ".treefile", p("tree_raw.nwk"))))
        support_from = pre + ".treefile"
    else:
        args = [A, "tree", "--alignment", alignment, "--output", p("tree_raw.nwk"),
                "--method", s.tree_method, "--nthreads", str(s.threads)]
        if s.tree_substitution_model:
            args += ["--substitution-model", s.tree_substitution_model]
        steps.append(Step("tree", "Build tree", args, [p("tree_raw.nwk")]))

    _augur_tail(s, steps, p("tree_raw.nwk"), alignment, meta, [], support_from)
    return steps


def _augur_tail(s: ProjectSettings, steps: List[Step], tree_in: str, alignment: str, meta: str,
                extra_node_data: List[str], support_from: str = "") -> None:
    """refine (TreeTime) → support → ancestral → translate → clades → traits → export."""
    out, p = _paths(s)
    A = s.augur_cmd
    id_col = ["--metadata-id-columns", s.metadata_id_column] if s.metadata_id_column else []

    # refine (TreeTime) — command from smartphylo_bridge.refine_command
    args = refine_command(alignment, tree_in, meta, p("tree.nwk"), p("branch_lengths.json"),
                          refine_options(s), augur=A)
    steps.append(Step("refine", "Refine (time tree)" if s.timetree else "Refine (root)", args,
                      [p("tree.nwk"), p("branch_lengths.json")]))
    node_data = [p("branch_lengths.json")] + list(extra_node_data)  # num_date + confidence → Auspice JSON

    if support_from:
        steps.append(Step("support", "Carry support values to the tree", ["(internal)", "support"],
                          [p("support.json")],
                          func=lambda: newick.support_node_data(support_from, p("tree.nwk"), p("support.json"))))
        node_data.append(p("support.json"))

    if s.run_ancestral:
        steps.append(Step("ancestral", "Ancestral sequences",
                          [A, "ancestral", "--tree", p("tree.nwk"), "--alignment", alignment,
                           "--output-node-data", p("nt_muts.json"), "--inference", s.inference],
                          [p("nt_muts.json")]))
        node_data.append(p("nt_muts.json"))

        if s.run_translate and s.reference:
            steps.append(Step("translate", "Translate",
                              [A, "translate", "--tree", p("tree.nwk"),
                               "--ancestral-sequences", p("nt_muts.json"),
                               "--reference-sequence", s.reference,
                               "--output-node-data", p("aa_muts.json")],
                              [p("aa_muts.json")]))
            node_data.append(p("aa_muts.json"))

        if s.clades_file:
            muts = [p("nt_muts.json")] + ([p("aa_muts.json")] if s.run_translate and s.reference else [])
            steps.append(Step("clades", "Assign clades",
                              [A, "clades", "--tree", p("tree.nwk"), "--mutations", *muts,
                               "--clades", s.clades_file, "--output-node-data", p("clades.json")],
                              [p("clades.json")]))
            node_data.append(p("clades.json"))

    cols = _split(s.trait_columns)
    if cols:
        args = [A, "traits", "--tree", p("tree.nwk"), "--metadata", meta, *id_col,
                "--output-node-data", p("traits.json"), "--columns", *cols]
        if s.trait_confidence:
            args.append("--confidence")
        steps.append(Step("traits", "Infer traits", args, [p("traits.json")]))
        node_data.append(p("traits.json"))

    # export — command from smartphylo_bridge.export_command (refine node-data included above)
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


def _steps_iqtree(s: ProjectSettings) -> List[Step]:
    """IQ-TREE only: (align) → IQ-TREE with ModelFinder, UFBoot and SH-aLRT."""
    out, p = _paths(s)
    steps: List[Step] = []
    alignment = s.sequences
    if not s.iq_aligned:
        if _isfile(s.reference):
            args = [s.augur_cmd, "align", "--sequences", s.sequences, "--reference-sequence", s.reference,
                    "--output", p("aligned.fasta"), "--nthreads", str(s.threads)]
            steps.append(Step("align", "Align to the reference (MAFFT via Augur)", args, [p("aligned.fasta")]))
        else:
            steps.append(Step("align", "Align (MAFFT --auto)",
                              ["mafft", "--auto", "--thread", str(s.threads), s.sequences],
                              [p("aligned.fasta")], stdout=p("aligned.fasta")))
        alignment = p("aligned.fasta")
    pre = iqtree_prefix(s)
    args = _iqtree_args(s, alignment, pre)
    og = _split(s.iq_outgroup)
    if og:
        args += ["-o", ",".join(og)]
    steps.append(Step("iqtree", "Build ML tree (IQ-TREE)", args, [pre + ".treefile", pre + ".iqtree"]))
    return steps


def _steps_existing(s: ProjectSettings) -> List[Step]:
    """Existing tree: add new sequences (IQ-TREE / EPA-ng / UShER), or re-analyse it with Augur."""
    out, p = _paths(s)
    steps: List[Step] = []
    tree_plain = p("existing_tree.nwk")
    ref_aln = p("existing_aligned.fasta")
    steps.append(Step("prepare", "Prepare the existing tree", ["(internal)", "prepare"],
                      [tree_plain, ref_aln], func=lambda: _prepare_existing(s, tree_plain, ref_aln)))
    support_src = s.existing_tree if s.keep_support else ""

    if s.existing_mode == "reanalyse":
        _augur_tail(s, steps, tree_plain, ref_aln, s.metadata, [], support_src)
        return steps

    # ---- add new sequences
    combined = p("combined_aligned.fasta")
    if s.new_aligned:
        steps.append(Step("combine", "Join alignments", ["(internal)", "concat"], [combined],
                          func=lambda: tasks.concat_alignments(ref_aln, s.new_sequences, combined)))
    else:
        steps.append(Step("align-new", "Align new sequences to the existing alignment (MAFFT --add)",
                          ["mafft", "--add", s.new_sequences, "--keeplength", "--thread", str(s.threads), ref_aln],
                          [combined], stdout=combined))
    pl = lambda *n: p("placement", *n)
    jplace = ""
    if s.placement == "epa-ng":
        query = pl("new_aligned.fasta")
        steps.append(Step("query", "Pick out the new sequences", ["(internal)", "extract"], [query],
                          func=lambda: tasks.extract_records(combined, s.new_sequences, query)))
        steps.append(Step("model", "Estimate model parameters on the existing tree (IQ-TREE)",
                          ["iqtree", "-s", ref_aln, "-te", tree_plain, "-m", "GTR+G", "-T", _threads(s),
                           "--prefix", pl("model"), "-redo"], [pl("model.iqtree")]))
        steps.append(Step("epa-model", "Prepare the EPA-ng model", ["(internal)", "epa-model"], [pl("epa_model.txt")],
                          func=lambda: tasks.epa_model_file(pl("model.iqtree"), pl("epa_model.txt"), ref_aln)))
        jplace = pl("epa_result.jplace")
        steps.append(Step("place", "Place new samples (EPA-ng)",
                          ["epa-ng", "--tree", tree_plain, "--ref-msa", ref_aln, "--query", query,
                           "--model", pl("epa_model.txt"), "--outdir", p("placement"), "--redo",
                           "--threads", _threads(s)], [jplace]))
        steps.append(Step("graft", "Add the placed samples to the tree (gappa)",
                          ["gappa", "examine", "graft", "--jplace-path", jplace, "--out-dir", p("placement"),
                           "--allow-file-overwriting"], [pl("epa_result.newick")]))
        final = pl("epa_result.newick")
    elif s.placement == "usher":
        ref = s.usher_reference or _first_id(s.existing_tree)
        steps.append(Step("vcf", "Convert the alignment to VCF (faToVcf)",
                          ["faToVcf", f"-ref={ref}", combined, pl("combined.vcf")], [pl("combined.vcf")]))
        steps.append(Step("place", "Place new samples (UShER)",
                          ["usher", "-t", tree_plain, "-v", pl("combined.vcf"), "-o", pl("usher.pb"),
                           "-d", pl("usher"), "-u", "-T", _threads(s)], [pl("usher.pb")]))
        steps.append(Step("usher-tree", "Collect the UShER tree", ["(internal)", "usher-tree"],
                          [pl("usher_tree.nwk")],
                          func=lambda: tasks.collect_usher_tree(pl("usher"), pl("usher_tree.nwk"))))
        final = pl("usher_tree.nwk")
        support_src = ""        # parsimony placement: support from the old tree no longer applies to new clades
    else:
        extra = ["-g" if s.add_keep == "fixed" else "-t", tree_plain]
        args = _iqtree_args(s, combined, pl("added")) + extra
        steps.append(Step("place", "Place new samples (IQ-TREE, "
                          + ("existing tree fixed" if s.add_keep == "fixed" else "starting from the existing tree")
                          + ")", args, [pl("added.treefile")]))
        final = pl("added.treefile")
        support_src = final if s.keep_support else ""

    view_meta = p("view_metadata.tsv") if _isfile(s.metadata) else ""
    steps.append(Step("mark", "Mark new samples", ["(internal)", "mark-new"],
                      [added_view_tree_path(s), p("new_samples.json")],
                      func=lambda: tasks.mark_new_samples(tree_plain, final, added_view_tree_path(s),
                                                          p("new_samples.json"), jplace, s.metadata,
                                                          s.metadata_id_column, view_meta)))
    if s.continue_dating:
        steps.append(Step("final-plain", "Prepare tree for Augur", ["(internal)", "strip-labels"],
                          [p("added_plain.nwk")],
                          func=lambda: newick.strip_internal_labels(final, p("added_plain.nwk"))))
        _augur_tail(s, steps, p("added_plain.nwk"), combined, s.metadata, [p("new_samples.json")], support_src)
    return steps


def _first_id(tree: str) -> str:
    try:
        return newick.tip_names(tree)[0]
    except (OSError, ValueError, IndexError):
        return ""


def _prepare_existing(s: ProjectSettings, tree_plain: str, ref_aln: str) -> str:
    """Plain copy of the tree, and the alignment cut down to exactly the tree's tips."""
    msg = newick.strip_internal_labels(s.existing_tree, tree_plain)
    tips = set(newick.tip_names(tree_plain))
    recs = [(n, q) for n, q in tasks.read_fasta(s.existing_alignment) if n in tips]
    missing = tips - {n for n, _ in recs}
    if missing:
        raise ValueError(f"{len(missing)} tip(s) are not in the alignment: " + ", ".join(sorted(missing)[:10]))
    lens = {len(q) for _, q in recs}
    if len(lens) != 1:
        raise ValueError("The existing alignment has sequences of different lengths — is it really aligned?")
    tasks.write_fasta(ref_aln, recs)
    return msg + f"; alignment: {len(recs)} sequences × {lens.pop()} columns"


def auspice_json_path(s: ProjectSettings) -> str:
    return os.path.join(s.output_dir, "auspice", f"{s.name}.json")


def iqtree_prefix(s: ProjectSettings) -> str:
    return os.path.join(s.output_dir, "results", "iqtree", s.name)


def added_view_tree_path(s: ProjectSettings) -> str:
    return os.path.join(s.output_dir, "results", "added_view.nwk")


def view_paths(s: ProjectSettings):
    """(tree file to open in SmartPhylo View, metadata file or None) for the chosen workflow."""
    meta = s.metadata if _isfile(s.metadata) and s.metadata.lower().endswith((".tsv", ".csv", ".txt")) else None
    if s.uses_augur_tail():
        return auspice_json_path(s), meta
    if s.workflow == "iqtree":
        return iqtree_prefix(s) + ".treefile", meta
    vm = os.path.join(s.output_dir, "results", "view_metadata.tsv")
    return added_view_tree_path(s), (vm if os.path.isfile(vm) else None)


def iqtree_report_path(s: ProjectSettings) -> str:
    r = os.path.join(s.output_dir, "results")
    if s.workflow == "iqtree":
        return iqtree_prefix(s) + ".iqtree"
    if s.workflow == "existing" and s.existing_mode == "add" and s.placement == "iqtree":
        return os.path.join(r, "placement", "added.iqtree")
    if s.workflow == "augur" and s.keep_support and s.tree_method == "iqtree":
        return os.path.join(r, "iqtree", "tree_raw.iqtree")
    return ""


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
        if st.func is not None:
            lines.append(f"# (done by SmartPhylo Build itself: {' '.join(st.args[1:])})")
        else:
            cmd = " \\\n    ".join(shlex.quote(a) for a in st.args)
            lines.append(cmd + (f" \\\n    > {shlex.quote(st.stdout)}" if st.stdout else ""))
        lines.append("")
    return "\n".join(lines)
