# Third-party notices

NeuroForge v2 adapts ideas and a few small utility patterns from the following MIT-licensed work:

## icm-architect / Interpretable Context Methodology

- Repository: https://github.com/RinDig/icm-architect
- Method paper: Interpretable Context Methodology: Folder Structure as Agent Architecture (Van Clief & McDermott, arXiv:2603.16021)
- License: MIT, Copyright (c) 2026 Jake Van Clief

`_tools/links.py` and `_tools/index.py` are adapted from the `scripts/` standard-library utilities in that repository. The workspace organization (small entry file, numbered stages, per-folder contracts, factory/product separation, walk test) follows the ICM method. NeuroForge-specific routing, playbooks, runtime, CLI, MCP server and tests are original to NeuroForge v2.

MIT License text of icm-architect:

```
MIT License

Copyright (c) 2026 Jake Van Clief

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## NeuroForge v1 knowledge and domain packs

The cited engineering corpus notes in `08_knowledge/corpus/` and domain requirements in `09_product/packs/` are carried forward from MIT-licensed NeuroForge v0.4.1 (Copyright (c) 2026 NeuroForge contributors) and converted into readable Markdown cards for v2.

## anti-slop (Miqdad Badjuber)

- Repository: https://github.com/miqdadbadjuber/anti-slop
- Author: Miqdad Badjuber (antislop)
- License: MIT, Copyright (c) 2026 Miqdad Badjuber (antislop)

The upstream anti-slop rulebook, skills and README are vendored unchanged under `23_anti_slop/vendor/anti-slop/` (see that folder for LICENSE). The deterministic NF-24 reviewer in `src/neuroforge/antislop.py`, the `neuroforge antislop` CLI command, the `antislop` MCP tool, planner routing and tests are original NeuroForge v2 integration code; each AS rule cites the upstream R-rule it maps to. anti-slop is a filter and does not, by itself, define the visual design direction of a product.

MIT License text of anti-slop:

```
MIT License

Copyright (c) 2026 Miqdad Badjuber (antislop)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
