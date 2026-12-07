"""
Locate files bundled with the app (SmartPhylo View, icons), from source and when frozen with PyInstaller.

The single source copy of SmartPhylo View is view/SmartPhylo.html at the repository root; build scripts copy it
into smartphylo_build/assets/ for installers. PyInstaller: add the folders, e.g.
    pyinstaller ... --add-data "smartphylo_build/assets:smartphylo_build/assets" \
                    --add-data "view/SmartPhylo.html:smartphylo_build/assets" --add-data "smartphylo_build/data:smartphylo_build/data"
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
        out += [Path(meipass, "smartphylo_build", *parts), Path(meipass, *parts)]
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        out += [exe_dir.joinpath(*parts), exe_dir.joinpath("_internal", "smartphylo_build", *parts)]
    return out


def bundled_smartphylo() -> Optional[Path]:
    for p in _candidates("assets", SMARTPHYLO_NAME) + [PKG_DIR.parent / "view" / SMARTPHYLO_NAME]:
        if p.is_file():
            return p
    return None


def icon_path(name: str = "build", ext: str = "png") -> Optional[Path]:
    for p in _candidates("assets", "icons", f"{name}.{ext}"):
        if p.is_file():
            return p
    return None


def smartphylo_path(override: str = "") -> Optional[Path]:
    """The user's chosen SmartPhylo.html if it still exists, else the bundled copy."""
    if override and os.path.isfile(override):
        return Path(override)
    return bundled_smartphylo()
