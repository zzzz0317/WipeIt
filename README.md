# WipeIt — 专用硬盘安全清空 LiveUSB / LiveCD Linux 系统

**WipeIt** 是一个基于 **Debian 13 (Trixie)**（Linux 6.12 LTS 内核，`minbase` 深度精简 + `xz` 高压缩，ISO 体积约 **180–230 MB**）构建的轻量级专用 Live Linux 系统，专为安全、彻底清空硬盘而设计：

- **双模式启动**：生成标准 Hybrid ISO（`iso-hybrid`），同时支持 **UEFI (GRUB-EFI + Secure Boot 签名引导)** 与 **Legacy BIOS (ISOLINUX/SYSLINUX)**，可直接刻录为 LiveCD 或写入 U 盘（`dd` / Rufus / BalenaEtcher / Ventoy）。
- **支持 RAM 模式 (`toram`)**：启动菜单额外提供加载到内存选项，启动后可安全拔出 U 盘。
- **自动保护启动盘**：自动识别当前 LiveUSB / LiveCD 介质并标记为 `启动盘(已保护)`，禁止被误选清空，启动 `nwipe` 时也会自动附加 `--exclude`。
- **四种主流清空方式**：
  - **NVMe 固态硬盘**：`NVMe Sanitize`（Block Erase / Crypto Erase / Overwrite，支持异步轮询 `nvme sanitize-log` 实时进度条）、`NVMe Format`（User Data Erase / Crypto Erase / Standard Format，多盘并行异步等待）、`Nwipe`
  - **SATA 固态硬盘**：`ATA Enhanced Secure Erase` / `ATA Secure Erase`（自动检测 `FROZEN` 冻结状态并引导通过 `rtcwake -m mem -s 5` 或热插拔解冻、取消擦除时自动提示清除临时密码防止锁盘、多盘异步等待并汇报状态、结束后自动复检安全状态）、`Nwipe`
  - **机械硬盘 (HDD)**：选择后直接启动 `nwipe` 交互式覆写界面
- **易用的 Python 交互式菜单**：
  - 使用 `tabulate` 清晰展示所有存储设备（设备类型、`dev` 路径、容量、品牌型号、序列号、状态）
  - 支持刷新设备列表、多选硬盘（如 `1,3`、`1-3`、`all`）、中/英文实时切换
  - **清空固态硬盘时，执行的每一条命令都会完整展示并要求用户二次确认**
  - 内置 `fbterm` + 文泉驿微米黑字体，在 Linux `tty1` 帧缓冲控制台下清晰显示中文（无 framebuffer 时自动切换英文防止乱码）

---

## 快速体验（演示模拟模式 `--demo`）

无需制作 ISO、无需真机冒险，在 Windows / macOS / Linux 上均可直接体验完整交互菜单、多选、命令确认与异步进度条（不会操作任何真实磁盘）：

```bash
pip install -e .
wipeit --demo
# 或者
python -m wipeit --demo
```

---

## 构建 LiveUSB / LiveCD ISO 镜像

### 方式一：使用 Docker（推荐，适用于 Windows WSL2 / macOS / Linux）

```bash
chmod +x build-iso.sh
./build-iso.sh --docker
```

国内环境可通过环境变量指定镜像源加速构建：

```bash
DEBIAN_MIRROR=http://mirrors.tuna.tsinghua.edu.cn/debian \
DEBIAN_SECURITY_MIRROR=http://mirrors.tuna.tsinghua.edu.cn/debian-security \
./build-iso.sh --docker
```

### 方式二：在 Debian 13 (Trixie) / Ubuntu Linux 上原生构建

```bash
sudo apt-get update
sudo apt-get install -y live-build debootstrap apt-utils xorriso squashfs-tools \
    isolinux syslinux-common syslinux-efi grub-efi-amd64-bin grub-efi-amd64-signed shim-signed \
    grub-pc-bin mtools dosfstools

sudo ./build-iso.sh
```

### 方式三：GitHub Actions 自动构建

