"""Start the installed app (offscreen) and check that its main window really opened.

The app writes a marker file and quits when SMARTPHYLO_SELFTEST is set. An error dialog or a crash
leaves no marker, so it fails here (staying alive alone is not proof — an error dialog stays alive too).
Usage: python ci/launch_check.py <launcher>
"""
import os
import subprocess
import sys
import tempfile
import time

marker = os.path.join(tempfile.mkdtemp(), "selftest.txt")
env = dict(os.environ, QT_QPA_PLATFORM="offscreen", SMARTPHYLO_SELFTEST=marker)
p = subprocess.Popen([sys.argv[1]], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                     encoding="utf-8", errors="replace")
deadline = time.time() + 120
while time.time() < deadline and p.poll() is None:
    time.sleep(1)
if p.poll() is None:
    p.kill()
out = p.stdout.read() if p.stdout else ""
ok = os.path.isfile(marker) and open(marker, encoding="utf-8").read().startswith("ok")
print(out[-3000:])
if ok:
    print("PASS main window opened:", open(marker, encoding="utf-8").read())
    sys.exit(0)
print(f"FAIL no selftest marker (exit code {p.returncode}) — the app did not open its main window")
sys.exit(1)
