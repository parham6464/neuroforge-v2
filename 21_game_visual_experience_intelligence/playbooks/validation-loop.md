# Playbook: Visual Validation Loop
1. Capture current output at fixed camera/FOV/time-of-day/post settings.
2. Apply one planned change batch; capture after output and frame time.
3. Compare per dimension (not one overall score): lighting, materials, naturalism, architecture, composition, motion, performance.
4. Record via `neuroforge gvei validate --validation JSON` with before/after evidence and structured observations + verdict (improved/partial/not_improved/worse).
5. If partial: name exactly what still differs (e.g. "lighting better, materials still plastic") and pick the next targeted action; if worse, record rejected experiment and revert via Git/backup.
6. Without real output evidence → not_performed/unverified. Shader compiling or tests passing is not visual validation.
