"""Start the installed app (offscreen) and check it stays up for a few seconds without crashing.
Usage: python ci/launch_check.py <launcher>"""
import os
import subprocess
import sys
import time

env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
p = subprocess.Popen([sys.argv[1]], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
time.sleep(15)
if p.poll() is None:
    p.kill()
    print("PASS app started and kept running")
    sys.exit(0)
print(p.stdout.read())
print(f"FAIL app exited early with code {p.returncode}")
sys.exit(1)
