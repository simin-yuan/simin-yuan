# PREREG

Status: frozen before E2.  Commit this file, then run E2-E5.

## 0. Model

`N` nodes, `s_i in {-1,+1}`.  Fixed symmetric `W` with zero diagonal and
off-diagonal entries in `{-1,+1}`.  Learning matrix `L(0) = 0`.  Each round:

1. reset `s` uniformly at random;
2. update nodes asynchronously in a random order with local field
   `h_i = sum_{j != i} (W_ij + L_ij) s_j`, until no node changes (cap 50
   sweeps);
3. if learning is on, `L <- (1 - lambda) L + alpha s s^T`.

The reported energy is always `E_W(s) = -1/2 s^T W s`, using the current
`W`.  The learning matrix never enters the reported energy.

Drift, when active, flips a target fraction `r` of the `N(N-1)/2` symmetric
pairs per round with the accumulator described in DEVIATIONS.md.

## 1. E1 gate (already fixed)

- 30 seeds, `alpha = 1e-3`, 3000 static rounds.
- Learning on vs off.
- Endpoint: mean `E_W` over rounds 1500-2999, paired by seed.
- Pass: paired mean difference < 0, one-sided sign-flip `p < 0.05`, and the
  upper bound of the 95% bootstrap CI < 0.
- If E1 fails, no E2-E5 run is started.

E1 outcome (2026-11-11, before this file was committed):

- 30 seeds, paired difference `-60.71`, 95% CI `[-67.21, -53.87]`,
  one-sided sign-flip `p < 0.0001`.
- Mean learning-on energy `-720.27`; mean learning-off energy `-659.56`.
- Gate result: **pass**.  E2-E5 are allowed to start.

## 2. E2: one constraint flip

### Design

- Learn for 1500 rounds under `W_old` with `alpha = 1e-3`.
- Flip a fraction `p` of pairs, `p in {0.1, 0.25, 0.5, 1.0}`.
- Three groups, 30 seeds each:
  - `continue`: keep `L`, keep learning;
  - `freeze`: keep `L`, stop learning;
  - `reset`: set `L = 0`, resume learning.
- 1500 post-flip rounds.

### Hypotheses

- **H2a (new-constraint energy).** `continue` reaches a lower mean energy
  under `W_new` than `freeze` for `p <= 0.5`; for `p = 1.0`, `reset` is at
  least as good as `continue`.
- **H2b (retention).** `freeze` has the smallest `E_old_delta` (best retention
  of the old constraints), and `reset` the largest.
- **H2c (recovery).** `recovery_plateau` increases with `p`; `reset` needs
  more rounds than `continue`.

### Metrics

- `E_new`: mean true energy under `W_new` over the last 500 post-flip rounds.
- `recovery_plateau`, `recovery_pre`: defined in DEVIATIONS.md.
- `basin`: fraction of 100 random resets that converge to a state with
  overlap at least `0.9 N` with the best post-flip state, using `W_new + L`.
- `E_old_delta`: 20 probes under `W_old + L_final`, minus `E_pre`.

### Falsifiers

- H2a is rejected if the paired 95% CI of `continue - freeze` includes 0 or
  is positive for `p <= 0.5`.
- H2b is rejected if `freeze` is not the smallest or the CI includes 0.
- H2c is rejected if the rank correlation between `p` and recovery is not
  positive, or if `reset` is not slower than `continue`.

## 3. E3: drift x plasticity (main experiment)

### Design

- `r in {1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2}` per round (six values, two and
  a half decades).
- `alpha in {1e-4, 3e-4, 1e-3, 3e-3, 1e-2}` (five values).
- 30 seeds per cell; 5000 rounds; evaluate rounds 3000-4999.
- Each learning run is paired with a no-learning run that uses the same seed,
  the same `W`, and the same drift sequence.

### Hypotheses

- **H3a.** At the smallest `r`, learning lowers the true energy:
  `Delta E = E_learn - E_nolearn < 0`.
- **H3b.** At the largest `r`, learning raises the true energy:
  `Delta E > 0` for at least the three largest `alpha`.
