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
  Step 3 (heart, direction): (not yet implemented)
  Step 4 (capillary hubs, strong connectivity check): (not yet implemented)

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
    circuit: str = "systemic"  # systemic | pulmonary | portal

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


def group_name(node):
    return f"{node[1]} {KIND_NAME[node[0]]}"


def to_graph(segments):
    """Undirected multigraph, one edge per segment (edge key = segment index)."""
    g = nx.MultiGraph()
    for i, s in enumerate(segments):
        a, b = node_key(s, s.start), node_key(s, s.end)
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


def step1_clean(segments, element_names):
    """Separate node sets per kind and circuit, drop exact duplicates and set meshes."""
    for s in segments:
        s.circuit = circuit_of(s.kind, element_names.get(s.bp3d_file, []))
    model = Model(segments=[])
    removed = defaultdict(list)

    set_files = {f for f in {s.bp3d_file for s in segments}
                 if f and is_set_mesh(element_names.get(f, []))}
    seen = set()
    for s in segments:
        if s.bp3d_file in set_files:
            removed["set_mesh"].append(s)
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


def step2_close_gaps(model, tol_cm=1.5, end_tol_cm=0.1):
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
        comp = {}
        for ci, c in enumerate(nx.connected_components(g)):
            for n in c:
                comp[n] = ci
        A = np.array([s.start for s in segs])
        B = np.array([s.end for s in segs])
        grp = np.array([f"{s.kind}{s.circuit}" for s in segs])
        segcomp = np.array([comp[node_key(s, s.start)] for s in segs])
        best = None
        for n, deg in g.degree():
            if deg != 1:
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
        if d < end_tol_cm:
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
    out.bridges = bridges
    out.log.append({"step": 2, "tol_cm": tol_cm, "links": len(bridges),
                    "bridge_segments": sum(b["mode"] == "bridge" for b in bridges),
                    "moved_ends": moved, "split_segments": splits,
                    "to_segment_interior": sum(b["target"] == "segment" for b in bridges),
                    "bridge_length_cm": round(sum(b["length_cm"] for b in bridges), 1)})
    return out


# ------------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vessels", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--element-parts", required=True)
    ap.add_argument("--report", default=None, help="write key figures as JSON")
    ap.add_argument("--gap-cm", type=float, default=1.5, help="max. gap bridged in step 2")
    args = ap.parse_args()

    segs = read_segments(args.vessels, args.meta)
    names = read_element_names(args.element_parts)
    # Input figures with the converter's node definition (no kind separation).
    g0 = nx.MultiGraph()
    for i, s in enumerate(segs):
        g0.add_edge(tuple(np.round(s.start, 2)), tuple(np.round(s.end, 2)), key=i)
    before = {"segments": len(segs), "nodes_without_kind_separation": g0.number_of_nodes(),
              "components_without_kind_separation": nx.number_connected_components(g0),
              "shared_artery_vein_nodes": shared_av_nodes(segs)}
    m = step1_clean(segs, names)
    after = metrics(m.segments)
    m2 = step2_close_gaps(m, args.gap_cm)
    out = {"input": before, "step1": after, "step2": metrics(m2.segments), "log": m2.log}
    print(json.dumps(out, indent=2))
    if args.report:
        with open(args.report, "w") as f:
            json.dump(out, f, indent=2)


if __name__ == "__main__":
    main()
