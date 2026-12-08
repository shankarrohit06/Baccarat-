"""The website's scoreboards (web/roads.js): big road layout and the three derived roads.

Expected values are worked out by hand from the standard casino rules. Skipped without Node.js.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
ROADS = Path(__file__).resolve().parents[1] / "web" / "roads.js"
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


def roads(expr: str, entries: str):
    """Evaluate `expr` with R = roads.js and `e` = the results string as entries."""
    script = (f"const R = require({json.dumps(str(ROADS))});"
              f"const e = {json.dumps(entries)}.split('').map(o => ({{o}}));"
              f"console.log(JSON.stringify({expr}));")
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_big_road_streaks_ties_and_dragon_tail():
    cells = roads("R.bigRoad(e)", "TBBBBBBBBTPPPPPP")
    assert cells["leadTies"] == 1
    xy = [(c["o"], c["x"], c["y"]) for c in cells["items"]]
    # eight Bankers: down to the bottom row, then right along it
    assert xy[:8] == [("B", 0, y) for y in range(6)] + [("B", 1, 5), ("B", 2, 5)]
    # the tie after the eighth Banker sits on that cell
    assert [c["ties"] for c in cells["items"]][:8] == [0] * 7 + [1]
    # six Players start the next column, stop above the tail and turn right
    assert xy[8:] == [("P", 1, y) for y in range(5)] + [("P", 2, 4)]


def test_derived_roads():
    # columns: BB | PP | B | P  ->  lengths 2, 2, 1, 1
    assert roads("R.columns(e)", "BBPPBP") == [2, 2, 1, 1]
    # big eye boy starts at column 2 row 2: (1,1) vs column 0 length 2 -> red;
    # (2,0) compares columns 1 and 0 (2 = 2) -> red; (3,0) compares columns 2 and 1 (1 != 2) -> blue
    assert [m["m"] for m in roads("R.derived(e, 1)", "BBPPBP")] == ["R", "R", "U"]
    # small road starts at column 3: compares columns 2 and 0 (1 != 2) -> blue
    assert [m["m"] for m in roads("R.derived(e, 2)", "BBPPBP")] == ["U"]
    assert roads("R.derived(e, 3)", "BBPPBP") == []
    # one past the end of the column it compares with -> blue; two past -> red
    assert [m["m"] for m in roads("R.derived(e, 1)", "BPPPP")] == ["U", "R", "R"]
    # ties are ignored
    assert roads("R.derived(e, 1)", "BTBPTPBP") == roads("R.derived(e, 1)", "BBPPBP")


def test_ask_matches_adding_the_hand():
    for seq in ["BBPPBP", "BPBPBPBB", "PPPBBPBPPPB", "BTBPPTBBBPB"]:
        for side in "BP":
            want = {k: (roads(f"R.derived(e, {i})", seq + side)[-1:] or [{"m": None}])[0]["m"]
                    if roads(f"R.derived(e, {i})", seq + side) != roads(f"R.derived(e, {i})", seq) else None
                    for i, k in ((1, "bigEye"), (2, "small"), (3, "cockroach"))}
            assert roads(f"R.ask(e, '{side}')", seq) == want, (seq, side)


# ---------------------------------------------------------------------------------------------
# An independent reference, written from the standard rules rather than from roads.js, and a
# comparison on thousands of random shoes.

ROWS = 6


def ref_layout(keys):
    """A new run starts at the top of the column right of where the previous run started (past any
    top cell a tail already uses); a run goes down until the bottom row or a used cell, then turns
    right and stays on that row."""
    used, out, start, prev, x, y, tail = set(), [], -1, None, 0, 0, False
    for k in keys:
        if k != prev:
            start += 1
            while (start, 0) in used:
                start += 1
            x, y, tail, prev = start, 0, False, k
        elif not tail and y + 1 < ROWS and (x, y + 1) not in used:
            y += 1
        else:
            tail, x = True, x + 1
        assert (x, y) not in used
        used.add((x, y))
        out.append([x, y])
    return out


def ref_marks(results, k):
    """Derived road marks for big road entry (column c, row r), k = 1, 2, 3.
    r >= 1: column c-k has a cell at row r and at row r-1 (or neither) -> red; only at r-1 -> blue.
    r == 0: columns c-1 and c-1-k have the same length -> red, otherwise blue."""
    marks, lengths, prev = [], [], None
    for o in results:
        if o == "T":
            continue
        if o != prev:
            lengths.append(1)
            prev = o
        else:
            lengths[-1] += 1
        c, r = len(lengths) - 1, lengths[-1] - 1
        if r >= 1 and c - k >= 0:
            marks.append("R" if (lengths[c - k] > r) == (lengths[c - k] > r - 1) else "U")
        elif r == 0 and c - 1 - k >= 0:
            marks.append("R" if lengths[c - 1] == lengths[c - 1 - k] else "U")
    return marks


def ref_all(seq):
    items, lead = [], 0
    for o in seq:
        if o == "T":
            if items:
                items[-1][1] += 1
            else:
                lead += 1
        else:
            items.append([o, 0])
    big = [[o, x, y, t] for (o, t), (x, y) in zip(items, ref_layout([o for o, _ in items]))]
    out = {"big": big, "lead": lead, "bead": [[o, i // ROWS, i % ROWS] for i, o in enumerate(seq)]}
    for k in (1, 2, 3):
        m = ref_marks(seq, k)
        out[f"d{k}"] = [[a, x, y] for a, (x, y) in zip(m, ref_layout(m))]
    for side in "BP":
        out["ask" + side] = {name: (ref_marks(seq + side, k)[-1] if len(ref_marks(seq + side, k)) > len(ref_marks(seq, k)) else None)
                             for name, k in (("bigEye", 1), ("small", 2), ("cockroach", 3))}
    return out


def web_all(seqs):
    script = (f"const R = require({json.dumps(str(ROADS))});"
              "const seqs = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "console.log(JSON.stringify(seqs.map(s => { const e = s.split('').map(o => ({o})), b = R.bigRoad(e); return {"
              " big: b.items.map(i => [i.o, i.x, i.y, i.ties]), lead: b.leadTies, bead: R.bead(e).map(i => [i.o, i.x, i.y]),"
              " d1: R.derived(e, 1).map(d => [d.m, d.x, d.y]), d2: R.derived(e, 2).map(d => [d.m, d.x, d.y]), d3: R.derived(e, 3).map(d => [d.m, d.x, d.y]),"
              " askB: R.ask(e, 'B'), askP: R.ask(e, 'P') }; })));")
    out = subprocess.run([NODE, "-e", script], input=json.dumps(seqs), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_hand_worked_example():
    # big road columns 3, 2, 1, 4, 2
    seq = "BBBPPBPPPPBB"
    assert "".join(ref_marks(seq, 1)) == "RUUURRUR"
    assert "".join(ref_marks(seq, 2)) == "URURUU"
    assert "".join(ref_marks(seq, 3)) == "RRUUR"
    web = web_all([seq])[0]
    assert ["".join(m for m, *_ in web[f"d{k}"]) for k in (1, 2, 3)] == ["RUUURRUR", "URURUU", "RRUUR"]


def test_roads_match_reference_on_random_shoes():
    import random
    rng = random.Random(2026)
    seqs = ["", "T", "TT", "B", "P", "BT", "TB", "TTBP", "B" * 14, "BP" * 20]
    for n in range(4000):
        length = rng.randint(1, 85)
        if n % 3 == 0:      # like a real shoe
            s = "".join(rng.choices("BPT", weights=[45.9, 44.6, 9.5], k=length))
        elif n % 3 == 1:    # long runs, so dragon tails stack up
            s, cur = "", rng.choice("BP")
            while len(s) < length:
                s += cur * rng.randint(1, 12) + "T" * (rng.random() < .2)
                cur = "P" if cur == "B" else "B"
        else:               # a staircase of shrinking runs
            s, cur = "T" * rng.randint(0, 2), "B"
            for run in range(rng.randint(7, 13), 0, -1):
                s += cur * run
                cur = "P" if cur == "B" else "B"
        seqs.append(s)
    for seq, web in zip(seqs, web_all(seqs)):
        assert web == ref_all(seq), seq
