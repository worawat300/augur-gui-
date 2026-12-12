"""
Headless smoke test of the GUI: open the main window offscreen, fill fields, click through the
features that don't need a real user, and fail on any Python exception.

Usage:  python ci/gui_smoke.py <zika-tutorial dir> <output dir>
"""
from __future__ import annotations

import os
import sys
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _s in (sys.stdout, sys.stderr):   # Windows consoles default to cp1252
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
sys.path.insert(0, ROOT)

ERRORS: list = []


def hook(exc_type, exc, tb):
    ERRORS.append("".join(traceback.format_exception(exc_type, exc, tb)))
    sys.__excepthook__(exc_type, exc, tb)


sys.excepthook = hook

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

MESSAGES: list = []


def _box(kind, ret=None):
    def f(parent, title, text, *a, **k):
        MESSAGES.append(f"{kind}: {text}")
        return ret if ret is not None else QMessageBox.Ok
    return staticmethod(f)


QMessageBox.information = _box("info")
QMessageBox.warning = _box("warning")
QMessageBox.critical = _box("critical")
QMessageBox.question = _box("question", QMessageBox.Yes)

import json  # noqa: E402
import webbrowser  # noqa: E402

from PySide6.QtWidgets import QFileDialog  # noqa: E402

from smartphylo_build.app import MainWindow  # noqa: E402
from smartphylo_build.metabuild import read_fasta_headers  # noqa: E402


def step(name, fn):
    try:
        fn()
        print(f"PASS {name}", flush=True)
    except Exception:  # noqa: BLE001
        ERRORS.append(f"{name}:\n{traceback.format_exc()}")
        print(f"FAIL {name}", flush=True)


