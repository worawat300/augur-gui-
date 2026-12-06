"""
Helpers for building a Nextstrain metadata table from scratch.
No GUI code here so everything can be unit-tested.
"""
from __future__ import annotations

import csv
import re
from datetime import date
from typing import Dict, List, Optional, Sequence, Tuple

from .datacheck import DATE_RE, _open, read_metadata

DEFAULT_COLUMNS = ["strain", "date", "country", "region", "host"]
IGNORE = "(ignore)"

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
THAI_MONTHS = {m: i for i, m in enumerate(
    ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."], start=1)}


# ------------------------------------------------------------------ FASTA headers
def read_fasta_headers(path: str) -> List[str]:
    """Full header lines (without '>') in file order."""
    out = []
    with _open(path) as fh:
        for line in fh:
            if line.startswith(">"):
                out.append(line[1:].strip())
    return out


def split_header(header: str, delimiter: str) -> List[str]:
    """Split a header into fields. delimiter '' means 'whole first word only'."""
    if not delimiter:
        return [header.split()[0]] if header.split() else [""]
    if delimiter == " ":
        return header.split()
    return [f.strip() for f in header.split(delimiter)]


def rows_from_headers(headers: Sequence[str], delimiter: str,
                      mapping: Sequence[str]) -> Tuple[List[str], List[Dict[str, str]]]:
    """
    Build metadata rows from FASTA headers.
    mapping[i] = target column for field i, or IGNORE.
    The sequence name used by Augur is always the first word of the header,
    so 'strain' is set to that unless a field is explicitly mapped to strain.
    """
    columns = ["strain"]
    for m in mapping:
        if m and m != IGNORE and m not in columns:
            columns.append(m)
    rows = []
    for h in headers:
        fields = split_header(h, delimiter)
        row = {c: "" for c in columns}
        row["strain"] = h.split()[0] if h.split() else ""
        for i, target in enumerate(mapping):
            if target and target != IGNORE and i < len(fields):
                row[target] = fields[i]
        rows.append(row)
    return columns, rows


# ------------------------------------------------------------------ dates
def _year(y: int, buddhist: str) -> int:
    """buddhist: 'auto' converts years > 2400 (B.E.) to C.E.; 'yes' always; 'no' never."""
    if buddhist == "yes" or (buddhist == "auto" and y > 2400):
        return y - 543
    return y


def _fmt(y: int, m: Optional[int] = None, d: Optional[int] = None) -> str:
    if m is None:
        return f"{y:04d}-XX-XX"
    if not 1 <= m <= 12:
        raise ValueError
    if d is None:
        return f"{y:04d}-{m:02d}-XX"
    date(y, m, d)  # raises ValueError if impossible
    return f"{y:04d}-{m:02d}-{d:02d}"


def normalize_date(value: str, day_first: bool = True, buddhist: str = "auto") -> Tuple[str, bool]:
    """
    Convert common date spellings to Augur's YYYY-MM-DD (with XX for unknown parts).
    Returns (result, ok). If not recognised, returns (original, False).
    """
    s = (value or "").strip()
    if not s:
        return "", False
    try:
        # already ISO-like: 2024-03-15, 2024-03-XX, 2024-XX-XX
        m = re.fullmatch(r"(\d{4})-(\d{2}|XX)-(\d{2}|XX)", s, re.I)
        if m:
            y = _year(int(m[1]), buddhist)
            mo = None if m[2].upper() == "XX" else int(m[2])
            d = None if m[3].upper() == "XX" else int(m[3])
            return _fmt(y, mo, d if mo else None), True
        # decimal year: 2024.21
        if re.fullmatch(r"\d{4}\.\d+", s):
            return s, True
        # year only
        m = re.fullmatch(r"(\d{4})", s)
        if m:
            return _fmt(_year(int(m[1]), buddhist)), True
        # year-month: 2024-03, 2024/3
        m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})", s)
        if m:
            return _fmt(_year(int(m[1]), buddhist), int(m[2])), True
        # month-year: 03/2024
        m = re.fullmatch(r"(\d{1,2})[-/.](\d{4})", s)
        if m:
            return _fmt(_year(int(m[2]), buddhist), int(m[1])), True
        # Y/M/D: 2024/03/15
        m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
        if m:
            return _fmt(_year(int(m[1]), buddhist), int(m[2]), int(m[3])), True
        # D/M/Y or M/D/Y with 4-digit year
        m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
        if m:
            a, b, y = int(m[1]), int(m[2]), _year(int(m[3]), buddhist)
            d, mo = (a, b) if day_first else (b, a)
            return _fmt(y, mo, d), True
        # 15 Mar 2024 / 15-Mar-2024 / Mar 2024 / 15 มี.ค. 2567
        m = re.fullmatch(r"(?:(\d{1,2})[\s\-/]+)?([A-Za-z]{3,9}|[ก-๙\.]+)[\s\-/,]+(\d{4})", s)
        if m:
            name = m[2].strip()
            mo = MONTHS.get(name[:3].lower()) or THAI_MONTHS.get(name)
            if mo:
                d = int(m[1]) if m[1] else None
                return _fmt(_year(int(m[3]), buddhist), mo, d), True
        # Mar 15, 2024
        m = re.fullmatch(r"([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})", s)
        if m and MONTHS.get(m[1][:3].lower()):
            return _fmt(_year(int(m[3]), buddhist), MONTHS[m[1][:3].lower()], int(m[2])), True
        # compact 20240315
        m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
        if m:
            return _fmt(_year(int(m[1]), buddhist), int(m[2]), int(m[3])), True
    except ValueError:
        pass
    return s, False


