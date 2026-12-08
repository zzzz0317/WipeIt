FROM debian:trixie

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    live-build \
    debootstrap \
    apt-utils \
    squashfs-tools \
    xorriso \
    isolinux \
    syslinux-common \
    syslinux-efi \
    grub-common \
    fonts-unifont \
    grub-efi-amd64-bin \
    grub-efi-amd64-signed \
    shim-signed \
    grub-pc-bin \
    mtools \
    dosfstools \
    ca-certificates \
    cpio \
    rsync \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
ENTRYPOINT ["/workspace/build-iso.sh"]
