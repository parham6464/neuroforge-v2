# Playbook: Reference to Visual Spec
1. Collect references with explicit roles (lighting / architecture / material / vegetation / overall ...).
2. Use host AI vision (or owner notes) to fill observable fields: lighting, shadows, palette, materials, architecture, composition, atmosphere, camera, detail distribution, mood. Static GVEI never fabricates these from pixels.
3. Run `neuroforge gvei reference --references refs.json --json`; confirm each reference's transfer_these and keep_unchanged.
4. Resolve conflicts by role priority; record what is assumed vs observed; never claim exact shader params/texture resolution/polygon counts from a picture.
5. Save approved references into the project Visual Bible (`gvei bible`).
