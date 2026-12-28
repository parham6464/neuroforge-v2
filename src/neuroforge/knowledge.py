"""Capability D · Knowledge Integrity & Research Intelligence.

Extends DSI/Knowledge/Memory with a durable, provenance-aware claim ledger:
source type + URL + dates + software version + evidence + confidence + limitations.
Detects stale, outdated-version, deprecated, unverified and contradictory knowledge,
and synthesizes evidence-backed comparisons without inventing citations. No network calls.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from .nfutil import now, read, safe_project_state_path, semver_tuple, write_json

SOURCE_TYPES: dict[str, dict[str, Any]] = {
    "official_docs": {"weight": 0.92, "max_age_days": 540, "label": "Official documentation"},
    "release_notes": {"weight": 0.9, "max_age_days": 365, "label": "Framework/package release notes or changelog"},
    "security_advisory": {"weight": 0.96, "max_age_days": 180, "label": "Security advisory / CVE"},
    "standard_spec": {"weight": 0.95, "max_age_days": 1825, "label": "Standard or specification"},
    "research_paper": {"weight": 0.82, "max_age_days": 1460, "label": "Research paper"},
    "github_repo": {"weight": 0.72, "max_age_days": 365, "label": "GitHub repository / issues / PRs"},
    "engineering_article": {"weight": 0.58, "max_age_days": 365, "label": "Engineering article or blog post"},
    "vendor_blog": {"weight": 0.5, "max_age_days": 240, "label": "Vendor marketing/blog"},
    "internal_verified": {"weight": 0.9, "max_age_days": 730, "label": "Verified internal project knowledge"},
    "internal_unverified": {"weight": 0.45, "max_age_days": 180, "label": "Internal note (not independently verified)"},
    "unknown": {"weight": 0.3, "max_age_days": 180, "label": "Unknown source"},
}
INTERNAL_SOURCES = {"internal_verified", "internal_unverified"}
LIFECYCLE = ["current", "historical", "deprecated", "stale", "contradicted", "unverified"]
DEPRECATED_RE = re.compile(r"(?i)\b(deprecated|removed in|no longer supported|obsolete|sunset|end[- ]of[- ]life|use .{1,40} instead)\b")
STOP = {"the", "and", "for", "with", "that", "this", "from", "into", "using", "use", "are", "was", "were", "have", "has", "its", "can", "will", "not"}


def _store_path(project: Path) -> Path:
    return safe_project_state_path(project, "knowledge", "claims.json")


def _load(project: Path) -> dict[str, Any]:
    path = _store_path(project)
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("claims"), list):
                return data
        except Exception:
            pass
    return {"schema_version": 1, "updated_at": now(), "sources": [], "claims": []}


def _save(project: Path, data: dict[str, Any]) -> str:
    data["updated_at"] = now()
    return write_json(_store_path(project), data)


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(value))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9\u0600-\u06FF]+", str(text or "").lower()))


def _token_set(text: str) -> set[str]:
    return {t for t in _norm(text).split() if len(t) > 2 and t not in STOP}


def project_versions(project_path: str | Path) -> dict[str, str]:
    project = Path(project_path).expanduser().resolve()
    versions: dict[str, str] = {}
    pkg = project / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(read(pkg, 80_000))
            if data.get("version"):
                versions["node"] = str(data["version"])
            if data.get("dependencies"):
                for name in ("react", "next", "vue", "svelte", "express", "vite"):
                    if name in data["dependencies"]:
                        versions[name] = re.sub(r"^[\^~>=< ]+", "", str(data["dependencies"][name]))
        except Exception:
            pass
    pyproj = project / "pyproject.toml"
    if pyproj.is_file():
        text = read(pyproj, 80_000)
        m = re.search(r"(?m)^\s*name\s*=\s*['\"]([^'\"]+)['\"]", text)
        if m:
            versions["python_package"] = m.group(1)
        v = re.search(r"(?m)^\s*version\s*=\s*['\"]([^'\"]+)['\"]", text)
        if v:
            versions["python"] = v.group(1)
        rp = re.search(r"(?m)^\s*requires-python\s*=\s*['\"]([^'\"]+)['\"]", text)
        if rp:
            versions["python_runtime"] = rp.group(1)
        for dep_m in re.finditer(r"(?m)^\s*['\"]?([A-Za-z0-9_.-]+)\s*(?:==|>=|~=|<=)\s*([0-9][^'\"\s,;]*)", text):
            versions.setdefault("deps:" + dep_m.group(1).lower().replace("_", "-"), dep_m.group(2))
    req = project / "requirements.txt"
    if req.is_file():
        for line in read(req, 40_000).splitlines():
            m = re.match(r"^\s*([A-Za-z0-9_.-]+)\s*(?:==|>=|~=|<=)\s*([0-9][\w.]*)", line)
            if m:
                versions.setdefault("deps:" + m.group(1).lower().replace("_", "-"), m.group(2))
    pub = project / "pubspec.yaml"
    if pub.is_file():
        text = read(pub, 60_000)
        m = re.search(r"(?m)^version:\s*([0-9][\w.+-]*)", text)
        if m:
            versions["dart"] = m.group(1)
        env = re.search(r"(?ms)^environment:\s*\n\s*sdk:\s*['\"]?([^'\"\n]+)", text)
        if env:
            versions["dart_sdk"] = env.group(1).strip()
    return versions


def add_source(project_path: str | Path, *, url: str = "", source_type: str = "unknown", title: str = "", publisher: str = "", software_version: str = "", published_at: str = "", retrieved_at: str = "") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    source_type = source_type if source_type in SOURCE_TYPES else "unknown"
    if not url.strip() and source_type not in INTERNAL_SOURCES:
        return {"ok": False, "error": f"source_type '{source_type}' needs a URL; otherwise use internal_verified/internal_unverified."}
    data = _load(project)
    src = {
        "id": "src-" + hashlib.sha1(f"{url}|{source_type}|{title}".encode()).hexdigest()[:10],
        "url": url.strip(), "source_type": source_type, "title": title.strip(), "publisher": publisher.strip(),
        "software_version": software_version.strip(), "published_at": published_at.strip() or None,
        "retrieved_at": retrieved_at.strip() or datetime.now(UTC).strftime("%Y-%m-%d"),
        "reliability": SOURCE_TYPES[source_type]["weight"],
    }
    existing = next((s for s in data["sources"] if s["id"] == src["id"]), None)
    if existing:
        existing.update(src)
    else:
        data["sources"].append(src)
    data["updated_at"] = now()
    _save(project, data)
    return {"ok": True, "domain": "Knowledge", "source": src, "source_types": SOURCE_TYPES}


def add_claim(
    project_path: str | Path,
    claim: str,
    *,
    topic: str = "",
    key: str = "",
    source_url: str = "",
    source_type: str = "",
    software_version: str = "",
    ecosystem: str = "",
    published_at: str = "",
    retrieved_at: str = "",
    confidence: float | None = None,
    limitations: str = "",
    evidence: str = "",
    alternatives: list[str] | None = None,
    scope: str = "general",
) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    statement = str(claim or "").strip()
    if not statement:
        return {"ok": False, "error": "claim text is required."}
    data = _load(project)
    inferred_type = source_type or ("internal_unverified" if not source_url else "unknown")
    if inferred_type not in SOURCE_TYPES:
        inferred_type = "unknown"
    if not source_url and inferred_type not in INTERNAL_SOURCES:
        inferred_type = "internal_unverified"
    if not source_url and source_type and source_type not in INTERNAL_SOURCES:
        inferred_type = "unknown"
    meta = SOURCE_TYPES[inferred_type]
    source = next((s for s in data["sources"] if source_url and s.get("url") == source_url.strip()), None)
    if source and not source_type:
        inferred_type = source.get("source_type") or inferred_type
        meta = SOURCE_TYPES.get(inferred_type, meta)
    reliable_source = bool(source_url) and inferred_type not in {"unknown", "internal_unverified"}
    if not reliable_source:
        inferred_type = "internal_unverified" if (inferred_type in INTERNAL_SOURCES and not source_url) or inferred_type == "unknown" else inferred_type
        meta = SOURCE_TYPES.get(inferred_type, SOURCE_TYPES["unknown"])
    eff_confidence = float(confidence) if confidence is not None else meta["weight"]
    eff_confidence = max(0.0, min(1.0, eff_confidence))
    if not reliable_source:
        eff_confidence = min(eff_confidence, 0.4)
    now_date = datetime.now(UTC).date()
    retrieved = retrieved_at.strip() or now_date.isoformat()
    published = published_at.strip() or (source or {}).get("published_at") or ""
    ref_date = _parse_date(published) or _parse_date(retrieved)
    expires_at = (ref_date + timedelta(days=int(meta["max_age_days"]))).isoformat() if ref_date else None
    lowered = statement.lower()
    deprecated = bool(DEPRECATED_RE.search(lowered))
    status = "unverified" if not reliable_source else ("deprecated" if deprecated else "current")
    knowledge_scope = scope if scope in {"internal_project", "external_general"} else ("internal_project" if inferred_type.startswith("internal") else "external_general")
    item = {
        "id": "claim-" + hashlib.sha1(f"{topic}|{key}|{statement}".encode()).hexdigest()[:10],
        "topic": topic.strip() or "general",
        "key": key.strip(),
        "claim": statement,
        "scope": knowledge_scope,
        "source_url": source_url.strip(),
        "source_type": inferred_type,
        "source_label": meta["label"],
        "publisher": (source or {}).get("publisher", ""),
        "software_version": software_version.strip() or (source or {}).get("software_version", ""),
        "ecosystem": ecosystem.strip(),
        "published_at": published or None,
        "retrieved_at": retrieved,
        "last_checked_at": now_date.isoformat(),
        "expires_at": expires_at,
        "confidence": round(eff_confidence, 2),
        "confidence_basis": "source_reliability" if confidence is None else "caller_supplied",
        "limitations": limitations.strip(),
        "evidence": evidence.strip(),
        "alternatives": [str(a) for a in (alternatives or [])][:10],
        "lifecycle": status,
        "applicable": status in {"current", "stale"},
        "issues": [] if reliable_source else ["No reliable source URL: claim is unverified and cannot be cited as verified fact."],
        "contradicted_by": [],
        "created_at": now(),
        "revalidation_count": 0,
    }
    existing = next((c for c in data["claims"] if c["id"] == item["id"]), None)
    if existing:
        existing.update({k: v for k, v in item.items() if k not in {"created_at", "revalidation_count"}})
        existing["revalidation_count"] = int(existing.get("revalidation_count") or 0) + 1
        item = existing
    else:
        data["claims"].append(item)
    _save(project, data)
    return {"ok": True, "domain": "Knowledge", "claim": item, "store": str(_store_path(project))}


def _version_matches(claim_version: str, versions: dict[str, str], ecosystem: str) -> tuple[bool | None, str]:
    if not claim_version:
        return None, "claim does not pin a version"
    cv = semver_tuple(claim_version)
    if not cv:
        return None, "claim version is not numeric"
    candidates: list[tuple[str, str]] = []
    eco = ecosystem.lower().strip()
    if eco:
        for k, v in versions.items():
            if k == eco or k == f"deps:{eco}" or k.startswith(eco):
                candidates.append((k, v))
    if not candidates:
        for k, v in versions.items():
            if k not in {"python_runtime"}:
                candidates.append((k, v))
    for k, v in candidates:
        pv = semver_tuple(v)
        if not pv:
            continue
        if cv[0] == pv[0] and cv[1] == pv[1]:
            return True, f"matches project version {k}={v}"
        if cv[0] == pv[0] and cv[0] > 0:
            return False, f"project uses {k}={v} (same major, different minor than claim {claim_version})"
        if cv[0] != pv[0]:
            return False, f"project uses {k}={v} (different major than claim {claim_version})"
    return None, "no comparable project version found"


def _apply_check(claim: dict[str, Any], *, versions: dict[str, str], as_of: date) -> dict[str, Any]:
    issues: list[str] = []
    retrieved = _parse_date(claim.get("retrieved_at"))
    published = _parse_date(claim.get("published_at"))
    ref = published or retrieved
    meta = SOURCE_TYPES.get(claim.get("source_type") or "unknown", SOURCE_TYPES["unknown"])
    max_age = int(meta["max_age_days"])
    age_days: int | None = None
    if ref:
        age_days = (as_of - ref).days
        if age_days > max_age:
            issues.append(f"stale: source is {age_days} days old (limit {max_age} for {claim.get('source_type')})")
    reliable = bool(claim.get("source_url")) and claim.get("source_type") not in {"unknown", "internal_unverified"}
    deprecated = bool(DEPRECATED_RE.search(str(claim.get("claim") or "").lower()))
    if deprecated:
        issues.append("deprecated: claim says the approach/feature is deprecated, removed or superseded")
    match, why = _version_matches(str(claim.get("software_version") or ""), versions, str(claim.get("ecosystem") or ""))
    if match is False:
        issues.append(f"version mismatch: {why}")
    elif match is None and claim.get("software_version"):
        issues.append(f"version unverified: {why}")
    if not reliable:
        issues.append("unverified: no reliable source URL")
    if claim.get("status") == "contradicted" or claim.get("contradicted_by"):
        issues.append("contradicted: conflicts with another stored claim on the same topic/key")
    if claim.get("lifecycle") == "contradicted":
        issues.append("contradicted: conflicts with another stored claim on the same topic/key")
    if not reliable:
        lifecycle = "unverified"
    elif claim.get("contradicted_by"):
        lifecycle = "contradicted"
    elif deprecated:
        lifecycle = "deprecated"
    elif any(i.startswith("version mismatch") for i in issues):
        lifecycle = "historical"
    elif any(i.startswith("stale") for i in issues):
        lifecycle = "stale"
    else:
        lifecycle = "current"
    confidence = max(0.0, min(1.0, float(claim.get("confidence") or meta["weight"])))
    if claim.get("confidence_basis") != "caller_supplied":
        confidence = meta["weight"]
    if not reliable:
        confidence = min(confidence, 0.4)
    if lifecycle == "deprecated":
        confidence = round(confidence * 0.6, 2)
    elif lifecycle in {"stale", "historical"}:
        confidence = round(confidence * 0.75, 2)
    elif lifecycle == "contradicted":
        confidence = round(confidence * 0.5, 2)
    claim["confidence"] = round(confidence, 2)
    claim["lifecycle"] = lifecycle
    claim["status"] = lifecycle
    claim["issues"] = issues
    claim["checked_against"] = {"as_of": as_of.isoformat(), "project_versions": versions, "version_check": why, "age_days": age_days}
    claim["applicable"] = lifecycle in {"current", "stale"}
    claim["last_checked_at"] = as_of.isoformat()
    return claim


def _detect_contradictions(claims: list[dict[str, Any]]) -> None:
    for c in claims:
        c["contradicted_by"] = []
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for c in claims:
        if c.get("lifecycle") == "unverified":
            continue
        gkey = (str(c.get("topic") or "").lower(), str(c.get("key") or "").lower())
        groups[gkey].append(c)
    for (_topic, key), items in groups.items():
        if len(items) < 2:
            continue
        for i, a in enumerate(items):
            ta = _token_set(str(a.get("claim") or ""))
            for b in items[i + 1:]:
                if a.get("software_version") and b.get("software_version") and a.get("software_version") != b.get("software_version"):
                    continue  # version-specific statements may differ legitimately
                tb = _token_set(str(b.get("claim") or ""))
                if not ta or not tb:
                    continue
                union = ta | tb
                overlap = len(ta & tb) / len(union)
                if overlap < 0.35:
                    a["contradicted_by"].append(b["id"])
                    b["contradicted_by"].append(a["id"])
        if key and len(items) >= 2:
            pass


def revalidate(project_path: str | Path, *, as_of: str = "", versions: dict[str, str] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    data = _load(project)
    today = _parse_date(as_of) or datetime.now(UTC).date()
    if not data["claims"]:
        return {"ok": True, "domain": "Knowledge", "count": 0, "claims": [], "needs_revalidation": [], "note": "No claims stored."}
    pv = versions if versions is not None else project_versions(project)
    claims = data["claims"]
    _detect_contradictions(claims)
    for c in claims:
        _apply_check(c, versions=pv, as_of=today)
    _detect_contradictions(claims)
    for c in claims:
        if c.get("contradicted_by"):
            issues = [i for i in (c.get("issues") or []) if not i.startswith("contradicted")]
            issues.append("contradicted: conflicts with another stored claim on the same topic/key")
            c["issues"] = issues
            c["lifecycle"] = c["status"] = "contradicted"
            c["applicable"] = False
            base = SOURCE_TYPES.get(c.get("source_type") or "unknown", SOURCE_TYPES["unknown"])["weight"]
            if c.get("confidence_basis") != "caller_supplied":
                base = min(base, 0.4)
            c["confidence"] = round(max(0.0, base * 0.5), 2)
    data["updated_at"] = now()
    _save(project, data)
    needs = [c["id"] for c in claims if c["lifecycle"] in {"stale", "historical", "unverified", "deprecated"} or c["lifecycle"] == "contradicted"]
    return {
        "ok": True, "domain": "Knowledge", "checked": len(claims), "project_versions": pv, "as_of": today.isoformat(),
        "counts": dict(Counter(c["lifecycle"] for c in claims)), "needs_revalidation": needs,
        "claims": [{"id": c["id"], "topic": c.get("topic"), "lifecycle": c.get("lifecycle"), "confidence": c.get("confidence"), "software_version": c.get("software_version"), "issues": c.get("issues"), "claim": c.get("claim")} for c in claims],
        "note": "Lifecycle is deterministic: unverified (no reliable source), deprecated (text/source says so), contradicted (conflict on same topic/key), historical (version mismatch), stale (older than source-type max age), current.",
    }


def list_claims(project_path: str | Path, *, topic: str = "", status: str = "") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    data = _load(project)
    claims = data["claims"]
    if topic:
        claims = [c for c in claims if str(c.get("topic", "")).lower() == topic.lower()]
    if status:
        claims = [c for c in claims if c.get("lifecycle") == status]
    return {"ok": True, "domain": "Knowledge", "count": len(claims), "claims": claims, "sources": data.get("sources") or [], "store": str(_store_path(project))}


def synthesize(project_path: str | Path, topic: str) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    data = _load(project)
    t = topic.strip().lower()
    claims = [c for c in data["claims"] if t and (str(c.get("topic", "")).lower() == t or t in str(c.get("topic", "")).lower() or t in _norm(c.get("claim", "")))]
    if not claims:
        return {"ok": True, "domain": "Knowledge", "topic": topic, "claims": [], "summary": "No stored claims match this topic.", "limitations": ["Knowledge synthesis only covers stored claims; nothing was fetched or verified online."]}
    usable = [c for c in claims if c.get("lifecycle") in {"current", "stale"}]
    weak = [c for c in claims if c.get("lifecycle") not in {"current", "stale"}]
    conflicts: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for c in claims:
        for other in c.get("contradicted_by") or []:
            pair = tuple(sorted((c["id"], other)))
            if pair in seen:
                continue
            seen.add(pair)
            b = next((x for x in claims if x["id"] == other), None)
            conflicts.append({"a": c["id"], "b": other, "a_claim": c.get("claim"), "b_claim": (b or {}).get("claim"), "topic": c.get("topic"), "key": c.get("key")})
    alt: list[dict[str, Any]] = []
    for c in claims:
        if c.get("alternatives"):
            alt.append({"claim_id": c["id"], "subject": c.get("claim"), "alternatives": c.get("alternatives")})
    return {
        "ok": True, "domain": "Knowledge", "topic": topic, "total": len(claims), "usable_count": len(usable), "weak_or_stale": [c["id"] for c in weak],
        "claims": [{"id": c["id"], "claim": c["claim"], "lifecycle": c.get("lifecycle"), "confidence": c.get("confidence"), "source_url": c.get("source_url"), "source_type": c.get("source_type"), "software_version": c.get("software_version"), "published_at": c.get("published_at"), "retrieved_at": c.get("retrieved_at"), "limitations": c.get("limitations"), "alternatives": c.get("alternatives")} for c in claims],
        "conflicts": conflicts, "alternatives": alt,
        "summary": f"{len(usable)} of {len(claims)} stored claim(s) are current or reviewable; {len(weak)} need revalidation; {len(conflicts)} conflict(s).",
        "limitations": ["Synthesis is a structured summary of stored claims; no model inference, popularity ranking or online verification was performed. Treat unverified/contradicted claims as unresolved."],
    }


def report(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    data = _load(project)
    claims = data["claims"]
    return {
        "ok": True, "domain": "Knowledge", "project": str(project), "store": str(_store_path(project)),
        "claims": len(claims), "sources": len(data.get("sources") or []),
        "lifecycle_counts": dict(Counter(c.get("lifecycle") for c in claims)),
        "source_type_counts": dict(Counter(c.get("source_type") for c in claims)),
        "by_topic": dict(Counter(c.get("topic") for c in claims)),
        "needs_revalidation": [c["id"] for c in claims if c.get("lifecycle") != "current"],
        "contradictions": [c["id"] for c in claims if c.get("contradicted_by")],
        "coverage": {"with_source_url": sum(1 for c in claims if c.get("source_url")), "with_version": sum(1 for c in claims if c.get("software_version")), "with_limitations": sum(1 for c in claims if c.get("limitations"))},
    }


__all__ = ["LIFECYCLE", "SOURCE_TYPES", "add_claim", "add_source", "list_claims", "project_versions", "report", "revalidate", "synthesize"]
