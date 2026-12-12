import unittest

from production_log.job_card_tracking import item_carton_blank as icb


class FakeDoc(dict):
	def __getattr__(self, k):
		try:
			return self[k]
		except KeyError:
			raise AttributeError(k)

	def __setattr__(self, k, v):
		self[k] = v


def item(**kw):
	base = {"item_group": "Cartons", "ctn_carton_type": "2 Flap RSC", "ctn_ply": "3",
	        "ctn_length_mm": 365, "ctn_width_mm": 365, "ctn_height_mm": 205,
	        "ctn_blank_length_mm": 0, "ctn_blank_width_mm": 0}
	base.update(kw)
	return FakeDoc(base)


class BlankSize(unittest.TestCase):
	def test_two_flap_rsc_pegler(self):
		# flap (365+6)//2 = 185; 185+205+185 = 575; 2*365+2*365+30 = 1490
		self.assertEqual(icb.blank_size(item()), (1490, 575))

	def test_one_flap_rsc(self):
		self.assertEqual(icb.blank_size(item(ctn_carton_type="1 Flap RSC", ctn_length_mm=300,
		                                     ctn_width_mm=260, ctn_height_mm=152)), (1150, 285))

	def test_tray(self):
		self.assertEqual(icb.blank_size(item(ctn_carton_type="Tray", ctn_length_mm=315,
		                                     ctn_width_mm=280, ctn_height_mm=155)), (625, 590))

	def test_die_cut_and_missing_give_zero(self):
		self.assertEqual(icb.blank_size(item(ctn_carton_type="Die Cut")), (0, 0))
		self.assertEqual(icb.blank_size(item(ctn_carton_type="")), (0, 0))
		self.assertEqual(icb.blank_size(item(ctn_height_mm=0)), (0, 0))

	def test_hook_overwrites_typed_values(self):
		d = item(ctn_blank_length_mm=999, ctn_blank_width_mm=111)
		icb.set_blank_size(d)
		self.assertEqual((d.ctn_blank_length_mm, d.ctn_blank_width_mm), (1490, 575))

	def test_hook_ignores_non_carton_items(self):
		d = item(item_group="Computer Paper", ctn_blank_length_mm=5)
		icb.set_blank_size(d)
		self.assertEqual(d.ctn_blank_length_mm, 5)



class DieCutKeepsTypedBlank(unittest.TestCase):
	def test_die_cut_without_die_keeps_typed_values(self):
		doc = item(ctn_carton_type="Die Cut", ctn_blank_length_mm=580, ctn_blank_width_mm=430)
		icb.set_blank_size(doc)
		self.assertEqual((doc.ctn_blank_length_mm, doc.ctn_blank_width_mm), (580, 430))



class OpenTopAuto(unittest.TestCase):
	def test_cp_bottom_picks_one_flap(self):
		# tray 624x584 = 0.3644 m2; 1 flap 1170x305 = 0.3569 m2 -> 1 flap, ~2.1% less
		it = item(ctn_carton_type="Open Top (auto)", ctn_length_mm=300, ctn_width_mm=260, ctn_height_mm=152)
		c = icb.open_top_choice(it)
		self.assertEqual(c["style"], "1 Flap RSC")
		self.assertAlmostEqual(c["saving_pct"], 2.1, places=1)
		self.assertEqual(icb.blank_size(it), (1150, 285))

	def test_shallow_box_picks_tray(self):
		# 400x300x50: tray 520x420 vs 1 flap 1430x203 -> tray smaller
		it = item(ctn_carton_type="Open Top (auto)", ctn_length_mm=400, ctn_width_mm=300, ctn_height_mm=50)
		self.assertEqual(icb.effective_style(it), "Tray")
		self.assertEqual(icb.blank_size(it), (500, 400))

	def test_set_blank_size_records_choice(self):
		doc = item(ctn_carton_type="Open Top (auto)", ctn_length_mm=300, ctn_width_mm=260, ctn_height_mm=152)
		icb.set_blank_size(doc)
		self.assertEqual(doc.ctn_auto_style, "1 Flap RSC")
		self.assertEqual((doc.ctn_blank_length_mm, doc.ctn_blank_width_mm), (1150, 285))



class CartonWeight(unittest.TestCase):
	def layers(self, **kw):
		base = dict(ctn_flute="B", ctn_layer_1_gsm=125, ctn_layer_2_gsm=125, ctn_layer_3_gsm=125)
		base.update(kw)
		return base

	def test_pegler_matches_bom(self):
		# (1490+20) x (575+20) = 0.89845 m2 x 420 g/m2 (125 + 125x1.36 + 125) = 377.3 g; BOM says 0.3774 kg
		doc = item(**self.layers())
		self.assertEqual(icb.board_grammage(doc), 420.0)
		self.assertAlmostEqual(icb.carton_weight_g(doc), 377.3, places=1)

	def test_set_blank_size_fills_weight_per_unit(self):
		doc = item(**self.layers())
		icb.set_blank_size(doc)
		self.assertAlmostEqual(doc.ctn_weight_g, 377.3, places=1)
		self.assertEqual(doc.weight_uom, "Kg")
		self.assertAlmostEqual(doc.weight_per_unit, 0.3773, places=4)

	def test_no_layers_no_weight(self):
		doc = item()
		icb.set_blank_size(doc)
		self.assertEqual(doc.ctn_weight_g, 0)
		self.assertNotIn("weight_per_unit", doc)


if __name__ == "__main__":
	unittest.main()
