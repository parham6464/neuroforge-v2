"""Capability E · Engineering Reproducibility.

Builds a secret-free environment manifest from real repository evidence, detects
environment drift (runtime, lockfiles, Docker/CI, documented configuration), diagnoses
"works here, fails there" symptoms from drift evidence and produces reproduction reports.
It never runs installs, changes environments or prints environment values.
"""
from __future__ import annotations

import hashlib
import json
import platform
import re
import sys
from pathlib import Path
from typing import Any

from .nfutil import now, read, safe_neuroforge_path, safe_project_state_path, semver_tuple, walk_files, write_json

LOCKFILES = {
    "poetry.lock": ("python", "poetry"), "uv.lock": ("python", "uv"), "Pipfile.lock": ("python", "pipenv"),
    "requirements.txt": ("python", "pip"), "package-lock.json": ("node", "npm"), "npm-shrinkwrap.json": ("node", "npm"),
    "yarn.lock": ("node", "yarn"), "pnpm-lock.yaml": ("node", "pnpm"), "bun.lockb": ("node", "bun"), "bun.lock": ("node", "bun"),
    "pubspec.lock": ("dart", "pub"), "Cargo.lock": ("rust", "cargo"), "go.sum": ("go", "go"), "composer.lock": ("php", "composer"),
    "Gemfile.lock": ("ruby", "bundler"), "gradle.lockfile": ("java", "gradle"),
}
ENV_REF_RE = re.compile(r"""(?:os\.environ(?:\.get)?\s*[\[(]\s*|os\.getenv\s*\(\s*|process\.env\.|process\.env\[)\s*['"]([A-Z][A-Z0-9_]{2,})['"]""")
ENV_DOC_LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Z][A-Z0-9_]{2,})\s*=")
SENSITIVE_KEY_RE = re.compile(r"(?i)(SECRET|TOKEN|PASSWORD|PASSWD|KEY|CREDENTIAL|AUTH|DSN|DATABASE_URL|PRIVATE)")
DB_HINTS = {"postgres": "PostgreSQL", "postgresql": "PostgreSQL", "psycopg": "PostgreSQL", "mysql": "MySQL/MariaDB", "mariadb": "MySQL/MariaDB", "sqlite": "SQLite", "mongo": "MongoDB", "redis": "Redis", "celery": "Celery worker", "elasticsearch": "Elasticsearch", "supabase": "Supabase", "firebase": "Firebase"}


def _sha256(path: Path, limit: int = 4_000_000) -> str:
    try:
        data = path.read_bytes()[:limit]
        return hashlib.sha256(data).hexdigest()
    except OSError:
        return ""


def _find_files(project: Path, names: set[str]) -> list[str]:
    out = []
    for p in walk_files(project, include_tests=True, max_files=8000):
        if p.name in names:
            out.append(p.relative_to(project).as_posix())
    return sorted(out)


def _read_package_json(project: Path) -> dict[str, Any]:
    """Read a bounded package.json without crashing on malformed/large/non-object JSON."""
    pkg = project / "package.json"
    if not pkg.is_file() or pkg.is_symlink():
        return {}
    try:
        raw = pkg.read_bytes()[:2_000_000]
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _package_dependencies(data: dict[str, Any]) -> dict[str, Any]:
    deps: dict[str, Any] = {}
    for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        block = data.get(section)
        if isinstance(block, dict):
            deps.update(block)
    return deps


def _read_locked_versions(project: Path) -> dict[str, str]:
    versions: dict[str, str] = {}
    req = project / "requirements.txt"
    if req.is_file():
        for line in read(req, 200_000).splitlines():
            m = re.match(r"^\s*([A-Za-z0-9_.-]+)\s*==\s*([^\s;#]+)", line)
            if m:
                versions[m.group(1).lower().replace("_", "-")] = m.group(2)
    data = _read_package_json(project)
    if data:
        for section in ("dependencies", "devDependencies"):
            block = data.get(section)
            if isinstance(block, dict):
                for name, ver in block.items():
                    versions[str(name).lower()] = str(ver)
    return versions


