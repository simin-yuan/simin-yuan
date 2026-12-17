# DEVIATIONS

This file lists every choice that differs from a literal reading of the study
design, and every parameter that was fixed by a pilot rather than by
the specification.  No value was changed after seeing the final 30-seed
results.

## 1. Execution

Runs are CPU only.

## 2. Reference code

The official code for both named papers was located:

- Froese et al. 2023: https://github.com/nata-web/SO-scaled-up (GPL-3.0)
- Weber et al. 2025: https://github.com/nata-web/SO_and_creativity (GPL-3.0)

The reference code applies learning at every node update.  The study design specifies
a simpler round-level rule: converge first, then `L += alpha s s^T` once per
round.  This repository implements the specified round-level rule from
scratch, uses the reference code only as a conceptual check, and is released
under GPL-3.0.  The reference authors are acknowledged in README.md.

## 3. E1 learning rate

E1 uses `alpha = 1e-3`, the geometric centre of the E3 grid
`{1e-4, 3e-4, 1e-3, 3e-3, 1e-2}`.  The grid itself was chosen after a short
pilot (N=100, 6 seeds, 3000 rounds) showed that learning is active in this
range; E1 uses the centre, not the pilot optimum.  E1 was run once, with 30
seeds, and its value was not changed afterwards.

## 4. Drift schedule

The study design says "every K rounds flip k elements".  A literal integer schedule
cannot represent all six target rates uniformly.  Drift is therefore driven
by a target fraction `r` of the `N(N-1)/2` symmetric pairs per round, with an
accumulator:

    acc += r * N(N-1)/2
    k = floor(acc); acc -= k
    flip k distinct pairs

This gives the requested average rate exactly and avoids fractional flips.
Pairs are sampled without replacement within a round.

## 5. E2 recovery definitions

Two recovery times are reported:

- `recovery_plateau`: first post-flip round whose 20-round mean is at most
  `plateau + max(0.05*|plateau|, 5)`, where `plateau` is the mean of the last
  100 post-flip rounds of the same run.
- `recovery_pre`: first post-flip round whose 20-round mean is at most
  `E_pre + max(0.05*|E_pre|, 5)`, where `E_pre` is the mean of the last 100
  pre-flip rounds.  A value of -1 means the run never reached that level.

`recovery_plateau` measures convergence to the run's own steady state;
`recovery_pre` measures recovery to the pre-flip energy and can be impossible
when the new constraints are unrelated to the old ones.  A value of -1 means
the run never reached the level.  In E2 summaries, -1 is treated as
right-censored: the reported mean is over uncensored runs, and the number of
uncensored runs is shown next to it.

Old-constraint retention is measured by 20 probes under `W_old + L_final`
with no further learning, and is reported as
`E_old_delta = E_old_probe - E_pre`.

## 6. E5 temperature scale

The local field `h_i` is a sum of about `N` terms of size 1, so its scale is
`sqrt(N)`, not 1.  The temperature grid is therefore in absolute local-field
units: `{0, 5, 10, 20, 40, 80}`.  A pilot at N=100, 3 seeds, showed that this
range spans deterministic behaviour to nearly random updates.

For a fair comparison across temperatures, every E5 round uses a fixed 20
sweeps.  At `T = 0` this is the deterministic update; after convergence the
extra sweeps change nothing.  E1-E4 use convergence with a cap of 50 sweeps.

## 7. Evaluation windows

- E1: rounds 1500-2999 of 3000.
- E2: post-flip rounds 2500-2999 (last 500 of 1500 post-flip rounds).
- E3, E4: rounds 3000-4999 of 5000.
- E5: rounds 2000-2999 of 3000.

The windows are fixed in `code/experiments.py` before E2 starts.

## 8. Robustness sample size

The N=200 check uses 10 seeds per representative point, not 30.  The design did
not specify a seed count for the robustness check; 10 keeps the check inside
the night window.  The N=100 results remain the confirmatory results.

## 9. E5 drift grid

E5 includes `r = 0` as the static control, so it has seven drift values
instead of six.  E3 and E4 use the six positive values.

## 10. Exploratory low-drift extension

After the preregistered E3/E4/E5 runs, the sign change in E3 was already
present at the smallest preregistered rate `r = 1e-4`: learning was harmful
for every `alpha` there.  The preregistered grid therefore located the
critical rate only as "at or below 1e-4", which is too coarse to answer the
main question.

An exploratory extension was added with `r in {1e-6, 3e-6, 1e-5, 3e-5}`,
30 seeds, the same `alpha`, `lambda`, `T`, round counts and evaluation
windows.  It is stored separately:

- `results/E3_low.csv`, `results/E4_low.csv`, `results/E5_low.csv`;
- stage names `e3_low`, `e4_low`, `e5_low` in `code/experiments.py`;
- runner `code/run_low.py`.

The extension is labelled as exploratory in the figures and in NUMBERS.md.
It does not replace the preregistered grid: the preregistered result (harmful
at `r >= 1e-4`) stands, and the extension only brackets the transition.  No
preregistered run was removed or changed.

## 11. Robustness CSV bookkeeping

The first robustness writer emitted one baseline row per grid point.  For
R_E4 and R_E5 all three points share the same baseline (same `r`, same seed),
so each baseline run appeared three times with the same `run_id`.  The
duplicate rows were byte-identical in every result field.  They were removed
so that one run has one row: R_E3 keeps 60 rows, R_E4 and R_E5 keep 40 rows
each (30 learning rows plus 10 shared baseline rows).  No value was changed.

## 12. No exclusions

No run is excluded, filtered, or re-run because of its result.  A run that
fails to produce a finite summary is reported as such and investigated; it is
not silently dropped.



## Rerun with independent random streams (17 December 2026)

Tom Froese pointed out that in `code/core.py` the seed multiplier in `_seed_state` equalled the increment in `_next`, so consecutive seeds drew from the same stream shifted by one. The start state is now hashed. All Python runs (E1-E5, *_low, robustness) were repeated; `results/`, `docs/NUMBERS.md` and `figures/` hold the new values, and the earlier ones remain in the git history. The main results are unchanged; some best-value picks in flat regions and some small effects moved. The C runs were not affected.
