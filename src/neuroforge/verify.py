from __future__ import annotations

import http.client
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import __version__, trust
from .security import security_scan
from .nfutil import write_json

DEFAULT_TIMEOUT = 300


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return raw.decode("utf-8", errors="replace")
        except Exception:
            return str(raw)


def _preview(text: str, limit: int = 2200) -> str:
    clean = (text or "").replace("\r\n", "\n").rstrip()
    return clean if len(clean) <= limit else clean[-limit:]


def _run_command(command: str, cwd: Path, timeout: int = DEFAULT_TIMEOUT, *, project: Path) -> dict[str, Any]:
    started = time.perf_counter()
    decision = trust.evaluate(
        project,
        actor="ai_agent",
        tool="test.run",
        action="run verification command",
        command=command,
    )
    if not decision.get("allowed"):
        return {
            "status": "blocked",
            "exit_code": None,
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "stdout_preview": "",
            "stderr_preview": "Command was not executed because the NeuroForge Trust policy did not allow it.",
            "trust_decision": decision,
        }
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        completed = subprocess.run(command, cwd=str(cwd), env=env, capture_output=True, timeout=timeout, shell=True)
        duration_ms = int((time.perf_counter() - started) * 1000)
        stdout = _decode(completed.stdout)
        stderr = _decode(completed.stderr)
        return {
            "status": "passed" if completed.returncode == 0 else "failed",
            "exit_code": completed.returncode,
            "duration_ms": duration_ms,
            "stdout_preview": _preview(stdout),
            "stderr_preview": _preview(stderr),
            "trust_decision": decision,
        }
    except subprocess.TimeoutExpired as exc:
        duration_ms = int((time.perf_counter() - started) * 1000)
        out = _decode(exc.stdout or b"")
        err = _decode(exc.stderr or b"")
        return {
            "status": "failed",
            "exit_code": -1,
            "duration_ms": duration_ms,
            "stdout_preview": _preview(out),
            "stderr_preview": _preview((err + f"\nTimed out after {timeout}s").strip()),
            "trust_decision": decision,
        }
    except OSError as exc:
        return {
            "status": "failed",
            "exit_code": -1,
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "stdout_preview": "",
            "stderr_preview": f"Could not start command: {type(exc).__name__}: {exc}",
            "trust_decision": decision,
        }


def _discover_test_command(project: Path) -> str | None:
    py_tests = list(project.rglob("test_*.py")) + list(project.rglob("*_test.py"))
    py_tests = [p for p in py_tests if not any(part in {".venv", "venv", "node_modules", ".git", ".neuroforge"} for part in p.parts)]
    if py_tests:
        return f'"{sys.executable}" -m pytest -q'
    pkg = project / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            script = str((data.get("scripts") or {}).get("test") or "").strip()
            if script and "no test specified" not in script.lower():
                return "npm test"
        except Exception:
            pass
    return None


def _resolve_public_addresses(url: str) -> tuple[list[str], str]:
    """Resolve once, reject every non-public answer, and return literal IPs for pinning."""
    try:
        parsed = urlsplit(str(url or ""))
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return [], "URL must be an absolute HTTP(S) URL with a hostname."
        if parsed.username or parsed.password:
            return [], "URLs containing embedded credentials are not allowed."
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".test")):
            return [], "Local or internal hostnames are not allowed in URL smoke checks."
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        try:
            addresses = [ipaddress.ip_address(host)]
        except ValueError:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            addresses = list({ipaddress.ip_address(info[4][0]) for info in infos})
        if not addresses:
            return [], "Hostname did not resolve to a public address."
        if any(not address.is_global for address in addresses):
            return [], "Private, loopback, link-local or otherwise non-public destinations are blocked."
        return [str(address) for address in sorted(addresses, key=lambda item: (item.version, int(item)))], ""
    except (OSError, ValueError) as exc:
        return [], f"Could not validate public URL destination: {type(exc).__name__}"


def _validate_public_url(url: str) -> tuple[bool, str]:
    """Reject loopback/private/link-local destinations, including every DNS answer."""
    addresses, reason = _resolve_public_addresses(url)
    return bool(addresses), reason


