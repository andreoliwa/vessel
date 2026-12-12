# Copyright (c) 2026 W. Augusto Andreoli
"""Collect a redacted diagnostic report for one Docker Compose app."""

from __future__ import annotations

import re
import shutil
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_LOG_LINES = 200
_COMMAND_TIMEOUT_SECONDS = 60

# Hide the value of any name that looks like a credential, in env dumps, YAML, and log lines.
_SECRET_PATTERN = re.compile(
    r"""(?ix)
    (?P<name>[\w.-]*(?:password|passwd|psw|pswd|secret|token|api[_-]?key|private[_-]?key|user|usr|login)[\w.-]*)
    (?P<separator>["']?\s*[:=]\s*)
    (?P<value>[^\s,}]+)
    """,
)


def redact(text: str) -> str:
    """Replace the value of credential-like names with a placeholder."""
    return _SECRET_PATTERN.sub(lambda m: f"{m['name']}{m['separator']}REDACTED", text)


def _run(argv: list[str]) -> str:
    """Run a command and return its output, or a short note when it cannot run."""
    if shutil.which(argv[0]) is None:
        return f"(skipped: {argv[0]} is not installed)"
    try:
        result = subprocess.run(  # noqa: S603
            argv,
            capture_output=True,
            text=True,
            check=False,
            timeout=_COMMAND_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return f"(skipped: timed out after {_COMMAND_TIMEOUT_SECONDS}s)"
    output = (result.stdout + result.stderr).strip()
    if result.returncode:
        output += f"\n(exit code {result.returncode})"
    return output


def _container_states(compose_file: str) -> str:
    """Show the state and health of every container of the app, including stopped ones."""
    ids = _run(["docker", "compose", "-f", compose_file, "ps", "-a", "-q"]).split()
    if not ids or not all(re.fullmatch(r"[0-9a-f]+", item) for item in ids):
        return "(no containers found)"
    return _run(["docker", "inspect", "--format", "{{.Name}} {{json .State}}", *ids])


def _dns_check() -> str:
    """Check that the host resolves a public name."""
    try:
        return ", ".join(sorted({str(info[4][0]) for info in socket.getaddrinfo("example.com", None)}))
    except OSError as error:
        return f"DNS lookup failed: {error}"


def _default_route() -> list[str]:
    """Return the command that shows the default route on this operating system."""
    if sys.platform == "darwin":
        return ["route", "-n", "get", "default"]
    return ["ip", "route"]


def build_report(compose_file: str, lines: int = DEFAULT_LOG_LINES) -> str:
    """Return a redacted report about the app and the host network."""
    compose = ["docker", "compose", "-f", compose_file]
    sections = [
        ("date", datetime.now().astimezone().isoformat(timespec="seconds")),
        ("compose file", compose_file),
        ("containers", _run([*compose, "ps", "-a"])),
        ("container state and health", _container_states(compose_file)),
        (f"last {lines} log lines per service", _run([*compose, "logs", "--no-color", "--tail", str(lines)])),
        ("compose config", _run([*compose, "config"])),
        ("default route", _run(_default_route())),
        ("DNS", _dns_check()),
        ("docker networks", _run(["docker", "network", "ls"])),
    ]
    return redact("\n\n".join(f"== {title} ==\n{body}" for title, body in sections)) + "\n"


def write_report(compose_file: str, lines: int = DEFAULT_LOG_LINES) -> Path:
    """Write the report next to the compose file and return its path."""
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    path = Path(compose_file).parent / f"diag-{stamp}.log"
    path.write_text(build_report(compose_file, lines), encoding="utf-8")
    return path
