"""Command execution abstraction, real Linux backend, and realistic --demo mock backend."""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from typing import Callable, Optional

try:
    import termios
except ImportError:
    termios = None  # type: ignore[assignment]

from .models import (
    AtaSecurityInfo,
    DiskInfo,
    DiskType,
    NvmeCapabilities,
    NvmeSanitizeStatus,
)


@dataclass
class CommandResult:
    command: list[str]
    return_code: int
    stdout: str = ""
    stderr: str = ""


class AsyncProcessHandle:
    """Wrapper around a running subprocess or simulated async operation."""

    def __init__(
        self,
        command: list[str],
        proc: Optional[subprocess.Popen] = None,
        stdout_file: Optional[tempfile.TemporaryFile] = None,
        stderr_file: Optional[tempfile.TemporaryFile] = None,
        mock_duration: float = 0.0,
        mock_rc: int = 0,
        mock_stdout: str = "",
        mock_stderr: str = "",
        on_complete: Optional[Callable[[], None]] = None,
    ) -> None:
        self.command = command
        self._proc = proc
        self._stdout_file = stdout_file
        self._stderr_file = stderr_file
        self._mock_start = time.monotonic()
        self._mock_duration = mock_duration
        self._mock_rc = mock_rc
        self._mock_stdout = mock_stdout
        self._mock_stderr = mock_stderr
        self._on_complete = on_complete
        self._completed_callback_fired = False
        self._cached_result: Optional[CommandResult] = None

    def poll(self) -> Optional[int]:
        if self._cached_result is not None:
            return self._cached_result.return_code
        if self._proc is not None:
            return self._proc.poll()
        elapsed = time.monotonic() - self._mock_start
        if elapsed >= self._mock_duration:
            if self._on_complete and not self._completed_callback_fired:
                self._completed_callback_fired = True
                self._on_complete()
            return self._mock_rc
        return None

    def result(self) -> CommandResult:
        if self._cached_result is not None:
            return self._cached_result
        if self._proc is not None:
            rc = self._proc.wait()
            out = ""
            err = ""
            if self._stdout_file is not None:
                self._stdout_file.seek(0)
                out = self._stdout_file.read().decode("utf-8", errors="replace")
                self._stdout_file.close()
                self._stdout_file = None
            if self._stderr_file is not None:
                self._stderr_file.seek(0)
                err = self._stderr_file.read().decode("utf-8", errors="replace")
                self._stderr_file.close()
                self._stderr_file = None
            self._cached_result = CommandResult(
                command=self.command,
                return_code=rc,
                stdout=out,
                stderr=err,
            )
            return self._cached_result
        # Mock mode
        if self._on_complete and not self._completed_callback_fired:
            self._completed_callback_fired = True
            self._on_complete()
        self._cached_result = CommandResult(
            command=self.command,
            return_code=self._mock_rc,
            stdout=self._mock_stdout,
            stderr=self._mock_stderr,
        )
        return self._cached_result


