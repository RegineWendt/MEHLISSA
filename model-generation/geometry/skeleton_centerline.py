"""Centre lines of vessel meshes by voxel skeletonisation.

The PCA centre line of bp3d_to_bvs.py slices a mesh along its main axis and
connects the slice centroids. That works for straight, unbranched tubes, but a
mesh that holds a branched tree (e.g. "right portal vein" with all its
segmental branches) or a strongly curved vessel (aortic arch) gives a zigzag
line, because one slice cuts several branches or the same tube twice.

Here the mesh is voxelised, the lumen is filled, and the volume is thinned to
a one-voxel-wide skeleton (Lee et al. 1994, skimage.morphology.skeletonize).
The skeleton is turned into a graph; short side spurs (surface noise) are
pruned, and every branch between two junctions/end points becomes its own
polyline. Branch polylines of one mesh share their junction points, so the
tree stays connected.

All coordinates here are BP3D millimetres.
"""
import numpy as np
from scipy import ndimage
from skimage.morphology import skeletonize

_OFFS = np.array([(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)
                  if (i, j, k) != (0, 0, 0)])


def _voxel_volume(mesh, pitch):
    """Filled boolean volume + transform (index -> mm).

    BP3D vessel meshes are mostly open tubes (no end caps, not watertight), so a
    plain 3-D hole filling leaves them hollow. Instead every 2-D slice along
    each of the three axes is hole-filled: a slice cut across a tube is a
    closed ring and gets filled; the union over the three axes fills tubes of
    any orientation.
    """
    vg = mesh.voxelized(pitch)
    surf = np.pad(vg.matrix, 2)
    surf = ndimage.binary_closing(surf, structure=np.ones((3, 3, 3)), iterations=1) | surf
    filled = surf.copy()
    for ax in range(3):
        sl = np.moveaxis(surf, ax, 0)
        fill_ax = np.stack([ndimage.binary_fill_holes(s) for s in sl])
        filled |= np.moveaxis(fill_ax, 0, ax)
    T = vg.transform.copy()
    T[:3, 3] -= 2 * T[:3, :3].sum(axis=1)  # account for the 2-voxel padding
    return filled, T


def _graph(skel):
    """Voxel indices of a skeleton and their 26-neighbours."""
    idx = np.argwhere(skel)
    lut = {tuple(p): n for n, p in enumerate(idx)}
    nbrs = [[] for _ in range(len(idx))]
    for n, p in enumerate(idx):
        for o in _OFFS:
            m = lut.get(tuple(p + o))
            if m is not None:
                nbrs[n].append(m)
    return idx, nbrs


def _branches(nbrs):
    """Split the skeleton graph into branches between nodes of degree != 2."""
    deg = np.array([len(x) for x in nbrs])
    special = set(np.where(deg != 2)[0])
    seen_edges, out = set(), []
    starts = list(special) or ([0] if len(nbrs) else [])
    for s in starts:
        for nb in nbrs[s]:
            if (s, nb) in seen_edges:
                continue
            path, prev, cur = [s], s, nb
            seen_edges.add((s, nb)); seen_edges.add((nb, s))
            while True:
                path.append(cur)
                if cur in special and cur != s or (cur == s and len(path) > 2):
                    break
                nxt = [x for x in nbrs[cur] if x != prev and (cur, x) not in seen_edges]
                if not nxt:
                    break
                prev, cur = cur, nxt[0]
                seen_edges.add((prev, cur)); seen_edges.add((cur, prev))
            out.append(path)
    return out


def _collapse_junctions(skel):
    """Thin 'junction blobs' (clusters of voxels with >2 neighbours) to one voxel each,
    so that branches meet in a single point."""
    idx, nbrs = _graph(skel)
    deg = np.array([len(x) for x in nbrs])
    jmask = np.zeros(skel.shape, bool)
    jmask[tuple(idx[deg > 2].T)] = True
    lab, n = ndimage.label(jmask, structure=np.ones((3, 3, 3)))
    if n == 0:
        return skel
    out = skel.copy()
    for k in range(1, n + 1):
        pts = np.argwhere(lab == k)
        if len(pts) < 2:
            continue
        keep = pts[np.argmin(((pts - pts.mean(0)) ** 2).sum(1))]
        for p in pts:
            if not (p == keep).all():
                out[tuple(p)] = False
        # reconnect the cluster's outer neighbours to the kept voxel by a straight voxel line
        ring = set()
        for p in pts:
            for o in _OFFS:
                q = tuple(p + o)
                if all(0 <= q[i] < skel.shape[i] for i in range(3)) and skel[q] and lab[q] != k:
                    ring.add(q)
        for q in ring:
            for t in np.linspace(0, 1, 2 * int(np.abs(np.array(q) - keep).max()) + 2):
                r = tuple(np.round(keep + t * (np.array(q) - keep)).astype(int))
                out[r] = True
    return out


