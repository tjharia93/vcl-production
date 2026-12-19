"""Unit tests for the printed computer paper item pop-up rules (19/12/2026).

Plain ``unittest``: no bench, no site. The Frappe-bound half
(``printed_cp.create_item``: reading the picked item, inserting the Item and
Item Price) is not covered here.
"""

import unittest

from production_log.job_card_tracking import printed_cp_rules as r


def request(**over):
	req = {
		"form_name": "Delivery Note",
		"colours": ["White", "Pink", "Yellow"],
		"print_colours": 2,
		"numbering": 1,
		"plates": 1,
		"plate_count": "",
		"plate_rate": "2,155.17",
		"price": " 3,275.90 ",
		"notes": "  Perforated at 1\",  2 punch holes ",
	}
	req.update(over)
	return req


class TestParsing(unittest.TestCase):
	def test_parts(self):
		self.assertEqual(r.parse_parts("3 Part"), 3)
		self.assertEqual(r.parse_parts(2), 2)
		self.assertIsNone(r.parse_parts("Part"))
		self.assertIsNone(r.parse_parts(None))

	def test_size(self):
		self.assertEqual(r.normalise_size("9.5x11"), "9.5 x 11")
		self.assertEqual(r.normalise_size(" 9.5 X 11 "), "9.5 x 11")
		self.assertEqual(r.normalise_size("5.5 PSLIP"), "5.5 PSLIP")

	def test_size_and_parts_from_name(self):
		self.assertEqual(
			r.size_and_parts_from_name("Computer Paper Pre-Printed 9.5x11 3 Part"), ("9.5 x 11", 3))
		self.assertEqual(
			r.size_and_parts_from_name("Computer Paper Pre-Printed-9.5 x 11-2 Part"), ("9.5 x 11", 2))
		self.assertEqual(r.size_and_parts_from_name("Something else"), (None, None))

	def test_amount(self):
		self.assertEqual(r.parse_amount("3,275.90"), 3275.9)
		self.assertEqual(r.parse_amount(" 3 275.9 "), 3275.9)
		self.assertEqual(r.parse_amount("KES 100"), 100.0)
		self.assertIsNone(r.parse_amount(""))
		with self.assertRaises(r.RuleError):
			r.parse_amount("abc")


class TestItemCode(unittest.TestCase):
	def test_shape(self):
		self.assertEqual(
			r.item_code("UNISCOPE", " Delivery  Note ", "9.5x11", 3, ["White", "Pink", "Yellow"]),
			"UNISCOPE - Delivery Note - 9.5 x 11 - 3 Part - WPY")

	def test_long_form_name_is_cut_to_140(self):
		code = r.item_code("UNISCOPE", "X" * 300, "9.5 x 11", 2, ["White", "Pink"])
		self.assertEqual(len(code), 140)
		self.assertTrue(code.endswith(" - 9.5 x 11 - 2 Part - WP"))


class TestValidate(unittest.TestCase):
	def test_clean(self):
		out = r.validate_request(request(), 3)
		self.assertEqual(out["colours"], ["White", "Pink", "Yellow"])
		self.assertEqual(out["print_colours"], 2)
		self.assertEqual(out["plate_count"], 2)  # defaults to print colours
		self.assertEqual(out["plate_rate"], 2155.17)
		self.assertEqual(out["price"], 3275.9)
		self.assertEqual(out["notes"], 'Perforated at 1", 2 punch holes')
		self.assertTrue(out["numbering"])

	def test_colour_case_is_loose(self):
		out = r.validate_request(request(colours=["white", " PINK ", "yellow"]), 3)
		self.assertEqual(out["colours"], ["White", "Pink", "Yellow"])

	def test_refusals(self):
		for over, parts in [
			({"form_name": "  "}, 3),
			({"colours": ["White", "Pink"]}, 3),
			({"colours": ["White", "Pink", "Orange"]}, 3),
			({"print_colours": 0}, 3),
			({"print_colours": "two"}, 3),
			({"plate_count": "0"}, 3),
			({"price": "-5"}, 3),
			({}, 5),
		]:
			with self.subTest(over=over, parts=parts), self.assertRaises(r.RuleError):
				r.validate_request(request(**over), parts)

	def test_no_plates(self):
		out = r.validate_request(request(plates=0, plate_count="x"), 3)
		self.assertEqual(out["plate_count"], 0)
		self.assertIsNone(out["plate_rate"])


class TestSpecValues(unittest.TestCase):
	def test_three_part(self):
		v = r.production_spec_values(3, ["White", "Pink", "Yellow"], "9.5 x 11")
		self.assertEqual(v["cp_colour_code"], "WPY")
		self.assertEqual(v["cp_sets_per_carton"], 400)
		self.assertEqual(
			[v["cp_part_1_sheet"], v["cp_part_2_sheet"], v["cp_part_3_sheet"]], ["CB", "CFB", "CF"])
		self.assertEqual([v["cp_part_1_gsm"], v["cp_part_2_gsm"], v["cp_part_3_gsm"]], [55, 50, 55])
		self.assertEqual(v["cp_part_2_colour"], "Pink")

	def test_one_part_bond_has_no_gsm_and_payslip_no_pack(self):
		v = r.production_spec_values(1, ["White"], "5.5 PSLIP")
		self.assertEqual(v["cp_part_1_sheet"], "Bond")
		self.assertNotIn("cp_part_1_gsm", v)
		self.assertNotIn("cp_sets_per_carton", v)

	def test_description(self):
		req = r.validate_request(request(), 3)
		text = r.description(req, "9.5x11", 3)
		self.assertIn("Delivery Note, 9.5 x 11 x 3 part (WPY)", text)
		self.assertIn("Print colours: 2. Numbering: yes.", text)
		self.assertIn("Notes: Perforated", text)


if __name__ == "__main__":
	unittest.main()
