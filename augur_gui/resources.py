"""
Locate files bundled with the app (SmartPhylo.html), from source and when frozen with PyInstaller.

PyInstaller: add the assets folder, e.g.
    pyinstaller ... --add-data "augur_gui/assets:augur_gui/assets" --add-data "augur_gui/data:augur_gui/data"
(on Windows use ';' instead of ':').
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import List, Optional

PKG_DIR = Path(__file__).resolve().parent
SMARTPHYLO_NAME = "SmartPhylo.html"


def _candidates(*parts: str) -> List[Path]:
    out = [PKG_DIR.joinpath(*parts)]
    meipass = getattr(sys, "_MEIPASS", None)          # PyInstaller one-file / one-folder
    if meipass:
        out += [Path(meipass, "augur_gui", *parts), Path(meipass, *parts)]
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        out += [exe_dir.joinpath(*parts), exe_dir.joinpath("_internal", "augur_gui", *parts)]
    return out


def bundled_smartphylo() -> Optional[Path]:
    for p in _candidates("assets", SMARTPHYLO_NAME):
        if p.is_file():
            return p
    return None


def smartphylo_path(override: str = "") -> Optional[Path]:
    """The user's chosen SmartPhylo.html if it still exists, else the bundled copy."""
    if override and os.path.isfile(override):
        return Path(override)
    return bundled_smartphylo()
