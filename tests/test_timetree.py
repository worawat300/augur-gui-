import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from smartphylo_build.pipeline import ProjectSettings, build_steps, refine_options, validate_settings
from smartphylo_build.refine_results import decimal_to_date, read_refine_summary, root_name_from_newick
from smartphylo_build.resources import smartphylo_path
from smartphylo_build.smartphylo_bridge import build_smartphylo_page


def _project(tmp, dates=("2020-01-05", "2021-03", "2019.5")):
    fa = os.path.join(tmp, "s.fasta")
    open(fa, "w").write(">A\nACGT\n>B\nACGA\n>C\nACGG\n")
    md = os.path.join(tmp, "m.tsv")
    open(md, "w").write("strain\tdate\tcountry\n" +
                        "".join(f"{n}\t{d}\tThailand\n" for n, d in zip("ABC", dates)))
    gb = os.path.join(tmp, "r.gb")
    open(gb, "w").write("LOCUS x\n//\n")
    s = ProjectSettings.defaults_for("virus")
    s.sequences, s.metadata, s.reference, s.output_dir = fa, md, gb, tmp
    return s


def _step(s, key):
    return next(st for st in build_steps(s) if st.key == key).args


def test_refine_defaults_match_old_command():
    with tempfile.TemporaryDirectory() as tmp:
        s = _project(tmp)
        a = _step(s, "refine")
        for flag in ("--timetree", "--date-confidence", "--clock-filter-iqd", "--metadata-id-columns"):
            assert flag in a, flag
        assert a[a.index("--root") + 1] == "best" and a[a.index("--coalescent") + 1] == "opt"
        assert a[a.index("--date-inference") + 1] == "marginal"
        assert "--clock-rate" not in a


def test_refine_options():
    with tempfile.TemporaryDirectory() as tmp:
        s = _project(tmp)
        s.root, s.root_outgroup = "outgroup", "A  B"
        s.coalescent, s.clock_rate, s.clock_std_dev = "0.5", "0.0008", "0.0002"
        s.clock_filter_iqd, s.date_confidence, s.date_inference = 0, False, "joint"
        assert validate_settings(s) == []
        a = _step(s, "refine")
        i = a.index("--root")
        assert a[i + 1:i + 3] == ["A", "B"]
        assert a[a.index("--clock-rate") + 1] == "0.0008" and a[a.index("--clock-std-dev") + 1] == "0.0002"
        assert a[a.index("--coalescent") + 1] == "0.5"
        assert "--clock-filter-iqd" not in a and "--date-confidence" not in a
        s.root = "mid_point"
        assert _step(s, "refine")[_step(s, "refine").index("--root") + 1] == "mid_point"


def test_no_timetree_keeps_root():
    with tempfile.TemporaryDirectory() as tmp:
        s = _project(tmp)
        s.timetree = False
        a = _step(s, "refine")
        assert "--timetree" not in a and a[a.index("--root") + 1] == "best"
        assert refine_options(s).extra[:2] == ["--metadata-id-columns", "strain"]


def test_export_includes_refine_node_data():
    with tempfile.TemporaryDirectory() as tmp:
        s = _project(tmp)
        s.auspice_config, s.lat_longs = "", ""
        a = _step(s, "export")
        nd = a[a.index("--node-data") + 1:a.index("--output")]
        assert nd[0].endswith("branch_lengths.json")
        assert a[a.index("--metadata-id-columns") + 1] == "strain"


def test_timetree_validation_messages():
    with tempfile.TemporaryDirectory() as tmp:
        s = _project(tmp, dates=("2020-01-05", "05/01/2020", ""))
        errs = validate_settings(s)
        assert any("2 sample(s)" in e and "B" in e and "C" in e for e in errs), errs
        s.timetree = False
        assert validate_settings(s) == []
        s = _project(tmp)
        open(s.metadata, "w").write("strain\tcountry\nA\tThailand\n")
        assert any("needs a 'date' column" in e for e in validate_settings(s))
        s = _project(tmp)
        s.clock_rate, s.coalescent = "fast", "sometimes"
        errs = validate_settings(s)
        assert any("Clock rate must be a number" in e for e in errs)
        assert any("Coalescent must be" in e for e in errs)
        s = _project(tmp)
        s.clock_std_dev = "0.1"
        assert any("only used with a fixed clock rate" in e for e in validate_settings(s))
        s.root, s.root_outgroup = "outgroup", "Z"
        assert any("not found in the sequence file: Z" in e for e in validate_settings(s))
        s.root_outgroup = ""
        assert any("no outgroup tip name" in e for e in validate_settings(s))


def test_legacy_root_string():
    s = ProjectSettings.from_json(json.dumps({"root": "KX369547"}))
    assert s.root == "outgroup" and s.root_outgroup == "KX369547"
    assert ProjectSettings.from_json(json.dumps({"root": "oldest"})).root == "oldest"


def test_read_refine_summary():
    with tempfile.TemporaryDirectory() as tmp:
        nd = os.path.join(tmp, "branch_lengths.json")
        json.dump({"clock": {"rate": 0.00081, "intercept": -1.6, "rtt_Tmrca": 2013.1},
                   "nodes": {"NODE_0000000": {"numdate": 2013.4, "date": "2013-05-27",
                                              "num_date_confidence": [2013.9, 2012.8]},
                             "NODE_0000001": {"numdate": 2014.2},
                             "A": {"numdate": 2016.0}}}, open(nd, "w"))
        tree = os.path.join(tmp, "tree.nwk")
        open(tree, "w").write("((A:0.1,B:0.2)NODE_0000001:0.3,C:0.1)NODE_0000000:0.0;\n")
        assert root_name_from_newick(tree) == "NODE_0000000"
        r = read_refine_summary(nd, tree)
        assert r.timetree and r.root_name == "NODE_0000000" and r.root_ci == (2012.8, 2013.9)
        assert "8.100e-04" in r.clock_text() and "2013-05-27" in r.root_text() and "95% CI" in r.root_text()
        json.dump({"nodes": {"A": {"branch_length": 0.1}}}, open(nd, "w"))
        r = read_refine_summary(nd)
        assert not r.timetree and r.clock_rate is None and "no time tree" in r.root_text()
    assert decimal_to_date(2024.0) == "2024-01-01"


def test_bundled_smartphylo_autoload():
    sp = smartphylo_path()
    assert sp and sp.name == "SmartPhylo.html"
    with tempfile.TemporaryDirectory() as tmp:
        js = os.path.join(tmp, "zika.json")
        json.dump({"version": "v2", "tree": {"name": "r", "node_attrs": {"num_date": {"value": 2013.4,
                   "confidence": [2012.8, 2013.9]}}, "children": []}}, open(js, "w"))
        out = build_smartphylo_page(sp, js, os.path.join(tmp, "out.html"))
        html = out.read_text(encoding="utf-8")
        assert 'id="sp-autoload"' in html and html.rstrip().endswith("</html>")
        assert smartphylo_path(os.path.join(tmp, "missing.html")) == sp   # bad override → bundled copy


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
