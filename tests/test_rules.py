"""Tiny exports for individual rules, independent of the supplied sample."""
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from klparse import kl3_checksum, parse_file


def bag(token="0001", grower="G0001", qty="12.40", fine="70.0",
        wet="4.5", leaf="C", time="10:00"):
    body = "|".join(("R", token, grower, time, qty, fine, wet, leaf))
    return body + "|" + kl3_checksum(body)


class RuleTests(unittest.TestCase):
    def export(self, *lines, date="14-11-2026", unit="KG", bom=False, end=True):
        rows = ["#KL3 2.1", "#CENTRE C99 TEST", "#DATE " + date, "#SHIFT M", "#UNIT " + unit]
        rows.extend(lines)
        if end:
            count = sum(line.startswith("R|") for line in lines)
            rows.append(f"#END {count:04d}")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "arbitrary.kl3"
            path.write_bytes("\r\n".join(rows).encode("utf-8-sig" if bom else "utf-8"))
            return parse_file(path, {"G0001": "active", "G0002": "left"})

    def test_comma_decimals(self):
        row = self.export(bag(qty="12,40", fine="60,2", wet="1,9")).records[0]
        self.assertEqual((row.kg, row.flc, row.moisture), tuple(map(Decimal, ["12.40", "60.2", "1.9"])))

    def test_lb_conversion_precedes_range_check(self):
        result = self.export(bag(qty="200"), bag("0002", qty="18.75"), unit="LB")
        self.assertEqual([r.kg for r in result.records], [Decimal("90.72"), Decimal("8.51")])

    def test_bom_crlf_and_spaces(self):
        row = self.export("", "  " + bag() + "  ", bom=True).records[0]
        self.assertEqual((row.centre_id, row.line_no), ("C99", 7))

    def test_legacy_date(self):
        self.assertEqual(self.export(bag(), date="2026/11/14").records[0].date, "2026-11-14")

    def test_lowercase_code_preserves_checksum(self):
        self.assertEqual(self.export(bag(grower="g0001")).records[0].grower_code, "G0001")

    def test_cancel_original_once(self):
        result = self.export(bag(), bag("0002"), "X|0001|RE-WEIGH", "X|0001|AGAIN", bag())
        self.assertEqual([r.token for r in result.records], ["0002"])
        self.assertEqual(result.rejects[0].to_row(), ["arbitrary.kl3", 6, "cancelled", bag()])
        self.assertEqual([r.reason for r in result.rejects], ["cancelled", "duplicate_token"])

    def test_duplicate_after_unknown_grower(self):
        result = self.export(bag(grower="G9999"), bag())
        self.assertEqual([r.reason for r in result.rejects], ["unknown_grower", "duplicate_token"])
        self.assertFalse(result.count_mismatch)

    def test_truncated_keeps_valid_bags(self):
        result = self.export(bag(), end=False)
        self.assertTrue(result.truncated)
        self.assertFalse(result.count_mismatch)
        self.assertEqual(len(result.records), 1)

    def test_bad_checksum_does_not_claim_token(self):
        result = self.export(bag().replace("70.0", "70.1"), bag())
        self.assertEqual(result.rejects[0].reason, "bad_checksum")
        self.assertEqual(result.records[0].line_no, 7)

    def test_invalid_fields_do_not_claim_token(self):
        for line in (bag(time="24:00"), bag(qty="1e2"), bag(fine="-2"), bag(leaf="Q"),
                     bag(token="123"), bag(grower="G0X01"), "R|0001|partial"):
            with self.subTest(line=line):
                result = self.export(line, bag())
                self.assertEqual(result.rejects[0].reason, "malformed")
                self.assertEqual(result.records[0].line_no, 7)

    def test_inclusive_limits_and_seedling_ceiling(self):
        result = self.export(bag(qty="0.50", fine="95", wet="0.5"),
                             bag("0002", qty="120", fine="30", wet="20", leaf="S"),
                             bag("0003", fine="92", leaf="S"))
        self.assertEqual([r.token for r in result.records], ["0001", "0002"])
        self.assertEqual(result.rejects[0].reason, "flc_out_of_range")

    def test_first_business_rule_wins(self):
        result = self.export(bag(grower="G0002", qty="130"), bag("0002", qty="0", fine="0"),
                             bag("0003", fine="0", wet="0"), bag("0004", wet="20.1"))
        self.assertEqual([r.reason for r in result.rejects],
                         ["inactive_grower", "qty_out_of_range", "flc_out_of_range", "moisture_out_of_range"])

    def test_unknown_lines_and_mismatch(self):
        result = self.export("#OTHER 123", "H|10:20|88", "X|0099|NONE", bag(), "#END 0002", end=False)
        self.assertTrue(result.count_mismatch)
        self.assertEqual(result.ignored_lines, 1)
        self.assertEqual(len(result.records), 1)
