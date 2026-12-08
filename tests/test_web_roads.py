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
