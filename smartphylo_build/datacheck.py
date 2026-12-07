"""
Check that the FASTA and metadata files agree before running.
(Standard library only, no pandas.)
"""
from __future__ import annotations

import csv
import gzip
import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

DATE_RE = re.compile(r"^\d{4}(-(\d{2}|XX)(-(\d{2}|XX))?)?$|^\d{4}\.\d+$")


def _open(path: str):
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return open(path, "r", encoding="utf-8-sig", errors="replace")


def read_fasta_ids(path: str) -> List[str]:
    ids = []
    with _open(path) as fh:
        for line in fh:
            if line.startswith(">"):
                ids.append(line[1:].strip().split()[0] if line[1:].strip() else "")
    return ids


def read_metadata(path: str, limit: int | None = None) -> Tuple[List[str], List[Dict[str, str]]]:
    with _open(path) as fh:
        sample = fh.read(4096)
        fh.seek(0)
        delim = "\t" if sample.count("\t") >= sample.count(",") else ","
        reader = csv.DictReader(fh, delimiter=delim)
        rows = []
        for i, row in enumerate(reader):
            if limit is not None and i >= limit:
                break
            rows.append(row)
        return list(reader.fieldnames or []), rows


@dataclass
class CheckReport:
    n_sequences: int = 0
    n_metadata: int = 0
    n_matched: int = 0
    id_column_found: bool = False
    date_column_found: bool = False
    only_in_fasta: List[str] = field(default_factory=list)
    only_in_metadata: List[str] = field(default_factory=list)
    duplicate_fasta_ids: List[str] = field(default_factory=list)
    bad_dates: List[str] = field(default_factory=list)

    def to_text(self) -> str:
        L = [
            f"Sequences in FASTA: {self.n_sequences}",
            f"Rows in metadata: {self.n_metadata}",
            f"Matched: {self.n_matched}",
        ]
        if not self.id_column_found:
            L.append("❌ The ID column was not found in the metadata")
        if not self.date_column_found:
            L.append("⚠️ No 'date' column — time-tree is not possible")
        if self.duplicate_fasta_ids:
            L.append(f"❌ Duplicate names in FASTA ({len(self.duplicate_fasta_ids)}): " + ", ".join(self.duplicate_fasta_ids[:10]))
        if self.only_in_fasta:
            L.append(f"⚠️ In FASTA but not in metadata ({len(self.only_in_fasta)}): " + ", ".join(self.only_in_fasta[:10]))
        if self.only_in_metadata:
            L.append(f"ℹ️ In metadata but no sequence ({len(self.only_in_metadata)}): " + ", ".join(self.only_in_metadata[:10]))
        if self.bad_dates:
            L.append(f"⚠️ Invalid dates ({len(self.bad_dates)}), use YYYY-MM-DD, YYYY-MM-XX or YYYY-XX-XX: "
                     + ", ".join(self.bad_dates[:10]))
        if self.id_column_found and not (self.duplicate_fasta_ids or self.only_in_fasta or self.bad_dates):
            L.append("✅ Data looks ready")
        return "\n".join(L)


def check_inputs(fasta: str, metadata: str, id_column: str = "strain") -> CheckReport:
    r = CheckReport()
    ids = read_fasta_ids(fasta)
    r.n_sequences = len(ids)
    seen, dups = set(), set()
    for i in ids:
        (dups if i in seen else seen).add(i)
    r.duplicate_fasta_ids = sorted(dups)

    cols, rows = read_metadata(metadata)
    r.n_metadata = len(rows)
    col = id_column if id_column in cols else next((c for c in ("strain", "name", "accession") if c in cols), None)
    r.id_column_found = col is not None
    r.date_column_found = "date" in cols
    if not col:
        return r
    meta_ids = {row.get(col, "").strip() for row in rows}
    r.n_matched = len(seen & meta_ids)
    r.only_in_fasta = sorted(seen - meta_ids)
    r.only_in_metadata = sorted(meta_ids - seen - {""})
    if r.date_column_found:
        r.bad_dates = [row.get(col, "") for row in rows
                       if not DATE_RE.match((row.get("date") or "").strip())]
    return r


def check_dates(metadata: str, id_column: str = "strain", fasta: str = "",
                exclude_file: str = "") -> Tuple[bool, List[str]]:
    """
    For the time tree: does the metadata have a 'date' column, and which samples have dates
    Augur can't read? Only samples present in the FASTA (if given) and not in the exclude list
    are checked. Returns (has_date_column, strains_with_bad_or_missing_dates).
    """
    cols, rows = read_metadata(metadata)
    if "date" not in cols:
        return False, []
    col = id_column if id_column in cols else next((c for c in ("strain", "name", "accession") if c in cols),
                                                   cols[0] if cols else "")
    keep = set(read_fasta_ids(fasta)) if fasta else None
    skip = set()
    if exclude_file:
        with _open(exclude_file) as fh:
            skip = {l.split("#")[0].strip() for l in fh if l.split("#")[0].strip()}
    bad = []
    for row in rows:
        name = (row.get(col) or "").strip()
        if (keep is not None and name not in keep) or name in skip:
            continue
        if not DATE_RE.match((row.get("date") or "").strip()):
            bad.append(name)
    return True, bad
