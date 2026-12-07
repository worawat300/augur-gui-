"""
Build the installer for this platform:  python installer/build.py <output dir>

Builds the app wheel, fills in construct.yaml from the template, and runs `constructor`.
Needs: constructor (conda-forge), pip.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist"))
    os.makedirs(out, exist_ok=True)
    version = re.search(r'__version__\s*=\s*"([^"]+)"',
                        open(os.path.join(ROOT, "smartphylo_build", "__init__.py"), encoding="utf-8").read()).group(1)
    # SmartPhylo View: single source copy lives in view/; bundle it with the app
    shutil.copy(os.path.join(ROOT, "view", "SmartPhylo.html"), os.path.join(ROOT, "smartphylo_build", "assets"))
    with tempfile.TemporaryDirectory() as work:
        subprocess.run([sys.executable, "-m", "pip", "wheel", ROOT, "--no-deps", "-w", work], check=True)
        wheel = os.path.basename(glob.glob(os.path.join(work, "smartphylo_build-*.whl"))[0])
        for f in ("post_install.sh",):
            shutil.copy(os.path.join(HERE, f), work)
        with open(os.path.join(work, "NOTICE.txt"), "w", encoding="utf-8") as fh:
            fh.write(f"SmartPhylo {version} (SmartPhylo Build and SmartPhylo View)\n\n")
            fh.write(open(os.path.join(ROOT, "THIRD_PARTY_NOTICES.md"), encoding="utf-8").read())
        tpl = open(os.path.join(HERE, "construct.yaml.in"), encoding="utf-8").read()
        open(os.path.join(work, "construct.yaml"), "w", encoding="utf-8").write(
            tpl.replace("@VERSION@", version).replace("@WHEEL@", wheel))
        print(open(os.path.join(work, "construct.yaml")).read(), flush=True)
        subprocess.run(["constructor", work, "--output-dir", out], check=True)
    for f in sorted(os.listdir(out)):
        print(f"{f}\t{os.path.getsize(os.path.join(out, f)) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