推送代码到 GitHub 后，`.github/workflows/build-iso.yml` 会自动运行全部测试并在云端构建 `wipeit-live-amd64.hybrid.iso`，可在 Actions 页面直接下载镜像成品。

构建产物位于：
- `dist/wipeit-live-amd64.hybrid.iso`
- `dist/wipeit-live-amd64.hybrid.iso.sha256`

---

## 制作启动盘

- **Linux / macOS**：
  ```bash
  sudo dd if=dist/wipeit-live-amd64.hybrid.iso of=/dev/sdX bs=4M status=progress conv=fsync
  ```
- **Windows**：使用 **Rufus**（选择 DD 镜像模式或 ISO 模式均可）、**BalenaEtcher** 或直接拖入 **Ventoy** U 盘。
- **光盘**：直接将 `.iso` 刻录为 LiveCD / LiveDVD。
- **虚拟机测试 (QEMU)**：
  - Legacy BIOS：`qemu-system-x86_64 -m 2048 -cdrom dist/wipeit-live-amd64.hybrid.iso`
  - UEFI：`qemu-system-x86_64 -m 2048 -bios /usr/share/ovmf/OVMF.fd -cdrom dist/wipeit-live-amd64.hybrid.iso`

---

## 启动后操作流程

1. 从 U 盘或光盘启动（支持 UEFI / Legacy BIOS），系统自动以 `root` 登录 `tty1` 并打开 WipeIt 交互菜单（`Alt+F2` 可切换到备用 Root Shell）。
2. 主界面以表格列出所有检测到的存储设备（设备类型、`/dev/...` 路径、容量、品牌型号、序列号、保护状态）。
3. 选择操作：
   - `[1]` **NVMe 固态硬盘**：列出所有 NVMe 设备及固件能力 -> 多选硬盘 -> 选择 `NVMe Sanitize` / `NVMe Format` / `Nwipe` -> 逐条确认命令 -> 异步等待并实时显示进度/状态表。
   - `[2]` **SATA 固态硬盘**：列出所有 SATA SSD 及 ATA 安全状态 -> 多选硬盘 -> 选择 `ATA Enhanced Secure Erase` / `ATA Secure Erase` / `Nwipe` -> 如检测到 `FROZEN` 引导解冻 -> 逐条确认每步 `hdparm` 命令 -> 异步等待并实时监控状态 -> 完成后自动复检安全锁状态。
   - `[3]` **机械硬盘 (HDD)**：直接启动 `nwipe`（已自动排除 Live 启动盘）。
   - `[R]` 刷新存储设备列表（适合热插拔硬盘后重新扫描）。

---

## 运行自动化测试

```bash
python -m unittest discover -s tests -v
```

---

## 开源许可与第三方组件声明

- **WipeIt 项目本身**：本仓库中的自研代码（`src/wipeit`）、构建脚本（`build-iso.sh`、`Dockerfile`）与 Live 系统配置（`live-build/`）均采用 **[GNU General Public License v3.0 or later (GPL-3.0-or-later)](LICENSE)** 协议开源。
- **Live ISO 镜像与第三方组件**：通过本仓库构建生成的 Live ISO 镜像为多组件聚合分发介质，其中包含的 Debian 13 (Trixie) 操作系统软件包（如 Linux 内核、`nwipe`、`nvme-cli`、`hdparm`、GRUB、ISOLINUX、`fbterm`、文泉驿微米黑字体等）及 `non-free-firmware` 硬件固件均各自受其原始许可证约束，不因本项目的 GPLv3 许可而改变其原有授权条款。
- **免责声明**：本工具执行不可逆的底层磁盘数据清空操作，使用前请务必仔细核对目标设备路径、型号、序列号及待执行命令。依照 GPLv3 协议第 15–16 条，本软件按“现状”（AS IS）提供，不附带任何明示或暗示的担保，作者及贡献者不对因使用或无法使用本软件导致的数据丢失或任何其他损失承担责任。
