"""NVMe SSD erasure workflow: NVMe Sanitize (async poll), NVMe Format (async), and Nwipe."""

from __future__ import annotations

import time
from typing import Optional

from ..discovery import query_nvme_capabilities, query_nvme_sanitize_status
from ..executor import AsyncProcessHandle, SystemBackend
from ..models import (
    AsyncJobRecord,
    DiskInfo,
    DiskType,
    JobState,
    NvmeCapabilities,
    NvmeFormatSes,
    NvmeSanitizeAction,
)
from ..ui import ConsoleUI


def _choose_nvme_method(ui: ConsoleUI) -> Optional[str]:
    ui.say(f"=== {ui.t('select_method_title')} ===")
    ui.say(f"  {ui.t('nvme_method_format')}")
    ui.say(f"  {ui.t('nvme_method_sanitize')}")
    ui.say(f"  {ui.t('nvme_method_nwipe')}")
    ui.say(f"  {ui.t('method_back')}")
    while True:
        choice = ui.ask(ui.t("prompt_choice")).strip().lower()
        if choice == "1":
            return "format"
        if choice == "2":
            return "sanitize"
        if choice == "3":
            return "nwipe"
        if choice in ("0", "q", "b"):
            return None
        ui.error(ui.t("invalid_choice"))


def _choose_sanitize_action(ui: ConsoleUI) -> Optional[NvmeSanitizeAction]:
    ui.say(f"\n=== {ui.t('nvme_sanitize_action_title')} ===")
    ui.say(f"  {ui.t('nvme_san_block')}")
    ui.say(f"  {ui.t('nvme_san_crypto')}")
    ui.say(f"  {ui.t('nvme_san_overwrite')}")
    ui.say(f"  {ui.t('method_back')}")
    while True:
        choice = ui.ask(ui.t("prompt_choice")).strip().lower()
        if choice == "1":
            return NvmeSanitizeAction.BLOCK_ERASE
        if choice == "2":
            return NvmeSanitizeAction.CRYPTO_ERASE
        if choice == "3":
            return NvmeSanitizeAction.OVERWRITE
        if choice in ("0", "q", "b"):
            return None
        ui.error(ui.t("invalid_choice"))


def _choose_format_ses(ui: ConsoleUI) -> Optional[NvmeFormatSes]:
    ui.say(f"\n=== {ui.t('nvme_format_ses_title')} ===")
    ui.say(f"  {ui.t('nvme_fmt_user')}")
    ui.say(f"  {ui.t('nvme_fmt_crypto')}")
    ui.say(f"  {ui.t('nvme_fmt_none')}")
    ui.say(f"  {ui.t('method_back')}")
    while True:
        choice = ui.ask(ui.t("prompt_choice")).strip().lower()
        if choice == "1":
            return NvmeFormatSes.USER_DATA_ERASE
        if choice == "2":
            return NvmeFormatSes.CRYPTO_ERASE
        if choice == "3":
            return NvmeFormatSes.NONE
        if choice in ("0", "q", "b"):
            return None
        ui.error(ui.t("invalid_choice"))


def _run_nvme_sanitize(
    backend: SystemBackend,
    ui: ConsoleUI,
    selected: list[DiskInfo],
    action: NvmeSanitizeAction,
) -> list[AsyncJobRecord]:
    action_names = {
        NvmeSanitizeAction.BLOCK_ERASE: "Sanitize (Block Erase)",
        NvmeSanitizeAction.CRYPTO_ERASE: "Sanitize (Crypto Erase)",
        NvmeSanitizeAction.OVERWRITE: "Sanitize (Overwrite)",
    }
    label = action_names[action]

    # Deduplicate by controller path since NVMe Sanitize acts on the controller
    seen_ctrls: set[str] = set()
    jobs: list[AsyncJobRecord] = []

    for disk in selected:
        ctrl = disk.nvme_controller_path
        if ctrl in seen_ctrls:
            continue
        seen_ctrls.add(ctrl)
        cmd = ["nvme", "sanitize", ctrl, "-a", str(int(action))]
        job = AsyncJobRecord(disk=disk, method_label=label, command=cmd)
        jobs.append(job)

        confirmed = ui.confirm_command(
            command=cmd,
            description=f"{label} -> {ctrl}",
            target_disk=disk,
        )
        if not confirmed:
            job.state = JobState.SKIPPED
            job.status_detail = ui.t("cmd_skipped")
            ui.warn(ui.t("cmd_skipped"))
            continue

        ui.info(ui.t("cmd_executing"))
        job.started_at = time.monotonic()
        res = backend.run_capture(cmd)
        if res.return_code != 0:
            job.state = JobState.FAILED
            job.finished_at = time.monotonic()
            job.return_code = res.return_code
            job.stderr_snippet = (res.stderr or res.stdout).strip()
            job.status_detail = f"rc={res.return_code}"
            ui.error(ui.t("cmd_failed", rc=res.return_code))
            if job.stderr_snippet:
                ui.say(f"  {job.stderr_snippet}")
        else:
            job.state = JobState.RUNNING
            job.progress_percent = 0.0
            job.status_detail = "Submitted, polling sanitize-log..."
            ui.success(ui.t("cmd_success"))

    # Async polling loop via `nvme sanitize-log` for all running sanitize jobs
    active_jobs = [j for j in jobs if j.state == JobState.RUNNING]
    while active_jobs:
        for job in list(active_jobs):
            status = query_nvme_sanitize_status(backend, job.disk)
            job.progress_percent = status.progress_percent
            job.status_detail = status.detail
            if status.state == "completed":
                job.state = JobState.COMPLETED
                job.progress_percent = 100.0
                job.finished_at = time.monotonic()
                job.return_code = 0
            elif status.state == "failed":
                job.state = JobState.FAILED
                job.finished_at = time.monotonic()
                job.return_code = 1

        active_jobs = [j for j in jobs if j.state == JobState.RUNNING]
        ui.render_job_monitor(jobs, done=(len(active_jobs) == 0))
        if active_jobs:
            backend.sleep(2.0)

    if not any(j.state in (JobState.COMPLETED, JobState.FAILED) for j in jobs):
        ui.render_job_monitor(jobs, done=True)
    ui.pause()
    return jobs


