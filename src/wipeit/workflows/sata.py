"""SATA SSD erasure workflow: ATA Secure Erase / Enhanced (with frozen unfreeze + per-command confirm + async monitor) and Nwipe."""

from __future__ import annotations

import time
from typing import Optional

from ..discovery import query_ata_security
from ..executor import AsyncProcessHandle, SystemBackend
from ..models import AsyncJobRecord, AtaSecurityInfo, DiskInfo, DiskType, JobState
from ..ui import ConsoleUI

TEMP_ATA_PASSWORD = "WipeIt"


def _choose_sata_method(ui: ConsoleUI) -> Optional[str]:
    ui.say(f"=== {ui.t('select_method_title')} ===")
    ui.say(f"  {ui.t('sata_method_enhanced')}")
    ui.say(f"  {ui.t('sata_method_standard')}")
    ui.say(f"  {ui.t('sata_method_nwipe')}")
    ui.say(f"  {ui.t('method_back')}")
    while True:
        choice = ui.ask(ui.t("prompt_choice")).strip().lower()
        if choice == "1":
            return "ata_enhanced"
        if choice == "2":
            return "ata_standard"
        if choice == "3":
            return "nwipe"
        if choice in ("0", "q", "b"):
            return None
        ui.error(ui.t("invalid_choice"))


def _handle_frozen_drives(
    backend: SystemBackend,
    ui: ConsoleUI,
    selected: list[DiskInfo],
    sec_map: dict[str, AtaSecurityInfo],
) -> Optional[list[DiskInfo]]:
    """Detect frozen SATA drives and guide user through unfreezing (rtcwake or hot-replug)."""
    while True:
        frozen_disks = [
            d for d in selected if sec_map[d.path].supported and sec_map[d.path].frozen
        ]
        if not frozen_disks:
            return selected

        ui.warn(ui.t("sata_frozen_warn"))
        for d in frozen_disks:
            ui.say(f"  - {d.path} ({d.display_model}, SN: {d.display_serial})")
        ui.say()
        ui.say(ui.t("sata_frozen_menu"))
        ui.say(f"  {ui.t('sata_unfreeze_rtcwake')}")
        ui.say(f"  {ui.t('sata_unfreeze_replug')}")
        ui.say(f"  {ui.t('sata_unfreeze_skip')}")
        ui.say(f"  {ui.t('sata_unfreeze_cancel')}")

        choice = ui.ask(ui.t("prompt_choice")).strip().lower()
        if choice == "1":
            cmd = ["rtcwake", "-m", "mem", "-s", "5"]
            confirmed = ui.confirm_command(
                command=cmd,
                description="Suspend-to-RAM for 5s to unfreeze SATA drive(s)",
            )
            if confirmed:
                ui.info(ui.t("cmd_executing"))
                res = backend.run_capture(cmd, timeout=60.0)
                if res.return_code != 0:
                    ui.error(ui.t("cmd_failed", rc=res.return_code))
                    if res.stderr:
                        ui.say(f"  {res.stderr.strip()}")
                else:
                    ui.success(ui.t("cmd_success"))
                # Re-query security status after resume
                for d in selected:
                    sec_map[d.path] = query_ata_security(backend, d)
            else:
                ui.warn(ui.t("cmd_skipped"))
        elif choice == "2":
            ui.ask(ui.t("sata_replug_prompt"))
            for d in selected:
                sec_map[d.path] = query_ata_security(backend, d)
        elif choice == "3":
            remaining = [d for d in selected if not sec_map[d.path].frozen]
            return remaining
        elif choice in ("0", "q", "b"):
            return None
        else:
            ui.error(ui.t("invalid_choice"))


