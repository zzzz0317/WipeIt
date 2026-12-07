"""Unit tests for multi-select disk index parsing."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from wipeit.ui import parse_multi_select


class TestMultiSelectParser(unittest.TestCase):
    def test_valid_selections(self) -> None:
        self.assertEqual(parse_multi_select("1", 4), [1])
        self.assertEqual(parse_multi_select("1,3", 4), [1, 3])
        self.assertEqual(parse_multi_select("1，3", 4), [1, 3])
        self.assertEqual(parse_multi_select("2-4", 4), [2, 3, 4])
        self.assertEqual(parse_multi_select("1, 3-4, 1", 4), [1, 3, 4])
        self.assertEqual(parse_multi_select("all", 3), [1, 2, 3])
        self.assertEqual(parse_multi_select("*", 2), [1, 2])

    def test_cancel_selections(self) -> None:
        self.assertEqual(parse_multi_select("0", 4), [])
        self.assertEqual(parse_multi_select("q", 4), [])
        self.assertEqual(parse_multi_select("back", 4), [])

    def test_invalid_selections(self) -> None:
        self.assertIsNone(parse_multi_select("", 4))
        self.assertIsNone(parse_multi_select("5", 4))
        self.assertIsNone(parse_multi_select("3-1", 4))
        self.assertIsNone(parse_multi_select("0-2", 4))
        self.assertIsNone(parse_multi_select("abc", 4))
        self.assertIsNone(parse_multi_select("1-2-3", 4))


if __name__ == "__main__":
    unittest.main()