def _run_nvme_format(
    backend: SystemBackend,
    ui: ConsoleUI,
    selected: list[DiskInfo],
    ses: NvmeFormatSes,
) -> list[AsyncJobRecord]:
    ses_names = {
        NvmeFormatSes.USER_DATA_ERASE: "NVMe Format (User Data)",
        NvmeFormatSes.CRYPTO_ERASE: "NVMe Format (Crypto)",
        NvmeFormatSes.NONE: "NVMe Format (Standard)",
    }
    label = ses_names[ses]
    jobs: list[AsyncJobRecord] = []
    handles: list[tuple[AsyncJobRecord, AsyncProcessHandle]] = []

    for disk in selected:
        cmd = ["nvme", "format", disk.path, f"--ses={int(ses)}", "--force"]
        job = AsyncJobRecord(disk=disk, method_label=label, command=cmd)
        jobs.append(job)

        confirmed = ui.confirm_command(
            command=cmd,
            description=f"{label} -> {disk.path}",
            target_disk=disk,
        )
        if not confirmed:
            job.state = JobState.SKIPPED
            job.status_detail = ui.t("cmd_skipped")
            ui.warn(ui.t("cmd_skipped"))
            continue

        job.state = JobState.RUNNING
        job.started_at = time.monotonic()
        job.status_detail = "Formatting..."
        handle = backend.start_async(cmd)
        handles.append((job, handle))

    # Poll all running nvme format processes concurrently
    while any(j.state == JobState.RUNNING for j in jobs):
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
                    job.status_detail = "Format completed"
                else:
                    job.state = JobState.FAILED
                    job.stderr_snippet = (res.stderr or res.stdout).strip()
                    job.status_detail = f"rc={res.return_code}"

        still_running = any(j.state == JobState.RUNNING for j in jobs)
        ui.render_job_monitor(jobs, done=not still_running)
        if still_running:
            backend.sleep(1.0)

    if not handles:
        ui.render_job_monitor(jobs, done=True)
    ui.pause()
    return jobs


def _run_nvme_nwipe(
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
        description="Nwipe interactive wipe on selected NVMe SSD(s)",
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


def run_nvme_workflow(
    backend: SystemBackend,
    ui: ConsoleUI,
    all_disks: list[DiskInfo],
) -> None:
    """List NVMe SSDs, prompt multi-select + method, confirm every command, and monitor asynchronously."""
    nvme_disks = [
        d for d in all_disks if d.disk_type == DiskType.NVME_SSD and not d.is_boot_media
    ]
    if not nvme_disks:
        ui.warn(ui.t("no_target_disks", dtype=ui.t("type_nvme_ssd")))
        ui.pause()
        return

    caps_map: dict[str, NvmeCapabilities] = {}
    extra_display: dict[str, str] = {}
    for d in nvme_disks:
        caps = query_nvme_capabilities(backend, d)
        caps_map[d.path] = caps
        extra_display[d.path] = ui.format_nvme_caps_summary(caps)

    ui.render_selectable_disks_table(
        title=ui.t("select_disks_title", dtype=ui.t("type_nvme_ssd")),
        disks=nvme_disks,
        extra_header=ui.t("col_nvme_cap"),
        extra_values=extra_display,
    )

    selected = ui.prompt_multi_select_disks(nvme_disks)
    if not selected:
        return

    method = _choose_nvme_method(ui)
    if method is None:
        return

    if method == "sanitize":
        if not backend.which("nvme"):
            ui.error("nvme-cli ('nvme') not found in PATH.")
            ui.pause()
            return
        action = _choose_sanitize_action(ui)
        if action is None:
            return
        _run_nvme_sanitize(backend, ui, selected, action)
    elif method == "format":
        if not backend.which("nvme"):
            ui.error("nvme-cli ('nvme') not found in PATH.")
            ui.pause()
            return
        ses = _choose_format_ses(ui)
        if ses is None:
            return
        _run_nvme_format(backend, ui, selected, ses)
    elif method == "nwipe":
        _run_nvme_nwipe(backend, ui, selected)
