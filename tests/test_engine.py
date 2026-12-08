import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from smartphylo_build.engine import (
    _decode, import_cmd, is_unc, parse_wsl_versions, to_wsl_path, wsl_tool_check_cmd, wsl_wrap,
)


def test_paths():
    assert to_wsl_path(r"C:\Users\me\My Data\x.fasta") == "/mnt/c/Users/me/My Data/x.fasta"
    assert to_wsl_path("D:/work/out") == "/mnt/d/work/out"
    assert to_wsl_path("--sequences") == "--sequences" and to_wsl_path("best") == "best"
    assert to_wsl_path("0.0008") == "0.0008" and to_wsl_path("country year") == "country year"
    assert is_unc(r"\\server\share\x.fasta") and not is_unc(r"C:\x")


def test_wrap():
    cmd = wsl_wrap(["augur", "filter", "--sequences", r"C:\d\s.fasta", "--min-date", "2012"])
    assert cmd[:6] == ["wsl.exe", "-d", "SmartPhylo", "--exec", "/usr/bin/env", "PATH=/opt/augur/bin:/usr/local/bin:/usr/bin:/bin"]
    assert cmd[7] == "/opt/augur/bin/augur"
    assert cmd[8:] == ["filter", "--sequences", "/mnt/c/d/s.fasta", "--min-date", "2012"]
    assert wsl_tool_check_cmd()[-3].endswith("/python")
    assert import_cmd("E:\\a.tar.gz", "C:\\x")[:3] == ["wsl.exe", "--import", "SmartPhylo"]
    # any augur path → the engine's augur; other tools keep their name
    assert wsl_wrap([r"C:\Users\me\augur.exe", "--version"])[7] == "/opt/augur/bin/augur"
    cmd = wsl_wrap(["iqtree", "-s", r"C:\d\aln.fasta", "--prefix", r"C:\d\results\iqtree\x"])
    assert cmd[7] == "/opt/augur/bin/iqtree" and cmd[9] == "/mnt/c/d/aln.fasta"
    assert wsl_wrap(["epa-ng", "--tree", "D:/t.nwk"])[7:] == ["/opt/augur/bin/epa-ng", "--tree", "/mnt/d/t.nwk"]
    cmd = wsl_wrap(["mafft", "--auto", r"C:\d\in.fasta"], stdout=r"C:\d\out.fasta")
    assert cmd[7:9] == ["/bin/sh", "-c"] and cmd[10:12] == ["sh", "/mnt/c/d/out.fasta"]
    assert cmd[12:] == ["/opt/augur/bin/mafft", "--auto", "/mnt/c/d/in.fasta"]


def test_wsl_versions():
    txt = "  NAME            STATE           VERSION\r\n* Ubuntu-22.04    Running         2\r\n  SmartPhylo      Stopped         1\r\n"
    assert parse_wsl_versions(_decode(txt.encode("utf-16-le"))) == {"Ubuntu-22.04": 2, "SmartPhylo": 1}


def test_decode():
    assert _decode("Ubuntu\r\nSmartPhylo\r\n".encode("utf-16-le")).split() == ["Ubuntu", "SmartPhylo"]
    assert _decode("augur 34.3.0\n".encode()) == "augur 34.3.0\n"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
