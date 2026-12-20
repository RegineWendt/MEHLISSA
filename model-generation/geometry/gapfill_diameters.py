#!/usr/bin/env python3
"""Literature diameters for gap fills that stand in for vessels missing in
BodyParts3D.

A gap fill (build_circulation.GAP_FILLS) used to inherit the diameter of the
BP3D vessel it leads to. Where it replaces a named vessel that BP3D lacks,
that underestimates the missing trunk (e.g. the deep femoral artery: the
gap fill got the 1.7 mm of a branch of the lateral circumflex femoral
artery, so d^3 sent 0.1-0.6 % of the femoral flow there). Rule (Regine,
18.12.2026): if a literature value for the missing vessel exists, use it.

Values are adult (male where reported) means of the lumen diameter:
  internal carotid artery (cervical)  5.11 mm  Krejza et al., Stroke 37:1103
                                               (2006), ultrasound, men
  vertebral artery (V1/V2)            3.25 mm  Nemati et al., Cardiovasc
                                               Ultrasound 7:2 (2009), < 60 y
  deep femoral artery                 5.62 mm  CTA study, Acta Chir Belg
                                               123:509 (2023), PMID 35727119
  internal pudendal artery            2.4 mm   Selvaggi et al., J Plast Surg
                                               Hand Surg 56:63 (2022), CTA,
                                               men, at the take-off
  internal jugular vein (upper part)  6.0 mm   Lagana et al., Biosensors 12
                                               (2022): cross-section 28.7 mm^2
                                               -> equivalent diameter

Use as a step of build_circulation (apply) or on an existing model:
  gapfill_diameters.py model/vessels_closed_meta.csv
"""
import csv
import sys

# target named in the gap-fill label ("gap fill: A -> B") -> (missing
# vessel, diameter cm, source)
LITERATURE = {
    "internal carotid artery": ("internal carotid artery (cervical)", 0.511,
                                "Krejza 2006"),
    "vertebral artery": ("vertebral artery (V1/V2)", 0.325, "Nemati 2009"),
    "lateral circumflex femoral artery": ("deep femoral artery", 0.562,
                                          "Acta Chir Belg 2023"),
    "dorsal artery of penis": ("internal pudendal artery", 0.24,
                               "Selvaggi 2022"),
    "sigmoid sinus": ("internal jugular vein (upper part)", 0.60,
                      "Lagana 2022"),
}


def literature_diameter(label):
    """(diameter cm, source) for a gap-fill label, or None."""
    if not label.startswith("gap fill:") or "->" not in label:
        return None
    target = label.split("->", 1)[1].strip()
    for key, (_, d, src) in LITERATURE.items():
        if target.endswith(key):
            return d, src
    return None


def apply(segments):
    """build_circulation step: set literature diameters on gap fills."""
    changed = []
    for s in segments:
        if s.origin != "gapfill":
            continue
        hit = literature_diameter(getattr(s, "label", "") or "")
        if hit:
            changed.append((s.label, s.diameter_cm, hit[0]))
            s.diameter_cm = hit[0]
            s.diameter_source = "literature: " + hit[1]
    return changed


def patch_meta(path):
    """Replaces the diameters of gap fills in a meta file by literature values."""
    rows = list(csv.DictReader(open(path)))
    fields = list(rows[0].keys())
    n = 0
    for r in rows:
        if r["origin"] != "gapfill":
            continue
        hit = literature_diameter(r["label"])
        if hit:
            print(f"{r['ID']:>5} {r['diameter_cm']:>5} -> {hit[0]:.3g} cm  "
                  f"{r['label']}")
            # same rounding as build_circulation.write_model
            r["diameter_cm"] = f"{round(hit[0], 2):g}"
            r["diameter_source"] = "literature: " + hit[1]
            n += 1
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"{n} gap-fill segments set to literature diameters")


if __name__ == "__main__":
    patch_meta(sys.argv[1])
