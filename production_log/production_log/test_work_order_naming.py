import unittest

from production_log.production_log.work_order_naming import series_for


class SeriesFor(unittest.TestCase):
	def test_departments(self):
		self.assertEqual(series_for(["Cartons", "Packaging"]), "CTN-WO-.YYYY.-")
		self.assertEqual(series_for(["3 Ply - Plain Carton", "Packaging"]), "CTN-WO-.YYYY.-")
		self.assertEqual(series_for(["Computer Paper Plain", "Computer Paper"]), "CP-WO-.YYYY.-")
		self.assertEqual(series_for(["KEBS LABEL", "LABELS"]), "LBL-WO-.YYYY.-")
		self.assertEqual(series_for(["ETR Printed", "ETR Thermal"]), "ETR-WO-.YYYY.-")

	def test_parent_decides_when_child_is_unnamed(self):
		self.assertEqual(series_for(["Special Job", "LABELS"]), "LBL-WO-.YYYY.-")

	def test_unknown_keeps_default(self):
		self.assertEqual(series_for(["Exercise Book", "All Item Groups"]), "MFG-WO-.YYYY.-")
		self.assertEqual(series_for([]), "MFG-WO-.YYYY.-")


if __name__ == "__main__":
	unittest.main()
