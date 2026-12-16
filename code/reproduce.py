"""Rebuild every figure and number from the CSV files in results/.

Usage:  python code/reproduce.py
"""

import csv
import json
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import TwoSlopeNorm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "results")
FIGURES = os.path.join(ROOT, "figures")
DOCS = os.path.join(ROOT, "docs")

TEXT_FIELDS = {"experiment", "run_id", "group", "created_utc"}
BOOL_FIELDS = {"learn"}
INT_FIELDS = {"N", "seed", "rounds", "mode", "event_round", "eval_start",
              "eval_end", "fixed_sweeps", "recovery_plateau", "recovery_pre"}


# ---------------------------------------------------------------------------
# Loading and statistics.
# ---------------------------------------------------------------------------

def read_csv(name):
    path = os.path.join(RESULTS, name + ".csv")
    if not os.path.exists(path):
        return []
    out = []
    with open(path, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d = {}
            for k, v in row.items():
                if k in TEXT_FIELDS:
                    d[k] = v
                elif k in BOOL_FIELDS:
                    d[k] = int(v)
                elif k in INT_FIELDS:
                    try:
                        d[k] = int(float(v))
                    except Exception:
                        d[k] = -1
                else:
                    try:
                        d[k] = float(v)
                    except Exception:
                        d[k] = float("nan")
            out.append(d)
    return out


def boot_ci(x, n_boot=10000, seed=12345):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if x.size == 0:
        return float("nan"), float("nan"), float("nan"), 0
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot)
    for b in range(n_boot):
        means[b] = x[rng.integers(0, x.size, x.size)].mean()
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(x.mean()), float(lo), float(hi), int(x.size)


def paired_stats(learn_rows, base_rows, key, value="E_mean"):
    base = {}
    for row in base_rows:
        base[(row[key[0]], row[key[1]])] = row[value]
    diffs = []
    seeds = []
    for row in learn_rows:
        k = (row[key[0]], row[key[1]])
        if k in base:
            diffs.append(row[value] - base[k])
            seeds.append(row[key[1]])
    return np.array(diffs, dtype=float), seeds


def fmt_ci(mean, lo, hi, nd=2):
    return "%.*f [%.*f, %.*f]" % (nd, mean, nd, lo, nd, hi)


def spearman(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.size < 3:
        return float("nan")
    rx = np.argsort(np.argsort(x)).astype(float)
    ry = np.argsort(np.argsort(y)).astype(float)
    rx -= rx.mean()
    ry -= ry.mean()
    den = math.sqrt((rx * rx).sum() * (ry * ry).sum())
    return float((rx * ry).sum() / den) if den else float("nan")


# ---------------------------------------------------------------------------
# E1.
# ---------------------------------------------------------------------------

def do_e1():
    rows = read_csv("E1")
    if not rows:
        return None
    on = {r["seed"]: r["E_mean"] for r in rows if r["group"] == "learn_on"}
    off = {r["seed"]: r["E_mean"] for r in rows if r["group"] == "learn_off"}
    seeds = sorted(set(on) & set(off))
    a = np.array([on[s] for s in seeds])
    b = np.array([off[s] for s in seeds])
    diff = a - b
    mean, lo, hi, n = boot_ci(diff)
    rng = np.random.default_rng(12345)
    signs = rng.integers(0, 2, size=(10000, n)) * 2 - 1
    perm = (signs * diff).mean(axis=1)
    p = (1 + np.sum(perm <= mean)) / 10001

    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    for i, s in enumerate(seeds):
        ax.plot([0, 1], [b[i], a[i]], color="0.75", lw=0.6, zorder=1)
    ax.scatter(np.zeros(n), b, s=14, color="#4477aa", zorder=2,
               label="learning off")
    ax.scatter(np.ones(n), a, s=14, color="#cc6677", zorder=2,
               label="learning on")
    bm, blo, bhi, _ = boot_ci(b)
    am, alo, ahi, _ = boot_ci(a)
    ax.errorbar([0, 1], [bm, am],
                yerr=[[bm - blo, am - alo], [bhi - bm, ahi - am]],
                fmt="o", color="black", capsize=4, zorder=3)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["off", "on"])
    ax.set_ylabel("mean true energy over rounds 1500-2999")
    ax.set_title("E1: static constraints, 30 seeds")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "E1_static_learning.png"), dpi=200)
    plt.close(fig)
    return {"n": n, "on": float(a.mean()), "off": float(b.mean()),
            "diff": mean, "lo": lo, "hi": hi, "p": float(p),
            "on_ci": boot_ci(a)[1:3], "off_ci": boot_ci(b)[1:3]}


