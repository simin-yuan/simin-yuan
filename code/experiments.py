"""Experiment definitions, resume logic, CSV output, and E1 gate."""

import csv
import json
import math
import os
import sys
import time
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "results")
DOCS = os.path.join(ROOT, "docs")

# Fixed grids.  These values are frozen before E2 starts; any later change
# must appear in docs/DEVIATIONS.md.
ALPHA_GRID = [1e-4, 3e-4, 1e-3, 3e-3, 1e-2]
R_GRID = [1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2]
R_LOW = [1e-6, 3e-6, 1e-5, 3e-5]
E1_ALPHA = 1e-3
E2_P = [0.1, 0.25, 0.5, 1.0]
E4_LAM = [0.0, 1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2]
E5_T = [0.0, 5.0, 10.0, 20.0, 40.0, 80.0]

SEEDS = list(range(30))
N_MAIN = 100
N_ROBUST = 200
ROBUST_SEEDS = list(range(10))

FIELDS = [
    "experiment", "run_id", "N", "seed", "rounds", "mode", "group", "learn",
    "alpha", "lam", "temperature", "drift_r", "flip_frac", "event_round",
    "eval_start", "eval_end", "fixed_sweeps", "E_mean", "E_std", "E_final",
    "E_min", "E_max", "E_pre", "E_best", "basin", "E_old_probe",
    "E_old_delta", "post_plateau", "recovery_plateau", "recovery_pre",
    "sweeps_mean", "runtime_s", "created_utc",
]


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, (float, np.floating)):
        if math.isnan(float(v)):
            return ""
        return "%.10g" % float(v)
    return str(v)


def _run_id(d):
    return ("%s_N%d_s%d_%s_a%.3g_l%d_lam%.3g_T%.3g_r%.3g_p%.3g"
            % (d["experiment"], d["N"], d["seed"], d["group"], d["alpha"],
               d["learn"], d["lam"], d["temperature"], d["drift_r"],
               d["flip_frac"]))


def _spec(experiment, group, seed, N, rounds, mode, learn, alpha=0.0,
          lam=0.0, temperature=0.0, drift_r=0.0, flip_frac=0.0,
          event_round=-1, eval_start=0, eval_end=None, fixed_sweeps=0,
          learn_until=None, reset_flag=0, basin_samples=0, probe_samples=0):
    if eval_end is None:
        eval_end = rounds
    if learn_until is None:
        learn_until = rounds
    d = {
        "experiment": experiment, "group": group, "seed": seed, "N": N,
        "rounds": rounds, "mode": mode, "learn": learn, "alpha": alpha,
        "lam": lam, "temperature": temperature, "drift_r": drift_r,
        "flip_frac": flip_frac, "event_round": event_round,
        "eval_start": eval_start, "eval_end": eval_end,
        "fixed_sweeps": fixed_sweeps, "learn_until": learn_until,
        "reset_flag": reset_flag, "basin_samples": basin_samples,
        "probe_samples": probe_samples,
    }
    d["run_id"] = _run_id(d)
    return d


# ---------------------------------------------------------------------------
# Spec builders.
# ---------------------------------------------------------------------------

def specs_e1():
    out = []
    for seed in SEEDS:
        for learn, group in [(1, "learn_on"), (0, "learn_off")]:
            out.append(_spec("E1", group, seed, N_MAIN, 3000, 0, learn,
                             alpha=E1_ALPHA if learn else 0.0,
                             eval_start=1500, eval_end=3000))
    return out


def specs_e2():
    out = []
    for p in E2_P:
        for seed in SEEDS:
            for group, learn_until, reset_flag in [
                    ("continue", 3000, 0),
                    ("freeze", 1500, 0),
                    ("reset", 3000, 1)]:
                out.append(_spec(
                    "E2", group, seed, N_MAIN, 3000, 2, 1, alpha=E1_ALPHA,
                    drift_r=0.0, flip_frac=p, event_round=1500,
                    eval_start=2500, eval_end=3000, learn_until=learn_until,
                    reset_flag=reset_flag, basin_samples=100,
                    probe_samples=20))
    return out


def specs_e3():
    out = []
    for r in R_GRID:
        for seed in SEEDS:
            out.append(_spec("E3", "baseline", seed, N_MAIN, 5000, 1, 0,
                             alpha=0.0, drift_r=r, eval_start=3000,
                             eval_end=5000))
        for alpha in ALPHA_GRID:
            for seed in SEEDS:
                out.append(_spec("E3", "learn", seed, N_MAIN, 5000, 1, 1,
                                 alpha=alpha, drift_r=r, eval_start=3000,
                                 eval_end=5000))
    return out


