#!/usr/bin/env python3
"""Export organ geometry (centroid, bounding box, surface area, point cloud)
from all BodyParts3D OBJ files, grouped into organs by the name in the OBJ header.

The converter (bp3d_to_bvs.py --organs) only finds organs whose IS-A compound
name matches exactly; liver, heart, brain, lungs and intestine are missed that
way because BP3D stores them only as parts (e.g. "Hepatovenous segment IV",
"Wall of left atrium", "Proximal part of jejunum"). This script works on the
part names instead and groups them with ORGAN_RULES.

Coordinates use the same transform as bp3d_to_bvs.py (cm, origin at the heart,
x lateral (+ = left), y cranial, z anterior).

Outputs (prefix --out):
  <out>_organs.csv        one row per organ
  <out>_organ_parts.csv   one row per OBJ file used, with its organ
  <out>_organ_points.csv  area-weighted surface samples per organ
  <out>_unassigned.txt    OBJ names that are neither vessel, musculoskeletal
                          nor assigned to an organ (for manual review)
"""
import argparse
import csv
import glob
import os
import re

import numpy as np

from bp3d_to_bvs import to_bvs, obj_header_name

DEFAULT_ORIGIN_MM = [11.92482294, -118.03038287, 1229.78875151]

# (organ, system, regex on lower-case OBJ header name). First match wins.
ORGAN_RULES = [
    # liver: BP3D has no whole-liver mesh; the parenchyma is split into
    # Couinaud segments ("hepatovenous segment II-IX", FMA) + caudate lobe.
    ("liver", "digestive", r"^hepatovenous segment|^caudate lobe of liver$"),
    ("gallbladder", "digestive", r"^gallbladder$"),
    ("pancreas", "digestive", r"^pancreas$|^parenchyma of pancreas$"),
    ("spleen", "lymphatic", r"^spleen$"),
    ("stomach", "digestive", r"^stomach$"),
    ("esophagus", "digestive", r"^esophagus$"),
    ("duodenum", "digestive", r"^duodenum$"),
    ("jejunum", "digestive", r"part of jejunum$"),
    ("ileum", "digestive", r"part of ileum$|^ileocecal junction$"),
    ("appendix", "digestive", r"^appendix$"),
    ("colon", "digestive", r"^(ascending|transverse|descending|sigmoid) colon$|^cecum$|^caecum$"),
    ("rectum", "digestive", r"^rectum$"),
    ("tongue", "digestive", r"^tongue$"),
    ("salivary glands", "digestive", r"(sublingual|submandibular|parotid) gland$"),
    # heart: walls, cavities, valves, papillary muscles
    ("heart", "cardiovascular", r"^wall of (left |right )?(atrium|ventricle)$|^cavity of (left|right) (atrium|ventricle)$"
                                r"|(cusp|leaflet) of (aortic|pulmonary|mitral|tricuspid) valve$|papillary muscle"),
    # lungs: BP3D 4.0 has no lung parenchyma, only bronchial trees
    ("trachea", "respiratory", r"^trachea$"),
    ("bronchial tree left", "respiratory", r"^left .*bronch|lingular bronchial tree$"),
    ("bronchial tree right", "respiratory", r"^right .*bronch|^(lateral|medial) segmental bronchial tree$"),
    ("kidney left", "urinary", r"^left kidney$"),
    ("kidney right", "urinary", r"^right kidney$"),
    ("ureter left", "urinary", r"^left ureter$"),
    ("ureter right", "urinary", r"^right ureter$"),
    ("urinary bladder", "urinary", r"^urinary bladder$"),
    ("urethra", "urinary", r"^urethra$"),
    ("adrenal gland left", "endocrine", r"^left adrenal gland$"),
    ("adrenal gland right", "endocrine", r"^right adrenal gland$"),
    ("thymus", "lymphatic", r"lobe of thymus$"),
    ("pituitary gland", "endocrine", r"^pituitary gland$"),
    ("pineal body", "endocrine", r"^pineal body$"),
    ("prostate", "genital", r"^prostate$"),
    ("testis left", "genital", r"^left testis$|^left epididymis$"),
    ("testis right", "genital", r"^right testis$|^right epididymis$"),
    ("seminal vesicles", "genital", r"seminal vesicle$"),
    ("penis", "genital", r"of penis$|^glans penis$"),
    # brain
    ("cerebellum", "nervous", r"^cerebellum$"),
    ("brainstem", "nervous", r"^midbrain$|^pons$|^medulla oblongata$|peduncle of midbrain|colliculus$"),
    ("cerebrum", "nervous", r"cerebral hemisphere|gyrus$|lobe$|lobule$|^(left |right )?insula$|corpus callosum"
                            r"|thalamus$|hypothalamus|caudate nucleus|putamen|globus pallidus|amygdala|hippocampus"
                            r"|geniculate body|fornix|commissure|septum of telencephalon|mammillary body|tuber cinereum"
                            r"|habenula|lamina terminalis|stria (medullaris|terminalis)"),
    ("eye left", "sensory", r"left (eyeball|cornea|lens|iris|sclera|choroid|vitreous body|retina|corona ciliaris)"),
    ("eye right", "sensory", r"right (eyeball|cornea|lens|iris|sclera|choroid|vitreous body|retina|corona ciliaris)"),
    ("diaphragm", "muscular", r"^diaphragm$"),
    ("skin", "integument", r"^skin$"),
]