# ---------------------------------------------------------------------------
# E2.
# ---------------------------------------------------------------------------

def do_e2():
    rows = read_csv("E2")
    if not rows:
        return None
    ps = sorted(set(r["flip_frac"] for r in rows))
    groups = ["continue", "freeze", "reset"]
    metrics = [
        ("E_mean", "new-constraint energy", 1.0),
        ("recovery_plateau", "rounds to own plateau", 1.0),
        ("basin", "basin size of best state", 1.0),
        ("E_old_delta", "old-constraint change", 1.0),
    ]
    colors = {"continue": "#4477aa", "freeze": "#228833",
              "reset": "#cc6677"}
    fig, axes = plt.subplots(2, 2, figsize=(9.2, 7.0))
    table = {}
    for ax, (field, label, scale) in zip(axes.ravel(), metrics):
        for g in groups:
            means, los, his = [], [], []
            for p in ps:
                vals = [r[field] for r in rows
                        if r["group"] == g and abs(r["flip_frac"] - p) < 1e-12
                        and np.isfinite(r[field])
                        and (field != "recovery_plateau" or r[field] >= 0)]
                m, lo, hi, n = boot_ci(vals)
                means.append(m); los.append(lo); his.append(hi)
                table[(field, g, p)] = (m, lo, hi, n)
            ax.errorbar(ps, means, yerr=[np.array(means) - np.array(los),
                                         np.array(his) - np.array(means)],
                        marker="o", capsize=3, color=colors[g], label=g)
        ax.set_xlabel("flipped fraction p")
        ax.set_ylabel(label)
        ax.set_title(label)
        ax.set_xscale("log")
        ax.set_xticks(ps)
        ax.set_xticklabels([str(p) for p in ps])
        ax.legend(frameon=False, fontsize=8)
    fig.suptitle("E2: one constraint flip, 30 seeds")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "E2_flip_groups.png"), dpi=200)
    plt.close(fig)
    return {"ps": ps, "groups": groups, "table": table}


# ---------------------------------------------------------------------------
# Phase diagrams.
# ---------------------------------------------------------------------------

def _grid(rows, xkey, ykey, value, xvals, yvals, base_rows, base_key):
    base = {(r[base_key], r["seed"]): r[value] for r in base_rows}
    grid = np.full((len(yvals), len(xvals)), np.nan)
    lo = np.full_like(grid, np.nan)
    hi = np.full_like(grid, np.nan)
    ns = np.zeros_like(grid, dtype=int)
    for iy, y in enumerate(yvals):
        for ix, x in enumerate(xvals):
            diffs = []
            for r in rows:
                if abs(r[xkey] - x) < 1e-12 and abs(r[ykey] - y) < 1e-12:
                    k = (r[base_key], r["seed"])
                    if k in base and np.isfinite(r[value]) and np.isfinite(base[k]):
                        diffs.append(r[value] - base[k])
            m, l, h, n = boot_ci(diffs)
            grid[iy, ix] = m
            lo[iy, ix] = l
            hi[iy, ix] = h
            ns[iy, ix] = n
    return grid, lo, hi, ns


