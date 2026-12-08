"""
Run pipeline steps without the GUI (used by the CI tests and handy from a terminal).

The GUI runs the same Step objects with QProcess; this module holds the shared rules:
which program a tool name means, and making the output folders first.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from typing import Callable, List, Optional, Tuple

from .pipeline import Step

# a tool name in Step.args[0] → program names to try, in order
TOOL_NAMES = {
    "iqtree": ["iqtree3", "iqtree2", "iqtree"],
    "mafft": ["mafft"],
    "epa-ng": ["epa-ng"],
    "gappa": ["gappa"],
    "usher": ["usher"],
    "faToVcf": ["faToVcf"],
}
OPTIONAL_TOOLS = ["epa-ng", "gappa", "usher", "faToVcf"]


def find_tool(name: str, path: Optional[str] = None) -> Optional[str]:
    for cand in TOOL_NAMES.get(name, [name]):
        found = shutil.which(cand, path=path)
        if found:
            return found
    return None


def resolve_args(args: List[str], path: Optional[str] = None) -> List[str]:
    """Replace a bare tool name (iqtree, mafft, …) by the program found on PATH (e.g. iqtree2)."""
    if args and args[0] in TOOL_NAMES:
        found = find_tool(args[0], path)
        if found:
            return [found, *args[1:]]
    return list(args)


def make_dirs(st: Step) -> None:
    for f in st.outputs + ([st.stdout] if st.stdout else []):
        d = os.path.dirname(f)
        if d:
            os.makedirs(d, exist_ok=True)


def run_step(st: Step, wrap: Optional[Callable[[List[str]], List[str]]] = None,
             path: Optional[str] = None, timeout: int = 3600) -> Tuple[bool, str]:
    """Run one step to the end. Returns (ok, log text)."""
    make_dirs(st)
    if st.func is not None:
        try:
            return True, st.func() or ""
        except Exception as e:  # noqa: BLE001
            return False, f"{type(e).__name__}: {e}"
    args = wrap(st.args) if wrap else resolve_args(st.args, path)
    if st.stdout:
        with open(st.stdout, "wb") as out:
            p = subprocess.run(args, stdout=out, stderr=subprocess.PIPE, timeout=timeout)
        log = p.stderr.decode("utf-8", "replace")
    else:
        p = subprocess.run(args, capture_output=True, timeout=timeout)
        log = (p.stdout + p.stderr).decode("utf-8", "replace")
    ok = p.returncode == 0 and all(os.path.exists(o) for o in st.outputs)
    if p.returncode == 0 and not ok:
        log += "\nExpected output missing: " + ", ".join(o for o in st.outputs if not os.path.exists(o))
    return ok, log
