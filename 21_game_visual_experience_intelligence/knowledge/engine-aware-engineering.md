# Engine-Aware Visual Engineering
Detect the real engine before advice: Godot (project.godot, rendering_method), Unreal (*.uproject, EngineAssociation), Unity (ProjectSettings/ProjectVersion.txt, Assets/), else unknown honestly.
Never assume engine upgrade, renderer switch, RHI change, ray tracing, Nanite/Lumen or HDRP is the answer to "better graphics". First check lighting, materials, composition, environment variation, camera and animation.
Engine notes:
- Godot: Forward+ gives SDFGI/VoxelGI/SSR/volumetric fog; mobile/gl_compatibility are more limited. Use WorldEnvironment (sky, ambient, fog, glow restrained, tonemap ACES/AgX), soft shadows, PBR StandardMaterial3D/ORM, MultiMesh vegetation. Changing rendering_method or enabling SDFGI on web/mobile needs explicit approval + performance evidence.
- Unreal: combine multiple local lights + sky/atmosphere/fog + Post Process Volume (exposure, bloom restrained, grading, AO) to boost edge detail (as in before/after lighting examples); Material Instances with roughness/normal/dirt/weathering variation; PCG/foliage variation; Lumen/Nanite are optional and hardware-dependent, never automatic requirements. Changing Default RHI/renderer or engine version requires approval/ERE migration plan.
- Unity: URP/HDRP Lit materials (smoothness/normal/detail/weathering), mixed lighting + baked GI + probes, Post-process Volume, Terrain details, GPU instancing; do not switch pipelines for a visual tweak.
High-impact changes (pipeline, renderer, engine version, mass asset replacement) always need evidence, approval and reversibility.