def specs_e4():
    out = []
    for r in R_GRID:
        for seed in SEEDS:
            out.append(_spec("E4", "baseline", seed, N_MAIN, 5000, 1, 0,
                             alpha=0.0, drift_r=r, eval_start=3000,
                             eval_end=5000))
        for lam in E4_LAM:
            for seed in SEEDS:
                out.append(_spec("E4", "learn", seed, N_MAIN, 5000, 1, 1,
                                 alpha=E1_ALPHA, lam=lam, drift_r=r,
                                 eval_start=3000, eval_end=5000))
    return out


def specs_e5():
    out = []
    r_values = [0.0] + R_GRID
    for r in r_values:
        for seed in SEEDS:
            out.append(_spec("E5", "baseline", seed, N_MAIN, 3000, 1, 0,
                             alpha=0.0, temperature=0.0, drift_r=r,
                             eval_start=2000, eval_end=3000,
                             fixed_sweeps=20))
        for temp in E5_T:
            for seed in SEEDS:
                out.append(_spec("E5", "learn", seed, N_MAIN, 3000, 1, 1,
                                 alpha=E1_ALPHA, temperature=temp,
                                 drift_r=r, eval_start=2000, eval_end=3000,
                                 fixed_sweeps=20))
    return out


def specs_e3_low():
    out = []
    for r in R_LOW:
        for seed in SEEDS:
            out.append(_spec("E3_low", "baseline", seed, N_MAIN, 5000, 1, 0,
                             alpha=0.0, drift_r=r, eval_start=3000,
                             eval_end=5000))
        for alpha in ALPHA_GRID:
            for seed in SEEDS:
                out.append(_spec("E3_low", "learn", seed, N_MAIN, 5000, 1, 1,
                                 alpha=alpha, drift_r=r, eval_start=3000,
                                 eval_end=5000))
    return out


def specs_e4_low():
    out = []
    for r in R_LOW:
        for seed in SEEDS:
            out.append(_spec("E4_low", "baseline", seed, N_MAIN, 5000, 1, 0,
                             alpha=0.0, drift_r=r, eval_start=3000,
                             eval_end=5000))
        for lam in E4_LAM:
            for seed in SEEDS:
                out.append(_spec("E4_low", "learn", seed, N_MAIN, 5000, 1, 1,
                                 alpha=E1_ALPHA, lam=lam, drift_r=r,
                                 eval_start=3000, eval_end=5000))
    return out


def specs_e5_low():
    out = []
    for r in R_LOW:
        for seed in SEEDS:
            out.append(_spec("E5_low", "baseline", seed, N_MAIN, 3000, 1, 0,
                             alpha=0.0, temperature=0.0, drift_r=r,
                             eval_start=2000, eval_end=3000,
                             fixed_sweeps=20))
        for temp in E5_T:
            for seed in SEEDS:
                out.append(_spec("E5_low", "learn", seed, N_MAIN, 3000, 1, 1,
                                 alpha=E1_ALPHA, temperature=temp,
                                 drift_r=r, eval_start=2000, eval_end=3000,
                                 fixed_sweeps=20))
    return out


def specs_robust():
    out = []
    e3_points = [(1e-4, 1e-3), (1e-3, 1e-3), (1e-2, 1e-3)]
    for r, alpha in e3_points:
        for seed in ROBUST_SEEDS:
            out.append(_spec("R_E3", "baseline", seed, N_ROBUST, 5000, 1, 0,
                             alpha=0.0, drift_r=r, eval_start=3000,
                             eval_end=5000))
            out.append(_spec("R_E3", "learn", seed, N_ROBUST, 5000, 1, 1,
                             alpha=alpha, drift_r=r, eval_start=3000,
                             eval_end=5000))
    for seed in ROBUST_SEEDS:
        out.append(_spec("R_E4", "baseline", seed, N_ROBUST, 5000, 1, 0,
                         alpha=0.0, drift_r=1e-3, eval_start=3000,
                         eval_end=5000))
    for r, lam in [(1e-3, 0.0), (1e-3, 1e-3), (1e-3, 1e-2)]:
        for seed in ROBUST_SEEDS:
            out.append(_spec("R_E4", "learn", seed, N_ROBUST, 5000, 1, 1,
                             alpha=E1_ALPHA, lam=lam, drift_r=r,
                             eval_start=3000, eval_end=5000))
    for seed in ROBUST_SEEDS:
        out.append(_spec("R_E5", "baseline", seed, N_ROBUST, 3000, 1, 0,
                         alpha=0.0, temperature=0.0, drift_r=1e-3,
                         eval_start=2000, eval_end=3000, fixed_sweeps=20))
    for r, temp in [(1e-3, 0.0), (1e-3, 10.0), (1e-3, 40.0)]:
        for seed in ROBUST_SEEDS:
            out.append(_spec("R_E5", "learn", seed, N_ROBUST, 3000, 1, 1,
                             alpha=E1_ALPHA, temperature=temp, drift_r=r,
                             eval_start=2000, eval_end=3000, fixed_sweeps=20))
    return out


