import unittest

from production_log.job_card_tracking.die_press_rules import press_from_die_number


class TestPressFromDieNumber(unittest.TestCase):
	def test_prefixes(self):
		self.assertEqual(press_from_die_number("KDO-23"), "KDO")
		self.assertEqual(press_from_die_number("PRO-22"), "Profeteer")

	def test_loose_input(self):
		self.assertEqual(press_from_die_number(" kdo 7 "), "KDO")
		self.assertEqual(press_from_die_number("PRO#101"), "Profeteer")

	def test_unknown(self):
		for value in (None, "", "23", "DIE-00028", "KDOX-1", "PROFILE"):
			self.assertIsNone(press_from_die_number(value), value)


if __name__ == "__main__":
	unittest.main()
