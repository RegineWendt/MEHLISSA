"""Tests for make_transitions.py on small synthetic models."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "hemodynamics"))
import make_transitions as mt  # noqa: E402


def write_model(tmp_path, vessels, diameters):
    v = tmp_path / "v.csv"
    m = tmp_path / "m.csv"
    v.write_text("".join(f"{i},{k},{a},{b},{c},{d},{e},{f},0,\n"
                         for i, k, (a, b, c), (d, e, f) in vessels))
    m.write_text("ID,diameter_cm\n" + "".join(
        f"{i},{'' if d is None else d}\n" for i, d in diameters.items()))
    return str(v), str(m)


def test_murray_split_and_kind2_diameter(tmp_path):
    # 1 -> {2, 3}; 3 is a capillary transition (Kind 2) into vein 4.
    vessels = [(1, 0, (0, 0, 0), (1, 0, 0)),
               (2, 0, (1, 0, 0), (2, 0, 0)),
               (3, 2, (1, 0, 0), (1, 1, 0)),
               (4, 1, (1, 1, 0), (0, 0, 0)),
               (5, 2, (2, 0, 0), (0, 0, 0))]
    diam = {1: 0.4, 2: 0.4, 3: None, 4: 0.2, 5: None}
    v, m = write_model(tmp_path, vessels, diam)
    starts, ends, _, d = mt.read_model(v, m)
    succ = mt.successors(starts, ends)
    assert succ[1] == [2, 3]
    filled = mt.fill_kind2_diameters(starts, ends, d)
    assert filled[3] == 0.2          # min(feeding 0.4, receiving 0.2)
    rows = mt.transitions(succ, filled, 3)
    p = {to: pr for _, to, pr in rows}
    assert abs(p[2] - 0.4**3 / (0.4**3 + 0.2**3)) < 1e-12
    assert abs(sum(p.values()) - 1) < 1e-12
    rows2 = mt.transitions(succ, filled, 2)
    assert abs(rows2[0][2] - 0.8) < 1e-12   # 0.16 / (0.16 + 0.04)


def test_file_sums_to_one(tmp_path):
    vessels = [(1, 0, (0, 0, 0), (1, 0, 0))] + [
        (i, 0, (1, 0, 0), (2, i, 0)) for i in range(2, 9)]
    vessels += [(i + 10, 1, (2, i, 0), (0, 0, 0)) for i in range(2, 9)]
    diam = {i: 0.1 * i for i in range(1, 9)}
    diam.update({i + 10: 0.1 for i in range(2, 9)})
    v, m = write_model(tmp_path, vessels, diam)
    out = tmp_path / "t.csv"
    mt.main([v, m, "-o", str(out)])
    lines = out.read_text().splitlines()
    assert lines[0] == "from_id,to_id,probability"
    assert abs(sum(float(x.split(",")[2]) for x in lines[1:]) - 1) < 1e-9


def test_hybrid_reaches_region_targets(tmp_path):
    # aorta 1 -> {2 (head), 3 (kidney)} -> capillaries 4, 5 -> vein 6 -> 1
    vessels = [(1, 0, (0, 0, 0), (1, 0, 0)),
               (2, 0, (1, 0, 0), (2, 1, 0)),
               (3, 0, (1, 0, 0), (2, -1, 0)),
               (4, 2, (2, 1, 0), (3, 0, 0)),
               (5, 2, (2, -1, 0), (3, 0, 0)),
               (6, 1, (3, 0, 0), (0, 0, 0))]
    v = tmp_path / "v.csv"
    v.write_text("".join(f"{i},{k},{a},{b},{c},{d},{e},{f},0,\n"
                         for i, k, (a, b, c), (d, e, f) in vessels))
    m = tmp_path / "m.csv"
    m.write_text("ID,origin,circuit,diameter_cm,label\n"
                 "1,bp3d,systemic,1.0,\n2,bp3d,systemic,0.5,\n"
                 "3,bp3d,systemic,0.25,\n"
                 "4,capillary,capillary,,capillary transition: head/neck\n"
                 "5,capillary,capillary,,capillary transition: kidney L\n"
                 "6,bp3d,systemic,1.0,\n")
    t = tmp_path / "targets.csv"
    t.write_text("group,share_percent\nhead/neck,25\nkidneys,75\n")
    out = tmp_path / "t.csv"
    mt.main([str(v), str(m), "--region-targets", str(t), "-o", str(out)])
    p = {int(x.split(",")[1]): float(x.split(",")[2])
         for x in out.read_text().splitlines()[1:]}
    assert abs(p[2] - 0.25) < 1e-9 and abs(p[3] - 0.75) < 1e-9