def _run_ata_secure_erase(
    backend: SystemBackend,
    ui: ConsoleUI,
    selected: list[DiskInfo],
    sec_map: dict[str, AtaSecurityInfo],
    enhanced: bool,
) -> list[AsyncJobRecord]:
    # Refresh security states before starting
    for d in selected:
        sec_map[d.path] = query_ata_security(backend, d)

    eligible = _handle_frozen_drives(backend, ui, selected, sec_map)
    if not eligible:
        return []

    jobs: list[AsyncJobRecord] = []
    handles: list[tuple[AsyncJobRecord, AsyncProcessHandle]] = []

    for disk in eligible:
        sec = sec_map[disk.path]
        if not sec.supported:
            ui.warn(ui.t("sata_not_supported", path=disk.path))
            continue
        if sec.locked:
            ui.error(ui.t("sata_locked_warn", path=disk.path))
            continue

        use_enhanced = enhanced
        if use_enhanced and not sec.enhanced_erase_supported:
            ui.warn(ui.t("sata_enhanced_fallback", path=disk.path))
            use_enhanced = False

        erase_flag = "--security-erase-enhanced" if use_enhanced else "--security-erase"
        method_label = (
            "ATA Enhanced Secure Erase" if use_enhanced else "ATA Secure Erase"
        )
        est_minutes = (
            sec.enhanced_erase_time_minutes
            if use_enhanced and sec.enhanced_erase_time_minutes is not None
            else sec.erase_time_minutes
        )

        # Command 1: Set temporary ATA security password (mandatory user confirmation)
        set_pass_cmd = [
            "hdparm",
            "--user-master",
            "u",
            "--security-set-pass",
            TEMP_ATA_PASSWORD,
            disk.path,
        ]
        erase_cmd = [
            "hdparm",
            "--user-master",
            "u",
            erase_flag,
            TEMP_ATA_PASSWORD,
            disk.path,
        ]
        job = AsyncJobRecord(
            disk=disk,
            method_label=method_label,
            command=erase_cmd,
            estimated_minutes=est_minutes,
        )
        jobs.append(job)

        if not ui.confirm_command(
            command=set_pass_cmd,
            description=ui.t("sata_step_set_pass"),
            target_disk=disk,
        ):
            job.state = JobState.SKIPPED
            job.status_detail = ui.t("cmd_skipped")
            ui.warn(ui.t("cmd_skipped"))
            continue

        ui.info(ui.t("cmd_executing"))
        pass_res = backend.run_capture(set_pass_cmd, timeout=30.0)
        if pass_res.return_code != 0:
            job.state = JobState.FAILED
            job.return_code = pass_res.return_code
            job.stderr_snippet = (pass_res.stderr or pass_res.stdout).strip()
            job.status_detail = f"set-pass failed (rc={pass_res.return_code})"
            ui.error(ui.t("cmd_failed", rc=pass_res.return_code))
            if job.stderr_snippet:
                ui.say(f"  {job.stderr_snippet}")
            continue
        ui.success(ui.t("cmd_success"))

        # Command 2: Issue ATA Secure Erase (mandatory user confirmation, async execution)
        if not ui.confirm_command(
            command=erase_cmd,
            description=ui.t("sata_step_erase"),
            target_disk=disk,
        ):
            job.state = JobState.SKIPPED
            job.status_detail = ui.t("cmd_skipped")
            ui.warn(ui.t("cmd_skipped"))
            # Safety cleanup: offer to disable the temporary ATA password so drive is not left locked!
            disable_cmd = [
                "hdparm",
                "--user-master",
                "u",
                "--security-disable",
                TEMP_ATA_PASSWORD,
                disk.path,
            ]
            if ui.confirm_command(
                command=disable_cmd,
                description=ui.t("sata_step_disable_pass"),
                target_disk=disk,
            ):
                dis_res = backend.run_capture(disable_cmd, timeout=30.0)
                if dis_res.return_code == 0:
                    ui.success(ui.t("cmd_success"))
                else:
                    ui.error(ui.t("cmd_failed", rc=dis_res.return_code))
            continue

        job.state = JobState.RUNNING
        job.started_at = time.monotonic()
        job.status_detail = "Erasing in background..."
        handle = backend.start_async(erase_cmd)
        handles.append((job, handle))

    # Monitor all running ATA Secure Erase subprocesses asynchronously
    while any(j.state == JobState.RUNNING for j in jobs):
        now = time.monotonic()
        for job, handle in handles:
            if job.state != JobState.RUNNING:
                continue
            rc = handle.poll()
            if rc is not None:
                res = handle.result()
                job.finished_at = time.monotonic()
                job.return_code = res.return_code
                if res.return_code == 0:
                    job.state = JobState.COMPLETED
                    job.progress_percent = 100.0
                    job.status_detail = "ATA Secure Erase completed"
                else:
                    job.state = JobState.FAILED
                    job.stderr_snippet = (res.stderr or res.stdout).strip()
                    job.status_detail = f"rc={res.return_code}"
            elif job.estimated_minutes and job.estimated_minutes > 0:
                elapsed_min = (now - job.started_at) / 60.0
                # Cap estimated progress at 99% until hdparm actually exits
                job.progress_percent = min(99.0, (elapsed_min / job.estimated_minutes) * 100.0)

        still_running = any(j.state == JobState.RUNNING for j in jobs)
        ui.render_job_monitor(jobs, done=not still_running, show_est=True)
        if still_running:
            backend.sleep(2.0)

    if not handles and jobs:
        ui.render_job_monitor(jobs, done=True, show_est=True)

    # Post-erase verification via hdparm -I for completed jobs
    completed_jobs = [j for j in jobs if j.state == JobState.COMPLETED]
    if completed_jobs:
        ui.info(f"=== {ui.t('sata_verify_title')} ===")
        for job in completed_jobs:
            post_sec = query_ata_security(backend, job.disk)
            state_str = "unlocked / password cleared" if not post_sec.enabled else "WARNING: security still enabled"
            ui.say(f"  - {job.disk.path}: {state_str}")
        ui.say()

    ui.pause()
    return jobs


