"""Linux storage device discovery, classification, boot-media detection, and tool parsers."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Optional

from .executor import MockBackend, SystemBackend
from .models import (
    AtaSecurityInfo,
    DiskInfo,
    DiskType,
    NvmeCapabilities,
    NvmeSanitizeStatus,
)

VIRTUAL_DISK_PREFIXES = ("loop", "ram", "zram", "sr", "fd", "dm-", "md", "nbd")
LIVE_MOUNT_CANDIDATES = (
    "/run/live/medium",
    "/lib/live/mount/medium",
    "/cdrom",
)


def strip_partition_suffix(dev_path: str) -> str:
    """Convert partition path to parent disk path (e.g. /dev/sdb1 -> /dev/sdb, /dev/nvme0n1p2 -> /dev/nvme0n1)."""
    clean = dev_path.strip()
    if not clean:
        return ""
    # NVMe / MMC / loop style: /dev/nvme0n1p1 -> /dev/nvme0n1
    m = re.match(r"^(/dev/(?:nvme\d+n\d+|mmcblk\d+))p\d+$", clean)
    if m:
        return m.group(1)
    # Standard sd/hd/vd/xvd style: /dev/sda1 -> /dev/sda
    m = re.match(r"^(/dev/(?:sd|hd|vd|xvd)[a-z]+)\d+$", clean)
    if m:
        return m.group(1)
    return clean


def detect_boot_media_disk(backend: SystemBackend) -> Optional[str]:
    """Identify the physical disk holding the LiveUSB / LiveCD medium so it can be protected."""
    if isinstance(backend, MockBackend):
        for d in backend.get_mock_disks():
            if d.is_boot_media:
                return d.path
        return None

    for mountpoint in LIVE_MOUNT_CANDIDATES:
        if not os.path.ismount(mountpoint):
            continue
        res = backend.run_capture(["findmnt", "-n", "-o", "SOURCE", mountpoint])
        if res.return_code == 0 and res.stdout.strip():
            src = res.stdout.strip().splitlines()[0].split("[")[0]
            if src.startswith("/dev/"):
                pk = backend.run_capture(["lsblk", "-no", "PKNAME", src])
                if pk.return_code == 0 and pk.stdout.strip():
                    parent = pk.stdout.strip().splitlines()[0]
                    if parent:
                        return f"/dev/{parent}"
                return strip_partition_suffix(src)
    return None


def classify_disk(
    name: str,
    transport: str,
    rotational: Optional[bool],
    removable: bool,
) -> DiskType:
    """Classify a block device into NVME_SSD, SATA_SSD, HDD, USB, or OTHER."""
    tran = (transport or "").strip().lower()
    lower_name = (name or "").strip().lower()

    if tran == "nvme" or lower_name.startswith("nvme"):
        return DiskType.NVME_SSD
    if tran == "usb":
        return DiskType.USB
    if rotational is True:
        return DiskType.HDD
    if rotational is False:
        if tran in ("sata", "ata", "sas", "scsi", ""):
            if removable:
                return DiskType.USB
            return DiskType.SATA_SSD
        if removable:
            return DiskType.USB
        return DiskType.OTHER
    if removable:
        return DiskType.USB
    return DiskType.OTHER


def _coerce_bool(val: Any) -> Optional[bool]:
    if isinstance(val, bool):
        return val
    if isinstance(val, int):
        return bool(val)
    if isinstance(val, str):
        v = val.strip().lower()
        if v in ("1", "true", "yes"):
            return True
        if v in ("0", "false", "no"):
            return False
    return None


def _coerce_int(val: Any) -> int:
    if isinstance(val, int):
        return val
    if isinstance(val, str):
        s = val.strip()
        if s.isdigit():
            return int(s)
    return 0


def _read_sysfs_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def parse_lsblk_json(
    raw_json: str,
    boot_disk_path: Optional[str] = None,
) -> list[DiskInfo]:
    """Parse `lsblk -J -b -d -o NAME,PATH,TYPE,TRAN,ROTA,SIZE,VENDOR,MODEL,SERIAL,RM` output."""
    try:
        payload = json.loads(raw_json)
    except json.JSONDecodeError:
        return []

    devices = payload.get("blockdevices", [])
    if not isinstance(devices, list):
        return []

    result: list[DiskInfo] = []
    boot_norm = strip_partition_suffix(boot_disk_path) if boot_disk_path else None

    for item in devices:
        if not isinstance(item, dict):
            continue
        dev_type = str(item.get("type") or "").strip().lower()
        name = str(item.get("name") or "").strip()
        if dev_type != "disk" or not name:
            continue
        if any(name.startswith(prefix) for prefix in VIRTUAL_DISK_PREFIXES):
            continue

        path = str(item.get("path") or f"/dev/{name}").strip()
        tran = str(item.get("tran") or "").strip().lower()
        rota = _coerce_bool(item.get("rota"))
        rm = bool(_coerce_bool(item.get("rm")))
        size = _coerce_int(item.get("size"))
        vendor = str(item.get("vendor") or "").strip()
        model = str(item.get("model") or "").strip()
        serial = str(item.get("serial") or "").strip()

        disk_type = classify_disk(name=name, transport=tran, rotational=rota, removable=rm)
        is_boot = bool(boot_norm and path == boot_norm)

        result.append(
            DiskInfo(
                name=name,
                path=path,
                disk_type=disk_type,
                size_bytes=size,
                model=model,
                serial=serial,
                vendor=vendor,
                transport=tran,
                rotational=rota,
                removable=rm,
                is_boot_media=is_boot,
            )
        )
    return result


def _enrich_disk_metadata(disk: DiskInfo, backend: SystemBackend) -> None:
    """Fill in missing serial/model/rotational metadata from sysfs or udevadm on real Linux."""
    if isinstance(backend, MockBackend):
        return
    sys_dev = f"/sys/block/{disk.name}/device"
    if not disk.model:
        disk.model = _read_sysfs_text(f"{sys_dev}/model")
    if not disk.vendor:
        disk.vendor = _read_sysfs_text(f"{sys_dev}/vendor")
    if not disk.serial:
        disk.serial = _read_sysfs_text(f"{sys_dev}/serial")
    if not disk.serial and backend.which("udevadm"):
        res = backend.run_capture(
            ["udevadm", "info", "--query=property", f"--name={disk.path}"]
        )
        if res.return_code == 0:
            for line in res.stdout.splitlines():
                if line.startswith("ID_SERIAL_SHORT="):
                    disk.serial = line.split("=", 1)[1].strip()
                    break
                if line.startswith("ID_SERIAL=") and not disk.serial:
                    disk.serial = line.split("=", 1)[1].strip()


def discover_disks(backend: SystemBackend) -> list[DiskInfo]:
    """Discover all physical storage devices on the system."""
    if isinstance(backend, MockBackend):
        return backend.get_mock_disks()

    boot_disk = detect_boot_media_disk(backend)
    res = backend.run_capture(
        [
            "lsblk",
            "-J",
            "-b",
            "-d",
            "-o",
            "NAME,PATH,TYPE,TRAN,ROTA,SIZE,VENDOR,MODEL,SERIAL,RM",
        ]
    )
    if res.return_code != 0 or not res.stdout.strip():
        return []

    disks = parse_lsblk_json(res.stdout, boot_disk_path=boot_disk)
    for disk in disks:
        _enrich_disk_metadata(disk, backend)

    # Sort nicely: NVMe -> SATA SSD -> HDD -> USB -> OTHER, then by path
    order = {
        DiskType.NVME_SSD: 0,
        DiskType.SATA_SSD: 1,
        DiskType.HDD: 2,
        DiskType.USB: 3,
        DiskType.OTHER: 4,
    }
    disks.sort(key=lambda d: (order.get(d.disk_type, 9), d.path))
    return disks


def parse_hdparm_security(output: str) -> AtaSecurityInfo:
    """Parse the Security section from `hdparm -I /dev/sdX` output."""
    info = AtaSecurityInfo(raw_output=output)
    in_security = False
    for raw_line in output.splitlines():
        stripped = raw_line.strip()
        lower = stripped.lower()

        if lower.startswith("security:"):
            in_security = True
            continue
        if in_security:
            # Security section ends on a non-indented header line
            if raw_line and not raw_line[0].isspace():
                break
            if lower == "supported":
                info.supported = True
            elif lower == "not\tenabled" or lower == "not enabled":
                info.enabled = False
            elif lower == "enabled":
                info.enabled = True
            elif lower == "not\tlocked" or lower == "not locked":
                info.locked = False
            elif lower == "locked":
                info.locked = True
            elif lower == "not\tfrozen" or lower == "not frozen":
                info.frozen = False
            elif lower == "frozen":
                info.frozen = True
            elif "not" in lower and "expired" in lower:
                info.expired = False
            elif "expired" in lower:
                info.expired = True
            elif "enhanced erase" in lower:
                if "not" not in lower:
                    info.enhanced_erase_supported = True

            # Parse estimated times, e.g.:
            # 2min for SECURITY ERASE UNIT. 2min for ENHANCED SECURITY ERASE UNIT.
            m_std = re.search(r"(\d+)\s*min\s+for\s+security\s+erase\s+unit", lower)
            if m_std:
                info.erase_time_minutes = int(m_std.group(1))
            m_enh = re.search(
                r"(\d+)\s*min\s+for\s+enhanced\s+security\s+erase\s+unit", lower
            )
            if m_enh:
                info.enhanced_erase_time_minutes = int(m_enh.group(1))
    return info


def query_ata_security(backend: SystemBackend, disk: DiskInfo) -> AtaSecurityInfo:
    """Query ATA security status for a SATA drive using `hdparm -I`."""
    if isinstance(backend, MockBackend):
        return backend.get_mock_ata_security(disk.path)
    if not backend.which("hdparm"):
        return AtaSecurityInfo(supported=False)
    res = backend.run_capture(["hdparm", "-I", disk.path])
    if res.return_code != 0:
        return AtaSecurityInfo(supported=False, raw_output=res.stderr or res.stdout)
    return parse_hdparm_security(res.stdout)


def parse_nvme_id_ctrl(output: str) -> NvmeCapabilities:
    """Parse `nvme id-ctrl /dev/nvmeX -o json` (or text fallback) for format/sanitize capabilities."""
    caps = NvmeCapabilities(raw_output=output)
    stripped = output.strip()
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
            sanicap = int(data.get("sanicap", 0) or 0)
            fna = int(data.get("fna", 0) or 0)
            caps.sanitize_crypto_erase = bool(sanicap & 0x1)
            caps.sanitize_block_erase = bool(sanicap & 0x2)
            caps.sanitize_overwrite = bool(sanicap & 0x4)
            caps.crypto_format_supported = bool(fna & 0x4)
            return caps
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    # Text fallback: search for sanicap / fna hex or decimal lines
    m_san = re.search(r"sanicap\s*:\s*(0x[0-9a-fA-F]+|\d+)", output)
    if m_san:
        sanicap = int(m_san.group(1), 0)
        caps.sanitize_crypto_erase = bool(sanicap & 0x1)
        caps.sanitize_block_erase = bool(sanicap & 0x2)
        caps.sanitize_overwrite = bool(sanicap & 0x4)
    m_fna = re.search(r"\bfna\s*:\s*(0x[0-9a-fA-F]+|\d+)", output)
    if m_fna:
        fna = int(m_fna.group(1), 0)
        caps.crypto_format_supported = bool(fna & 0x4)
    return caps


def query_nvme_capabilities(backend: SystemBackend, disk: DiskInfo) -> NvmeCapabilities:
    """Query NVMe controller capabilities via `nvme id-ctrl`."""
    ctrl = disk.nvme_controller_path
    if isinstance(backend, MockBackend):
        return backend.get_mock_nvme_caps(ctrl)
    if not backend.which("nvme"):
        return NvmeCapabilities()
    res = backend.run_capture(["nvme", "id-ctrl", ctrl, "-o", "json"])
    if res.return_code != 0:
        res = backend.run_capture(["nvme", "id-ctrl", ctrl])
    if res.return_code != 0:
        return NvmeCapabilities(raw_output=res.stderr)
    return parse_nvme_id_ctrl(res.stdout)


def _parse_int_flexible(val: Any, default: int = 0) -> int:
    """Parse an int from int, decimal string, hex string ('0x...'), or '(N) ...' prefix."""
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, int):
        return val
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return default
        m_paren = re.match(r"^\(\s*(0x[0-9a-fA-F]+|\d+)\s*\)", s)
        if m_paren:
            return int(m_paren.group(1), 0)
        m_num = re.match(r"^(0x[0-9a-fA-F]+|\d+)", s)
        if m_num:
            return int(m_num.group(1), 0)
    return default


def _decode_sstat(sstat_val: Any) -> tuple[str, int, str]:
    """Decode NVMe sanitize status code (lower 3 bits of SSTAT) from int, string, or nvme-cli 2.x/3.x dict."""
    code = -1
    gde = False
    raw = 0
    extra_text = ""

    if isinstance(sstat_val, dict):
        status_field = sstat_val.get("status")
        gde = bool(sstat_val.get("global_erased", sstat_val.get("gde", 0)))
        if isinstance(status_field, int):
            code = status_field & 0x7
        elif isinstance(status_field, str):
            extra_text = status_field.strip()
            parsed = _parse_int_flexible(extra_text, default=-1)
            if parsed >= 0:
                code = parsed & 0x7
            else:
                low = extra_text.lower()
                if "in progress" in low:
                    code = 2
                elif "fail" in low:
                    code = 3
                elif "never" in low:
                    code = 0
                elif "completed" in low or "succeeded" in low:
                    code = 1
        raw = (code if code >= 0 else 0) | (0x100 if gde else 0)
    else:
        raw = _parse_int_flexible(sstat_val, default=0)
        code = raw & 0x7
        gde = bool(raw & 0x100)

    if code == 0:
        return "never", raw, extra_text or "Never sanitized"
    if code == 1:
        detail = extra_text or ("Completed (Global Data Erased)" if gde else "Completed")
        if gde and "global" not in detail.lower():
            detail = f"{detail} (Global Data Erased)"
        return "completed", raw, detail
    if code == 2:
        return "in_progress", raw, extra_text or "Sanitize in progress"
    if code == 3:
        return "failed", raw, extra_text or "Most recent sanitize failed"
    if code == 4:
        return "completed", raw, extra_text or "Completed (Unexpected Deallocate)"
    return "unknown", raw, extra_text or f"Unknown sstat=0x{raw:x}"


def parse_nvme_sanitize_log(output: str) -> NvmeSanitizeStatus:
    """Parse `nvme sanitize-log /dev/nvmeX -o json` (supporting nvme-cli 1.x/2.x/3.x and text fallback)."""
    stripped = output.strip()
    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
            # nvme-cli 2.x nests the log object under the controller key (e.g. {"nvme0": {"sprog": ..., "sstat": ...}})
            if "sstat" not in data and "sprog" not in data:
                for val in data.values():
                    if isinstance(val, dict) and ("sstat" in val or "sprog" in val):
                        data = val
                        break
            sprog = _parse_int_flexible(data.get("sprog", 0), default=0)
            state, raw_sstat, detail = _decode_sstat(data.get("sstat", 0))
            if state == "completed":
                pct = 100.0
            else:
                pct = min(100.0, max(0.0, (sprog / 65535.0) * 100.0))
            return NvmeSanitizeStatus(
                state=state,
                progress_percent=pct,
                raw_sprog=sprog,
                raw_sstat=raw_sstat,
                detail=detail,
            )
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    # Text fallback (supports both decimal and 0x hex SPROG/SSTAT)
    m_prog = re.search(
        r"Sanitize Progress\s*\(SPROG\)\s*:\s*(0x[0-9a-fA-F]+|\d+)", output, re.I
    )
    m_stat = re.search(
        r"Sanitize Status\s*\(SSTAT\)\s*:\s*(0x[0-9a-fA-F]+|\d+)", output, re.I
    )
    if m_prog or m_stat:
        sprog = int(m_prog.group(1), 0) if m_prog else 0
        raw_sstat_int = int(m_stat.group(1), 0) if m_stat else 0
        state, raw_sstat, detail = _decode_sstat(raw_sstat_int)
        pct = 100.0 if state == "completed" else min(100.0, max(0.0, (sprog / 65535.0) * 100.0))
        return NvmeSanitizeStatus(
            state=state,
            progress_percent=pct,
            raw_sprog=sprog,
            raw_sstat=raw_sstat,
            detail=detail,
        )

    return NvmeSanitizeStatus(state="unknown", progress_percent=0.0, detail=stripped[:120])


def query_nvme_sanitize_status(
    backend: SystemBackend, disk: DiskInfo
) -> NvmeSanitizeStatus:
    """Poll `nvme sanitize-log` for a given NVMe controller."""
    ctrl = disk.nvme_controller_path
    if isinstance(backend, MockBackend):
        return backend.get_mock_nvme_sanitize_status(ctrl)
    res = backend.run_capture(["nvme", "sanitize-log", ctrl, "-o", "json"])
    if res.return_code != 0:
        res = backend.run_capture(["nvme", "sanitize-log", ctrl])
    if res.return_code != 0:
        return NvmeSanitizeStatus(
            state="unknown", detail=res.stderr.strip() or f"rc={res.return_code}"
        )
    return parse_nvme_sanitize_log(res.stdout)


def format_size(size_bytes: int) -> str:
    """Format byte size into human-readable decimal/binary units (e.g. 1.00 TB, 500.1 GB)."""
    if size_bytes <= 0:
        return "0 B"
    # Storage manufacturers report capacity in base-10 (GB/TB)
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    value = float(size_bytes)
    idx = 0
    while value >= 1000.0 and idx < len(units) - 1:
        value /= 1000.0
        idx += 1
    if idx == 0:
        return f"{int(value)} B"
    if value >= 100:
        return f"{value:.1f} {units[idx]}"
    return f"{value:.2f} {units[idx]}"
