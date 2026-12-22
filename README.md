# NeuroForge v2

**Version 2.0.0-beta.1** · AI-First, NeuroForge-Assisted · An ICM workspace that is also the engine.

NeuroForge v2 replaces a large Python-only prompt and analysis stack with an interpretable **framework of Markdown route cards, playbooks, cited knowledge, templates and workbooks** plus a small deterministic runtime. The map tells an AI where to look; the runtime scans projects, runs real checks and records evidence. It does not hide the rules in code.

> The user's request is not the complete specification. The AI and human keep decision authority.

## How it works

```mermaid
flowchart LR
  U[User request] --> A[AGENTS.md + MAP.md]
  A --> R[01_intake/ROUTING.md]
  R --> P[Selected CONTEXT cards + references]
  P --> T[Thin runtime: analyze / plan / impact / security / verify]
  P --> W[Model follows playbooks with native tools]
  T --> E[.neuroforge evidence + .neurocode project state]
  W --> E
  E --> G{Quality Gate}
  G -->|PASS| D[Done with evidence]
  G -->|FAIL / INCOMPLETE| X[Debug or run missing check]
  X --> P
```

- **Master map**: [MAP.md](MAP.md) routes to 14 numbered areas; [AGENTS.md](AGENTS.md) is the small entry file every agent reads.
- **Factory vs product**: playbooks, knowledge and templates live in this repo. A target project gets `.neurocode` (human contract) and `.neuroforge/` (state, memory, missions, evidence).
- **Thin Python runtime**: no third-party runtime dependencies. It loads the maps, scans project trees, analyses impact, scans for risky patterns, runs real commands, evaluates the Quality Gate and speaks CLI + MCP.
- **Full legacy surface**: all v0.4.1 CLI command names and all 14 MCP tools have a documented v2 home in [12_capabilities/legacy-command-map.md](12_capabilities/legacy-command-map.md) and `12_capabilities/capability_matrix.xlsx`.
- **ICM attribution**: the workspace method follows the open ICM (Interpretable Context Methodology) skill `icm-architect` (MIT, Jake Van Clief) and includes adapted link/index scripts. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Quick start (source)

```powershell
cd D:\NeuroForge-v2
python -m pip install -e .
python -m neuroforge version
python -m neuroforge map --json
python -m neuroforge route "باگ ورود کاربران را رفع کن" --json
python -m neuroforge init --project D:\path\to\project
python -m neuroforge analyze --project D:\path\to\project --json
python -m neuroforge plan --project D:\path\to\project --json -- "یک قابلیت جدید اضافه کن"
python -m neuroforge verify --project D:\path\to\project --label demo --test-cmd "python -m pytest -q" --json
```

If the package is not installed, run from the repo root with `python -m neuroforge` after `pip install -e .` or set `PYTHONPATH=src`. The runtime locates the workspace automatically from this repo (or from `NEUROFORGE_HOME`).

## Workspace tools

```powershell
python -I _tools/links.py
python -I _tools/index.py 00_identity 05_implementation 12_capabilities
python -I _tools/validate_map.py
python -I _tools/walk_test.py
python -I _tools/make_workbooks.py
```

- `links.py`: checks relative links and declared inputs (adapted from ICM).
- `index.py`: writes `_index.md` from note frontmatter (adapted from ICM).
- `validate_map.py`: checks every `MAP.md` route resolves, every numbered folder has `CONTEXT.md`, every legacy command and MCP tool is covered, and project metadata templates exist.
- `walk_test.py`: cold walk test using only files: can a stranger orient in two hops and reach checks?
- `make_workbooks.py`: rebuilds the `.xlsx` workbooks from Markdown sources.

## Runtime commands (Studio-critical)

| Command | Purpose |
|---|---|
| `route "request"` / `context "request"` | choose maps and print the small steering pack |
| `analyze --project P` | fresh deterministic architecture index |
| `plan --project P -- "request"` | mode, route, blueprint, requirements, gate `INCOMPLETE` |
| `impact --project P files...` | blast radius and affected tests/routes |
| `security --project P` | static secret/risky-pattern scan |
| `verify --project P --test-cmd ...` | real checks + Quality Gate (`PASS` only on exit 0) |
| `deps --project P` | dependency inventory from manifests |
| `assist` | AI-first assistance contract and capability list |
| `mcp --project P` | 14-tool JSON-RPC stdio server |
| `status`, `init`, `memory`, `product`, `maturity`, `benchmark-ai-first` | supporting deterministic tools |

Legacy command names are accepted. Implemented ones run; playbook-only ones return a clear route card rather than pretending to automate model judgment. See [12_capabilities/legacy-command-map.md](12_capabilities/legacy-command-map.md).

## Studio Beta

The companion `D:\NeuroForge-Studio-Beta` repository uses this engine through the existing `NeuroForgeBridge` contract (`plan`, `analyze`, `security`, `verify`, `impact`, `deps`, `assist`, `mcp`). It has its own product identity, data directory and install location so stable NeuroForge Studio stays installed beside it. See [12_capabilities/studio-integration.md](12_capabilities/studio-integration.md).

## Tests

```powershell
python -m pytest tests -q
```

Tests cover route selection, link integrity, the workspace walk, project initialization, scanning, impact, security, Quality Gate pass/fail/incomplete behavior, MCP protocol shape, and Studio bridge JSON compatibility.

MIT licensed. See [LICENSE](LICENSE).
