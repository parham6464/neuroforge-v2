# Causal Graph & Git-aware Change Safety (inspired by Graphify)
A graphify-inspired, local, deterministic graph: no LLM, no vector store, every edge tagged EXTRACTED or INFERRED (graphify concepts: explained edges, god nodes, subsystems, JSON + report + interactive HTML, incremental update). Adapted to NeuroForge's dependency-free runtime.

## Model
- File nodes + `imports` edges resolved by `scan_project` (EXTRACTED).
- `calls_api` edges inferred from literal frontend URLs matching declared routes (INFERRED, 0.6).
- Hot files = highest indegree (load-bearing). God nodes = highest total degree. Subsystems = deterministic label propagation.
- Blast cone: reverse traversal from diff seed files (up to 6 hops) = files that transitively depend on changed files; includes affected tests/routes/models.

## Commands
- `neuroforge graph --project P --json` — build/update graph, write `.neuroforge/graph/graph.json`, `GRAPH_REPORT.md` and standalone `index.html`.
- `neuroforge graph --project P --html --output <file>` — custom HTML output path.
- `neuroforge graph --project P --diff-file change.diff --json` — blast analysis from a real diff (`+++ b/path`, `diff --git a/x b/x`, `*** Update File:`).
- `neuroforge graph --project P --changed-file src/a.py --max-nodes 300 --json` — blast for explicit files; oversized repos keep the most connected `max_nodes`.
- Auto-update: `graph`/`plan` refresh a saved graph when the fingerprint (size+mtime) changed; Studio refreshes the graph when project files change or before a prompt.
- Standalone HTML: dark Cartographer-style layout — STATS, HOT FILES, interactive SVG (zoom/pan/select), SUBSYSTEMS, NOTHING SELECTED inspector, BLAST A DIFF with examples and colored legend (hot / selected / blast cone / seed). No external assets, works offline via file://.

## Git helpers (`neuroforge git ...`)
Local-only and identity-preserving:
- `status` — branch/head/dirty/staged/untracked/remotes/operations in progress.
- `identity` — local vs global vs effective config and last commit Author/Committer; reports missing/mismatched/agent-like identity; never changes config or history.
- `log --limit N`
- `checkpoint --message M` — stages and commits with the repository's existing identity (refuses without configured identity); never pushes.
- `restore --ref R --confirm [--no-backup]` — preview first without confirm; destructive `git reset --hard` only with explicit confirmation; keeps a safety stash of dirty work when possible; never touches remotes.

## Policy
No remote push, no force-push, no history rewriting by these helpers. Restores and checkpoints in Studio always show preview/require user intent.
