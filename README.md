<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/wipeit-banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/logo/wipeit-banner-light.svg">
    <img alt="WipeIt — Secure Disk Erasure System" src="assets/logo/wipeit-banner-light.svg" width="760">
  </picture>
</p>

<p align="center">
  <strong>English</strong> | <a href="README.zh.md">简体中文</a>
</p>

A dedicated **Debian 13 (Trixie)** LiveUSB / LiveCD Linux system for secure disk erasure, supporting **UEFI (with Secure Boot) + Legacy BIOS** hybrid boot and defaulting to **Copy-to-RAM (`toram`)** mode.

## Features

- Automatically discovers all storage devices (type, device path, capacity, model, serial number) and protects the active Live boot medium.
- **NVMe SSD**: `NVMe Sanitize` (asynchronous background polling with progress), `NVMe Format`, and `Nwipe`, with multi-disk selection.
- **SATA SSD**: `ATA Secure Erase` / `Enhanced Secure Erase` (automatic `FROZEN` detection with unfreeze guidance and async status monitoring) and `Nwipe`, with multi-disk selection.
- **HDD**: Launches `Nwipe` directly (automatically excluding the Live boot medium).
- **Per-command confirmation** for every command executed against SSDs, plus a startup language menu (English default / Chinese) and irreversible data-loss disclaimer.

## Build the ISO

### Docker (Recommended)

```bash
chmod +x build-iso.sh
./build-iso.sh --docker
```

Optionally override the Debian mirror:

```bash
DEBIAN_MIRROR=http://deb.debian.org/debian \
DEBIAN_SECURITY_MIRROR=http://security.debian.org/debian-security \
./build-iso.sh --docker
```

### Native Build on Debian / Ubuntu

```bash
sudo apt-get update
sudo apt-get install -y live-build debootstrap apt-utils xorriso squashfs-tools \
    isolinux syslinux-common syslinux-efi grub-common grub-efi-amd64-bin \
    grub-efi-amd64-signed shim-signed grub-pc-bin mtools dosfstools

sudo ./build-iso.sh
```

Output: `dist/wipeit-live-amd64.hybrid.iso` (GitHub Actions also builds and uploads the ISO automatically on push).

## Flash & Boot

- **Linux / macOS**: `sudo dd if=dist/wipeit-live-amd64.hybrid.iso of=/dev/sdX bs=4M status=progress conv=fsync`
- **Windows**: Use Rufus, BalenaEtcher, or Ventoy.

After boot, `tty1` automatically logs in as `root` (preserving boot logs), and the system switches to `tty2` to open WipeIt. Press `Alt+F1` to switch back to the `tty1` root shell (or `Alt+F3`/`Alt+F4` for spare root shells).

## Local Demo & Tests

Run the interactive menu safely in simulated hardware mode (makes zero disk changes):

```bash
pip install -e .
wipeit --demo
```

Run unit tests:

```bash
python -m unittest discover -s tests -v
```
