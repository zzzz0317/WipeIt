<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/wipeit-banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/logo/wipeit-banner-light.svg">
    <img alt="WipeIt — Secure Disk Erasure System" src="assets/logo/wipeit-banner-light.svg" width="760">
  </picture>
</p>

<p align="center">
  <a href="README.md">English</a> | <strong>简体中文</strong>
</p>

基于 **Debian 13 (Trixie)** 构建的专用硬盘清空 LiveUSB / LiveCD 系统，支持 **UEFI (含 Secure Boot) + Legacy BIOS** 双启动，默认复制到内存运行（`toram`）。

## 功能

- 自动识别所有存储设备（类型、路径、容量、型号、序列号），并自动保护当前启动盘。
- **NVMe 固态硬盘**：`NVMe Sanitize`（异步轮询进度）、`NVMe Format`、`Nwipe`，支持多选。
- **SATA 固态硬盘**：`ATA Secure Erase` / `Enhanced Secure Erase`（自动检测 `FROZEN` 并引导解冻，异步监控）、`Nwipe`，支持多选。
- **机械硬盘 (HDD)**：直接启动 `Nwipe`。
- 固态硬盘执行的**每一条命令均需用户确认**；启动后提供中/英文语言菜单（默认英文）与不可逆擦除免责提示。

## 构建 ISO

### Docker（推荐）

```bash
chmod +x build-iso.sh
./build-iso.sh --docker
```

国内加速构建：

```bash
DEBIAN_MIRROR=http://mirrors.tuna.tsinghua.edu.cn/debian \
DEBIAN_SECURITY_MIRROR=http://mirrors.tuna.tsinghua.edu.cn/debian-security \
./build-iso.sh --docker
```

### Debian / Ubuntu 原生构建

```bash
sudo apt-get update
sudo apt-get install -y live-build debootstrap apt-utils xorriso squashfs-tools \
    isolinux syslinux-common syslinux-efi grub-common grub-efi-amd64-bin \
    grub-efi-amd64-signed shim-signed grub-pc-bin mtools dosfstools

sudo ./build-iso.sh
```

输出文件：`dist/wipeit-live-amd64.hybrid.iso`（推送至 GitHub 也会通过 Actions 自动构建）。

## 写盘启动

- **Linux / macOS**：`sudo dd if=dist/wipeit-live-amd64.hybrid.iso of=/dev/sdX bs=4M status=progress conv=fsync`
- **Windows**：使用 Rufus / BalenaEtcher / Ventoy。

开机后 `tty1` 保留启动日志并自动登录 `root`，系统自动切换到 `tty2` 进入 WipeIt 交互菜单；按 `Alt+F1` 可切回 `tty1` 的 Root Shell（`Alt+F3`/`Alt+F4` 为备用 Root Shell）。

## 本地演示与测试

演示模式（模拟硬盘，不触碰真实磁盘）：

```bash
pip install -e .
wipeit --demo
```

运行单元测试：

```bash
python -m unittest discover -s tests -v
```
