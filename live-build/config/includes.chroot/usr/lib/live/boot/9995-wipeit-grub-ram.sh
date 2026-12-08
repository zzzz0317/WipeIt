#!/bin/sh

# WipeIt GRUB initrd-preloaded squashfs support
#
# When GRUB preloads /live/filesystem.squashfs directly into initramfs via:
#   initrd newc:/wipeit-filesystem.squashfs:/live/filesystem.squashfs /live/initrd.img
# stage it onto a tmpfs at /run/live/medium so live-boot mounts the rootfs
# purely from RAM without relying on Linux USB/xHCI/storage drivers.
#
# When booted in Standard Boot mode (without newc:), /wipeit-filesystem.squashfs
# is absent and this component is a complete no-op, preserving stock live-boot.

WIPEIT_PRELOADED_SQUASHFS="/wipeit-filesystem.squashfs"

if [ -f "${WIPEIT_PRELOADED_SQUASHFS}" ]
then
	_wipeit_stage_preloaded_medium ()
	{
		_target_dir="${mountpoint:-/run/live/medium}"
		_live_dir="${_target_dir}/${LIVE_MEDIA_PATH:-live}"
		_target_file="${_live_dir}/filesystem.squashfs"

		if [ -f "${_target_file}" ]
		then
			return 0
		fi

		_bytes=$(stat -c %s "${WIPEIT_PRELOADED_SQUASHFS}" 2>/dev/null || wc -c < "${WIPEIT_PRELOADED_SQUASHFS}")
		_size_kb=$(( (_bytes / 1024) + 8192 ))

		log_begin_msg "Staging GRUB-preloaded live squashfs (${_size_kb}k) into tmpfs"
		mkdir -p "${_target_dir}"
		if mount -t tmpfs -o "mode=755,size=${_size_kb}k" tmpfs "${_target_dir}"
		then
			mkdir -p "${_live_dir}"
			if mv "${WIPEIT_PRELOADED_SQUASHFS}" "${_target_file}"
			then
				mount -o remount,ro "${_target_dir}" 2>/dev/null || true
				# Already staged in RAM; skip live-boot's second copy_live_to ram pass
				# and any findiso/fromiso teardown against /dev/loop0
				TORAM=""
				FINDISO=""
				FROMISO=""
				export TORAM FINDISO FROMISO
				log_end_msg
				return 0
			fi
			umount "${_target_dir}" 2>/dev/null || true
		fi

		log_warning_msg "Failed to stage GRUB-preloaded squashfs into tmpfs; falling back to device scan."
		rm -f "${WIPEIT_PRELOADED_SQUASHFS}" 2>/dev/null || true
		return 1
	}

	Setup_Memdisk ()
	{
		if _wipeit_stage_preloaded_medium
		then
			find_livefs ()
			{
				echo "${mountpoint:-/run/live/medium}"
				return 0
			}
		fi
	}
fi
