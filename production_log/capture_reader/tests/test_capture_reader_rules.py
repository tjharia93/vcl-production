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


if __name__ == "__main__":
	unittest.main()
