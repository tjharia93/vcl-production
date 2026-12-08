"""Production Dashboard rules. Plain unittest, no bench:
python3 -m unittest discover -s production_log/production_floor/tests -t .
"""

import datetime as dt
import json
import unittest

from production_log.production_floor import capture_dashboard as cd

D = dt.date


def reading(target, data, status="Approved", day="2026-12-05", capture="CAP-1", **kw):
	r = {"name": kw.pop("name", "R-" + target), "capture": capture, "status": status, "target": target,
	     "production_date": day, "shift": kw.pop("shift", "Day Shift"), "summary": "s", "data": json.dumps(data),
	     "result": kw.pop("result", "")}
	r.update(kw)
	return r


SHEET = {"name": "CAP-1", "date": "2026-12-05", "shift": "Day Shift", "station": "Offset · Miller", "read_status": "Read"}


class TestLine(unittest.TestCase):
	def test_area_is_the_station_before_the_dot(self):
		ln = cd.to_line(reading("floor", {"machine": "Miller", "actual_qty": "1,200", "uom": "Sheets"}), SHEET)
		self.assertEqual((ln["area"], ln["station"], ln["machine"]), ("Offset", "Offset · Miller", "Miller"))
		self.assertEqual((ln["qty"], ln["unit"]), (1200.0, "sheets"))

	def test_ruling_counts_reams_with_balance_sheets(self):
		ln = cd.to_line(reading("ruling", {"machine": "R-1", "full_reams": 10, "balance_sheets": 250,
		                                   "start_time": "07:00", "end_time": "11:30"}), SHEET)
		self.assertEqual((ln["qty"], ln["unit"], ln["hours"]), (10.5, "reams", 4.5))

	def test_eb_lines_take_their_unit_and_operator(self):
		ln = cd.to_line(reading("eb_folding", {"name": "Mary", "qty": "3000"}), SHEET)
		self.assertEqual((ln["stage"], ln["qty"], ln["unit"], ln["operator"], ln["hours"]), ("Folding", 3000.0, "folds", "Mary", 0.0))

	def test_blank_production_date_takes_the_sheet_date(self):
		ln = cd.to_line(reading("other", {"text": "x"}, day=None), SHEET)
		self.assertEqual(ln["day"], D(2026, 12, 5))

	def test_night_shift_past_midnight(self):
		self.assertEqual(cd.run_hours("22:00", "06:00"), 8.0)
		self.assertEqual(cd.run_hours("9.30", "1:30 pm"), 4.0)
		self.assertEqual(cd.run_hours("", "10:00"), 0.0)

	def test_override_from_result_text(self):
		ln = cd.to_line(reading("eb_inserts", {"qty": 5}, result="OVERRIDE: covers short by 20"), SHEET)
		self.assertTrue(ln["override"])

	def test_bad_data_does_not_break_the_report(self):
		r = reading("floor", {})
		r["data"] = "not json"
		self.assertEqual(cd.to_line(r, None)["qty"], 0.0)


class TestFilters(unittest.TestCase):
	def setUp(self):
		self.ok = cd.to_line(reading("eb_folding", {"qty": 1}), SHEET)
		self.rej = cd.to_line(reading("eb_folding", {"qty": 1}, status="Rejected"), SHEET)

	def test_rejected_left_out_by_default(self):
		self.assertTrue(cd.keep(self.ok, {}))
		self.assertFalse(cd.keep(self.rej, {}))
		self.assertTrue(cd.keep(self.rej, {"status": "Rejected"}))

	def test_area_shift_station(self):
		self.assertTrue(cd.keep(self.ok, {"area": "Offset", "shift": "Day", "station": "miller"}))
		self.assertFalse(cd.keep(self.ok, {"shift": "Night"}))


class TestGroups(unittest.TestCase):
	def test_totals_split_by_unit_and_status(self):
		lines = [
			cd.to_line(reading("eb_folding", {"qty": 100}, name="a"), SHEET),
			cd.to_line(reading("eb_folding", {"qty": 50}, status="Pending", name="b"), SHEET),
			cd.to_line(reading("ruling", {"full_reams": 2, "start_time": "8:00", "end_time": "10:00"}, name="c"), SHEET),
		]
		rows = cd.group_lines(lines, "Area")
		folds = [r for r in rows if r["unit"] == "folds"][0]
		self.assertEqual((folds["qty"], folds["lines"], folds["approved"], folds["pending"]), (150.0, 2, 1, 1))
		reams = [r for r in rows if r["unit"] == "reams"][0]
		self.assertEqual((reams["qty"], reams["hours"], reams["per_hour"]), (2.0, 2.0, 1.0))

	def test_areas_in_capture_page_order(self):
		carton = dict(SHEET, station="Carton · Slotter")
		lines = [cd.to_line(reading("floor", {"actual_qty": 1}, name="a"), SHEET),
		         cd.to_line(reading("floor", {"actual_qty": 1}, name="b"), carton)]
		self.assertEqual([r["group"] for r in cd.group_lines(lines, "Area")], ["Carton", "Offset"])

	def test_by_day(self):
		lines = [cd.to_line(reading("floor", {"actual_qty": 1}), SHEET)]
		self.assertEqual(cd.group_lines(lines, "Day")[0]["group"], "2026-12-05")


class TestUploads(unittest.TestCase):
	def test_sunday_counts_only_when_uploaded(self):
		# 2026-12-05 Sat, 06 Sun, 07 Mon
		miss = cd.missing_uploads([SHEET], D(2026, 12, 5), D(2026, 12, 7))
		self.assertEqual(sorted(miss), [D(2026, 12, 5), D(2026, 12, 7)])
		self.assertNotIn("Offset", miss[D(2026, 12, 5)])
		self.assertEqual(len(miss[D(2026, 12, 7)]), len(cd.REPORTING))

	def test_summary_cards(self):
		lines = [cd.to_line(reading("eb_folding", {"qty": 1}, status="Pending"), SHEET)]
		cards = {c["label"]: c["value"] for c in cd.summary(lines, [SHEET], D(2026, 12, 5), D(2026, 12, 5))}
		self.assertEqual(cards["Lines pending"], 1)
		self.assertEqual(cards["Sheets uploaded"], 1)
		self.assertEqual(cards["Area-days not uploaded"], len(cd.REPORTING) - 1)
		self.assertIn("Carton", cards["Not uploaded Sat 05 Dec"])

	def test_today_is_not_chased_for_uploads(self):
		cards = {c["label"]: c["value"] for c in cd.summary([], [SHEET], D(2026, 12, 5), D(2026, 12, 7), D(2026, 12, 5))}
		self.assertEqual(cards["Area-days not uploaded"], len(cd.REPORTING) - 1)
		self.assertNotIn("Not uploaded Mon 07 Dec", cards)

	def test_chart_stacks_status_per_day(self):
		lines = [cd.to_line(reading("eb_folding", {"qty": 1}, status=s, name=s), SHEET) for s in ("Approved", "Pending")]
		c = cd.chart(lines, D(2026, 12, 4), D(2026, 12, 5))
		self.assertEqual(c["data"]["labels"], ["Fri 04 Dec", "Sat 05 Dec"])
		self.assertEqual([ds["values"] for ds in c["data"]["datasets"]], [[0, 1], [0, 1]])


if __name__ == "__main__":
	unittest.main()
