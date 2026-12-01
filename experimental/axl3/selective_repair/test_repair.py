from pathlib import Path
from unittest import TestCase
from study import Error, aggregates, dump, fixture, inspect, exact, load, repair, study


class RepairTests(TestCase):
    def setUp(self):
        self.rows, _, self.bad = fixture(8, 1, 802)
        self.ids = [r["bin"] for r in self.rows]
        self.keep, needed = inspect(self.bad, self.ids)
        self.needed = needed[0]
        self.row = next(r for r in self.rows if r["bin"] == self.needed)

    def test_preserves_original_order_and_exact_values(self):
        self.assertEqual(repair(self.bad, dump({"records": [self.row]}), self.ids), self.rows)
        self.assertEqual(len(self.keep), 7)

    def test_missing_duplicate_or_unrequested_retry_rows(self):
        for rows in ([], [self.row, self.row], [next(iter(self.keep.values()))],
                     [{**self.row, "incoming": True}], [self.row, next(iter(self.keep.values()))]):
            with self.assertRaises(Error):
                repair(self.bad, dump({"records": rows}), self.ids)

    def test_unknown_identity_requires_full_replay(self):
        for original in ("{", dump({"records": [{"bin": "unknown"}]}),
                         dump({"records": [{"bin": self.needed}, {"bin": self.needed}]})):
            with self.assertRaises(Error):
                repair(original, dump({"records": [self.row]}), self.ids)
        self.assertEqual(exact(dump({"records": self.rows}), self.ids), self.rows)

    def test_same_shape_wrong_cannot_be_detected_by_validation(self):
        wrong = dump({"records": [{**self.row, "incoming": -999}]})
        self.assertNotEqual(repair(self.bad, wrong, self.ids), self.rows)

    def test_relative_cost_and_all_rows_control(self):
        out = study(len)
        self.assertEqual(len(out), 36)
        for row in out:
            if row["rows"] == row["rejected_rows"]:
                self.assertEqual(row["full_total"], row["selective_total"])
            else:
                self.assertLess(row["selective_total"], row["full_total"])
            self.assertGreater(row["selective_then_full_total"], row["full_total"])


    def test_frozen_results_accounting(self):
        report = load(Path(__file__).with_name("results.json").read_text())
        expected_keys = set(aggregates(study(len)))
        for model in report.values():
            totals = model["totals"]
            self.assertEqual(set(totals), expected_keys)
            for vals in totals.values():
                self.assertEqual(vals["cases"], 4)
                self.assertEqual(vals["full_total"], vals["first"] + vals["full_retry"])
                self.assertEqual(vals["selective_total"], vals["first"] + vals["selective_retry"])
