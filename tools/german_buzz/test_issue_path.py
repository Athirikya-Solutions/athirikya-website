"""Tests for the isolated GB-001 canonical future issue path helper."""

import unittest

from issue_path import resolve_future_issue


class IssuePathTests(unittest.TestCase):
    def test_unpadded_week_and_distinct_years(self):
        self.assertEqual(resolve_future_issue("2027-W01").relative_path, "2027/kw-1/")
        self.assertEqual(resolve_future_issue("2027-W09").relative_path, "2027/kw-9/")
        self.assertEqual(resolve_future_issue("2027-W10").relative_path, "2027/kw-10/")
        self.assertNotEqual(resolve_future_issue("2027-W01").relative_path,
                            resolve_future_issue("2028-W01").relative_path)

    def test_valid_iso_week_53(self):
        self.assertEqual(resolve_future_issue("2032-W53").relative_path, "2032/kw-53/")

    def test_rejects_nonexistent_week_53(self):
        with self.assertRaises(ValueError):
            resolve_future_issue("2027-W53")

    def test_legacy_requires_inventory(self):
        with self.assertRaises(ValueError):
            resolve_future_issue("2026-W52")

    def test_rejects_invalid_id(self):
        for value in (None, "2027-W1", "2027-W00", "2027-W54", "2027-w01", "2027-W01/", "２０２７-W01"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                resolve_future_issue(value)


if __name__ == "__main__":
    unittest.main()
