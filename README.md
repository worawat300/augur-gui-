# SmartPhylo

**ภาษาไทย** · [English](README.en.md)

ชุดโปรแกรมวิเคราะห์และแสดงผลต้นไม้วิวัฒนาการ สำหรับไวรัสและแบคทีเรีย

| | หน้าที่ |
|---|---|
| **SmartPhylo Build** | สร้างต้นไม้และ time tree จากลำดับ (filter → align → tree → TreeTime → export) — โปรแกรม desktop |
| **SmartPhylo View** | ดู ตกแต่ง และส่งออกต้นไม้ — ไฟล์ HTML เดียว เปิดในเบราว์เซอร์ ใช้แบบ offline ได้ ไม่ต้องติดตั้ง |

SmartPhylo Build ใช้ [Nextstrain Augur](https://docs.nextstrain.org/projects/augur/en/stable/) เป็นตัวคำนวณ
(SmartPhylo ไม่ได้เป็นโปรแกรมของ Nextstrain และไม่ได้รับการรับรองจาก Nextstrain)

โครงสร้าง repo: `smartphylo_build/` (แอป Python) · `view/SmartPhylo.html` (ต้นฉบับของ SmartPhylo View) ·
`installer/` (ตัวติดตั้ง) · `ci/`, `tests/` (การทดสอบ) · `tools/make_icons.py` (สร้างไอคอน)



โปรแกรม desktop สำหรับวิเคราะห์วิวัฒนาการเชื้อด้วย [Nextstrain Augur](https://docs.nextstrain.org/projects/augur/en/stable/)
โดยไม่ต้องพิมพ์คำสั่งเอง รองรับทั้ง **ไวรัส** และ **แบคทีเรีย** (หน้าจอโปรแกรมเป็นภาษาอังกฤษ)

## ความสามารถ

- เลือกไฟล์ FASTA, metadata, reference ผ่านหน้าจอ
- **ตัวช่วยสร้าง metadata** (ดูหัวข้อด้านล่าง)
- ตรวจความสอดคล้องของข้อมูลก่อนรัน (ชื่อซ้ำ, ชื่อที่ไม่ตรงกัน, รูปแบบวันที่ผิด) พร้อมตารางดูตัวอย่าง metadata
- ตั้งค่าแต่ละขั้น: filter → align → tree → refine → ancestral → translate → clades → traits → export
- รันทีละขั้นต่อเนื่อง เห็น log สด หยุดได้ และ **รันต่อจากขั้นที่ล้มเหลว** ได้โดยไม่ต้องเริ่มใหม่
- บันทึก/เปิดโปรเจกต์ (`.spbuild.json`; ไฟล์ `.augurgui.json` จากเวอร์ชันก่อนยังเปิดได้) และบันทึกคำสั่งทั้งหมดเป็นสคริปต์ `.sh` (ใช้รันซ้ำหรือแนบในรายงานได้)
- ทุกครั้งที่รัน จะเก็บ `run_settings.spbuild.json` และ `run_commands.sh` ไว้ในโฟลเดอร์ผลลัพธ์เพื่อตรวจย้อนหลัง
- เปิดดูต้นไม้ใน Auspice (ถ้าติดตั้ง auspice ในเครื่อง) หรือเปิด auspice.us ให้ลากไฟล์ไปวาง

## เวิร์กโฟลว์ (เลือกที่แท็บ 1, ตั้งค่าที่แท็บ 5)

| เวิร์กโฟลว์ | ใช้เมื่อ | ขั้นตอน |
|---|---|---|
| **Nextstrain pipeline (Augur)** | สร้างต้นไม้ใหม่พร้อม time tree, traits และแผนที่ | filter → align → tree → refine → … → export |
| **IQ-TREE only** | ต้องการ ML tree พร้อม ModelFinder (Auto), UFBoot และ SH-aLRT (กำหนดจำนวนรอบได้ ค่าเริ่มต้น 1,000) โดยไม่ใช้ Augur | (MAFFT) → IQ-TREE |
| **Existing tree → Add new sequences** | เพิ่มตัวอย่างใหม่ลงในต้นไม้เดิม | MAFFT `--add --keeplength` → วางด้วย IQ-TREE (`-g` คงต้นไม้เดิม หรือ `-t` เริ่มจากต้นไม้เดิม), EPA-ng + gappa หรือ UShER → (ต่อด้วย time tree ได้) |
| **Existing tree → Re-analyse** | ทำ time tree, traits และแผนที่บนต้นไม้เดิมโดยไม่สร้างใหม่ | refine → … → export |

- **ค่า support:** ติ๊ก *Keep support values* แล้วค่า SH-aLRT/UFBoot ของ IQ-TREE จะถูกจับคู่กับกิ่งของ time tree
  (ดูจากชุดตัวอย่างใต้กิ่ง) และแสดงใน SmartPhylo View (Node labels → Support) พร้อมเกณฑ์ขั้นต่ำ
- **ตัวอย่างใหม่** จะถูกระบายสีให้อัตโนมัติใน SmartPhylo View (`new_sample`); EPA-ng ให้ค่า `placement_lwr`
  (ความมั่นใจของตำแหน่งที่วาง) กับตัวอย่างใหม่แต่ละตัว
- **เลือกเครื่องมือวาง:** IQ-TREE เหมาะกับไม่เกินไม่กี่พันลำดับ; EPA-ng หลักพันถึงหลักหมื่น (ต้นไม้ไม่ถูกแก้);
  UShER เร็วที่สุดแต่เหมาะกับเชื้อที่ใกล้ชิดกันมาก (เช่น การระบาดชุดเดียวกัน) และไม่มีค่า bootstrap

## โหมดไวรัส vs แบคทีเรีย

| | ไวรัส | แบคทีเรีย |
|---|---|---|
| ไฟล์ลำดับ | จีโนมดิบ (FASTA) | core-genome SNP alignment ที่เตรียมแล้ว |
| Alignment | MAFFT กับ reference ให้อัตโนมัติ | ข้าม (ใช้ alignment ที่ให้มา) |
| Reference GenBank | จำเป็น | ใช้เมื่อต้องการแปลรหัสเท่านั้น |
| Time-tree | เปิดเป็นค่าเริ่มต้น | ปิดเป็นค่าเริ่มต้น (เปิดได้) |

**การเตรียมข้อมูลแบคทีเรีย** (ทำก่อนใช้โปรแกรม): map reads/assemblies กับ reference ด้วย
Snippy แล้วรวมด้วย `snippy-core` (ใช้ไฟล์ `core.full.aln` หรือ `core.aln`) หรือใช้ Parsnp
ถ้ามีการ recombination มาก ควรกรองด้วย Gubbins หรือ ClonalFrameML ก่อน

![Tests](../../actions/workflows/phase0.yml/badge.svg)

## 1. ติดตั้ง (แนะนำ): ตัวติดตั้งไฟล์เดียว

ดาวน์โหลดตัวติดตั้งที่ตรงกับเครื่องจาก[หน้า Releases](https://github.com/worawat300/smartphylo/releases/latest) ตัวติดตั้งแต่ละไฟล์มีทั้งสองโปรแกรม
(SmartPhylo Build และ SmartPhylo View), Python และเครื่องมือที่ใช้ทั้งหมด (Augur, MAFFT, IQ-TREE, FastTree, SeqKit,
EPA-ng, gappa, UShER) ไม่ต้องใช้ conda ไม่ต้องต่ออินเทอร์เน็ต และไม่ต้องใช้รหัสผ่านผู้ดูแลระบบตอนติดตั้ง

| เครื่อง | ไฟล์ | วิธีติดตั้ง |
|---|---|---|
| **Windows 10 / 11** | [⬇️ SmartPhylo-0.6.1-Windows-x64-Setup.exe](https://github.com/worawat300/smartphylo/releases/download/v0.6.1/SmartPhylo-0.6.1-Windows-x64-Setup.exe) (392 MB) | ดับเบิลคลิก → Next จนจบ ต้องเปิด WSL ไว้ก่อน (ดูด้านล่าง) |
| **macOS ชิป Apple (M1–M4)** | [⬇️ SmartPhylo-0.6.1-MacOSX-arm64.pkg](https://github.com/worawat300/smartphylo/releases/download/v0.6.1/SmartPhylo-0.6.1-MacOSX-arm64.pkg) (397 MB) | ดับเบิลคลิก แล้วเลือก *Install for me only* |
| **macOS ชิป Intel** | [⬇️ SmartPhylo-0.6.1-MacOSX-x86_64.pkg](https://github.com/worawat300/smartphylo/releases/download/v0.6.1/SmartPhylo-0.6.1-MacOSX-x86_64.pkg) (423 MB) | ดับเบิลคลิก แล้วเลือก *Install for me only* |
| **Linux** | [⬇️ SmartPhylo-0.6.1-Linux-x86_64.sh](https://github.com/worawat300/smartphylo/releases/download/v0.6.1/SmartPhylo-0.6.1-Linux-x86_64.sh) (529 MB) | `bash SmartPhylo-0.6.1-Linux-x86_64.sh` |

กดชื่อไฟล์เพื่อดาวน์โหลด รุ่นเก่าและรายละเอียดของแต่ละรุ่นดูได้ที่[รายการ release ทั้งหมด](https://github.com/worawat300/smartphylo/releases)

จากนั้นเปิด **SmartPhylo Build** หรือ **SmartPhylo View** จากเมนู Start (Windows), โฟลเดอร์ Applications ในโฟลเดอร์ Home
หรือ Launchpad (macOS) หรือเมนูโปรแกรม (Linux) ถ้าใช้ terminal บน Linux: `~/SmartPhylo/bin/smartphylo-build-launch`

**Windows:** เครื่องมือวิเคราะห์ทำงานในระบบ Linux ขนาดเล็ก (WSL) ที่ตัวติดตั้งตั้งค่าให้เอง เป็น engine ชื่อ `SmartPhylo`
(แยกจาก Ubuntu ที่อาจมีอยู่แล้ว ไม่ต้องตั้ง username/password ของ Linux) ถ้ายังไม่ได้เปิด WSL ให้รันคำสั่งนี้ครั้งเดียวใน
PowerShell แบบ *administrator* แล้วรีสตาร์ตเครื่อง:

```powershell
wsl --install --no-distribution
```

จากนั้นเปิด SmartPhylo Build → **Settings → Set up Augur engine (WSL)…** ไฟล์ที่ใช้ต้องอยู่บนไดรฟ์ในเครื่องหรือไดรฟ์ที่
map เป็นตัวอักษร (เช่น `Z:`) ใช้ path แบบ `\\server\share` ตรง ๆ ไม่ได้

**ตัวติดตั้งยังไม่ได้ลงนามดิจิทัล:** ถ้า Windows SmartScreen เตือน ให้กด *More info → Run anyway*
ถ้า macOS แจ้งว่าไม่รู้จักผู้พัฒนา ให้คลิกขวาที่ไฟล์ `.pkg` → *Open*

### อัปเดตจากรุ่นเก่า

งานและไฟล์ผลลัพธ์ไม่หาย เพราะอยู่ในโฟลเดอร์ที่ผู้ใช้เลือกเอง ค่าที่ตั้งในโปรแกรมก็ยังอยู่

| เครื่อง | วิธีอัปเดต |
|---|---|
| **Windows** | ติดตั้งทับได้เลย ตัวติดตั้งเปลี่ยน engine ใน WSL ให้เอง ถ้ายังมี **Augur GUI 0.4** ให้ uninstall ที่ Settings → Apps (เป็นคนละรายการ) |
| **macOS** | ลบโฟลเดอร์ `~/smartphylo` ก่อน แล้วเปิดไฟล์ `.pkg` ตัวใหม่ |
| **Linux** | ลบโฟลเดอร์เดิมก่อน (`rm -rf ~/SmartPhylo`) แล้วรันไฟล์ `.sh` ตัวใหม่ ถ้าไม่ลบ ตัวติดตั้งจะหยุดเพราะโฟลเดอร์มีอยู่แล้ว |

**UShER บน Windows** ต้องใช้ WSL 2 ถ้า engine อยู่บน WSL 1 ให้ใช้ EPA-ng แทน หรือรัน `wsl --set-version SmartPhylo 2`

### ถอนการติดตั้ง

Windows: Settings → Apps → SmartPhylo → Uninstall (ลบ engine ใน WSL ให้ด้วย) · macOS/Linux: ลบโฟลเดอร์ที่ติดตั้ง
(macOS: `~/smartphylo`, Linux: `~/SmartPhylo`) และทางลัด (`~/Applications/SmartPhylo Build.app` หรือ
`~/.local/share/applications/smartphylo-build.desktop`)

## 2. การติดตั้งสำหรับนักพัฒนา (Linux / macOS)

```bash
# 1) ติดตั้ง Miniforge หรือ Miniconda ก่อน
# 2) สร้าง environment
conda env create -f environment.yml
conda activate smartphylo

# 3) (ไม่บังคับ) ติดตั้ง Auspice ไว้ดูผลในเครื่อง
npm install --global auspice

# 4) เปิดโปรแกรม
python -m smartphylo_build      # หรือ ./run.sh
```

### Windows

เครื่องมือของ Augur (MAFFT, IQ-TREE) ใช้บน Windows โดยตรงได้ยาก แนะนำใช้ **WSL2 (Ubuntu)**:
ติดตั้ง WSL2 → ทำขั้นตอน Linux ด้านบนใน Ubuntu → รัน `python -m smartphylo_build`
(Windows 11 แสดงหน้าต่าง GUI จาก WSL ได้เอง)

## วิธีใช้

1. **Project and files** เลือก workflow, ชนิดเชื้อ, โฟลเดอร์ผลลัพธ์, ไฟล์นำเข้า → กด **Check tools** เพื่อดูว่าเจอ augur, mafft, iqtree
2. **Metadata builder** ถ้ายังไม่มีไฟล์ metadata สร้างได้ที่นี่ (หรือกด **Build one…** ข้างช่อง metadata)
3. **Data check** ตรวจ FASTA กับ metadata ให้อัตโนมัติเมื่อเปิดแท็บ แสดงจำนวนที่จับคู่ได้ รายการปัญหา และไฮไลต์แถวที่มีปัญหาในตาราง metadata
4. **Filter / Tree and clock / Traits and export** ปรับค่าตามต้องการ (ค่าเริ่มต้นใช้ได้กับงานทั่วไป)
5. **Run and view** กด **Run all** → เมื่อเสร็จกด **Open in SmartPhylo View** (หรือ **View tree in Auspice**)

## ตัวช่วยสร้าง metadata (แท็บ Metadata builder)

1. **Load names from FASTA** — ดึงชื่อลำดับทั้งหมดมาเป็นแถวในตาราง
2. ถ้า header มีข้อมูลอยู่แล้ว เช่น `>TH-001|15/03/2567|Bangkok` เลือกตัวคั่น (`|`) แล้วเลือกว่าแต่ละช่องคืออะไร
   (strain, date, country, …) → กด **Fill table from headers**
   - ถ้าเลือกช่องแรกเป็น `strain` โปรแกรมจะใช้ชื่อสั้น (`TH-001`) และเขียนไฟล์ FASTA ใหม่ที่เปลี่ยนชื่อให้ตรงกันตอนบันทึก
     (Augur ใช้ชื่อเต็มของ header เป็นชื่อลำดับ ถ้าไม่เปลี่ยนชื่อ FASTA ชื่อจะไม่ตรงกับ metadata)
3. เติมข้อมูลที่เหลือได้หลายวิธี:
   - คัดลอกเซลล์จาก Excel / Google Sheets แล้วคลิกเซลล์ในตารางและกด **Ctrl+V**
   - **Import table to merge…** — รวมตารางที่มีอยู่ (CSV/TSV) โดยจับคู่ตามชื่อ strain เติมเฉพาะช่องที่ว่าง
   - **Set value for selected** — ใส่ค่าเดียวกันให้หลายเซลล์ที่เลือก
   - **Add column** — เพิ่มคอลัมน์ เช่น host, serotype, lineage
4. **Standardise dates** — แปลงวันที่หลายรูปแบบเป็น `YYYY-MM-DD` อัตโนมัติ:
   `15/03/2024`, `15 Mar 2024`, `2024/03/15`, `03/2024`, `20240315`
   และ **ปี พ.ศ.** เช่น `15/03/2567` หรือ `15 มี.ค. 2567` → `2024-03-15`
   วันที่ที่อ่านไม่ออกจะถูกไฮไลต์สีแดง
5. **Save as TSV and use for this project** — บันทึกและตั้งเป็นไฟล์ metadata ของโปรเจกต์ทันที

### แผนที่ (ส่วน Map locations)

ตามธรรมเนียมของ Nextstrain ให้ใส่ **จังหวัดในคอลัมน์ `division`** และทวีปในคอลัมน์ `region`

1. เลือกคอลัมน์จังหวัด → **Standardise place names** แปลงชื่อไทยหรือตัวสะกดต่าง ๆ เป็นชื่อมาตรฐาน
   (เชียงใหม่, จ.เชียงใหม่, chiangmai → Chiang Mai · โคราช → Nakhon Ratchasima · ไทย → Thailand)
2. **Add region and health region** — เพิ่มคอลัมน์ `region_th` (6 ภาค) และ `health_region` (เขตสุขภาพ 1–13)
3. ระบุคอลัมน์ที่จะแสดงบนแผนที่ (ค่าเริ่มต้น `division country`) → **Make lat_longs.tsv…**
   - หน้าต่างจะแสดงพิกัดที่หาเจอ และให้พิมพ์พิกัดเองสำหรับชื่อที่หาไม่เจอ (เว้นว่างเพื่อข้าม)
   - บันทึกแล้วโปรแกรมตั้งค่า lat_longs, คอลัมน์แผนที่ และคอลัมน์ traits ให้อัตโนมัติ
4. **Also search worldwide places** (ตัวเลือกพิเศษ ปิดไว้เป็นค่าเริ่มต้น) — ค้นหาจากรายชื่อสถานที่ทั่วโลกของ Nextstrain
   ราว 15,000 แห่ง (ประเทศ รัฐ/จังหวัด เมือง) โหลดเฉพาะตอนใช้
   ชื่อที่มาจากรายชื่อนี้จะเป็นสีฟ้า ชื่อที่ซ้ำกันหลายที่ (เช่น Georgia) จะเป็นสีส้มให้ตรวจพิกัดก่อนบันทึก

ข้อมูลพิกัด: จังหวัดไทย 75 จังหวัดและรายชื่อทั่วโลกจาก `nextstrain/ncov` (MIT)
ส่วนชุมพรและพิจิตรใช้พิกัดตัวเมืองจาก Wikipedia · พิกัดของภาคและเขตสุขภาพเป็นค่าเฉลี่ยของจังหวัดในกลุ่ม (โดยประมาณ)

### รูปแบบ metadata

ไฟล์ TSV/CSV อย่างน้อยต้องมีคอลัมน์ชื่อ strain (ตรงกับชื่อใน FASTA) และ `date`:

```
strain	date	country	host
TH-001	2024-03-15	Thailand	human
TH-002	2024-05-XX	Thailand	human
```

วันที่รองรับ `YYYY-MM-DD`, `YYYY-MM-XX`, `YYYY-XX-XX`, `YYYY` หรือปีทศนิยม เช่น `2024.21`

## ข้อจำกัดของต้นแบบนี้

- โหมดแบคทีเรียรับเฉพาะ alignment แบบ FASTA ยังไม่รองรับ VCF input
- ยังไม่มีการแก้ auspice_config ในหน้าจอ (ใส่ไฟล์ที่เตรียมไว้ได้)
- ไม่มีการรันหลายชุดข้อมูลพร้อมกัน

## โครงสร้างโค้ด

```
smartphylo_build/
  pipeline.py   สร้างคำสั่งของแต่ละเวิร์กโฟลว์จากค่าที่ตั้ง (ไม่มี GUI, ทดสอบแยกได้)
  newick.py     อ่าน/เขียน Newick, ย้ายค่า support ไปยัง time tree, ทำเครื่องหมายตัวอย่างใหม่
  tasks.py      ขั้นตอนย่อยที่โปรแกรมทำเอง (รวม alignment, โมเดล EPA-ng, ผล UShER, รายงาน IQ-TREE)
  runner.py     รันขั้นตอนโดยไม่ใช้ GUI (ใช้ในการทดสอบ) และหาโปรแกรมเช่น iqtree2/iqtree3
  datacheck.py  ตรวจ FASTA กับ metadata
  metabuild.py  ตรรกะของตัวช่วยสร้าง metadata (แปลงวันที่, รวมตาราง, เปลี่ยนชื่อ FASTA)
  geo.py        จับคู่ชื่อสถานที่และสร้าง lat_longs.tsv
  engine.py     รัน Augur ใน WSL บน Windows (แปลง path C:\ → /mnt/c/)
  builder_ui.py หน้าจอ Metadata builder
  refine_results.py อ่าน clock rate และวันที่ root จากผล refine
  resources.py  หาไฟล์ที่แนบมากับโปรแกรม (ใช้ได้ทั้งตอนรันจากซอร์สและตอนแพ็ก PyInstaller)
  smartphylo_bridge.py สร้างคำสั่ง refine/export และเปิดผลใน SmartPhylo
  assets/       SmartPhylo.html
  data/         พิกัดจังหวัดไทย ประเทศ และสถานที่ทั่วโลก
  app.py        หน้าต่างหลัก PySide6
tests/          ทดสอบด้วย  python tests/test_pipeline.py, test_metabuild.py, test_geo.py, test_timetree.py, test_engine.py, test_workflows.py
```

## สัญญาอนุญาต

โปรแกรมนี้เรียก Augur เป็นคำสั่งภายนอก ไม่ได้แก้ไขโค้ดของ Augur
Augur เผยแพร่ภายใต้ AGPL-3.0 — ถ้าจะแก้ไขโค้ดของ Augur เองหรือนำไปให้บริการผ่านเครือข่าย ควรตรวจเงื่อนไขของสัญญาอนุญาตก่อน

## Time tree (TreeTime) และ SmartPhylo

แท็บ **Tree and clock → Refine — Time tree (TreeTime)**
- **Enable time tree** — เปิดเองเมื่อ metadata มีคอลัมน์ `date` (โหมดไวรัส) และปิดเองเมื่อไม่มี
- **Root**: best / least-squares / min_dev / oldest / mid_point / outgroup (พิมพ์ชื่อ tip ได้หลายชื่อ)
- **Coalescent**: opt / skyline หรือพิมพ์ตัวเลข Tc
- **Clock rate**: ว่าง = ประมาณจากข้อมูล หรือใส่ค่าคงที่ (subs/site/yr) + clock std. dev. (ไม่บังคับ)
- **Clock filter (IQD)**: ค่าเริ่มต้น 4 ตั้งเป็น Off ได้
- **Date inference**: marginal (ค่าเริ่มต้น มีช่วงความเชื่อมั่น) / joint และช่อง **Date confidence**

ก่อนรัน โปรแกรมตรวจว่ามีคอลัมน์ `date` และวันที่ของตัวอย่างที่จะวิเคราะห์อ่านได้
(YYYY-MM-DD, YYYY-MM, ปีทศนิยม เช่น 2024.25 หรือมี XX แทนส่วนที่ไม่รู้)
ค่าที่ตั้งล่าสุดจะถูกจำไว้ใช้กับโปรเจกต์ใหม่

หลังรัน แผง **Results** ในแท็บ Run and view แสดง clock rate และวันที่ของ root พร้อมช่วงความเชื่อมั่น 95%
ปุ่ม **Open in SmartPhylo View** เปิดผลใน SmartPhylo ผ่านเบราว์เซอร์ (offline ไม่อัปโหลดข้อมูล)
และเมนู **File → Open tree in SmartPhylo View…** เปิดไฟล์ต้นไม้ใดก็ได้ (Auspice JSON, timetree.nexus, Newick, BEAST)
ใช้ SmartPhylo ที่แนบมากับโปรแกรม (`view/SmartPhylo.html`) หรือเลือกไฟล์อื่นที่ **Settings → SmartPhylo View location…**

### แพ็กด้วย PyInstaller

ต้องแนบโฟลเดอร์ข้อมูลไปด้วย (Windows ใช้ `;` แทน `:`):

```bash
pyinstaller -n SmartPhyloBuild --windowed installer/windows/launch.py \
  --add-data "smartphylo_build/assets:smartphylo_build/assets" --add-data "smartphylo_build/data:smartphylo_build/data" \\
  --add-data "view/SmartPhylo.html:smartphylo_build/assets"
```

## การทดสอบอัตโนมัติ (GitHub Actions)

ทุกครั้งที่ push ขึ้น `main` ระบบจะทดสอบบน Linux, macOS (Apple Silicon และ Intel) และ Windows แบบไม่มี WSL:

1. unit tests ทั้งหมด
2. รัน Augur ครบทุกขั้นด้วยข้อมูลตัวอย่าง Zika ของ Nextstrain (โหมดไวรัส และโหมดแบคทีเรียโดยใช้ alignment สำเร็จรูป)
3. เปิดหน้าจอโปรแกรมแบบไม่มีจอ (offscreen) แล้วกดฟังก์ชันหลักทีละอย่าง

บน Windows ทดสอบสองแบบ คือ PATH สะอาดแบบเครื่องสำนักงานทั่วไป และแบบที่มี Git Bash
ดูผลรวมได้ที่แท็บ **Actions → Phase 0 feasibility → งานล่าสุด → Summary**
