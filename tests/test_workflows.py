import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from smartphylo_build import newick, tasks  # noqa: E402
from smartphylo_build.pipeline import (  # noqa: E402
    ProjectSettings, build_steps, iqtree_report_path, shell_preview, validate_settings, view_paths,
)
from smartphylo_build.runner import resolve_args, run_step  # noqa: E402

TMP = tempfile.mkdtemp()


def w(name, text):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


def test_newick_roundtrip():
    t = newick.parse("(('A/1|2024':0.1,B[&x=1]:0.2)95.3/99:0.05,(C,'D E'):1e-3,F);")
    assert [x.name for x in t.tips()] == ["A/1|2024", "B", "C", "D E", "F"]
    txt = newick.to_newick(t)
    assert "'D E'" in txt and "95.3/99" in txt and "[&x=1]" in txt and ":1e-3" in txt
    plain = newick.to_newick(t, internal_labels=False, comments=False)
    assert "95.3" not in plain and "[&" not in plain
    nx = newick.parse("#NEXUS\nbegin trees;\n tree t1 = [&R] ((a,b),c);\nend;")
    assert [x.name for x in nx.tips()] == ["a", "b", "c"]


def test_support_mapping():
    src = w("iq.treefile", "((A:1,B:1)90/95:1,(C:1,D:1)80/85:1,E:1);")
    dst = w("tree.nwk", "(((A:1,B:1)NODE_2:1,E:1)NODE_1:1,(C:1,D:1)NODE_3:1)NODE_0:0;")
    out = os.path.join(TMP, "support.json")
    msg = newick.support_node_data(src, dst, out)
    nodes = json.load(open(out))["nodes"]
    assert nodes["NODE_2"] == {"sh_alrt": 90, "ufboot": 95}, nodes
    assert nodes["NODE_3"] == {"sh_alrt": 80, "ufboot": 85}
    assert nodes["NODE_1"] == {"sh_alrt": 80, "ufboot": 85}     # same split as NODE_3 (root edge)
    assert "NODE_0" not in nodes and "matched" in msg
    # a tree without support values → empty node data, not an error
    plain = w("plain.nwk", "((A,B),(C,D),E);")
    newick.support_node_data(plain, dst, out)
    assert json.load(open(out))["nodes"] == {}


def test_concat_and_extract():
    a = w("a.fasta", ">x\nACGT\n>y\nACGA\n")
    b = w("b.fasta", ">z\nACGG\n")
    out = os.path.join(TMP, "ab.fasta")
    assert "Joined 2 + 1" in tasks.concat_alignments(a, b, out)
    assert [n for n, _ in tasks.read_fasta(out)] == ["x", "y", "z"]
    try:
        tasks.concat_alignments(a, w("c.fasta", ">z\nACG\n"), out)
        raise AssertionError("length mismatch not caught")
    except ValueError as e:
        assert "different length" in str(e)
    q = os.path.join(TMP, "q.fasta")
    tasks.extract_records(out, b, q)
    assert [n for n, _ in tasks.read_fasta(q)] == ["z"]


IQREPORT = """
Best-fit model according to BIC: GTR+F+G4

Rate parameter R:

  A-C: 1.2000
  A-G: 4.5000
  A-T: 0.8000
  C-G: 1.1000
  C-T: 6.0000
  G-T: 1.0000

State frequencies: (empirical counts from alignment)

  pi(A) = 0.27
  pi(C) = 0.23
  pi(G) = 0.26
  pi(T) = 0.24

Gamma shape alpha: 0.4321

Log-likelihood of the tree: -12345.6789 (s.e. 12.3)
"""


def test_iqtree_report_and_epa_model():
    rep = w("m.iqtree", IQREPORT)
    r = tasks.read_iqtree_report(rep)
    assert r["model"] == "GTR+F+G4" and r["logl"] == -12345.6789 and r["alpha"] == 0.4321
    out = os.path.join(TMP, "epa_model.txt")
    tasks.epa_model_file(rep, out, w("al.fasta", ">a\nACGTA\n>b\nACGTT\n"))
    assert open(out).read().strip() == "GTR{1.2/4.5/0.8/1.1/6/1}+FU{0.27/0.23/0.26/0.24}+G4m{0.4321}, noname = 1-5"
    tasks.epa_model_file(os.path.join(TMP, "none.iqtree"), out)
    assert open(out).read().strip() == "GTR+G"


