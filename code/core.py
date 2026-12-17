"""Core dynamics for a symmetric +/-1 network with a learned coupling matrix.

The network has N nodes with states s_i in {-1,+1}.  A fixed symmetric
constraint matrix W (zero diagonal, off-diagonal entries +/-1) defines the
true energy

    E_W(s) = -1/2 * s^T W s.

A second symmetric matrix L starts at zero and is updated after each
converged state by

    L <- (1 - lambda) L + alpha s s^T.

The local field uses W + L.  Updates are asynchronous (one node at a time in
a random order).  Evaluation always uses the true energy under the current W.
"""

import os

import numpy as np
from numba import njit, prange, set_num_threads

# ---------------------------------------------------------------------------
# Reproducible per-run random streams (SplitMix64).
# ---------------------------------------------------------------------------

@njit(inline="always")
def _next(state):
    state[0] = state[0] + np.uint64(0x9E3779B97F4A7C15)
    z = state[0]
    z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    return z ^ (z >> np.uint64(31))


@njit(inline="always")
def _randint(state, n):
    return int(_next(state) % np.uint64(n))


@njit(inline="always")
def _randbit(state):
    return int(_next(state) & np.uint64(1))


@njit(inline="always")
def _rand_double(state):
    return ( _next(state) >> np.uint64(11) ) * (1.0 / 9007199254740992.0)


@njit(inline="always")
def _seed_state(seed, tag):
    st = np.empty(1, dtype=np.uint64)
    st[0] = (np.uint64(seed) * np.uint64(0x2545F4914F6CDD1D)
             + np.uint64(tag) * np.uint64(0xD1B54A32D192ED03)
             + np.uint64(0x123456789ABCDEF))
    st[0] = _next(st)   # hashed start state: streams are not offsets of each other
    return st


# ---------------------------------------------------------------------------
# Fixed constraint matrix and energy.
# ---------------------------------------------------------------------------

@njit
def _make_W(N, st):
    W = np.zeros((N, N), dtype=np.int8)
    for i in range(N):
        for j in range(i + 1, N):
            v = 1 if _randbit(st) else -1
            W[i, j] = v
            W[j, i] = v
    return W


@njit
def _energy(W, s, N):
    e = 0.0
    for i in range(N):
        for j in range(i + 1, N):
            e -= W[i, j] * s[i] * s[j]
    return e


@njit
def _build_A(W, L, A, N):
    for i in range(N):
        for j in range(N):
            A[i, j] = W[i, j] + L[i, j]


# ---------------------------------------------------------------------------
# Drift: flip distinct symmetric pairs.
# ---------------------------------------------------------------------------

@njit
def _pair_index(i, j, N):
    if i > j:
        t = i
        i = j
        j = t
    return i * (2 * N - i - 1) // 2 + (j - i - 1)


@njit
def _flip_pairs(W, st, N, k, used, chosen):
    # used has length N(N-1)/2 and is all zero on entry and exit.
    for q in range(k):
        while True:
            i = _randint(st, N)
            j = _randint(st, N)
            if i == j:
                continue
            idx = _pair_index(i, j, N)
            if used[idx] == 0:
                used[idx] = 1
                chosen[q] = idx
                W[i, j] = -W[i, j]
                W[j, i] = -W[j, i]
                break
    for q in range(k):
        used[chosen[q]] = 0


# ---------------------------------------------------------------------------
# Asynchronous updates.
# ---------------------------------------------------------------------------

@njit(inline="always")
def _permute(perm, N, st):
    for i in range(N):
        perm[i] = i
    for i in range(N - 1, 0, -1):
        j = _randint(st, i + 1)
        t = perm[i]
        perm[i] = perm[j]
        perm[j] = t


@njit
def _sweep_det(A, s, perm, N, st):
    _permute(perm, N, st)
    changed = 0
    for q in range(N):
        i = perm[q]
        h = 0.0
        for j in range(N):
            if j != i:
                h += A[i, j] * s[j]
        if h > 0.0:
            new = 1
        elif h < 0.0:
            new = -1
        else:
            new = s[i]
        if new != s[i]:
            s[i] = new
            changed += 1
    return changed


