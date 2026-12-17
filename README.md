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

## 4. Switching between two problems (switching/)

After a suggestion by Froese: alternate between two constraint sets A and B,
freeze, and test both from random states. Learning at every state update,
30 pairs, forgetting once per reset. "Gain" is the energy advantage over a
network that never learned.

- Switching after every reset, alpha = 1e-6, lambda = 0.0035: all 30 pairs beat
  never learning on A and on B, in both orders. The gain is small (13 to 15).
- Controls: learning all the time on (A+B)/2, or on A+B, over lambda from 0.002
  to 0.012. Never all 30 pairs; the best gain is about 3. At stronger forgetting
  (lambda 0.0065 and above) switching gives almost nothing while A+B still gives
  a little.
- Block length, with alpha scaled with lambda to keep memory strength fixed
  (lambda = 0.00175, 0.0035, 0.007): up to one half-life of the memory 26 to 30
  of 30 pairs still gain on both; at two half-lives 20 to 25; at four, 2 to 4.

    python switching/run.py

All numbers are in switching/results.txt (about 10 minutes on two cores). The
"check" line compares the fast weight update with a brute-force one.

## 5. Slow drift, then the original constraints put back (drift/)

1500 resets on the original constraints, then 1500 resets during which 25% or
50% of the pairs flip one by one. 30 seeds, alpha = 1e-6.

- drift/drift.png: after every reset the state settles with learning off, and
  its energy is measured on the current and on the original constraints
  (lambda = 0.005). The network stays a little better than no learning on the
  current constraints. Much of the rise on the original ones is expected, since
  the state settles under the current ones; the dotted line shows this.
- Original put back, memory frozen (lambda = 0.005): after 25% drift -657
  against -653 without learning (22 of 30 seeds better); after 50% drift no
  advantage.
- At lambda = 0.0035 the head start is larger (-672 after 50% drift), but that
  network had not followed the drift, and after 1500 resets of relearning it
  ends behind a fresh one (-695 against -709).

    python drift/run.py

## Limits

Sections 1, 3, 4 and 5 are exploratory and were not preregistered. One network size
for sections 1, 3, 4 and 5, one kind of constraint set, abrupt flips or slow drift
only. Exact values in the C runs can shift slightly with compiler and CPU.

License: GPL-3.0 (see LICENSE).
