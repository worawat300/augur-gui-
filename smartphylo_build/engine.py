"""
Where Augur runs.

- macOS / Linux: natively (augur from the same conda environment).
- Windows: inside a dedicated WSL distribution called "SmartPhylo" that the Windows installer imports.
  The GUI stays a normal Windows app; only the augur commands are sent to WSL, with Windows paths
  (C:\\data\\x.fasta) converted to WSL paths (/mnt/c/data/x.fasta).

Standard library only, so it can be tested anywhere.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

DISTRO = "SmartPhylo"
OLD_DISTROS = ["AugurGUI"]                 # engine names used by earlier versions
ENGINE_PREFIX = "/opt/augur"              # conda environment inside the distribution
ENGINE_TAR = "augur-engine.tar.gz"
WSL_TOOLS = ["augur", "seqkit", "mafft", "iqtree2", "iqtree", "FastTree", "epa-ng", "gappa", "usher", "faToVcf"]

_DRIVE = re.compile(r"^([A-Za-z]):[\\/](.*)$")


def is_windows() -> bool:
    return os.name == "nt"


def is_unc(path: str) -> bool:
    return path.startswith("\\\\") or path.startswith("//")


def to_wsl_path(path: str) -> str:
    """C:\\Users\\me\\x.fasta → /mnt/c/Users/me/x.fasta. Other text is returned unchanged."""
    m = _DRIVE.match(path)
    if not m:
        return path
    rest = m.group(2).replace("\\", "/")
    return f"/mnt/{m.group(1).lower()}/{rest}"


def wsl_tool(program: str) -> str:
    """Program name inside the engine: any augur path → augur; other tools keep their name
    (the engine has an 'iqtree' link to the installed IQ-TREE)."""
    base = re.split(r"[\\/]", program)[-1]
    if base.lower().endswith(".exe"):
        base = base[:-4]
    return "augur" if base.lower().startswith("augur") else base


# stdout → the file; stderr → a temp file that is shown afterwards (MAFFT writes to /dev/stderr, which
# can't be opened when stderr is a pipe back to Windows under WSL1)
WSL_REDIRECT = ('o="$1"; shift; e=$(mktemp); "$@" > "$o" 2> "$e"; s=$?; cat "$e" >&2; rm -f "$e"; exit $s')


def wsl_wrap(args: List[str], distro: str = DISTRO, prefix: str = ENGINE_PREFIX, stdout: str = "") -> List[str]:
    """Turn ['augur', 'filter', '--sequences', 'C:\\x.fasta', ...] into a wsl.exe command.

    --exec runs the program without a shell, so spaces in paths need no quoting.
    stdout: a file for the program's standard output (e.g. MAFFT); the redirection is done
    inside Linux, because passing a Windows file handle through wsl.exe is not reliable.
    """
    head = ["wsl.exe", "-d", distro, "--exec", "/usr/bin/env",
            f"PATH={prefix}/bin:/usr/local/bin:/usr/bin:/bin", "LC_ALL=C.UTF-8"]
    prog = [f"{prefix}/bin/{wsl_tool(args[0])}", *[to_wsl_path(a) for a in args[1:]]]
    if stdout:
        return head + ["/bin/sh", "-c", WSL_REDIRECT, "sh", to_wsl_path(stdout)] + prog
    return head + prog


def wsl_tool_check_cmd(distro: str = DISTRO, prefix: str = ENGINE_PREFIX) -> List[str]:
    """Command printing 'name<TAB>path-or-empty' for each tool inside the distribution."""
    code = ("import shutil; print('\\n'.join(t + '\\t' + (shutil.which(t) or '') for t in "
            f"{WSL_TOOLS!r}))")
    return ["wsl.exe", "-d", distro, "--exec", "/usr/bin/env", f"PATH={prefix}/bin:/usr/bin:/bin",
            f"{prefix}/bin/python", "-c", code]


def wsl_exe() -> Optional[str]:
    return shutil.which("wsl.exe") or shutil.which("wsl")


def _decode(raw: bytes) -> str:
    # wsl.exe prints its own messages in UTF-16LE
    if raw[:2] == b"\xff\xfe" or (len(raw) > 1 and raw[1:2] == b"\x00"):
        return raw.decode("utf-16-le", errors="replace")
    return raw.decode("utf-8", errors="replace")


def installed_distros(timeout: int = 20) -> Optional[List[str]]:
    """Names of installed WSL distributions, or None if WSL isn't available/enabled."""
    exe = wsl_exe()
    if not exe:
        return None
    try:
        p = subprocess.run([exe, "-l", "-q"], capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    return [n.strip().strip("\x00") for n in _decode(p.stdout).splitlines() if n.strip().strip("\x00")]


def parse_wsl_versions(text: str) -> dict:
    """'wsl -l -v' output → {distribution name: WSL version (1 or 2)}."""
    res = {}
    for line in text.splitlines():
        parts = line.replace("*", " ").strip().strip("\x00").split()
        if len(parts) >= 3 and parts[-1] in ("1", "2"):
            res[" ".join(parts[:-2])] = int(parts[-1])
    return res


def wsl_version(distro: str = DISTRO, timeout: int = 20) -> Optional[int]:
    """WSL version (1 or 2) the engine runs on, or None if unknown."""
    exe = wsl_exe()
    if not exe:
        return None
    try:
        p = subprocess.run([exe, "-l", "-v"], capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parse_wsl_versions(_decode(p.stdout)).get(distro)


USHER_WSL1 = ("UShER doesn't run on WSL 1, and the SmartPhylo engine on this computer uses WSL 1. "
              "Choose EPA-ng instead, or switch the engine to WSL 2 (needs virtualisation enabled): "
              "open PowerShell and run  wsl --set-version SmartPhylo 2")


def engine_installed(distro: str = DISTRO) -> bool:
    names = installed_distros()
    return bool(names) and distro in names


def import_cmd(tar: str, install_dir: str, distro: str = DISTRO) -> List[str]:
    return ["wsl.exe", "--import", distro, install_dir, tar]


def default_install_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "SmartPhylo", "wsl")


def bundled_engine_tar() -> Optional[Path]:
    """augur-engine.tar.gz shipped next to the frozen app (installer puts it in <app>\\engine)."""
    import sys
    roots = [Path(sys.executable).resolve().parent, Path(__file__).resolve().parent]
    for r in roots:
        for p in (r / "engine" / ENGINE_TAR, r.parent / "engine" / ENGINE_TAR):
            if p.is_file():
                return p
    return None


WSL_HELP = (
    "Augur needs Linux tools, so on Windows it runs inside WSL (Windows Subsystem for Linux).\n\n"
    "WSL isn't enabled on this computer. Ask your IT staff to run this once in an administrator "
    "terminal, then restart the computer:\n\n"
    "    wsl --install --no-distribution\n\n"
    "After that, open SmartPhylo Build and choose Settings → Set up Augur engine (WSL)…"
)