def _heat(ax, grid, lo, hi, xvals, yvals, xlabel, ylabel, title,
          symmetric=True):
    finite = grid[np.isfinite(grid)]
    if finite.size == 0:
        ax.set_title(title + " (no data)")
        return None
    vmax = np.nanmax(np.abs(finite))
    if not np.isfinite(vmax) or vmax == 0:
        vmax = 1.0
    norm = TwoSlopeNorm(vcenter=0.0, vmin=-vmax, vmax=vmax) if symmetric else None
    im = ax.imshow(grid, origin="lower", aspect="auto", cmap="RdBu_r",
                   norm=norm, extent=[-0.5, len(xvals) - 0.5,
                                      -0.5, len(yvals) - 0.5])
    ax.set_xticks(range(len(xvals)))
    ax.set_xticklabels(["%g" % v for v in xvals], rotation=30, ha="right")
    ax.set_yticks(range(len(yvals)))
    ax.set_yticklabels(["%g" % v for v in yvals])
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    for iy in range(len(yvals)):
        for ix in range(len(xvals)):
            if not np.isfinite(grid[iy, ix]):
                continue
            mark = "*" if (np.isfinite(lo[iy, ix]) and np.isfinite(hi[iy, ix])
                           and (lo[iy, ix] > 0 or hi[iy, ix] < 0)) else ""
            ax.text(ix, iy, "%.1f%s" % (grid[iy, ix], mark),
                    ha="center", va="center", fontsize=7,
                    color="black")
    return im


def do_e3():
    learn = read_csv("E3") + read_csv("E3_low")
    if not learn:
        return None
    base = [r for r in learn if r["group"] == "baseline"]
    lrn = [r for r in learn if r["group"] == "learn"]
    rs = sorted(set(r["drift_r"] for r in lrn))
    alphas = sorted(set(r["alpha"] for r in lrn))
    grid, lo, hi, ns = _grid(lrn, "drift_r", "alpha", "E_mean", rs, alphas,
                             base, "drift_r")
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    im = _heat(ax, grid, lo, hi, rs, alphas, "drift rate r",
               "learning rate alpha",
               "E3: learning minus no learning (low-r extension)")
    if im is not None:
        fig.colorbar(im, ax=ax, label="energy difference (negative = learning helps)")
    cut = next((i for i, r in enumerate(rs) if abs(r - 1e-4) < 1e-12), None)
    if cut is not None:
        ax.axvline(cut - 0.5, color="black", ls="--", lw=0.9)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "E3_phase_r_alpha.png"), dpi=200)
    plt.close(fig)

    # Critical drift rate per alpha: smallest r with a CI entirely above 0.
    critical = {}
    for iy, a in enumerate(alphas):
        found = None
        for ix, r in enumerate(rs):
            if np.isfinite(lo[iy, ix]) and lo[iy, ix] > 0:
                found = r
                break
        critical[a] = found

    # Same rule on the preregistered grid only.
    pre = read_csv("E3")
    critical_pre = {}
    if pre:
        pbase = [r for r in pre if r["group"] == "baseline"]
        plrn = [r for r in pre if r["group"] == "learn"]
        prs = sorted(set(r["drift_r"] for r in plrn))
        palphas = sorted(set(r["alpha"] for r in plrn))
        pg, plo, phi, pns = _grid(plrn, "drift_r", "alpha", "E_mean", prs,
                                  palphas, pbase, "drift_r")
        for iy, a in enumerate(palphas):
            found = None
            for ix, r in enumerate(prs):
                if np.isfinite(plo[iy, ix]) and plo[iy, ix] > 0:
                    found = r
                    break
            critical_pre[a] = found

    # Line plot of the same differences.
    fig, ax = plt.subplots(figsize=(7.0, 4.2))
    for iy, a in enumerate(alphas):
        ax.plot(rs, grid[iy, :], marker="o", label="alpha=%g" % a)
    ax.axhline(0, color="black", lw=0.8)
    if cut is not None:
        ax.axvline(rs[cut], color="black", ls="--", lw=0.8)
    ax.set_xscale("log")
    ax.set_xlabel("drift rate r")
    ax.set_ylabel("learn minus no-learning energy")
    ax.set_title("E3: sign change across drift rates")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "E3_lines.png"), dpi=200)
    plt.close(fig)
    return {"rs": rs, "alphas": alphas, "grid": grid, "lo": lo, "hi": hi,
            "ns": ns, "critical": critical, "critical_pre": critical_pre}