def main():
    zika, out = sys.argv[1], os.path.abspath(sys.argv[2])
    os.makedirs(out, exist_ok=True)
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    app.processEvents()
    f = w.fields

    def fill():
        f["output_dir"].setText(os.path.join(out, "gui"))
        f["sequences"].setText(os.path.join(zika, "data", "sequences.fasta"))
        f["metadata"].setText(os.path.join(zika, "data", "metadata.tsv"))
        f["reference"].setText(os.path.join(zika, "config", "zika_outgroup.gb"))

    step("open window and fill fields", fill)
    step("switch through tabs", lambda: [w.tabs.setCurrentIndex(i) or app.processEvents()
                                         for i in range(w.tabs.count())])
    step("toggle organism", lambda: (w.rb_bact.setChecked(True), w.rb_virus.setChecked(True)))
    def data_check():
        assert w.tabs.tabText(2) == "3. Data check" and w.tabs.count() == 7
        w.tabs.setCurrentIndex(2)          # opening the tab runs the check
        app.processEvents()
        m = w.check_metrics
        assert m["fasta"].text().isdigit() and m["matched"].text().isdigit(), {k: v.text() for k, v in m.items()}
        assert w.meta_table.model().rowCount() > 0
        w.tabs.setCurrentIndex(0)

    step("data check tab", data_check)
    step("check augur", w.check_augur)
    step("list pipeline steps", lambda: w._refresh_steps())
    step("settings round-trip", lambda: w.load_settings(w.collect_settings()))

    b = w.builder

    def builder_flow():
        b.headers = read_fasta_headers(os.path.join(zika, "data", "sequences.fasta"))
        b.fasta_path = os.path.join(zika, "data", "sequences.fasta")
        b._rebuild_mapping()
        b.parse_headers()
        assert b.table.rowCount() == 34, b.table.rowCount()

    step("builder: names from FASTA", builder_flow)

    def builder_dates_places():
        cols = b.columns()
        rows = b.rows()
        for r, d in zip(rows, ["15/03/2567", "2 Apr 2024", "เชียงใหม่"]):
            r["date"] = d
        if "division" not in cols:
            cols.append("division")
        for r in rows:
            r["division"] = "เชียงใหม่"
            r["country"] = "ไทย"
        if "country" not in cols:
            cols.append("country")
        b.set_table(cols, rows)
        b.fix_dates()
        b.prov_col.setCurrentText("division")
        b.standardise_places()
        b.add_regions()
        assert "region_th" in b.columns()
        assert b.rows()[0]["date"] == "2024-03-15", b.rows()[0]["date"]
        assert b.rows()[0]["division"] == "Chiang Mai"

    step("builder: dates, places, regions", builder_dates_places)

    # ---- time tree section
    def timetree_auto():
        f["metadata"].setText(os.path.join(zika, "data", "metadata.tsv"))
        assert f["timetree"].isChecked(), "timetree should switch on for metadata with a date column"
        nodate = os.path.join(out, "nodate.tsv")
        open(nodate, "w").write("strain\tcountry\nA\tThailand\n")
        f["metadata"].setText(nodate)
        assert not f["timetree"].isChecked() and "no 'date' column" in w.date_hint.text()
        assert not f["clock_rate"].isEnabled()
        f["metadata"].setText(os.path.join(zika, "data", "metadata.tsv"))
        assert f["timetree"].isChecked() and f["clock_rate"].isEnabled()

    step("time tree follows the date column", timetree_auto)

    def outgroup_toggle():
        f["root"].setCurrentText("outgroup")
        assert f["root_outgroup"].isEnabled()
        f["root"].setCurrentText("best")
        assert not f["root_outgroup"].isEnabled()

    step("outgroup field", outgroup_toggle)

    def prefs():
        f["clock_rate"].setText("0.001")
        f["coalescent"].setEditText("skyline")
        w._save_refine_prefs()
        w.new_project()
        assert f["clock_rate"].text() == "0.001" and f["coalescent"].currentText() == "skyline"
        f["clock_rate"].setText("")
        f["coalescent"].setEditText("opt")
        w._save_refine_prefs()

    step("refine options remembered (QSettings)", prefs)

    # ---- results panel + SmartPhylo
    run = os.path.join(out, "fake_run")
    os.makedirs(os.path.join(run, "results"), exist_ok=True)
    os.makedirs(os.path.join(run, "auspice"), exist_ok=True)
    json.dump({"clock": {"rate": 0.0008}, "nodes": {"NODE_0000000": {"numdate": 2013.4, "date": "2013-05-27",
               "num_date_confidence": [2012.8, 2013.9]}, "A": {"numdate": 2016.0}}},
              open(os.path.join(run, "results", "branch_lengths.json"), "w"))
    open(os.path.join(run, "results", "tree.nwk"), "w").write("(A:0.1,B:0.1)NODE_0000000:0;")
    json.dump({"version": "v2", "meta": {}, "tree": {"name": "NODE_0000000",
               "node_attrs": {"num_date": {"value": 2013.4, "confidence": [2012.8, 2013.9]}}, "children": []}},
              open(os.path.join(run, "auspice", "fake.json"), "w"))
    opened = []

    def results_panel():
        f["output_dir"].setText(run)
        f["name"].setText("fake")
        f["metadata"].setText(os.path.join(zika, "data", "metadata.tsv"))
        w._update_results()
        assert w.btn_smartphylo.isEnabled()
        assert "8.000e-04" in w.res_clock.text() and "95% CI" in w.res_root.text(), w.res_root.text()

    step("results panel shows clock rate and root date", results_panel)

    def smartphylo_open():
        webbrowser.open = lambda url, *a, **k: opened.append(url) or True
        w.open_run_in_smartphylo()
        page = os.path.join(run, "SmartPhylo_fake.html")
        assert os.path.isfile(page) and opened and opened[-1].startswith("file:")
        assert 'id="sp-autoload-meta"' in open(page, encoding="utf-8").read()

    step("Open in SmartPhylo", smartphylo_open)

    def smartphylo_errors():
        n = len(MESSAGES)
        webbrowser.open = lambda *a, **k: False
        w.open_run_in_smartphylo()
        assert any("No web browser" in m for m in MESSAGES[n:]), MESSAGES[n:]
        webbrowser.open = lambda *a, **k: True
        w._open_in_smartphylo(os.path.join(run, "nope.json"), run, None)
        assert any("File not found" in m for m in MESSAGES[n:]), MESSAGES[n:]
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (os.path.join(run, "results", "tree.nwk"), ""))
        w.open_tree_in_smartphylo()
        assert os.path.isfile(os.path.join(run, "results", "SmartPhylo_tree.html"))

    step("SmartPhylo errors and File → Open tree", smartphylo_errors)

    # ---- workflows (tab 4)
    def workflow_ui():
        wf = f["workflow"]
        wf.setValue("iqtree")
        assert not w.grp_iq.isHidden() and w.grp_augur_tree.isHidden() and w.grp_refine.isHidden()
        assert not w.tabs.isTabEnabled(3) and not w.tabs.isTabEnabled(5)
        assert w.form_iq.isRowVisible(f["iq_outgroup"])
        wf.setValue("existing")
        assert w.seq_cell.isHidden()
        f["existing_mode"].setValue("add")
        f["placement"].setValue("usher")
        assert not w.grp_add.isHidden() and w.form_add.isRowVisible(f["usher_reference"])
        assert not w.form_add.isRowVisible(f["add_keep"]) and w.grp_refine.isHidden()
        f["continue_dating"].setChecked(True)
        assert not w.grp_refine.isHidden() and w.tabs.isTabEnabled(5)
        f["existing_mode"].setValue("reanalyse")
        assert w.grp_add.isHidden() and not w.grp_refine.isHidden()
        s = w.collect_settings()
        assert s.workflow == "existing" and s.existing_mode == "reanalyse" and s.placement == "usher"
        w.load_settings(s)
        assert f["placement"].value() == "usher"
        f["continue_dating"].setChecked(False)
        f["placement"].setValue("iqtree")
        wf.setValue("augur")
        assert not w.grp_augur_tree.isHidden() and w.tabs.isTabEnabled(3)

    step("workflow selector shows the right settings", workflow_ui)

    def run_gui(timeout=900):
        from PySide6.QtCore import QElapsedTimer
        t0 = QElapsedTimer()
        t0.start()
        w.start_run(0)
        while w.btn_stop.isEnabled() and t0.elapsed() < timeout * 1000:
            app.processEvents()
        items = [w.step_list.item(i).text() for i in range(w.step_list.count())]
        log = w.log.toPlainText()
        assert items and all(x.startswith("✅") for x in items), (items, MESSAGES[-2:], log[-3000:])
        return items

    if os.name != "nt":
        from smartphylo_build import tasks
        wf_out = os.path.join(out, "gui_wf")
        os.makedirs(wf_out, exist_ok=True)
        recs = list(tasks.read_fasta(os.path.join(zika, "data", "sequences.fasta")))
        first = os.path.join(wf_out, "first.fasta")
        tasks.write_fasta(first, recs[:24])
        newer = os.path.join(wf_out, "newer.fasta")
        tasks.write_fasta(newer, recs[24:28])

        def gui_iqtree():
            w.new_project()
            f["output_dir"].setText(os.path.join(wf_out, "iq"))
            f["name"].setText("first")
            f["sequences"].setText(first)
            f["metadata"].setText("")
            f["reference"].setText("")
            f["workflow"].setValue("iqtree")
            f["iq_model"].setEditText("GTR+G")
            items = run_gui()
            assert len(items) == 2, items
            assert "IQ-TREE model GTR" in w.res_tree.text() and "log-likelihood" in w.res_tree.text(), w.res_tree.text()
            assert w.btn_smartphylo.isEnabled()

        step("GUI run: IQ-TREE only (MAFFT → IQ-TREE)", gui_iqtree)

        def gui_add():
            iq = os.path.join(wf_out, "iq")
            f["output_dir"].setText(iq)
            f["workflow"].setValue("existing")
            w.use_last_run()
            assert f["existing_tree"].text().endswith("first.treefile"), f["existing_tree"].text()
            assert f["existing_alignment"].text().endswith("aligned.fasta")
            f["output_dir"].setText(os.path.join(wf_out, "add"))
            f["name"].setText("added")
            f["existing_mode"].setValue("add")
            f["new_sequences"].setText(newer)
            f["placement"].setValue("epa-ng")
            run_gui()
            assert "4 new sample(s)" in w.res_tree.text() and "LWR" in w.res_tree.text(), w.res_tree.text()
            opened.clear()
            webbrowser.open = lambda url, *a, **k: opened.append(url) or True
            w.open_run_in_smartphylo()
            page = os.path.join(wf_out, "add", "SmartPhylo_added_view.html")
            assert os.path.isfile(page) and 'new_sample=' in open(page, encoding="utf-8").read()
            f["workflow"].setValue("augur")

        step("GUI run: add sequences with EPA-ng", gui_add)

    def about_box():
        n = len(MESSAGES)
        orig = QMessageBox.about
        QMessageBox.about = staticmethod(lambda parent, title, text: MESSAGES.append(f"about: {text}"))
        w.about()
        QMessageBox.about = orig
        assert any("Dr. Worawat Dangsagul, Ph.D." in m and "worawat.d@dmsc.mail.go.th" in m for m in MESSAGES[n:])

    step("About shows the developer", about_box)
    w._set_running(False)
    w.close()
    app.processEvents()

    print("\nDialog messages seen:")
    for m in MESSAGES:
        print("  ", m.replace("\n", " | ")[:200])
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"**GUI smoke test:** {'✅ passed' if not ERRORS else '❌ ' + str(len(ERRORS)) + ' error(s)'}\n\n")
            for e in ERRORS[:3]:
                fh.write("```\n" + e[-2500:] + "\n```\n")
    if ERRORS:
        print("\n".join(ERRORS))
        sys.exit(1)


if __name__ == "__main__":
    main()
