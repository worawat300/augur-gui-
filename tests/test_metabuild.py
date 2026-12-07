import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from smartphylo_build.metabuild import (IGNORE, merge_table, normalize_date, problems, read_fasta_headers,
                                 rows_from_headers, write_renamed_fasta, write_tsv)
from smartphylo_build.datacheck import read_metadata


def test_dates():
    cases = {
        ("2024-03-15", True): "2024-03-15",
        ("2024-03-XX", True): "2024-03-XX",
        ("2024", True): "2024-XX-XX",
        ("2024-3", True): "2024-03-XX",
        ("03/2024", True): "2024-03-XX",
        ("15/03/2024", True): "2024-03-15",
        ("03/15/2024", False): "2024-03-15",
        ("15.03.2024", True): "2024-03-15",
        ("2024/03/15", True): "2024-03-15",
        ("15 Mar 2024", True): "2024-03-15",
        ("15-March-2024", True): "2024-03-15",
        ("Mar 2024", True): "2024-03-XX",
        ("March 15, 2024", True): "2024-03-15",
        ("20240315", True): "2024-03-15",
        ("15/03/2567", True): "2024-03-15",
        ("2567", True): "2024-XX-XX",
        ("15 มี.ค. 2567", True): "2024-03-15",
        ("2024.21", True): "2024.21",
    }
    for (raw, dayfirst), want in cases.items():
        got, ok = normalize_date(raw, dayfirst)
        assert ok and got == want, (raw, got, want)
    for bad in ["31/02/2024", "hello", "13/13/2024", ""]:
        assert not normalize_date(bad)[1], bad
    assert normalize_date("2024-03-15", buddhist="yes")[0] == "1481-03-15"


def test_headers_and_rename():
    with tempfile.TemporaryDirectory() as tmp:
        fa = os.path.join(tmp, "s.fasta")
        open(fa, "w").write(">TH-001|15/03/2024|Thailand extra\nACGT\n>TH-002|2024-05|Laos\nAC\nGT\n")
        hs = read_fasta_headers(fa)
        cols, rows = rows_from_headers(hs, "|", [IGNORE, "date", "country"])
        assert cols == ["strain", "date", "country"]
        assert rows[0]["strain"] == "TH-001|15/03/2024|Thailand"
        assert rows[0]["country"] == "Thailand extra"
        cols, rows = rows_from_headers(hs, "|", ["strain", "date", IGNORE])
        assert rows[1] == {"strain": "TH-002", "date": "2024-05"}
        out = os.path.join(tmp, "r.fasta")
        n = write_renamed_fasta(fa, out, {"TH-001|15/03/2024|Thailand": "TH-001"})
        assert n == 1 and open(out).read().startswith(">TH-001\nACGT\n>TH-002|2024-05|Laos\nAC\nGT")


def test_merge_save_problems():
    with tempfile.TemporaryDirectory() as tmp:
        ext = os.path.join(tmp, "lab.csv")
        open(ext, "w").write("ID,host,country\nA,human,Thailand\nB,mosquito,\n")
        cols = ["strain", "date", "country"]
        rows = [{"strain": "A", "date": "2024-01-01", "country": ""},
                {"strain": "B", "date": "", "country": "Laos"},
                {"strain": "C", "date": "2024-02-XX", "country": ""}]
        cols, rows, n = merge_table(cols, rows, ext)
        assert n == 2 and cols == ["strain", "date", "country", "host"]
        assert rows[0]["country"] == "Thailand" and rows[1]["country"] == "Laos" and rows[1]["host"] == "mosquito"
        p = problems(cols, rows)
        assert len(p) == 1 and "B" in p[0]
        rows.append({"strain": "A"})
        assert any("Duplicate" in x for x in problems(cols, rows))
        out = os.path.join(tmp, "m.tsv")
        write_tsv(out, cols, rows[:3])
        c2, r2 = read_metadata(out)
        assert c2 == cols and r2[2]["strain"] == "C"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
