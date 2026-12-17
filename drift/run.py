"""Build drift.c, run all settings, draw the figure.  python drift/run.py"""
import os, subprocess
from concurrent.futures import ThreadPoolExecutor
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "drift.bin")
subprocess.run(["gcc", "-O2", "-ffp-contract=off", os.path.join(HERE, "drift.c"), "-o", EXE, "-lm"], check=True)
jobs = [(lam, f) for lam in (0.005, 0.0035) for f in (0.25, 0.5)]

def run(job):
    lam, f = job
    csv = os.path.join(HERE, f"curve_l{lam:g}_f{f:g}.csv")
    return subprocess.run([EXE, str(lam), str(f), csv], capture_output=True, text=True, check=True).stdout

with ThreadPoolExecutor(os.cpu_count()) as pool:
    out = "".join(pool.map(run, jobs))
os.remove(EXE)
open(os.path.join(HERE, "results.txt"), "w").write(out)
print(out)

fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
for ax, frac in zip(axes, (0.25, 0.5)):
    d = np.genfromtxt(os.path.join(HERE, f"curve_l0.005_f{frac:g}.csv"), delimiter=",", names=True)
    smooth = lambda y: np.convolve(y, np.ones(50) / 50, mode="valid")
    x = smooth(d["reset"])
    ax.plot(x, smooth(d["current"]), color="C0", label="current constraints")
    ax.plot(x, smooth(d["original"]), color="C3", label="original constraints")
    ax.plot(x, smooth(d["nolearn_current"]), color="0.5", ls="--", label="no learning (current)")
    ax.plot(x, smooth(d["nolearn_original"]), color="C3", ls=":", label="no learning (original)")
    ax.axvline(1500, color="0.7", lw=0.8)
    ax.set_title(f"{int(frac * 100)}% of constraints drift after reset 1500")
    ax.set_xlabel("reset")
axes[0].set_ylabel("energy of the settled state (lower is better)")
axes[0].legend(frameon=False, fontsize=8)
fig.suptitle("alpha = 1e-6, lambda = 0.005, mean of 30 seeds, 50-reset running average", fontsize=9)
fig.tight_layout()
fig.savefig(os.path.join(HERE, "drift.png"), dpi=150)
