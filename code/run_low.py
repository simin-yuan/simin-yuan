"""Run the exploratory low-drift extension (r below the preregistered grid)."""

import os
import sys

import psutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
import experiments as ex


def main():
    try:
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass
    core.configure_threads(0.5)
    for stage in ["e3_low", "e4_low", "e5_low"]:
        ex.execute(stage, log=print)


if __name__ == "__main__":
    main()
