# Self-optimization when the constraints change

Simin Yuan, December 2026

Question (after Froese): the network has learned from one constraint set. The
constraints then change. Does continued learning help it adapt?

Model: N = 100 Hopfield network, constraints W = +/-1 (symmetric, zero diagonal),
learned matrix L. Energy is always measured on the current constraints only.
Lower is better.

## 1. Learning at every state update (per_step/)

The accumulation rule of the published self-optimization code (learned weights
grow by alpha*s*s' after each update), in an independent C implementation.
1500 resets, flip 25% of the constraints, 1500 more resets, 30 seeds.
Mean energy under the current constraints, last 100 resets, lambda = 0:

| alpha | before | keep learning | stop learning | erase, learn again | never learn |
|---|---|---|---|---|---|
| 6e-7 | -705 | -403 | -405 | -707 | -649 |
| 1e-6 | -702 | -359 | -358 | -712 | -649 |
| 3e-6 | -701 | -351 | -351 | -703 | -649 |

With forgetting applied once per reset (lambda = 0.01): at alpha <= 1e-6 the
memory is too weak to matter (all conditions near -649). At alpha = 3e-6 keeping
on learning beats stopping (-481 vs -371) but stays well short of erasing (-713).
Adding the self-weight terms of the outer-product update does not change this
picture (all rows in per_step/results.csv).

    sh per_step/run.sh

## 2. Learning once per reset (code/, results/, docs/)

L <- (1-lambda)L + alpha*s*s' after convergence. Preregistered runs E1-E5 and
N = 200 robustness (*_low files are an exploratory extension).

    pip install -r requirements.txt
    python code/reproduce.py

## 3. Further checks (checks/)

Bounded weights, stronger forgetting, and outside edits of the learned weights.

    gcc -O3 -march=native -ffast-math checks/checks.c -o checks.bin -lm && ./checks.bin

## Limits

Sections 1 and 3 are exploratory and were not preregistered. One network size
for sections 1 and 3, one kind of constraint set, abrupt flips or slow drift
only. Exact values in the C runs can shift slightly with compiler and CPU.

License: GPL-3.0 (see LICENSE).