def _env_keys(project: Path) -> dict[str, Any]:
    documented: dict[str, str] = {}
    referenced: dict[str, list[str]] = {}
    sources: list[str] = []
    for name in (".env.example", ".env.sample", ".env.template", "env.example", ".env.dist"):
        p = project / name
        if not p.is_file():
            continue
        sources.append(name)
        for line in read(p, 100_000).splitlines():
            m = ENV_DOC_LINE_RE.match(line)
            if m:
                key = m.group(1)
                val = line.split("=", 1)[1].strip().strip('"\'')
                # Never keep values that look like real secrets; only keep obviously public flags for documentation.
                safe_val = val if (not SENSITIVE_KEY_RE.search(key) and len(val) <= 40 and re.fullmatch(r"[A-Za-z0-9_./:-]*", val or "")) else ""
                documented[key] = safe_val
    # docker-compose environment blocks (keys only)
    for name in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
        p = project / name
        if p.is_file():
            text = read(p, 120_000)
            for m in re.finditer(r"(?m)^\s{4,}([A-Z][A-Z0-9_]{2,})\s*:", text):
                documented.setdefault(m.group(1), "")
    for p in walk_files(project, include_tests=False, max_files=6000):
        if p.suffix.lower() not in {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".dart", ".go", ".rb", ".php"}:
            continue
        rel = p.relative_to(project).as_posix()
        if rel.startswith(("scripts/", "docs/", "examples/", "tests/", ".neuroforge/")):
            continue
        text = read(p, 150_000)
        for key in sorted(set(ENV_REF_RE.findall(text))):
            referenced.setdefault(key, []).append(rel)
    undocumented = sorted(k for k in referenced if k not in documented)
    return {
        "documented": {k: documented[k] for k in sorted(documented)},
        "documented_keys": sorted(documented),
        "referenced": referenced,
        "referenced_keys": sorted(referenced),
        "undocumented_keys": undocumented,
        "sources": sources,
        "values_included": False,
        "note": "Only key names and non-sensitive defaults are recorded; secret values are never read into the manifest.",
    }


def _parse_requires_python(text: str) -> dict[str, Any]:
    m = re.search(r"(?m)^\s*requires-python\s*=\s*['\"]([^'\"]+)['\"]", text)
    if not m:
        return {}
    spec = m.group(1).strip()
    nums = re.findall(r"(\d+)\.(\d+)", spec)
    return {"constraint": spec, "min_major_minor": ".".join(nums[0]) if nums else "", "source": "pyproject.toml requires-python"}


def _parse_dockerfile(project: Path) -> dict[str, Any]:
    info: dict[str, Any] = {}
    for name in ("Dockerfile", "dockerfile", "Dockerfile.prod", "Dockerfile.dev"):
        p = project / name
        if not p.is_file():
            continue
        text = read(p, 120_000)
        stages = []
        for m in re.finditer(r"(?im)^\s*FROM\s+(--platform=\S+\s+)?([^\s]+)(?:\s+AS\s+(\S+))?", text):
            stages.append({"platform": (m.group(1) or "").replace("--platform=", "").strip(), "image": m.group(2), "stage": (m.group(3) or "").strip()})
        system_packages: list[str] = []
        for m in re.finditer(r"(?im)(?:apt-get|apk\s+add|yum|dnf)\s+(?:install|add)\b[^\n\\]*(?:\\\n[^\n]*)*", text):
            system_packages += [pkg for pkg in re.findall(r"[a-z][a-z0-9+.-]{1,}", m.group(0).replace("\\\n", " ")) if pkg not in {"apt", "get", "install", "apk", "add", "yum", "dnf", "y", "yes", "no", "update", "upgrade", "clean", "rm", "rf", "var", "lib", "lists", "cache"}][:20]
        info[name] = {"stages": stages, "base_images": [s["image"] for s in stages], "system_packages": sorted(set(system_packages))[:30], "has_platform_constraint": any(s["platform"] for s in stages), "user": (re.search(r"(?im)^\s*USER\s+(\S+)", text) or [None, ""])[1] if re.search(r"(?im)^\s*USER\s+(\S+)", text) else ""}
    return info


def _parse_compose(project: Path) -> dict[str, Any]:
    services: dict[str, Any] = {}
    for name in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
        p = project / name
        if not p.is_file():
            continue
        text = read(p, 120_000)
        lines = text.splitlines()
        in_services = False
        current = ""
        for line in lines:
            if re.match(r"^services:\s*$", line):
                in_services = True
                continue
            if in_services and re.match(r"^\S", line):
                in_services = False
            if not in_services:
                continue
            m = re.match(r"^  ([A-Za-z0-9_.-]+):\s*$", line)
            if m:
                current = m.group(1)
                services[current] = {"image": "", "ports": [], "depends_on": []}
                continue
            if not current:
                continue
            im = re.search(r"^\s+image:\s*([^\s#]+)", line)
            if im:
                services[current]["image"] = im.group(1).strip("\"'")
        break
    return services