# names skipped silently (vessels, skeleton, muscles, nerves, connective tissue)
SKIP = re.compile(
    r"arter|vein|venous|sinus|aorta|trunk|vena|bone|vertebra|\brib\b|muscle|nerve|ligament|tendon|cartilage|phalanx"
    r"|carpal|tarsal|skull|femur|tibia|fibula|humerus|radius|ulna|scapula|clavicle|sternum|pelvi|sacrum|coccyx"
    r"|patella|mandible|maxilla|tooth|fascia|retinaculum|aponeurosis|ganglion|plexus|ramus|branch|tributary|duct"
    r"|meniscus|lymph|joint|capsule|bursa|disc|process|condyle|fossa|ossicle|arch"
)


def load_obj(path):
    """Vertices and triangles of an OBJ file."""
    v, f = [], []
    with open(path, errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                v.append([float(t) for t in line.split()[1:4]])
            elif line.startswith("f "):
                f.append([int(t.split("/")[0]) - 1 for t in line.split()[1:4]])
    return np.array(v, float), np.array(f, int).reshape(-1, 3)


def organ_of(name):
    n = name.lower().strip()
    for organ, system, rx in ORGAN_RULES:
        if re.search(rx, n):
            return organ, system
    return None, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("obj_dir")
    ap.add_argument("--out", default="organs_all")
    ap.add_argument("--origin-mm", nargs=3, type=float, default=DEFAULT_ORIGIN_MM)
    ap.add_argument("--points", type=int, default=400, help="surface samples per organ")
    a = ap.parse_args()
    origin = np.array(a.origin_mm)
    rng = np.random.default_rng(0)

    groups, parts, unassigned = {}, [], []
    for path in sorted(glob.glob(os.path.join(a.obj_dir, "*.obj"))):
        name = obj_header_name(path) or ""
        organ, system = organ_of(name)
        if organ is None:
            if name and not SKIP.search(name.lower()):
                unassigned.append(f"{os.path.basename(path)}|{name}")
            continue
        v, f = load_obj(path)
        if not len(v):
            continue
        v = to_bvs(v, origin)
        tri = v[f]
        area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
        g = groups.setdefault(organ, {"system": system, "files": [], "verts": [], "tri": [], "area": []})
        g["files"].append(os.path.basename(path)[:-4])
        g["verts"].append(tri.reshape(-1, 3))  # only vertices used by faces
        g["tri"].append(tri)
        g["area"].append(area)
        parts.append([organ, os.path.basename(path)[:-4], name, *np.round((tri.mean(1) * area[:, None]).sum(0) / area.sum(), 2),
                      round(area.sum(), 1)])

    rows, pts = [], []
    for organ, g in groups.items():
        v = np.vstack(g["verts"])
        tri = np.vstack(g["tri"])
        area = np.concatenate(g["area"])
        c = (tri.mean(1) * area[:, None]).sum(0) / area.sum()  # area-weighted surface centroid
        rows.append([organ, g["system"], len(g["files"]), *np.round(c, 2), *np.round(v.min(0), 2),
                     *np.round(v.max(0), 2), round(area.sum(), 1), " ".join(g["files"])])
        # area-weighted random points on the surface
        k = rng.choice(len(tri), a.points, p=area / area.sum())
        r1, r2 = rng.random(a.points), rng.random(a.points)
        s = np.sqrt(r1)
        p = (1 - s)[:, None] * tri[k, 0] + (s * (1 - r2))[:, None] * tri[k, 1] + (s * r2)[:, None] * tri[k, 2]
        pts += [[organ, *np.round(q, 2)] for q in p]

    rows.sort(key=lambda r: (r[1], r[0]))
    with open(a.out + "_organs.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "system", "n_files", "cx", "cy", "cz", "minx", "miny", "minz", "maxx", "maxy", "maxz",
                    "surface_cm2", "bp3d_files"])
        w.writerows(rows)
    with open(a.out + "_organ_parts.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["organ", "bp3d_file", "obj_name", "cx", "cy", "cz", "surface_cm2"])
        w.writerows(sorted(parts))
    with open(a.out + "_organ_points.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "x", "y", "z"])
        w.writerows(pts)
    with open(a.out + "_unassigned.txt", "w") as fh:
        fh.write("\n".join(unassigned) + "\n")
    print(f"{len(rows)} organs from {len(parts)} OBJ files; {len(unassigned)} unassigned names -> {a.out}_*")


if __name__ == "__main__":
    main()
