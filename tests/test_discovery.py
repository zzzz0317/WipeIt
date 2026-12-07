"""Unit tests for disk discovery, classification, and hardware output parsers."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wipeit.discovery import (
    format_size,
    parse_hdparm_security,
    parse_lsblk_json,
    parse_nvme_id_ctrl,
    parse_nvme_sanitize_log,
    strip_partition_suffix,
)
from wipeit.models import DiskType


class TestDiscoveryAndParsers(unittest.TestCase):
    def test_strip_partition_suffix(self) -> None:
        self.assertEqual(strip_partition_suffix("/dev/sdb1"), "/dev/sdb")
        self.assertEqual(strip_partition_suffix("/dev/sda12"), "/dev/sda")
        self.assertEqual(strip_partition_suffix("/dev/nvme0n1p2"), "/dev/nvme0n1")
        self.assertEqual(strip_partition_suffix("/dev/mmcblk0p1"), "/dev/mmcblk0")
        self.assertEqual(strip_partition_suffix("/dev/nvme0n1"), "/dev/nvme0n1")

    def test_parse_lsblk_json_classification_and_boot_protection(self) -> None:
        sample = {
            "blockdevices": [
                {
                    "name": "nvme0n1",
                    "path": "/dev/nvme0n1",
                    "type": "disk",
                    "tran": "nvme",
                    "rota": False,
                    "size": 1000204886016,
                    "vendor": None,
                    "model": "Samsung SSD 980 PRO 1TB",
                    "serial": "S5GX1234",
                    "rm": False,
                },
                {
                    "name": "sda",
                    "path": "/dev/sda",
                    "type": "disk",
                    "tran": "sata",
                    "rota": 0,
                    "size": 500107862016,
                    "vendor": "ATA",
                    "model": "CT500MX500SSD1",
                    "serial": "2134E5C8",
                    "rm": 0,
                },
                {
                    "name": "sdb",
                    "path": "/dev/sdb",
                    "type": "disk",
                    "tran": "sata",
                    "rota": 1,
                    "size": 4000787030016,
                    "vendor": "ATA",
                    "model": "ST4000NM000A",
                    "serial": "WJG1ABCD",
                    "rm": 0,
                },
                {
                    "name": "sdc",
                    "path": "/dev/sdc",
                    "type": "disk",
                    "tran": "usb",
                    "rota": 0,
                    "size": 15376318464,
                    "vendor": "SanDisk",
                    "model": "Ultra Fit",
                    "serial": "4C530001",
                    "rm": 1,
                },
                {
                    "name": "loop0",
                    "path": "/dev/loop0",
                    "type": "loop",
                    "tran": None,
                    "rota": 0,
                    "size": 500000000,
                    "vendor": None,
                    "model": None,
                    "serial": None,
                    "rm": 0,
                },
                {
                    "name": "sr0",
                    "path": "/dev/sr0",
                    "type": "rom",
                    "tran": "sata",
                    "rota": 1,
                    "size": 1073741312,
                    "vendor": "QEMU",
                    "model": "DVD-ROM",
                    "serial": None,
                    "rm": 1,
                },
            ]
        }
        disks = parse_lsblk_json(json.dumps(sample), boot_disk_path="/dev/sdc1")
        self.assertEqual(len(disks), 4)

        by_name = {d.name: d for d in disks}
        self.assertEqual(by_name["nvme0n1"].disk_type, DiskType.NVME_SSD)
        self.assertEqual(by_name["nvme0n1"].nvme_controller_path, "/dev/nvme0")
        self.assertEqual(by_name["sda"].disk_type, DiskType.SATA_SSD)
        self.assertEqual(by_name["sdb"].disk_type, DiskType.HDD)
        self.assertEqual(by_name["sdc"].disk_type, DiskType.USB)
        self.assertTrue(by_name["sdc"].is_boot_media)
        self.assertFalse(by_name["sda"].is_boot_media)

    def test_parse_hdparm_security_frozen_and_enhanced(self) -> None:
        output = """
/dev/sda:

ATA device, with non-removable media
        Model Number:       CT500MX500SSD1
Security:
        Master password revision code = 65534
                supported
        not     enabled
        not     locked
                frozen
        not     expired: security count
                supported: enhanced erase
        2min for SECURITY ERASE UNIT. 4min for ENHANCED SECURITY ERASE UNIT.
