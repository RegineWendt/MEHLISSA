#!/usr/bin/env python3
"""Figure: velocity law, calibrated capillary transition times and organ
transit times vs measurements (BP3D model, ICRP 89 transitions d^3).
Usage: fig_transit_calibration.py <calib.json> <out-prefix>"""
import json
import math
import random
import sys
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "model-generation", "hemodynamics"))
import virtual_transit as vt          # noqa: E402
import make_transit_times as mtt      # noqa: E402
import make_kind2_times as k2         # noqa: E402

ART, VEN = "#c0392b", "#2e6fb5"
calib = json.load(open(sys.argv[1]))
prefix = sys.argv[2]
net = vt.Network(os.path.join(HERE, "..", "..", "..", "simulator", "configs",
                              "variants", "transport_bp3d_icrp89_d3.cfg"))
fig, axs = plt.subplots(1, 3, figsize=(16, 4.8))

# (a) velocity law with literature points
ax = axs[0]
ds = [10 ** (x / 50) for x in range(-150, 25)]
for g, ls in [(3.0, "-"), (2.7, "--")]:
    law = mtt.VelocityLaw(14, 23, 0.15, 0.001, g)
    ax.plot(ds, [law(d, 0) for d in ds], ls, color=ART,
            label=f"artery law, gamma={g}")
    ax.plot(ds, [law(d, 1) for d in ds], ls, color=VEN,
            label=f"vein law, gamma={g}")
lit = [("ICA", 0.5, 18, ART), ("renal a.", 0.55, 25.4, ART),
       ("SMA", 0.6, 9.2, ART), ("CFA", 0.92, 6.9, ART),
       ("portal v.", 1.15, 18.4, VEN), ("IJV", 0.6, 26.7, VEN),
       ("SSS", 0.52, 22.6, VEN)]
for name, d, v, c in lit:
    ax.plot(d, v, "o", color=c, mec="k", ms=6)
    ax.annotate(name, (d, v), textcoords="offset points", xytext=(4, 3),
                fontsize=7)
ax.fill_between([0.0008, 0.0012], 0.1, 0.2, color="0.7",
                label="capillary RBC 1-2 mm/s")
ax.set_xscale("log")
ax.set_yscale("log")
ax.set_xlabel("diameter [cm]")
ax.set_ylabel("mean velocity [cm/s]")
ax.set_title("(a) velocity law and measurements", fontsize=10)
ax.legend(fontsize=7, loc="lower right")

# (b) transition time vs entry diameter at the calibrated lam
ax = axs[1]
geo = net.geo
for row, c in zip(calib, ["#1b7f3b", "#8ee04e", "#0b4f24", "#f57c00",
                          "#ffb74d", "#8d4b00"]):
    g, a, lam = row["gamma"], row["alpha"], row["lam"]
    net.use_law(mtt.VelocityLaw(14, 23, 0.15, 0.001, g))
    parts = net.kind2_parts(g, a, 0.001)
    xs, ys = [], []
    for v, s in parts.items():
        d_in, _ = k2.entry_exit(geo[v])
        lung = geo[v]["label"].endswith(": lung")
        xs.append(d_in)
        ys.append(lam * s + (0.75 if lung else 0.5))
    ax.scatter(xs, ys, s=4, color=c, alpha=0.6,
               label=f"gamma={g}, alpha={a}, lam={lam:.3g}")
ax.set_xscale("log")
ax.set_xlabel("entry diameter of the transition [cm]")
ax.set_ylabel("transit time of the transition [s]")
ax.set_title("(b) capillary transitions, calibrated", fontsize=10)
ax.legend(fontsize=7, markerscale=3)

# (c) organ transit: model vs measured range
ax = axs[2]
organs = list(vt.MEASURED)
for i, o in enumerate(organs):
    m = vt.MEASURED[o]
    ax.plot([i, i], [m["lo"], m["hi"]], color="0.6", lw=8,
            solid_capstyle="butt",
            label="measured range" if i == 0 else None)
    if "target" in m:
        ax.plot(i, m["target"], "_", color="k", ms=16)
    for j, row in enumerate(calib):
        ax.plot(i - 0.25 + 0.1 * j, row[o], "o", ms=4,
                color=["#1b7f3b", "#8ee04e", "#0b4f24", "#f57c00",
                       "#ffb74d", "#8d4b00"][j])
ax.set_xticks(range(len(organs)))
ax.set_xticklabels([o.replace(" (", "\n(") for o in organs], fontsize=8)
ax.set_ylabel("transit time [s] (mean; MRI lung: peak)")
ax.set_title("(c) organ transit, model (dots) vs measurement", fontsize=10)
ax.legend(fontsize=7)
fig.tight_layout()
for ext in ("png", "pdf", "svg"):
    fig.savefig(f"{prefix}.{ext}", dpi=150)
print("->", prefix)