def test_mark_new_samples():
    old = w("old.nwk", "((A,B),(C,D));")
    new = w("new.nwk", "((A,(B,N1)),(C,(D,N2)))90/99;")
    jp = w("r.jplace", json.dumps({"fields": ["edge_num", "likelihood", "like_weight_ratio"],
                                   "placements": [{"p": [[1, -10, 0.9], [2, -11, 0.1]], "n": ["N1"]},
                                                  {"p": [[3, -10, 0.55]], "n": ["N2"]}]}))
    meta = w("meta.tsv", "strain\tcountry\nA\tTH\nN1\tTH\n")
    vt, nd, vm = (os.path.join(TMP, x) for x in ("view.nwk", "new.json", "vm.tsv"))
    msg = tasks.mark_new_samples(old, new, vt, nd, jp, meta, "strain", vm)
    assert msg.startswith("2 new sample(s)") and "lowest 0.55" in msg, msg
    txt = open(vt).read()
    assert 'N1[&new_sample="new",placement_lwr=0.9]' in txt and "A[&" not in txt and "90/99" in txt
    nodes = json.load(open(nd))["nodes"]
    assert nodes["N2"]["placement_lwr"] == 0.55 and nodes["A"]["new_sample"] == "existing"
    rows = open(vm).read().splitlines()
    assert rows[0] == "strain\tcountry\tnew_sample\tplacement_lwr" and "N1\tTH\tnew\t0.9" in rows
    assert any(r.startswith("N2\t") for r in rows)
    assert "2 new sample(s) on 6 tips" in tasks.placement_summary(nd)


def _base(**kw):
    s = ProjectSettings(output_dir=os.path.join(TMP, "out"), name="t", threads=2, **kw)
    return s


def test_iqtree_workflow():
    seqs = w("s.fasta", "".join(f">s{i}\nACGTACGT\n" for i in range(5)))
    s = _base(workflow="iqtree", sequences=seqs, iq_outgroup="s0 s1")
    assert validate_settings(s) == [], validate_settings(s)
    st = build_steps(s)
    assert [x.key for x in st] == ["align", "iqtree"]
    assert st[0].args[:2] == ["mafft", "--auto"] and st[0].stdout.endswith("aligned.fasta")
    a = st[1].args
    assert a[0] == "iqtree" and a[a.index("-m") + 1] == "MFP" and "-B" in a and "-alrt" in a
    assert a[a.index("-o") + 1] == "s0,s1" and a[a.index("--prefix") + 1].endswith(os.path.join("iqtree", "t"))
    s.iq_aligned, s.iq_ufboot, s.iq_model = True, False, "GTR+G"
    st = build_steps(s)
    assert [x.key for x in st] == ["iqtree"] and "-B" not in st[0].args and "GTR+G" in st[0].args
    s.iq_ufboot, s.iq_alrt, s.iq_alrt_reps, s.iq_model = True, True, 500, "Auto (ModelFinder)"
    a = build_steps(s)[0].args
    assert a[a.index("-m") + 1] == "MFP" and a[a.index("-B") + 1] == "1000" and a[a.index("-alrt") + 1] == "500"
    s.iq_ufboot_reps = 5000
    a = build_steps(s)[0].args
    assert a[a.index("-B") + 1] == "5000"
    s.iq_ufboot_reps = 200
    assert any("at least 1000" in e for e in validate_settings(s))
    s.iq_ufboot_reps = 1000
    assert view_paths(s)[0].endswith("t.treefile") and iqtree_report_path(s).endswith("t.iqtree")
    s.iq_outgroup = "nope"
    assert any("Outgroup not found" in e for e in validate_settings(s))
    assert "> " in shell_preview(build_steps(_base(workflow="iqtree", sequences=seqs)))


