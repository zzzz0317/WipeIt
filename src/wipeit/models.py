"""Data models for WipeIt disk discovery, capabilities, and async wipe jobs."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class DiskType(str, Enum):
    NVME_SSD = "nvme_ssd"
    SATA_SSD = "sata_ssd"
    HDD = "hdd"
    USB = "usb"
    OTHER = "other"


class NvmeSanitizeAction(int, Enum):
    BLOCK_ERASE = 2
    OVERWRITE = 3
    CRYPTO_ERASE = 4


class NvmeFormatSes(int, Enum):
    NONE = 0
    USER_DATA_ERASE = 1
    CRYPTO_ERASE = 2


class JobState(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class DiskInfo:
    name: str
    path: str
    disk_type: DiskType
    size_bytes: int
    model: str
    serial: str
    vendor: str = ""
    transport: str = ""
    rotational: Optional[bool] = None
    removable: bool = False
    is_boot_media: bool = False

    @property
    def nvme_controller_path(self) -> str:
        """Return NVMe controller char device path (e.g. /dev/nvme0n1 -> /dev/nvme0)."""
        if self.disk_type != DiskType.NVME_SSD:
            return self.path
        # Match /dev/nvme<ctrl>n<ns>
        base = self.path
        if base.startswith("/dev/nvme"):
            rest = base[len("/dev/nvme") :]
            ctrl_digits = ""
            for ch in rest:
                if ch.isdigit():
                    ctrl_digits += ch
                else:
                    break
            if ctrl_digits:
                return f"/dev/nvme{ctrl_digits}"
        return self.path

    @property
    def display_model(self) -> str:
        parts = []
        v = self.vendor.strip()
        m = self.model.strip()
        if v and v.lower() not in m.lower():
            parts.append(v)
        if m:
            parts.append(m)
        return " ".join(parts) if parts else "Unknown"

    @property
    def display_serial(self) -> str:
        s = self.serial.strip()
        return s if s else "N/A"


@dataclass
class AtaSecurityInfo:
    supported: bool = False
    enabled: bool = False
    locked: bool = False
    frozen: bool = False
    expired: bool = False
    enhanced_erase_supported: bool = False
    erase_time_minutes: Optional[int] = None
    enhanced_erase_time_minutes: Optional[int] = None
    raw_output: str = ""


@dataclass
class NvmeCapabilities:
    format_supported: bool = True
    crypto_format_supported: bool = False
    sanitize_block_erase: bool = False
    sanitize_crypto_erase: bool = False
    sanitize_overwrite: bool = False
    raw_output: str = ""

    @property
    def sanitize_supported(self) -> bool:
        return (
            self.sanitize_block_erase
            or self.sanitize_crypto_erase
            or self.sanitize_overwrite
        )


@dataclass
class NvmeSanitizeStatus:
    state: str  # "never", "completed", "in_progress", "failed", "unknown"
    progress_percent: float = 0.0
    raw_sprog: int = 0
    raw_sstat: int = 0
    detail: str = ""


@dataclass
class AsyncJobRecord:
    disk: DiskInfo
    method_label: str
    command: list[str]
    state: JobState = JobState.PENDING
    started_at: float = 0.0
    finished_at: float = 0.0
    progress_percent: Optional[float] = None
    estimated_minutes: Optional[int] = None
    status_detail: str = ""
    return_code: Optional[int] = None
    stderr_snippet: str = ""
    extra: dict = field(default_factory=dict)