def _run_sata_nwipe(
    backend: SystemBackend,
    ui: ConsoleUI,
    selected: list[DiskInfo],
) -> int:
    if not backend.which("nwipe"):
        ui.error(ui.t("hdd_nwipe_missing"))
        ui.pause()
        return 127
    cmd = ["nwipe"] + [d.path for d in selected]
    confirmed = ui.confirm_command(
        command=cmd,
        description="Nwipe interactive wipe on selected SATA SSD(s)",
        target_disk=selected[0] if len(selected) == 1 else None,
    )
    if not confirmed:
        ui.warn(ui.t("cmd_skipped"))
        ui.pause()
        return 0
    res = backend.run_interactive(cmd)
    if backend.is_demo:
        ui.pause()
    return res.return_code


def run_sata_workflow(
    backend: SystemBackend,
    ui: ConsoleUI,
    all_disks: list[DiskInfo],
) -> None:
    """List SATA SSDs with ATA security state, prompt multi-select + method, confirm every command, and monitor."""
    sata_disks = [
        d for d in all_disks if d.disk_type == DiskType.SATA_SSD and not d.is_boot_media
    ]
    if not sata_disks:
        ui.warn(ui.t("no_target_disks", dtype=ui.t("type_sata_ssd")))
        ui.pause()
        return

    sec_map: dict[str, AtaSecurityInfo] = {}
    extra_display: dict[str, str] = {}
    for d in sata_disks:
        sec = query_ata_security(backend, d)
        sec_map[d.path] = sec
        extra_display[d.path] = ui.format_ata_summary(sec)

    ui.render_selectable_disks_table(
        title=ui.t("select_disks_title", dtype=ui.t("type_sata_ssd")),
        disks=sata_disks,
        extra_header=ui.t("col_ata_sec"),
        extra_values=extra_display,
    )

    selected = ui.prompt_multi_select_disks(sata_disks)
    if not selected:
        return

    method = _choose_sata_method(ui)
    if method is None:
        return

    if method == "ata_enhanced":
        if not backend.which("hdparm"):
            ui.error("hdparm not found in PATH.")
            ui.pause()
            return
        _run_ata_secure_erase(backend, ui, selected, sec_map, enhanced=True)
    elif method == "ata_standard":
        if not backend.which("hdparm"):
            ui.error("hdparm not found in PATH.")
            ui.pause()
            return
        _run_ata_secure_erase(backend, ui, selected, sec_map, enhanced=False)
    elif method == "nwipe":
        _run_sata_nwipe(backend, ui, selected)
