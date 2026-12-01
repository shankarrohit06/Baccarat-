"""Exact Player / Banker / Tie expected values for a given remaining shoe.

The deal (P1, B1, P2, B2, then third cards by the tableau in baccarat.game) is
enumerated once. The probability of a path drawn without replacement depends
only on the multiset of card values it uses:

    P(path) = prod_v n_v (n_v - 1) ... (n_v - c_v + 1) / (N (N-1) ... (N-k+1))

so every path is folded into (multiset, outcome) buckets with a multiplicity.
For any shoe composition n (counts of values 0..9) the outcome probabilities
are then a single vectorised numpy product over ~7,700 multisets.
"""

from __future__ import annotations

import itertools
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from baccarat.game import banker_draws  # noqa: E402  (read-only reuse of the tableau)

MAXC = 7  # a value can appear at most 6 times in one hand


def _enumerate_paths():
    """Return {(multiset counts tuple, outcome_index): multiplicity}. outcome 0=P,1=B,2=T."""
    buckets: dict[tuple, int] = {}

    def add(cards, pt, bt):
        c = [0] * 10
        for v in cards:
            c[v] += 1
        o = 0 if pt > bt else 1 if bt > pt else 2
        key = (tuple(c), o)
        buckets[key] = buckets.get(key, 0) + 1

    for p1, b1, p2, b2 in itertools.product(range(10), repeat=4):
        pt, bt = (p1 + p2) % 10, (b1 + b2) % 10
        base = [p1, b1, p2, b2]
        if pt >= 8 or bt >= 8:
            add(base, pt, bt)
            continue
        if pt <= 5:
            for p3 in range(10):
                pt3 = (pt + p3) % 10
                if banker_draws(bt, p3):
                    for b3 in range(10):
                        add(base + [p3, b3], pt3, (bt + b3) % 10)
                else:
                    add(base + [p3], pt3, bt)
        else:
            if banker_draws(bt, None):
                for b3 in range(10):
                    add(base + [b3], pt, (bt + b3) % 10)
            else:
                add(base, pt, bt)
    return buckets


def _build():
    buckets = _enumerate_paths()
    multisets = sorted({k[0] for k in buckets})
    index = {m: i for i, m in enumerate(multisets)}
    C = np.array(multisets, dtype=np.int64)              # (M, 10)
    W = np.zeros((len(multisets), 3))                    # multiplicity per outcome
    for (m, o), w in buckets.items():
        W[index[m], o] += w
    K = C.sum(axis=1)                                    # cards used (4..6)
    return C, W, K


_C, _W, _K = _build()
_COLS = np.arange(10)
# one-hot design matrix: log P(path multiset) numerator = A @ logF.ravel()
_A = np.zeros((len(_C), 10 * MAXC))
_A[np.repeat(np.arange(len(_C)), 10), (_COLS * MAXC + _C).ravel()] = 1.0
_A = _A[:, [j for j in range(10 * MAXC) if j % MAXC != 0]]   # c=0 terms are log 1 = 0
# sparse form: each multiset uses at most 6 distinct values -> 6 indices into
# [logF.ravel(), 0.0] (index 60 is the padding zero)
_IDX = np.full((len(_C), 6), 60, dtype=np.intp)
for _i, _row in enumerate(_A):
    _nz = np.flatnonzero(_row)
    _IDX[_i, :len(_nz)] = _nz
del _A
_K_IDX = _K


def outcome_probs(counts) -> np.ndarray:
    """P(Player), P(Banker), P(Tie) for the next hand from `counts` (len-10, values 0..9)."""
    n = np.asarray(counts, dtype=np.float64)
    N = n.sum()
    # F[v, c] = n_v (n_v-1) ... (n_v-c+1)
    # logF[v, c-1] = log(n_v (n_v-1) ... (n_v-c+1)), c = 1..6; log 0 -> -1e4 (exp -> 0)
    terms = n[:, None] - np.arange(MAXC - 1)[None, :]
    lt = np.where(terms > 0, np.log(np.maximum(terms, 1.0)), -1e4)
    logF = np.cumsum(lt, axis=1)                           # (10, 6)
    flat = np.append(logF.ravel(), 0.0)
    lognum = flat[_IDX].sum(axis=1)                        # (M,)
    logden = np.concatenate(([0.0], np.cumsum(np.log(N - np.arange(6)))))
    p = np.exp(lognum - logden[_K_IDX])
    return p @ _W


def outcome_probs_batch(counts) -> np.ndarray:
    """Vectorised outcome_probs for an (S, 10) array of shoe compositions -> (S, 3)."""
    n = np.asarray(counts, dtype=np.float64)
    S = n.shape[0]
    N = n.sum(axis=1)
    terms = n[:, :, None] - np.arange(MAXC - 1)[None, None, :]
    lt = np.where(terms > 0, np.log(np.maximum(terms, 1.0)), -1e4)
    logF = np.cumsum(lt, axis=2).reshape(S, 60)
    flat = np.concatenate([logF, np.zeros((S, 1))], axis=1)
    lognum = flat[:, _IDX].sum(axis=2)                    # (S, M)
    logden = np.concatenate([np.zeros((S, 1)),
                             np.cumsum(np.log(N[:, None] - np.arange(6)[None, :]), axis=1)], axis=1)
    p = np.exp(lognum - logden[:, _K_IDX])
    return p @ _W


def evs_batch(counts, commission: float = 0.05, tie_pays: float = 8.0) -> np.ndarray:
    """(S, 3) array of EV per unit for [Player, Banker, Tie]."""
    pr = outcome_probs_batch(counts)
    pp, pb, pt = pr[:, 0], pr[:, 1], pr[:, 2]
    return np.stack([pp - pb, pb * (1 - commission) - pp, tie_pays * pt - (1 - pt)], axis=1)


def evs(counts, commission: float = 0.05, tie_pays: float = 8.0):
    """(EV_player, EV_banker, EV_tie) per unit bet. Ties push Player/Banker."""
    pp, pb, pt = outcome_probs(counts)
    return (pp - pb, pb * (1 - commission) - pp, tie_pays * pt - (1 - pt))


@lru_cache(maxsize=None)
def evs_cached(counts: tuple):
    return evs(counts)


def full_shoe(decks: int = 8) -> np.ndarray:
    """Counts by value; index 0 = ten-valued cards (16 per deck), 1..9 = 4 per deck."""
    return np.array([16 * decks] + [4 * decks] * 9, dtype=np.int64)


if __name__ == "__main__":
    import time
    full = full_shoe(8)
    p = outcome_probs(full)
    e = evs(full)
    print(f"multisets: {len(_C)}  paths weight sum (should be 10^4 x ...): {_W.sum():.0f}")
    print(f"P(P)={p[0]:.6f} P(B)={p[1]:.6f} P(T)={p[2]:.6f} sum={p.sum():.12f}")
    print(f"EV Player {100*e[0]:+.4f}%  Banker {100*e[1]:+.4f}%  Tie {100*e[2]:+.4f}%")
    t = time.perf_counter()
    for _ in range(2000):
        outcome_probs(full)
    print(f"{(time.perf_counter()-t)/2000*1e6:.1f} us per evaluation")
    rng = np.random.default_rng(1)
    batch = np.array([full - rng.integers(0, 4, 10) for _ in range(80)])
    eb = evs_batch(batch)
    assert np.allclose(eb, np.array([evs(b) for b in batch]), atol=1e-13)
    t = time.perf_counter()
    for _ in range(50):
        evs_batch(batch)
    print(f"{(time.perf_counter()-t)/50/80*1e6:.1f} us per evaluation in batches of 80")
