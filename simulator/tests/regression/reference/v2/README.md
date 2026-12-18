# Reference v2: 3D movement (step S4)

Same commands as v1 (see `../v1/README.md`), produced after vessels move
particles along their 3D axis, lengths are 3D, the end of a vessel is detected
by projection onto its axis and particle distances (CAR-T interactions) are 3D.

- `transport_95.csv.gz` is byte-identical to v1 (copied).
- The cancer scenario differs from v1 from t = 22 s on. Main cause: the
  interaction distance between cells is now 3D (it ignored z before). Further,
  tiny floating-point differences (cos(atan2) vs. unit vector) and the end test
  (the former 2D test counted the in-plane stream offset) change single
  vessel transitions; afterwards the shared random sequence diverges.
- Check of the transport scenario with 2000 particles over 600 s, v1 core
  (fc27f0d) vs. S4: trajectories diverge after 15 s, occupancy per vessel
  differs by at most 0.137 percent points (`compare_occupancy.py`).