STAGE_SPECS = {
    "e1": ("E1", specs_e1),
    "e2": ("E2", specs_e2),
    "e3": ("E3", specs_e3),
    "e4": ("E4", specs_e4),
    "e5": ("E5", specs_e5),
    "e3_low": ("E3_low", specs_e3_low),
    "e4_low": ("E4_low", specs_e4_low),
    "e5_low": ("E5_low", specs_e5_low),
    "robust": ("R_E3", specs_robust),
}


# ---------------------------------------------------------------------------
# CSV.
# ---------------------------------------------------------------------------

def csv_path(experiment):
    return os.path.join(RESULTS, experiment + ".csv")


def load_done(path):
    if not os.path.exists(path):
        return set()
    done = set()
    with open(path, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("run_id"):
                done.add(row["run_id"])
    return done


def append_rows(path, rows):
    if not rows:
        return
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        for row in rows:
            w.writerow({k: _fmt(row.get(k)) for k in FIELDS})
        f.flush()
        os.fsync(f.fileno())


# ---------------------------------------------------------------------------
# Execution.
# ---------------------------------------------------------------------------

def _arrays(specs):
    return {
        "seeds": np.array([d["seed"] for d in specs], dtype=np.int64),
        "rounds": np.array([d["rounds"] for d in specs], dtype=np.int64),
        "alphas": np.array([d["alpha"] for d in specs], dtype=np.float64),
        "learns": np.array([d["learn"] for d in specs], dtype=np.int64),
        "lams": np.array([d["lam"] for d in specs], dtype=np.float64),
        "temps": np.array([d["temperature"] for d in specs], dtype=np.float64),
        "drift_rs": np.array([d["drift_r"] for d in specs], dtype=np.float64),
        "event_rounds": np.array([d["event_round"] for d in specs],
                                 dtype=np.int64),
        "flip_fracs": np.array([d["flip_frac"] for d in specs],
                               dtype=np.float64),
        "modes": np.array([d["mode"] for d in specs], dtype=np.int64),
        "learn_untils": np.array([d["learn_until"] for d in specs],
                                 dtype=np.int64),
        "reset_flags": np.array([d["reset_flag"] for d in specs],
                                dtype=np.int64),
        "eval_starts": np.array([d["eval_start"] for d in specs],
                                dtype=np.int64),
        "eval_ends": np.array([d["eval_end"] for d in specs],
                              dtype=np.int64),
    }


def _post_metrics(post, pre):
    post = np.asarray(post, dtype=np.float64)
    if post.size == 0:
        return float("nan"), -1, -1, float("nan")
    plateau = float(post[-min(100, post.size):].mean())
    tol = max(0.05 * abs(plateau), 5.0)
    rec = -1
    for t in range(max(0, post.size - 20)):
        if post[t:t + 20].mean() <= plateau + tol:
            rec = t
            break
    rec_pre = -1
    if not math.isnan(pre):
        tol_pre = max(0.05 * abs(pre), 5.0)
        for t in range(max(0, post.size - 20)):
            if post[t:t + 20].mean() <= pre + tol_pre:
                rec_pre = t
                break
    return plateau, rec, rec_pre, pre


def execute(stage, deadline=None, chunk=18, log=print):
    _label, builder = STAGE_SPECS[stage]
    specs = builder()
    experiments = []
    for d in specs:
        if d["experiment"] not in experiments:
            experiments.append(d["experiment"])
    done = set()
    for exp in experiments:
        done |= load_done(csv_path(exp))
    todo = [d for d in specs if d["run_id"] not in done]
    log("stage %s: %d specs, %d already done, %d to run"
        % (stage, len(specs), len(done), len(todo)))
    if not todo:
        return True

    # Keep runs grouped by experiment and scalar settings so a batch has a
    # single N, round count and set of secondary measurements.
    groups = {}
    for d in todo:
        key = (d["experiment"], d["rounds"], d["fixed_sweeps"],
               d["basin_samples"], d["probe_samples"])
        groups.setdefault(key, []).append(d)

    started = time.time()
    total = 0
    for key, items in groups.items():
        exp, rounds, fixed_sweeps, basin_samples, probe_samples = key
        path = csv_path(exp)
        for i in range(0, len(items), chunk):
            if deadline is not None and time.time() > deadline:
                log("deadline reached; stopping after %d runs" % total)
                return False
            part = items[i:i + chunk]
            a = _arrays(part)
            t0 = time.time()
            res = core.batch_run(
                part[0]["N"], a["seeds"], rounds, a["alphas"], a["learns"],
                a["lams"], a["temps"], a["drift_rs"], a["event_rounds"],
                a["flip_fracs"], a["modes"], fixed_sweeps, a["learn_untils"],
                a["reset_flags"], a["eval_starts"], a["eval_ends"],
                basin_samples, probe_samples)
            dt = time.time() - t0
            (E_mean, E_std, E_final, E_min, E_max, E_pre, E_best, basin,
             E_old_probe, E_post, post_len, sweeps_mean, _L, _W, _Wold,
             _best, _final) = res
            rows = []
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for q, d in enumerate(part):
                post = E_post[q, :post_len[q]] if post_len[q] > 0 else []
                plateau, rec, rec_pre, pre = _post_metrics(post, E_pre[q])
                row = dict(d)
                row.update({
                    "E_mean": float(E_mean[q]),
                    "E_std": float(E_std[q]),
                    "E_final": float(E_final[q]),
                    "E_min": float(E_min[q]),
                    "E_max": float(E_max[q]),
                    "E_pre": float(E_pre[q]),
                    "E_best": float(E_best[q]),
                    "basin": float(basin[q]) if basin_samples > 0 else float("nan"),
                    "E_old_probe": float(E_old_probe[q]) if probe_samples > 0 else float("nan"),
                    "E_old_delta": (float(E_old_probe[q]) - float(E_pre[q]))
                                   if probe_samples > 0 and not math.isnan(E_pre[q])
                                   else float("nan"),
                    "post_plateau": plateau,
                    "recovery_plateau": rec,
                    "recovery_pre": rec_pre,
                    "sweeps_mean": float(sweeps_mean[q]),
                    "runtime_s": dt / len(part),
                    "created_utc": now,
                })
                rows.append(row)
            append_rows(path, rows)
            total += len(part)
            log("  %s %d/%d  %.2fs/run" % (exp, total, len(todo),
                                           dt / len(part)))
    log("stage %s done: %d runs in %.1fs" % (stage, total, time.time() - started))
    return True


# ---------------------------------------------------------------------------
# E1 gate.
# ---------------------------------------------------------------------------

def _paired_stats(on, off, n_boot=10000, seed=12345):
    on = np.asarray(on, dtype=np.float64)
    off = np.asarray(off, dtype=np.float64)
    diff = on - off
    n = len(diff)
    mean = float(diff.mean())
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for b in range(n_boot):
        boots[b] = diff[rng.integers(0, n, n)].mean()
    lo, hi = np.percentile(boots, [2.5, 97.5])
    # One-sided sign-flip test for H1: mean(diff) < 0.
    signs = rng.integers(0, 2, size=(n_boot, n)) * 2 - 1
    perm = (signs * diff).mean(axis=1)
    p = (1 + np.sum(perm <= mean)) / (n_boot + 1)
    return {
        "n": n, "mean_diff": mean, "ci95": [float(lo), float(hi)],
        "p_one_sided": float(p),
        "mean_on": float(on.mean()), "mean_off": float(off.mean()),
    }


def check_e1():
    path = csv_path("E1")
    rows = {}
    with open(path, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows[(int(row["seed"]), row["group"])] = float(row["E_mean"])
    seeds = sorted(set(k[0] for k in rows))
    on = [rows[(s, "learn_on")] for s in seeds]
    off = [rows[(s, "learn_off")] for s in seeds]
    stats = _paired_stats(on, off)
    stats["pass"] = bool(stats["mean_diff"] < 0
                         and stats["p_one_sided"] < 0.05
                         and stats["ci95"][1] < 0)
    stats["created_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(os.path.join(RESULTS, "E1_STATUS.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)
    return stats


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "e1"
    core.configure_threads(0.5)
    if stage == "check_e1":
        print(json.dumps(check_e1(), indent=2))
    else:
        execute(stage)
