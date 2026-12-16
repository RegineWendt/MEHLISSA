"""Tests for build_circulation.py on small synthetic models (no BP3D data needed)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import build_circulation as bc  # noqa: E402


def seg(sid, kind, a, b, fid="FJ1"):
    return bc.Segment(sid, kind, np.array(a, float), np.array(b, float), fid, 0.3)


def test_artery_and_vein_at_same_point_are_different_nodes():
    segs = [seg(1, bc.ARTERY, [0, 0, 0], [1, 0, 0], "FJa"),
            seg(2, bc.VEIN, [1, 0, 0], [2, 0, 0], "FJv")]
    m = bc.step1_clean(segs, {})
    assert bc.metrics(m.segments)["components"] == 2
    assert bc.shared_av_nodes(segs) == 1


def test_pulmonary_and_systemic_artery_are_separated():
    names = {"FJp": ["pulmonary trunk"], "FJs": ["arch of aorta"]}
    segs = [seg(1, bc.ARTERY, [0, 0, 0], [1, 0, 0], "FJp"),
            seg(2, bc.ARTERY, [1, 0, 0], [2, 0, 0], "FJs")]
    m = bc.step1_clean(segs, names)
    assert {s.circuit for s in m.segments} == {"pulmonary", "systemic"}
    assert bc.metrics(m.segments)["components"] == 2


def test_duplicates_removed_in_either_direction_but_only_same_kind():
    segs = [seg(1, bc.ARTERY, [0, 0, 0], [1, 0, 0]),
            seg(2, bc.ARTERY, [1, 0, 0], [0, 0, 0]),   # reversed duplicate
            seg(3, bc.VEIN, [0, 0, 0], [1, 0, 0])]     # vein on the same line: kept
    m = bc.step1_clean(segs, {})
    assert [s.sid for s in m.segments] == [1, 3]
    assert len(m.removed["duplicate"]) == 1


def test_set_mesh_removed_but_named_vessel_kept():
    names = {"FJset": ["set of veins", "set of perforating veins"],
             "FJlum": ["lumbar artery", "set of arteries"]}
    segs = [seg(1, bc.VEIN, [0, 0, 0], [5, 0, 0], "FJset"),
            seg(2, bc.ARTERY, [0, 1, 0], [5, 1, 0], "FJlum")]
    m = bc.step1_clean(segs, names)
    assert [s.sid for s in m.segments] == [2]
    assert len(m.removed["set_mesh"]) == 1


def test_metrics_length_and_open_ends():
    segs = [seg(1, bc.ARTERY, [0, 0, 0], [3, 4, 0]), seg(2, bc.ARTERY, [3, 4, 0], [3, 4, 10])]
    mt = bc.metrics(bc.step1_clean(segs, {}).segments)
    assert mt["length_total_m"] == 0.15
    assert mt["open_ends"] == 2 and mt["nodes"] == 3 and mt["components"] == 1


def test_side_branch_is_attached_by_splitting_the_parent():
    parent = seg(1, bc.ARTERY, [0, 0, 0], [10, 0, 0], "FJp")
    branch = seg(2, bc.ARTERY, [5, 0.5, 0], [5, 6, 0], "FJb")   # 0.5 cm next to the middle
    m2 = bc.step2_close_gaps(bc.step1_clean([parent, branch], {}), tol_cm=1.5)
    mt = bc.metrics(m2.segments)
    assert mt["components"] == 1
    assert m2.log[-1]["split_segments"] == 1 and m2.log[-1]["bridge_segments"] == 1
    assert abs(m2.bridges[0]["length_cm"] - 0.5) < 1e-9
    # total length = parent + branch + bridge
    assert abs(sum(s.length for s in m2.segments) - (10 + 5.5 + 0.5)) < 1e-9


def test_gap_above_tolerance_and_other_kind_are_not_bridged():
    a = seg(1, bc.ARTERY, [0, 0, 0], [10, 0, 0], "FJa")
    far = seg(2, bc.ARTERY, [5, 2, 0], [5, 6, 0], "FJb")        # 2 cm away
    vein = seg(3, bc.VEIN, [5, 0.2, 0], [5, -6, 0], "FJv")      # close, but a vein
    m2 = bc.step2_close_gaps(bc.step1_clean([a, far, vein], {}), tol_cm=1.5)
    assert m2.bridges == []
    assert bc.metrics(m2.segments)["components"] == 3


def test_no_bridge_inside_the_same_component():
    # U-shaped vessel whose two open ends are 0.5 cm apart: must stay open
    segs = [seg(1, bc.ARTERY, [0, 0, 0], [0, 5, 0]), seg(2, bc.ARTERY, [0, 5, 0], [0.5, 5, 0]),
            seg(3, bc.ARTERY, [0.5, 5, 0], [0.5, 0, 0])]
    m2 = bc.step2_close_gaps(bc.step1_clean(segs, {}), tol_cm=1.5)
    assert m2.bridges == []


def test_tiny_gap_moves_end_instead_of_zero_length_bridge():
    a = seg(1, bc.ARTERY, [0, 0, 0], [10, 0, 0], "FJa")
    b = seg(2, bc.ARTERY, [10.05, 0, 0], [15, 0, 0], "FJb")
    m2 = bc.step2_close_gaps(bc.step1_clean([a, b], {}), tol_cm=1.5)
    assert m2.log[-1]["moved_ends"] == 1 and m2.log[-1]["bridge_segments"] == 0
    assert bc.metrics(m2.segments)["components"] == 1


def test_portal_vein_is_own_circuit():
    names = {"FJsmv": ["superior mesenteric vein", "portal vein"], "FJivc": ["inferior vena cava"]}
    segs = [seg(1, bc.VEIN, [0, 0, 0], [0, 3, 0], "FJsmv"), seg(2, bc.VEIN, [0, 3, 0], [0, 6, 0], "FJivc")]
    m = bc.step1_clean(segs, names)
    assert [s.circuit for s in m.segments] == ["portal", "systemic"]
    assert bc.metrics(m.segments)["components"] == 2
