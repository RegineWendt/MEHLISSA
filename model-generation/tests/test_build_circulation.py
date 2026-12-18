"""Tests for build_circulation.py on small synthetic models (no BP3D data needed)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "geometry"))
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
    m = bc.step1_clean(segs, names, keep_set_meshes=False)
    assert [s.sid for s in m.segments] == [2]
    assert len(m.removed["set_mesh"]) == 1
    # Default (skeleton centre lines): set meshes are kept.
    m = bc.step1_clean(segs, names)
    assert sorted(s.sid for s in m.segments) == [1, 2]
    assert "set_mesh" not in m.removed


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


def _tiny_circulation():
    """Aorta root at (0,1,0) with one branch going down, cava ending at (-1,0,0)."""
    names = {"FJao": ["ascending aorta"], "FJart": ["femoral artery"],
             "FJsvc": ["superior vena cava"], "FJpt": ["pulmonary trunk"],
             "FJpv": ["pulmonary vein"], "FJivc": ["inferior vena cava"]}
    segs = [seg(1, bc.ARTERY, [0, 1, 0], [0, 5, 0], "FJao"),        # drawn in flow direction
            seg(2, bc.ARTERY, [0, -20, 0], [0, 5, 0], "FJart"),     # drawn against flow
            seg(3, bc.VEIN, [-1, 0, 0], [-1, -20, 0], "FJivc"),     # drawn against flow
            seg(4, bc.ARTERY, [1, 2, 0], [1, 6, 0], "FJpt"),
            seg(5, bc.VEIN, [2, 6, 0], [2, 1, 0], "FJpv"),
            seg(6, bc.ARTERY, [9, 9, 9], [9, 12, 9], "FJart")]       # island
    return names, segs


def test_heart_orientation_and_island_removal():
    names, segs = _tiny_circulation()
    m = bc.step2_close_gaps(bc.step1_clean(segs, names), tol_cm=1.5)
    m = bc.step3_heart_and_direction(m, names, tol_cm=1.5)
    m = bc.remove_unreached(bc.orient(m, names), names)
    by_file = {s.bp3d_file: s for s in m.segments if s.origin == "bp3d"}
    assert by_file["FJart"].end[1] == -20          # artery now flows away from the heart
    assert by_file["FJivc"].end[1] == 0            # vein now flows towards the heart
    assert len(m.removed["island"]) == 1           # the far away artery piece
    labels = {h.label for h in m.heart}
    assert "left heart (pump) -> ascending aorta" in labels
    assert "right heart (pump) -> pulmonary trunk" in labels


def test_hubs_close_the_circulation():
    names, segs = _tiny_circulation()
    m = bc.step2_close_gaps(bc.step1_clean(segs, names), tol_cm=1.5)
    m = bc.step3_heart_and_direction(m, names, tol_cm=1.5)
    m = bc.remove_unreached(bc.orient(m, names), names)
    m = bc.step4_hubs(m, names)
    assert {h["region"] for h in m.hubs} == {"lung", "abdominal wall"}
    res = bc.check_closed(m)
    assert res["strongly_connected_components"] == 1


def test_write_bvs_csv_format(tmp_path):
    segs = [seg(1, bc.ARTERY, [0, 0, 0], [1.234, -2.5, 3])]
    p = tmp_path / "v.csv"
    meta = bc.write_bvs_csv(segs, str(p))
    assert p.read_text() == "1,0,0,0,0,1.23,-2.5,3,0,\n"
    assert open(meta).readline().startswith("ID,Kind,origin")


def test_lateral_thigh_vein_is_not_hand():
    from build_circulation import region_of
    # The hand hangs at hip height; a lateral thigh vessel must not land in the hand hub.
    node = (1, "systemic", -15.23, -46.28, -5.97)
    assert region_of(node, ["right lateral circumflex femoral vein", "tributary of femoral vein"]) == "pelvis"
    assert region_of(node, ["right fourth common palmar digital vein"]) == "hand R"


def test_local_transitions_close_the_circulation():
    names, segs = _tiny_circulation()
    m = bc.step2_close_gaps(bc.step1_clean(segs, names), tol_cm=1.5)
    m = bc.step3_heart_and_direction(m, names, tol_cm=1.5)
    m = bc.remove_unreached(bc.orient(m, names), names)
    m = bc.step4_local_transitions(m, names)
    assert all(s.kind == bc.ORGAN for s in m.segments if s.origin == "capillary")
    assert bc.check_closed(m)["strongly_connected_components"] == 1


def test_mirror_files_are_parsed(tmp_path):
    # Left-side mirror meshes are named FJ....M; they must not be dropped.
    import importlib, types
    try:
        import trimesh  # noqa: F401
    except ImportError:  # the converter only needs trimesh for loading meshes
        sys.modules["trimesh"] = types.ModuleType("trimesh")
    conv = importlib.import_module("bp3d_to_bvs")
    p = tmp_path / "ep.txt"
    p.write_text("concept id\tname\telement file id\nFMA4062\tleft internal carotid artery\tFJ1682M\n"
                 "FMA4061\tright internal carotid artery\tFJ1682\n")
    names, _ = conv.parse_element_parts(str(p))
    assert "left internal carotid artery" in names["FJ1682M"]
    assert "left" not in names["FJ1682"]


def test_epigastric_is_not_stomach():
    from build_circulation import region_of
    node = (0, "systemic", -3.5, -20.2, 5.0)
    assert region_of(node, ["right inferior epigastric artery"]) != "stomach"
    assert region_of(node, ["left gastric artery"]) == "stomach"
    assert region_of(node, ["right gastroepiploic artery"]) == "stomach"


def test_organ_rules_liver_and_heart():
    from export_organs_all import organ_of
    assert organ_of("Hepatovenous segment IV")[0] == "liver"
    assert organ_of("caudate lobe of liver")[0] == "liver"
    assert organ_of("wall of left atrium")[0] == "heart"
    assert organ_of("proximal part of jejunum")[0] == "jejunum"
    assert organ_of("right hepatic vein")[0] is None


def test_hepatovenous_segments_are_not_veins():
    from bp3d_to_bvs import classify
    assert classify("hepatovenous segment iv") == "parenchyma"
    assert classify("hepatovenous subsector") == "parenchyma"
    assert classify("right hepatic vein") == "vein"


def test_skeleton_splits_t_shaped_tube_into_branches():
    import pytest
    trimesh = pytest.importorskip("trimesh")
    pytest.importorskip("skimage")
    from skeleton_centerline import skeleton_polylines
    # open-ended tubes (no caps), like the BP3D vessel meshes
    def tube(p, q, r=3.0):
        c = trimesh.creation.cylinder(radius=r, segment=[p, q], sections=24)
        return trimesh.Trimesh(c.vertices, c.faces[np.abs(c.face_normals @ ((q - np.array(p)) / np.linalg.norm(q - np.array(p)))) < 0.9])
    a = tube(np.array([0, 0, 0.]), np.array([0, 0, 80.]))
    b = tube(np.array([0, 0, 40.]), np.array([40, 0, 40.]))
    lines = skeleton_polylines(trimesh.util.concatenate([a, b]), pitch=0.5, prune_mm=5.0)
    assert len(lines) == 3
    total = sum(np.linalg.norm(np.diff(l, axis=0), axis=1).sum() for l, _ in lines)
    assert 100 < total < 135  # 80 + 40 mm, minus the overlap inside the trunk
    for _, r in lines:
        assert 2.0 < r < 4.0


def test_lumen_join_connects_end_inside_parent_lumen():
    # parent artery along y, branch whose end lies 0.3 cm beside it (radius 0.5)
    # and that is already connected to the parent elsewhere (same component)
    P = bc.Segment(1, bc.ARTERY, np.array([0., 0, 0]), np.array([0., 10, 0]), "FJP", 1.0)
    C1 = bc.Segment(2, bc.ARTERY, np.array([0.3, 5, 0]), np.array([4., 5, 0]), "FJC", 0.2)
    C2 = bc.Segment(3, bc.ARTERY, np.array([4., 5, 0]), np.array([0., 10, 0]), "FJD", 0.2)
    m = bc.step2b_lumen_joins(bc.Model(segments=[P, C1, C2]))
    assert m.log[-1]["lumen_joins"] == 1
    j = m.log[-1]["joins"][0]
    assert (j["from_file"], j["to_file"]) == ("FJC", "FJP")


def test_snap_keeps_crossing_vessels_apart_but_joins_branch_ends():
    # Vessel A runs along x, vessel B crosses it with an interior point 0.3 cm
    # from A's interior point, vessel C is a branch whose free end lies 0.3 cm
    # from that point. Mode "ends": B stays separate, C joins A.
    from bp3d_to_bvs import snap_endpoints

    def s(fid, a, b):
        return {"fid": fid, "kind": 0, "circuit": "systemic",
                "start": np.array(a, float), "end": np.array(b, float)}

    def segs():
        return [s("A", [0, 0, 0], [5, 0, 0]), s("A", [5, 0, 0], [10, 0, 0]),
                s("B", [5, -5, 0.3], [5, 0, 0.3]), s("B", [5, 0, 0.3], [5, 5, 0.3]),
                s("C", [5.3, 0, 0], [5.3, 0, 6])]
    ends = snap_endpoints(segs(), 0.8, mode="ends")
    node_a = tuple(ends[0]["end"])
    assert tuple(ends[2]["end"]) != node_a           # crossing vessel not fused
    assert tuple(ends[4]["start"]) == node_a         # branch end joins parent
    fused = snap_endpoints(segs(), 0.8, mode="all")
    assert tuple(fused[2]["end"]) == tuple(fused[0]["end"])  # old behaviour


def test_tiny_diameter_is_imputed_from_neighbour():
    a = seg(1, bc.ARTERY, [0, 0, 0], [1, 0, 0], "FJa")
    b = seg(2, bc.ARTERY, [1, 0, 0], [2, 0, 0], "FJb")
    b.diameter_cm = 0.03
    m = bc.impute_small_diameters(bc.Model(segments=[a, b]))
    assert abs(b.diameter_cm - 0.3) < 1e-9 and b.diameter_source == "imputed"
    assert m.log[-1]["changed"][0]["file"] == "FJb"


def test_vein_fill_is_routed_lateral_of_artery_fill():
    # artery fill along y at x=0; the straight vein fill would cross it
    art = seg(0, bc.ARTERY, [0, 0, 0], [0, 10, 0], "")
    art.origin, art.label, art.diameter_cm = "gapfill", "gap fill: x -> left internal carotid artery", 0.5
    pts = [np.array([-1.0, 0, 0.2]), np.array([1.0, 10, 0.1])]
    gf = {"child": "left sigmoid sinus", "lateral_of": "left internal carotid artery"}
    new, info = bc._route_lateral(pts, [art], gf, 1.0)
    assert len(new) > 2 and info["rerouted_lateral"]
    assert max(p[0] for p in new[1:-1]) > 0.7    # goes around on the left (+x) side
    assert info["min_distance_to_artery_cm"] >= 0.75 * 0.85


def test_continuation_joins_unconnected_named_vessels():
    names = {"FJi": ["left external iliac artery"], "FJf": ["left femoral artery"]}
    iliac = seg(1, bc.ARTERY, [0, 0, 0], [0, -5, 0], "FJi")
    femoral = seg(2, bc.ARTERY, [0.5, -6, 0], [0.5, -20, 0], "FJf")   # 1.1 cm away, not connected
    m = bc.step2c_continuations(bc.Model(segments=[iliac, femoral]), names)
    joined = [s for s in m.segments if getattr(s, "label", "").startswith("continuation")]
    assert len(joined) == 1
    assert m.log[-1]["joined"][0]["pair"] == "left external iliac artery -> left femoral artery"
    # already connected: nothing added
    m2 = bc.step2c_continuations(m, names)
    assert len(m2.segments) == len(m.segments)