def do_e4():
    rows = read_csv("E4") + read_csv("E4_low")
    if not rows:
        return None
    base = [r for r in rows if r["group"] == "baseline"]
    lrn = [r for r in rows if r["group"] == "learn"]
    rs = sorted(set(r["drift_r"] for r in lrn))
    lams = sorted(set(r["lam"] for r in lrn))

    # Difference against the no-learning baseline.
    grid, lo, hi, ns = _grid(lrn, "drift_r", "lam", "E_mean", rs, lams,
                             base, "drift_r")

    # Difference against lambda = 0, paired by seed.
    ref = {}
    for r in lrn:
        if abs(r["lam"]) < 1e-15:
            ref[(r["drift_r"], r["seed"])] = r["E_mean"]
    grid0 = np.full_like(grid, np.nan)
    lo0 = np.full_like(grid, np.nan)
    hi0 = np.full_like(grid, np.nan)
    for iy, lam in enumerate(lams):
        for ix, rr in enumerate(rs):
            diffs = [r["E_mean"] - ref[(rr, r["seed"])] for r in lrn
                     if abs(r["drift_r"] - rr) < 1e-12
                     and abs(r["lam"] - lam) < 1e-12
                     and (rr, r["seed"]) in ref]
            m, l, h, n = boot_ci(diffs)
            grid0[iy, ix] = m; lo0[iy, ix] = l; hi0[iy, ix] = h

    fig, axes = plt.subplots(1, 2, figsize=(14.0, 4.8))
    im0 = _heat(axes[0], grid0, lo0, hi0, rs, lams, "drift rate r",
                "decay lambda",
                "E4: decay minus no decay (low-r extension)")
    if im0 is not None:
        fig.colorbar(im0, ax=axes[0], label="energy difference (negative = decay helps)")
    im1 = _heat(axes[1], grid, lo, hi, rs, lams, "drift rate r",
                "decay lambda",
                "E4: learning minus no learning (low-r extension)")
    if im1 is not None:
        fig.colorbar(im1, ax=axes[1], label="energy difference")
    cut = next((i for i, r in enumerate(rs) if abs(r - 1e-4) < 1e-12), None)
    if cut is not None:
        for ax in axes:
            ax.axvline(cut - 0.5, color="black", ls="--", lw=0.9)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "E4_phase_r_lambda.png"), dpi=200)
    plt.close(fig)

    # Optimal lambda per r.
    E = {(r["drift_r"], r["lam"], r["seed"]): r["E_mean"] for r in lrn}
    opt = []
    for ix, rr in enumerate(rs):
        vals = [grid[iy, ix] for iy in range(len(lams))]
        vals = np.array(vals)
        if not np.all(np.isfinite(vals)):
            opt.append((rr, float("nan"), float("nan"), float("nan")))
            continue
        iy = int(np.argmin(vals))
        # Bootstrap the argmin over seeds.
        choices = []
        for b in range(2000):
            idx = np.random.default_rng(1000 + b).integers(0, 30, 30)
            means = []
            for lam in lams:
                d = [E[(rr, lam, int(s))] for s in idx
                     if (rr, lam, int(s)) in E]
                means.append(np.mean(d) if d else np.inf)
            choices.append(lams[int(np.argmin(means))])
        choices = np.array(choices)
        opt.append((rr, lams[iy], float(np.percentile(choices, 2.5)),
                    float(np.percentile(choices, 97.5))))
    fig, ax = plt.subplots(figsize=(5.6, 4.0))
    ax.errorbar([o[0] for o in opt], [o[1] for o in opt],
                yerr=[[o[1] - o[2] for o in opt], [o[3] - o[1] for o in opt]],
                marker="o", capsize=3)
    ax.set_xscale("log")
    ax.set_xlabel("drift rate r")
    ax.set_ylabel("optimal lambda")
    ax.set_title("E4: optimal decay versus drift")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "E4_optimal_lambda.png"), dpi=200)
    plt.close(fig)

    rho = spearman([o[0] for o in opt], [o[1] for o in opt])
    return {"rs": rs, "lams": lams, "grid": grid, "lo": lo, "hi": hi,
            "grid0": grid0, "lo0": lo0, "hi0": hi0, "opt": opt, "rho": rho}