def _existing_files():
    tree = w("ex.treefile", "((s0:1,s1:1)95/99:1,(s2:1,s3:1)80/90:1,s4:1);")
    aln = w("ex.fasta", "".join(f">s{i}\nACGTACGT\n" for i in range(6)))   # s5 is extra: ignored
    new = w("new.fasta", ">n1\nACGTACGA\n>n2\nACGTACCA\n")
    meta = w("exmeta.tsv", "strain\tdate\tcountry\n" + "".join(f"{n}\t2020-01-0{i + 1}\tTH\n" for i, n in
                                                               enumerate(["s0", "s1", "s2", "s3", "s4", "n1", "n2"])))
    return tree, aln, new, meta


def test_existing_add_engines():
    tree, aln, new, meta = _existing_files()
    s = _base(workflow="existing", existing_tree=tree, existing_alignment=aln, new_sequences=new,
              run_translate=False, timetree=False)
    assert validate_settings(s) == [], validate_settings(s)
    keys = [x.key for x in build_steps(s)]
    assert keys == ["prepare", "align-new", "place", "mark"], keys
    place = build_steps(s)[2].args
    assert "-g" in place and place[place.index("-g") + 1].endswith("existing_tree.nwk")
    s.add_keep = "start"
    assert "-t" in build_steps(s)[2].args
    s.placement = "epa-ng"
    keys = [x.key for x in build_steps(s)]
    assert keys == ["prepare", "align-new", "query", "model", "epa-model", "place", "graft", "mark"], keys
    s.placement, s.new_aligned = "usher", True
    st = build_steps(s)
    assert [x.key for x in st] == ["prepare", "combine", "vcf", "place", "usher-tree", "mark"]
    assert st[2].args[1] == "-ref=s0"
    s.usher_reference = "zz"
    assert any("UShER reference" in e for e in validate_settings(s))
    s.usher_reference = ""
    # continue with time tree, traits and map
    s.placement, s.continue_dating, s.metadata, s.keep_support = "iqtree", True, meta, True
    st = build_steps(s)
    keys = [x.key for x in st]
    assert keys[:5] == ["prepare", "combine", "place", "mark", "final-plain"] and "support" in keys
    assert keys[-1] == "export" and any(a.endswith("new_samples.json") for a in st[-1].args)
    assert view_paths(s)[0].endswith(os.path.join("auspice", "t.json"))
    # name clash
    s.new_sequences = w("clash.fasta", ">s1\nACGTACGT\n")
    assert any("already in the tree" in e for e in validate_settings(s))


def test_existing_reanalyse_and_run_internal():
    tree, aln, new, meta = _existing_files()
    s = _base(workflow="existing", existing_mode="reanalyse", existing_tree=tree, existing_alignment=aln,
              metadata=meta, run_translate=False, timetree=True, keep_support=True)
    assert validate_settings(s) == [], validate_settings(s)
    st = build_steps(s)
    assert [x.key for x in st][:3] == ["prepare", "refine", "support"]
    ok, log = run_step(st[0])          # internal step: plain tree + alignment cut to the tree tips
    assert ok, log
    assert "s5" not in open(os.path.join(s.output_dir, "results", "existing_aligned.fasta")).read()
    assert "95" not in open(os.path.join(s.output_dir, "results", "existing_tree.nwk")).read()
    s.metadata = ""
    assert any("Metadata file not found" in e for e in validate_settings(s))


def test_augur_keep_support():
    seqs = w("z.fasta", "".join(f">s{i}\nACGTACGT\n" for i in range(5)))
    meta = w("zmeta.tsv", "strain\tdate\n" + "".join(f"s{i}\t2020-01-01\n" for i in range(5)))
    s = _base(sequences=seqs, metadata=meta, organism="bacteria", run_translate=False, run_filter=False,
              keep_support=True)
    keys = [x.key for x in build_steps(s)]
    assert keys[:4] == ["tree", "tree-plain", "refine", "support"], keys
    s.tree_method = "fasttree"
    assert "support" not in [x.key for x in build_steps(s)]


def test_resolve_args():
    assert resolve_args(["augur", "x"])[1:] == ["x"]
    assert resolve_args(["no-such-tool-xyz", "a"]) == ["no-such-tool-xyz", "a"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