Logical Unit WWN Device Identifier: 500a0751e1234567
"""
        sec = parse_hdparm_security(output)
        self.assertTrue(sec.supported)
        self.assertFalse(sec.enabled)
        self.assertFalse(sec.locked)
        self.assertTrue(sec.frozen)
        self.assertFalse(sec.expired)
        self.assertTrue(sec.enhanced_erase_supported)
        self.assertEqual(sec.erase_time_minutes, 2)
        self.assertEqual(sec.enhanced_erase_time_minutes, 4)

    def test_parse_hdparm_security_not_frozen_no_enhanced(self) -> None:
        output = """
Security:
        supported
        not enabled
        not locked
        not frozen
        not supported: enhanced erase
        10 min for SECURITY ERASE UNIT.
"""
        sec = parse_hdparm_security(output)
        self.assertTrue(sec.supported)
        self.assertFalse(sec.frozen)
        self.assertFalse(sec.enhanced_erase_supported)
        self.assertEqual(sec.erase_time_minutes, 10)
        self.assertIsNone(sec.enhanced_erase_time_minutes)

    def test_parse_nvme_id_ctrl_json_and_text(self) -> None:
        caps = parse_nvme_id_ctrl(json.dumps({"sanicap": 3, "fna": 4}))
        self.assertTrue(caps.sanitize_crypto_erase)
        self.assertTrue(caps.sanitize_block_erase)
        self.assertFalse(caps.sanitize_overwrite)
        self.assertTrue(caps.crypto_format_supported)

        caps_txt = parse_nvme_id_ctrl("fna     : 0x0\nsanicap : 0x6\n")
        self.assertFalse(caps_txt.sanitize_crypto_erase)
        self.assertTrue(caps_txt.sanitize_block_erase)
        self.assertTrue(caps_txt.sanitize_overwrite)
        self.assertFalse(caps_txt.crypto_format_supported)

    def test_parse_nvme_sanitize_log_all_formats(self) -> None:
        # nvme-cli 2.x integer sstat (in progress ~50%)
        st1 = parse_nvme_sanitize_log(json.dumps({"sprog": 32768, "sstat": 2}))
        self.assertEqual(st1.state, "in_progress")
        self.assertAlmostEqual(st1.progress_percent, 50.0, delta=0.1)

        # nvme-cli 3.x dict sstat (completed with GDE)
        st2 = parse_nvme_sanitize_log(
            json.dumps({"sprog": 65535, "sstat": {"status": 1, "gde": 1}})
        )
        self.assertEqual(st2.state, "completed")
        self.assertEqual(st2.progress_percent, 100.0)
        self.assertIn("Global Data Erased", st2.detail)

        # Nested JSON format
        st3 = parse_nvme_sanitize_log(
            json.dumps({"nvme0": {"sprog": 0, "sstat": 3}})
        )
        self.assertEqual(st3.state, "failed")

        # Text fallback (decimal and hex SPROG)
        txt = "Sanitize Progress (SPROG) : 16384\nSanitize Status (SSTAT) : 0x0002\n"
        st4 = parse_nvme_sanitize_log(txt)
        self.assertEqual(st4.state, "in_progress")
        self.assertAlmostEqual(st4.progress_percent, 25.0, delta=0.1)

        # Real Debian 13 nvme-cli 2.x JSON format: nested controller + string status "(N) ..."
        real_in_progress = json.dumps(
            {
                "nvme0": {
                    "sprog": 49152,
                    "sstat": {
                        "global_erased": 0,
                        "no_cmplted_passes": 0,
                        "status": "(2) Sanitize Operation In Progress",
                    },
                }
            }
        )
        st5 = parse_nvme_sanitize_log(real_in_progress)
        self.assertEqual(st5.state, "in_progress")
        self.assertAlmostEqual(st5.progress_percent, 75.0, delta=0.1)

        real_completed = json.dumps(
            {
                "nvme0": {
                    "sprog": 65535,
                    "sstat": {
                        "global_erased": 1,
                        "no_cmplted_passes": 0,
                        "status": "(1) Sanitize Completed",
                    },
                }
            }
        )
        st6 = parse_nvme_sanitize_log(real_completed)
        self.assertEqual(st6.state, "completed")
        self.assertEqual(st6.progress_percent, 100.0)
        self.assertIn("Global Data Erased", st6.detail)

    def test_format_size(self) -> None:
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(500_107_862_016), "500.1 GB")
        self.assertEqual(format_size(1_000_204_886_016), "1.00 TB")


if __name__ == "__main__":
    unittest.main()
