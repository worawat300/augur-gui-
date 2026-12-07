import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from smartphylo_build.datacheck import check_inputs
from smartphylo_build.pipeline import ProjectSettings, build_steps, shell_preview, validate_settings


def _files(tmp):
    fa = os.path.join(tmp, "seqs.fasta")
    with open(fa, "w") as fh:
        fh.write(">A\nACGT\n>B\nACGA\n>C\nACGG\n>C\nACGG\n")
    md = os.path.join(tmp, "meta.tsv")
    with open(md, "w") as fh:
        fh.write("strain\tdate\tcountry\nA\t2020-01-05\tThailand\nB\t2021-XX-XX\tLaos\nD\t05/01/2020\tThailand\n")
    gb = os.path.join(tmp, "ref.gb")
    open(gb, "w").write("LOCUS x\n//\n")
    return fa, md, gb


def test_virus_steps():
    with tempfile.TemporaryDirectory() as tmp:
        fa, md, gb = _files(tmp)
        s = ProjectSettings.defaults_for("virus")
        s.sequences, s.metadata, s.reference, s.output_dir = fa, md, gb, tmp
        s.group_by, s.sequences_per_group, s.min_date = "country year", 10, "2019"
        assert validate_settings(s) == []
        keys = [st.key for st in build_steps(s)]
        assert keys == ["index", "filter", "align", "tree", "refine", "ancestral", "translate", "traits", "export"]
        refine = next(st for st in build_steps(s) if st.key == "refine").args
        assert "--timetree" in refine and "--clock-filter-iqd" in refine
        flt = next(st for st in build_steps(s) if st.key == "filter").args
        assert flt[flt.index("--group-by") + 1: flt.index("--group-by") + 3] == ["country", "year"]
        assert "--sequences-per-group" in flt
        assert "augur" in shell_preview(build_steps(s))


def test_bacteria_steps():
    with tempfile.TemporaryDirectory() as tmp:
        fa, md, _ = _files(tmp)
        s = ProjectSettings.defaults_for("bacteria")
        s.sequences, s.metadata, s.output_dir = fa, md, tmp
        s.clades_file = ""
        assert validate_settings(s) == []
        steps = build_steps(s)
        keys = [st.key for st in steps]
        assert "align" not in keys and "translate" not in keys
        tree = next(st for st in steps if st.key == "tree").args
        assert tree[tree.index("--alignment") + 1].endswith("filtered.fasta")
        refine = next(st for st in steps if st.key == "refine").args
        assert "--timetree" not in refine


def test_validation_errors():
    s = ProjectSettings.defaults_for("virus")
    errs = validate_settings(s)
    assert any("FASTA" in e for e in errs) and any("reference" in e for e in errs)


def test_roundtrip_json():
    s = ProjectSettings.defaults_for("bacteria")
    s.name = "tb_2024"
    t = ProjectSettings.from_json(s.to_json())
    assert t == s


def test_datacheck():
    with tempfile.TemporaryDirectory() as tmp:
        fa, md, _ = _files(tmp)
        r = check_inputs(fa, md, "strain")
        assert r.n_sequences == 4 and r.n_matched == 2
        assert r.duplicate_fasta_ids == ["C"]
        assert r.only_in_fasta == ["C"] and r.only_in_metadata == ["D"]
        assert r.bad_dates == ["D"]
        assert "Duplicate" in r.to_text()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