- **H3c.** There is a critical drift rate `r_c(alpha)`: the smallest `r` in
  the grid whose 95% CI of `Delta E` lies entirely above 0.  `r_c` decreases
  as `alpha` increases.
- **H3d.** If no `r` in the grid has a CI entirely above 0 for a given
  `alpha`, that `alpha` has no critical rate in the tested range.

### Primary endpoint

`Delta E(r, alpha)` = cell mean of the paired difference, with 95% bootstrap
CI over the 30 seeds.  The phase diagram colour is this mean; cells whose CI
excludes 0 are marked.

## 4. E4: drift x forgetting

### Design

- Use `alpha*`, the `alpha` with the lowest mean learning-on energy at `r = 0`
  in E3.  Ties go to the smaller `alpha`.
- `lambda in {0, 1e-4, 3e-4, 1e-3, 3e-3, 1e-2, 3e-2}` (seven values,
  including 0).
- Same six `r` values as E3, 30 seeds, 5000 rounds, evaluate rounds
  3000-4999.
- Baseline: no learning at the same `r` and seed.

### Hypotheses

- **H4a.** At large `r`, some `lambda > 0` reduces `Delta E` relative to
  `lambda = 0`.
- **H4b.** The optimal `lambda*(r) = argmin_lambda E_learn(r, lambda)` is
  nondecreasing in `r`; report the Spearman rank correlation between `r` and
  `lambda*`.

### Falsifiers

- H4a is rejected if no `lambda > 0` beats `lambda = 0` with a CI excluding
  0 at any of the three largest `r`.
- H4b is rejected if the rank correlation is negative, or if `lambda* = 0` at
  the largest `r`.

## 5. E5: drift x noise

### Design

- Use `alpha*` from E3.
- `T in {0, 5, 10, 20, 40, 80}`; update
  `P(s_i = +1) = sigma(2 h_i / T)`, with `T = 0` deterministic.
- Six positive `r` values plus `r = 0` as a static control.
- 30 seeds, 3000 rounds, 20 fixed sweeps per round, evaluate rounds
  2000-2999.
- Baseline at each `r`: no learning, `T = 0`.

### Hypotheses

- **H5a.** At large `r`, some `T > 0` gives a lower mean true energy than
  `T = 0` under otherwise identical learning.
- **H5b.** At `r = 0`, `T = 0` is optimal or within the 95% CI of the best
  `T`.
- **H5c.** The optimal `T*(r) = argmin_T E_learn(r, T)` is positive above
  `r_c` and zero at `r = 0`.

### Falsifiers

- H5a is rejected if no `T > 0` beats `T = 0` with a CI excluding 0 at the
  three largest `r`.
- H5b is rejected if a positive `T` is significantly better at `r = 0`.
- H5c is rejected if `T* = 0` at the largest `r`.

## 6. Robustness at N = 200

Three representative points per experiment, 10 seeds each:

- E3: `(r, alpha) = (1e-4, 1e-3), (1e-3, 1e-3), (1e-2, 1e-3)`.
- E4: `(r, lambda) = (1e-3, 0), (1e-3, 1e-3), (1e-3, 1e-2)`.
- E5: `(r, T) = (1e-3, 0), (1e-3, 10), (1e-3, 40)`.

The check is descriptive: the sign and rough size of the N=100 effect should
reappear.  No formal test is attached to 10 seeds.

## 7. Statistics

- Paired differences are formed by seed within each cell.
- 95% CI: 10,000 percentile bootstrap resamples over seeds, fixed RNG seed
  12345.
- E1 uses a one-sided sign-flip test, 10,000 flips.
- Phase-diagram cells are marked when the 95% CI excludes 0.
- The three pre-specified questions (critical drift, optimal forgetting,
  effect of noise) use the point estimates and CIs above; no grid-wide
  multiplicity correction is applied to the heatmap, and this is stated in
  NUMBERS.md.
- All seeds, including outliers, are kept.

## 8. Changes

Any change after this commit is appended to docs/DEVIATIONS.md with the date
and the reason.  Results obtained before the change stay in the CSV files.
