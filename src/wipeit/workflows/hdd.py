"""HDD erasure workflow: directly launch nwipe while protecting the Live boot medium."""

from __future__ import annotations

from typing import Optional

from ..executor import SystemBackend
from ..ui import ConsoleUI


def run_hdd_workflow(
    backend: SystemBackend,
    ui: ConsoleUI,
    boot_media_path: Optional[str] = None,
) -> int:
    """Directly launch nwipe for HDD wiping, excluding Live boot media if detected."""
    if not backend.which("nwipe"):
        ui.error(ui.t("hdd_nwipe_missing"))
        ui.pause()
        return 127

    cmd = ["nwipe"]
    if boot_media_path:
        cmd.extend(["--exclude", boot_media_path])

    ui.info(ui.t("hdd_launch_nwipe"))
    res = backend.run_interactive(cmd)
    if res.return_code != 0 and res.stderr:
        ui.error(ui.t("cmd_failed", rc=res.return_code))
        ui.say(res.stderr)
        ui.pause()
    elif backend.is_demo:
        ui.pause()
    return res.return_code
