"""Try MAFFT through the WSL engine in several ways, each with a time limit, and print what happens."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from smartphylo_build.engine import wsl_wrap  # noqa: E402

src = os.path.abspath(sys.argv[1])
out = os.path.abspath("dbg_out.fasta")


def go(label, args, **kw):
    print(f"\n===== {label}\n$ {' '.join(args)}", flush=True)
    try:
        p = subprocess.run(args, capture_output=True, timeout=400, **kw)
        print("exit", p.returncode, "| stdout bytes", len(p.stdout))
        print((p.stdout[-1500:] + b"\n--- stderr ---\n" + p.stderr[-3000:]).decode("utf-8", "replace"))
    except subprocess.TimeoutExpired as e:
        print("TIMEOUT;", (b"".join(x for x in (e.stdout, e.stderr) if x) or b"")[-3000:].decode("utf-8", "replace"))
    if os.path.exists(out):
        print("output file size", os.path.getsize(out))
        os.remove(out)


go("version", wsl_wrap(["mafft", "--version"]))
go("auto, our wrapper", wsl_wrap(["mafft", "--auto", "--thread", "2", src], stdout=out))
go("auto, stdin=DEVNULL", wsl_wrap(["mafft", "--auto", "--thread", "2", src], stdout=out), stdin=subprocess.DEVNULL)
go("auto --quiet", wsl_wrap(["mafft", "--quiet", "--auto", "--thread", "2", src], stdout=out), stdin=subprocess.DEVNULL)
go("no --thread", wsl_wrap(["mafft", "--auto", src], stdout=out), stdin=subprocess.DEVNULL)
go("augur-like options", wsl_wrap(["mafft", "--reorder", "--anysymbol", "--nomemsave", "--adjustdirection", "--thread", "2", src],
                                  stdout=out), stdin=subprocess.DEVNULL)
go("bash -x trace (first lines)", wsl_wrap(["bash", "-c", "bash -x /opt/augur/bin/mafft --auto --thread 2 \"$1\" 2>&1 >/dev/null | head -80", "x", src]),
   stdin=subprocess.DEVNULL)

# IQ-TREE timing under WSL (ModelFinder + UFBoot + SH-aLRT), output in a Windows folder like the app does
import time  # noqa: E402
aln = os.path.abspath("dbg_aln.fasta")
subprocess.run(wsl_wrap(["mafft", "--quiet", "--auto", "--thread", "2", src], stdout=aln), stdin=subprocess.DEVNULL)
os.makedirs("dbg_iq", exist_ok=True)
for label, extra in [("GTR+G, UFBoot+SH-aLRT", ["-m", "GTR+G", "-B", "1000", "-alrt", "1000"]),
                     ("MFP, UFBoot+SH-aLRT", ["-m", "MFP", "-B", "1000", "-alrt", "1000"])]:
    t0 = time.time()
    go(f"iqtree {label}", wsl_wrap(["iqtree", "-s", aln, *extra, "-T", "2", "--prefix",
                                    os.path.abspath(os.path.join("dbg_iq", label[:3])), "-redo"]),
       stdin=subprocess.DEVNULL)
    print(f"took {time.time() - t0:.0f} s", flush=True)