@njit
def _sweep_noisy(A, s, perm, N, st, temp):
    _permute(perm, N, st)
    for q in range(N):
        i = perm[q]
        h = 0.0
        for j in range(N):
            if j != i:
                h += A[i, j] * s[j]
        p = 1.0 / (1.0 + np.exp(-2.0 * h / temp))
        if _rand_double(st) < p:
            s[i] = 1
        else:
            s[i] = -1


@njit
def _converge(A, s, perm, N, st, max_sweeps):
    for sw in range(max_sweeps):
        changed = _sweep_det(A, s, perm, N, st)
        if changed == 0:
            return sw + 1
    return max_sweeps


@njit
def _random_reset(s, N, st):
    for i in range(N):
        s[i] = 1 if _randbit(st) else -1


# ---------------------------------------------------------------------------
# Secondary measurements.
# ---------------------------------------------------------------------------

@njit
def _probe_energy(N, W, L, samples, seed):
    st = _seed_state(seed, 77)
    A = np.empty((N, N), dtype=np.float64)
    _build_A(W, L, A, N)
    s = np.empty(N, dtype=np.int8)
    perm = np.arange(N)
    total = 0.0
    for m in range(samples):
        _random_reset(s, N, st)
        _converge(A, s, perm, N, st, 50)
        total += _energy(W, s, N)
    return total / samples


@njit
def _basin_size(N, W, L, ref_s, samples, seed):
    st = _seed_state(seed, 91)
    A = np.empty((N, N), dtype=np.float64)
    _build_A(W, L, A, N)
    s = np.empty(N, dtype=np.int8)
    perm = np.arange(N)
    count = 0
    for m in range(samples):
        _random_reset(s, N, st)
        _converge(A, s, perm, N, st, 50)
        overlap = 0
        for i in range(N):
            overlap += s[i] * ref_s[i]
        if overlap >= 0.9 * N:
            count += 1
    return count / samples


# ---------------------------------------------------------------------------
# One batch of independent runs.
# ---------------------------------------------------------------------------

