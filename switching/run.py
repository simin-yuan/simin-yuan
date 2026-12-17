"""Build switching.c and run every condition; writes results.txt.  python switching/run.py"""
import math, os, subprocess
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "switching.bin")
subprocess.run(["gcc", "-O2", "-ffp-contract=off", os.path.join(HERE, "switching.c"), "-o", EXE, "-lm"], check=True)

jobs = [("check", 0.0035, 1e-6, 1, 1)]
# 1. switching after every reset, and the two averaging controls
for lam in (0.002, 0.0035, 0.005, 0.0055, 0.006, 0.0065, 0.007, 0.008, 0.01, 0.012):
    for mode in ("alt", "avg", "sum"):
        jobs.append((mode, lam, 1e-6, 1, 6000))
# 2. block length in half-lives, alpha scaled with lambda (same memory strength),
#    whole number of A/B cycles
for lam in (0.00175, 0.0035, 0.007):
    half = math.log(2) / lam
    for x in (0.05, 0.5, 1, 2, 4, 8):
        block = max(1, round(x * half))
        cycles = max(1, round(21 / lam / (2 * block)))
        jobs.append(("alt", lam, 1e-6 * lam / 0.0035, block, 2 * block * cycles))

def run(job):
    args = [EXE, job[0], "%g" % job[1], "%.6g" % job[2], str(job[3]), str(job[4])]
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout.strip()

with ThreadPoolExecutor(os.cpu_count()) as pool:
    lines = list(pool.map(run, jobs))
with open(os.path.join(HERE, "results.txt"), "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
