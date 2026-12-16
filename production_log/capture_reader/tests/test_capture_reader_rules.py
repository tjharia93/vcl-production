"""Plain unittest, no bench: python3 -m unittest discover -s production_log/capture_reader -p 'test_*.py' -t ."""
import datetime as dt
import unittest

from production_log.capture_reader import rules


class TestTimes(unittest.TestCase):
	def test_nairobi_is_utc_plus_three(self):
		got = rules.now_eat(dt.datetime(2026, 12, 7, 19, 30, tzinfo=dt.timezone.utc))
		self.assertEqual((got.hour, got.minute), (22, 30))

	def test_naive_time_is_taken_as_utc(self):
		self.assertEqual(rules.now_eat(dt.datetime(2026, 12, 7, 3, 0)).hour, 6)

	def test_reading_hours_match_vcl_intranet(self):
		at = lambda h, m=0: dt.datetime(2026, 12, 7, h, m)  # noqa: E731
		self.assertFalse(rules.in_reading_hours(at(5, 59), 6, 23))
		self.assertTrue(rules.in_reading_hours(at(6, 0), 6, 23))
		self.assertTrue(rules.in_reading_hours(at(22, 59), 6, 23))
		self.assertFalse(rules.in_reading_hours(at(23, 0), 6, 23))

	def test_blank_hours_fall_back_to_six_to_twenty_three(self):
		self.assertTrue(rules.in_reading_hours(dt.datetime(2026, 12, 7, 6), None, ""))
		self.assertFalse(rules.in_reading_hours(dt.datetime(2026, 12, 7, 23), None, ""))

	def test_zero_hours_from_an_old_single_fall_back_too(self):
		self.assertTrue(rules.in_reading_hours(dt.datetime(2026, 12, 7, 10), 0, 0))
		self.assertFalse(rules.in_reading_hours(dt.datetime(2026, 12, 7, 2), 0, 0))

	def test_learning_runs_on_the_2230_tick_only(self):
		self.assertTrue(rules.is_learning_time(dt.datetime(2026, 12, 7, 22, 30)))
		self.assertFalse(rules.is_learning_time(dt.datetime(2026, 12, 7, 21, 30)))

	def test_stale_claim_cutoff(self):
		now = dt.datetime(2026, 12, 7, 10, 0)
		self.assertEqual(rules.stale_before(now, 15), dt.datetime(2026, 12, 7, 9, 45))
		self.assertEqual(rules.stale_before(now, 0), dt.datetime(2026, 12, 7, 9, 45))  # unset -> 15


class TestRulesFile(unittest.TestCase):
	def test_name_matches_what_the_10am_report_looks_for(self):
		name = rules.rules_file_name(dt.date(2026, 12, 7))
		self.assertEqual(name, "capture_reader_rules_2026-12-07.md")
		self.assertTrue(name.startswith("capture_reader_rules"))

	def test_overnight_changes_come_first(self):
		md = rules.rules_markdown(dt.date(2026, 12, 7), ["New rule"], ["Old rule", "New rule"], "One fix seen twice.")
		self.assertLess(md.index("Added overnight (1)"), md.index("All rules the reader follows (2)"))
		self.assertIn("- New rule", md)
		self.assertIn("One fix seen twice.", md)

	def test_quiet_night_still_makes_a_file(self):
		md = rules.rules_markdown(dt.date(2026, 12, 7), [], [])
		self.assertIn("Nothing new last night.", md)
		self.assertIn("No rules yet.", md)


try:
	from production_log.capture_reader import learn
except ImportError:  # anthropic / Pillow / requests not installed here
	learn = None


@unittest.skipIf(learn is None, "needs anthropic, Pillow and requests")
class TestLessons(unittest.TestCase):
	def test_note_lines_skip_the_header(self):
		content = learn.HEADER + "<p>Ruling sheets: Bone is Bonnie.</p><p>Folding: 'Mo' is Moses.</p>"
		self.assertEqual(learn.lessons_in(content), ["Ruling sheets: Bone is Bonnie.", "Folding: 'Mo' is Moses."])

	def test_new_lessons_are_stamped(self):
		got = learn.lesson_paras([{"rule": "R ", "times_seen": "3", "example": "ex", "applies_to": "Ruling"}], dt.date(2026, 12, 7))
		self.assertEqual(got, ["R (learned 07-12 from 3 correction(s); e.g. ex)"])

	def test_server_signs_its_readings(self):
		from production_log.capture_reader import reader

		self.assertEqual(reader.READER_NAME, "reader.py")  # jobs.use_settings() sets "server"
		self.assertEqual(reader.LAST_DRY, [])



def reading(name, target, **kw):
	r = {"name": name, "target": target, "status": "Pending", "confidence": "High", "doubts": "", "result": "",
		 "production_date": "2026-12-07", "shift": "Day Shift", "capture": "PCAP-1", "data": {"name": "Matha", "qty": "100"}}
	r.update(kw)
	return r


OK_PLAN = {"errors": [], "warnings": ["FOLD TOP-UP 10: not enough folds posted."], "docs": [1]}