def _pinned_ip_for_request(request: Any) -> str:
    addresses, reason = _resolve_public_addresses(request.full_url)
    if not addresses:
        raise urllib.error.URLError(reason)
    return addresses[0]


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host: str, *, pinned_ip: str, **kwargs: Any) -> None:
        super().__init__(host, **kwargs)
        self._pinned_ip = pinned_ip

    def connect(self) -> None:
        self.sock = socket.create_connection((self._pinned_ip, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self._tunnel()


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, *, pinned_ip: str, **kwargs: Any) -> None:
        super().__init__(host, **kwargs)
        self._pinned_ip = pinned_ip

    def connect(self) -> None:
        sock = socket.create_connection((self._pinned_ip, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self.sock = sock
            self._tunnel()
            sock = self.sock
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, request: Any) -> Any:
        pinned_ip = _pinned_ip_for_request(request)
        return self.do_open(
            lambda host, **kwargs: _PinnedHTTPConnection(host, pinned_ip=pinned_ip, **kwargs),
            request,
        )


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, request: Any) -> Any:
        pinned_ip = _pinned_ip_for_request(request)
        return self.do_open(
            lambda host, **kwargs: _PinnedHTTPSConnection(host, pinned_ip=pinned_ip, **kwargs),
            request,
        )


class _PublicRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        allowed, reason = _validate_public_url(newurl)
        if not allowed:
            raise urllib.error.URLError(f"Redirect blocked: {reason}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check_url(url: str, timeout: int = 20, *, project: Path) -> dict[str, Any]:
    started = time.perf_counter()
    if not re.match(r"^https?://", url or "", re.I):
        return {"status": "failed", "reason": "URL must start with http:// or https://", "duration_ms": 0}
    allowed, reason = _validate_public_url(url)
    if not allowed:
        return {"status": "blocked", "reason": reason, "duration_ms": int((time.perf_counter() - started) * 1000)}
    decision = trust.evaluate(project, actor="ai_agent", tool="network.http", action="GET URL smoke check", network=url)
    if not decision.get("allowed"):
        return {"status": "blocked", "reason": "URL smoke check blocked by NeuroForge Trust policy.", "trust_decision": decision, "duration_ms": int((time.perf_counter() - started) * 1000)}
    request = urllib.request.Request(url, headers={"User-Agent": "NeuroForge-v2-QualityGate/2.0"})
    try:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _PublicRedirectHandler(),
            _PinnedHTTPHandler(),
            _PinnedHTTPSHandler(),
        )
        with opener.open(request, timeout=timeout) as response:
            body = response.read(400_000)
            code = int(getattr(response, "status", 0) or response.getcode() or 0)
            content_type = str(response.headers.get("Content-Type") or "")
            text = body.decode("utf-8", errors="replace")
            title = ""
            match = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
            if match:
                title = re.sub(r"\s+", " ", match.group(1)).strip()[:160]
            passed = 200 <= code < 400 and len(body) > 0
            return {
                "status": "passed" if passed else "failed",
                "http_status": code,
                "content_type": content_type,
                "title": title,
                "bytes": len(body),
                "duration_ms": int((time.perf_counter() - started) * 1000),
                "reason": "HTTP smoke reachable" if passed else f"HTTP status {code}",
                "note": "This is an HTTP smoke check, not a full browser rendering/console audit.",
            }
    except urllib.error.HTTPError as exc:
        return {"status": "failed", "http_status": int(exc.code), "reason": f"HTTP {exc.code}", "duration_ms": int((time.perf_counter() - started) * 1000)}
    except Exception as exc:
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"[:300], "duration_ms": int((time.perf_counter() - started) * 1000)}


def run_verify(
    project_path: str | Path,
    *,
    label: str = "verify",
    test_cmd: str | None = None,
    lint_cmd: str | None = None,
    url: str | None = None,
    auto_discover: bool = False,
    timeout: int = DEFAULT_TIMEOUT,
    skip_security: bool = False,
    pesm_baseline: str | None = None,
    peig: bool = False,
) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    started_at = _now()
    started = time.perf_counter()
    checks: list[dict[str, Any]] = []
    commands: dict[str, Any] = {}

    effective_test = (test_cmd or "").strip()
    if not effective_test and auto_discover:
        effective_test = _discover_test_command(project) or ""
    if effective_test:
        result = _run_command(effective_test, project, timeout=timeout, project=project)
        checks.append({"name": "tests", "required": True, "status": result["status"], "command": effective_test, "exit_code": result["exit_code"], "duration_ms": result["duration_ms"], "reason": "tests passed" if result["status"] == "passed" else "test command failed"})
        commands["tests"] = {"command": effective_test, **result}
    else:
        checks.append({"name": "tests", "required": True, "status": "not_run", "exit_code": None, "duration_ms": 0, "reason": "No test command supplied or auto-discovered; required evidence is missing."})

    if (lint_cmd or "").strip():
        lint_command = str(lint_cmd).strip()
        result = _run_command(lint_command, project, timeout=timeout, project=project)
        checks.append({"name": "lint", "required": True, "status": result["status"], "command": lint_command, "exit_code": result["exit_code"], "duration_ms": result["duration_ms"], "reason": "lint passed" if result["status"] == "passed" else "lint command failed"})
        commands["lint"] = {"command": lint_command, **result}

    if (url or "").strip():
        url_result = _check_url(str(url).strip(), project=project)
        checks.append({"name": "url_smoke", "required": True, **url_result})
        commands["url_smoke"] = url_result

    findings: list[dict[str, Any]] = []
    if skip_security:
        checks.append({"name": "static_security_scan", "required": True, "status": "skipped", "reason": "Skipped by explicit caller option; completion remains incomplete."})
    else:
        sec = security_scan(project)
        findings = sec["findings"]
        high = int(sec["high_or_critical"])
        checks.append(
            {
                "name": "static_security_scan",
                "required": True,
                "status": "failed" if high else "passed",
                "reason": f"{len(findings)} finding(s), {high} high/critical" + ("" if high else "; no high/critical pattern found"),
                "findings_count": len(findings),
                "high_or_critical": high,
            }
        )

    pesm_audit: dict[str, Any] | None = None
    if (pesm_baseline or "").strip():
        from .pesm import audit_changes

        try:
            pesm_audit = audit_changes(project, baseline=pesm_baseline)
            audit_passed = bool(pesm_audit.get("scope_audit", {}).get("passed") and pesm_audit.get("scope_compliance"))
            checks.append({
                "name": "scope_audit",
                "required": True,
                "status": "passed" if audit_passed else "failed",
                "reason": "PESM scope audit passed" if audit_passed else "PESM scope audit found out-of-scope/risky changes",
                "out_of_scope_files": pesm_audit.get("out_of_scope_files") or [],
                "requires_approval": bool(pesm_audit.get("requires_approval")),
                "changed_files": pesm_audit.get("changed_files") or [],
            })
        except Exception as exc:
            checks.append({
                "name": "scope_audit",
                "required": True,
                "status": "failed",
                "reason": f"PESM baseline audit could not run: {type(exc).__name__}: {exc}",
                "out_of_scope_files": [],
            })

    peig_audit: dict[str, Any] | None = None
    if peig:
        from .peig import audit_product

        try:
            peig_audit = audit_product(project, "", write=True)
            peig_gate = peig_audit.get("gate") or {}
            checks.append({
                "name": "product_readiness_audit",
                "required": True,
                "status": "passed" if peig_gate.get("status") in {"PASS", "WARNING"} else "failed",
                "reason": str(peig_gate.get("summary") or peig_gate.get("status") or "PEIG audit finished"),
                "gate_status": peig_gate.get("status"),
                "findings_count": len(peig_audit.get("findings") or []),
                "blocking_git_commit": bool(peig_gate.get("blocks_git_commit")),
                "artifact": (peig_audit.get("artifacts") or {}).get("readiness_report", ""),
            })
        except Exception as exc:
            checks.append({
                "name": "product_readiness_audit",
                "required": True,
                "status": "failed",
                "reason": f"PEIG audit could not run: {type(exc).__name__}: {exc}",
            })

    if any(check["required"] and check["status"] == "failed" for check in checks):
        status = "FAIL"
        failed_names = [check["name"] for check in checks if check["required"] and check["status"] == "failed"]
        summary = f"Failed required check(s): {', '.join(failed_names)}"
    elif any(check["required"] and check["status"] != "passed" for check in checks):
        status = "INCOMPLETE"
        missing = [check["name"] for check in checks if check["required"] and check["status"] != "passed"]
        summary = f"Missing/incomplete required evidence: {', '.join(missing)}"
    else:
        status = "PASS"
        summary = "All required checks ran and passed; no high/critical static security finding."

    duration_ms = int((time.perf_counter() - started) * 1000)
    evidence_dir = project / ".neuroforge" / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    safe_label = re.sub(r"[^A-Za-z0-9_.-]+", "-", label or "verify").strip("-") or "verify"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    evidence_file = evidence_dir / f"{safe_label}-{stamp}-{os.getpid()}-{uuid.uuid4().hex[:12]}.json"
    payload: dict[str, Any] = {
        "engine": "neuroforge-v2-icm",
        "engine_version": __version__,
        "identity": "AI-First, NeuroForge-Assisted",
        "label": safe_label,
        "project": str(project),
        "started_at": started_at,
        "finished_at": _now(),
        "duration_ms": duration_ms,
        "status": status,
        "ok": status == "PASS",
        "gate": {"status": status, "summary": summary, "checks": checks},
        "checks": checks,
        "commands": commands,
        "findings": findings,
        "security": {"findings_count": len(findings), "high_or_critical": sum(1 for f in findings if f.get("severity") in {"critical", "high"})},
        "pesm_audit": pesm_audit,
        "peig": ({"gate": peig_audit.get("gate"), "counts": peig_audit.get("counts"), "readiness": peig_audit.get("readiness"), "artifact": (peig_audit.get("artifacts") or {}).get("readiness_report", "")} if peig_audit else None),
        "exit_code": 0 if status == "PASS" else (1 if status == "FAIL" else 2),
        "evidence_file": str(evidence_file),
        "note": "A required missing/skipped check is INCOMPLETE, never PASS. Browser checks are an HTTP smoke unless a real browser audit was run separately.",
    }
    evidence_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    state_path = project / ".neuroforge" / "state.json"
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["last_gate"] = status
            state["last_evidence"] = str(evidence_file)
            state["updated_at"] = _now()
            state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass
    try:
        from .observability import record_verify

        record_verify(project, payload)
    except Exception:
        pass
    return payload
