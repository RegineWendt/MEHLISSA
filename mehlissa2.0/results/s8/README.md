# S8: old vs. BP3D model, transport scenario

Reproduce (from `mehlissa2.0/run/`, after building into `<bin>`):

    ../tools/run_comparison.sh <bin> <out> 10 1000 1800
    python3 ../tools/compare_models.py <out> --figure <out>/s8_vergleich

Identical for all models: 1000 particles injected into the aorta ascendens,
1800 s, seeds 1-10, velocities by vessel type (10 / 3.7 cm/s), Kind-2
transit 4 s, heart 0.8 s per side, time step 1 s. Old model with its
literature transitions; BP3D with hybrid transitions (region shares of the
old model, d^3 or d^2 within regions). `summary.json` holds mean and standard
deviation over seeds. Run times are wall clock with 4 runs in parallel.
Vessel length of the BP3D model includes the geometric length of the 933
capillary transitions (not real vessel length).
