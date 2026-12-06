"""
Read the result of `augur refine --timetree`: clock rate and root date (with its confidence interval).
Standard library only, so it can be tested without Qt.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional, Tuple


@dataclass
class RefineSummary:
    timetree: bool = False
    clock_rate: Optional[float] = None
    root_name: str = ""
    root_numdate: Optional[float] = None
    root_date: str = ""
    root_ci: Optional[Tuple[float, float]] = None

    def clock_text(self, fixed: bool = False) -> str:
        if self.clock_rate is None:
            return "—"
        return f"{self.clock_rate:.3e} subs/site/year" + (" (fixed)" if fixed else " (estimated)")

    def root_text(self) -> str:
        if self.root_numdate is None:
            return "— (no time tree)" if not self.timetree else "—"
        txt = f"{self.root_date or decimal_to_date(self.root_numdate)} ({self.root_numdate:.2f})"
        if self.root_ci:
            lo, hi = self.root_ci
            txt += f", 95% CI {decimal_to_date(lo)} – {decimal_to_date(hi)} ({lo:.2f}–{hi:.2f})"
        return txt


def decimal_to_date(y: float) -> str:
    """Decimal year → YYYY-MM-DD (TreeTime uses year + day-of-year fraction)."""
    year = int(y // 1)
    start = date(year, 1, 1)
    days = (date(year + 1, 1, 1) - start).days
    return (start + timedelta(days=min(days - 1, max(0, int((y - year) * days))))).isoformat()


def root_name_from_newick(path: str) -> str:
    """Label of the root node: the text after the last ')' and before ':' or ';'."""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read().strip()
    except OSError:
        return ""
    text = text.rstrip().rstrip(";")
    if ")" not in text:
        return ""
    label = text[text.rindex(")") + 1:].split(":")[0]
    return label.strip().strip("'\"")


def read_refine_summary(node_data_path: str, tree_path: str = "") -> RefineSummary:
    """Raises OSError / ValueError if the node-data file is missing or not JSON."""
    with open(node_data_path, encoding="utf-8") as fh:
        data = json.load(fh)
    s = RefineSummary()
    clock = data.get("clock") or {}
    if isinstance(clock.get("rate"), (int, float)):
        s.clock_rate = float(clock["rate"])
    nodes = data.get("nodes") or {}
    dated = {k: v for k, v in nodes.items() if isinstance(v, dict) and isinstance(v.get("numdate"), (int, float))}
    s.timetree = bool(dated)
    if not dated:
        return s
    name = root_name_from_newick(tree_path) if tree_path and os.path.isfile(tree_path) else ""
    if name not in dated:
        name = min(dated, key=lambda k: dated[k]["numdate"])   # the root is the oldest node
    node = dated[name]
    s.root_name = name
    s.root_numdate = float(node["numdate"])
    s.root_date = str(node.get("date") or "")
    ci = node.get("num_date_confidence")
    if isinstance(ci, (list, tuple)) and len(ci) >= 2 and all(isinstance(x, (int, float)) for x in ci[:2]):
        s.root_ci = (float(min(ci[:2])), float(max(ci[:2])))
    return s