def do_e5():
    rows = read_csv("E5") + read_csv("E5_low")
    if not rows:
        return None
    base = [r for r in rows if r["group"] == "baseline"]
    lrn = [r for r in rows if r["group"] == "learn"]
    rs = sorted(set(r["drift_r"] for r in lrn))
    temps = sorted(set(r["temperature"] for r in lrn))

    # Difference against no learning.
    grid, lo, hi, ns = _grid(lrn, "drift_r", "temperature", "E_mean",
                             rs, temps, base, "drift_r")

    # Difference against T = 0, paired by seed.
    ref = {}
    for r in lrn:
        if abs(r["temperature"]) < 1e-15:
            ref[(r["drift_r"], r["seed"])] = r["E_mean"]
    grid0 = np.full_like(grid, np.nan)
    lo0 = np.full_like(grid, np.nan)
    hi0 = np.full_like(grid, np.nan)
    for iy, t in enumerate(temps):
        for ix, rr in enumerate(rs):
            diffs = [r["E_mean"] - ref[(rr, r["seed"])] for r in lrn
                     if abs(r["drift_r"] - rr) < 1e-12
                     and abs(r["temperature"] - t) < 1e-12
                     and (rr, r["seed"]) in ref]
            m, l, h, n = boot_ci(diffs)
            grid0[iy, ix] = m; lo0[iy, ix] = l; hi0[iy, ix] = h

    fig, axes = plt.subplots(1, 2, figsize=(14.0, 4.8))
    im0 = _heat(axes[0], grid0, lo0, hi0, rs, temps, "drift rate r",
                "temperature T",
                "E5: noise minus T=0 (low-r extension)")
    if im0 is not None:
        fig.colorbar(im0, ax=axes[0], label="energy difference (negative = noise helps)")
    im1 = _heat(axes[1], grid, lo, hi, rs, temps, "drift rate r",
                "temperature T",
                "E5: learning minus no learning (low-r extension)")
    if im1 is not None:
        fig.colorbar(im1, ax=axes[1], label="energy difference")
    cut = next((i for i, r in enumerate(rs) if abs(r - 1e-4) < 1e-12), None)
    if cut is not None:
        for ax in axes:
            ax.axvline(cut - 0.5, color="black", ls="--", lw=0.9)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "E5_phase_r_T.png"), dpi=200)
    plt.close(fig)

    opt = []
    for ix, rr in enumerate(rs):
        vals = np.array([grid0[iy, ix] for iy in range(len(temps))])
        if not np.all(np.isfinite(vals)):
            opt.append((rr, float("nan")))
            continue
        opt.append((rr, temps[int(np.argmin(vals))]))
    fig, ax = plt.subplots(figsize=(5.6, 4.0))
    ax.plot([o[0] for o in opt], [o[1] for o in opt], marker="o")
    ax.set_xscale("log")
    ax.set_xlabel("drift rate r")
    ax.set_ylabel("optimal T")
    ax.set_title("E5: optimal noise versus drift")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "E5_optimal_T.png"), dpi=200)
    plt.close(fig)

    # Static control line at r = 0.
    static = [r for r in rows if r["drift_r"] == 0.0 and r["group"] == "learn"]
    static_base = [r for r in rows if r["drift_r"] == 0.0 and r["group"] == "baseline"]
    st = {}
    for t in temps:
        vals = [r["E_mean"] for r in static if abs(r["temperature"] - t) < 1e-15]
        st[t] = boot_ci(vals)
    # Paired T=5 minus T=0 at r=0.
    e0 = {r["seed"]: r["E_mean"] for r in static
          if abs(r["temperature"]) < 1e-15}
    e5 = {r["seed"]: r["E_mean"] for r in static
          if abs(r["temperature"] - 5.0) < 1e-15}
    sd = np.array([e5[s] - e0[s] for s in sorted(set(e0) & set(e5))])
    sdm, sdlo, sdhi, sdn = boot_ci(sd)
    rng = np.random.default_rng(12345)
    signs = rng.integers(0, 2, size=(10000, sdn)) * 2 - 1
    sdp = (1 + np.sum((signs * sd).mean(axis=1) <= sdm)) / 10001
    fig, ax = plt.subplots(figsize=(5.2, 4.0))
    ax.errorbar(temps, [st[t][0] for t in temps],
                yerr=[[st[t][0] - st[t][1] for t in temps],
                      [st[t][2] - st[t][0] for t in temps]],
                marker="o", capsize=3)
    base_mean = boot_ci([r["E_mean"] for r in static_base])[0]
    ax.axhline(base_mean, color="black", ls="--", lw=0.9,
               label="no learning")
    ax.set_xlabel("temperature T")
    ax.set_ylabel("mean true energy")
    ax.set_title("E5 static control: r = 0")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "E5_static_control.png"), dpi=200)
    plt.close(fig)

    return {"rs": rs, "temps": temps, "grid": grid, "lo": lo, "hi": hi,
            "grid0": grid0, "lo0": lo0, "hi0": hi0, "opt": opt, "static": st,
            "static_diff": (sdm, sdlo, sdhi, float(sdp), int(sdn))}