class TestAutoApprove(unittest.TestCase):
	def why(self, r, read="Read", plan=OK_PLAN, machines=("Slotter",)):
		return rules.why_not_auto(r, read, plan, machines)

	def test_clean_book_line_goes_through_even_with_a_top_up(self):
		self.assertEqual(self.why(reading("A", "eb_folding")), "")

	def test_ruling_never(self):
		self.assertIn("ruling", self.why(reading("A", "ruling")))

	def test_reader_unsure_or_doubt_waits(self):
		self.assertEqual(self.why(reading("A", "eb_folding", confidence="Low")), "reader unsure")
		self.assertEqual(self.why(reading("A", "eb_folding", doubts="qty 140 or 1440.")), "reader doubt")

	def test_medium_confidence_without_doubt_goes_through(self):
		self.assertEqual(self.why(reading("A", "eb_folding", confidence="Medium")), "")

	def test_possible_repeat_and_hold_wait(self):
		self.assertTrue(self.why(reading("A", "eb_folding", result="Likely repeat of PCR-1")))
		self.assertTrue(self.why(reading("A", "eb_folding", result="Changed since approval: qty")))
		self.assertEqual(self.why(reading("A", "eb_folding", data={"_hold": "1"})), "on hold")

	def test_stock_check(self):
		r = reading("A", "eb_packing")
		self.assertEqual(self.why(r, plan=None), "stock check not run")
		self.assertEqual(self.why(r, plan={"errors": ["Size must be A4 or A5."]}), "stock check fails")
		self.assertEqual(self.why(r, plan={"errors": [], "dup": "MAT-STE-1"}), "already posted")
		self.assertEqual(self.why(r, plan={"errors": [], "warnings": ["New item X is created when this posts."]}), "would create a new item")

	def test_sheet_still_reading(self):
		self.assertEqual(self.why(reading("A", "other"), read="Reading"), "sheet still being read")

	def test_floor_needs_machine_customer_job(self):
		good = {"machine": "slotter", "customer": "Addcare", "job": "Velvex", "actual_qty": "500"}
		self.assertEqual(self.why(reading("A", "floor", data=good)), "")
		self.assertEqual(self.why(reading("A", "floor", data=dict(good, machine="Unknown"))), "no machine")
		self.assertEqual(self.why(reading("A", "floor", data=dict(good, job=""))), "no customer or job")

	def test_pick_in_stage_order(self):
		caps = [{"read_status": "Read", "readings": [reading("P1", "eb_packing"), reading("O1", "other"), reading("F1", "eb_folding"),
													 reading("R1", "ruling"), reading("X1", "eb_printing", status="Approved"), reading("PR", "eb_printing")]}]
		plans = {n: OK_PLAN for n in ("P1", "F1", "PR")}
		self.assertEqual([r["name"] for r in rules.auto_pick(caps, plans, [])], ["PR", "F1", "P1", "O1"])

	def test_eb_row_matches_the_scanned_sheets_page(self):
		row = rules.eb_row(reading("A", "eb_inserts", data={"name": "Esther", "brand": "NP", "size": "A4", "pages": "64", "ruling": "SL", "qty": "193", "school": "1"}))
		self.assertEqual((row["tab"], row["name"], row["qty"], row["school"], row["from"], row["date"]), ("inserts", "Esther", "193", 1, "M", "2026-12-07"))


class TestDoubtsOnlyForFigures(unittest.TestCase):
	def setUp(self):
		try:
			from production_log.capture_reader import reader
		except ImportError:
			self.skipTest("needs anthropic, Pillow and requests")
		self.R = reader

	def row(self, **kw):
		r = {k: "" for k in self.R.READ_SCHEMA["properties"]["rows"]["items"]["required"]}
		r.update({"target": "eb_folding", "date": "2026-12-07", "shift": "Day Shift", "confidence": "High", "qty": "100", "brand": "NP"})
		r.update(kw)
		return r

	def test_read_notes_stay_out_of_doubts(self):
		got = self.R.tidy(self.row(read_notes="Shift from the heading"), "/p.jpg", 1, {"date": "2026-12-07", "shift": "Day Shift", "station": "Folding / Inserts / Packing"}, "2026-12-01")
		self.assertEqual(got["doubts"], "")
		self.assertEqual(got["data"]["_notes"], "Shift from the heading.")

	def test_cm_to_mm_is_a_note_not_a_doubt(self):
		got = self.R.tidy(self.row(target="ruling", cut_size_mm="86", doubts="reel 818 or 816"), "/p.jpg", 1, {"date": "2026-12-07", "shift": "Day Shift", "station": "Ruling"}, "2026-12-01")
		self.assertEqual(got["data"]["cut_size_mm"], "860")
		self.assertEqual(got["doubts"], "reel 818 or 816.")
		self.assertIn("filed as 860 mm", got["data"]["_notes"])

	def test_book_ruling_codes_tidied(self):
		cap = {"date": "2026-12-07", "shift": "Day Shift", "station": "Folding / Inserts / Packing"}
		for written, want in (("S/L", "SL"), ("S/Q", "SQ"), ("sp", "SQ"), ("SL", "SL")):
			self.assertEqual(self.R.tidy(self.row(target="eb_packing", ruling=written), "/p.jpg", 1, cap, "2026-12-01")["data"]["ruling"], want)

	def test_page_owner_fills_names_as_a_note(self):
		rows = [{"target": "eb_folding", "data": {}, "doubts": ""}]
		self.R.owner(rows, "Matha")
		self.assertEqual(rows[0]["doubts"], "")
		self.assertIn("top of the page", rows[0]["data"]["_notes"])


if __name__ == "__main__":
	unittest.main()