def _extend_free_end(line, r_mm, step_back=3):
    """Thinning shortens a tube by about its radius at each open end; extend the
    free end along the local direction by that radius."""
    k = min(step_back, len(line) - 1)
    d = line[-1] - line[-1 - k]
    n = np.linalg.norm(d)
    if n < 1e-9 or r_mm <= 0:
        return line
    return np.vstack([line, line[-1] + d / n * r_mm])


def skeleton_polylines(mesh, pitch, prune_mm, min_component_mm=5.0):
    """Return a list of (polyline N x 3 in mm, radius_mm) following the mesh lumen.

    pitch             voxel edge length in mm
    prune_mm          side spurs that end freely and are shorter than this are removed
    min_component_mm  disconnected skeleton pieces shorter than this are dropped
    radius_mm         median distance of the branch's skeleton voxels to the lumen wall
    """
    vol, T = _voxel_volume(mesh, pitch)
    edt = ndimage.distance_transform_edt(vol) * pitch
    skel = skeletonize(vol).astype(bool)
    if skel.sum() < 2:
        return []
    # iterative spur pruning on the voxel graph
    for _ in range(10):
        idx, nbrs = _graph(skel)
        deg = np.array([len(x) for x in nbrs])
        removed = False
        for br in _branches(nbrs):
            a, b = br[0], br[-1]
            free = (deg[a] == 1) != (deg[b] == 1)  # exactly one end free -> spur
            if not free:
                continue
            L = np.linalg.norm(np.diff(idx[br], axis=0), axis=1).sum() * pitch
            if L < prune_mm:
                inner = br if deg[a] == 1 else br[::-1]
                for n in inner[:-1]:  # keep the junction voxel
                    skel[tuple(idx[n])] = False
                removed = True
        if not removed:
            break
    skel = _collapse_junctions(skel)
    skel = skeletonize(skel).astype(bool)
    idx, nbrs = _graph(skel)
    deg = np.array([len(x) for x in nbrs])
    # drop tiny components
    lab, n = ndimage.label(skel, structure=np.ones((3, 3, 3)))
    sizes = ndimage.sum(skel, lab, range(1, n + 1)) * pitch
    small = {k + 1 for k, s in enumerate(sizes) if s < min_component_mm}
    out = []
    for br in _branches(nbrs):
        if lab[tuple(idx[br[0]])] in small or len(br) < 2:
            continue
        vox = idx[br]
        r = float(np.median(edt[tuple(vox.T)]))
        pts = (np.c_[vox.astype(float), np.ones(len(vox))] @ T.T)[:, :3]
        if deg[br[-1]] == 1:
            pts = _extend_free_end(pts, edt[tuple(vox[-1])])
        if deg[br[0]] == 1:
            pts = _extend_free_end(pts[::-1], edt[tuple(vox[0])])[::-1]
        out.append((pts, r))
    return out


def auto_pitch(mesh, base_mm=0.5, max_cells=2e7):
    """0.5 mm voxels, coarser only if the bounding box would exceed max_cells."""
    return max(base_mm, float(np.prod(mesh.extents) / max_cells) ** (1 / 3))


def skeleton_for_file(path, cache_dir=None):
    """skeleton_polylines() for one OBJ file with default parameters, optionally
    cached as <cache_dir>/<basename>.pkl (the skeleton takes seconds per mesh)."""
    import os
    import pickle
    import trimesh
    cache = os.path.join(cache_dir, os.path.basename(path) + ".pkl") if cache_dir else None
    if cache and os.path.exists(cache):
        with open(cache, "rb") as f:
            return pickle.load(f)
    mesh = trimesh.load(path, force="mesh")
    pitch = auto_pitch(mesh)
    lines = skeleton_polylines(mesh, pitch, prune_mm=max(5.0, 4 * pitch))
    if cache:
        with open(cache, "wb") as f:
            pickle.dump(lines, f)
    return lines


def _work(args):
    """Worker: skeleton of one file (errors are reported, not raised)."""
    import time
    path, cache_dir = args
    t = time.time()
    try:
        n = len(skeleton_for_file(path, cache_dir))
        return path, n, time.time() - t, ""
    except Exception as e:  # report, the converter falls back to PCA
        return path, 0, time.time() - t, repr(e)


if __name__ == "__main__":
    # precompute the cache in parallel: python skeleton_centerline.py OBJ_DIR CACHE_DIR [N_PROCS]
    import glob
    import os
    import sys
    from multiprocessing import Pool
    obj_dir, cache_dir = sys.argv[1], sys.argv[2]
    nproc = int(sys.argv[3]) if len(sys.argv) > 3 else os.cpu_count()
    os.makedirs(cache_dir, exist_ok=True)
    files = sorted(glob.glob(os.path.join(obj_dir, "**", "*.obj"), recursive=True))
    with Pool(nproc) as pool:
        for path, n, dt, err in pool.imap_unordered(_work, [(f, cache_dir) for f in files]):
            print(f"{os.path.basename(path)}\t{n}\t{dt:.1f}\t{err}", flush=True)
