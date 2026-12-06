"""
Place-name matching and lat_longs.tsv generation.
Bundled data: Thai provinces (EN/TH names, region, health region, coordinates) and country centroids.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Tuple

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")

# Augur expects these column names for geography
GEO_COLUMNS = ["region", "country", "division", "location"]

THAI_COUNTRY = {"ไทย", "ประเทศไทย", "thai", "thailand", "kingdom of thailand", "th", "tha"}


def _norm(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"^(จังหวัด|จ\.|changwat)\s*", "", s)
    s = re.sub(r"\s*(province|prov\.?)$", "", s)
    return re.sub(r"[\s\-\.'’_,]", "", s)


class Gazetteer:
    def __init__(self, data_dir: str = DATA_DIR):
        self.provinces: List[Dict[str, str]] = []
        self.index: Dict[str, Dict[str, str]] = {}
        self.countries: Dict[str, Tuple[str, float, float]] = {}
        self.data_dir = data_dir
        self._world: Optional[Dict[str, List[Tuple[str, str, float, float]]]] = None
        self._load_provinces(os.path.join(data_dir, "thailand_provinces.tsv"))
        self._load_countries(os.path.join(data_dir, "countries.tsv"))

    def _load_provinces(self, path: str):
        with open(path, encoding="utf-8") as fh:
            lines = [l.rstrip("\n") for l in fh if l.strip() and not l.startswith("#")]
        header = lines[0].split("\t")
        for line in lines[1:]:
            row = dict(zip(header, line.split("\t")))
            row.setdefault("aliases", "")
            self.provinces.append(row)
            names = [row["name_en"], row["name_th"]] + [a for a in row["aliases"].split(";") if a]
            for n in names:
                self.index[_norm(n)] = row

    def _load_countries(self, path: str):
        with open(path, encoding="utf-8") as fh:
            for l in fh:
                if l.startswith("#") or not l.strip():
                    continue
                parts = l.rstrip("\n").split("\t")
                if len(parts) >= 4:
                    self.countries[_norm(parts[1])] = (parts[1], float(parts[2]), float(parts[3]))

    # -------------------------------------------------------------- lookups
    def province(self, value: str) -> Optional[Dict[str, str]]:
        return self.index.get(_norm(value))

    def country(self, value: str) -> Optional[Tuple[str, float, float]]:
        if _norm(value) in THAI_COUNTRY or (value or "").strip() in THAI_COUNTRY:
            return self.countries.get("thailand")
        return self.countries.get(_norm(value))

    def world(self, value: str, column: str) -> Tuple[Optional[Tuple[float, float]], str]:
        """
        Optional worldwide lookup (loaded on first use).
        Prefers entries of the same geo type as the column. Returns (coords or None, note);
        note is non-empty when the name exists in more than one place.
        """
        if self._world is None:
            self._world = defaultdict(list)
            with open(os.path.join(self.data_dir, "world_places.tsv"), encoding="utf-8") as fh:
                for l in fh:
                    if l.startswith("#"):
                        continue
                    p = l.rstrip("\n").split("\t")
                    if len(p) >= 4:
                        try:
                            self._world[_norm(p[1])].append((p[0], p[1], float(p[2]), float(p[3])))
                        except ValueError:
                            pass
        cands = self._world.get(_norm(value), [])
        if not cands:
            return None, ""
        same = [c for c in cands if c[0] == column] or cands
        best = same[0]
        note = ""
        if len(same) > 1 or len(cands) > 1:
            note = f"{len(cands)} places share this name — check the coordinates"
        return (best[2], best[3]), note

    def group_centroids(self, key: str) -> Dict[str, Tuple[float, float]]:
        """Mean coordinates of provinces grouped by 'region_th' or 'health_region' (approximate)."""
        acc = defaultdict(list)
        for p in self.provinces:
            label = p["region_th"] if key == "region_th" else f"Health Region {p['health_region']}"
            acc[label].append((float(p["lat"]), float(p["long"])))
        return {k: (sum(a for a, _ in v) / len(v), sum(b for _, b in v) / len(v)) for k, v in acc.items()}


_GAZ: Optional[Gazetteer] = None


def gazetteer() -> Gazetteer:
    global _GAZ
    if _GAZ is None:
        _GAZ = Gazetteer()
    return _GAZ


# ------------------------------------------------------------------ table operations
def standardise_provinces(rows: List[Dict[str, str]], column: str) -> Tuple[int, List[str]]:
    """Replace Thai / variant province names with standard English names. Returns (changed, unmatched)."""
    g = gazetteer()
    changed, unmatched = 0, set()
    for r in rows:
        v = (r.get(column) or "").strip()
        if not v:
            continue
        p = g.province(v)
        if p:
            if v != p["name_en"]:
                r[column] = p["name_en"]
                changed += 1
        else:
            unmatched.add(v)
    return changed, sorted(unmatched)


def standardise_countries(rows: List[Dict[str, str]], column: str = "country") -> Tuple[int, List[str]]:
    g = gazetteer()
    changed, unmatched = 0, set()
    for r in rows:
        v = (r.get(column) or "").strip()
        if not v:
            continue
        c = g.country(v)
        if c:
            if v != c[0]:
                r[column] = c[0]
                changed += 1
        else:
            unmatched.add(v)
    return changed, sorted(unmatched)


def add_region_columns(rows: List[Dict[str, str]], province_column: str) -> int:
    """Fill 'region_th' and 'health_region' from the province column (only empty cells). Returns rows filled."""
    g = gazetteer()
    n = 0
    for r in rows:
        p = g.province(r.get(province_column, ""))
        r.setdefault("region_th", "")
        r.setdefault("health_region", "")
        if p:
            filled = False
            if not r["region_th"]:
                r["region_th"] = p["region_th"]
                filled = True
            if not r["health_region"]:
                r["health_region"] = f"Health Region {p['health_region']}"
                filled = True
            n += filled
    return n


def build_lat_longs(rows: List[Dict[str, str]], columns: Iterable[str], worldwide: bool = False
                    ) -> Tuple[List[Tuple[str, str, float, float]], List[Tuple[str, str]], Dict[Tuple[str, str], str]]:
    """
    For each geographic column, find coordinates for every distinct value.
    Thai provinces and countries are always searched; worldwide places only when worldwide=True.
    Returns (entries, unmatched, notes): entries are (column, value, lat, long); notes flag
    names that matched more than one place. Values are written exactly as in the metadata.
    """
    g = gazetteer()
    region_c = g.group_centroids("region_th")
    health_c = g.group_centroids("health_region")
    entries, unmatched, notes = [], [], {}
    for col in columns:
        seen = set()
        for r in rows:
            v = (r.get(col) or "").strip()
            if not v or v in seen:
                continue
            seen.add(v)
            hit = None
            if col == "region_th" and v in region_c:
                hit = region_c[v]
            elif col == "health_region" and v in health_c:
                hit = health_c[v]
            elif col == "country":
                c = g.country(v)
                hit = (c[1], c[2]) if c else None
            else:
                p = g.province(v)
                if p:
                    hit = (float(p["lat"]), float(p["long"]))
                else:
                    c = g.country(v)
                    hit = (c[1], c[2]) if c else None
            if not hit and worldwide:
                hit, note = g.world(v, col)
                if hit:
                    notes[(col, v)] = "Worldwide list. " + note if note else "Worldwide list"
            if hit:
                entries.append((col, v, hit[0], hit[1]))
            else:
                unmatched.append((col, v))
    return entries, unmatched, notes


def write_lat_longs(path: str, entries: Iterable[Tuple[str, str, float, float]]):
    """Augur format: tab-separated, no header: <geo column> <name> <lat> <long>"""
    with open(path, "w", encoding="utf-8") as fh:
        for col, name, lat, lon in entries:
            fh.write(f"{col}\t{name}\t{lat:.5f}\t{lon:.5f}\n")