def build_environment_spec(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    pyproject = read(project / "pyproject.toml", 120_000) if (project / "pyproject.toml").is_file() else ""
    pkg = _read_package_json(project)
    pubspec = read(project / "pubspec.yaml", 80_000) if (project / "pubspec.yaml").is_file() else ""
    lockfiles_found = []
    for p in walk_files(project, include_tests=True, max_files=8000):
        if p.name in LOCKFILES:
            r = p.relative_to(project).as_posix()
            if len(Path(r).parts) <= 3:
                lockfiles_found.append({"path": r, "ecosystem": LOCKFILES[p.name][0], "manager": LOCKFILES[p.name][1], "sha256": _sha256(p), "size": p.stat().st_size})
    lockfiles_found.sort(key=lambda x: x["path"])
    manifests = []
    for name in ("pyproject.toml", "requirements.txt", "requirements-dev.txt", "Pipfile", "package.json", "pubspec.yaml", "Cargo.toml", "go.mod", "composer.json", "Gemfile", "pom.xml", "build.gradle", "build.gradle.kts"):
        if (project / name).is_file():
            manifests.append({"file": name, "sha256": _sha256(project / name, 500_000)})
    runtimes: dict[str, Any] = {
        "os": {"system": platform.system(), "release": platform.release(), "machine": platform.machine()},
        "host_manifest_generator": {"python": sys.version.split()[0], "note": "Generator host only; project runtimes below come from repository files."},
        "python": {}, "node": {}, "dart": {},
    }
    if (project / ".python-version").is_file():
        runtimes["python"]["version_file"] = read(project / ".python-version", 200).strip().splitlines()[0] if read(project / ".python-version", 200).strip() else ""
    rp = _parse_requires_python(pyproject)
    if rp:
        runtimes["python"]["requires_python"] = rp
    if (project / "runtime.txt").is_file():
        runtimes["python"]["runtime_txt"] = read(project / "runtime.txt", 200).strip()
    for name in (".nvmrc", ".node-version"):
        if (project / name).is_file():
            runtimes["node"]["version_file"] = read(project / name, 200).strip()
    if pkg.get("engines"):
        runtimes["node"]["engines"] = pkg["engines"]
    if pkg.get("packageManager"):
        runtimes["node"]["packageManager"] = pkg["packageManager"]
    pubb = re.search(r"(?ms)^environment:\s*\n\s*sdk:\s*['\"]?([^'\"\n]+)", pubspec)
    if pubb:
        runtimes["dart"]["sdk"] = pubb.group(1).strip()
    dockerfiles = _parse_dockerfile(project)
    images = [img for info in dockerfiles.values() for img in info.get("base_images", [])]
    for image in images:
        low = image.lower()
        if "python" in low:
            runtimes["python"]["docker_image"] = image
        if "node" in low:
            runtimes["node"]["docker_image"] = image
        if "dart" in low:
            runtimes["dart"]["docker_image"] = image
    compose = _parse_compose(project)
    # database / service hints from explicit evidence only
    haystack = " ".join([
        read(project / "README.md", 30_000) if (project / "README.md").is_file() else "",
        pyproject, json.dumps(pkg), pubspec, " ".join(services.get("image", "") for services in compose.values()),
    ]).lower()
    for cfg in ("settings.py", "config.py", "database.py", "application.properties", "application.yml", "application.yaml"):
        for p in project.rglob(cfg):
            if ".venv" not in p.parts and "node_modules" not in p.parts:
                haystack += " " + read(p, 30_000).lower()
                break
    detected_services = sorted({label for hint, label in DB_HINTS.items() if hint in haystack})
    env = _env_keys(project)
    docker = {"dockerfiles": dockerfiles, "compose_services": compose, "has_docker": bool(dockerfiles or compose)}
    ci_files = [p.relative_to(project).as_posix() for p in walk_files(project, max_files=8000) if p.relative_to(project).as_posix().startswith((".github/workflows/", ".gitlab-ci", "azure-pipelines", "Jenkinsfile", ".circleci/"))]
    build_commands = {}
    scripts = pkg.get("scripts") if isinstance(pkg.get("scripts"), dict) else {}
    for key in ("build", "test", "lint", "dev", "start"):
        if scripts.get(key):
            build_commands[f"node:{key}"] = f"npm run {key}" if key != "test" else "npm test"
    if pyproject:
        build_commands["python:tests"] = "python -m pytest" if (project / "tests").is_dir() or "[tool.pytest" in pyproject else ""
    if (project / "pubspec.yaml").is_file():
        build_commands["dart:tests"] = "flutter test" if "flutter:" in pubspec else "dart test"
    build_commands = {k: v for k, v in build_commands.items() if v}
    spec = {
        "ok": True,
        "domain": "Reproducibility",
        "project": str(project),
        "generated_at": now(),
        "os": runtimes["os"],
        "runtimes": runtimes,
        "package_managers": sorted({lk["manager"] for lk in lockfiles_found} | ({"pip"} if (project / "requirements.txt").is_file() else set()) | ({"npm"} if (project / "package.json").is_file() and not any(lk["ecosystem"] == "node" for lk in lockfiles_found) else set())),
        "lockfiles": lockfiles_found,
        "manifests": manifests,
        "dependencies": _read_locked_versions(project),
        "docker": docker,
        "database_and_services": {"detected": detected_services, "evidence": "README/manifests/docker-compose images/config files; conservative keyword evidence only"},
        "external_service_env_keys": [k for k in env["referenced_keys"] if any(tag in k for tag in ("API", "URL", "HOST", "DSN", "SMTP", "REDIS", "DATABASE", "MONGO", "AWS", "S3", "STRIPE", "OPENAI", "ANTHROPIC", "GEMINI", "ZAI", "GITHUB"))],
        "env": env,
        "ci": ci_files,
        "build": build_commands,
        "hardware_constraints": {"docker_platform": sorted({s.get("platform") for info in dockerfiles.values() for s in info.get("stages", []) if s.get("platform")})},
        "secrets_included": False,
        "unresolved_assumptions": [
            "Runtime availability on the target machine is not verified by reading manifests.",
            "Database/server versions are inferred from images and config mentions; exact versions require inspecting running services.",
            "Environment values are intentionally excluded; only key names are recorded.",
        ],
    }
    if not (lockfiles_found or manifests or docker["has_docker"] or env["referenced_keys"]):
        spec["note"] = "No manifests, lockfiles, Docker config or environment references were found; reproducibility evidence is limited."
    return spec


def _install_steps(spec: dict[str, Any]) -> list[str]:
    steps: list[str] = []
    managers = set(spec.get("package_managers") or [])
    lock_paths = [lk["path"] for lk in spec.get("lockfiles") or []]
    if any(p.endswith("uv.lock") for p in lock_paths) or "uv" in managers:
        steps.append("Install Python dependencies reproducibly: `uv sync --locked`")
    elif any(p.endswith("poetry.lock") for p in lock_paths) or "poetry" in managers:
        steps.append("Install Python dependencies reproducibly: `poetry install --no-root`")
    elif any(p.endswith("Pipfile.lock") for p in lock_paths) or "pipenv" in managers:
        steps.append("Install Python dependencies: `pipenv sync --dev`")
    elif "requirements.txt" in [m["file"] for m in spec.get("manifests") or []]:
        steps.append("Create an isolated venv and install pinned dependencies: `python -m venv .venv` then `pip install -r requirements.txt` (unpinned without a lockfile)")
    if any(p.endswith("pnpm-lock.yaml") for p in lock_paths):
        steps.append("Install Node dependencies: `pnpm install --frozen-lockfile`")
    elif any(p.endswith("yarn.lock") for p in lock_paths):
        steps.append("Install Node dependencies: `yarn install --frozen-lockfile`")
    elif any(p.endswith(("package-lock.json", "npm-shrinkwrap.json")) for p in lock_paths):
        steps.append("Install Node dependencies: `npm ci`")
    elif any(m["file"] == "package.json" for m in spec.get("manifests") or []):
        steps.append("Install Node dependencies: `npm install` (no lockfile found — versions may drift)")
    if any(p.endswith("pubspec.lock") for p in lock_paths):
        steps.append("Install Dart/Flutter dependencies: `flutter pub get` (or `dart pub get`)")
    if any(p.endswith("Cargo.lock") for p in lock_paths):
        steps.append("Build Rust workspace with locked crates: `cargo build --locked`")
    if spec.get("docker", {}).get("compose_services"):
        steps.append("Or start the declared stack: `docker compose up --build` (services: " + ", ".join(sorted(spec["docker"]["compose_services"])) + ")")
    elif spec.get("docker", {}).get("has_docker"):
        steps.append("Or build the container: `docker build -t app .`")
    keys = spec.get("env", {}).get("documented_keys") or []
    if keys:
        steps.append("Copy the documented template (`.env.example`) and fill values securely; required key names: " + ", ".join(keys[:12]))
    elif spec.get("env", {}).get("referenced_keys"):
        steps.append("Create a local env file for referenced keys (none documented): " + ", ".join(spec["env"]["referenced_keys"][:12]))
    if spec.get("database_and_services", {}).get("detected"):
        steps.append("Provide the detected backing services before running integration flows: " + ", ".join(spec["database_and_services"]["detected"]))
    for key in ("python:tests", "node:test", "dart:tests"):
        if spec.get("build", {}).get(key):
            steps.append(f"Run tests: `{spec['build'][key]}`")
    if not steps:
        steps.append("No reproducible install/test commands could be derived from manifests; document setup manually.")
    return steps


def write_manifest(project_path: str | Path, *, output_dir: str | Path | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    spec = build_environment_spec(project)
    out = Path(output_dir).expanduser().resolve() if output_dir else safe_project_state_path(project, "repro")
    out.mkdir(parents=True, exist_ok=True)
    spec["install_steps"] = _install_steps(spec)
    spec["verification"] = [{"check": "manifest generation", "status": "passed", "evidence": "derived from real repository files (read-only)"}, {"check": "fresh-machine setup verification", "status": "not_run", "reason": "No install/build was executed by this read-only command."}]
    write_json(out / "environment.json", spec)
    lines = ["# Environment Manifest", "", f"- Project: `{project}`", f"- Generated: {spec['generated_at']}", f"- OS (generator host): {spec['os']['system']} {spec['os']['release']} ({spec['os']['machine']})", f"- Runtimes: `{json.dumps(spec['runtimes'], ensure_ascii=False)}`", f"- Package managers: {', '.join(spec['package_managers']) or 'unknown'}", "", "## Lockfiles", ""]
    lines += [f"- `{lk['path']}` ({lk['manager']}, {lk['ecosystem']}) sha256 `{lk['sha256'][:16]}…`" for lk in spec["lockfiles"]] or ["- None found"]
    lines += ["", "## Docker / CI", "", f"- Docker: {json.dumps(spec['docker'])}", f"- CI files: {', '.join(spec['ci']) or 'none'}", "", "## Environment keys (names only, no values)", ""]
    lines += [f"- `{k}`" for k in spec["env"]["documented_keys"] + [k for k in spec["env"]["undocumented_keys"]]] or ["- None"]
    lines += ["", "## External services / DB evidence", "", f"- {', '.join(spec['database_and_services']['detected']) or 'none detected'}", "", "## Unresolved assumptions", ""] + [f"- {x}" for x in spec["unresolved_assumptions"]]
    safe_neuroforge_path(out / "ENVIRONMENT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    repro_md = ["# Reproduction Report", "", f"- Project: `{project}`", f"- Generated: {spec['generated_at']}", "", "## Reproduction steps", ""] + [f"{i}. {s}" for i, s in enumerate(spec["install_steps"], 1)]
    repro_md += ["", "## Configuration requirements", ""] + ([f"- `{k}` (documented)" for k in spec["env"]["documented_keys"]] + [f"- `{k}` (referenced in code, not documented in a template)" for k in spec["env"]["undocumented_keys"]][:20] or ["- None detected"])
    repro_md += ["", "## External dependencies / services", ""] + ([f"- {x}" for x in spec["database_and_services"]["detected"]] or ["- None detected"]) + ["", "## Verification results", ""] + [f"- {v['check']}: **{v['status']}**" + (f" — {v.get('reason', '')}" if v.get("reason") else "") for v in spec["verification"]]
    repro_md += ["", "## Unresolved environmental assumptions", ""] + [f"- {x}" for x in spec["unresolved_assumptions"]] + ["", "No secret values are included in this report.", ""]
    safe_neuroforge_path(out / "REPRODUCTION.md").write_text("\n".join(repro_md), encoding="utf-8")
    spec["artifacts"] = {"directory": str(out), "environment_json": str(out / "environment.json"), "environment_md": str(out / "ENVIRONMENT.md"), "reproduction_md": str(out / "REPRODUCTION.md")}
    return spec


def _normalize_other(project: Path, other: str | Path | dict[str, Any]) -> dict[str, Any]:
    if isinstance(other, dict):
        return other
    p = Path(other).expanduser()
    if not p.is_absolute():
        p = (project / p).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def detect_drift(project_path: str | Path, other_manifest: str | Path | dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    spec = build_environment_spec(project)
    drifts: list[dict[str, Any]] = []
    counter = 0

    def add(kind: str, severity: str, subject: str, evidence: str, why: str, remediation: str) -> None:
        nonlocal counter
        counter += 1
        drifts.append({"id": f"DRIFT-{counter:02d}", "kind": kind, "severity": severity, "subject": subject, "evidence": evidence, "why_it_matters": why, "remediation": remediation})

    py = spec["runtimes"]["python"]
    if py.get("version_file") and py.get("requires_python", {}).get("constraint"):
        vf = semver_tuple(py["version_file"])
        cons = py["requires_python"]["constraint"]
        nums = [tuple(int(part) for part in m.split(".")) for m in re.findall(r"(\d+\.\d+(?:\.\d+)?)", cons)]
        if vf and nums:
            low = nums[0]
            if (vf[0], vf[1]) < (low[0], low[1] if len(low) > 1 else 0):
                add("runtime_mismatch", "high", "python", f".python-version={py['version_file']} but pyproject requires-python '{cons}'", "Interpreter version selection disagrees with the declared requirement; installs/tests may behave differently per machine.", "Align .python-version and requires-python, then verify in a clean environment.")
    if py.get("version_file") and py.get("docker_image"):
        vf = semver_tuple(py["version_file"])
        img = str(py["docker_image"])
        di = re.search(r"python:?(\d+)(?:\.(\d+))?", img)
        if vf and di and (vf[0], vf[1]) != (int(di.group(1)), int(di.group(2) or 0)):
            add("runtime_mismatch", "high", "python", f".python-version={py['version_file']} but Docker image is {img}", "Local interpreter and container interpreter differ; 'works on my machine' failures often come from this.", "Pin the Docker base image to the same Python minor version.")
    node = spec["runtimes"]["node"]
    eng = node.get("engines", {}).get("node") if isinstance(node.get("engines"), dict) else None
    if node.get("version_file") and eng:
        vf = semver_tuple(node["version_file"])
        en = semver_tuple(str(eng))
        if vf and en and vf[:2] != en[:2]:
            add("runtime_mismatch", "high", "node", f".nvmrc={node['version_file']} but package.json engines.node='{eng}'", "Node version managers and package constraints disagree; native builds and dependency resolution can differ.", "Align .nvmrc and package.json engines.node.")
    if node.get("version_file") and node.get("docker_image"):
        vf = semver_tuple(node["version_file"])
        di = re.search(r"node:?(\d+)", str(node["docker_image"]))
        if vf and di and vf[0] != int(di.group(1)):
            add("runtime_mismatch", "high", "node", f".nvmrc={node['version_file']} but Docker image is {node['docker_image']}", "Container and local Node runtimes differ.", "Align the Docker node image tag with .nvmrc.")
    manifests_files = [m["file"] for m in spec["manifests"]]
    lock_by_eco: dict[str, list[dict[str, Any]]] = {}
    for lk in spec["lockfiles"]:
        lock_by_eco.setdefault(lk["ecosystem"], []).append(lk)
    if "package.json" in manifests_files and not lock_by_eco.get("node"):
        pkg = _read_package_json(project)
        deps = list(_package_dependencies(pkg).keys())
        add("lockfile_missing", "medium" if len(deps) > 3 else "low", "node", f"package.json declares {len(deps)} dependencies but no npm/yarn/pnpm lockfile exists", "Without a lockfile every install can resolve different transitive versions.", "Generate and commit the package manager lockfile; install with npm ci / pnpm --frozen-lockfile.")
    if "pubspec.yaml" in manifests_files and not lock_by_eco.get("dart"):
        add("lockfile_missing", "medium", "dart", "pubspec.yaml exists without pubspec.lock", "Flutter/Dart dependency resolution can drift between machines.", "Run flutter pub get and commit pubspec.lock (not for published libraries).")
    has_python_deps = bool(pyproject_has_deps(project)) if (project / "pyproject.toml").is_file() else ("requirements.txt" in manifests_files)
    if has_python_deps and not any(lk["manager"] in {"uv", "poetry", "pipenv"} for lk in spec["lockfiles"]):
        unpinned = 0
        req = project / "requirements.txt"
        if req.is_file():
            lines = [ln.strip() for ln in read(req, 80_000).splitlines() if ln.strip() and not ln.strip().startswith("#")]
            unpinned = sum(1 for ln in lines if "==" not in ln and not ln.startswith("-"))
        if unpinned or not req.is_file():
            add("lockfile_missing", "medium", "python", f"Python dependencies are declared with {unpinned} unpinned requirement line(s) and no uv.lock/poetry.lock/Pipfile.lock", "Python dependency resolution is not reproducible across machines.", "Adopt uv/poetry/pip-tools lock and install from the lockfile in CI.")
    env = spec["env"]
    if env["undocumented_keys"] and env["referenced_keys"]:
        keys = env["undocumented_keys"]
        sev = "medium" if len(keys) >= 3 else "low"
        add("config_missing", sev, "environment", f"{len(keys)} referenced env key(s) are not in .env.example/README: {', '.join(keys[:8])}", "A new environment cannot know which configuration keys are required.", "Document every referenced key (names and safe placeholders only) in .env.example; never commit real values.")
    if (project / "docker-compose.yml").is_file() or (project / "compose.yml").is_file() or (project / "docker-compose.yaml").is_file():
        images = [s.get("image") for s in spec["docker"]["compose_services"].values() if s.get("image")]
        unpinned_imgs = [i for i in images if ":" not in str(i) or str(i).endswith(":latest")]
        if unpinned_imgs:
            add("service_mismatch", "medium", "docker-compose", f"Compose services use unpinned/latest images: {', '.join(unpinned_imgs)}", "Latest tags silently change database/service versions between machines.", "Pin explicit image versions (or digests) in compose.")
    if spec["docker"]["has_docker"] and not spec["ci"]:
        add("build_mismatch", "low", "ci", "Docker configuration exists but no CI pipeline was detected", "Container builds/tests are not continuously reproduced in CI.", "Add a CI job that builds the image and runs the locked test command.")
    if (project / "pyproject.toml").is_file() and not spec["ci"]:
        add("build_mismatch", "low", "ci", "No CI pipeline files detected", "Checks depend on one developer's machine configuration.", "Add a minimal CI workflow running locked install + tests.")
    local = {"environment_fingerprint": hashlib.sha1(json.dumps({"runtimes": spec["runtimes"], "lockfiles": [lk["sha256"] for lk in spec["lockfiles"]], "os": spec["os"]}, sort_keys=True).encode()).hexdigest()[:16], "os": spec["os"], "runtimes": spec["runtimes"], "lockfiles": {lk["path"]: lk["sha256"] for lk in spec["lockfiles"]}, "env_keys": env["documented_keys"], "services": spec["database_and_services"]["detected"], "docker_images": sorted({s.get("image") for s in spec["docker"]["compose_services"].values() if s.get("image")})}
    other_norm = None
    if other_manifest is not None:
        other = _normalize_other(project, other_manifest)
        raw_os = other.get("os") if isinstance(other.get("os"), dict) else {}
        raw_runtimes = other.get("runtimes") if isinstance(other.get("runtimes"), dict) else {
            "python": other.get("python") if isinstance(other.get("python"), dict) else {},
            "node": other.get("node") if isinstance(other.get("node"), dict) else {},
        }
        raw_env = other.get("env") if isinstance(other.get("env"), dict) else {}
        raw_services = other.get("database_and_services") if isinstance(other.get("database_and_services"), dict) else {}
        raw_docker = other.get("docker") if isinstance(other.get("docker"), dict) else {}
        raw_compose = raw_docker.get("compose_services")
        compose_services = raw_compose if isinstance(raw_compose, dict) else {}
        raw_lockfiles = other.get("lockfiles") if isinstance(other.get("lockfiles"), list) else []
        other_norm = {
            "os": raw_os,
            "runtimes": raw_runtimes,
            "lockfiles": {
                (str(lk.get("path") or "") if isinstance(lk, dict) else str(lk)): (str(lk.get("sha256") or "") if isinstance(lk, dict) else "")
                for lk in raw_lockfiles
            },
            "env_keys": raw_env.get("documented_keys") if isinstance(raw_env.get("documented_keys"), list) else [],
            "services": raw_services.get("detected") if isinstance(raw_services.get("detected"), list) else [],
            "docker_images": sorted({
                str(service.get("image"))
                for service in compose_services.values()
                if isinstance(service, dict) and service.get("image")
            }),
        }
        if other_norm["os"] and other_norm["os"].get("system") and other_norm["os"].get("system") != local["os"].get("system"):
            add("runtime_mismatch", "high", "os", f"local OS {local['os'].get('system')} vs other {other_norm['os'].get('system')}", "Operating-system differences change native builds, path handling and available system packages.", "Use the Dockerfile/devcontainer or CI matrix to run on both systems.")
        for rt in ("python", "node", "dart"):
            a = local["runtimes"].get(rt) or {}
            a = a if isinstance(a, dict) else {}
            b = (other_norm["runtimes"] if isinstance(other_norm.get("runtimes"), dict) else {}).get(rt) or {}
            b = b if isinstance(b, dict) else {}
            av = {k: v for k, v in a.items() if v and k in {"version_file", "requires_python", "runtime_txt", "engines", "sdk", "docker_image"}}
            bv = {k: v for k, v in b.items() if v and k in {"version_file", "requires_python", "runtime_txt", "engines", "sdk", "docker_image"}}
            if av != bv and (av or bv):
                add("runtime_mismatch", "medium", rt, f"local {json.dumps(av, ensure_ascii=False)} vs other {json.dumps(bv, ensure_ascii=False)}", f"The {rt} runtime declaration differs between the two environments.", f"Use one shared {rt} version file/constraint in both environments.")
        for path, sha in local["lockfiles"].items():
            if path in (other_norm["lockfiles"] or {}) and other_norm["lockfiles"][path] and sha != other_norm["lockfiles"][path]:
                add("dependency_mismatch", "high", path, f"lockfile sha256 differs: local {sha[:12]}… vs other {str(other_norm['lockfiles'][path])[:12]}…", "Dependency trees are not identical, so runtime behavior can differ.", f"Regenerate {path} from the same manifest and commit it; install with the frozen-lockfile command.")
        for path in sorted(set(other_norm["lockfiles"]) - set(local["lockfiles"])):
            add("dependency_mismatch", "medium", path, f"lockfile present only in the other environment: {path}", "One environment uses a locked dependency set the other lacks.", "Commit the lockfile and install from it everywhere.")
        missing_keys = sorted(set(local["env_keys"]) - set(other_norm["env_keys"] or []))
        if missing_keys:
            add("config_missing", "medium", "environment", f"env keys documented locally but missing in the other environment: {', '.join(missing_keys[:10])}", "Missing configuration keys cause runtime failures that do not reproduce locally.", "Document and configure the missing key names (values via secure secret storage).")
        if sorted(local["services"]) != sorted(other_norm["services"] or []):
            add("service_mismatch", "medium", "backing services", f"local services {local['services']} vs other {other_norm['services']}", "Different backing services/versions change query, storage and caching behavior.", "Run the same service versions via docker compose/CI and verify migrations.")
        if local["docker_images"] != other_norm["docker_images"]:
            add("service_mismatch", "medium", "docker images", f"local compose images {local['docker_images']} vs other {other_norm['docker_images']}", "Service images differ between environments.", "Pin identical image tags/digests in compose.")
    known_rank = {"high": 3, "medium": 2, "low": 1}
    drifts.sort(key=lambda d: -known_rank.get(d["severity"], 0))
    highest = drifts[0]["severity"] if drifts else "none"
    return {
        "ok": True, "domain": "Reproducibility", "project": str(project), "generated_at": now(),
        "compared_with_other_manifest": other_manifest is not None, "local": local, "other": other_norm,
        "drifts": drifts, "drift_count": len(drifts), "highest_severity": highest, "engine": "deterministic-drift-rules",
        "assumptions": ["Local detection compares declarations (version files, manifests, Docker/CI, env key names), not installed binaries.", "Cross-machine comparison requires a manifest generated on the other machine (`neuroforge repro manifest`)."],
        "note": "No network, install or environment modification was performed; evidence is file-based.",
    }


def pyproject_has_deps(project: Path) -> bool:
    text = read(project / "pyproject.toml", 120_000)
    m = re.search(r"(?ms)^\s*dependencies\s*=\s*\[(.*?)\]", text)
    if m and re.search(r"['\"][A-Za-z0-9]", m.group(1)):
        return True
    return bool(re.search(r"(?ms)^\s*\[tool\.poetry\.dependencies\]", text))


def diagnose(project_path: str | Path, symptom: str = "", other_manifest: str | Path | dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    drift = detect_drift(project, other_manifest)
    spec = build_environment_spec(project)
    sym = str(symptom or "").lower()
    keyword_map = {
        "runtime": ("python", "node", "version", "interpreter", "works on my machine", "local", "docker", "container", "syntax"),
        "dependency": ("module", "package", "import", "cannot find", "dependency", "version conflict", "lockfile", "install", "native"),
        "config": ("env", "config", "key", "secret", "variable", "settings", "database url", "no such"),
        "service": ("database", "postgres", "mysql", "sqlite", "redis", "mongo", "connection", "timeout", "compose", "service", "port"),
        "build": ("build", "ci", "compile", "bundle", "pipeline", "deploy"),
    }
    def relevance(d: dict[str, Any]) -> int:
        score = 0
        if d["kind"] == "runtime_mismatch":
            score += 2
        if d["kind"] in {"lockfile_missing", "dependency_mismatch"}:
            score += 2
        if d["kind"] in {"config_missing", "service_mismatch"}:
            score += 2
        for cat, words in keyword_map.items():
            if any(w in sym for w in words) and cat in d["kind"]:
                score += 4
        if any(str(d.get("subject", "")).lower() in sym for _ in [0]):
            score += 3
        return score
    ranked = sorted(drift["drifts"], key=lambda d: (-relevance(d), -{"high": 3, "medium": 2, "low": 1}.get(d["severity"], 0)))
    likely = [{"confidence": "likely" if relevance(d) >= 4 else "possible", **d} for d in ranked[:8]]
    return {
        "ok": True, "domain": "Reproducibility", "project": str(project), "symptom": symptom or "unspecified",
        "likely_differences": likely, "drift_count": drift["drift_count"], "install_steps": _install_steps(spec),
        "reproduction_steps": _install_steps(spec), "required_dependency_keys": sorted(spec.get("dependencies", {}).keys())[:60],
        "configuration_requirements": spec["env"]["documented_keys"] + spec["env"]["undocumented_keys"],
        "known_external_dependencies": spec["database_and_services"]["detected"],
        "verification_results": [{"check": "environment/install reproduction", "status": "not_run", "reason": "Diagnosis is read-only; no install/build was executed."}],
        "unresolved_assumptions": spec["unresolved_assumptions"] + ["Symptom diagnosis is ranked from declaration drift; runtime logs from both machines are still required to confirm the cause."],
        "note": "Never present these as confirmed root causes without reproduction evidence from the failing machine.",
    }


def report(project_path: str | Path, *, other_manifest: str | Path | dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    manifest = write_manifest(project)
    drift = detect_drift(project, other_manifest)
    out = safe_project_state_path(project, "repro")
    payload = {"ok": True, "domain": "Reproducibility", "project": str(project), "generated_at": now(), "manifest": manifest, "drift": drift, "artifacts": {"environment": str(out / "environment.json"), "environment_md": str(out / "ENVIRONMENT.md"), "reproduction_md": str(out / "REPRODUCTION.md")}}
    write_json(out / "drift.json", drift)
    write_json(out / "reproduction_report.json", payload)
    md = ["# Reproduction Report", "", f"- Project: `{project}`", f"- Generated: {payload['generated_at']}", f"- Drift findings: **{drift['drift_count']}** (highest: {drift['highest_severity']})", "", "## Steps", ""] + [f"{i}. {s}" for i, s in enumerate(manifest["install_steps"], 1)]
    md += ["", "## Drift findings", ""] + ([f"- **{d['id']} [{d['severity']}] {d['kind']}** — {d['subject']}: {d['evidence']} → {d['remediation']}" for d in drift["drifts"]] or ["- No declaration drift detected."])
    md += ["", "## Unresolved assumptions", ""] + [f"- {x}" for x in manifest["unresolved_assumptions"]] + [""]
    safe_neuroforge_path(out / "REPRODUCTION_REPORT.md").write_text("\n".join(md), encoding="utf-8")
    payload["artifacts"]["report_md"] = str(out / "REPRODUCTION_REPORT.md")
    return payload


__all__ = ["build_environment_spec", "detect_drift", "diagnose", "pyproject_has_deps", "report", "write_manifest"]
