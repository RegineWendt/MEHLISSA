# Literature

Publications on BloodVoyagerS, MEHLISSA and their applications. Papers whose
publisher version may not be redistributed are listed with their abstract
and DOI; the ACM Digital Library is free to read since 1 January 2026.

## Files in this folder

| File | Reference | License |
|---|---|---|
| `MEHLISSA 2.0 Accelerating Full-body Molecular Communication Simulations.pdf` | L. Y. Debus, R. Wendt, S. Fischer, F. Dressler, NANOCOM 2025 (poster), pp. 171-172, doi: [10.1145/3760544.3765642](https://doi.org/10.1145/3760544.3765642) | copyright held by the authors |
| `Nanodevice-Based Continuous LDL Surveillance for Cardiovascular Disease Prevention.pdf` | R. Wendt, F.-L. Lau, S. Fischer, NANOCOM 2026, pp. 52-58, doi: [10.1145/3818305.3830248](https://doi.org/10.1145/3818305.3830248) | CC BY 4.0 |
| `Diss_WENDT_Simulationchapters.pdf` | R. Wendt, "Einsatz von Nanotechnologien in der Präzisionsmedizin," dissertation, Universität zu Lübeck, 2024 (simulation chapters) | author |

## Further publications (DOI only)

**R. Wendt and S. Fischer, "MEHLISSA: A Medical Holistic Simulation
Architecture for Nanonetworks in Humans,"** NANOCOM 2020, pp. 1-6,
doi: [10.1145/3411295.3411305](https://doi.org/10.1145/3411295.3411305).
> In this paper, we present a complex framework, which is primarily designed
> to model and simulate the structures of and the processes in the human body
> and the interaction of nanobots with it. Medical nanobots are envisioned to
> perform their work in the body, for example by recognizing and destroying
> cancer cells. They are generally attributed an important role in a future
> precision medicine-based health system. It is crucial to simulate the use of
> nanobots in a human body before they are actually used. However, only with a
> comprehensive body simulation framework, like the presented medical holistic
> simulation architecture (MEHLISSA), it is possible to achieve meaningful
> results. As we model the human body as close to reality as feasible, this
> allows for reliable statements about the effectiveness and efficiency of the
> use of nanobots in vivo. To illustrate the advantages of an holistic
> simulation, we discuss the use case of metastasis prevention modelled in
> MEHLISSA.

**R. Geyer, M. Stelzner, F. Büther and S. Ebers, "BloodVoyagerS - Simulation
of the work environment of medical nanobots,"** NANOCOM 2018,
doi: [10.1145/3233188.3233196](https://doi.org/10.1145/3233188.3233196).

> The simulation of nanobots in their working environment is crucial to
> promote their application in the medical context. Several simulators for
> nanonetworks investigate new communication paradigms at nanoscale.
> However, the influence of the environment, namely the human body, on the
> movement and communication of nanobots was rarely considered so far. We
> propose a framework for simulating medical nanonetworks, which integrates
> a nanonetwork simulator with a body simulator. We derive requirements for
> a body model that forms the basis for our prototypical implementation of
> the body simulator BloodVoyagerS as part of the network simulator ns-3. An
> evaluation shows that BloodVoyagerS successfully moves nanobots in the
> simulated cardiovascular system. After about 7 minutes, the nanobot
> distribution reaches a dynamic equilibrium. The prototype shows promise to
> provide a more realistic full-body simulation to investigate movement and
> communication of nanobots in medical applications.

**R. Wendt, C. Deter and S. Fischer, "BVS-Vis: A Web-based Visualizer for
BloodVoyagerS,"** NANOCOM 2020, pp. 1-2,
doi: [10.1145/3411295.3411300](https://doi.org/10.1145/3411295.3411300).

> BloodVoyagerS (BVS) is an ns-3 module that simulates the global movement
> of nanobots in the human body. The BloodVoyagerS Visualizer (BVS-Vis) is a
> multi-platform visualization tool for result files of BVS. BVS-Vis shows
> the distribution of the simulated nanobots over time in a three-dimensional
> cardiovascular model. The animation can be rotated, moved, zoomed in and it
> is possible to navigate through different time steps. For a quick
> interpretation of simulation results, a heat map of the nanobots
> concentration can be generated via post-processing. BVS-Vis is available as
> a website and as a complete docker-compose setup. It increases the workflow
> with BVS significantly and enables quick analysis of simulation results.

**R. Wendt, F.-L. Lau, L. Unger and S. Fischer, "Proteome Fingerprinting as
a Localization Scheme for Nanobots,"** NANOCOM 2023, pp. 27-32,
doi: [10.1145/3576781.3608728](https://doi.org/10.1145/3576781.3608728).

> The localization of nanobots in the human body is a crucial element to
> enable diagnostic ability. Current localization schemes for nanobots
> primarily rely on mathematical principles, but our proposed approach
> offers a different perspective. In this paper, we present a completely
> novel idea to locate nanobots within the human body by employing local
> pattern recognition based on unique fingerprints. We thoroughly
> investigate and assess various substances in the vicinity of nanobots to
> develop distinctive fingerprints for all major tissues. Among the
> candidates, we identify the human proteome as the most suitable option
> due to its high tissue specificity. Through our research, we determine
> unique combinations of protein-coding genes, ensuring exclusive
> localization for each specific body region. Each tissue's optimal
> fingerprint consists of only two protein-coding genes, which do not
> intersect with other tissues, further guaranteeing accurate localization.
> We propose the detection of these fingerprints by using DNA-based
> nanonetworks, enabling targeted drug delivery and facilitating the precise
> localization of nanobots or their measurements within the human body.

**R. Wendt, F.-L. Lau, L. Unger and S. Fischer, "Proteome Fingerprinting:
Localization of Nanobots in the Cardiovascular System,"** IEEE Transactions
on Molecular, Biological, and Multi-Scale Communications, vol. 12, 2026,
pp. 1289-1302, doi: [10.1109/TMBMC.2026.3745263](https://doi.org/10.1109/TMBMC.2026.3745263)
(open access).

> Localization of nanobots within the human body is essential for effective
> diagnostics. While current methods rely on mathematical principles, we
> propose a novel approach utilizing local pattern recognition based on unique
> tissue fingerprints. We explore various substances to develop distinct
> fingerprints for major tissues, finding the human proteome most suitable due
> to its high tissue specificity. Through our research, we identify unique
> combinations of protein-coding genes for each body region, ensuring precise
> localization. Our algorithm determines that using only two genes per tissue
> yields a reasonable fingerprint with high accuracy and no overlap. We suggest
> detecting these fingerprints using DNA-based nanonetworks, enabling targeted
> drug delivery and facilitating the precise localization of nanobots or their
> measurements within the human body. We simulate the formation of fingerprint
> message molecules in combination with a disease marker initially in the
> ktHAM simulator. Subsequently, we conduct simulations in the cardiovascular
> system using an extension of the nanonetwork simulator BloodvoyagerS. We
> show that successful detection of disease markers and their localization in
> nine organs can be communicated externally within minutes using proteome
> fingerprinting. Our approach offers a promising avenue for advancing nanobot
> localization in medical applications.
