"""Route 1 data generation: deal complete 8-deck shoes with the real game code and record,
before every hand, the counter's information (cards seen so far) and the exact EVs.

The counter sees the first (exposed) card of the burn but not the face-down burnt cards,
and every card dealt to a hand. Unseen burnt cards are a uniform random subset of the
unseen cards, so the exact predictive distribution of the next hand is given by
`full shoe - seen cards` -- that is the composition passed to the EV calculator.

Usage: python route1_shoes.py N_SHOES [WORKERS]   -> research/data/shoes.npz
"""

from __future__ import annotations

import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")   # at most `workers` cores in total

import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from baccarat.game import BANKER, PLAYER, Shoe, deal_hand  # noqa: E402
from baccarat_ev import evs_batch, full_shoe  # noqa: E402

OUT = {PLAYER: 0, BANKER: 1}  # tie = 2


def play_shoe(seed: str):
    shoe = Shoe(8, random.Random(seed))           # constructor shuffles and burns
    seen = np.zeros(10, dtype=np.int64)
    seen[shoe.cards[0]] += 1                      # the exposed burn card
    states, outcomes = [], []
    while not shoe.needs_shuffle():
        states.append(seen.copy())
        hand = deal_hand(shoe)
        for v in hand.player_cards + hand.banker_cards:
            seen[v] += 1
        outcomes.append(OUT.get(hand.outcome, 2))
    states = np.array(states)
    ev = evs_batch(full_shoe(8)[None, :] - states)
    return states.astype(np.uint8), ev, np.array(outcomes, dtype=np.uint8)


def work(args):
    start, stop = args
    S, E, O, L = [], [], [], []
    for i in range(start, stop):
        s, e, o = play_shoe(f"route1:{i}")
        S.append(s); E.append(e); O.append(o); L.append(len(o))
    return np.concatenate(S), np.concatenate(E), np.concatenate(O), np.array(L)


if __name__ == "__main__":
    n = int(sys.argv[1])
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    chunk = 250
    jobs = [(a, min(a + chunk, n)) for a in range(0, n, chunk)]
    t = time.perf_counter()
    with Pool(workers) as pool:
        parts = pool.map(work, jobs)
    S = np.concatenate([p[0] for p in parts]); E = np.concatenate([p[1] for p in parts])
    O = np.concatenate([p[2] for p in parts]); L = np.concatenate([p[3] for p in parts])
    dt = time.perf_counter() - t
    (HERE / "data").mkdir(exist_ok=True)
    np.savez_compressed(HERE / "data" / "shoes.npz", seen=S, ev=E, outcome=O, shoe_len=L,
                        seconds=dt, workers=workers)
    print(f"{n} shoes, {len(O)} hands, {dt:.1f}s with {workers} workers "
          f"({dt / n * 1000:.1f} ms/shoe/{workers} workers)")
