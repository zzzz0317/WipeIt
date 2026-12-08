"""Tests for dynamic version resolution, display formatting, PEP 440 conversion, and UI rendering."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wipeit.i18n import Translator
from wipeit.ui import ConsoleUI
from wipeit.version import (
    DEFAULT_VERSION,
    format_display_version,
    resolve_version,
    to_pep440_version,
)


class TestVersion(unittest.TestCase):
    def test_env_override_takes_precedence(self) -> None:
        self.assertEqual(resolve_version(env={"WIPEIT_VERSION": "v2.1.0"}, use_baked=False), "v2.1.0")
        self.assertEqual(
            resolve_version(env={"WIPEIT_VERSION": "snapshot-abc1234"}, use_baked=False),
            "snapshot-abc1234",
        )

    def test_git_fallback_returns_tag_or_snapshot(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        resolved = resolve_version(repo_root=repo_root, env={}, use_baked=False)
        self.assertNotEqual(resolved, DEFAULT_VERSION)
        self.assertTrue(
            resolved.startswith("snapshot-") or re.match(r"^v?\d", resolved) is not None,
            f"Unexpected resolved git version: {resolved}",
        )

    def test_non_git_directory_returns_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            self.assertEqual(
                resolve_version(repo_root=Path(tmpdir), env={}, use_baked=False),
                DEFAULT_VERSION,
            )

    def test_format_display_version(self) -> None:
        self.assertEqual(format_display_version("v1.2.3"), "v1.2.3")
        self.assertEqual(format_display_version("1.2.3"), "v1.2.3")
        self.assertEqual(format_display_version("v1.2.3-rc1"), "v1.2.3-rc1")
        self.assertEqual(format_display_version("snapshot-1768482"), "snapshot-1768482")
        self.assertEqual(format_display_version(""), DEFAULT_VERSION)

    def test_to_pep440_version(self) -> None:
        self.assertEqual(to_pep440_version("v1.2.3"), "1.2.3")
        self.assertEqual(to_pep440_version("1.2.3"), "1.2.3")
        self.assertEqual(to_pep440_version("v1.2.3-rc.1"), "1.2.3rc1")
        self.assertEqual(to_pep440_version("v1.2.3-beta.2"), "1.2.3b2")
        self.assertEqual(to_pep440_version("v1.2.3-alpha.0"), "1.2.3a0")
        self.assertEqual(to_pep440_version("snapshot-1768482"), "0.0.0.dev0+1768482")
        self.assertEqual(to_pep440_version("snapshot-unknown"), "0.0.0.dev0")
        self.assertEqual(to_pep440_version("custom-tag"), "0.0.0.dev0")

    def test_ui_renders_snapshot_and_tag_versions(self) -> None:
        for raw_ver, expected in [
            ("snapshot-1768482", "(snapshot-1768482)"),
            ("v1.2.3", "(v1.2.3)"),
            ("1.2.3", "(v1.2.3)"),
        ]:
            outputs: list[str] = []
            answers = iter([""])
            ui = ConsoleUI(
                translator=Translator(lang="en"),
                use_color=False,
                clear_enabled=False,
                input_fn=lambda _: next(answers, ""),
                print_fn=lambda *args, **kwargs: outputs.append(" ".join(str(a) for a in args)),
                version=raw_ver,
            )
            ui.prompt_startup_language()
            ui.render_header(boot_mode="UEFI", boot_media=None, is_demo=True, is_root=True)
            rendered = "\n".join(outputs)
            self.assertIn(expected, rendered)
            self.assertNotIn("(vsnapshot-", rendered)
            self.assertNotIn("(vv", rendered)


if __name__ == "__main__":
    unittest.main()
