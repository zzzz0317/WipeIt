"""Workflow tests for HDD, NVMe SSD, and SATA SSD erasure with confirmation gating and async polling."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wipeit import PROJECT_URL
from wipeit.app import WipeItApp
from wipeit.executor import MockBackend
from wipeit.i18n import Translator
from wipeit.ui import ConsoleUI
from wipeit.workflows.hdd import run_hdd_workflow
from wipeit.workflows.nvme import run_nvme_workflow
from wipeit.workflows.sata import TEMP_ATA_PASSWORD, run_sata_workflow


class ScriptedIO:
    def __init__(self, answers: list[str]) -> None:
        self._iter = iter(answers)
        self.outputs: list[str] = []

    def input_fn(self, prompt: str) -> str:
        self.outputs.append(prompt)
        try:
            return next(self._iter)
        except StopIteration:
            return ""

    def print_fn(self, *args: object, **kwargs: object) -> None:
        sep = str(kwargs.get("sep", " "))
        self.outputs.append(sep.join(str(a) for a in args))

    @property
    def full_text(self) -> str:
        return "\n".join(self.outputs)


class TestWorkflows(unittest.TestCase):
    def _make_ui(self, answers: list[str], lang: str = "zh") -> tuple[ConsoleUI, ScriptedIO]:
        io = ScriptedIO(answers)
        ui = ConsoleUI(
            translator=Translator(lang=lang),
            use_color=False,
            clear_enabled=False,
            input_fn=io.input_fn,
            print_fn=io.print_fn,
        )
        return ui, io

    def test_hdd_workflow_launches_nwipe_excluding_boot_media(self) -> None:
        backend = MockBackend(fast_mode=True)
        ui, _ = self._make_ui([""])
        rc = run_hdd_workflow(backend, ui, boot_media_path="/dev/sde")
        self.assertEqual(rc, 0)
        self.assertEqual(backend.executed_commands, [["nwipe", "--exclude", "/dev/sde"]])

    def test_nvme_sanitize_multi_select_with_per_command_confirmation(self) -> None:
        backend = MockBackend(fast_mode=True)
        # Select both NVMe drives ("1,2"), method "1" (Sanitize), action "1" (Block Erase),
        # Confirm drive 1 ("y"), Decline drive 2 ("n"), Press Enter ("")
        ui, io = self._make_ui(["1,2", "1", "1", "y", "n", ""])
        run_nvme_workflow(backend, ui, backend.get_mock_disks())

        # Only /dev/nvme0 should have been sanitized; /dev/nvme1 was declined
        self.assertEqual(
            backend.executed_commands,
            [["nvme", "sanitize", "/dev/nvme0", "-a", "2"]],
        )
        self.assertIn("100.0%", io.full_text)
        self.assertIn("已完成", io.full_text)
        self.assertIn("已跳过", io.full_text)

    def test_nvme_format_multi_select_async(self) -> None:
        backend = MockBackend(fast_mode=True)
        # Select all NVMe ("all"), method "2" (Format), ses "1" (User Data),
        # confirm both ("y", "y"), press enter ("")
        ui, io = self._make_ui(["all", "2", "1", "y", "y", ""])
        run_nvme_workflow(backend, ui, backend.get_mock_disks())

        self.assertEqual(
            backend.executed_commands,
            [
                ["nvme", "format", "/dev/nvme0n1", "--ses=1", "--force"],
                ["nvme", "format", "/dev/nvme1n1", "--ses=1", "--force"],
            ],
        )
        self.assertIn("Format completed", io.full_text)

    def test_sata_ata_secure_erase_unfreeze_and_async_complete(self) -> None:
        backend = MockBackend(fast_mode=True)
        # Select SATA SSD #1 (/dev/sda, which starts FROZEN!),
        # Method "1" (ATA Enhanced Secure Erase),
        # Frozen menu -> "1" (rtcwake), confirm rtcwake -> "y",
        # Confirm set-pass -> "y", confirm erase-enhanced -> "y", pause -> ""
        ui, io = self._make_ui(["1", "1", "1", "y", "y", "y", ""])
        run_sata_workflow(backend, ui, backend.get_mock_disks())

        self.assertEqual(
            backend.executed_commands,
            [
                ["rtcwake", "-m", "mem", "-s", "5"],
                ["hdparm", "--user-master", "u", "--security-set-pass", TEMP_ATA_PASSWORD, "/dev/sda"],
                ["hdparm", "--user-master", "u", "--security-erase-enhanced", TEMP_ATA_PASSWORD, "/dev/sda"],
            ],
        )
        self.assertIn("ATA Secure Erase completed", io.full_text)
        self.assertFalse(backend.get_mock_ata_security("/dev/sda").enabled)
        self.assertFalse(backend.get_mock_ata_security("/dev/sda").frozen)

    def test_sata_ata_safety_disable_password_when_erase_declined(self) -> None:
        backend = MockBackend(fast_mode=True)
        # Select SATA SSD #2 (/dev/sdb, not frozen),
        # Method "2" (Standard ATA Secure Erase),
        # Confirm set-pass -> "y", Decline erase -> "n", Confirm safety disable -> "y", pause -> ""
        ui, _ = self._make_ui(["2", "2", "y", "n", "y", ""])
        run_sata_workflow(backend, ui, backend.get_mock_disks())

        self.assertEqual(
            backend.executed_commands,
            [
                ["hdparm", "--user-master", "u", "--security-set-pass", TEMP_ATA_PASSWORD, "/dev/sdb"],
                ["hdparm", "--user-master", "u", "--security-disable", TEMP_ATA_PASSWORD, "/dev/sdb"],
            ],
        )
        self.assertFalse(backend.get_mock_ata_security("/dev/sdb").enabled)

    def test_main_app_startup_default_english_and_disclaimer(self) -> None:
        backend = MockBackend(fast_mode=True)
        # Press Enter for default English (""), Enter to accept disclaimer (""), quit ("q")
        ui, io = self._make_ui(["", "", "q"], lang="en")
        app = WipeItApp(backend=backend, ui=ui)
        rc = app.run()

        self.assertEqual(rc, 0)
        self.assertIn("=== Select Language ===", io.full_text)
        self.assertIn("[1] English (Default)", io.full_text)
        self.assertIn("IMPORTANT NOTICE & DISCLAIMER", io.full_text)
        self.assertIn("CANNOT be recovered", io.full_text)
        self.assertIn("All Detected Storage Devices", io.full_text)
        self.assertEqual(io.full_text.count("WipeIt Secure Disk Erasure System"), 3)
        self.assertEqual(io.full_text.count(PROJECT_URL), 3)
        self.assertEqual(ui.tr.lang, "en")

    def test_main_app_smoke_select_chinese_disclaimer_refresh_toggle_hdd_quit(self) -> None:
        backend = MockBackend(fast_mode=True)
        # Choose "2" (Chinese), Enter to accept disclaimer (""),
        # Refresh ("r"), toggle to English ("l"), launch HDD ("3"), pause (""), quit ("q")
        ui, io = self._make_ui(["2", "", "r", "l", "3", "", "q"], lang="en")
        app = WipeItApp(backend=backend, ui=ui)
        rc = app.run()

        self.assertEqual(rc, 0)
        self.assertIn("=== Select Language ===", io.full_text)
        self.assertIn("WipeIt Secure Disk Erasure System", io.full_text)
        self.assertIn("WipeIt 硬盘安全清空系统", io.full_text)
        self.assertIn(PROJECT_URL, io.full_text)
        self.assertNotIn("Project:", io.full_text)
        self.assertNotIn("项目链接:", io.full_text)
        self.assertIn("重要声明与免责条款", io.full_text)
        self.assertIn("无法通过任何手段恢复", io.full_text)
        self.assertIn("Samsung SSD 980 PRO 1TB", io.full_text)
        self.assertIn("BOOT MEDIA (Protected)", io.full_text)
        self.assertEqual(backend.executed_commands, [["nwipe", "--exclude", "/dev/sde"]])

    def test_language_disclaimer_and_main_menus_each_render_title_and_link(self) -> None:
        for lang, expected_title in [
            ("en", "WipeIt Secure Disk Erasure System"),
            ("zh", "WipeIt 硬盘安全清空系统"),
        ]:
            # 1. Language menu (always English)
            ui_lang, io_lang = self._make_ui(["1"], lang=lang)
            ui_lang.prompt_startup_language()
            self.assertIn("WipeIt Secure Disk Erasure System", io_lang.full_text)
            self.assertIn(PROJECT_URL, io_lang.full_text)
            self.assertNotIn("Project:", io_lang.full_text)

            # 2. Disclaimer menu (localized)
            ui_disc, io_disc = self._make_ui([""], lang=lang)
            self.assertTrue(ui_disc.show_disclaimer())
            self.assertIn(expected_title, io_disc.full_text)
            self.assertIn(PROJECT_URL, io_disc.full_text)
            self.assertNotIn("项目链接:", io_disc.full_text)

            # 3. Main menu header (localized)
            ui_main, io_main = self._make_ui([], lang=lang)
            ui_main.render_header(boot_mode="UEFI", boot_media="/dev/sde", is_demo=True, is_root=True)
            self.assertIn(expected_title, io_main.full_text)
            self.assertIn(PROJECT_URL, io_main.full_text)
            self.assertNotIn("项目链接:", io_main.full_text)


if __name__ == "__main__":
    unittest.main()