# ---------------------------------------------------------------------------
# Robustness.
# ---------------------------------------------------------------------------

def do_robust():
    rows = read_csv("R_E3") + read_csv("R_E4") + read_csv("R_E5")
    if not rows:
        return None
    main = read_csv("E3") + read_csv("E4") + read_csv("E5")
    out = {}
    for exp, xkey, xvals in [
            ("R_E3", "drift_r", [1e-4, 1e-3, 1e-2]),
            ("R_E4", "lam", [0.0, 1e-3, 1e-2]),
            ("R_E5", "temperature", [0.0, 10.0, 40.0])]:
        sub = [r for r in rows if r["experiment"] == exp]
        base = [r for r in sub if r["group"] == "baseline"]
        lrn = [r for r in sub if r["group"] == "learn"]
        vals = []
        for x in xvals:
            diffs = []
            for r in lrn:
                if abs(r[xkey] - x) < 1e-12:
                    if exp == "R_E3":
                        b = [q for q in base if abs(q[xkey] - x) < 1e-12
                             and q["seed"] == r["seed"]]
                    else:
                        b = [q for q in base if q["seed"] == r["seed"]]
                    if b:
                        diffs.append(r["E_mean"] - b[0]["E_mean"])
            vals.append(boot_ci(diffs))
        # N=100 reference.
        ref = []
        for x in xvals:
            if exp == "R_E3":
                sr = [r for r in main if r["experiment"] == "E3"
                      and r["group"] == "learn" and abs(r["drift_r"] - x) < 1e-12
                      and abs(r["alpha"] - 1e-3) < 1e-12]
                sb = [r for r in main if r["experiment"] == "E3"
                      and r["group"] == "baseline" and abs(r["drift_r"] - x) < 1e-12]
            elif exp == "R_E4":
                sr = [r for r in main if r["experiment"] == "E4"
                      and r["group"] == "learn" and abs(r["drift_r"] - 1e-3) < 1e-12
                      and abs(r["lam"] - x) < 1e-12]
                sb = [r for r in main if r["experiment"] == "E4"
                      and r["group"] == "baseline" and abs(r["drift_r"] - 1e-3) < 1e-12]
            else:
                sr = [r for r in main if r["experiment"] == "E5"
                      and r["group"] == "learn" and abs(r["drift_r"] - 1e-3) < 1e-12
                      and abs(r["temperature"] - x) < 1e-12]
                sb = [r for r in main if r["experiment"] == "E5"
                      and r["group"] == "baseline" and abs(r["drift_r"] - 1e-3) < 1e-12]
            diffs = []
            for r in sr:
                b = [q for q in sb if q["seed"] == r["seed"]]
                if b:
                    diffs.append(r["E_mean"] - b[0]["E_mean"])
            ref.append(boot_ci(diffs))
        out[exp] = {"x": xvals, "n200": vals, "n100": ref}

    fig, axes = plt.subplots(1, 3, figsize=(12.0, 3.8))
    for ax, (exp, d) in zip(axes, out.items()):
        idx = np.arange(len(d["x"]))
        ax.bar(idx - 0.18, [v[0] for v in d["n100"]], 0.36,
               yerr=[[v[0] - v[1] for v in d["n100"]],
                     [v[2] - v[0] for v in d["n100"]]],
               capsize=2, label="N=100", color="#4477aa")
        ax.bar(idx + 0.18, [v[0] for v in d["n200"]], 0.36,
               yerr=[[v[0] - v[1] for v in d["n200"]],
                     [v[2] - v[0] for v in d["n200"]]],
               capsize=2, label="N=200", color="#cc6677")
        ax.axhline(0, color="black", lw=0.7)
        ax.set_xticks(idx)
        ax.set_xticklabels(["%g" % x for x in d["x"]])
        ax.set_title(exp)
        ax.set_ylabel("learning minus no learning")
        ax.legend(frameon=False, fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "robustness_N200.png"), dpi=200)
    plt.close(fig)
    return out