class SystemBackend:
    """Real Linux system backend executing commands via subprocess."""

    is_demo: bool = False

    def is_root(self) -> bool:
        if hasattr(os, "geteuid"):
            return os.geteuid() == 0
        return False

    def detect_boot_mode(self) -> str:
        return "UEFI" if os.path.isdir("/sys/firmware/efi") else "Legacy BIOS"

    def which(self, binary: str) -> Optional[str]:
        return shutil.which(binary)

    def run_capture(
        self, command: list[str], timeout: Optional[float] = 30.0
    ) -> CommandResult:
        try:
            proc = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            return CommandResult(
                command=command,
                return_code=proc.returncode,
                stdout=proc.stdout or "",
                stderr=proc.stderr or "",
            )
        except FileNotFoundError as exc:
            return CommandResult(command=command, return_code=127, stderr=str(exc))
        except subprocess.TimeoutExpired as exc:
            return CommandResult(
                command=command,
                return_code=124,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr=f"Command timed out after {timeout}s",
            )
        except OSError as exc:
            return CommandResult(command=command, return_code=1, stderr=str(exc))

    @staticmethod
    def _build_interactive_env(command: list[str]) -> Optional[dict[str, str]]:
        """Adjust TERM for 8-bit libncurses6 TUIs (like nwipe) running under fbterm."""
        if not command:
            return None
        prog = os.path.basename(command[0])
        if prog == "nwipe" and os.environ.get("FBTERM"):
            env = os.environ.copy()
            env["NCURSES_NO_UTF8_ACS"] = "1"
            if (
                os.path.isfile("/etc/terminfo/f/fbterm-noacs")
                or os.path.isfile("/usr/share/terminfo/f/fbterm-noacs")
            ):
                env["TERM"] = "fbterm-noacs"
            else:
                env["TERM"] = "ansi"
            return env
        return None

    def run_interactive(self, command: list[str]) -> CommandResult:
        """Run a foreground interactive command inheriting stdin/stdout/stderr (e.g. nwipe, bash).

        Safely ignores SIGINT in the parent while waiting for the child to exit cleanly
        (so Ctrl+C inside nwipe does not abort waiting early), and restores TTY termios
        state afterwards so the parent interactive menu never freezes.
        """
        saved_termios = None
        stdin_fd: Optional[int] = None
        if termios is not None:
            try:
                if sys.stdin.isatty():
                    stdin_fd = sys.stdin.fileno()
                    saved_termios = termios.tcgetattr(stdin_fd)
            except (OSError, ValueError):
                saved_termios = None
                stdin_fd = None

        run_env = self._build_interactive_env(command)
        prev_sigint = None
        try:
            proc = subprocess.Popen(command, env=run_env)
            try:
                prev_sigint = signal.signal(signal.SIGINT, signal.SIG_IGN)
            except (ValueError, OSError):
                prev_sigint = None

            rc = proc.wait()
            return CommandResult(command=command, return_code=rc)
        except FileNotFoundError as exc:
            return CommandResult(command=command, return_code=127, stderr=str(exc))
        except OSError as exc:
            return CommandResult(command=command, return_code=1, stderr=str(exc))
        finally:
            if prev_sigint is not None:
                try:
                    signal.signal(signal.SIGINT, prev_sigint)
                except (ValueError, OSError):
                    pass
            if termios is not None and saved_termios is not None and stdin_fd is not None:
                try:
                    termios.tcsetattr(stdin_fd, termios.TCSADRAIN, saved_termios)
                    termios.tcflush(stdin_fd, termios.TCIFLUSH)
                except OSError:
                    pass
            # Ensure alternate screen is exited and cursor/attributes are restored
            try:
                if sys.stdout.isatty():
                    sys.stdout.write("\033[?1049l\033[?25h\033[0m")
                    sys.stdout.flush()
            except OSError:
                pass

    def start_async(self, command: list[str]) -> AsyncProcessHandle:
        """Start a background command capturing output to temp files (no pipe deadlock)."""
        stdout_f = tempfile.TemporaryFile()
        stderr_f = tempfile.TemporaryFile()
        try:
            proc = subprocess.Popen(
                command,
                stdout=stdout_f,
                stderr=stderr_f,
            )
            return AsyncProcessHandle(
                command=command,
                proc=proc,
                stdout_file=stdout_f,
                stderr_file=stderr_f,
            )
        except OSError as exc:
            stdout_f.close()
            stderr_f.close()
            return AsyncProcessHandle(
                command=command,
                mock_duration=0.0,
                mock_rc=127,
                mock_stderr=str(exc),
            )

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class MockBackend(SystemBackend):
    """Simulated hardware backend for safe --demo testing on any OS."""

    is_demo: bool = True

    def __init__(self, fast_mode: bool = False) -> None:
        self.fast_mode = fast_mode
        self.executed_commands: list[list[str]] = []
        self._disks: list[DiskInfo] = [
            DiskInfo(
                name="nvme0n1",
                path="/dev/nvme0n1",
                disk_type=DiskType.NVME_SSD,
                size_bytes=1_000_204_886_016,
                model="Samsung SSD 980 PRO 1TB",
                serial="S5GXNX0R801234A",
                vendor="Samsung",
                transport="nvme",
                rotational=False,
            ),
            DiskInfo(
                name="nvme1n1",
                path="/dev/nvme1n1",
                disk_type=DiskType.NVME_SSD,
                size_bytes=2_000_398_934_016,
                model="WD_BLACK SN850X 2000GB",
                serial="22410A801999",
                vendor="Western Digital",
                transport="nvme",
                rotational=False,
            ),
            DiskInfo(
                name="sda",
                path="/dev/sda",
                disk_type=DiskType.SATA_SSD,
                size_bytes=500_107_862_016,
                model="CT500MX500SSD1",
                serial="2134E5C8A123",
                vendor="Crucial",
                transport="sata",
                rotational=False,
            ),
            DiskInfo(
                name="sdb",
                path="/dev/sdb",
                disk_type=DiskType.SATA_SSD,
                size_bytes=1_000_204_886_016,
                model="Samsung SSD 870 EVO 1TB",
                serial="S626NJ0T104567B",
                vendor="Samsung",
                transport="sata",
                rotational=False,
            ),
            DiskInfo(
                name="sdc",
                path="/dev/sdc",
                disk_type=DiskType.HDD,
                size_bytes=4_000_787_030_016,
                model="ST4000NM000A-2HZ100",
                serial="WJG1ABCD",
                vendor="Seagate",
                transport="sata",
                rotational=True,
            ),
            DiskInfo(
                name="sdd",
                path="/dev/sdd",
                disk_type=DiskType.HDD,
                size_bytes=2_000_398_934_016,
                model="WDC WD20EZBX-00AYRA0",
                serial="WD-WX72D81K4321",
                vendor="WDC",
                transport="sata",
                rotational=True,
            ),
            DiskInfo(
                name="sde",
                path="/dev/sde",
                disk_type=DiskType.USB,
                size_bytes=15_376_318_464,
                model="SanDisk Ultra Fit",
                serial="4C530001230415112233",
                vendor="SanDisk",
                transport="usb",
                rotational=False,
                removable=True,
                is_boot_media=True,
            ),
        ]
        self._ata_state: dict[str, AtaSecurityInfo] = {
            "/dev/sda": AtaSecurityInfo(
                supported=True,
                enabled=False,
                locked=False,
                frozen=True,
                expired=False,
                enhanced_erase_supported=True,
                erase_time_minutes=2,
                enhanced_erase_time_minutes=2,
            ),
            "/dev/sdb": AtaSecurityInfo(
                supported=True,
                enabled=False,
                locked=False,
                frozen=False,
                expired=False,
                enhanced_erase_supported=True,
                erase_time_minutes=4,
                enhanced_erase_time_minutes=2,
            ),
        }
        self._nvme_caps: dict[str, NvmeCapabilities] = {
            "/dev/nvme0": NvmeCapabilities(
                format_supported=True,
                crypto_format_supported=True,
                sanitize_block_erase=True,
                sanitize_crypto_erase=True,
                sanitize_overwrite=False,
            ),
            "/dev/nvme1": NvmeCapabilities(
                format_supported=True,
                crypto_format_supported=True,
                sanitize_block_erase=True,
                sanitize_crypto_erase=True,
                sanitize_overwrite=True,
            ),
        }
        self._nvme_sanitize_jobs: dict[str, tuple[float, float]] = {}

    def is_root(self) -> bool:
        return True

    def detect_boot_mode(self) -> str:
        return "UEFI (Simulated)"

    def which(self, binary: str) -> Optional[str]:
        return f"/usr/sbin/{binary}"

    def get_mock_disks(self) -> list[DiskInfo]:
        return list(self._disks)

    def get_mock_ata_security(self, path: str) -> AtaSecurityInfo:
        state = self._ata_state.get(path)
        if state is None:
            return AtaSecurityInfo(supported=False)
        return AtaSecurityInfo(
            supported=state.supported,
            enabled=state.enabled,
            locked=state.locked,
            frozen=state.frozen,
            expired=state.expired,
            enhanced_erase_supported=state.enhanced_erase_supported,
            erase_time_minutes=state.erase_time_minutes,
            enhanced_erase_time_minutes=state.enhanced_erase_time_minutes,
        )

    def get_mock_nvme_caps(self, ctrl_path: str) -> NvmeCapabilities:
        return self._nvme_caps.get(
            ctrl_path,
            NvmeCapabilities(
                format_supported=True,
                crypto_format_supported=True,
                sanitize_block_erase=True,
                sanitize_crypto_erase=True,
                sanitize_overwrite=False,
            ),
        )

    def get_mock_nvme_sanitize_status(self, ctrl_path: str) -> NvmeSanitizeStatus:
        job = self._nvme_sanitize_jobs.get(ctrl_path)
        if not job:
            return NvmeSanitizeStatus(state="never", progress_percent=0.0)
        start, duration = job
        elapsed = time.monotonic() - start
        if elapsed >= duration:
            return NvmeSanitizeStatus(
                state="completed",
                progress_percent=100.0,
                raw_sprog=65535,
                raw_sstat=0x0101,
                detail="Global Data Erased (simulated)",
            )
        pct = min(99.9, max(0.0, (elapsed / duration) * 100.0))
        return NvmeSanitizeStatus(
            state="in_progress",
            progress_percent=pct,
            raw_sprog=int((pct / 100.0) * 65535),
            raw_sstat=0x0002,
            detail="Sanitize operation in progress (simulated)",
        )

    def run_capture(
        self, command: list[str], timeout: Optional[float] = 30.0
    ) -> CommandResult:
        self.executed_commands.append(list(command))
        if not command:
            return CommandResult(command=command, return_code=1)
        prog = command[0]
        if prog == "rtcwake":
            # Unfreeze all simulated SATA SSDs
            for state in self._ata_state.values():
                state.frozen = False
            return CommandResult(
                command=command,
                return_code=0,
                stdout="rtcwake: wakeup from \"mem\" using /dev/rtc0 (simulated)\n",
            )
        if prog == "hdparm":
            target = command[-1]
            state = self._ata_state.get(target)
            if "--security-set-pass" in command:
                if state and state.frozen:
                    return CommandResult(
                        command=command,
                        return_code=1,
                        stderr="SECURITY_SET_PASS: Drive is frozen",
                    )
                if state:
                    state.enabled = True
                return CommandResult(
                    command=command,
                    return_code=0,
                    stdout=f"Issuing SECURITY_SET_PASS command to {target} (simulated)\n",
                )
            if "--security-disable" in command:
                if state:
                    state.enabled = False
                return CommandResult(
                    command=command,
                    return_code=0,
                    stdout=f"Issuing SECURITY_DISABLE command to {target} (simulated)\n",
                )
        if prog == "nvme" and len(command) >= 3 and command[1] == "sanitize":
            ctrl = command[2]
            duration = 0.05 if self.fast_mode else 6.0
            self._nvme_sanitize_jobs[ctrl] = (time.monotonic(), duration)
            return CommandResult(
                command=command,
                return_code=0,
                stdout=f"NVMe sanitize command submitted to {ctrl} (simulated)\n",
            )
        return CommandResult(command=command, return_code=0, stdout="OK (simulated)\n")

    def run_interactive(self, command: list[str]) -> CommandResult:
        self.executed_commands.append(list(command))
        print(f"\n[DEMO] Would launch interactive command: {format_command(command)}")
        return CommandResult(command=command, return_code=0)

    def start_async(self, command: list[str]) -> AsyncProcessHandle:
        self.executed_commands.append(list(command))
        duration = 0.05 if self.fast_mode else 5.0
        on_done: Optional[Callable[[], None]] = None
        if command and command[0] == "hdparm":
            target = command[-1]
            state = self._ata_state.get(target)
            if state:
                def _clear_pass(s: AtaSecurityInfo = state) -> None:
                    s.enabled = False
                    s.locked = False

                on_done = _clear_pass
        return AsyncProcessHandle(
            command=command,
            mock_duration=duration,
            mock_rc=0,
            mock_stdout=f"Completed: {format_command(command)} (simulated)\n",
            on_complete=on_done,
        )

    def sleep(self, seconds: float) -> None:
        if self.fast_mode:
            time.sleep(min(seconds, 0.02))
        else:
            time.sleep(seconds)


def format_command(command: list[str]) -> str:
    """Render a command list cleanly for user confirmation display."""
    return shlex.join(command)
