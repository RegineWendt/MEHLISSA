import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "geometry"))

import gapfill_diameters as gd  # noqa: E402


def test_literature_diameter_matches_target_only():
    hit = gd.literature_diameter(
        "gap fill: femoral artery -> lateral circumflex femoral artery")
    assert hit == (0.562, "Acta Chir Belg 2023")
    # a BP3D vessel with the same name is not a gap fill
    assert gd.literature_diameter("lateral circumflex femoral artery") is None
    # source name must not trigger the rule
    assert gd.literature_diameter(
        "gap fill: internal carotid artery -> carotid siphon") is None


def test_apply_sets_source():
    class S:
        origin = "gapfill"
        label = "gap fill: subclavian artery -> vertebral artery"
        diameter_cm = 0.30
    s = S()
    changed = gd.apply([s])
    assert s.diameter_cm == 0.325
    assert s.diameter_source == "literature: Nemati 2009"
    assert changed == [(S.label, 0.30, 0.325)]