# ------------------------------------------------------------------ merge / save
def merge_table(columns: List[str], rows: List[Dict[str, str]], path: str,
                key: str = "strain") -> Tuple[List[str], List[Dict[str, str]], int]:
    """
    Merge an existing table (TSV/CSV, e.g. exported from Excel) into rows by strain name.
    Only fills cells that are empty in the current rows. Returns (columns, rows, n_matched).
    """
    ext_cols, ext_rows = read_metadata(path)
    ext_key = key if key in ext_cols else (ext_cols[0] if ext_cols else key)
    lookup = {r.get(ext_key, "").strip(): r for r in ext_rows}
    new_cols = list(columns)
    for c in ext_cols:
        if c != ext_key and c not in new_cols:
            new_cols.append(c)
    matched = 0
    for row in rows:
        src = lookup.get(row.get(key, "").strip())
        for c in new_cols:
            row.setdefault(c, "")
        if src:
            matched += 1
            for c in ext_cols:
                if c == ext_key:
                    continue
                if not row.get(c):
                    row[c] = (src.get(c) or "").strip()
    return new_cols, rows, matched


def write_tsv(path: str, columns: List[str], rows: List[Dict[str, str]]):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(columns)
        for r in rows:
            w.writerow([(r.get(c) or "").replace("\t", " ").strip() for c in columns])


def problems(columns: List[str], rows: List[Dict[str, str]]) -> List[str]:
    """Quick checks before saving."""
    out = []
    if "strain" not in columns:
        out.append("Missing 'strain' column")
        return out
    names = [r.get("strain", "") for r in rows]
    if any(not n for n in names):
        out.append(f"{sum(1 for n in names if not n)} row(s) have an empty strain name")
    seen, dups = set(), set()
    for n in names:
        (dups if n in seen else seen).add(n)
    if dups:
        out.append(f"Duplicate strain names: {', '.join(sorted(dups)[:10])}")
    if "date" in columns:
        bad = [r.get("strain", "") for r in rows if not DATE_RE.match((r.get("date") or "").strip())]
        if bad:
            out.append(f"{len(bad)} row(s) with missing or non-standard dates: {', '.join(bad[:10])}")
    else:
        out.append("No 'date' column — time-tree will not be possible")
    return out


def write_renamed_fasta(src: str, dst: str, rename: Dict[str, str]) -> int:
    """Copy a FASTA, replacing each header with its new short name. Returns number renamed."""
    n = 0
    with _open(src) as fin, open(dst, "w", encoding="utf-8") as fout:
        for line in fin:
            if line.startswith(">"):
                name = line[1:].strip().split()[0] if line[1:].strip() else ""
                new = rename.get(name, name)
                n += new != name
                fout.write(f">{new}\n")
            else:
                fout.write(line)
    return n
