#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIST_DIR="${SCRIPT_DIR}/dist"
WORK_DIR="${SCRIPT_DIR}/build/live"

resolve_version() {
    if [[ -n "${WIPEIT_VERSION:-}" ]]; then
        printf '%s' "${WIPEIT_VERSION}"
        return
    fi
    if command -v git >/dev/null 2>&1 && git -c "safe.directory=${SCRIPT_DIR}" -C "${SCRIPT_DIR}" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        local exact_tag
        exact_tag="$(git -c "safe.directory=${SCRIPT_DIR}" -C "${SCRIPT_DIR}" describe --tags --exact-match HEAD 2>/dev/null || true)"
        if [[ -n "${exact_tag}" ]]; then
            printf '%s' "${exact_tag}"
            return
        fi
        local short_hash
        short_hash="$(git -c "safe.directory=${SCRIPT_DIR}" -C "${SCRIPT_DIR}" rev-parse --short=7 HEAD 2>/dev/null || true)"
        if [[ -n "${short_hash}" ]]; then
            printf 'snapshot-%s' "${short_hash}"
            return
        fi
    fi
    printf 'snapshot-unknown'
}

WIPEIT_VERSION="$(resolve_version)"
export WIPEIT_VERSION
SAFE_VERSION="${WIPEIT_VERSION//\//-}"
ISO_NAME="wipeit-live-${SAFE_VERSION}-amd64.hybrid.iso"

if [[ "${1:-}" == "--docker" ]]; then
    echo "[WipeIt] Building Live ISO via Docker (version: ${WIPEIT_VERSION})..."
    docker build -t wipeit-builder "${SCRIPT_DIR}"
    mkdir -p "${DIST_DIR}"
    docker run --rm --privileged \
        -e "DEBIAN_MIRROR=${DEBIAN_MIRROR:-http://deb.debian.org/debian}" \
        -e "DEBIAN_SECURITY_MIRROR=${DEBIAN_SECURITY_MIRROR:-http://security.debian.org/debian-security}" \
        -e "WIPEIT_VERSION=${WIPEIT_VERSION}" \
        -v "${SCRIPT_DIR}:/workspace" \
        wipeit-builder
    exit 0
fi

if [[ "$(id -u)" -ne 0 ]]; then
    echo "Error: Native ISO build requires root privileges. Run with sudo or use './build-iso.sh --docker'." >&2
    exit 1
fi

for tool in lb debootstrap xorriso mksquashfs; do
    if ! command -v "${tool}" >/dev/null 2>&1; then
        echo "Error: Required tool '${tool}' not found. Install: apt-get install live-build debootstrap xorriso squashfs-tools" >&2
        exit 1
    fi
done

echo "[WipeIt] Preparing clean live-build workspace at ${WORK_DIR}..."
rm -rf "${WORK_DIR}"
mkdir -p "${WORK_DIR}" "${DIST_DIR}"

cp -a "${SCRIPT_DIR}/live-build/." "${WORK_DIR}/"

# Bundle WipeIt Python package into chroot (/opt/wipeit/src)
mkdir -p "${WORK_DIR}/config/includes.chroot/opt/wipeit/src"
cp -a "${SCRIPT_DIR}/src/wipeit" "${WORK_DIR}/config/includes.chroot/opt/wipeit/src/"
find "${WORK_DIR}/config/includes.chroot/opt/wipeit/src" -name "__pycache__" -type d -exec rm -rf {} +

# Bake resolved build version into the bundled WipeIt package
ESCAPED_VERSION="${WIPEIT_VERSION//\\/\\\\}"
ESCAPED_VERSION="${ESCAPED_VERSION//\"/\\\"}"
cat > "${WORK_DIR}/config/includes.chroot/opt/wipeit/src/wipeit/_build_version.py" <<EOF
"""Auto-generated build version metadata."""

BUILD_VERSION = "${ESCAPED_VERSION}"
EOF
echo "[WipeIt] Embedded software version: ${WIPEIT_VERSION}"

# Normalize line endings (safety for Windows checkouts) and enforce executable bits
for f in \
    "${WORK_DIR}/auto/config" \
    "${WORK_DIR}/auto/build" \
    "${WORK_DIR}/auto/clean" \
    "${WORK_DIR}/config/hooks/live/"*.hook.* \
    "${WORK_DIR}/config/includes.chroot/usr/local/bin/wipeit" \
    "${WORK_DIR}/config/includes.chroot/usr/local/bin/wipeit-launcher.sh" \
    "${WORK_DIR}/config/includes.chroot/usr/lib/live/boot/9995-wipeit-grub-ram.sh" \
    "${WORK_DIR}/config/includes.chroot/root/.bash_profile"; do
    if [[ -f "${f}" ]]; then
        sed -i 's/\r$//' "${f}"
        chmod +x "${f}"
    fi
done
chmod -x "${WORK_DIR}/config/includes.chroot/root/.bash_profile"
chmod 0644 "${WORK_DIR}/config/includes.chroot/usr/lib/live/boot/9995-wipeit-grub-ram.sh"

cd "${WORK_DIR}"

echo "[WipeIt] Running lb config (Debian 13 Trixie amd64, BIOS + UEFI iso-hybrid)..."
lb config

echo "[WipeIt] Running lb build (this may take 5-15 minutes depending on mirror speed)..."
lb build

BUILT_ISO="$(find "${WORK_DIR}" -maxdepth 1 -name '*.iso' | head -n 1)"
if [[ -z "${BUILT_ISO}" || ! -f "${BUILT_ISO}" ]]; then
    echo "Error: ISO build finished but no .iso artifact was found in ${WORK_DIR}" >&2
    exit 1
fi

cp -f "${BUILT_ISO}" "${DIST_DIR}/${ISO_NAME}"
(cd "${DIST_DIR}" && sha256sum "${ISO_NAME}" > "${ISO_NAME}.sha256")

echo ""
echo "========================================================================"
echo "[WipeIt] Live ISO built successfully!"
echo "  Version: ${WIPEIT_VERSION}"
echo "  ISO:     ${DIST_DIR}/${ISO_NAME}"
echo "  SHA256:  ${DIST_DIR}/${ISO_NAME}.sha256"
echo "  Supports: UEFI (GRUB-EFI) + Legacy BIOS (ISOLINUX/SYSLINUX), LiveUSB & LiveCD"
echo "========================================================================"