@njit(parallel=True)
def batch_run(N, seeds, rounds, alphas, learns, lams, temps, drift_rs,
              event_rounds, flip_fracs, modes, fixed_sweeps, learn_untils,
              reset_flags, eval_starts, eval_ends, basin_samples,
              probe_samples):
    nr = seeds.shape[0]
    E_mean = np.empty(nr, dtype=np.float64)
    E_std = np.empty(nr, dtype=np.float64)
    E_final = np.empty(nr, dtype=np.float64)
    E_min = np.empty(nr, dtype=np.float64)
    E_max = np.empty(nr, dtype=np.float64)
    E_pre = np.full(nr, np.nan, dtype=np.float64)
    E_best = np.empty(nr, dtype=np.float64)
    basin = np.zeros(nr, dtype=np.float64)
    E_old_probe = np.full(nr, np.nan, dtype=np.float64)
    E_post = np.zeros((nr, rounds), dtype=np.float64)
    post_len = np.zeros(nr, dtype=np.int64)
    sweeps_mean = np.empty(nr, dtype=np.float64)
    Lout = np.zeros((nr, N, N), dtype=np.float64)
    Wout = np.zeros((nr, N, N), dtype=np.int8)
    Woldout = np.zeros((nr, N, N), dtype=np.int8)
    best_s_out = np.zeros((nr, N), dtype=np.int8)
    final_s_out = np.zeros((nr, N), dtype=np.int8)

    M = N * (N - 1) // 2

    for q in prange(nr):
        st_w = _seed_state(seeds[q], 11)
        st_d = _seed_state(seeds[q], 23)
        st_s = _seed_state(seeds[q], 37)

        W = _make_W(N, st_w)
        Wold = np.zeros((N, N), dtype=np.int8)
        L = np.zeros((N, N), dtype=np.float64)
        A = np.empty((N, N), dtype=np.float64)
        s = np.empty(N, dtype=np.int8)
        perm = np.arange(N)
        used = np.zeros(M, dtype=np.uint8)
        chosen = np.empty(M, dtype=np.int64)
        best_s = np.empty(N, dtype=np.int8)

        mode = modes[q]
        event_round = event_rounds[q]
        drift_r = drift_rs[q]
        alpha = alphas[q]
        learn = learns[q]
        lam = lams[q]
        temp = temps[q]
        learn_until = learn_untils[q]
        reset_flag = reset_flags[q]
        eval_start = eval_starts[q]
        eval_end = eval_ends[q]

        acc = 0.0
        sum_e = 0.0
        sum_e2 = 0.0
        n_eval = 0
        e_lo = np.inf
        e_hi = -np.inf
        sum_pre = 0.0
        n_pre = 0
        sum_sweeps = 0
        best_E = np.inf
        final_e = 0.0

        for t in range(rounds):
            if mode == 2 and t == event_round:
                for i in range(N):
                    for j in range(N):
                        Wold[i, j] = W[i, j]
                k = int(round(flip_fracs[q] * M))
                if k > 0:
                    _flip_pairs(W, st_d, N, k, used, chosen)
                if reset_flag:
                    for i in range(N):
                        for j in range(N):
                            L[i, j] = 0.0
            elif mode == 1 and t > 0:
                acc += drift_r * M
                k = int(acc)
                acc -= k
                if k > 0:
                    _flip_pairs(W, st_d, N, k, used, chosen)

            _build_A(W, L, A, N)
            _random_reset(s, N, st_s)

            if fixed_sweeps > 0:
                for sw in range(fixed_sweeps):
                    if temp > 0.0:
                        _sweep_noisy(A, s, perm, N, st_s, temp)
                    else:
                        _sweep_det(A, s, perm, N, st_s)
                sweeps = fixed_sweeps
            else:
                if temp > 0.0:
                    for sw in range(50):
                        _sweep_noisy(A, s, perm, N, st_s, temp)
                    sweeps = 50
                else:
                    sweeps = _converge(A, s, perm, N, st_s, 50)
            sum_sweeps += sweeps

            e = _energy(W, s, N)
            final_e = e
            if t >= eval_start and t < eval_end:
                sum_e += e
                sum_e2 += e * e
                n_eval += 1
                if e < e_lo:
                    e_lo = e
                if e > e_hi:
                    e_hi = e
            if mode == 2 and t >= event_round - 100 and t < event_round:
                sum_pre += e
                n_pre += 1
            if (mode != 2 or t >= event_round) and e < best_E:
                best_E = e
                for i in range(N):
                    best_s[i] = s[i]

            if mode == 2 and t >= event_round:
                E_post[q, t - event_round] = e

            if learn and t < learn_until:
                decay = 1.0 - lam
                for i in range(N):
                    si = s[i]
                    for j in range(N):
                        L[i, j] = decay * L[i, j] + alpha * si * s[j]

        E_mean[q] = sum_e / max(n_eval, 1)
        if n_eval > 1:
            var = sum_e2 / n_eval - E_mean[q] * E_mean[q]
            E_std[q] = np.sqrt(max(var, 0.0))
        else:
            E_std[q] = 0.0
        E_final[q] = final_e
        E_min[q] = e_lo if n_eval > 0 else np.nan
        E_max[q] = e_hi if n_eval > 0 else np.nan
        E_best[q] = best_E
        if n_pre > 0:
            E_pre[q] = sum_pre / n_pre
        sweeps_mean[q] = sum_sweeps / rounds
        if mode == 2:
            post_len[q] = rounds - event_round

        for i in range(N):
            best_s_out[q, i] = best_s[i]
            final_s_out[q, i] = s[i]
        for i in range(N):
            for j in range(N):
                Lout[q, i, j] = L[i, j]
                Wout[q, i, j] = W[i, j]
                Woldout[q, i, j] = Wold[i, j]

        if basin_samples > 0:
            basin[q] = _basin_size(N, W, L, best_s, basin_samples, seeds[q] + 1000)
        if probe_samples > 0 and mode == 2:
            E_old_probe[q] = _probe_energy(N, Wold, L, probe_samples, seeds[q] + 2000)

    return (E_mean, E_std, E_final, E_min, E_max, E_pre, E_best, basin,
            E_old_probe, E_post, post_len, sweeps_mean, Lout, Wout, Woldout,
            best_s_out, final_s_out)


def configure_threads(fraction=0.5):
    """Use half of the logical CPUs, with at least one thread."""
    n = max(1, int((os.cpu_count() or 1) * fraction))
    set_num_threads(n)
    return n
