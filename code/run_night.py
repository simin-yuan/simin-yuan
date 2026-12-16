"""Nightly driver: run the experiment queue in the 23:00-08:00 window.

The script is safe to start at any time: outside the window it exits unless
--force is given.  Every completed run is written to its CSV immediately, so
an interruption never loses finished runs.
"""

import argparse
import ctypes
import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta

import psutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = os.path.join(ROOT, "code")
RESULTS = os.path.join(ROOT, "results")
LOGS = os.path.join(ROOT, "logs")
sys.path.insert(0, CODE)

import core
import experiments as ex

TASK_NAME = "selfopt-drift-night"
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def prevent_sleep(enable):
    flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if enable else 0)
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:
        pass


def set_low_priority():
    try:
        p = psutil.Process()
        p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        for child in p.children(recursive=True):
            try:
                child.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
            except Exception:
                pass
    except Exception:
        pass


def now():
    return datetime.now()


def in_window(dt):
    return dt.hour >= 23 or dt.hour < 8


def deadline_for(dt):
    if dt.hour >= 23:
        end = (dt + timedelta(days=1)).replace(hour=8, minute=0, second=0,
                                               microsecond=0)
    elif dt.hour < 8:
        end = dt.replace(hour=8, minute=0, second=0, microsecond=0)
    else:
        end = dt.replace(hour=8, minute=0, second=0, microsecond=0)
    return end


def count_done(stage):
    _label, builder = ex.STAGE_SPECS[stage]
    specs = builder()
    experiments = []
    for d in specs:
        if d["experiment"] not in experiments:
            experiments.append(d["experiment"])
    done = set()
    for exp in experiments:
        done |= ex.load_done(ex.csv_path(exp))
    return sum(1 for d in specs if d["run_id"] in done), len(specs)


def all_done():
    return all(count_done(s)[0] == count_done(s)[1]
               for s in ["e1", "e2", "e3", "e4", "e5", "robust"])


def update_status(stage, done, total, note=""):
    text = (
        "# STATUS\n\n"
        "- updated: %s\n"
        "- stage: %s\n"
        "- completed: %d / %d runs\n"
        "- next: %s\n"
        "- note: %s\n"
    ) % (now().isoformat(timespec="seconds"), stage, done, total,
         "run the remaining queue" if done < total else "write figures and numbers",
         note)
    with open(os.path.join(ROOT, "STATUS.md"), "w", encoding="utf-8") as f:
        f.write(text)


def git_commit_push(message):
    try:
        subprocess.run(["git", "add", "-A"], cwd=ROOT, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        r = subprocess.run(["git", "commit", "-m", message], cwd=ROOT,
                           check=False, capture_output=True, text=True)
        if r.returncode != 0:
            return
        subprocess.run(["git", "push", "origin", "main"], cwd=ROOT,
                       check=False, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    except Exception:
        pass


def remove_task():
    try:
        subprocess.run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"],
                       check=False, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    except Exception:
        pass


def choose_stage():
    d, t = count_done("e1")
    if d < t:
        return "e1"
    status_path = os.path.join(RESULTS, "E1_STATUS.json")
    if not os.path.exists(status_path):
        return "e1_check"
    with open(status_path, "r", encoding="utf-8") as f:
        status = json.load(f)
    if not status.get("pass"):
        return "e1_fail"
    if not os.path.exists(os.path.join(RESULTS, "PREREG_READY")):
        return "wait_prereg"
    for stage in ["e2", "e3", "e4", "e5", "robust"]:
        d, t = count_done(stage)
        if d < t:
            return stage
    return "done"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--stage", default=None)
    args = ap.parse_args()

    os.makedirs(LOGS, exist_ok=True)
    log_path = os.path.join(LOGS, now().strftime("%Y-%m-%d") + ".log")
    handlers = [logging.FileHandler(log_path, encoding="utf-8")]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=handlers)
    log = logging.getLogger("night")

    start = now()
    log.info("start %s", start.isoformat(timespec="seconds"))
    if not args.force and not in_window(start):
        log.info("outside 23:00-08:00; exit")
        return 0

    set_low_priority()
    prevent_sleep(True)
    nthreads = core.configure_threads(0.5)
    log.info("threads %d", nthreads)

    stage = args.stage or choose_stage()
    log.info("stage %s", stage)
    if stage in ("e1_fail", "wait_prereg", "done"):
        if stage == "e1_fail":
            log.info("E1 did not pass; stop")
        elif stage == "wait_prereg":
            log.info("waiting for PREREG_READY")
        else:
            log.info("all runs complete")
        update_status(stage, 0, 0, stage)
        prevent_sleep(False)
        return 0

    if stage == "e1_check":
        status = ex.check_e1()
        log.info("E1 status %s", json.dumps(status))
        prevent_sleep(False)
        return 0

    deadline = deadline_for(start).timestamp()
    if not in_window(start):
        # Forced daytime run: stop after two hours instead of 08:00.
        deadline = (start + timedelta(hours=2)).timestamp()

    if stage == "e1":
        ok = ex.execute("e1", deadline=deadline, log=log.info)
        done, total = count_done("e1")
        update_status("e1", done, total)
    else:
        ok = True
        for s in ["e2", "e3", "e4", "e5", "robust"]:
            d, t = count_done(s)
            if d >= t:
                continue
            log.info("stage %s: %d/%d done", s, d, t)
            ok = ex.execute(s, deadline=deadline, log=log.info)
            done, total = count_done(s)
            update_status(s, done, total)
            if not ok:
                break
            if time.time() > deadline:
                break

    if all_done():
        with open(os.path.join(RESULTS, "ALL_RUNS_DONE.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"finished_utc": datetime.utcnow().isoformat() + "Z"},
                      f, indent=2)
        remove_task()
        log.info("all runs complete; scheduled task removed")

    git_commit_push("night run %s" % start.strftime("%Y-%m-%d"))
    prevent_sleep(False)
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
