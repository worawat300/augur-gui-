"""
SmartPhylo Build — main window (PySide6)
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import webbrowser
from dataclasses import fields as dc_fields
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QProcess, QProcessEnvironment, QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QIcon, QStandardItem, QStandardItemModel, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPlainTextEdit, QPushButton, QRadioButton, QScrollArea, QSpinBox, QSplitter, QTableView, QTabWidget,
    QVBoxLayout, QWidget,
)

from .builder_ui import MetadataBuilder
from .engine import (
    DISTRO, OLD_DISTROS, USHER_WSL1, WSL_HELP, _decode, bundled_engine_tar, default_install_dir, import_cmd, installed_distros,
    is_unc, is_windows, wsl_exe, wsl_tool_check_cmd, wsl_version, wsl_wrap,
)
from .datacheck import check_inputs, read_metadata
from .pipeline import (
    ALRT_REPS, COALESCENT_PRESETS, MODEL_AUTO, ROOT_MODES, UFBOOT_REPS, ProjectSettings, Step, build_steps, iqtree_report_path,
    refine_node_data_path, refine_tree_path, shell_preview, validate_settings, view_paths,
)
from .refine_results import read_refine_summary
from .runner import OPTIONAL_TOOLS, find_tool, make_dirs, resolve_args
from .tasks import placement_summary, read_iqtree_report
from . import __version__
from .resources import bundled_smartphylo, icon_path, smartphylo_path
from .smartphylo_bridge import as_text, open_in_smartphylo

APP_TITLE = "SmartPhylo Build"
PROJECT_EXT = "SmartPhylo Build project (*.spbuild.json *.augurgui.json)"
RUN_TAB = 6
CHECK_TAB = 2


# ----------------------------------------------------------------- widgets
class PathPicker(QWidget):
    """Text field with a Browse button for a file or folder."""

    def __init__(self, mode: str = "file", filter_: str = "All files (*)", parent=None):
        super().__init__(parent)
        self.mode, self.filter_ = mode, filter_
        self.edit = QLineEdit()
        btn = QPushButton("Browse…")
        btn.clicked.connect(self._pick)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.edit, 1)
        lay.addWidget(btn)

    def _pick(self):
        start = os.path.dirname(self.edit.text()) or os.path.expanduser("~")
        if self.mode == "dir":
            path = QFileDialog.getExistingDirectory(self, "Choose folder", start)
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Choose file", start, self.filter_)
        if path:
            self.edit.setText(path)

    def text(self) -> str:
        return self.edit.text().strip()

    def setText(self, t: str):
        self.edit.setText(t)


class RadioChoice(QWidget):
    """A set of radio buttons bound to one text value (e.g. workflow = augur / iqtree / existing)."""
    changed = Signal(str)

    def __init__(self, options, vertical: bool = True, parent=None):
        super().__init__(parent)
        self.group = QButtonGroup(self)
        self.buttons: Dict[str, QRadioButton] = {}
        lay = QVBoxLayout(self) if vertical else QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        for value, label in options:
            b = QRadioButton(label)
            self.buttons[value] = b
            self.group.addButton(b)
            lay.addWidget(b)
            b.toggled.connect(lambda on, v=value: on and self.changed.emit(v))
        if not vertical:
            lay.addStretch()
        next(iter(self.buttons.values())).setChecked(True)

    def value(self) -> str:
        return next((v for v, b in self.buttons.items() if b.isChecked()), "")

    def setValue(self, v: str):
        if v in self.buttons:
            self.buttons[v].setChecked(True)


FASTA_F = "FASTA (*.fasta *.fa *.fna *.fas *.fasta.gz *.fa.gz);;All files (*)"
TSV_F = "Table (*.tsv *.csv *.txt *.tsv.gz);;All files (*)"
GB_F = "GenBank (*.gb *.gbk *.genbank);;All files (*)"
JSON_F = "JSON (*.json);;All files (*)"
TREE_F = ("Tree files (*.json *.nexus *.nex *.nwk *.newick *.tree *.tre *.trees *.treefile);;"
          "All files (*)")
REFINE_PREF_KEYS = ["timetree", "root", "root_outgroup", "coalescent", "clock_rate", "clock_std_dev",
                    "clock_filter_iqd", "date_inference", "date_confidence"]


def _spin(lo: int, hi: int, none_text: str = "") -> QSpinBox:
    sp = QSpinBox()
    sp.setRange(lo, hi)
    if none_text:
        sp.setSpecialValueText(none_text)
    return sp


def _cell(label, widget: QWidget, required: bool = False) -> QWidget:
    """A label above its field — one cell of a two-column grid."""
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 2, 0, 4)
    lay.setSpacing(3)
    lab = label if isinstance(label, QLabel) else QLabel(label)
    if required:
        lab.setStyleSheet("font-weight: 600;")
    lay.addWidget(lab)
    lay.addWidget(widget)
    return box


def _combo(items, editable: bool = False) -> QComboBox:
    cb = QComboBox()
    cb.setEditable(editable)
    cb.addItems(items)
    return cb


# ----------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1150, 800)
        self.project_path: str | None = None
        self.fields: Dict[str, QWidget] = {}
        self.proc: QProcess | None = None
        self.auspice_proc: QProcess | None = None
        self.queue: List[Tuple[int, Step]] = []
        self.current: Step | None = None
        self.current_index = 0
        self.all_steps: List[Step] = []
        self.settings = QSettings("SmartPhylo", "SmartPhylo Build")
        self._loading_settings = False

        self.tabs = QTabWidget()
        self.tabs.addTab(self._tab_inputs(), "1. Project and files")
        self.builder = MetadataBuilder(
            get_fasta=lambda: self.fields["sequences"].text(),
            use_metadata=lambda p: (self.fields["metadata"].setText(p),
                                    self.statusBar().showMessage("Metadata file set on the Project tab", 5000)),
            use_sequences=lambda p: self.fields["sequences"].setText(p),
            get_output_dir=lambda: self.fields["output_dir"].text(),
            set_geo=self._set_geo,
        )
        self.tabs.addTab(self.builder, "2. Metadata builder")
        self.tabs.addTab(self._tab_check(), "3. Data check")
        self.tabs.addTab(self._tab_filter(), "4. Filter")
        self.tabs.addTab(self._tab_tree(), "5. Tree and clock")
        self.tabs.addTab(self._tab_export(), "6. Traits and export")
        self.tabs.addTab(self._tab_run(), "7. Run and view")
        self.setCentralWidget(self.tabs)
        self._build_menu()
        self.load_settings(self._apply_refine_prefs(ProjectSettings.defaults_for("virus")))
        self._autodetect_augur()
        self.tabs.currentChanged.connect(self._tab_changed)
        self.statusBar().showMessage("Ready")
        self._aux: List[List[str]] = []
        if self._use_wsl() and not os.environ.get("SMARTPHYLO_SELFTEST"):
            QTimer.singleShot(800, self._check_engine_startup)

    # ---------------------------------------------------------- menu
    def _build_menu(self):
        m = self.menuBar().addMenu("&File")
        for text, slot, sc in [("New project", self.new_project, "Ctrl+N"),
                               ("Open project…", self.open_project, "Ctrl+O"),
                               ("Save project", self.save_project, "Ctrl+S"),
                               ("Save project as…", lambda: self.save_project(True), "Ctrl+Shift+S")]:
            a = QAction(text, self)
            a.setShortcut(sc)
            a.triggered.connect(slot)
            m.addAction(a)
        m.addSeparator()
        a = QAction("Open tree in SmartPhylo View…", self)
        a.triggered.connect(self.open_tree_in_smartphylo)
        m.addAction(a)
        m.addSeparator()
        a = QAction("Quit", self)
        a.setShortcut("Ctrl+Q")
        a.triggered.connect(self.close)
        m.addAction(a)

        r = self.menuBar().addMenu("&Run")
        for text, slot in [("Run all steps", lambda: self.start_run(0)),
                           ("Run from selected step", self.run_from_selected),
                           ("Cancel run", self.stop_run),
                           ("Export commands as script…", self.save_script),
                           ("View tree in Auspice", self.view_auspice)]:
            a = QAction(text, self)
            a.triggered.connect(slot)
            r.addAction(a)

        st = self.menuBar().addMenu("&Settings")
        a = QAction("SmartPhylo View location…", self)
        a.triggered.connect(self.choose_smartphylo)
        st.addAction(a)
        a = QAction("Use bundled SmartPhylo View", self)
        a.triggered.connect(self.reset_smartphylo)
        st.addAction(a)
        if is_windows():
            st.addSeparator()
            self.act_wsl = QAction("Run Augur in WSL (recommended on Windows)", self)
            self.act_wsl.setCheckable(True)
            self.act_wsl.setChecked(self._use_wsl())
            self.act_wsl.toggled.connect(lambda on: self.settings.setValue("engine/wsl", on))
            st.addAction(self.act_wsl)
            a = QAction("Set up Augur engine (WSL)…", self)
            a.triggered.connect(self.setup_engine)
            st.addAction(a)

        h = self.menuBar().addMenu("&Help")
        for text, url in [("Augur documentation", "https://docs.nextstrain.org/projects/augur/en/stable/"),
                          ("Preparing metadata", "https://docs.nextstrain.org/projects/augur/en/stable/faq/metadata.html")]:
            a = QAction(text, self)
            a.triggered.connect(lambda _=False, u=url: webbrowser.open(u))
            h.addAction(a)
        h.addSeparator()
        a = QAction("About SmartPhylo Build", self)
        a.triggered.connect(self.about)
        h.addAction(a)

    # ---------------------------------------------------------- tab 1
    def _tab_inputs(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)

        g = QGroupBox("Workflow")
        gl = QVBoxLayout(g)
        self.fields["workflow"] = RadioChoice([
            ("augur", "Nextstrain pipeline (Augur) — build a new tree from sequences, with time tree, traits and map"),
            ("iqtree", "IQ-TREE only — maximum-likelihood tree with ModelFinder and support values"),
            ("existing", "Existing tree — add new sequences to a tree you already have, or re-analyse it"),
        ])
        gl.addWidget(self.fields["workflow"])
        wf_hint = QLabel("The workflow decides which files are needed below and which settings appear on "
                         "tab 5 (Tree and clock).")
        wf_hint.setWordWrap(True)
        wf_hint.setStyleSheet("color: #666;")
        gl.addWidget(wf_hint)
        v.addWidget(g)


        g = QGroupBox("Project")
        grid = QGridLayout(g)
        grid.setHorizontalSpacing(18)
        org = QWidget()
        oh = QHBoxLayout(org)
        oh.setContentsMargins(0, 0, 0, 0)
        self.rb_virus = QRadioButton("Virus (raw genomes, aligned to reference)")
        self.rb_bact = QRadioButton("Bacteria (pre-made core-genome SNP alignment)")
        self.org_group = QButtonGroup(self)
        self.org_group.addButton(self.rb_virus)
        self.org_group.addButton(self.rb_bact)
        oh.addWidget(self.rb_virus)
        oh.addWidget(self.rb_bact)
        oh.addStretch()
        self.rb_virus.toggled.connect(self._organism_changed)
        self.org_hint = QLabel()
        self.org_hint.setWordWrap(True)
        self.org_hint.setStyleSheet("color: #666;")
        oc = _cell("Organism", org)
        oc.layout().addWidget(self.org_hint)
        grid.addWidget(oc, 0, 0, 1, 2)
        self.fields["name"] = QLineEdit()
        self.fields["threads"] = _spin(1, 256)
        self.fields["output_dir"] = PathPicker("dir")
        aug = QWidget()
        ah = QHBoxLayout(aug)
        ah.setContentsMargins(0, 0, 0, 0)
        self.fields["augur_cmd"] = PathPicker("file")
        btn = QPushButton("Check tools")
        btn.clicked.connect(self.check_augur)
        ah.addWidget(self.fields["augur_cmd"], 1)
        ah.addWidget(btn)
        grid.addWidget(_cell("Build name", self.fields["name"]), 1, 0)
        grid.addWidget(_cell("CPU threads", self.fields["threads"]), 1, 1)
        grid.addWidget(_cell("Output folder *", self.fields["output_dir"], required=True), 2, 0)
        grid.addWidget(_cell("augur command", aug), 2, 1)
        v.addWidget(g)

        g = QGroupBox("Input files")
        grid = QGridLayout(g)
        grid.setHorizontalSpacing(18)
        self.seq_label = QLabel()
        self.fields["sequences"] = PathPicker("file", FASTA_F)
        self.seq_cell = _cell(self.seq_label, self.fields["sequences"])
        meta = QWidget()
        mh = QHBoxLayout(meta)
        mh.setContentsMargins(0, 0, 0, 0)
        self.fields["metadata"] = PathPicker("file", TSV_F)
        self.fields["metadata"].edit.textChanged.connect(self._metadata_changed)
        btn = QPushButton("Build one…")
        btn.setToolTip("Open the metadata builder")
        btn.clicked.connect(lambda: self.tabs.setCurrentIndex(1))
        mh.addWidget(self.fields["metadata"], 1)
        mh.addWidget(btn)
        self.meta_label = QLabel("Metadata (TSV/CSV) *")
        self.ref_label = QLabel()
        self.fields["reference"] = PathPicker("file", GB_F)
        self.fields["metadata_id_column"] = QLineEdit()
        grid.addWidget(self.seq_cell, 0, 0)
        grid.addWidget(_cell(self.meta_label, meta), 0, 1)
        grid.addWidget(_cell(self.ref_label, self.fields["reference"]), 1, 0)
        grid.addWidget(_cell("Strain name column", self.fields["metadata_id_column"]), 1, 1)
        opt = QLabel("Optional files")
        opt.setStyleSheet("color: #666; margin-top: 8px;")
        grid.addWidget(opt, 2, 0, 1, 2)
        optional = [("exclude_file", "Exclude list", PathPicker("file", "Text (*.txt);;All files (*)")),
                    ("clades_file", "clades.tsv", PathPicker("file", TSV_F)),
                    ("auspice_config", "auspice_config.json", PathPicker("file", JSON_F)),
                    ("lat_longs", "lat_longs.tsv", PathPicker("file", TSV_F)),
                    ("colors", "colors.tsv", PathPicker("file", TSV_F))]
        for k, (key, label, wdg) in enumerate(optional):
            self.fields[key] = wdg
            grid.addWidget(_cell(label, wdg), 3 + k // 2, k % 2)
        v.addWidget(g)
        hint = QLabel("Next: build metadata on tab 2 if you need it, then check the files on tab 3 (Data check).")
        hint.setStyleSheet("color: #666;")
        v.addWidget(hint)
        v.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(w)
        return scroll

    # ---------------------------------------------------------- tab 3: data check
    def _tab_check(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        g = QGroupBox("Check FASTA against metadata")
        gv = QVBoxLayout(g)
        row = QHBoxLayout()
        btn = QPushButton("Run check")
        btn.clicked.connect(self.run_data_check)
        self.check_src = QLabel("")
        self.check_src.setStyleSheet("color: #666;")
        row.addWidget(btn)
        row.addWidget(self.check_src, 1)
        gv.addLayout(row)
        mg = QGridLayout()
        self.check_metrics = {}
        for k, (key, label) in enumerate([("fasta", "In FASTA"), ("meta", "In metadata"),
                                          ("matched", "Matched"), ("problems", "Problems")]):
            box = QFrame()
            box.setStyleSheet("QFrame { background: palette(alternate-base); border-radius: 6px; }")
            bl = QVBoxLayout(box)
            cap = QLabel(label)
            cap.setStyleSheet("color: #666;")
            val = QLabel("—")
            f = val.font()
            f.setPointSizeF(f.pointSizeF() * 1.6)
            f.setBold(True)
            val.setFont(f)
            bl.addWidget(cap)
            bl.addWidget(val)
            self.check_metrics[key] = val
            mg.addWidget(box, 0, k)
        gv.addLayout(mg)
        self.check_out = QPlainTextEdit()
        self.check_out.setReadOnly(True)
        self.check_out.setMaximumHeight(130)
        self.check_out.setPlaceholderText("Problems found by the check are listed here.")
        gv.addWidget(self.check_out)
        v.addWidget(g)
        g = QGroupBox("Metadata preview (first 200 rows) — problem rows highlighted")
        gv = QVBoxLayout(g)
        self.meta_table = QTableView()
        self.meta_table.setMinimumHeight(160)
        gv.addWidget(self.meta_table)
        v.addWidget(g, 1)
        return w

    def _set_geo(self, lat_longs: str, columns: str):
        self.fields["lat_longs"].setText(lat_longs)
        self.fields["geo_resolutions"].setText(columns)
        traits = self.fields["trait_columns"].text().split()
        for c in columns.split():
            if c not in traits and c != "country":
                traits.append(c)
        self.fields["trait_columns"].setText(" ".join(traits))
        self.statusBar().showMessage("Map locations and traits updated", 5000)

    # ---------------------------------------------------------- tab 3
    def _tab_filter(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self._add(f, "run_filter", "", QCheckBox("Run filtering (index + filter)"))
        self._add(f, "min_date", "Earliest date (e.g. 2020-01-01)", QLineEdit())
        self._add(f, "max_date", "Latest date", QLineEdit())
        self._add(f, "min_length", "Minimum length (bp)", _spin(0, 100_000_000, "Not set"))
        self._add(f, "group_by", "Group by (e.g. country year month)", QLineEdit())
        self._add(f, "sequences_per_group", "Sequences per group", _spin(0, 1_000_000, "Not set"))
        self._add(f, "subsample_max", "Maximum sequences in total", _spin(0, 10_000_000, "Not set"))
        note = QLabel("If both per-group and total limits are set, the per-group limit is used.")
        note.setStyleSheet("color: #666;")
        f.addRow(note)
        return w

    # ---------------------------------------------------------- tab 4
    def _tab_tree(self) -> QWidget:
        from PySide6.QtWidgets import QScrollArea
        inner = QWidget()
        v = QVBoxLayout(inner)

        # ---- Nextstrain pipeline: alignment and tree
        g = self.grp_augur_tree = QGroupBox("Alignment and tree")
        f = QFormLayout(g)
        self.fill_gaps_cb = QCheckBox("Fill end gaps with N (--fill-gaps)")
        self._add(f, "fill_gaps", "", self.fill_gaps_cb)
        self._add(f, "tree_method", "Tree method", _combo(["iqtree", "fasttree", "raxml"]))
        self._add(f, "tree_substitution_model", "Substitution model (blank = default)", QLineEdit())
        v.addWidget(g)

        # ---- existing tree
        g = self.grp_existing = QGroupBox("Existing tree")
        f = self.form_existing = QFormLayout(g)
        self._add(f, "existing_mode", "What to do", RadioChoice([
            ("add", "Add new sequences — keep the tree, place the new samples on it"),
            ("reanalyse", "Re-analyse — time tree, traits and map on this tree, no rebuilding"),
        ]))
        tw = QWidget()
        th = QHBoxLayout(tw)
        th.setContentsMargins(0, 0, 0, 0)
        self.fields["existing_tree"] = PathPicker("file", TREE_F)
        btn = QPushButton("Use last run")
        btn.setToolTip("Fill in the tree and alignment from the results in the output folder")
        btn.clicked.connect(self.use_last_run)
        th.addWidget(self.fields["existing_tree"], 1)
        th.addWidget(btn)
        f.addRow("Tree (Newick / .treefile)", tw)
        self._add(f, "existing_alignment", "Its alignment (FASTA)", PathPicker("file", FASTA_F))
        hint = QLabel("Tip names in the tree must match the alignment. Results are written to the output folder "
                      "on tab 1 — choose a new folder to keep the earlier run unchanged.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #666;")
        f.addRow("", hint)
        v.addWidget(g)

        g = self.grp_add = QGroupBox("Add new sequences")
        f = self.form_add = QFormLayout(g)
        self._add(f, "new_sequences", "New sequences (FASTA)", PathPicker("file", FASTA_F))
        self._add(f, "new_aligned", "", QCheckBox("Already aligned to the existing alignment (otherwise MAFFT "
                                                   "--add aligns them, keeping the alignment length)"))
        self._add(f, "placement", "Placement engine", RadioChoice([
            ("iqtree", "IQ-TREE — full ML with UFBoot and SH-aLRT; up to a few thousand sequences"),
            ("epa-ng", "EPA-ng — fast ML placement on the fixed tree, with a placement confidence (LWR) "
                       "for each new sample; thousands to tens of thousands"),
            ("usher", "UShER — very fast parsimony placement for closely related genomes (outbreaks, "
                      "SARS-CoV-2-like); no bootstrap values"),
        ]))
        self._add(f, "add_keep", "How the tree may change", RadioChoice([
            ("fixed", "Keep the existing tree fixed — only place the new samples (constraint tree, -g)"),
            ("start", "Start from the existing tree — allow rearrangements where the new data disagree (-t)"),
        ]))
        self._add(f, "usher_reference", "UShER reference sequence", QLineEdit())
        self.fields["usher_reference"].setPlaceholderText("a tip name in the tree; empty = the first tip")
        self._add(f, "continue_dating", "", QCheckBox("Then continue with time tree, traits and map "
                                                       "(needs metadata for all samples)"))
        v.addWidget(g)

        # ---- IQ-TREE settings (IQ-TREE only, IQ-TREE placement, Nextstrain pipeline with support)
        g = self.grp_iq = QGroupBox("IQ-TREE")
        f = self.form_iq = QFormLayout(g)
        self._add(f, "iq_aligned", "", QCheckBox("Sequences are already aligned (otherwise MAFFT aligns them; "
                                                  "with a GenBank reference on tab 1 they are aligned to it)"))
        self._add(f, "iq_model", "Model", _combo([MODEL_AUTO, "GTR+G", "GTR+F+R4", "HKY+G", "TIM2+F+I+G4"],
                                                  editable=True))
        self.fields["iq_model"].setToolTip("Auto = ModelFinder tests the models and picks the best by BIC (-m MFP). "
                                           "Or choose / type any IQ-TREE model.")
        sw = QWidget()
        sh = QHBoxLayout(sw)
        sh.setContentsMargins(0, 0, 0, 0)
        self.fields["iq_ufboot"] = QCheckBox("UFBoot")
        self.fields["iq_ufboot_reps"] = _spin(UFBOOT_REPS, 1000000)
        self.fields["iq_ufboot_reps"].setToolTip(f"Ultrafast bootstrap replicates (IQ-TREE needs at least {UFBOOT_REPS})")
        self.fields["iq_alrt"] = QCheckBox("SH-aLRT")
        self.fields["iq_alrt_reps"] = _spin(1, 1000000)
        self.fields["iq_alrt_reps"].setToolTip("SH-aLRT replicates")
        for cb, sp in ((self.fields["iq_ufboot"], self.fields["iq_ufboot_reps"]),
                       (self.fields["iq_alrt"], self.fields["iq_alrt_reps"])):
            sp.setValue(1000)
            sp.setSingleStep(1000)
            sp.setGroupSeparatorShown(True)
            sp.setSuffix(" replicates")
            sp.setEnabled(cb.isChecked())
            cb.toggled.connect(sp.setEnabled)
            sh.addWidget(cb)
            sh.addWidget(sp)
            sh.addSpacing(16)
        sh.addStretch()
        f.addRow("Support", sw)
        self._add(f, "iq_outgroup", "Outgroup (optional)", QLineEdit())
        self.fields["iq_outgroup"].setPlaceholderText("tip name(s), separated by spaces — used to root the tree")
        self._add(f, "keep_support", "", QCheckBox("Keep support values on the final tree (matched by clade "
                                                    "after the time tree; shown in SmartPhylo View)"))
        v.addWidget(g)

        g = self.grp_refine = QGroupBox("Refine — Time tree (TreeTime)")
        f = QFormLayout(g)
        self._add(f, "timetree", "", QCheckBox("Enable time tree (molecular-clock dating; needs sampling dates)"))
        self.date_hint = QLabel("")
        self.date_hint.setWordWrap(True)
        self.date_hint.setStyleSheet("color: #a15c00;")
        f.addRow("", self.date_hint)
        rw = QWidget()
        rh = QHBoxLayout(rw)
        rh.setContentsMargins(0, 0, 0, 0)
        self.fields["root"] = _combo(ROOT_MODES)
        self.fields["root_outgroup"] = QLineEdit()
        self.fields["root_outgroup"].setPlaceholderText("outgroup tip name(s), separated by spaces")
        rh.addWidget(self.fields["root"])
        rh.addWidget(self.fields["root_outgroup"], 1)
        f.addRow("Root", rw)
        self._add(f, "coalescent", "Coalescent (opt, skyline or a number = Tc)",
                  _combo(COALESCENT_PRESETS, editable=True))
        self._add(f, "clock_rate", "Clock rate, subs/site/year", QLineEdit())
        self.fields["clock_rate"].setPlaceholderText("empty = estimate from the data, e.g. 0.0008 to fix it")
        self._add(f, "clock_std_dev", "Clock rate std. dev. (optional)", QLineEdit())
        self.fields["clock_std_dev"].setPlaceholderText("only with a fixed clock rate, e.g. 0.0002")
        self._add(f, "clock_filter_iqd", "Clock filter (IQD)", _spin(0, 20, "Off"))
        self._add(f, "date_inference", "Date inference", _combo(["marginal", "joint"]))
        self.fields["date_inference"].setToolTip("marginal gives confidence intervals; joint is faster")
        self._add(f, "date_confidence", "", QCheckBox("Date confidence (95% intervals for node dates)"))
        self.fields["timetree"].toggled.connect(self._timetree_toggled)
        self.fields["root"].currentTextChanged.connect(self._root_changed)
        v.addWidget(g)

        g = self.grp_ancestral = QGroupBox("Ancestral reconstruction and translation")
        f = QFormLayout(g)
        self._add(f, "run_ancestral", "", QCheckBox("Reconstruct ancestral sequences and mutations"))
        self._add(f, "inference", "Inference", _combo(["joint", "marginal"]))
        self._add(f, "run_translate", "", QCheckBox("Translate to amino acids (needs GenBank reference with CDS)"))
        v.addWidget(g)
        v.addStretch()

        for k in ("workflow", "existing_mode", "placement"):
            self.fields[k].changed.connect(self._update_workflow_ui)
        self.fields["continue_dating"].toggled.connect(self._update_workflow_ui)
        self.fields["tree_method"].currentTextChanged.connect(self._update_workflow_ui)
        self.fields["keep_support"].toggled.connect(self._update_workflow_ui)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)
        return scroll

    def _update_workflow_ui(self, *_):
        """Show the settings that apply to the chosen workflow; dim tabs that aren't used."""
        if "workflow" not in self.fields or not hasattr(self, "grp_refine"):
            return
        wf = self.fields["workflow"].value()
        mode = self.fields["existing_mode"].value()
        engine = self.fields["placement"].value()
        add = wf == "existing" and mode == "add"
        tail = wf == "augur" or (wf == "existing" and (mode == "reanalyse" or self.fields["continue_dating"].isChecked()))
        augur_iq = wf == "augur" and self.fields["tree_method"].currentText() == "iqtree"
        self.grp_augur_tree.setVisible(wf == "augur")
        self.grp_existing.setVisible(wf == "existing")
        self.grp_add.setVisible(add)
        self.form_add.setRowVisible(self.fields["add_keep"], engine == "iqtree")
        self.form_add.setRowVisible(self.fields["usher_reference"], engine == "usher")
        show_iq = wf == "iqtree" or augur_iq or (add and engine == "iqtree") or (wf == "existing" and tail)
        self.grp_iq.setVisible(show_iq)
        fi = self.form_iq
        fi.setRowVisible(self.fields["iq_aligned"], wf == "iqtree")
        fi.setRowVisible(self.fields["iq_outgroup"], wf == "iqtree")
        model_rows = wf == "iqtree" or (add and engine == "iqtree") or (augur_iq and self.fields["keep_support"].isChecked())
        fi.setRowVisible(self.fields["iq_model"], model_rows)
        fi.setRowVisible(self.fields["iq_ufboot"].parentWidget(), model_rows)
        keep = augur_iq or (wf == "existing" and tail and not (add and engine == "usher"))
        fi.setRowVisible(self.fields["keep_support"], keep)
        self.fields["keep_support"].setText(
            "Build the tree with IQ-TREE directly and keep its support values on the time tree" if wf == "augur" else
            "Keep support values on the final tree (matched by clade; shown in SmartPhylo View)")
        self.grp_refine.setVisible(tail)
        self.grp_ancestral.setVisible(tail)
        self.tabs.setTabEnabled(3, wf == "augur")
        self.tabs.setTabEnabled(5, tail)
        self._update_org_labels()

    def use_last_run(self):
        s = self.collect_settings()
        r = os.path.join(s.output_dir, "results") if s.output_dir else ""
        if not r or not os.path.isdir(r):
            QMessageBox.information(self, APP_TITLE, "Choose the output folder of the earlier run on tab 1 first.")
            return
        import glob
        trees = sorted(glob.glob(os.path.join(r, "iqtree", "*.treefile")), key=os.path.getmtime, reverse=True)
        trees += [os.path.join(r, x) for x in ("placement/added.treefile", "tree.nwk", "tree_raw.nwk")]
        tree = next((x for x in trees if os.path.isfile(x)), "")
        alns = [os.path.join(r, x) for x in ("combined_aligned.fasta", "aligned.fasta")] + [s.sequences]
        aln = next((x for x in alns if x and os.path.isfile(x)), "")
        if not tree:
            QMessageBox.information(self, APP_TITLE, f"No tree found in {r}.")
            return
        self.fields["existing_tree"].setText(tree)
        self.fields["existing_alignment"].setText(aln)
        self.statusBar().showMessage(f"Existing tree: {os.path.basename(tree)} · alignment: {os.path.basename(aln)}", 6000)

    # ---------------------------------------------------------- tab 5
    def _tab_export(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self._add(f, "trait_columns", "Trait columns (e.g. country region host)", QLineEdit())
        self._add(f, "trait_confidence", "", QCheckBox("Include confidence (--confidence)"))
        self._add(f, "color_by_metadata", "Extra columns to colour by", QLineEdit())
        self._add(f, "title", "Title shown in Auspice", QLineEdit())
        self._add(f, "geo_resolutions", "Columns shown on map (e.g. division country)", QLineEdit())
        note = QLabel("Map columns need coordinates in lat_longs.tsv (make one in the Metadata builder) "
                      "and should also be listed as trait columns.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        f.addRow(note)
        return w

    # ---------------------------------------------------------- tab 6
    def _tab_run(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        bar = QHBoxLayout()
        self.btn_run = QPushButton("▶ Run all")
        self.btn_run_from = QPushButton("▶ Run from selected step")
        self.btn_stop = QPushButton("■ Cancel")
        self.btn_stop.setEnabled(False)
        btn_script = QPushButton("Export as .sh script")
        btn_open = QPushButton("Open output folder")
        self.btn_view = QPushButton("View tree in Auspice")
        self.btn_run.clicked.connect(lambda: self.start_run(0))
        self.btn_run_from.clicked.connect(self.run_from_selected)
        self.btn_stop.clicked.connect(self.stop_run)
        btn_script.clicked.connect(self.save_script)
        btn_open.clicked.connect(self.open_output)
        self.btn_view.clicked.connect(self.view_auspice)
        for b in (self.btn_run, self.btn_run_from, self.btn_stop, btn_script, btn_open, self.btn_view):
            bar.addWidget(b)
        bar.addStretch()
        v.addLayout(bar)

        split = QSplitter(Qt.Horizontal)
        self.step_list = QListWidget()
        self.step_list.setMinimumWidth(240)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        mono = QFont("Monospace")
        mono.setStyleHint(QFont.TypeWriter)
        self.log.setFont(mono)
        split.addWidget(self.step_list)
        split.addWidget(self.log)
        split.setStretchFactor(1, 1)
        v.addWidget(split, 1)

        res = QGroupBox("Results")
        rf = QFormLayout(res)
        self.res_clock = QLabel("—")
        self.res_root = QLabel("—")
        self.res_root.setWordWrap(True)
        self.res_json = QLabel("—")
        self.res_json.setTextInteractionFlags(Qt.TextSelectableByMouse)
        for lab in (self.res_clock, self.res_root):
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.res_tree = QLabel("—")
        self.res_tree.setWordWrap(True)
        self.res_tree.setTextInteractionFlags(Qt.TextSelectableByMouse)
        rf.addRow("Tree", self.res_tree)
        rf.addRow("Clock rate", self.res_clock)
        rf.addRow("Root date", self.res_root)
        rf.addRow("Result file", self.res_json)
        self.btn_smartphylo = QPushButton("Open in SmartPhylo View")
        self.btn_smartphylo.setToolTip("Opens the result in SmartPhylo View in your web browser (offline, nothing is uploaded)")
        self.btn_smartphylo.setEnabled(False)
        self.btn_smartphylo.clicked.connect(self.open_run_in_smartphylo)
        rf.addRow("", self.btn_smartphylo)
        v.addWidget(res)
        hint = QLabel("Steps already completed show a tick. After fixing an error, select the failed step "
                      "and use 'Run from selected step'.")
        hint.setStyleSheet("color: #666;")
        v.addWidget(hint)
        return w

    # ---------------------------------------------------------- binding
    def _add(self, form: QFormLayout, key: str, label: str, widget: QWidget):
        self.fields[key] = widget
        form.addRow(label, widget)

    def collect_settings(self) -> ProjectSettings:
        s = ProjectSettings()
        for key, wdg in self.fields.items():
            if isinstance(wdg, (QLineEdit, PathPicker)):
                setattr(s, key, wdg.text().strip())
            elif isinstance(wdg, QCheckBox):
                setattr(s, key, wdg.isChecked())
            elif isinstance(wdg, QSpinBox):
                setattr(s, key, wdg.value())
            elif isinstance(wdg, QComboBox):
                setattr(s, key, wdg.currentText().strip())
            elif isinstance(wdg, RadioChoice):
                setattr(s, key, wdg.value())
        s.organism = "virus" if self.rb_virus.isChecked() else "bacteria"
        if not s.name:
            s.name = "my_build"
        return s

    def load_settings(self, s: ProjectSettings):
        self._loading_settings = True
        for key, wdg in self.fields.items():
            val = getattr(s, key)
            if isinstance(wdg, (QLineEdit, PathPicker)):
                wdg.setText(str(val))
            elif isinstance(wdg, QCheckBox):
                wdg.setChecked(bool(val))
            elif isinstance(wdg, QSpinBox):
                wdg.setValue(int(val))
            elif isinstance(wdg, QComboBox):
                i = wdg.findText(str(val))
                if i >= 0:
                    wdg.setCurrentIndex(i)
                elif wdg.isEditable():
                    wdg.setEditText(str(val))
            elif isinstance(wdg, RadioChoice):
                wdg.setValue(str(val))
        self._loading_org = True
        (self.rb_virus if s.organism == "virus" else self.rb_bact).setChecked(True)
        self._loading_org = False
        self._loading_settings = False
        self._update_org_labels()
        self._timetree_toggled()
        self._root_changed()
        self._metadata_changed(self.fields["metadata"].text())
        self._update_workflow_ui()

    # ---------------------------------------------------------- time tree helpers
    def _timetree_toggled(self, *_):
        on = self.fields["timetree"].isChecked()
        for k in ("coalescent", "clock_rate", "clock_std_dev", "clock_filter_iqd", "date_inference",
                  "date_confidence"):
            self.fields[k].setEnabled(on)

    def _root_changed(self, *_):
        self.fields["root_outgroup"].setEnabled(self.fields["root"].currentText() == "outgroup")

    def _metadata_changed(self, path: str):
        """Turn the time tree on/off depending on whether the metadata has a 'date' column."""
        path = (path or "").strip()
        if not os.path.isfile(path):
            self.date_hint.setText("")
            return
        try:
            cols, _ = read_metadata(path, limit=0)
        except Exception:  # noqa: BLE001
            return
        if "date" not in cols:
            self.date_hint.setText("The metadata has no 'date' column, so the time tree is off.")
            if not self._loading_settings:
                self.fields["timetree"].setChecked(False)
        else:
            self.date_hint.setText("")
            if not self._loading_settings and self.rb_virus.isChecked():
                self.fields["timetree"].setChecked(True)

    def _apply_refine_prefs(self, s: ProjectSettings) -> ProjectSettings:
        """Last-used refine options (QSettings) for new projects."""
        types = {f.name: type(getattr(s, f.name)) for f in dc_fields(s)}
        for k in REFINE_PREF_KEYS:
            v = self.settings.value(f"refine/{k}")
            if v is None:
                continue
            try:
                if types[k] is bool:
                    v = str(v).lower() in ("true", "1", "yes")
                elif types[k] is int:
                    v = int(v)
                else:
                    v = str(v)
            except (TypeError, ValueError):
                continue
            if k == "root" and v not in ROOT_MODES:
                continue
            setattr(s, k, v)
        return s

    def _save_refine_prefs(self):
        s = self.collect_settings()
        for k in REFINE_PREF_KEYS:
            self.settings.setValue(f"refine/{k}", getattr(s, k))

    def _organism_changed(self):
        if getattr(self, "_loading_org", False):
            return
        org = "virus" if self.rb_virus.isChecked() else "bacteria"
        d = ProjectSettings.defaults_for(org)
        for key in ("timetree", "run_translate", "clock_filter_iqd", "fill_gaps", "iq_aligned"):
            wdg = self.fields[key]
            if isinstance(wdg, QCheckBox):
                wdg.setChecked(getattr(d, key))
            else:
                wdg.setValue(getattr(d, key))
        self._update_org_labels()

    def _update_org_labels(self):
        virus = self.rb_virus.isChecked()
        wf = self.fields["workflow"].value() if "workflow" in self.fields else "augur"
        self.seq_cell.setVisible(wf != "existing")      # existing tree: its files are chosen on tab 5
        if wf == "existing":
            self.seq_label.setText("Sequences (not used — see tab 5)")
            self.ref_label.setText("Reference (GenBank, for translation)")
        elif wf == "iqtree":
            self.seq_label.setText("Sequences or alignment (FASTA) *")
            self.ref_label.setText("Reference (GenBank, optional: align to it)")
        else:
            self.seq_label.setText("Raw genomes (FASTA) *" if virus else "SNP / core-genome alignment (FASTA) *")
            self.ref_label.setText("Reference (GenBank) *" if virus else "Reference (GenBank, for translation)")
        self.fill_gaps_cb.setEnabled(virus)
        self.org_hint.setText(
            "Virus: give whole genomes; they are aligned to the reference with MAFFT."
            if virus else
            "Bacteria: prepare a core-genome SNP alignment first (e.g. Snippy + snippy-core, or Parsnp). "
            "The align step is skipped. Time-tree is off by default because temporal signal in bacteria is "
            "often weak — turn it on if dates are reliable and you know the clock rate.")
        self.meta_label.setText({"augur": "Metadata (TSV/CSV) *", "iqtree": "Metadata (TSV/CSV, optional — for colours in View)"}
                                .get(wf, "Metadata (TSV/CSV) — needed for the time tree, traits and map"))
        for lab in (self.seq_label, self.ref_label, self.meta_label):
            lab.setStyleSheet("font-weight: 600;" if lab.text().endswith("*") else "")

    def _autodetect_augur(self):
        if self.fields["augur_cmd"].text() in ("", "augur"):
            # prefer the augur installed next to this Python (the installer's own environment)
            here = os.path.dirname(sys.executable)
            found = shutil.which("augur", path=here + os.pathsep + os.path.join(here, "Scripts")) \
                or shutil.which("augur")
            if found:
                self.fields["augur_cmd"].setText(found)

    # ---------------------------------------------------------- project files
    def new_project(self):
        self.project_path = None
        self.load_settings(self._apply_refine_prefs(ProjectSettings.defaults_for("virus")))
        self._autodetect_augur()
        self.setWindowTitle(APP_TITLE)

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open project", os.path.expanduser("~"), PROJECT_EXT)
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                self.load_settings(ProjectSettings.from_json(fh.read()))
        except Exception as e:
            QMessageBox.critical(self, APP_TITLE, f"Couldn't open the project:\n{e}")
            return
        self.project_path = path
        self.setWindowTitle(f"{APP_TITLE} — {os.path.basename(path)}")

    def save_project(self, save_as: bool = False):
        if save_as or not self.project_path:
            s = self.collect_settings()
            start = os.path.join(s.output_dir or os.path.expanduser("~"), f"{s.name}.spbuild.json")
            path, _ = QFileDialog.getSaveFileName(self, "Save project", start, PROJECT_EXT)
            if not path:
                return
            if not path.endswith((".spbuild.json", ".augurgui.json")):
                path += ".spbuild.json"
            self.project_path = path
        with open(self.project_path, "w", encoding="utf-8") as fh:
            fh.write(self.collect_settings().to_json())
        self.setWindowTitle(f"{APP_TITLE} — {os.path.basename(self.project_path)}")
        self.statusBar().showMessage("Project saved", 4000)

    # ---------------------------------------------------------- checks
    def _augur_env(self, augur_cmd: str) -> QProcessEnvironment:
        """Put augur's folder first on PATH so mafft/iqtree from the same conda env are found."""
        env = QProcessEnvironment.systemEnvironment()
        d = os.path.dirname(augur_cmd)
        if d:
            env.insert("PATH", d + os.pathsep + env.value("PATH", ""))
        return env

    def check_augur(self):
        if self._use_wsl():
            self._check_wsl_engine()
            return
        cmd = self.fields["augur_cmd"].text() or "augur"
        p = QProcess(self)
        p.setProcessEnvironment(self._augur_env(cmd))
        p.start(cmd, ["--version"])
        if not p.waitForFinished(30000) or p.exitCode() != 0:
            QMessageBox.warning(self, APP_TITLE,
                                "Couldn't run augur.\nCheck that it's installed and that you chose the augur "
                                "file inside the right conda environment.")
            return
        ver = bytes(p.readAllStandardOutput()).decode().strip()
        path = self._augur_env(cmd).value("PATH")
        extra = ""
        if not shutil.which("seqkit", path=path):
            extra += "\n⚠️ seqkit not found (newer Augur needs it to read FASTA in index/filter)"
        if not shutil.which("mafft", path=path):
            extra += "\n⚠️ mafft not found (needed for virus mode)"
        if not find_tool("iqtree", path):
            extra += "\n⚠️ iqtree not found"
        opt = [t for t in OPTIONAL_TOOLS if not find_tool(t, path)]
        if opt:
            extra += "\nℹ️ not found (only needed to add sequences with EPA-ng / UShER): " + ", ".join(opt)
        QMessageBox.information(self, APP_TITLE, f"Found {ver}{extra}")

    def _check_fasta(self, s: ProjectSettings) -> str:
        if s.workflow == "existing":
            return s.existing_alignment
        return s.sequences

    def run_data_check(self):
        s = self.collect_settings()
        fasta = self._check_fasta(s)
        for v in self.check_metrics.values():
            v.setText("—")
        if not (os.path.isfile(fasta) and os.path.isfile(s.metadata)):
            self.check_src.setText("")
            self.check_out.setPlainText("Choose a FASTA file and a metadata file on tab 1 first.")
            self.meta_table.setModel(QStandardItemModel())
            return
        self.check_src.setText(f"{os.path.basename(fasta)} ↔ {os.path.basename(s.metadata)} "
                               f"(column: {s.metadata_id_column or 'strain'})")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            report = check_inputs(fasta, s.metadata, s.metadata_id_column)
            problems = (len(report.duplicate_fasta_ids) + len(report.only_in_fasta) + len(report.only_in_metadata)
                        + len(report.bad_dates) + (0 if report.id_column_found else 1))
            self.check_metrics["fasta"].setText(str(report.n_sequences))
            self.check_metrics["meta"].setText(str(report.n_metadata))
            self.check_metrics["matched"].setText(str(report.n_matched))
            self.check_metrics["problems"].setText(str(problems))
            colour = "#2e7d32" if problems == 0 else "#a15c00"
            self.check_metrics["problems"].setStyleSheet(f"color: {colour};")
            text = report.to_text().split("\n", 3)
            body = text[3] if len(text) > 3 else ""
            self.check_out.setPlainText(body or "✅ No problems found — names and dates look fine.")
            bad = set(report.only_in_metadata) | set(report.bad_dates)
            cols, rows = read_metadata(s.metadata, limit=200)
            idc = s.metadata_id_column if s.metadata_id_column in cols else next(
                (c for c in ("strain", "name", "accession") if c in cols), cols[0] if cols else "")
            model = QStandardItemModel(len(rows), len(cols))
            model.setHorizontalHeaderLabels(cols)
            red = QColor("#fbe3e3")
            for r, row in enumerate(rows):
                flag = (row.get(idc) or "").strip() in bad
                for c, col in enumerate(cols):
                    it = QStandardItem(row.get(col) or "")
                    if flag:
                        it.setBackground(red)
                    model.setItem(r, c, it)
            self.meta_table.setModel(model)
            self.meta_table.resizeColumnsToContents()
        except Exception as e:
            self.check_out.setPlainText(f"Couldn't read the files: {e}")
        finally:
            QApplication.restoreOverrideCursor()

    # ---------------------------------------------------------- run
    def _refresh_steps(self) -> List[Step]:
        s = self.collect_settings()
        self.all_steps = build_steps(s) if s.output_dir else []
        self.step_list.clear()
        for st in self.all_steps:
            done = all(os.path.exists(o) for o in st.outputs)
            self.step_list.addItem(QListWidgetItem(("✅ " if done else "⬜ ") + st.title))
        self._update_results()
        return self.all_steps

    def run_from_selected(self):
        self.start_run(max(self.step_list.currentRow(), 0))

    def start_run(self, start_index: int = 0):
        if self.proc and self.proc.state() != QProcess.NotRunning:
            return
        s = self.collect_settings()
        errs = validate_settings(s)
        if self._use_wsl():
            unc = [v for v in (s.sequences, s.metadata, s.reference, s.output_dir, s.exclude_file,
                               s.auspice_config, s.lat_longs, s.colors, s.clades_file, s.existing_tree,
                               s.existing_alignment, s.new_sequences) if v and is_unc(v)]
            if unc:
                errs.append("Network paths (\\\\server\\…) can't be used by the WSL engine — copy the files "
                            "to a local drive or a mapped drive letter: " + ", ".join(unc))
        if (not errs and self._use_wsl() and s.workflow == "existing" and s.existing_mode == "add"
                and s.placement == "usher" and wsl_version() == 1):
            errs.append(USHER_WSL1)
        if not errs and not self._use_wsl():
            path = self._augur_env(s.augur_cmd).value("PATH")
            need = sorted({st.args[0] for st in build_steps(s) if st.func is None and st.args[0] != s.augur_cmd})
            missing = [n for n in need if not find_tool(n, path)]
            if missing:
                errs.append("Not installed in this environment: " + ", ".join(missing) +
                            " (reinstall SmartPhylo, or install them with conda in Augur's environment)")
        if errs:
            QMessageBox.warning(self, APP_TITLE, "Can't run yet:\n• " + "\n• ".join(errs))
            return
        if self._use_wsl() and not self._engine_ready(ask=True):
            return
        self._save_refine_prefs()
        self.tabs.setCurrentIndex(RUN_TAB)
        steps = self._refresh_steps()
        os.makedirs(os.path.join(s.output_dir, "results"), exist_ok=True)
        os.makedirs(os.path.join(s.output_dir, "auspice"), exist_ok=True)
        # keep the settings and commands next to the results for traceability
        with open(os.path.join(s.output_dir, "run_settings.spbuild.json"), "w", encoding="utf-8") as fh:
            fh.write(s.to_json())
        with open(os.path.join(s.output_dir, "run_commands.sh"), "w", encoding="utf-8") as fh:
            fh.write(shell_preview(steps))
        self.queue = list(enumerate(steps))[start_index:]
        self.log.clear()
        self._set_running(True)
        self._env = self._augur_env(s.augur_cmd)
        self._next_step()

    def _next_step(self):
        if not self.queue:
            self._set_running(False)
            self._log("\n=== All steps finished ===", "#2e7d32")
            self._update_results()
            self.statusBar().showMessage("Done — click 'Open in SmartPhylo View' to see the result")
            return
        idx, st = self.queue.pop(0)
        self.current_index, self.current = idx, st
        self.step_list.item(idx).setText("⏳ " + st.title)
        self.step_list.setCurrentRow(idx)
        self._log(f"\n=== {st.title} ===", "#1565c0")
        make_dirs(st)
        if st.func is not None:          # done by SmartPhylo Build itself (fast)
            try:
                msg = st.func() or ""
            except Exception as e:  # noqa: BLE001
                self._log(f"{type(e).__name__}: {e}", "#c62828")
                self._step_finished(1, QProcess.NormalExit)
                return
            if msg:
                self._log(msg, "#2e7d32")
            QTimer.singleShot(0, lambda: self._step_finished(0, QProcess.NormalExit))
            return
        wsl = self._use_wsl()
        if wsl:      # in WSL the stdout redirection happens inside Linux
            args = wsl_wrap(st.args, stdout=st.stdout)
        else:
            args = resolve_args(st.args, self._env.value("PATH"))
        self._log(("[WSL] $ " if self._use_wsl() else "$ ") + as_text(st.args) +
                  (f" > {st.stdout}" if st.stdout else ""), "#555555")
        self.proc = QProcess(self)
        self.proc.setProcessEnvironment(self._env)
        if st.stdout and not wsl:        # e.g. MAFFT writes the alignment to stdout
            self.proc.setStandardOutputFile(st.stdout)
            self.proc.readyReadStandardError.connect(self._read_stderr)
        else:
            self.proc.setProcessChannelMode(QProcess.MergedChannels)
            self.proc.readyReadStandardOutput.connect(self._read_output)
        self.proc.finished.connect(self._step_finished)
        self.proc.errorOccurred.connect(self._proc_error)
        self.proc.start(args[0], args[1:])
        self.statusBar().showMessage(f"Running: {st.title}")

    def _read_stderr(self):
        data = _decode(bytes(self.proc.readAllStandardError()))
        self.log.moveCursor(QTextCursor.End)
        self.log.insertPlainText(data)
        self.log.ensureCursorVisible()

    def _read_output(self):
        data = _decode(bytes(self.proc.readAllStandardOutput()))
        self.log.moveCursor(QTextCursor.End)
        self.log.insertPlainText(data)
        self.log.ensureCursorVisible()

    def _step_finished(self, code: int, status):
        st = self.current
        missing = [o for o in st.outputs if not os.path.exists(o)]
        if code == 0 and status == QProcess.NormalExit and missing:
            self._log("Expected output was not written: " + ", ".join(missing), "#c62828")
            code = 1
        if code == 0 and status == QProcess.NormalExit:
            self.step_list.item(self.current_index).setText("✅ " + st.title)
            if st.key in ("refine", "export", "iqtree", "place", "mark"):
                self._update_results(log=st.key in ("refine", "iqtree", "mark"))
            self._next_step()
        else:
            self.step_list.item(self.current_index).setText("❌ " + st.title)
            self._log(f"Step failed (exit code {code}). Read the messages above, fix the problem, "
                      "then select this step and click 'Run from selected step'.", "#c62828")
            self.queue = []
            self._set_running(False)
            self.statusBar().showMessage("A step failed")

    def _proc_error(self, err):
        if err == QProcess.FailedToStart:
            self._log("Couldn't start the command. " + ("Is WSL enabled? See Settings → Set up Augur engine (WSL)."
                      if self._use_wsl() else "Check the augur path on the Project tab."), "#c62828")
            self.queue = []
            self._set_running(False)

    def stop_run(self):
        self.queue = []
        if self.proc and self.proc.state() != QProcess.NotRunning:
            self.proc.kill()
            self._log("Cancelled by user", "#c62828")

    def _set_running(self, running: bool):
        self.btn_run.setEnabled(not running)
        self.btn_run_from.setEnabled(not running)
        self.btn_stop.setEnabled(running)

    def _log(self, text: str, color: str = "#000000"):
        self.log.appendHtml(f'<span style="color:{color}">{_html(text)}</span>')

    # ---------------------------------------------------------- outputs
    def save_script(self):
        s = self.collect_settings()
        if not s.output_dir:
            QMessageBox.information(self, APP_TITLE, "Choose an output folder first.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save script",
                                              os.path.join(s.output_dir, f"{s.name}.sh"), "Shell (*.sh)")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(shell_preview(build_steps(s)))
            self.statusBar().showMessage(f"Saved {path}", 4000)

    def open_output(self):
        d = self.collect_settings().output_dir
        if d and os.path.isdir(d):
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    def view_auspice(self):
        s = self.collect_settings()
        auspice_dir = os.path.join(s.output_dir, "auspice")
        out_json = os.path.join(auspice_dir, f"{s.name}.json")
        if not os.path.isfile(out_json):
            QMessageBox.information(self, APP_TITLE, "No results yet — run through the export step first.")
            return
        auspice = shutil.which("auspice", path=self._augur_env(s.augur_cmd).value("PATH"))
        if auspice:
            if not (self.auspice_proc and self.auspice_proc.state() != QProcess.NotRunning):
                self.auspice_proc = QProcess(self)
                self.auspice_proc.start(auspice, ["view", "--datasetDir", auspice_dir])
            QTimer.singleShot(3000, lambda: webbrowser.open(f"http://localhost:4000/{s.name}"))
            self.statusBar().showMessage("Opening Auspice in your browser…", 5000)
        else:
            QMessageBox.information(
                self, APP_TITLE,
                "Auspice isn't installed on this computer.\n\nI'll open auspice.us and the output folder — "
                f"drag {s.name}.json onto the page.\n(The file is processed in your browser, not uploaded.)")
            webbrowser.open("https://auspice.us")
            QDesktopServices.openUrl(QUrl.fromLocalFile(auspice_dir))

    # ---------------------------------------------------------- WSL engine (Windows)
    def _use_wsl(self) -> bool:
        return is_windows() and str(self.settings.value("engine/wsl", "true")).lower() in ("true", "1")

    def _check_engine_startup(self):
        names = installed_distros()
        if names is not None and DISTRO in names:
            return
        if QMessageBox.question(self, APP_TITLE, "The Augur engine (WSL) isn't set up on this computer yet.\n\n"
                                "Set it up now? It takes a few minutes and needs no administrator rights "
                                "if WSL is already enabled.") == QMessageBox.Yes:
            self.setup_engine()

    def _engine_ready(self, ask: bool = False) -> bool:
        names = installed_distros()
        if names is None:
            QMessageBox.warning(self, APP_TITLE, WSL_HELP)
            return False
        if DISTRO in names:
            return True
        if ask and QMessageBox.question(self, APP_TITLE, "The Augur engine (WSL) isn't set up yet. "
                                        "Set it up now?") == QMessageBox.Yes:
            self.setup_engine()
        return False

    def _check_wsl_engine(self):
        if not self._engine_ready():
            if installed_distros() is not None:
                QMessageBox.information(self, APP_TITLE, "WSL is enabled but the Augur engine isn't set up.\n"
                                        "Use Settings → Set up Augur engine (WSL)….")
            return
        p = QProcess(self)
        cmd = wsl_wrap(["augur", "--version"])
        p.start(cmd[0], cmd[1:])
        if not p.waitForFinished(120000) or p.exitCode() != 0:
            QMessageBox.warning(self, APP_TITLE, "The Augur engine didn't respond:\n" +
                                _decode(bytes(p.readAllStandardError() + p.readAllStandardOutput()))[-800:])
            return
        ver = _decode(bytes(p.readAllStandardOutput())).strip()
        q = QProcess(self)
        cmd = wsl_tool_check_cmd()
        q.start(cmd[0], cmd[1:])
        q.waitForFinished(60000)
        found = dict(line.split("\t", 1) for line in _decode(bytes(q.readAllStandardOutput())).splitlines()
                     if "\t" in line)
        missing = [t for t in ("seqkit", "mafft", "FastTree", "epa-ng", "gappa", "usher", "faToVcf")
                   if not found.get(t)]
        if not found.get("iqtree"):
            missing.append("iqtree (reinstall the engine: Settings → Set up Augur engine)")
        extra = ("\n⚠️ missing in the engine: " + ", ".join(missing)) if missing else "\nAll tools found."
        QMessageBox.information(self, APP_TITLE, f"Found {ver} (WSL engine '{DISTRO}'){extra}")

    def setup_engine(self):
        if not is_windows():
            QMessageBox.information(self, APP_TITLE, "The WSL engine is only used on Windows.")
            return
        if self.proc and self.proc.state() != QProcess.NotRunning:
            QMessageBox.information(self, APP_TITLE, "Wait for the current run to finish first.")
            return
        names = installed_distros()
        if names is None:
            QMessageBox.warning(self, APP_TITLE, WSL_HELP)
            return
        tar = bundled_engine_tar()
        if tar is None:
            path, _ = QFileDialog.getOpenFileName(self, "Choose augur-engine.tar.gz", os.path.expanduser("~"),
                                                  "Engine (*.tar.gz *.tar);;All files (*)")
            if not path:
                return
            tar = path
        cmds = [[wsl_exe() or "wsl.exe", "--unregister", old] for old in OLD_DISTROS if old in names]
        if DISTRO in names:
            if QMessageBox.question(self, APP_TITLE, f"The engine '{DISTRO}' is already set up. Reinstall it? "
                                    "Your data and results on Windows are not affected.") != QMessageBox.Yes:
                return
            cmds.append([wsl_exe() or "wsl.exe", "--unregister", DISTRO])
        dest = default_install_dir()
        os.makedirs(dest, exist_ok=True)
        cmds.append(import_cmd(str(tar), dest))
        self.tabs.setCurrentIndex(RUN_TAB)
        self.log.clear()
        self._log(f"=== Setting up the Augur engine (WSL distribution '{DISTRO}') ===", "#1565c0")
        self._aux = cmds
        self._set_running(True)
        self._next_aux()

    def _next_aux(self):
        if not self._aux:
            self._set_running(False)
            self._log("Engine ready. Use 'Check' on the Project tab to confirm the tools.", "#2e7d32")
            self.statusBar().showMessage("Augur engine (WSL) is set up", 6000)
            return
        cmd = self._aux.pop(0)
        self._log("$ " + " ".join(cmd), "#555555")
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._read_output)
        self.proc.finished.connect(self._aux_finished)
        self.proc.start(cmd[0], cmd[1:])

    def _aux_finished(self, code: int, status):
        if code == 0 and status == QProcess.NormalExit:
            self._next_aux()
        else:
            self._aux = []
            self._set_running(False)
            self._log(f"Engine setup failed (exit code {code}). If WSL was just enabled, restart Windows and "
                      "try again.", "#c62828")

    # ---------------------------------------------------------- results panel
    def _update_results(self, log: bool = False):
        s = self.collect_settings()
        if not s.output_dir:
            return
        js, _ = view_paths(s)
        has_json = os.path.isfile(js)
        self.btn_smartphylo.setEnabled(has_json)
        self.res_json.setText(js if has_json else "—")
        info = []
        rep = read_iqtree_report(iqtree_report_path(s)) if iqtree_report_path(s) else {}
        if rep.get("model"):
            info.append(f"IQ-TREE model {rep['model']}")
        if rep.get("logl") is not None:
            info.append(f"log-likelihood {rep['logl']:.2f}")
        if s.workflow == "existing" and s.existing_mode == "add":
            ps = placement_summary(os.path.join(s.output_dir, "results", "new_samples.json"))
            if ps:
                info.append(ps)
        self.res_tree.setText(" · ".join(info) or "—")
        if log and info:
            self._log("Tree: " + self.res_tree.text(), "#2e7d32")
        node = refine_node_data_path(s)
        if not s.uses_augur_tail() or not os.path.isfile(node):
            self.res_clock.setText("—")
            self.res_root.setText("—")
            return
        try:
            r = read_refine_summary(node, refine_tree_path(s))
        except (OSError, ValueError) as e:
            self.res_clock.setText("—")
            self.res_root.setText(f"Couldn't read {os.path.basename(node)}: {e}")
            return
        self.res_clock.setText(r.clock_text(fixed=bool(s.clock_rate)) if r.timetree else "— (no time tree)")
        self.res_root.setText(r.root_text())
        if log and r.timetree:
            self._log(f"Clock rate: {self.res_clock.text()} · Root date: {self.res_root.text()}", "#2e7d32")

    # ---------------------------------------------------------- SmartPhylo
    def _smartphylo(self) -> Optional[str]:
        p = smartphylo_path(str(self.settings.value("smartphylo/path", "") or ""))
        if p is None:
            QMessageBox.critical(self, APP_TITLE,
                                 "SmartPhylo View (SmartPhylo.html) wasn't found.\n\nChoose it with Settings → SmartPhylo View location….")
            return None
        return str(p)

    def open_run_in_smartphylo(self):
        s = self.collect_settings()
        tree, meta = view_paths(s)
        if not os.path.isfile(tree):
            QMessageBox.information(self, APP_TITLE, "No result yet — run all steps first.")
            self._update_results()
            return
        self._open_in_smartphylo(tree, s.output_dir, meta)

    def open_tree_in_smartphylo(self):
        start = self.collect_settings().output_dir or os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, "Open tree in SmartPhylo View", start, TREE_F)
        if path:
            self._open_in_smartphylo(path, os.path.dirname(path), None)

    def _open_in_smartphylo(self, tree: str, out_dir: str, metadata: Optional[str]):
        sp = self._smartphylo()
        if not sp:
            return
        page = None
        for target in (out_dir, tempfile.gettempdir()):   # fall back to a temp folder if out_dir is read-only
            try:
                page = open_in_smartphylo(sp, tree, out_dir=target, metadata_file=metadata, open_browser=False)
                break
            except FileNotFoundError as e:
                QMessageBox.warning(self, APP_TITLE, f"File not found:\n{e.filename or tree}")
                return
            except PermissionError:
                continue
            except UnicodeDecodeError:
                QMessageBox.warning(self, APP_TITLE, f"{os.path.basename(tree)} isn't a text tree file "
                                    "(Auspice JSON, Nexus or Newick).")
                return
            except ValueError as e:   # too large, or not a SmartPhylo page
                QMessageBox.warning(self, APP_TITLE, str(e))
                return
            except OSError as e:
                QMessageBox.warning(self, APP_TITLE, f"Couldn't write the SmartPhylo View page:\n{e}")
                return
        if page is None:
            QMessageBox.warning(self, APP_TITLE, "Couldn't write the SmartPhylo View page: no writable folder.")
            return
        try:
            opened = webbrowser.open(page.resolve().as_uri())
        except webbrowser.Error:
            opened = False
        if not opened:
            QMessageBox.warning(self, APP_TITLE, "No web browser could be opened. The page was saved here — "
                                f"open it in any browser:\n{page}")
            return
        self.statusBar().showMessage(f"Opened {page.name} in your browser", 6000)

    def choose_smartphylo(self):
        cur = str(self.settings.value("smartphylo/path", "") or "") or str(bundled_smartphylo() or "")
        path, _ = QFileDialog.getOpenFileName(self, "Choose SmartPhylo View (SmartPhylo.html)", os.path.dirname(cur) or
                                              os.path.expanduser("~"), "HTML (*.html *.htm)")
        if path:
            self.settings.setValue("smartphylo/path", path)
            self.statusBar().showMessage(f"SmartPhylo View: {path}", 6000)

    def reset_smartphylo(self):
        self.settings.remove("smartphylo/path")
        b = bundled_smartphylo()
        self.statusBar().showMessage(f"SmartPhylo View: bundled copy ({b})" if b else
                                     "Bundled SmartPhylo View not found", 6000)

    def about(self):
        QMessageBox.about(self, "About SmartPhylo Build",
                          f"<b>SmartPhylo Build {__version__}</b><br>"
                          "Build phylogenetic trees and time trees from sequences, for viruses and bacteria.<br><br>"
                          "Part of the SmartPhylo suite, with <b>SmartPhylo View</b> for viewing and styling trees.<br><br>"
                          "Developer: <b>Dr. Worawat Dangsagul, Ph.D.</b><br>"
                          "E-mail: <a href='mailto:worawat.d@dmsc.mail.go.th'>worawat.d@dmsc.mail.go.th</a><br><br>"
                          "Powered by <a href='https://docs.nextstrain.org/projects/augur/'>Nextstrain Augur</a>, "
                          "TreeTime, MAFFT, IQ-TREE, FastTree, SeqKit, EPA-ng, gappa and UShER. SmartPhylo is not affiliated with "
                          "or endorsed by Nextstrain.")

    # ---------------------------------------------------------- misc
    def _tab_changed(self, i: int):
        if i == RUN_TAB and not self.btn_stop.isEnabled():
            self._refresh_steps()
        if i == CHECK_TAB:                 # check again whenever the tab is opened (files may have changed)
            self.run_data_check()

    def closeEvent(self, e):
        if self.proc and self.proc.state() != QProcess.NotRunning:
            if QMessageBox.question(self, APP_TITLE, "A run is in progress. Stop it and quit?") != QMessageBox.Yes:
                e.ignore()
                return
            self.proc.kill()
        if self.auspice_proc and self.auspice_proc.state() != QProcess.NotRunning:
            self.auspice_proc.kill()
        self._save_refine_prefs()
        super().closeEvent(e)


def _html(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main():
    app = QApplication(sys.argv)
    f = app.font()
    if 0 < f.pointSizeF() < 10.5:          # Windows/Linux defaults (9–10 pt) are small; macOS is already larger
        f.setPointSizeF(10.5)
        app.setFont(f)
    app.setApplicationName(APP_TITLE)
    app.setOrganizationName("SmartPhylo")
    ico = icon_path("build", "ico" if is_windows() else "png")
    if ico:
        app.setWindowIcon(QIcon(str(ico)))
    win = MainWindow()
    win.show()
    marker = os.environ.get("SMARTPHYLO_SELFTEST")
    if marker:   # used by the installer tests: prove the window really opened, then quit
        def _done():
            with open(marker, "w", encoding="utf-8") as fh:
                fh.write(f"ok {__version__} {win.windowTitle()}")
            app.quit()
        QTimer.singleShot(2000, _done)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
