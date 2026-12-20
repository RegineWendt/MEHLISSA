"""Mirror right-side BP3D OBJ files to the left body side.

BP3D 4.0 builds its left-side *M files by mirroring at the median plane
x = 0 mm (checked: 22 vertex-exact pairs, all others with x centroids summing
to 0). The Anatomography download of the dural sinuses (version 4.3i) has
only right-side and midline files; this script creates the left side by the
same rule. Lateral = name starts with "right " or the whole mesh lies at
x < -5 mm. Midline files are copied unchanged.

Usage: python mirror_obj.py SRC_DIR OUT_DIR
"""
import glob, os, re, shutil, sys


def mirror(src_dir, out_dir, midline_mm=-5.0):
    """Copies the OBJ files and adds left-side mirror images of right-side meshes."""
    os.makedirs(out_dir, exist_ok=True)
    made = []
    for p in sorted(glob.glob(os.path.join(src_dir, "*.obj"))):
        shutil.copy(p, out_dir)
        lines = open(p, encoding="utf-8", errors="ignore").read().split("\n")
        name = next((l.split(":", 1)[1].strip() for l in lines if l.startswith("# English name")), "")
        xs = [float(l.split()[1]) for l in lines if l.startswith("v ")]
        if not (name.lower().startswith("right ") or (xs and max(xs) < midline_mm)):
            continue
        new = "Left " + (name[6:] if name.lower().startswith("right ") else name[0].lower() + name[1:])
        out = []
        for l in lines:
            if l.startswith("v "):
                x, y, z = l.split()[1:4]
                out.append(f"v {-float(x):.6g} {y} {z}")
            elif l.startswith("f "):            # mirroring flips the face orientation
                out.append("f " + " ".join(l.split()[1:][::-1]))
            elif l.startswith("# English name"):
                out.append(f"# English name : {new}")
            elif l.startswith("# Bounds"):
                out.append("# Bounds(mm): mirrored at x = 0")
            elif l.startswith("# File ID"):
                out.append(l + "M")
            else:
                out.append(l)
        out.insert(1, "# NOTE: mirror image of the right-side file at the BP3D median plane x = 0 mm "
                      "(same rule as the BP3D 4.0 *M files); created for MEHLISSA, not part of BodyParts3D")
        fid = os.path.basename(p).split("_")[0]
        fn = os.path.join(out_dir, f"{fid}M_mirror_{re.sub(r'[^A-Za-z0-9 ]', '', new)}.obj")
        open(fn, "w").write("\n".join(out))
        made.append((fid + "M", new))
    return made


if __name__ == "__main__":
    for m in mirror(sys.argv[1], sys.argv[2]):
        print(*m)
