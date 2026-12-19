# Licenses of the body models

The simulator code of this repository is licensed under the GNU GPL v2 (see
`LICENSE` in the repository root). The model data in this folder are
licensed as follows.

## `old95/` - 95-segment model

Creative Commons Attribution 4.0 International (CC BY 4.0),
https://creativecommons.org/licenses/by/4.0/.
Attribution: cite R. Wendt and S. Fischer, "MEHLISSA: A Medical Holistic
Simulation Architecture for Nanonetworks in Humans," NANOCOM 2020,
doi: 10.1145/3411295.3411305.

## `bp3d/` - BodyParts3D-based whole-body model

Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0),
https://creativecommons.org/licenses/by-sa/4.0/.

The model is an adaptation of BodyParts3D:
- BodyParts3D 4.0 (isa_BP3D_4.0_obj_99): "BodyParts3D, (c) The Database
  Center for Life Science licensed under CC Attribution 4.0 International."
- Dural sinuses and cerebral veins from Anatomography / BodyParts3D 4.3i,
  whose download page names "BodyParts3D, Copyright (c) 2008 The Database
  Center for Life Science, licensed under CC Attribution-ShareAlike 2.1
  Japan." Because of this ShareAlike part the whole model is released under
  CC BY-SA 4.0 (a later version with the same license elements, as allowed
  by CC BY-SA 2.1). Clarification with DBCLS is pending; if version 4.3i is
  also covered by CC BY 4.0, this model will be relicensed under CC BY 4.0.

Changes made: centre lines and diameters extracted from the meshes, vessels
connected into a closed circulation, gap fills for missing vessels,
capillary transitions, left cerebral veins mirrored, flow and transit-time
parameters added (see `docs/model_generation.md`).

Attribution: cite BodyParts3D (N. Mitsuhashi et al., Nucleic Acids Research
37 (2009), D782-D785) and the model paper (R. Wendt and S. Fischer, "From
Anatomical Meshes to Particle Transport: A 3D Whole-Body Vascular Model for
In-Body Nanonetwork Simulation," submitted).
