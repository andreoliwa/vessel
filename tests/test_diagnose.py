# Copyright (c) 2026 W. Augusto Andreoli
# Standard unittest assertions keep this suite consistent with the other tests.
# ruff: noqa: D102, PT009
"""Check the diagnostic report without Docker."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import typer.main
from click.testing import CliRunner

from vessel import diagnose
from vessel.main import app


class RedactTests(unittest.TestCase):
    """Credential-like values must not reach the report."""

    def test_hides_env_style_values(self) -> None:
        text = "OPENVPN_PASSWORD=hunter2 API_TOKEN: abc123 user=bob"
        result = diagnose.redact(text)
        for secret in ("hunter2", "abc123", "bob"):
            self.assertNotIn(secret, result)
        self.assertIn("OPENVPN_PASSWORD=REDACTED", result)

    def test_keeps_other_text(self) -> None:
        self.assertEqual("TZ: Europe/Berlin", diagnose.redact("TZ: Europe/Berlin"))


class ReportTests(unittest.TestCase):
    """The report is written next to the compose file and survives missing tools."""

    def test_missing_tool_is_noted(self) -> None:
        with patch("vessel.diagnose.shutil.which", return_value=None):
            self.assertIn("skipped: docker is not installed", diagnose.build_report("compose.yaml"))

    def test_report_is_redacted_and_written_beside_compose_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            compose = Path(directory) / "compose.yaml"
            compose.write_text("services: {}\n", encoding="utf-8")
            with patch("vessel.diagnose._run", return_value="DB_PASSWORD=secret"):
                path = diagnose.write_report(str(compose), 5)
            self.assertEqual(Path(directory), path.parent)
            self.assertTrue(path.name.startswith("diag-"))
            content = path.read_text(encoding="utf-8")
            self.assertNotIn("secret", content)
            self.assertIn("last 5 log lines", content)


class CommandTests(unittest.TestCase):
    """Every discovered app gets a diag command."""

    def test_diag_is_listed_for_apps(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "demo").mkdir()
            (Path(directory) / "demo" / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
            from vessel.discovery import _build_click_group

            group = _build_click_group(Path(directory) / "demo")
            result = CliRunner().invoke(group, ["diag", "--help"])
            self.assertEqual(0, result.exit_code, result.output)
            self.assertIn("--lines", result.output)
        self.assertIsNotNone(typer.main.get_command(app))
