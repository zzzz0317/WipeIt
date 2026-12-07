"""Main interactive shell menu application for WipeIt."""

from __future__ import annotations

import os
from typing import Optional

from .discovery import detect_boot_media_disk, discover_disks
from .executor import SystemBackend
from .models import DiskInfo
from .ui import ConsoleUI
from .workflows.hdd import run_hdd_workflow
from .workflows.nvme import run_nvme_workflow
from .workflows.sata import run_sata_workflow


class WipeItApp:
    """Main controller for the WipeIt interactive console menu."""

    def __init__(
        self,
        backend: SystemBackend,
        ui: ConsoleUI,
        prompt_language: bool = True,
        show_disclaimer: bool = True,
    ) -> None:
        self.backend = backend
        self.ui = ui
        self.prompt_language = prompt_language
        self.show_disclaimer = show_disclaimer
        self.disks: list[DiskInfo] = []
        self.boot_mode: str = backend.detect_boot_mode()
        self.boot_media: Optional[str] = None

    def refresh_disks(self) -> None:
        self.boot_media = detect_boot_media_disk(self.backend)
        self.disks = discover_disks(self.backend)

    def _render_main_screen(self) -> None:
        self.ui.clear()
        self.ui.render_header(
            boot_mode=self.boot_mode,
            boot_media=self.boot_media,
            is_demo=self.backend.is_demo,
            is_root=self.backend.is_root(),
        )
        self.ui.render_all_disks_table(self.disks)
        self.ui.say(f"=== {self.ui.t('main_menu_title')} ===")
        self.ui.say(f"  {self.ui.t('menu_nvme')}")
        self.ui.say(f"  {self.ui.t('menu_sata')}")
        self.ui.say(f"  {self.ui.t('menu_hdd')}")
        self.ui.say(f"  {self.ui.t('menu_refresh')}")
        self.ui.say(f"  {self.ui.t('menu_lang')}")
        self.ui.say(f"  {self.ui.t('menu_shell')}")
        self.ui.say(f"  {self.ui.t('menu_power')}")
        self.ui.say(f"  {self.ui.t('menu_quit')}")
        self.ui.say()

    def _handle_power_menu(self) -> None:
        self.ui.say(f"\n=== {self.ui.t('power_title')} ===")
        self.ui.say(f"  {self.ui.t('power_reboot')}")
        self.ui.say(f"  {self.ui.t('power_off')}")
        self.ui.say(f"  {self.ui.t('power_cancel')}")
        choice = self.ui.ask(self.ui.t("prompt_choice")).strip().lower()
        if choice == "1":
            cmd = ["systemctl", "reboot"] if self.backend.which("systemctl") else ["reboot"]
            if self.ui.confirm_command(cmd, description="Reboot system"):
                self.backend.run_interactive(cmd)
        elif choice == "2":
            cmd = ["systemctl", "poweroff"] if self.backend.which("systemctl") else ["poweroff"]
            if self.ui.confirm_command(cmd, description="Power off system"):
                self.backend.run_interactive(cmd)

    def _handle_root_shell(self) -> None:
        self.ui.info(self.ui.t("entering_shell"))
        shell = os.environ.get("SHELL") or ("/bin/bash" if self.backend.which("bash") else "/bin/sh")
        self.backend.run_interactive([shell])

    def run(self) -> int:
        if self.prompt_language:
            chosen_lang = self.ui.prompt_startup_language()
            if chosen_lang is None:
                return 0
            self.ui.tr.lang = chosen_lang

        if self.show_disclaimer:
            if not self.ui.show_disclaimer():
                return 0

        self.refresh_disks()
        while True:
            try:
                self._render_main_screen()
                choice = self.ui.ask(self.ui.t("prompt_choice")).strip().lower()

                if choice == "1":
                    self.ui.clear()
                    run_nvme_workflow(self.backend, self.ui, self.disks)
                    self.refresh_disks()
                elif choice == "2":
                    self.ui.clear()
                    run_sata_workflow(self.backend, self.ui, self.disks)
                    self.refresh_disks()
                elif choice == "3":
                    run_hdd_workflow(self.backend, self.ui, boot_media_path=self.boot_media)
                    self.refresh_disks()
                elif choice == "r":
                    self.ui.info(self.ui.t("refreshing"))
                    self.refresh_disks()
                elif choice == "l":
                    self.ui.tr.toggle()
                elif choice == "s":
                    self._handle_root_shell()
                elif choice == "p":
                    self._handle_power_menu()
                elif choice in ("q", "exit"):
                    return 0
                else:
                    self.ui.error(self.ui.t("invalid_choice"))
                    self.ui.pause()
            except KeyboardInterrupt:
                self.ui.say()
                continue
