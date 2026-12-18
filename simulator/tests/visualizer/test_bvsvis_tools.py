"""Tests for evaluation/bvsvis_export.py and evaluation/bvsvis_models.py.

Run: python3 -m pytest simulator/tests/visualizer
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "evaluation"))

import bvsvis_export  # noqa: E402
import bvsvis_models  # noqa: E402

# MEHLISSA-like file: particles 0 and 1, t = 0 listed twice (injection and
# first step), then t = 1 and t = 2
SAMPLE = """\
0,1.0,2.0,3.0,0,7,0,1,0,0,0,0
1,1.0,2.0,3.0,0,7,0,1,0,0,0,0
0,1.234,2.0,3.0,0,7,0,1,0,0,0,0
1,1.0,2.0,3.0,0,7,0,1,0,0,0,0
0,5.0,6.0,-7.004,1,8,0,1,0,0,0,0
1,5.0,6.0,-7.0,1,9,0,1,0,0,0,0
0,9.0,9.0,9.0,2,10,0,1,0,0,0,0
1,-0.004,9.0,9.0,2,10,0,1,0,0,0,0
"""


def run(**kw):
    out = io.StringIO()
    stats = bvsvis_export.export(io.StringIO(SAMPLE), out, "bp3d", **kw)
    lines = out.getvalue().splitlines()
    return lines[0], lines[1:], stats


def test_raw_removes_duplicates_and_keeps_last_position():
    header, rows, stats = run()
    assert header.startswith("# bvsvis v2 mode=raw model=bp3d time=s")
    assert stats["steps_in"] == 3 and stats["steps_out"] == 3
    assert rows[:2] == ["0,1.23,2,3,0,7", "1,1,2,3,0,7"]
    assert len(rows) == 6
    assert rows[4] == "0,9,9,9,2,10"
    assert rows[5] == "1,0,9,9,2,10"  # -0.004 -> 0, not -0


def test_every_and_particle_subset():
    _, rows, stats = run(every=2, particles=1)
    assert stats["steps_out"] == 2
    assert rows == ["0,1.23,2,3,0,7", "0,9,9,9,2,10"]


def test_heatmap_counts_per_rounded_position_including_last_step():
    header, rows, stats = run(heatmap=True)
    assert "mode=heatmap" in header and "digits=1" in header
    # t = 0: both particles at (1.2 / 1.0, 2, 3) -> two points
    assert rows[:2] == ["1,1.2,2,3,0", "1,1,2,3,0"]
    # t = 1: same rounded position -> one point with count 2
    assert rows[2] == "2,5,6,-7,1"
    # the last step is written as well (transformcsv.py dropped it)
    assert rows[-1].endswith(",2") and stats["steps_out"] == 3


def test_models_presets_build_and_match_csv():
    root = bvsvis_models.ROOT
    for name, (label, vessels, meta) in bvsvis_models.PRESETS.items():
        path = os.path.join(root, vessels)
        if not os.path.exists(path):
            continue  # BP3D data only on branches that contain it
        model = bvsvis_models.build_model(
            name, label, path, os.path.join(root, meta) if meta else None)
        rows = bvsvis_models.read_vessels(path)
        assert model["count"] == len(rows)
        assert len(model["coords"]) == 6 * len(rows)
        assert len(model["groups"]) == len(rows)
        assert max(model["groups"]) < len(bvsvis_models.GROUPS)
        if meta:
            # heart segments and capillary transitions exist in BP3D
            heart = bvsvis_models.GROUP_INDEX["heart"]
            assert model["groups"].count(heart) > 0
