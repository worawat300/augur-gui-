"""
smartphylo_bridge.py — helpers for Augur GUI

1. build the TreeTime (augur refine --timetree) and augur export commands
2. "Open in SmartPhylo": make a copy of SmartPhylo.html with the result
   embedded, then open it in the default browser. Everything stays offline:
   the data is written into the copied HTML file, nothing is uploaded.

No dependency other than the Python standard library. Works with PySide6,
Tkinter or any other GUI toolkit.

Example (PySide6):

    from smartphylo_bridge import open_in_smartphylo
    btn = QPushButton("Open in SmartPhylo")
    btn.clicked.connect(lambda: open_in_smartphylo(
        smartphylo_html=APP_DIR / "SmartPhylo.html",
        tree_file=run_dir / "auspice" / "dataset.json",
        metadata_file=run_dir / "metadata.tsv",      # optional
        out_dir=run_dir))
"""
from __future__ import annotations

import html
import os
import shlex
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

MARKER = "</body>"
MAX_EMBED_MB = 200  # browsers handle large pages, but warn the user above this


# ---------------------------------------------------------------- commands
@dataclass
class RefineOptions:
    """Options for `augur refine` with TreeTime dating."""
    timetree: bool = True
    root: str = "best"                 # "best", "least-squares", "min_dev", "oldest", "mid_point", or tip name(s)
    coalescent: str = "opt"            # "opt", "skyline" or a number (Tc)
    date_inference: str = "marginal"   # "marginal" gives confidence intervals; "joint" is faster
    date_confidence: bool = True       # 95% intervals for node dates
    clock_rate: float | None = None    # fix the rate (subs/site/yr) when temporal signal is weak
    clock_std_dev: float | None = None
    clock_filter_iqd: float | None = 4 # remove tips deviating > n interquartile distances; None = off
    covariance: bool = True
    year_bounds: tuple[float, float] | None = None
    extra: list[str] = field(default_factory=list)


def refine_command(alignment: str, tree: str, metadata: str, out_tree: str,
                   out_node_data: str, opts: RefineOptions = RefineOptions(),
                   augur: str = "augur") -> list[str]:
    """Return the argument list for `augur refine` (pass to subprocess.run)."""
    cmd = [augur, "refine", "--tree", tree, "--alignment", alignment,
           "--metadata", metadata, "--output-tree", out_tree,
           "--output-node-data", out_node_data]
    if opts.timetree:
        cmd += ["--timetree", "--root", *opts.root.split(),
                "--coalescent", str(opts.coalescent),
                "--date-inference", opts.date_inference]
        if opts.date_confidence:
            cmd.append("--date-confidence")
        if opts.clock_rate is not None:
            cmd += ["--clock-rate", repr(opts.clock_rate)]
        if opts.clock_std_dev is not None:
            cmd += ["--clock-std-dev", repr(opts.clock_std_dev)]
        if opts.clock_filter_iqd is not None:
            cmd += ["--clock-filter-iqd", str(opts.clock_filter_iqd)]
        if not opts.covariance:
            cmd.append("--no-covariance")
        if opts.year_bounds:
            cmd += ["--year-bounds", *map(str, opts.year_bounds)]
    cmd += opts.extra
    return cmd


def export_command(tree: str, metadata: str, node_data: list[str], output_json: str,
                   color_by: list[str] | None = None, geo: list[str] | None = None,
                   lat_longs: str | None = None, title: str | None = None,
                   augur: str = "augur") -> list[str]:
    """Return the argument list for `augur export v2` (Auspice JSON for SmartPhylo/Auspice)."""
    cmd = [augur, "export", "v2", "--tree", tree, "--metadata", metadata,
           "--node-data", *node_data, "--output", output_json]
    if color_by:
        cmd += ["--color-by-metadata", *color_by]
    if geo:
        cmd += ["--geo-resolutions", *geo]
    if lat_longs:
        cmd += ["--lat-longs", lat_longs]
    if title:
        cmd += ["--title", title]
    return cmd


def as_text(cmd: list[str]) -> str:
    """Command as one line, for showing in the GUI log."""
    return " ".join(shlex.quote(c) for c in cmd)


# ---------------------------------------------------------------- SmartPhylo
def _script_block(element_id: str, name: str, text: str) -> str:
    # "</" must not appear inside <script>…</script>; JSON/Newick/TSV stay valid with "<\/"
    safe = text.replace("</", "<\\/")
    return (f'<script type="application/json" id="{element_id}" '
            f'data-name="{html.escape(name, quote=True)}">{safe}</script>\n')


def build_smartphylo_page(smartphylo_html: str | os.PathLike, tree_file: str | os.PathLike,
                          out_file: str | os.PathLike, metadata_file: str | os.PathLike | None = None) -> Path:
    """Write a copy of SmartPhylo.html that opens `tree_file` automatically.

    tree_file: Auspice JSON (augur export v2), TreeTime timetree.nexus,
               IQ-TREE/LSD2 .timetree.nex, BEAST MCC tree, Newick, ...
    metadata_file: optional TSV/CSV; SmartPhylo opens its import dialog with it.
    """
    app = Path(smartphylo_html).read_text(encoding="utf-8")
    if MARKER not in app:
        raise ValueError("SmartPhylo.html: </body> not found — is this the right file?")
    tree_path = Path(tree_file)
    tree_text = tree_path.read_text(encoding="utf-8-sig")
    size_mb = len(tree_text.encode()) / 1e6
    if size_mb > MAX_EMBED_MB:
        raise ValueError(f"{tree_path.name} is {size_mb:.0f} MB; open it in SmartPhylo with Open… instead")
    blocks = _script_block("sp-autoload", tree_path.name, tree_text)
    if metadata_file:
        meta_path = Path(metadata_file)
        blocks += _script_block("sp-autoload-meta", meta_path.name,
                                meta_path.read_text(encoding="utf-8-sig"))
    i = app.rfind(MARKER)
    out = Path(out_file)
    out.write_text(app[:i] + blocks + app[i:], encoding="utf-8")
    return out


def open_in_smartphylo(smartphylo_html, tree_file, out_dir=None, metadata_file=None,
                       open_browser: bool = True) -> Path:
    """Build the page next to the results and open it in the default browser."""
    tree_path = Path(tree_file)
    out_dir = Path(out_dir) if out_dir else tree_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    out = build_smartphylo_page(smartphylo_html, tree_path,
                                out_dir / f"SmartPhylo_{tree_path.stem}.html", metadata_file)
    if open_browser:
        webbrowser.open(out.resolve().as_uri())
    return out


if __name__ == "__main__":  # quick manual test: python smartphylo_bridge.py SmartPhylo.html tree.json [metadata.tsv]
    import sys
    p = open_in_smartphylo(sys.argv[1], sys.argv[2], metadata_file=sys.argv[3] if len(sys.argv) > 3 else None)
    print("opened", p)
