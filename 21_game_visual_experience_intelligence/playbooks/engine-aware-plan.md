# Playbook: Engine-Aware Visual Plan
1. Run `neuroforge gvei engines` and `neuroforge gvei plan --request "<request>"` (with current/target/references if available).
2. Verify engine detection evidence and renderer (e.g. Godot Forward+ vs mobile/gl_compatibility; Unreal version; Unity pipeline).
3. Review cheap-first actions: lighting key/fill/rim + soft shadows, restrained atmosphere/color grading, material roughness/normal/weathering, environment variation, composition/camera, motion fixes, performance measurement.
4. Engine upgrade stays `recommended=false` unless explicitly requested and evidenced; high-impact items require approval + backup + ERE plan.
5. Implement only approved low-cost reversible items first; capture before/after screenshots with identical camera/settings and frame time.
