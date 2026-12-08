"""Terminal UI helpers: tabulate rendering, ANSI styling, multi-select, confirmation, and live monitor."""

from __future__ import annotations

import os
import sys
import time
from typing import Callable, Optional

from tabulate import tabulate
from wcwidth import wcswidth

from . import PROJECT_URL, __version__, format_display_version
from .discovery import format_size
from .executor import format_command
from .i18n import TRANSLATIONS, Translator
from .models import (
    AsyncJobRecord,
    AtaSecurityInfo,
    DiskInfo,
    DiskType,
    JobState,
    NvmeCapabilities,
)


class Ansi:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    UNDERLINE = "\033[4m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"


def style(text: str, *codes: str, enabled: bool = True) -> str:
    if not enabled or not codes:
        return text
    return "".join(codes) + text + Ansi.RESET


def _display_width(text: str) -> int:
    width = wcswidth(text)
    return width if width >= 0 else len(text)


def _center_pad(plain_text: str, total_width: int = 78) -> str:
    pad = max(0, (total_width - _display_width(plain_text)) // 2)
    return " " * pad


def parse_multi_select(raw: str, max_index: int) -> Optional[list[int]]:
    """Parse user multi-select input like '1', '1,3', '1-3', '1, 3-5', or 'all'.

    Returns sorted unique 1-based indices, empty list for explicit cancel ('0'/'q'),
    or None if the input is invalid.
    """
    text = raw.strip().lower()
    if not text:
        return None
    if text in ("0", "q", "quit", "back", "b"):
        return []
    if text in ("all", "*"):
        return list(range(1, max_index + 1))

    selected: set[int] = set()
    # Support both ASCII comma and Chinese comma/space separators
    normalized = text.replace("，", ",").replace(" ", ",")
    tokens = [tok for tok in normalized.split(",") if tok]
    if not tokens:
        return None

    for tok in tokens:
        if "-" in tok:
            parts = tok.split("-")
            if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
                return None
            start, end = int(parts[0]), int(parts[1])
            if start < 1 or end < 1 or start > max_index or end > max_index or start > end:
                return None
            selected.update(range(start, end + 1))
        else:
            if not tok.isdigit():
                return None
            idx = int(tok)
            if idx < 1 or idx > max_index:
                return None
            selected.add(idx)

    return sorted(selected)


def format_duration(seconds: float) -> str:
    secs = max(0, int(seconds))
    hours, rem = divmod(secs, 3600)
    minutes, sec = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{sec:02d}"
    return f"{minutes:02d}:{sec:02d}"


def format_progress_bar(percent: Optional[float], width: int = 16) -> str:
    if percent is None:
        return "--"
    clamped = min(100.0, max(0.0, percent))
    filled = int(round((clamped / 100.0) * width))
    bar = "#" * filled + "-" * (width - filled)
    return f"[{bar}] {clamped:5.1f}%"


class ConsoleUI:
    """Interactive terminal interface powered by tabulate."""

    def __init__(
        self,
        translator: Translator,
        use_color: bool = True,
        clear_enabled: bool = True,
        input_fn: Callable[[str], str] = input,
        print_fn: Callable[..., None] = print,
        version: Optional[str] = None,
        project_url: Optional[str] = None,
    ) -> None:
        self.tr = translator
        self.use_color = use_color and self._supports_ansi()
        self.clear_enabled = clear_enabled
        self._input = input_fn
        self._print = print_fn
        self.version = version if version is not None else __version__
        self.project_url = project_url if project_url is not None else PROJECT_URL

    @staticmethod
    def _supports_ansi() -> bool:
        if os.name == "nt":
            # Enable VT processing on Windows 10+ when available
            try:
                import ctypes

                kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
                handle = kernel32.GetStdHandle(-11)
                mode = ctypes.c_ulong()
                if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                    kernel32.SetConsoleMode(handle, mode.value | 0x0004)
                    return True
            except Exception:
                return False
        return True

    def t(self, key: str, **kwargs: object) -> str:
        return self.tr.t(key, **kwargs)

    def clear(self) -> None:
        if not self.clear_enabled:
            return
        if sys.stdout.isatty():
            self._print("\033[2J\033[H", end="")

    def say(self, text: str = "") -> None:
        self._print(text)

    def info(self, text: str) -> None:
        self._print(style(text, Ansi.CYAN, enabled=self.use_color))

    def success(self, text: str) -> None:
        self._print(style(text, Ansi.BOLD, Ansi.GREEN, enabled=self.use_color))

    def warn(self, text: str) -> None:
        self._print(style(text, Ansi.BOLD, Ansi.YELLOW, enabled=self.use_color))

    def error(self, text: str) -> None:
        self._print(style(text, Ansi.BOLD, Ansi.RED, enabled=self.use_color))

    def ask(self, prompt: str) -> str:
        try:
            return self._input(style(prompt, Ansi.BOLD, Ansi.WHITE, enabled=self.use_color))
        except EOFError:
            return "q"

    def pause(self) -> None:
        self.ask(f"\n{self.t('press_enter')}")

    def disk_type_label(self, disk_type: DiskType) -> str:
        mapping = {
            DiskType.NVME_SSD: "type_nvme_ssd",
            DiskType.SATA_SSD: "type_sata_ssd",
            DiskType.HDD: "type_hdd",
            DiskType.USB: "type_usb",
            DiskType.OTHER: "type_other",
        }
        return self.t(mapping.get(disk_type, "type_other"))

    def render_project_banner(self, *, force_english: bool = False) -> None:
        """Render the unified centered project title, version, and project link banner."""
        width = 78
        line = "=" * width
        display_ver = format_display_version(self.version)
        app_title = (
            TRANSLATIONS["en"]["app_title"]
            if force_english
            else self.t("app_title")
        )
        ver_tag = f"({display_ver})"
        plain_title_line = f"{app_title}  {ver_tag}"

        if self.use_color and app_title.startswith("WipeIt"):
            styled_title = (
                style("Wipe", Ansi.BOLD, enabled=True)
                + style("It", Ansi.BOLD, Ansi.CYAN, enabled=True)
                + style(app_title[len("WipeIt"):], Ansi.BOLD, enabled=True)
            )
        else:
            styled_title = style(app_title, Ansi.BOLD, Ansi.CYAN, enabled=self.use_color)

        styled_ver = style(ver_tag, Ansi.DIM, enabled=self.use_color)
        styled_url = style(self.project_url, Ansi.UNDERLINE, Ansi.CYAN, enabled=self.use_color)

        self.say(style(line, Ansi.CYAN, enabled=self.use_color))
        self.say(f"{_center_pad(plain_title_line, width)}{styled_title}  {styled_ver}")
        self.say(f"{_center_pad(self.project_url, width)}{styled_url}")
        self.say(style(line, Ansi.CYAN, enabled=self.use_color))

    def prompt_startup_language(self) -> Optional[str]:
        """Display an English startup language menu defaulting to English. Returns 'en', 'zh', or None on cancel."""
        raw_linux_console = os.environ.get("TERM", "") == "linux" and not os.environ.get("FBTERM")
        zh_label = (
            "[2] Chinese (简体中文)"
            if not raw_linux_console
            else "[2] Chinese (requires framebuffer for CJK glyphs)"
        )
        while True:
            self.clear()
            self.render_project_banner(force_english=True)
            self.say()
            self.say(style("=== Select Language ===", Ansi.BOLD, enabled=self.use_color))
            self.say("  [1] English (Default)")
            self.say(f"  {zh_label}")
            self.say()
            try:
                raw = self._input(
                    style("Select language [1]: ", Ansi.BOLD, Ansi.WHITE, enabled=self.use_color)
                ).strip().lower()
            except (KeyboardInterrupt, EOFError):
                return None

            if raw in ("", "1", "en", "english"):
                return "en"
            if raw in ("2", "zh", "cn", "chinese"):
                return "zh"
            self.error("Invalid selection. Enter 1 for English, 2 for Chinese, or press Enter for default.")

    def show_disclaimer(self) -> bool:
        """Display the data-loss disclaimer in the active language and wait for Enter to confirm."""
        self.clear()
        self.render_project_banner()
        self.say()
        self.say(style(f"  [!] {self.t('disclaimer_title')}", Ansi.BOLD, Ansi.RED, enabled=self.use_color))
        self.say(style("-" * 78, Ansi.RED, enabled=self.use_color))
        for line in self.t("disclaimer_body").splitlines():
            self.say(f"  {line}" if line else "")
        self.say()
        self.say(style("=" * 78, Ansi.YELLOW, enabled=self.use_color))
        try:
            self._input(style(self.t("disclaimer_prompt"), Ansi.BOLD, Ansi.YELLOW, enabled=self.use_color))
            return True
        except (KeyboardInterrupt, EOFError):
            return False

    def render_header(
        self,
        boot_mode: str,
        boot_media: Optional[str],
        is_demo: bool,
        is_root: bool,
    ) -> None:
        self.render_project_banner()
        media_str = boot_media if boot_media else self.t("boot_media_none")
        self.say(
            f"  {self.t('boot_mode')}: {style(boot_mode, Ansi.BOLD, enabled=self.use_color)}   |   "
            f"{self.t('boot_media')}: {style(media_str, Ansi.YELLOW, enabled=self.use_color)}"
        )
        if is_demo:
            self.warn(f"  [!] {self.t('demo_banner')}")
        elif not is_root:
            self.warn(f"  [!] {self.t('non_root_warn')}")
        self.say()

    def render_all_disks_table(self, disks: list[DiskInfo]) -> None:
        self.say(style(f"=== {self.t('all_disks_title')} ===", Ansi.BOLD, enabled=self.use_color))
        if not disks:
            self.warn(self.t("no_disks_found"))
            self.say()
            return

        headers = [
            self.t("col_index"),
            self.t("col_type"),
            self.t("col_path"),
            self.t("col_size"),
            self.t("col_model"),
            self.t("col_serial"),
            self.t("col_status"),
        ]
        rows = []
        for idx, d in enumerate(disks, start=1):
            status = (
                style(self.t("status_protected"), Ansi.YELLOW, enabled=self.use_color)
                if d.is_boot_media
                else style(self.t("status_ready"), Ansi.GREEN, enabled=self.use_color)
            )
            rows.append(
                [
                    idx,
                    self.disk_type_label(d.disk_type),
                    d.path,
                    format_size(d.size_bytes),
                    d.display_model,
                    d.display_serial,
                    status,
                ]
            )
        self.say(tabulate(rows, headers=headers, tablefmt="rounded_grid"))
        self.say()

    def render_selectable_disks_table(
        self,
        title: str,
        disks: list[DiskInfo],
        extra_header: Optional[str] = None,
        extra_values: Optional[dict[str, str]] = None,
    ) -> None:
        self.say(style(f"=== {title} ===", Ansi.BOLD, Ansi.CYAN, enabled=self.use_color))
        headers = [
            self.t("col_index"),
            self.t("col_type"),
            self.t("col_path"),
            self.t("col_size"),
            self.t("col_model"),
            self.t("col_serial"),
        ]
        if extra_header:
            headers.append(extra_header)

        rows = []
        for idx, d in enumerate(disks, start=1):
            row = [
                idx,
                self.disk_type_label(d.disk_type),
                d.path,
                format_size(d.size_bytes),
                d.display_model,
                d.display_serial,
            ]
            if extra_header:
                row.append((extra_values or {}).get(d.path, "-"))
            rows.append(row)
        self.say(tabulate(rows, headers=headers, tablefmt="rounded_grid"))
        self.say()

    def prompt_multi_select_disks(self, disks: list[DiskInfo]) -> list[DiskInfo]:
        """Prompt user to pick one or more disks; returns [] if cancelled."""
        while True:
            raw = self.ask(self.t("select_disks_hint"))
            indices = parse_multi_select(raw, len(disks))
            if indices is None:
                self.error(self.t("invalid_selection"))
                continue
            if not indices:
                return []
            selected = [disks[i - 1] for i in indices]
            self.info(self.t("selected_disks_summary", count=len(selected)))
            for d in selected:
                self.say(
                    f"  - {d.path} | {format_size(d.size_bytes)} | {d.display_model} | SN: {d.display_serial}"
                )
            self.say()
            return selected

    def confirm_command(
        self,
        command: list[str],
        description: str,
        target_disk: Optional[DiskInfo] = None,
    ) -> bool:
        """Display the exact command in a prominent warning box and require explicit user confirmation."""
        cmd_str = format_command(command)
        border = "-" * 78
        self.say()
        self.say(style(border, Ansi.RED, enabled=self.use_color))
        self.say(style(f"  [!] {self.t('confirm_cmd_header')}", Ansi.BOLD, Ansi.RED, enabled=self.use_color))
        self.say(style(border, Ansi.RED, enabled=self.use_color))
        if target_disk is not None:
            self.say(
                f"  {self.t('confirm_cmd_target')}: "
                f"{style(target_disk.path, Ansi.BOLD, Ansi.YELLOW, enabled=self.use_color)} "
                f"({format_size(target_disk.size_bytes)}, {target_disk.display_model}, SN: {target_disk.display_serial})"
            )
        self.say(f"  {self.t('confirm_cmd_desc')}: {description}")
        self.say(
            f"  {self.t('confirm_cmd_line')}:\n    "
            f"{style(cmd_str, Ansi.BOLD, Ansi.CYAN, enabled=self.use_color)}"
        )
        self.say(style(border, Ansi.RED, enabled=self.use_color))
        ans = self.ask(self.t("confirm_cmd_prompt")).strip().lower()
        return ans in ("y", "yes")

    def format_ata_summary(self, sec: AtaSecurityInfo) -> str:
        if not sec.supported:
            return "Unsupported"
        parts = []
        if sec.frozen:
            parts.append(style("FROZEN", Ansi.BOLD, Ansi.RED, enabled=self.use_color))
        else:
            parts.append(style("Not Frozen", Ansi.GREEN, enabled=self.use_color))
        if sec.locked:
            parts.append(style("LOCKED", Ansi.RED, enabled=self.use_color))
        if sec.enhanced_erase_supported:
            est = (
                f"{sec.enhanced_erase_time_minutes}m"
                if sec.enhanced_erase_time_minutes is not None
                else "?"
            )
            parts.append(f"Enhanced({est})")
        else:
            est = (
                f"{sec.erase_time_minutes}m"
                if sec.erase_time_minutes is not None
                else "?"
            )
            parts.append(f"Std({est})")
        return " / ".join(parts)

    def format_nvme_caps_summary(self, caps: NvmeCapabilities) -> str:
        modes = []
        if caps.sanitize_block_erase:
            modes.append("San:Block")
        if caps.sanitize_crypto_erase:
            modes.append("San:Crypto")
        if caps.sanitize_overwrite:
            modes.append("San:Overwrite")
        if caps.format_supported:
            modes.append("Fmt:Crypto" if caps.crypto_format_supported else "Fmt:User")
        return ", ".join(modes) if modes else "Format"

    def state_label(self, state: JobState) -> str:
        key_map = {
            JobState.PENDING: ("state_pending", Ansi.DIM),
            JobState.RUNNING: ("state_running", Ansi.YELLOW),
            JobState.COMPLETED: ("state_completed", Ansi.GREEN),
            JobState.FAILED: ("state_failed", Ansi.RED),
            JobState.SKIPPED: ("state_skipped", Ansi.DIM),
        }
        key, color = key_map[state]
        return style(self.t(key), Ansi.BOLD, color, enabled=self.use_color)

    def render_job_monitor(
        self,
        jobs: list[AsyncJobRecord],
        done: bool = False,
        show_est: bool = False,
    ) -> None:
        self.clear()
        self.say(style(f"=== {self.t('monitor_title')} ===", Ansi.BOLD, Ansi.CYAN, enabled=self.use_color))
        if done:
            self.success(self.t("monitor_done"))
        else:
            self.info(self.t("monitor_hint"))
        self.say()

        headers = [
            self.t("col_path"),
            self.t("col_model"),
            self.t("col_method"),
            self.t("col_status"),
            self.t("col_progress"),
            self.t("col_elapsed"),
        ]
        if show_est:
            headers.append(self.t("col_est"))
        headers.append(self.t("col_detail"))

        now = time.monotonic()
        rows = []
        for job in jobs:
            if job.started_at > 0:
                end_t = job.finished_at if job.finished_at > 0 else now
                elapsed_str = format_duration(end_t - job.started_at)
            else:
                elapsed_str = "--:--"

            detail = job.status_detail
            if job.state == JobState.FAILED and job.stderr_snippet:
                detail = f"{detail} ({job.stderr_snippet[:60]})" if detail else job.stderr_snippet[:60]

            row = [
                job.disk.path,
                job.disk.display_model,
                job.method_label,
                self.state_label(job.state),
                format_progress_bar(job.progress_percent),
                elapsed_str,
            ]
            if show_est:
                est_str = f"~{job.estimated_minutes} min" if job.estimated_minutes else "-"
                row.append(est_str)
            row.append(detail or "-")
            rows.append(row)

        self.say(tabulate(rows, headers=headers, tablefmt="rounded_grid"))
        self.say()
