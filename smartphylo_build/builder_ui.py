"""
Metadata builder tab: create a metadata TSV from FASTA headers,
pasted spreadsheet data, or an existing table.
"""
from __future__ import annotations

import os
from typing import Callable, Dict, List

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .geo import (
    add_region_columns, build_lat_longs, standardise_countries, standardise_provinces, write_lat_longs,
)

from .metabuild import (
    DEFAULT_COLUMNS, IGNORE, merge_table, normalize_date, problems, read_fasta_headers,
    rows_from_headers, split_header, write_renamed_fasta, write_tsv,
)

DELIMITERS = [("| (pipe)", "|"), ("_ (underscore)", "_"), ("/ (slash)", "/"),
              ("- (hyphen)", "-"), ("space", " "), ("none — name only", "")]
TARGETS = [IGNORE, "strain", "date", "country", "region", "division", "location",
           "host", "lineage", "serotype", "accession"]


class PasteTable(QTableWidget):
    """Table that accepts multi-cell paste from Excel / Google Sheets (Ctrl+V) and Delete to clear."""

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.Paste):
            self._paste()
        elif e.matches(QKeySequence.Copy):
            self._copy()
        elif e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and not self.state() == QAbstractItemView.EditingState:
            for it in self.selectedItems():
                it.setText("")
        else:
            super().keyPressEvent(e)

    def _paste(self):
        text = QApplication.clipboard().text()
        if not text:
            return
        lines = text.rstrip("\n").split("\n")
        r0 = max(self.currentRow(), 0)
        c0 = max(self.currentColumn(), 0)
        need = r0 + len(lines)
        if need > self.rowCount():
            self.setRowCount(need)
        for i, line in enumerate(lines):
            for j, val in enumerate(line.rstrip("\r").split("\t")):
                c = c0 + j
                if c >= self.columnCount():
                    break
                self.setItem(r0 + i, c, QTableWidgetItem(val.strip()))

    def _copy(self):
        rng = self.selectedRanges()
        if not rng:
            return
        r = rng[0]
        rows = []
        for i in range(r.topRow(), r.bottomRow() + 1):
            rows.append("\t".join((self.item(i, j).text() if self.item(i, j) else "")
                                  for j in range(r.leftColumn(), r.rightColumn() + 1)))
        QApplication.clipboard().setText("\n".join(rows))


