# Side capillary beds get the end-artery diameter (18.12.2026)

Problem (seen in the visualizer at the knee): a capillary transition that
leaves the side of a continuing artery got min(feeding, receiving) as its
diameter, i.e. the trunk diameter (femoral artery -> femoral vein ~1 cm).
With d^3 the single bed drew 46-47 % of the thigh flow (thorax wall: 49-68 %
through one bed at the subclavian artery), and the time rule gave it the
longest time of the group (62-67 s), so particles piled up there (Little's
law: occupancy = flow x time, 25-34 of 1000 particles in one 1.6 cm segment).
6 side transitions with >= 5 mm took 9.5 % of the systemic first-bed flow.

Rule now (`make_transitions.py --side-diameter end-median`, default;
`make_kind2_times.SIDE_RULE`): a side transition (332 of 933) gets the median
diameter of the end transitions (feeding artery ends at the node) of its
region (1.0-2.8 mm, e.g. thigh 2.0 mm, thorax wall 1.4 mm), for the flow split
and for the transit time (entry, and exit capped at the same value).
`--side-diameter min` reproduces the previous files byte for byte.
Group shares (ICRP 89) are unchanged (hybrid rule).

Effect (BP3D, ICRP, threshold law; 10 seeds x 1000 particles x 1800 s; before = `../gap_fill_diameters`):

| | before | now |
|---|---|---|
| largest single bed in thigh / thorax wall group | 46-47 % / 49-68 % | 27 % / 27-38 % |
| transit times thigh group | up to 67 s | 34-44 s |
| coverage (length) | 88.8 % | 90.0 % |
| mean full circulation | 48.3 s | 48.4 s |
| median full circulation | 48.1 s | 53.7 s |
| portal passage | 18.4 % | 18.2 % |
| vessels with < 1 / < 3 / < 10 expected visits (1000 p., 30 min) | 518 / 866 / 1406 | 500 / 787 / 1212 |

Per region: trunk wall 78.6 -> 83.5 %, arm R 88.4 -> 91.5 %, pelvis 94.0 ->
95.0 %, legs unchanged (~85 %), see `coverage_side_rule.png`. The legs stay
low because their unvisited length lies in 1-2 mm distal vessels behind d^3
splits, not behind the side beds. Per diameter class: 1.5-2 mm 67.9 -> 70.3 %,
2-3 mm 88.1 -> 90.2 %, others unchanged.

Paper (methods): "Capillary transitions that branch off the side of a
continuing artery were assigned the median diameter of the end-artery
transitions of the same region instead of the trunk diameter."