# ---------------------------------------------------------------------------
# NUMBERS.md.
# ---------------------------------------------------------------------------

def write_numbers(e1, e2, e3, e4, e5, rob):
    lines = ["# NUMBERS", "",
             "All intervals are 95% percentile bootstrap intervals over seeds.",
             "Negative energy differences mean the learning condition has lower",
             "true energy (better).", "",
             "Low-drift points with r < 1e-4 (E3_low, E4_low, E5_low) are an",
             "exploratory extension added after the preregistered run, because",
             "the preregistered grid placed the sign change at its lower boundary.",
             "The preregistered grid alone is still reported in the E3 critical",
             "table; see docs/DEVIATIONS.md section 10.", ""]

    if e1:
        lines += ["## E1: static constraints", "",
                  "| condition | mean energy | 95% CI | n |", "|---|---|---|---|",
                  "| learning on | %.2f | [%.2f, %.2f] | %d |"
                  % (e1["on"], e1["on_ci"][0], e1["on_ci"][1], e1["n"]),
                  "| learning off | %.2f | [%.2f, %.2f] | %d |"
                  % (e1["off"], e1["off_ci"][0], e1["off_ci"][1], e1["n"]),
                  "",
                  "Paired difference: %.2f, 95%% CI [%.2f, %.2f], one-sided p = %.5f, n = %d."
                  % (e1["diff"], e1["lo"], e1["hi"], e1["p"], e1["n"]), ""]

    if e2:
        lines += ["## E2: one constraint flip", "",
                  "| p | group | new energy | 95% CI | recovery (uncensored) | basin | old change | n |",
                  "|---|---|---|---|---|---|---|---|"]
        for p in e2["ps"]:
            for g in e2["groups"]:
                m, lo, hi, n = e2["table"][("E_mean", g, p)]
                rm, rlo, rhi, rn = e2["table"][("recovery_plateau", g, p)]
                bm, blo, bhi, bn = e2["table"][("basin", g, p)]
                om, olo, ohi, on = e2["table"][("E_old_delta", g, p)]
                lines.append("| %g | %s | %.2f | [%.2f, %.2f] | %.1f (n=%d) | %.3f | %.2f | %d |"
                             % (p, g, m, lo, hi, rm, rn, bm, om, n))
        lines.append("")

    if e3:
        lines += ["## E3: drift x plasticity", "",
                  "Critical drift r_c(alpha): smallest r whose 95% CI of",
                  "learning-minus-no-learning is entirely above 0.", "",
                  "| alpha | r_c (extended grid) | r_c (preregistered grid only) |",
                  "|---|---|---|"]
        for a in e3["alphas"]:
            c = e3["critical"][a]
            cp = e3["critical_pre"].get(a)
            lines.append("| %g | %s | %s |"
                         % (a, "none in grid" if c is None else "%g" % c,
                            "none in grid" if cp is None else "%g" % cp))
        lines += ["", "Cell means (learning minus no learning):", "",
                  "| alpha \\ r | " + " | ".join("%g" % r for r in e3["rs"]) + " |",
                  "|---|" + "---|" * len(e3["rs"])]
        for iy, a in enumerate(e3["alphas"]):
            cells = []
            for ix, r in enumerate(e3["rs"]):
                cells.append("%.1f [%.1f, %.1f]"
                             % (e3["grid"][iy, ix], e3["lo"][iy, ix],
                                e3["hi"][iy, ix]))
            lines.append("| %g | " % a + " | ".join(cells) + " |")
        lines.append("")

    if e4:
        lines += ["## E4: drift x forgetting", "",
                  "Optimal lambda per r (argmin of the learning energy):", "",
                  "| r | lambda* | bootstrap 95% interval |", "|---|---|---|"]
        for o in e4["opt"]:
            lines.append("| %g | %g | [%g, %g] |" % o)
        lines += ["", "Spearman rank correlation between r and lambda*: %.3f." % e4["rho"], ""]
        lines += ["Cell means (learning minus no learning), n = 30 per cell:", "",
                  "| lambda \\ r | " + " | ".join("%g" % r for r in e4["rs"]) + " |",
                  "|---|" + "---|" * len(e4["rs"])]
        for iy, lam in enumerate(e4["lams"]):
            cells = []
            for ix in range(len(e4["rs"])):
                cells.append("%.1f [%.1f, %.1f]"
                             % (e4["grid"][iy, ix], e4["lo"][iy, ix],
                                e4["hi"][iy, ix]))
            lines.append("| %g | " % lam + " | ".join(cells) + " |")
        lines.append("")

    if e5:
        lines += ["## E5: drift x noise", "",
                  "Optimal T per r (argmin of E(T) - E(T=0)):", "",
                  "| r | T* |", "|---|---|"]
        for o in e5["opt"]:
            lines.append("| %g | %g |" % o)
        lines += ["", "Static control (r = 0):", "",
                  "| T | mean energy | 95% CI |", "|---|---|---|"]
        for t in e5["temps"]:
            m, lo, hi, n = e5["static"][t]
            lines.append("| %g | %.2f | [%.2f, %.2f] |" % (t, m, lo, hi))
        m, lo, hi, p, n = e5["static_diff"]
        lines += ["", "Static paired T=5 minus T=0: %.2f, 95%% CI [%.2f, %.2f], "
                  "one-sided p = %.4f, n = %d." % (m, lo, hi, p, n)]
        lines += ["", "Cell means (noise minus T=0), n = 30 per cell:", "",
                  "| T \\ r | " + " | ".join("%g" % r for r in e5["rs"]) + " |",
                  "|---|" + "---|" * len(e5["rs"])]
        for iy, t in enumerate(e5["temps"]):
            cells = []
            for ix in range(len(e5["rs"])):
                cells.append("%.1f [%.1f, %.1f]"
                             % (e5["grid0"][iy, ix], e5["lo0"][iy, ix],
                                e5["hi0"][iy, ix]))
            lines.append("| %g | " % t + " | ".join(cells) + " |")
        lines.append("")

    if rob:
        lines += ["## Robustness at N = 200", "",
                  "| experiment | point | N=100 difference | N=200 difference |",
                  "|---|---|---|---|"]
        for exp, d in rob.items():
            for i, x in enumerate(d["x"]):
                lines.append("| %s | %g | %.1f [%.1f, %.1f] | %.1f [%.1f, %.1f] |"
                             % (exp, x, d["n100"][i][0], d["n100"][i][1],
                                d["n100"][i][2], d["n200"][i][0],
                                d["n200"][i][1], d["n200"][i][2]))
        lines.append("")

    with open(os.path.join(DOCS, "NUMBERS.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    os.makedirs(FIGURES, exist_ok=True)
    e1 = do_e1()
    e2 = do_e2()
    e3 = do_e3()
    e4 = do_e4()
    e5 = do_e5()
    rob = do_robust()
    write_numbers(e1, e2, e3, e4, e5, rob)
    summary = {"E1": bool(e1), "E2": bool(e2), "E3": bool(e3),
               "E4": bool(e4), "E5": bool(e5), "robust": bool(rob)}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