class MetadataBuilder(QWidget):
    def __init__(self, get_fasta: Callable[[], str], use_metadata: Callable[[str], None],
                 use_sequences: Callable[[str], None], get_output_dir: Callable[[], str],
                 set_geo: Callable[[str, str], None] = None, parent=None):
        super().__init__(parent)
        self.set_geo = set_geo
        self.get_fasta, self.use_metadata, self.get_output_dir = get_fasta, use_metadata, get_output_dir
        self.use_sequences = use_sequences
        self.headers: List[str] = []
        self.fasta_path = ""
        self.rename: Dict[str, str] = {}
        self.map_boxes: List[QComboBox] = []

        v = QVBoxLayout(self)

        # ---- step 1: start from FASTA
        g = QGroupBox("1. Start from your sequences")
        gv = QVBoxLayout(g)
        row = QHBoxLayout()
        b = QPushButton("Load names from FASTA")
        b.setToolTip("Uses the sequence file chosen on the Project tab")
        b.clicked.connect(self.load_fasta)
        row.addWidget(b)
        row.addWidget(QLabel("Header delimiter"))
        self.delim = QComboBox()
        for label, _ in DELIMITERS:
            self.delim.addItem(label)
        self.delim.currentIndexChanged.connect(self._rebuild_mapping)
        row.addWidget(self.delim)
        self.btn_parse = QPushButton("Fill table from headers")
        self.btn_parse.clicked.connect(self.parse_headers)
        row.addWidget(self.btn_parse)
        row.addStretch()
        gv.addLayout(row)
        self.example = QLabel("Example header: —")
        self.example.setStyleSheet("color: #666; font-family: monospace;")
        gv.addWidget(self.example)
        self.map_area = QWidget()
        self.map_layout = QHBoxLayout(self.map_area)
        self.map_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidget(self.map_area)
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(70)
        gv.addWidget(scroll)
        v.addWidget(g)

        # ---- step 2: edit
        g = QGroupBox("2. Fill in and fix")
        gv = QVBoxLayout(g)
        row = QHBoxLayout()
        for text, slot in [("Import table to merge…", self.import_table),
                           ("Add column", self.add_column),
                           ("Remove column", self.remove_column),
                           ("Set value for selected", self.fill_selected),
                           ("Add rows", self.add_rows),
                           ("Delete selected rows", self.delete_rows)]:
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        gv.addLayout(row)
        row = QHBoxLayout()
        b = QPushButton("Standardise dates")
        b.clicked.connect(self.fix_dates)
        row.addWidget(b)
        self.day_first = QCheckBox("Day before month (15/03/2024)")
        self.day_first.setChecked(True)
        row.addWidget(self.day_first)
        self.be = QComboBox()
        self.be.addItems(["Buddhist years: auto-detect (2567 → 2024)", "Always Buddhist years", "Never Buddhist years"])
        row.addWidget(self.be)
        row.addStretch()
        gv.addLayout(row)
        hint = QLabel("Tip: copy cells from Excel or Google Sheets, click a cell here, and press Ctrl+V. "
                      "Dates that can't be read stay highlighted in red.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #666;")
        gv.addWidget(hint)
        self.table = PasteTable(0, 0)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        gv.addWidget(self.table, 1)
        v.addWidget(g, 1)

        # ---- step 3: map
        g = QGroupBox("3. Map locations (Thailand provinces built in)")
        gv = QVBoxLayout(g)
        row = QHBoxLayout()
        row.addWidget(QLabel("Province column"))
        self.prov_col = QComboBox()
        self.prov_col.setMinimumWidth(110)
        row.addWidget(self.prov_col)
        b = QPushButton("Standardise place names")
        b.setToolTip("Thai or variant spellings → standard English names (เชียงใหม่ → Chiang Mai, ไทย → Thailand)")
        b.clicked.connect(self.standardise_places)
        row.addWidget(b)
        b = QPushButton("Add region and health region")
        b.setToolTip("Adds region_th (6 regions) and health_region (เขตสุขภาพ 1–13) columns from the province")
        b.clicked.connect(self.add_regions)
        row.addWidget(b)
        row.addStretch()
        gv.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Show on map"))
        self.map_cols = QLineEdit("division country")
        self.map_cols.setToolTip("Columns to place on the map, separated by spaces")
        row.addWidget(self.map_cols, 1)
        self.worldwide = QCheckBox("Also search worldwide places")
        self.worldwide.setToolTip("Optional: ~15,000 countries, states and cities from Nextstrain's list. "
                                  "Off by default; Thai provinces are always searched.")
        row.addWidget(self.worldwide)
        b = QPushButton("Make lat_longs.tsv…")
        b.clicked.connect(self.make_lat_longs)
        row.addWidget(b)
        gv.addLayout(row)
        hint = QLabel("Nextstrain convention: province goes in 'division', continent in 'region'. "
                      "Use region_th or health_region for Thai regions.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #666;")
        gv.addWidget(hint)
        v.addWidget(g)

        # ---- step 4: save
        row = QHBoxLayout()
        b = QPushButton("Check table")
        b.clicked.connect(self.check)
        row.addWidget(b)
        b = QPushButton("Save as TSV and use for this project")
        b.clicked.connect(self.save)
        row.addWidget(b)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        v.addLayout(row)

        self.set_table(list(DEFAULT_COLUMNS), [])

    # ---------------------------------------------------------- table <-> data
    def columns(self) -> List[str]:
        return [self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())]

    def rows(self) -> List[Dict[str, str]]:
        cols = self.columns()
        out = []
        for r in range(self.table.rowCount()):
            row = {c: (self.table.item(r, i).text().strip() if self.table.item(r, i) else "")
                   for i, c in enumerate(cols)}
            if any(row.values()):
                out.append(row)
        return out

    def set_table(self, columns: List[str], rows: List[Dict[str, str]]):
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, col in enumerate(columns):
                self.table.setItem(r, c, QTableWidgetItem(row.get(col, "")))
        self.table.resizeColumnsToContents()
        self.status.setText(f"{len(rows)} rows")
        self._refresh_geo_cols()

    # ---------------------------------------------------------- FASTA
    def load_fasta(self):
        path = self.get_fasta()
        if not path or not os.path.isfile(path):
            path, _ = QFileDialog.getOpenFileName(self, "Choose FASTA", os.path.expanduser("~"),
                                                  "FASTA (*.fasta *.fa *.fna *.fas *.gz);;All files (*)")
            if not path:
                return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.headers = read_fasta_headers(path)
            self.fasta_path = path
            self.rename = {}
        finally:
            QApplication.restoreOverrideCursor()
        if not self.headers:
            QMessageBox.warning(self, "Metadata builder", "No sequences found in that file.")
            return
        # guess delimiter from the first header
        h = self.headers[0]
        for i, (_, d) in enumerate(DELIMITERS):
            if d and d != " " and h.count(d) >= 1:
                self.delim.setCurrentIndex(i)
                break
        else:
            self.delim.setCurrentIndex(len(DELIMITERS) - 1)
        self._rebuild_mapping()
        cols, rows = rows_from_headers(self.headers, "", [])
        existing = self.columns()
        for c in existing:
            for r in rows:
                r.setdefault(c, "")
        self.set_table(existing if "strain" in existing else ["strain"] + existing, rows)
        self.status.setText(f"Loaded {len(rows)} names. Map header fields above if they contain dates or places.")

    def _rebuild_mapping(self):
        while self.map_layout.count():
            w = self.map_layout.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.map_boxes = []
        if not self.headers:
            return
        d = DELIMITERS[self.delim.currentIndex()][1]
        fields = split_header(self.headers[0], d)
        self.example.setText(f"Example header: {self.headers[0]}")
        guess = _guess_targets(fields)
        for i, f in enumerate(fields):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 6, 0)
            lab = QLabel(f if len(f) <= 18 else f[:17] + "…")
            lab.setStyleSheet("font-family: monospace;")
            cb = QComboBox()
            cb.setEditable(True)
            cb.addItems(TARGETS)
            cb.setCurrentText(guess[i])
            bl.addWidget(lab)
            bl.addWidget(cb)
            self.map_layout.addWidget(box)
            self.map_boxes.append(cb)
        self.map_layout.addStretch()

    def parse_headers(self):
        if not self.headers:
            QMessageBox.information(self, "Metadata builder", "Load names from a FASTA file first.")
            return
        d = DELIMITERS[self.delim.currentIndex()][1]
        mapping = [cb.currentText().strip() or IGNORE for cb in self.map_boxes]
        cols, rows = rows_from_headers(self.headers, d, mapping)
        # keep any extra columns already in the table and their values
        old_cols, old_rows = self.columns(), {r.get("strain"): r for r in self.rows()}
        for c in old_cols:
            if c not in cols:
                cols.append(c)
        for r in rows:
            prev = old_rows.get(r["strain"], {})
            for c in cols:
                if not r.get(c):
                    r[c] = prev.get(c, "")
        self.rename = {}
        if "strain" in mapping:
            for h, r in zip(self.headers, rows):
                orig = h.split()[0] if h.split() else ""
                if r["strain"] and r["strain"] != orig:
                    self.rename[orig] = r["strain"]
        self.set_table(cols, rows)
        msg = f"Filled {len(rows)} rows from headers. Use 'Standardise dates' next."
        if self.rename:
            msg += " Short strain names will also be written to a renamed FASTA when you save."
        self.status.setText(msg)

    # ---------------------------------------------------------- editing
    def import_table(self):
        path, _ = QFileDialog.getOpenFileName(self, "Table to merge", os.path.expanduser("~"),
                                              "Table (*.tsv *.csv *.txt);;All files (*)")
        if not path:
            return
        cols, rows = self.columns(), self.rows()
        if not rows:
            QMessageBox.information(self, "Metadata builder",
                                    "Load names from FASTA first, then merge a table into them by strain name.\n\n"
                                    "Tip: save Excel files as CSV before importing.")
            return
        try:
            cols, rows, n = merge_table(cols, rows, path)
        except Exception as e:
            QMessageBox.critical(self, "Metadata builder", f"Couldn't read that file:\n{e}")
            return
        self.set_table(cols, rows)
        self.status.setText(f"Merged: {n} of {len(rows)} strains matched (first column of the file is used "
                            f"if it has no 'strain' column). Only empty cells were filled.")

    def add_column(self):
        name, ok = QInputDialog.getText(self, "Add column", "Column name (e.g. host, lineage, hospital):")
        name = name.strip().replace(" ", "_")
        if ok and name and name not in self.columns():
            c = self.table.columnCount()
            self.table.insertColumn(c)
            self.table.setHorizontalHeaderItem(c, QTableWidgetItem(name))
            self._refresh_geo_cols()

    def remove_column(self):
        c = self.table.currentColumn()
        if c < 0:
            return
        name = self.table.horizontalHeaderItem(c).text()
        if name == "strain":
            QMessageBox.information(self, "Metadata builder", "The strain column is required.")
            return
        if QMessageBox.question(self, "Remove column", f"Remove column '{name}'?") == QMessageBox.Yes:
            self.table.removeColumn(c)
            self._refresh_geo_cols()

    def fill_selected(self):
        items = self.table.selectedIndexes()
        if not items:
            QMessageBox.information(self, "Metadata builder", "Select cells first (drag, or Shift/Ctrl-click).")
            return
        val, ok = QInputDialog.getText(self, "Set value", f"Value for {len(items)} selected cell(s):")
        if ok:
            for idx in items:
                self.table.setItem(idx.row(), idx.column(), QTableWidgetItem(val.strip()))

    def add_rows(self):
        n, ok = QInputDialog.getInt(self, "Add rows", "How many rows?", 10, 1, 100000)
        if ok:
            self.table.setRowCount(self.table.rowCount() + n)

    def delete_rows(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.table.removeRow(r)

    def fix_dates(self):
        cols = self.columns()
        if "date" not in cols:
            QMessageBox.information(self, "Metadata builder", "There is no 'date' column.")
            return
        c = cols.index("date")
        be = ["auto", "yes", "no"][self.be.currentIndex()]
        fixed = bad = 0
        for r in range(self.table.rowCount()):
            it = self.table.item(r, c)
            raw = it.text() if it else ""
            if not raw.strip():
                continue
            new, ok = normalize_date(raw, self.day_first.isChecked(), be)
            item = QTableWidgetItem(new)
            if ok:
                fixed += new != raw
            else:
                bad += 1
                item.setBackground(QColor("#f7c1c1"))
                item.setToolTip("Couldn't read this date. Use YYYY-MM-DD, or XX for unknown parts (2024-03-XX).")
            self.table.setItem(r, c, item)
        self.status.setText(f"Dates changed: {fixed}. Not recognised: {bad}.")

    # ---------------------------------------------------------- map
    def _refresh_geo_cols(self):
        if not hasattr(self, "prov_col"):
            return
        cur = self.prov_col.currentText()
        cols = [c for c in self.columns() if c != "strain"]
        self.prov_col.blockSignals(True)
        self.prov_col.clear()
        self.prov_col.addItems(cols)
        pick = cur if cur in cols else next((c for c in ("division", "province", "location") if c in cols), "")
        if pick:
            self.prov_col.setCurrentText(pick)
        self.prov_col.blockSignals(False)

    def standardise_places(self):
        col = self.prov_col.currentText()
        cols, rows = self.columns(), self.rows()
        if not rows or not col:
            QMessageBox.information(self, "Metadata builder", "Fill the table and choose the province column first.")
            return
        n1, bad1 = standardise_provinces(rows, col)
        n2, bad2 = (standardise_countries(rows) if "country" in cols else (0, []))
        self.set_table(cols, rows)
        self._highlight(col, set(bad1))
        if "country" in cols:
            self._highlight("country", set(bad2))
        msg = f"Changed {n1} province and {n2} country names."
        if bad1 or bad2:
            msg += f" Not recognised (red): {', '.join((bad1 + bad2)[:8])}"
        self.status.setText(msg)

    def add_regions(self):
        col = self.prov_col.currentText()
        cols, rows = self.columns(), self.rows()
        if not rows or not col:
            QMessageBox.information(self, "Metadata builder", "Fill the table and choose the province column first.")
            return
        n = add_region_columns(rows, col)
        for c in ("region_th", "health_region"):
            if c not in cols:
                cols.append(c)
        self.set_table(cols, rows)
        self.status.setText(f"Added region_th and health_region for {n} rows.")

    def _highlight(self, column: str, values: set):
        cols = self.columns()
        if column not in cols or not values:
            return
        c = cols.index(column)
        for r in range(self.table.rowCount()):
            it = self.table.item(r, c)
            if it and it.text().strip() in values:
                it.setBackground(QColor("#f7c1c1"))

    def make_lat_longs(self):
        rows = self.rows()
        geo_cols = [c for c in self.map_cols.text().replace(",", " ").split() if c]
        missing = [c for c in geo_cols if c not in self.columns()]
        if not rows or not geo_cols:
            QMessageBox.information(self, "Metadata builder", "Fill the table and list the map columns first.")
            return
        if missing:
            QMessageBox.warning(self, "Metadata builder", f"These columns aren't in the table: {', '.join(missing)}")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            entries, unmatched, notes = build_lat_longs(rows, geo_cols, self.worldwide.isChecked())
        finally:
            QApplication.restoreOverrideCursor()
        dlg = LatLongDialog(entries, unmatched, notes, self)
        if dlg.exec() != QDialog.Accepted:
            return
        entries = dlg.result_entries()
        start = os.path.join(self.get_output_dir() or os.path.expanduser("~"), "lat_longs.tsv")
        path, _ = QFileDialog.getSaveFileName(self, "Save lat_longs.tsv", start, "TSV (*.tsv)")
        if not path:
            return
        write_lat_longs(path, entries)
        if self.set_geo:
            self.set_geo(path, " ".join(geo_cols))
        self.status.setText(f"Saved {len(entries)} locations to {os.path.basename(path)}. "
                            f"Map set to show: {' '.join(geo_cols)}. Remember to save the metadata too.")

    # ---------------------------------------------------------- save
    def check(self) -> bool:
        issues = problems(self.columns(), self.rows())
        if issues:
            QMessageBox.warning(self, "Metadata builder", "• " + "\n• ".join(issues))
            return False
        self.status.setText(f"✅ {len(self.rows())} rows look good")
        return True

    def save(self):
        rows = self.rows()
        if not rows:
            QMessageBox.information(self, "Metadata builder", "The table is empty.")
            return
        issues = problems(self.columns(), rows)
        if issues and QMessageBox.question(
                self, "Metadata builder",
                "There are some problems:\n• " + "\n• ".join(issues) + "\n\nSave anyway?") != QMessageBox.Yes:
            return
        start = os.path.join(self.get_output_dir() or os.path.expanduser("~"), "metadata.tsv")
        path, _ = QFileDialog.getSaveFileName(self, "Save metadata", start, "TSV (*.tsv)")
        if not path:
            return
        if not path.endswith(".tsv"):
            path += ".tsv"
        write_tsv(path, self.columns(), rows)
        self.use_metadata(path)
        msg = f"Saved {len(rows)} rows to {os.path.basename(path)} and set it as this project's metadata"
        if self.rename and self.fasta_path:
            base = os.path.basename(self.fasta_path)
            for ext in (".gz", ".fasta", ".fa", ".fna", ".fas"):
                if base.endswith(ext):
                    base = base[: -len(ext)]
            fa = os.path.join(os.path.dirname(path), base + "_renamed.fasta")
            n = write_renamed_fasta(self.fasta_path, fa, self.rename)
            self.use_sequences(fa)
            msg += f". Also wrote {os.path.basename(fa)} ({n} sequences renamed) and set it as the sequence file"
        self.status.setText(msg)


def _guess_targets(fields: List[str]) -> List[str]:
    """Pre-select sensible mappings: first field = strain, anything date-like = date."""
    out = []
    for i, f in enumerate(fields):
        if i == 0:
            out.append("strain")
        elif normalize_date(f)[1] and "date" not in out:
            out.append("date")
        elif f.isalpha() and len(f) > 3 and "country" not in out:
            out.append("country")
        else:
            out.append(IGNORE)
    return out


class LatLongDialog(QDialog):
    """Shows matched places and lets the user type coordinates for unmatched ones."""

    def __init__(self, entries, unmatched, notes=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Locations for the map")
        self.resize(640, 480)
        v = QVBoxLayout(self)
        msg = f"Found coordinates for {len(entries)} place(s)."
        notes = notes or {}
        if notes:
            msg += f" {len(notes)} came from the worldwide list (blue) — check any marked as shared names."
        if unmatched:
            msg += (f" {len(unmatched)} place(s) need coordinates — type latitude and longitude "
                    "(decimal degrees, e.g. 13.75 and 100.50) or leave blank to skip.")
        lab = QLabel(msg)
        lab.setWordWrap(True)
        v.addWidget(lab)
        self.table = QTableWidget(len(unmatched) + len(entries), 5)
        self.table.setHorizontalHeaderLabels(["Column", "Name", "Latitude", "Longitude", "Note"])
        self.table.horizontalHeader().setStretchLastSection(True)
        r = 0
        for col, name in unmatched:
            self._row(r, col, name, "", "", editable=True)
            r += 1
        for col, name, lat, lon in entries:
            self._row(r, col, name, f"{lat:.5f}", f"{lon:.5f}", editable=True)
            note = notes.get((col, name), "")
            it = QTableWidgetItem(note)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if note:
                it.setBackground(QColor("#fac775") if "share" in note else QColor("#b5d4f4"))
            self.table.setItem(r, 4, it)
            r += 1
        v.addWidget(self.table, 1)
        self.err = QLabel("")
        self.err.setStyleSheet("color: #c62828;")
        v.addWidget(self.err)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _row(self, r, col, name, lat, lon, editable):
        for c, val in enumerate([col, name, lat, lon]):
            it = QTableWidgetItem(val)
            if c < 2:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            elif not lat:
                it.setBackground(QColor("#fac775"))
            self.table.setItem(r, c, it)

    def _ok(self):
        try:
            self._entries = []
            for r in range(self.table.rowCount()):
                col, name = self.table.item(r, 0).text(), self.table.item(r, 1).text()
                lat, lon = self.table.item(r, 2).text().strip(), self.table.item(r, 3).text().strip()
                if not lat and not lon:
                    continue
                la, lo = float(lat), float(lon)
                if not (-90 <= la <= 90 and -180 <= lo <= 180):
                    raise ValueError
                self._entries.append((col, name, la, lo))
        except (ValueError, AttributeError):
            self.err.setText(f"Row {r + 1}: latitude and longitude must both be decimal numbers in range.")
            return
        self.accept()

    def result_entries(self):
        return self._entries
