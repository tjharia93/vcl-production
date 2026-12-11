import sys
import types
import unittest

if "frappe" not in sys.modules:
	stub = types.ModuleType("frappe")
	stub._ = lambda s: s
	sys.modules["frappe"] = stub

from production_log.job_card_tracking.item_customer_lock import foreign_lines


class ForeignLines(unittest.TestCase):
	OWNERS = {"PEGLER CTN": "PEGLER PAINTS LTD"}

	def test_own_customer_passes(self):
		self.assertEqual(foreign_lines("PEGLER PAINTS LTD", [(1, "PEGLER CTN")], self.OWNERS), [])

	def test_other_customer_refused(self):
		self.assertEqual(foreign_lines("ACME", [(1, "X"), (2, "PEGLER CTN")], self.OWNERS),
		                 [(2, "PEGLER CTN", "PEGLER PAINTS LTD")])

	def test_unlocked_items_pass(self):
		self.assertEqual(foreign_lines("ACME", [(1, "X"), (2, "Y")], self.OWNERS), [])


if __name__ == "__main__":
	unittest.main()
