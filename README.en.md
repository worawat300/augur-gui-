# SmartPhylo

[ภาษาไทย](README.md) · **English**

A suite for building and viewing phylogenetic trees of viruses and bacteria.

| | What it does |
|---|---|
| **SmartPhylo Build** | Builds trees and time trees from sequences (filter → align → tree → TreeTime → export) — desktop app |
| **SmartPhylo View** | Views, styles and exports trees — a single HTML file that opens in a browser, works offline, no installation |

SmartPhylo Build uses [Nextstrain Augur](https://docs.nextstrain.org/projects/augur/en/stable/) for the computations.
(SmartPhylo is not a Nextstrain product and is not affiliated with or endorsed by Nextstrain.)

Repository layout: `smartphylo_build/` (Python app) · `view/SmartPhylo.html` (source of SmartPhylo View) ·
`installer/` (installers) · `ci/`, `tests/` (tests) · `tools/make_icons.py` (icon generator)

SmartPhylo Build is a desktop program for pathogen phylogenetics with
[Nextstrain Augur](https://docs.nextstrain.org/projects/augur/en/stable/), without typing commands.
It supports both **viruses** and **bacteria**.

## Features

- Choose FASTA, metadata and reference files on screen
- **Metadata builder** (see below)
- Checks the data before running (duplicate names, names that don't match, malformed dates), with a metadata preview table
- Settings for each step: filter → align → tree → refine → ancestral → translate → clades → traits → export
- Runs the steps one after another with a live log; can be stopped, and can **resume from a failed step** without starting over
- Save/open projects (`.spbuild.json`; `.augurgui.json` files from earlier versions still open) and save all commands as a `.sh` script (to re-run or attach to a report)
- Every run keeps `run_settings.spbuild.json` and `run_commands.sh` in the output folder for later review
- View the tree in Auspice (if installed locally) or open auspice.us and drop the file in

## Workflows (chosen on tab 1, configured on tab 5)

| Workflow | Use it when | Steps |
|---|---|---|
| **Nextstrain pipeline (Augur)** | You want a new tree with a time tree, traits and a map | filter → align → tree → refine → … → export |
| **IQ-TREE only** | You want an ML tree with ModelFinder (Auto), UFBoot and SH-aLRT (replicates adjustable, default 1,000), without Augur | (MAFFT) → IQ-TREE |
| **Existing tree → Add new sequences** | You want to add new samples to an existing tree | MAFFT `--add --keeplength` → place with IQ-TREE (`-g` keep the tree fixed, or `-t` start from it), EPA-ng + gappa, or UShER → (optionally continue with the time tree) |
| **Existing tree → Re-analyse** | You want a time tree, traits and a map on an existing tree without rebuilding it | refine → … → export |

- **Support values:** tick *Keep support values* and IQ-TREE's SH-aLRT/UFBoot values are matched to the branches of the
  time tree (by the set of samples below each branch) and shown in SmartPhylo View (Node labels → Support) with a threshold
- **New samples** are coloured automatically in SmartPhylo View (`new_sample`); EPA-ng also gives each new sample a
  `placement_lwr` (confidence of its placement)
- **Choosing a placement engine:** IQ-TREE for up to a few thousand sequences; EPA-ng for thousands to tens of thousands
  (the tree is not changed); UShER is the fastest but suits only closely related genomes (e.g. a single outbreak) and gives no bootstrap values

## Virus vs bacteria mode

| | Virus | Bacteria |
|---|---|---|
| Sequence file | Raw genomes (FASTA) | Prepared core-genome SNP alignment |
| Alignment | MAFFT against the reference, automatically | Skipped (the given alignment is used) |
| Reference GenBank | Required | Only needed for translation |
| Time tree | On by default | Off by default (can be turned on) |

**Preparing bacterial data** (before using the program): map reads/assemblies to a reference with Snippy and combine
them with `snippy-core` (use `core.full.aln` or `core.aln`), or use Parsnp.
If there is a lot of recombination, filter with Gubbins or ClonalFrameML first.

![Tests](../../actions/workflows/phase0.yml/badge.svg)

## 1. Install (recommended): one-file installers

Download the installer for your computer from the [Releases page](https://github.com/worawat300/smartphylo/releases/latest). Each installer contains both programs
(SmartPhylo Build and SmartPhylo View), Python and every tool they use (Augur, MAFFT, IQ-TREE, FastTree, SeqKit, EPA-ng,
gappa, UShER): no conda, no internet connection and no administrator password are needed during installation.

| Computer | File | How |
|---|---|---|
| **Windows 10 / 11** | [⬇️ SmartPhylo-0.6.1-Windows-x64-Setup.exe](https://github.com/worawat300/smartphylo/releases/download/v0.6.1/SmartPhylo-0.6.1-Windows-x64-Setup.exe) (392 MB) | Double-click → Next until done. Needs WSL turned on (see below). |
| **macOS, Apple silicon (M1–M4)** | [⬇️ SmartPhylo-0.6.1-MacOSX-arm64.pkg](https://github.com/worawat300/smartphylo/releases/download/v0.6.1/SmartPhylo-0.6.1-MacOSX-arm64.pkg) (397 MB) | Double-click, choose *Install for me only*. |
| **macOS, Intel** | [⬇️ SmartPhylo-0.6.1-MacOSX-x86_64.pkg](https://github.com/worawat300/smartphylo/releases/download/v0.6.1/SmartPhylo-0.6.1-MacOSX-x86_64.pkg) (423 MB) | Double-click, choose *Install for me only*. |
| **Linux** | [⬇️ SmartPhylo-0.6.1-Linux-x86_64.sh](https://github.com/worawat300/smartphylo/releases/download/v0.6.1/SmartPhylo-0.6.1-Linux-x86_64.sh) (529 MB) | `bash SmartPhylo-0.6.1-Linux-x86_64.sh` |

Click a file name to download it. Older versions and release notes: [all releases](https://github.com/worawat300/smartphylo/releases).

Then open **SmartPhylo Build** or **SmartPhylo View** from the Start menu (Windows), Applications in your home folder or
Launchpad (macOS), or your applications menu (Linux). From a terminal: `~/SmartPhylo/bin/smartphylo-build-launch` (Linux).

**Windows:** the analysis tools run in a small Linux system (WSL) that the installer sets up by itself, as an engine named
`SmartPhylo` (separate from any Ubuntu you may have; no Linux username/password needed). If WSL is not turned on yet,
run this once in an *administrator* PowerShell and restart:

```powershell
wsl --install --no-distribution
```

Then open SmartPhylo Build → **Settings → Set up Augur engine (WSL)…**. Files must be on a local drive or a mapped
drive letter (e.g. `Z:`) — `\\server\share` paths can't be used directly.

**Unsigned installers:** the installers are not signed yet. If Windows SmartScreen warns, click *More info → Run anyway*.
If macOS says the developer is unidentified, right-click the `.pkg` → *Open*.

### Updating from an older version

Your work and results are kept, because they live in folders you chose; program settings are kept too.

| Computer | How |
|---|---|
| **Windows** | Install over the old version. The installer replaces the WSL engine. If **Augur GUI 0.4** is still installed, uninstall it in Settings → Apps (it is a separate entry). |
| **macOS** | Delete the `~/smartphylo` folder first, then open the new `.pkg`. |
| **Linux** | Delete the old folder first (`rm -rf ~/SmartPhylo`), then run the new `.sh`; otherwise the installer stops because the folder already exists. |

**UShER on Windows** needs WSL 2. If the engine runs on WSL 1, use EPA-ng instead, or run `wsl --set-version SmartPhylo 2`.

### Uninstall

Windows: Settings → Apps → SmartPhylo → Uninstall (this also removes the WSL engine) · macOS/Linux: delete the install
folder (macOS: `~/smartphylo`, Linux: `~/SmartPhylo`) and the shortcuts (`~/Applications/SmartPhylo Build.app` or
`~/.local/share/applications/smartphylo-build.desktop`).

## 2. Developer install (Linux / macOS)

```bash
# 1) Install Miniforge or Miniconda first
# 2) Create the environment
conda env create -f environment.yml
conda activate smartphylo

# 3) (optional) Install Auspice to view results locally
npm install --global auspice

# 4) Start the program
python -m smartphylo_build      # or ./run.sh
```

### Windows

Augur's tools (MAFFT, IQ-TREE) are hard to use on Windows directly; use **WSL2 (Ubuntu)**:
install WSL2 → follow the Linux steps above inside Ubuntu → run `python -m smartphylo_build`
(Windows 11 shows GUI windows from WSL by itself).

## How to use

1. **Project and files** — choose the workflow, organism, output folder and input files → click **Check tools** to see
   whether augur, mafft and iqtree are found
2. **Metadata builder** — if you have no metadata file yet, build one here (or click **Build one…** next to the metadata field)
3. **Data check** — checks the FASTA against the metadata whenever the tab is opened: counts, a list of problems, and
   problem rows highlighted in the metadata preview
4. **Filter / Tree and clock / Traits and export** — adjust as needed (the defaults suit most work)
5. **Run and view** — click **Run all** → when done, click **Open in SmartPhylo View** (or **View tree in Auspice**)

## Metadata builder (Metadata builder tab)

1. **Load names from FASTA** — turns every sequence name into a row of the table
2. If the headers already hold information, e.g. `>TH-001|15/03/2567|Bangkok`, choose the separator (`|`) and what
   each field is (strain, date, country, …) → click **Fill table from headers**
   - If the first field is set to `strain`, the program uses the short name (`TH-001`) and, when saving, writes a new FASTA
     with matching names (Augur uses the full header as the sequence name, so without renaming the FASTA the names won't match the metadata)
3. Fill in the rest in several ways:
   - Copy cells from Excel / Google Sheets, click a cell in the table and press **Ctrl+V**
   - **Import table to merge…** — merges an existing table (CSV/TSV) by strain name, filling only empty cells
   - **Set value for selected** — puts one value into all selected cells
   - **Add column** — adds a column such as host, serotype or lineage
4. **Standardise dates** — converts many date formats to `YYYY-MM-DD` automatically:
   `15/03/2024`, `15 Mar 2024`, `2024/03/15`, `03/2024`, `20240315`,
   and **Thai Buddhist Era years**, e.g. `15/03/2567` or `15 มี.ค. 2567` → `2024-03-15`.
   Dates that can't be read are highlighted in red
5. **Save as TSV and use for this project** — saves the file and sets it as the project's metadata right away

### Maps (Map locations section)

Following Nextstrain convention, put the **province in the `division` column** and the continent in the `region` column.

1. Choose the province column → **Standardise place names** converts Thai names and variant spellings to standard names
   (เชียงใหม่, จ.เชียงใหม่, chiangmai → Chiang Mai · โคราช → Nakhon Ratchasima · ไทย → Thailand)
2. **Add region and health region** — adds the columns `region_th` (6 regions) and `health_region` (health regions 1–13)
3. Enter the columns to show on the map (default `division country`) → **Make lat_longs.tsv…**
   - The window shows the coordinates found and lets you type coordinates for names not found (leave blank to skip)
   - After saving, the program sets lat_longs, the map columns and the trait columns automatically
4. **Also search worldwide places** (optional, off by default) — searches Nextstrain's list of about 15,000 places
   worldwide (countries, states/provinces, cities), loaded only when used.
   Names from this list are shown in blue; names that occur in several places (e.g. Georgia) are orange — check their coordinates before saving

Coordinate data: the 75 Thai provinces and the worldwide list come from `nextstrain/ncov` (MIT);
Chumphon and Phichit use town-centre coordinates from Wikipedia · region and health-region coordinates are the average of their provinces (approximate).

### Metadata format

A TSV/CSV file needs at least a strain-name column (matching the FASTA names) and `date`:

```
strain	date	country	host
TH-001	2024-03-15	Thailand	human
TH-002	2024-05-XX	Thailand	human
```

Accepted dates: `YYYY-MM-DD`, `YYYY-MM-XX`, `YYYY-XX-XX`, `YYYY`, or decimal years such as `2024.21`.

## Current limitations

- Bacteria mode accepts FASTA alignments only; VCF input is not supported yet
- auspice_config can't be edited on screen yet (a prepared file can be used)
- No running of several datasets at once

## Code layout

```
smartphylo_build/
  pipeline.py   builds each workflow's commands from the settings (no GUI, testable on its own)
  newick.py     reads/writes Newick, carries support values to the time tree, marks new samples
  tasks.py      small steps the program does itself (joining alignments, EPA-ng model, UShER output, IQ-TREE report)
  runner.py     runs steps without the GUI (used by the tests) and finds programs such as iqtree2/iqtree3
  datacheck.py  checks FASTA against metadata
  metabuild.py  metadata builder logic (date conversion, table merging, FASTA renaming)
  geo.py        place-name matching and lat_longs.tsv
  engine.py     runs Augur in WSL on Windows (converts C:\ paths to /mnt/c/)
  builder_ui.py Metadata builder screen
  refine_results.py reads the clock rate and root date from refine output
  resources.py  finds bundled files (from source and when packaged with PyInstaller)
  smartphylo_bridge.py builds refine/export commands and opens results in SmartPhylo
  assets/       SmartPhylo.html
  data/         coordinates of Thai provinces, countries and worldwide places
  app.py        PySide6 main window
tests/          run with  python tests/test_pipeline.py, test_metabuild.py, test_geo.py, test_timetree.py, test_engine.py, test_workflows.py
```

## Licences

This program calls Augur as an external command; it does not modify Augur's code.
Augur is released under AGPL-3.0 — if you modify Augur itself or offer it as a network service, check the licence terms first.
Licences of the other bundled tools are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Time tree (TreeTime) and SmartPhylo

Tab **Tree and clock → Refine — Time tree (TreeTime)**
- **Enable time tree** — turns on by itself when the metadata has a `date` column (virus mode), and off when it doesn't
- **Root**: best / least-squares / min_dev / oldest / mid_point / outgroup (several tip names can be entered)
- **Coalescent**: opt / skyline, or type a number for Tc
- **Clock rate**: empty = estimated from the data, or a fixed value (subs/site/yr) + clock std. dev. (optional)
- **Clock filter (IQD)**: default 4, can be set to Off
- **Date inference**: marginal (default, gives confidence intervals) / joint, and the **Date confidence** box

Before running, the program checks that there is a `date` column and that the dates of the samples to analyse can be read
(YYYY-MM-DD, YYYY-MM, decimal years such as 2024.25, or XX for unknown parts).
The last settings used are remembered for new projects.

After a run, the **Results** panel on the Run and view tab shows the clock rate and the root date with 95% confidence intervals.
**Open in SmartPhylo View** opens the result in SmartPhylo in your browser (offline; no data is uploaded),
and **File → Open tree in SmartPhylo View…** opens any tree file (Auspice JSON, timetree.nexus, Newick, BEAST).
The bundled SmartPhylo (`view/SmartPhylo.html`) is used, or another file chosen in **Settings → SmartPhylo View location…**

### Packaging with PyInstaller

Include the data folders (on Windows use `;` instead of `:`):

```bash
pyinstaller -n SmartPhyloBuild --windowed installer/windows/launch.py \
  --add-data "smartphylo_build/assets:smartphylo_build/assets" --add-data "smartphylo_build/data:smartphylo_build/data" \
  --add-data "view/SmartPhylo.html:smartphylo_build/assets"
```

## Automated tests (GitHub Actions)

Every push to `main` is tested on Linux, macOS (Apple silicon and Intel) and Windows:

1. All unit tests
2. A full Augur run on Nextstrain's Zika example data (virus mode, and bacteria mode with a ready-made alignment),
   plus the IQ-TREE only and existing-tree workflows (IQ-TREE, EPA-ng and UShER placement, re-analysis, support values)
3. The program window opened offscreen, with the main functions clicked one by one, including real runs of the new workflows

The installers are built, installed and run on every platform as well; on Windows the analysis runs through the WSL engine.
See the results under **Actions → Phase 0 feasibility → latest run → Summary**.
