#!/usr/bin/env python3
"""
Build a closed circulation graph from the BP3D vessel CSV (output of bp3d_to_bvs.py).

The converter produces straight segments per vessel mesh whose end points are
merged across meshes within a fixed tolerance. That model is not a closed
circulation: arteries and veins share nodes, many branches end next to (but
not on) their parent vessel, and there is no transition from arteries to veins.
This script turns it into a directed graph step by step. Each step is a
separate function so that intermediate results can be inspected:

  Step 1 (clean):  one node set per vessel kind and circuit (arteries and veins
                   never share a node, nor do vessels of the pulmonary, portal
                   and systemic circuits),
                   exact duplicate segments removed, meshes that only represent
                   a *set* of vessels removed.
  Step 2 (gaps):   open vessel ends are connected to the nearest point of a
                   vessel of the same group in another connected component, if
                   it is closer than a tolerance (default 1.5 cm). The target
                   point may be a node or lie inside a segment (side branch);
                   in the latter case the segment is split. Bridges are added
                   greedily, shortest first, and only between different
                   components, so no new cycles are created.
  Step 3 (heart, direction): small islands are attached from any node (not
                   only open ends) if closer than the tolerance; explicitly
                   listed anatomical gap fills are added (vessel segments that
                   are missing in BP3D); the heart is inserted as pump nodes
                   (right heart: caval veins and coronary sinus -> pulmonary
                   trunk, left heart: pulmonary veins -> ascending aorta);
                   remaining islands are removed; every segment is oriented
                   in flow direction by shortest-path distance from the heart.
  Step 4 (capillary hubs): every arterial end (node without outflow) and every
                   venous start (node without inflow) is assigned to one of 25
                   regions (organs where the vessels allow it, otherwise body
                   regions), by vessel name first and position second. Each
                   region becomes one hub as in the old model: a Kind 2
                   segment from the collector of its arterial ends to the
                   collector of its venous starts, plus Kind 2 connector
                   segments. Finally the directed graph is checked for strong
                   connectivity (every segment lies on a closed loop through
                   the heart).

Input:  vessels.csv       ID,Kind,x_start,y_start,z_start,x_end,y_end,z_end (cm)
        vessels_meta.csv  ID,bp3d_file,diameter_cm
        isa_element_parts.txt (BP3D, maps concept names to element files)
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np
import networkx as nx

ARTERY, VEIN, ORGAN = 0, 1, 2
KIND_NAME = {ARTERY: "artery", VEIN: "vein", ORGAN: "organ"}

# Coordinates in vessels.csv are rounded to 2 decimals (0.1 mm); two end points
# with identical rounded coordinates are the same node.
COORD_DECIMALS = 2


@dataclass
class Segment:
    sid: int                 # ID in the input CSV (kept for traceability)
    kind: int
    start: np.ndarray        # cm
    end: np.ndarray          # cm
    bp3d_file: str = ""
    diameter_cm: float = float("nan")
    origin: str = "bp3d"     # bp3d | bridge | heart | hub (later steps)
    circuit: str = "systemic"  # systemic | pulmonary | portal | heart | hub
    keys: tuple = None         # explicit (start node, end node) for heart/hub segments

    @property
    def length(self) -> float:
        return float(np.linalg.norm(self.end - self.start))


@dataclass
class Model:
    segments: list
    removed: dict = field(default_factory=dict)   # reason -> list of Segment
    log: list = field(default_factory=list)


# --------------------------------------------------------------------------- I/O

def read_segments(vessels_csv, meta_csv=None):
    """Segments of a vessel CSV, with BP3D file and diameter from the meta file."""
    meta = {}
    if meta_csv:
        with open(meta_csv, newline="") as f:
            for r in csv.DictReader(f):
                meta[int(r["ID"])] = (r["bp3d_file"], float(r["diameter_cm"]))
    segs = []
    with open(vessels_csv, newline="") as f:
        for r in csv.reader(f):
            if not r or not r[0].strip():
                continue
            v = [float(x) for x in r[2:8]]
            sid = int(r[0])
            fid, diam = meta.get(sid, ("", float("nan")))
            segs.append(Segment(sid, int(r[1]), np.array(v[:3]), np.array(v[3:]), fid, diam))
    return segs


def read_extra(vessels_csv, meta_csv, report_csv, sid_offset):
    """Segments of an additional converter run (e.g. brain veins from another
    data version) and the names of their files from the converter report."""
    segs = read_segments(vessels_csv, meta_csv)
    for s in segs:
        s.sid += sid_offset
    names = {}
    with open(report_csv, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            names[r["bp3d_file"]] = [n.strip() for n in r["name"].lower().split("|") if n.strip()]
    return segs, names


def read_element_names(element_parts_txt):
    """BP3D isa_element_parts.txt: concept id <TAB> concept name <TAB> element file id.
    Returns {file id: [concept names]}."""
    names = defaultdict(list)
    with open(element_parts_txt, encoding="utf-8", errors="ignore") as f:
        for r in csv.reader(f, delimiter="\t"):
            if len(r) >= 3 and r[2].startswith("FJ"):
                names[r[2].strip()].append(r[1].strip().lower())
    return dict(names)


# ------------------------------------------------------------------ graph helpers

def node_key(seg, p):
    """Node identity of end point p of segment seg. Kind and circuit are part
    of the key, so an artery and a vein end point at the same coordinates (or a
    pulmonary and a systemic artery) become two different nodes. In the
    converter output such points coincide because end points were merged
    regardless of vessel type."""
    return (seg.kind, seg.circuit, *np.round(p, COORD_DECIMALS).tolist())


def seg_keys(seg):
    """Graph nodes of a segment. Heart and hub segments connect nodes of
    different groups and therefore carry their node keys explicitly."""
    if seg.keys is not None:
        return seg.keys
    return node_key(seg, seg.start), node_key(seg, seg.end)


def group_name(node):
    return f"{node[1]} {KIND_NAME[node[0]]}"


def to_graph(segments):
    """Undirected multigraph, one edge per segment (edge key = segment index)."""
    g = nx.MultiGraph()
    for i, s in enumerate(segments):
        a, b = seg_keys(s)
        g.add_edge(a, b, key=i, kind=s.kind, length=s.length)
    return g


def metrics(segments):
    """Key figures reported after each step."""
    g = to_graph(segments)
    comps = sorted(nx.connected_components(g), key=len, reverse=True)
    deg = Counter(dict(g.degree()).values())
    length = defaultdict(float)
    for s in segments:
        length[f"{s.circuit} {KIND_NAME[s.kind]}"] += s.length
    by_kind = {}
    for grp in sorted({group_name(n) for n in g}):
        sub = g.subgraph([n for n in g if group_name(n) == grp])
        by_kind[grp] = nx.number_connected_components(sub)
    return {
        "segments": len(segments),
        "nodes": g.number_of_nodes(),
        "components": len(comps),
        "largest_component_nodes": len(comps[0]) if comps else 0,
        "components_per_group": by_kind,
        "open_ends": deg.get(1, 0),
        "length_m": {k: round(v / 100, 2) for k, v in sorted(length.items())},
        "length_total_m": round(sum(length.values()) / 100, 2),
    }


# -------------------------------------------------------------- step 1: clean

def is_set_mesh(names):
    """True if a mesh is only described as a set of vessels (e.g. 'set of
    perforating veins'). The PCA centre line of such a mesh runs through several
    separate tubes and does not represent a vessel. A mesh that also carries the
    name of a single vessel (e.g. 'lumbar artery') is kept."""
    single = [n for n in names
              if not n.startswith("set of")
              and any(k in n for k in ("artery", "aorta", "vein", "vena", "sinus", "trunk"))
              and n not in ("artery", "vein", "systemic artery", "systemic vein")]
    return any(n.startswith("set of") for n in names) and not single


def is_pulmonary(names):
    """Pulmonary circuit: pulmonary trunk, pulmonary arteries and veins and their
    lobar/segmental branches, which BP3D names '... pulmonary artery/vein'.
    Bronchial vessels belong to the systemic circuit and do not match."""
    return any("pulmonary" in n for n in names)


def circuit_of(kind, names):
    """'pulmonary', 'portal' (hepatic portal vein and tributaries, veins only) or
    'systemic'. Must match circuit_of() in bp3d_to_bvs.py."""
    if is_pulmonary(names):
        return "pulmonary"
    if kind == VEIN and any("portal" in n for n in names):
        return "portal"
    return "systemic"


# Meshes that duplicate other meshes of the same vessel (same lumen). Keeping
# both creates parallel paths; branches then attach to one copy only.
REDUNDANT_FILES = {
    # 'descending aorta' covers the same lumen as 'descending thoracic aorta'
    # (FJ1931) + 'abdominal aorta' (FJ1932), which carry the specific names.
    "FJ3427": "duplicate of FJ1931 + FJ1932 (descending thoracic + abdominal aorta)",
}


def step1_clean(segments, element_names, keep_set_meshes=True):
    """Separate node sets per kind and circuit, drop exact duplicates and redundant
    meshes. Set meshes ('set of anterior intercostal veins', ...) are kept by
    default: the skeleton centre line splits them into one polyline per tube.
    With PCA centre lines (one line through several tubes) drop them
    (keep_set_meshes=False)."""
    for s in segments:
        s.circuit = circuit_of(s.kind, element_names.get(s.bp3d_file, []))
    model = Model(segments=[])
    removed = defaultdict(list)

    set_files = {f for f in {s.bp3d_file for s in segments}
                 if f and is_set_mesh(element_names.get(f, []))}
    seen = set()
    for s in segments:
        if s.bp3d_file in set_files and not keep_set_meshes:
            removed["set_mesh"].append(s)
            continue
        if s.bp3d_file in REDUNDANT_FILES:
            removed["redundant_mesh"].append(s)
            continue
        a, b = node_key(s, s.start), node_key(s, s.end)
        if a == b:
            removed["zero_length"].append(s)
            continue
        # Same kind and same (unordered) end nodes -> duplicate. Direction is
        # not meaningful yet, it is assigned in step 3.
        k = tuple(sorted([a, b]))
        if k in seen:
            removed["duplicate"].append(s)
            continue
        seen.add(k)
        model.segments.append(s)
    model.removed = dict(removed)
    model.log.append({"step": 1, "set_files": sorted(set_files),
                      "removed": {k: len(v) for k, v in removed.items()}})
    return model


def shared_av_nodes(segments):
    """Number of coordinates used by both an artery and a vein end point."""
    kinds = defaultdict(set)
    for s in segments:
        for p in (s.start, s.end):
            kinds[tuple(np.round(p, COORD_DECIMALS))].add(s.kind)
    return sum(1 for v in kinds.values() if ARTERY in v and VEIN in v)


# -------------------------------------------------------------- step 2: gaps

def _closest_on_segments(p, A, B):
    """Closest point to p on each segment A[i]-B[i]; returns (dist, t, q)."""
    d = B - A
    t = np.clip(((p - A) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0.0, 1.0)
    q = A + t[:, None] * d
    return np.linalg.norm(q - p, axis=1), t, q


def step2_close_gaps(model, tol_cm=1.5, end_tol_cm=0.1, any_node_max_nodes=0):
    """Bridge gaps between connected components of the same vessel group.

    Repeatedly takes the globally shortest admissible link from an open end
    (node of degree 1) to a segment of another component of the same group
    and adds it, until no link shorter than tol_cm remains.

    If the closest point lies within end_tol_cm of an end of the target
    segment, the link goes to that node. Otherwise the target segment is split
    at that point (side branch). Links shorter than end_tol_cm are not added
    as segments; the open end is moved onto the target point instead, to
    avoid near-zero-length segments.
    """
    segs = list(model.segments)
    bridges, splits, moved = [], 0, 0
    while True:
        g = to_graph(segs)
        comp, csize = {}, {}
        for ci, c in enumerate(nx.connected_components(g)):
            csize[ci] = len(c)
            for n in c:
                comp[n] = ci
        A = np.array([s.start for s in segs])
        B = np.array([s.end for s in segs])
        grp = np.array([f"{s.kind}{s.circuit}" for s in segs])
        segcomp = np.array([comp[node_key(s, s.start)] for s in segs])
        best = None
        for n, deg in g.degree():
            if deg != 1 and csize[comp[n]] > any_node_max_nodes:
                continue
            i = next(iter(g.edges(n, keys=True)))[2]          # segment of the open end
            s = segs[i]
            p = np.array(n[2:], float)
            mask = (grp == f"{s.kind}{s.circuit}") & (segcomp != comp[n])
            if not mask.any():
                continue
            idx = np.where(mask)[0]
            dist, t, q = _closest_on_segments(p, A[idx], B[idx])
            k = int(np.argmin(dist))
            if dist[k] <= tol_cm and (best is None or dist[k] < best[0]):
                best = (dist[k], i, p, idx[k], t[k], q[k])
        if best is None:
            break
        d, i, p, j, t, q = best
        tgt = segs[j]
        seglen = tgt.length
        if t * seglen <= end_tol_cm:
            q, kind_t = tgt.start.copy(), "node"
        elif (1 - t) * seglen <= end_tol_cm:
            q, kind_t = tgt.end.copy(), "node"
        else:
            kind_t = "segment"
            a = Segment(tgt.sid, tgt.kind, tgt.start.copy(), q.copy(), tgt.bp3d_file,
                        tgt.diameter_cm, tgt.origin, tgt.circuit)
            b = Segment(tgt.sid, tgt.kind, q.copy(), tgt.end.copy(), tgt.bp3d_file,
                        tgt.diameter_cm, tgt.origin, tgt.circuit)
            segs[j] = a
            segs.append(b)
            splits += 1
        src = segs[i]
        d = float(np.linalg.norm(q - p))
        if d < end_tol_cm and g.degree(node_key(src, p)) == 1:
            # move the open end onto the target point instead of a tiny bridge
            if node_key(src, src.start) == node_key(src, p):
                src.start = q.copy()
            else:
                src.end = q.copy()
            moved += 1
            bridges.append({"from": p, "to": q, "length_cm": d, "target": kind_t,
                            "mode": "moved", "kind": src.kind, "circuit": src.circuit,
                            "from_file": src.bp3d_file, "to_file": tgt.bp3d_file})
            continue
        br = Segment(0, src.kind, p.copy(), q.copy(), "", src.diameter_cm, "bridge", src.circuit)
        segs.append(br)
        bridges.append({"from": p, "to": q, "length_cm": d, "target": kind_t,
                        "mode": "bridge", "kind": src.kind, "circuit": src.circuit,
                        "from_file": src.bp3d_file, "to_file": tgt.bp3d_file})
    out = Model(segments=segs, removed=model.removed, log=list(model.log))
    out.bridges = getattr(model, "bridges", []) + bridges
    out.log.append({"step": 2 if not any_node_max_nodes else "3a", "tol_cm": tol_cm, "links": len(bridges),
                    "bridge_segments": sum(b["mode"] == "bridge" for b in bridges),
                    "moved_ends": moved, "split_segments": splits,
                    "to_segment_interior": sum(b["target"] == "segment" for b in bridges),
                    "bridge_length_cm": round(sum(b["length_cm"] for b in bridges), 1)})
    return out


def step2b_lumen_joins(model, min_radius_cm=0.15, end_tol_cm=0.1):
    """Join vessel ends that lie inside the lumen of another vessel of the same group.

    A vessel whose end point lies within the radius of another vessel's centre
    line branches from (or drains into) that vessel. Step 2 only bridges gaps
    between different components, so such ends stay unconnected when both
    vessels already belong to one component through some other route (e.g.
    the left coronary artery trunk ending inside the ascending aorta). The end
    is joined to the closest point of that vessel unless the two are already
    connected near this point (graph distance <= 2 * radius + gap + 1 cm).
    """
    segs = list(model.segments)
    joins = []
    files = defaultdict(list)
    for i, s in enumerate(segs):
        if s.origin == "bp3d" and s.bp3d_file:
            files[s.bp3d_file].append(i)
    cand = []
    for f, ix in files.items():
        cnt = defaultdict(int)
        for i in ix:
            cnt[node_key(segs[i], segs[i].start)] += 1
            cnt[node_key(segs[i], segs[i].end)] += 1
        for k, c in cnt.items():
            if c == 1:
                cand.append((f, k))
    for f, k in cand:
        g = to_graph(segs)
        p = np.array(k[2:], float)
        idx = [j for j, t in enumerate(segs) if t.origin == "bp3d" and t.bp3d_file and t.bp3d_file != f
               and t.kind == k[0] and t.circuit == k[1]]
        if not idx:
            continue
        A = np.array([segs[j].start for j in idx]); B = np.array([segs[j].end for j in idx])
        r = np.array([max(segs[j].diameter_cm / 2 if np.isfinite(segs[j].diameter_cm) else 0, min_radius_cm)
                      for j in idx])
        d, t, q = _closest_on_segments(p, A, B)
        m = int(np.argmin(d - r))
        if d[m] >= r[m]:
            continue
        j = idx[m]
        tgt = segs[j]
        ka, kb = node_key(tgt, tgt.start), node_key(tgt, tgt.end)
        cutoff = 2 * r[m] + d[m] + 1.0
        dist = nx.single_source_dijkstra_path_length(g, k, cutoff=cutoff, weight="length")
        if ka in dist or kb in dist:
            continue          # already connected locally
        qq, seglen = q[m], tgt.length
        if t[m] * seglen <= end_tol_cm:
            qq = tgt.start.copy()
        elif (1 - t[m]) * seglen <= end_tol_cm:
            qq = tgt.end.copy()
        else:
            segs[j] = Segment(tgt.sid, tgt.kind, tgt.start.copy(), qq.copy(), tgt.bp3d_file,
                              tgt.diameter_cm, tgt.origin, tgt.circuit)
            segs.append(Segment(tgt.sid, tgt.kind, qq.copy(), tgt.end.copy(), tgt.bp3d_file,
                                tgt.diameter_cm, tgt.origin, tgt.circuit))
        src_d = next(segs[i].diameter_cm for i in files[f])
        if np.linalg.norm(qq - p) * 1.0 >= 10 ** -COORD_DECIMALS:
            br = Segment(0, k[0], p.copy(), np.array(qq, float), "", src_d, "bridge", k[1])
            br.label = f"lumen join: {f} -> {tgt.bp3d_file}"
            segs.append(br)
        joins.append({"from_file": f, "to_file": tgt.bp3d_file, "length_cm": round(float(d[m]), 2),
                      "target_radius_cm": round(float(r[m]), 2)})
    out = Model(segments=segs, removed=model.removed, log=list(model.log))
    out.bridges = getattr(model, "bridges", [])
    out.log.append({"step": "2b", "lumen_joins": len(joins),
                    "length_cm": round(sum(x["length_cm"] for x in joins), 1), "joins": joins})
    return out


# ------------------------------------------------- step 3: heart, direction

# Vessel segments that are missing in BP3D but whose course is anatomically
# unambiguous. Each entry links the lower (proximal) end of a vessel to its
# parent. They are added as straight segments of the child's kind and listed
# in the output (origin = "gapfill"). ASSUMPTION: straight course.
GAP_FILLS = [
    # cervical part of the right internal carotid artery
    {"child": "right internal carotid artery", "parent": "right common carotid artery",
     "child_end": "lowest", "parent_at": "highest_end"},
    # left side: in BP3D 4.0 the left head arteries are mirror files (FJ....M).
    # Left common carotid artery arises from the aortic arch; ICA as on the right.
    {"child": "left internal carotid artery", "parent": "left common carotid artery",
     "child_end": "lowest", "parent_at": "highest_end"},
    # V1/V2 segment of the vertebral artery, origin from the subclavian artery
    {"child": "right vertebral artery", "parent": "right subclavian artery",
     "child_end": "lowest", "parent_at": "closest_point"},
    {"child": "left vertebral artery", "parent": "left subclavian artery",
     "child_end": "lowest", "parent_at": "closest_point"},
    # Deep femoral artery is missing in BP3D. The lateral circumflex femoral artery
    # (LCFA) arises from the deep femoral artery in 76.1 % of limbs (Tomaszewski et
    # al., Folia Morphol 76(2):157-167, 2017); the fill joins the LCFA to the
    # nearest point of the femoral artery and thereby stands for the proximal deep
    # femoral artery and the LCFA origin. The fill starts at the LCFA end next to
    # the femoral artery (its origin); its highest point is the lateral end of
    # the vessel, which made the LCFA run back towards the thigh's midline.
    {"child": "left lateral circumflex femoral artery", "parent": "left femoral artery",
     "child_end": "closest_to_parent", "parent_at": "closest_point"},
    {"child": "right lateral circumflex femoral artery", "parent": "right femoral artery",
     "child_end": "closest_to_parent", "parent_at": "closest_point"},
    # Dural sinuses come from the Anatomography 4.3i download (same coordinate
    # system); the internal jugular vein of the 4.0 set ends in the neck. The
    # sigmoid sinus continues as the internal jugular vein at the jugular foramen
    # (textbook anatomy); the fill stands for the jugular bulb and the upper IJV.
    # "lateral_of": in the carotid sheath the IJV runs lateral to the internal
    # carotid artery. If the straight fill comes closer to the ICA fill than the
    # sum of both radii (lumina would overlap), it is routed through one waypoint
    # placed lateral to the ICA at exactly that distance (ASSUMPTION: minimal
    # separation, real distance not modelled).
    {"child": "right sigmoid sinus", "parent": "right internal jugular vein",
     "child_end": "lowest", "parent_at": "highest_end",
     "lateral_of": "right internal carotid artery"},
    # left dural sinuses: mirror images of the right ones (BP3D median plane
    # x = 0 mm, the rule BP3D uses for its own *M files), see brain_veins_lr
    {"child": "left sigmoid sinus", "parent": "left internal jugular vein",
     "child_end": "lowest", "parent_at": "highest_end",
     "lateral_of": "left internal carotid artery"},
    # Internal pudendal artery is missing in BP3D. The dorsal artery of the penis is
    # a terminal branch of the internal pudendal artery, which arises from the
    # anterior division of the internal iliac artery (textbook anatomy). The fill
    # joins the distal end of the internal iliac artery to the dorsal artery and
    # stands for the internal pudendal artery (straight course, much shorter
    # than the real vessel that leaves and re-enters the pelvis).
    {"child": "left dorsal artery of penis", "parent": "left internal iliac artery",
     "child_end": "highest", "parent_at": "lowest_end"},
    {"child": "right dorsal artery of penis", "parent": "right internal iliac artery",
     "child_end": "highest", "parent_at": "lowest_end"},
    # (left gastric vein -> portal trunk: handled generally by step2b_lumen_joins,
    # its end lies 1 mm beside the trunk inside the lumen)
]

# Heart: BP3D concept names of the vessels that open into the heart.
HEART_INFLOW_RIGHT = ["superior vena cava", "inferior vena cava", "coronary sinus"]
HEART_OUTFLOW_RIGHT = "pulmonary trunk"
HEART_OUTFLOW_LEFT = "ascending aorta"


def _files_named(segments, element_names, concept):
    return {s.bp3d_file for s in segments if concept in element_names.get(s.bp3d_file, [])}


def _end_nodes(segments, files):
    """All end points (as arrays) of the segments of the given files."""
    return [p for s in segments if s.bp3d_file in files for p in (s.start, s.end)]


def add_gap_fills(segments, element_names, fills=GAP_FILLS):
    """Adds the anatomical gap fills (GAP_FILLS) between the named vessels."""
    added = []
    for gf in fills:
        cf = _files_named(segments, element_names, gf["child"])
        pf = _files_named(segments, element_names, gf["parent"])
        if not cf or not pf:
            added.append({"fill": gf, "status": "skipped: vessel not in data"})
            continue
        cpts = _end_nodes(segments, cf)
        if gf["child_end"] == "closest_to_parent":
            ppts = [(s.start, s.end) for s in segments if s.bp3d_file in pf]
            A = np.array([a for a, _ in ppts]); B = np.array([b for _, b in ppts])
            c = min(cpts, key=lambda p: float(_closest_on_segments(p, A, B)[0].min()))
        else:
            c = (min if gf["child_end"] == "lowest" else max)(cpts, key=lambda p: p[1])
        ref = next(s for s in segments if s.bp3d_file in cf)
        if gf["parent_at"] == "highest_end":
            q = max(_end_nodes(segments, pf), key=lambda p: p[1])
        elif gf["parent_at"] == "lowest_end":
            q = min(_end_nodes(segments, pf), key=lambda p: p[1])
        else:
            idx = [i for i, s in enumerate(segments) if s.bp3d_file in pf]
            A = np.array([segments[i].start for i in idx]); B = np.array([segments[i].end for i in idx])
            d, t, qq = _closest_on_segments(c, A, B)
            k = int(np.argmin(d)); j = idx[k]; q = qq[k]
            tgt = segments[j]
            if 0.0 < t[k] < 1.0:      # split the parent at the branching point
                segments[j] = Segment(tgt.sid, tgt.kind, tgt.start.copy(), q.copy(), tgt.bp3d_file,
                                      tgt.diameter_cm, tgt.origin, tgt.circuit)
                segments.append(Segment(tgt.sid, tgt.kind, q.copy(), tgt.end.copy(), tgt.bp3d_file,
                                        tgt.diameter_cm, tgt.origin, tgt.circuit))
        pts = [np.array(q, float), np.array(c, float)]
        info = {}
        if gf.get("lateral_of"):
            pts, info = _route_lateral(pts, segments, gf, ref.diameter_cm)
        length = 0.0
        for a, b in zip(pts[:-1], pts[1:]):
            seg = Segment(0, ref.kind, a.copy(), b.copy(), "", ref.diameter_cm, "gapfill", ref.circuit)
            seg.label = f"gap fill: {gf['parent']} -> {gf['child']}"
            segments.append(seg)
            length += seg.length
        added.append({"fill": gf, "status": "added", "length_cm": round(length, 2), **info})
    return added


def _seg_seg_distance(p1, q1, p2, q2, n=200):
    """Minimum distance between two straight segments (sampled) and the points."""
    t = np.linspace(0.0, 1.0, n)[:, None]
    A = p1 + t * (q1 - p1)
    B = p2 + t * (q2 - p2)
    d = np.linalg.norm(A[:, None, :] - B[None, :, :], axis=2)
    i, j = np.unravel_index(int(np.argmin(d)), d.shape)
    return float(d[i, j]), A[i], B[j]


def _route_lateral(pts, segments, gf, diameter_cm, n=81):
    """Keep a vein gap fill out of the lumen of the artery gap fill named in
    gf['lateral_of']. Where the straight fill comes closer to the artery than
    the sum of both radii, its sample points are placed on a cylinder of that
    radius around the artery; the direction around the artery turns from the
    vein's own offset before the conflict, through the lateral side (x > 0 is
    the left body side), to its offset after the conflict. Outside the conflict
    the straight course is kept."""
    art = [s for s in segments if s.origin == "gapfill"
           and getattr(s, "label", "").endswith("-> " + gf["lateral_of"])]
    if not art:
        return pts, {"lateral_of": "artery fill not found"}
    a = art[0]
    sep = (np.nan_to_num(diameter_cm, nan=0.0) + np.nan_to_num(a.diameter_cm, nan=0.0)) / 2
    d0_all = _seg_seg_distance(pts[0], pts[1], a.start, a.end)[0]
    if d0_all >= sep:
        return pts, {"min_distance_to_artery_cm": round(d0_all, 2)}
    ab = a.end - a.start
    u = ab / np.linalg.norm(ab)
    perp = lambda v: v - np.dot(v, u) * u
    unit = lambda v: v / np.linalg.norm(v) if np.linalg.norm(v) > 1e-9 else v
    side = 1.0 if gf["child"].startswith("left") else -1.0
    L = unit(perp(np.array([side, 0.0, 0.0])))
    t = np.linspace(0.0, 1.0, n)
    P = pts[0] + t[:, None] * (pts[1] - pts[0])
    tt = np.clip((P - a.start) @ ab / (ab @ ab), 0.0, 1.0)
    PA = a.start + tt[:, None] * ab
    V = P - PA
    bad = np.where(np.linalg.norm(V, axis=1) < sep)[0]
    i0, i1 = int(bad[0]), int(bad[-1])
    dA = unit(perp(V[i0 - 1])) if i0 > 0 else L
    dB = unit(perp(V[i1 + 1])) if i1 < n - 1 else L
    for k in range(i0, i1 + 1):
        f = (k - i0 + 1) / (i1 - i0 + 2)
        d = unit((1 - 2 * f) * dA + 2 * f * L) if f < 0.5 else unit((2 - 2 * f) * L + (2 * f - 1) * dB)
        P[k] = PA[k] + d * sep
    new = [pts[0], *[P[k] for k in range(i0, i1 + 1)], pts[1]]
    d2 = min(_seg_seg_distance(p, q, a.start, a.end)[0] for p, q in zip(new[:-1], new[1:]))
    return new, {"rerouted_lateral": True, "distance_before_cm": round(d0_all, 2),
                 "min_distance_to_artery_cm": round(d2, 2), "required_cm": round(sep, 2)}


# Named vessels that continue into each other (textbook anatomy: the external
# iliac artery becomes the femoral artery at the inguinal ligament, etc.).
# If the data do not connect them within CONTINUATION_MAX_CM along the vessels,
# the end of the distal vessel closest to the proximal one is joined to it.
# Found by the simulation check: the left femoral artery was only fed through
# the inferior epigastric artery, the left external iliac artery ran into the
# superficial epigastric artery.
CONTINUATIONS = [
    ("external iliac artery", "femoral artery"), ("femoral artery", "popliteal artery"),
    ("common iliac artery", "external iliac artery"), ("common iliac artery", "internal iliac artery"),
    ("subclavian artery", "axillary artery"), ("axillary artery", "brachial artery"),
    ("popliteal artery", "anterior tibial artery"), ("popliteal artery", "posterior tibial artery"),
    ("brachial artery", "radial artery"), ("brachial artery", "ulnar artery"),
    ("femoral vein", "external iliac vein"), ("popliteal vein", "femoral vein"),
    ("external iliac vein", "common iliac vein"), ("internal iliac vein", "common iliac vein"),
    ("axillary vein", "subclavian vein"), ("subclavian vein", "brachiocephalic vein"),
    ("internal jugular vein", "brachiocephalic vein"), ("great saphenous vein", "femoral vein"),
]
CONTINUATION_MAX_CM = 3.0


def step2c_continuations(model, element_names, max_cm=CONTINUATION_MAX_CM):
    """Make sure every pair in CONTINUATIONS (left and right) is connected."""
    segs = list(model.segments)
    out = []
    for a, b in CONTINUATIONS:
        for side in ("left ", "right "):
            fa = _files_named(segs, element_names, side + a)
            fb = _files_named(segs, element_names, side + b)
            if not fa or not fb:
                continue
            g = to_graph(segs)
            na = {k for t in segs if t.bp3d_file in fa for k in seg_keys(t)}
            nb = {k for t in segs if t.bp3d_file in fb for k in seg_keys(t)}
            dist = nx.multi_source_dijkstra_path_length(g, na, cutoff=max_cm, weight="length")
            if any(k in dist for k in nb):
                continue
            # the distal/draining vessel is joined to the closest point of the other
            fill = {"child": side + b, "parent": side + a,
                    "child_end": "closest_to_parent", "parent_at": "closest_point"}
            res = add_gap_fills(segs, element_names, [fill])
            for t in segs:
                if getattr(t, "label", "") == f"gap fill: {side + a} -> {side + b}":
                    t.label = f"continuation: {side + a} -> {side + b}"
            out.append({"pair": f"{side + a} -> {side + b}", **{k: v for k, v in res[0].items() if k != "fill"}})
    m = Model(segments=segs, removed=model.removed, log=list(model.log))
    m.bridges = getattr(model, "bridges", [])
    m.log.append({"step": "2c-continuations", "max_cm": max_cm, "joined": out})
    return m


def _closest_end(segments, files, kind=None, open_only=True, g=None):
    """End node of the given files that is closest to the origin (heart)."""
    best = None
    for s in segments:
        if s.bp3d_file not in files:
            continue
        for p in (s.start, s.end):
            k = node_key(s, p)
            if open_only and g is not None and g.degree(k) != 1:
                continue
            d = float(np.linalg.norm(p))
            if best is None or d < best[0]:
                best = (d, k)
    return best[1] if best else None


def step3_heart_and_direction(model, element_names, tol_cm=1.5, island_max_nodes=60):
    """Step 3: attach small islands, add the gap fills and insert the
    heart segments (the flow direction is set afterwards by orient())."""
    segs = list(model.segments)
    log = {"step": 3}

    # 3a: attach small islands from any node (same rule and tolerance as step 2)
    m = step2_close_gaps(Model(segs, model.removed, model.log), tol_cm, any_node_max_nodes=island_max_nodes)
    m.bridges = model.bridges + m.bridges[len(model.bridges):] if hasattr(model, "bridges") else m.bridges
    segs = m.segments
    log["island_links"] = m.log[-1]["links"]

    # 3b: anatomical gap fills
    log["gap_fills"] = add_gap_fills(segs, element_names)

    # 3c: heart nodes
    g = to_graph(segs)
    ra_in = []
    for name in HEART_INFLOW_RIGHT:
        files = _files_named(segs, element_names, name)
        k = _closest_end(segs, files, g=g) or _closest_end(segs, files, open_only=False)
        if k:
            ra_in.append((name, k))
    pt = _closest_end(segs, _files_named(segs, element_names, HEART_OUTFLOW_RIGHT), open_only=False)
    ao = _closest_end(segs, _files_named(segs, element_names, HEART_OUTFLOW_LEFT), open_only=False)
    # left atrium inflow: for every pulmonary-vein component its node closest to the heart
    la_in = []
    for c in nx.connected_components(g):
        n0 = next(iter(c))
        if n0[0] == VEIN and n0[1] == "pulmonary":
            la_in.append(("pulmonary vein", min(c, key=lambda n: np.linalg.norm(n[2:]))))
    xyz = lambda k: np.array(k[2:], float)
    ra = np.mean([xyz(k) for _, k in ra_in], axis=0)
    la = np.mean([xyz(k) for _, k in la_in], axis=0)
    heart = []
    ra_key = (ORGAN, "heart", *np.round(ra, COORD_DECIMALS).tolist())
    la_key = (ORGAN, "heart", *np.round(la, COORD_DECIMALS).tolist())
    def add(ka, kb, label):
        sg = Segment(0, ORGAN, xyz(ka), xyz(kb), "", float("nan"), "heart", "heart", keys=(ka, kb))
        sg.label = label
        segs.append(sg); heart.append(sg)
    for name, k in ra_in:
        add(k, ra_key, f"{name} -> right atrium")
    add(ra_key, pt, "right heart (pump) -> pulmonary trunk")
    for name, k in la_in:
        add(k, la_key, f"{name} -> left atrium")
    add(la_key, ao, "left heart (pump) -> ascending aorta")
    log["heart_segments"] = len(heart)
    log["heart_length_cm"] = round(sum(h.length for h in heart), 1)
    roots = {"aorta": ao, "pulmonary_trunk": pt, "caval": [k for _, k in ra_in],
             "pulmonary_veins": [k for _, k in la_in]}
    model = Model(segs, model.removed, model.log)
    model.bridges = m.bridges
    model.heart = heart
    model.roots = roots
    model.log.append(log)
    return model


def _heart_graph(segments):
    """Undirected graph in which heart segments connect the vessel groups."""
    g = nx.Graph()
    for i, s in enumerate(segments):
        if s.origin == "heart":
            # heart segments connect nodes of different groups: use the vessel
            # node keys at the vessel side, plain coordinates at the atrium side
            continue
        g.add_edge(node_key(s, s.start), node_key(s, s.end), i=i, w=s.length)
    return g


def orient(model, element_names):
    """Orient every vessel segment in flow direction.

    Arteries: away from their root (aorta / pulmonary trunk), i.e. from the end
    with the smaller shortest-path distance to the root to the larger one.
    Veins: towards their outlet(s) (caval veins and coronary sinus / pulmonary
    veins). Portal system: pre-hepatic part towards the porta hepatis, the
    intrahepatic part away from it.
    Segments that cannot be reached from a root are reported (and removed later).
    """
    segs = model.segments
    g = _heart_graph(segs)
    r = model.roots
    # Portal system: intrahepatic branches (flow away from the porta hepatis) vs.
    # everything upstream (tributaries and portal trunk, flow towards the porta).
    def intrahepatic(f):
        ns = element_names.get(f, [])
        return any(("hepatic portal vein" in n and "pre-hepatic" not in n and n != "hepatic portal vein")
                   or "branch of right portal vein" in n or "branch of left portal vein" in n
                   for n in ns)
    portal = [i for i, s in enumerate(segs) if s.circuit == "portal"]
    intra = {i: intrahepatic(segs[i].bp3d_file) for i in portal if segs[i].bp3d_file}
    # unnamed portal segments (bridges) inherit the class of a named neighbour
    at = defaultdict(list)
    for i in portal:
        for k in seg_keys(segs[i]):
            at[k].append(i)
    changed = True
    while changed:
        changed = False
        for i in portal:
            if i in intra:
                continue
            nb = [intra[j] for k in seg_keys(segs[i]) for j in at[k] if j in intra]
            if nb:
                intra[i] = max(set(nb), key=nb.count)
                changed = True
    pre_nodes = {k for i in portal if not intra.get(i, False) for k in seg_keys(segs[i])}
    hep_nodes = {k for i in portal if intra.get(i, False) for k in seg_keys(segs[i])}
    porta = None
    if pre_nodes and hep_nodes:
        c = np.mean([np.array(k[2:5]) for k in hep_nodes], axis=0)
        cand = (pre_nodes & hep_nodes) or pre_nodes
        porta = min(cand, key=lambda n: np.linalg.norm(np.array(n[2:5]) - c))
    r["porta_hepatis"] = porta
    model.intrahepatic_nodes = hep_nodes
    sources = {("systemic", ARTERY): ([r["aorta"]], +1), ("pulmonary", ARTERY): ([r["pulmonary_trunk"]], +1),
               ("systemic", VEIN): (r["caval"], -1), ("pulmonary", VEIN): (r["pulmonary_veins"], -1),
               ("portal", VEIN): ([porta], None)}
    dist = {}
    for (circ, kind), (rt, _) in sources.items():
        sub = g.subgraph([n for n in g if n[0] == kind and n[1] == circ])
        rt = [x for x in rt if x is not None and x in sub]
        if rt:
            dist.update(nx.multi_source_dijkstra_path_length(sub, rt, weight="w"))
    flipped = unreached = ties = 0
    for idx, s in enumerate(segs):
        if s.origin == "heart":
            continue
        a, b = node_key(s, s.start), node_key(s, s.end)
        if a not in dist or b not in dist:
            s.unreached = True
            unreached += 1
            continue
        da, db = dist[a], dist[b]
        if da == db:
            ties += 1
        if s.kind == ARTERY:
            forward = da <= db
        elif s.circuit == "portal":
            forward = (da <= db) if intra.get(idx, False) else (da >= db)
        else:
            forward = da >= db
        if not forward:
            s.start, s.end = s.end, s.start
            if s.origin == "bp3d":
                flipped += 1
    n_bp3d = sum(1 for s in segs if s.origin == "bp3d")
    model.log.append({"step": "3-orient", "flipped_vs_converter": flipped, "bp3d_segments": n_bp3d,
                      "unreached": unreached, "ties": ties})
    return model


def remove_unreached(model, element_names):
    """Drop segments that are not connected to the heart (islands)."""
    keep, drop = [], []
    for s in model.segments:
        (drop if getattr(s, "unreached", False) else keep).append(s)
    model.segments = keep
    model.removed["island"] = drop
    files = Counter(s.bp3d_file for s in drop if s.bp3d_file)
    model.log.append({"step": "3-islands", "removed_segments": len(drop),
                      "removed_length_cm": round(sum(s.length for s in drop), 1),
                      "files": dict(files)})
    return model


# ------------------------------------------------------ step 4: capillary hubs

# Name keywords (BP3D concept names of the vessel at the end point), checked in
# this order. The first match decides the region.
REGION_BY_NAME = [
    ("heart wall", ("coronary", "cardiac vein", "coronary sinus")),
    ("kidney", ("renal", "suprarenal")),
    ("pancreas", ("pancrea",)),
    # leading space: "epigastric" (abdominal wall) must not match "gastric"
    ("stomach", (" gastric", " gastro")),
    ("spleen", ("splenic",)),
    ("intestine", ("mesenteric", "colic", "ileal", "jejun", "appendicular", "rectal", "ileocolic")),
    ("liver", ("hepatic", "cystic", "hepatovenous")),
]
# Lateral regions get a side suffix (BVS x axis: + = left body side).
LEG_KEYS = ("femoral", "iliac", "gluteal", "saphenous", "obturator", "pudendal", "popliteal")
LATERAL = {"kidney", "upper arm", "forearm", "hand", "thigh/knee", "lower leg", "foot"}


def region_of(node, names):
    """Region of an end node. node = (kind, circuit, x, y, z); names = concept
    names of the vessel(s) at that node. ASSUMPTION: the y thresholds (cm,
    origin in the heart) separate the limb parts of the BP3D body (height
    about 1.70 m); they are chosen from the model, not from literature."""
    kind, circ, x, y, z = node
    side = " L" if x > 0 else " R"
    if circ == "pulmonary":
        return "lung"
    for reg, keys in REGION_BY_NAME:
        if any(k in " " + n for n in names for k in keys):
            if circ == "portal" and reg in ("heart wall", "kidney"):
                continue
            return reg + (side if reg in LATERAL else "")
    if circ == "portal":
        # intrahepatic portal branches end in the liver, unnamed tributaries drain the gut
        return "liver" if kind == VEIN and any("hepatic portal" in n or "portal vein" == n for n in names) \
            and not any("pre-hepatic" in n for n in names) else "intestine"
    # Limb membership by name first: the hand hangs at hip height, so position
    # alone puts lateral thigh vessels (e.g. lateral circumflex femoral vein,
    # |x| = 15.2 cm) into the hand region.
    txt = " ".join(names)
    leg_named = any(k in txt for k in LEG_KEYS)
    if abs(x) > 15 and y > -62 and not leg_named:
        part = "upper arm" if y > -22 else ("forearm" if y > -45 else "hand")
        return part + side
    if y < -60:
        part = "thigh/knee" if y > -95 else ("lower leg" if y > -118 else "foot")
        return part + side
    if y > 12:
        return "head/neck"
    if y > -12:
        return "thorax wall"
    if y > -32:
        return "abdominal wall"
    return "pelvis"


def step4_hubs(model, element_names):
    """Step 4: one capillary hub (Kind 2) per region connects its arterial
    ends with its venous starts."""
    segs = model.segments
    G = nx.MultiDiGraph()
    files_at = defaultdict(set)
    for i, s in enumerate(segs):
        a, b = seg_keys(s)
        G.add_edge(a, b, key=i)
        if s.bp3d_file:
            files_at[a].add(s.bp3d_file); files_at[b].add(s.bp3d_file)
    names_at = lambda n: [x for f in files_at[n] for x in element_names.get(f, [])]
    sinks = [n for n in G if G.out_degree(n) == 0 and n[0] != ORGAN]
    sources = [n for n in G if G.in_degree(n) == 0 and n[0] != ORGAN]
    regions = defaultdict(lambda: {"in": [], "out": []})
    for n in sinks:
        regions[region_of(n, names_at(n))]["in"].append(n)
    for n in sources:
        regions[region_of(n, names_at(n))]["out"].append(n)
    hubs, problems = [], []
    xyz = lambda k: np.array(k[2:], float)
    for reg, io in sorted(regions.items()):
        if not io["in"] or not io["out"]:
            problems.append({"region": reg, "in": len(io["in"]), "out": len(io["out"])})
            continue
        ca = np.mean([xyz(n) for n in io["in"]], axis=0)
        cv = np.mean([xyz(n) for n in io["out"]], axis=0)
        ka = (ORGAN, "hub", *np.round(ca, COORD_DECIMALS).tolist(), reg, "a")
        kv = (ORGAN, "hub", *np.round(cv, COORD_DECIMALS).tolist(), reg, "v")
        def add(k1, k2, label, origin):
            sg = Segment(0, ORGAN, np.array(k1[2:5], float), np.array(k2[2:5], float), "",
                         float("nan"), origin, "hub", keys=(k1, k2))
            sg.label = label; sg.region = reg
            segs.append(sg)
            return sg
        hub = add(ka, kv, f"capillary bed: {reg}", "hub")
        for n in io["in"]:
            add(n, ka, f"to hub: {reg}", "hub-connector")
        for n in io["out"]:
            add(kv, n, f"from hub: {reg}", "hub-connector")
        hubs.append({"region": reg, "in": len(io["in"]), "out": len(io["out"]),
                     "hub_length_cm": round(hub.length, 1)})
    model.hubs = hubs
    model.log.append({"step": 4, "hubs": len(hubs), "regions_without_in_or_out": problems,
                      "connector_length_cm": round(sum(s.length for s in segs if s.origin == "hub-connector"), 1),
                      "hub_length_cm": round(sum(s.length for s in segs if s.origin == "hub"), 1)})
    return model


GUT_REGIONS = {"intestine", "stomach", "spleen", "pancreas"}


# Companion rule (decided with R. Wendt, 17.12.2026): deep veins accompany the
# arteries of the same name and drain the same territory (venae comitantes;
# Gray's Anatomy, "The Veins"). Exceptions named there and not used here:
# pulmonary veins (run between the segments, not with the arteries) and the
# veins and dural sinuses of the brain (independent course).
COMPANION_MAX_CM = 5.0
NO_COMPANION_WORDS = ("cerebral", "cerebellar", "sinus", "emissary", "diploic", "anastomotic",
                      "pulmonary", "segmental", "lingular")


def _sided_names(names, word):
    """'left radial artery' -> {'left radial'} for word='artery'."""
    return {n[: -len(word) - 1] for n in names
            if n.startswith(("left ", "right ")) and n.endswith(" " + word)}


def step4_local_transitions(model, element_names, companion_max_cm=COMPANION_MAX_CM):
    """Close the circulation with local capillary transitions (Kind 2).

    Every arterial end gets one Kind-2 segment to the venous tree it drains
    into, every venous start one from the arterial tree that feeds it:
      pulmonary artery end    -> pulmonary vein
      gut artery end          -> portal vein (GUT_REGIONS)
      other systemic artery   -> systemic vein
      intrahepatic portal end -> hepatic vein (liver sinusoids)
    Target: the companion vessel of the same name and side if it is in the
    data and within companion_max_cm (see COMPANION rule above), otherwise the
    closest point on any vessel of the target tree. A target point inside a
    segment splits that segment. ASSUMPTION: the target point stands for the
    local capillary bed; the length of the transition is not a vessel length."""
    segs = model.segments
    G = nx.MultiDiGraph()
    files_at = defaultdict(set)
    for i, s in enumerate(segs):
        a, b = seg_keys(s)
        G.add_edge(a, b, key=i)
        if s.bp3d_file:
            files_at[a].add(s.bp3d_file); files_at[b].add(s.bp3d_file)
    names_at = lambda n: [x for f in files_at[n] for x in element_names.get(f, [])]
    hep = getattr(model, "intrahepatic_nodes", set())
    fnames = lambda s: element_names.get(s.bp3d_file, [])
    is_hep_vein = lambda s: s.kind == VEIN and s.circuit == "systemic" and \
        any(("hepatic vein" in x or "hepatovenous" in x) and "portal" not in x for x in fnames(s))
    vessel = [i for i, s in enumerate(segs) if s.keys is None and s.kind in (ARTERY, VEIN)]
    pools = {
        "sys_v": [i for i in vessel if segs[i].kind == VEIN and segs[i].circuit == "systemic"],
        "pul_v": [i for i in vessel if segs[i].kind == VEIN and segs[i].circuit == "pulmonary"],
        "por_v": [i for i in vessel if segs[i].kind == VEIN and segs[i].circuit == "portal"
                  and not all(k in hep for k in seg_keys(segs[i]))],
        "hep_v": [i for i in vessel if is_hep_vein(segs[i])],
        "sys_a": [i for i in vessel if segs[i].kind == ARTERY and segs[i].circuit == "systemic"],
        "pul_a": [i for i in vessel if segs[i].kind == ARTERY and segs[i].circuit == "pulmonary"],
        "hep_p": [i for i in vessel if all(k in hep for k in seg_keys(segs[i]))],
    }
    pools = {k: v for k, v in pools.items() if v}

    def closest(idx, p):
        A = np.array([segs[i].start for i in idx]); B = np.array([segs[i].end for i in idx])
        d, t, q = _closest_on_segments(np.asarray(p, float), A, B)
        k = int(np.argmin(d))
        return idx[k], float(t[k]), q[k], float(d[k])

    plans = []       # (end node, direction, pool seg idx, t, q, region, rule)
    for n in [n for n in G if n[0] in (ARTERY, VEIN)]:
        reg = region_of(n, names_at(n))
        nms = names_at(n)
        for direction in ("out", "in"):
            if direction == "out" and G.out_degree(n) != 0:
                continue
            if direction == "in" and G.in_degree(n) != 0:
                continue
            if direction == "out":
                if n[0] == ARTERY:
                    pool = "pul_v" if n[1] == "pulmonary" else ("por_v" if reg in GUT_REGIONS else "sys_v")
                    own, other = "artery", "vein"
                elif n in hep:
                    pool, own, other = ("hep_v" if "hep_v" in pools else "sys_v"), None, None
                else:
                    continue
            else:
                if n[0] != VEIN:
                    continue
                hv = any(("hepatic vein" in x or "hepatovenous" in x) and "portal" not in x
                         for x in nms) and n[1] == "systemic"
                pool = "pul_a" if n[1] == "pulmonary" else ("hep_p" if hv and "hep_p" in pools else "sys_a")
                own, other = "vein", "artery"
            rule = "nearest"
            target = None
            if own and not any(w in x for x in nms for w in NO_COMPANION_WORDS):
                want = {f"{st} {other}" for st in _sided_names(nms, own)}
                comp = [i for i in pools[pool] if want & set(fnames(segs[i]))
                        and not any(w in x for x in fnames(segs[i]) for w in NO_COMPANION_WORDS)]
                if comp:
                    c = closest(comp, n[2:5])
                    if c[3] <= companion_max_cm:
                        target, rule = c, "companion"
            if target is None:
                target = closest(pools[pool], n[2:5])
            plans.append((n, direction, *target[:3], reg, rule))

    # split target segments at interior target points, then add transitions
    END_EPS = 0.05
    cuts = defaultdict(list)
    orig = {i: (segs[i].start.copy(), segs[i].end.copy()) for _, _, i, *_ in plans}
    for n, direction, i, t, q, reg, rule in plans:
        s = segs[i]
        if np.linalg.norm(q - s.start) > END_EPS and np.linalg.norm(q - s.end) > END_EPS:
            cuts[i].append(t)
    for i, ts in cuts.items():
        s = segs[i]
        pts = [s.start] + [s.start + t * (s.end - s.start) for t in sorted(set(ts))] + [s.end]
        pieces = [Segment(s.sid, s.kind, a.copy(), b.copy(), s.bp3d_file, s.diameter_cm, s.origin, s.circuit)
                  for a, b in zip(pts[:-1], pts[1:])]
        for pc in pieces:
            if hasattr(s, "label"):
                pc.label = s.label
        segs[i] = pieces[0]
        segs.extend(pieces[1:])

    made = []
    for n, direction, i, t, q, reg, rule in plans:
        ref = segs[i]
        s0, s1 = orig[i]
        if np.linalg.norm(q - s0) <= END_EPS:
            q = s0
        elif np.linalg.norm(q - s1) <= END_EPS:
            q = s1
        tk = node_key(ref, q)
        a, b = (n, tk) if direction == "out" else (tk, n)
        sg = Segment(0, ORGAN, np.array(a[2:5], float), np.array(b[2:5], float), "",
                     float("nan"), "capillary", "capillary", keys=(a, b))
        sg.label = f"capillary transition ({rule}): {reg}"; sg.region = reg; sg.rule = rule
        segs.append(sg); made.append(sg)

    L = np.array([s.length for s in made]) if made else np.zeros(1)
    by_reg = defaultdict(lambda: [0, 0.0])
    for s in made:
        by_reg[s.region][0] += 1; by_reg[s.region][1] += s.length
    model.transitions = {r: {"n": v[0], "length_cm": round(v[1], 1)} for r, v in sorted(by_reg.items())}
    model.log.append({"step": 4, "capillary_transitions": len(made),
                      "companion": sum(s.rule == "companion" for s in made),
                      "nearest_point": sum(s.rule == "nearest" for s in made),
                      "split_segments": len(cuts),
                      "length_cm_total": round(float(L.sum()), 1),
                      "length_cm_median": round(float(np.median(L)), 2),
                      "length_cm_p90": round(float(np.percentile(L, 90)), 2),
                      "length_cm_max": round(float(L.max()), 1)})
    return model

def check_closed(model):
    """Strong connectivity of the directed graph: in a closed circulation every
    node can reach every other node along the flow direction."""
    G = nx.DiGraph()
    for s in model.segments:
        a, b = seg_keys(s)
        G.add_edge(a, b)
    scc = sorted(nx.strongly_connected_components(G), key=len, reverse=True)
    res = {"nodes": G.number_of_nodes(), "edges": G.number_of_edges(),
           "strongly_connected_components": len(scc),
           "largest_scc_nodes": len(scc[0]) if scc else 0,
           "nodes_outside_largest_scc": G.number_of_nodes() - (len(scc[0]) if scc else 0)}
    model.log.append({"step": "4-check", **res})
    model.scc_outside = [n for c in scc[1:] for n in c]
    return res


# ------------------------------------------------------------------ output

def final_cleanup(model, decimals=2):
    """Drop segments that are zero-length after rounding and exact duplicates
    (same rounded start and end and kind). Neither changes the topology."""
    seen, keep, dropped = set(), [], {"zero_length": 0, "duplicate": 0}
    for s in model.segments:
        a = tuple(np.round(s.start, decimals)); b = tuple(np.round(s.end, decimals))
        if s.keys is None and a == b:
            dropped["zero_length"] += 1
            continue
        k = (s.kind, a, b)
        if k in seen:
            dropped["duplicate"] += 1
            continue
        seen.add(k)
        keep.append(s)
    out = Model(segments=keep, removed=model.removed, log=list(model.log))
    for attr in ("transitions", "bridges"):
        if hasattr(model, attr):
            setattr(out, attr, getattr(model, attr))
    out.log.append({"step": "final-cleanup", **dropped})
    return out


def impute_small_diameters(model, min_cm=0.05):
    """Diameters below min_cm (0.5 mm) come from tiny mesh fragments (e.g. 86
    triangles, PCA fallback) and are not measurements of the vessel. Replace them
    by the median diameter of the adjacent vessel segments (same kind, not
    capillary) and mark the row as 'imputed' in the meta file."""
    segs = model.segments
    at = defaultdict(list)
    for i, s in enumerate(segs):
        for p in (s.start, s.end):
            at[node_key(s, p)].append(i)
    changed = []
    for i, s in enumerate(segs):
        if s.origin == "capillary" or not (np.isfinite(s.diameter_cm) and s.diameter_cm < min_cm):
            continue
        # walk outwards until neighbours with a usable diameter are found
        seen, frontier, vals = {i}, [i], []
        while frontier and not vals:
            nxt = []
            for k in frontier:
                for p in (segs[k].start, segs[k].end):
                    for j in at[node_key(segs[k], p)]:
                        if j in seen or segs[j].origin == "capillary" or segs[j].kind != s.kind:
                            continue
                        seen.add(j)
                        d = segs[j].diameter_cm
                        if np.isfinite(d) and d >= min_cm:
                            vals.append(d)
                        else:
                            nxt.append(j)
            frontier = nxt
        if vals:
            changed.append({"file": s.bp3d_file, "from_cm": round(s.diameter_cm, 3),
                            "to_cm": round(float(np.median(vals)), 3)})
            s.diameter_cm = float(np.median(vals))
            s.diameter_source = "imputed"
    model.log.append({"step": "diameter-imputation", "min_cm": min_cm, "changed": changed})
    return model


def write_bvs_csv(segments, path, decimals=2):
    """Write the model in the format of models/old95/95_vasculature.csv:
    ID,Kind,x_start,y_start,z_start,x_end,y_end,z_end,0,   (cm, trailing comma)
    Start -> end is the flow direction. The ninth column is 0 in the old model
    (meaning unknown) and is written as 0 here as well.
    A second file <path>_meta.csv lists origin and provenance of every row."""
    fmt = lambda v: f"{round(float(v), decimals):g}"
    with open(path, "w", newline="") as f:
        for i, s in enumerate(segments, 1):
            vals = [i, s.kind, *map(fmt, s.start), *map(fmt, s.end), 0]
            f.write(",".join(str(v) for v in vals) + ",\n")
    meta = path[:-4] + "_meta.csv" if path.endswith(".csv") else path + "_meta.csv"
    with open(meta, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ID", "Kind", "origin", "circuit", "bp3d_file", "input_id", "diameter_cm",
                    "length_cm", "label", "diameter_source"])
        for i, s in enumerate(segments, 1):
            w.writerow([i, s.kind, s.origin, s.circuit, s.bp3d_file, s.sid or "",
                        "" if np.isnan(s.diameter_cm) else round(s.diameter_cm, 2),
                        round(s.length, 2), getattr(s, "label", ""),
                        getattr(s, "diameter_source", "") or
                        ("measured" if s.origin == "bp3d" and not np.isnan(s.diameter_cm) else "")])
    return meta


# ------------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vessels", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--element-parts", required=True)
    ap.add_argument("--extra", nargs=3, metavar=("VESSELS", "META", "REPORT"), default=None,
                    help="add the output of a second converter run (e.g. brain veins 4.3i)")
    ap.add_argument("--report", default=None, help="write key figures as JSON")
    ap.add_argument("--gap-cm", type=float, default=1.5, help="max. gap bridged in step 2")
    ap.add_argument("--set-meshes", choices=["keep", "drop"], default="keep",
                    help="keep: use 'set of ...' meshes (needs skeleton centre lines, "
                         "default); drop: old behaviour for PCA centre lines")
    ap.add_argument("--capillaries", choices=["local", "hubs"], default="local",
                    help="local transitions per arterial end (default) or one hub per region")
    ap.add_argument("--out", default=None, help="write the resulting model as BVS CSV (+ _meta.csv)")
    args = ap.parse_args()

    segs = read_segments(args.vessels, args.meta)
    names = read_element_names(args.element_parts)
    if args.extra:
        ev, em, er = args.extra
        xs, xn = read_extra(ev, em, er, sid_offset=max(s.sid for s in segs))
        segs += xs
        for k, v in xn.items():
            names.setdefault(k, v)
    # Input figures with the converter's node definition (no kind separation).
    g0 = nx.MultiGraph()
    for i, s in enumerate(segs):
        g0.add_edge(tuple(np.round(s.start, 2)), tuple(np.round(s.end, 2)), key=i)
    before = {"segments": len(segs), "nodes_without_kind_separation": g0.number_of_nodes(),
              "components_without_kind_separation": nx.number_connected_components(g0),
              "shared_artery_vein_nodes": shared_av_nodes(segs)}
    m = step1_clean(segs, names, args.set_meshes == "keep")
    after = metrics(m.segments)
    m2 = step2c_continuations(step2b_lumen_joins(step2_close_gaps(m, args.gap_cm)), names)
    m3 = step3_heart_and_direction(m2, names, args.gap_cm)
    m3 = remove_unreached(orient(m3, names), names)
    s3 = metrics(m3.segments)
    if args.capillaries == "hubs":
        m4 = step4_hubs(m3, names)
        detail = {"hubs": m4.hubs}
    else:
        m4 = step4_local_transitions(m3, names)
        detail = {"transitions_by_region": m4.transitions}
    m4 = final_cleanup(m4)
    m4 = impute_small_diameters(m4)
    import gapfill_diameters
    m4.log.append({"step": "gapfill-literature-diameters",
                   "changed": [list(map(str, c)) for c in
                               gapfill_diameters.apply(m4.segments)]})
    check_closed(m4)
    out = {"input": before, "step1": after, "step2": metrics(m2.segments),
           "step3": s3, "step4": metrics(m4.segments), **detail, "log": m4.log}
    if args.out:
        write_bvs_csv(m4.segments, args.out)
    print(json.dumps(out, indent=2, default=str))
    if args.report:
        with open(args.report, "w") as f:
            json.dump(out, f, indent=2, default=str)


if __name__ == "__main__":
    main()
