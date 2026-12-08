"""Production Dashboard rules. Plain unittest, no bench:
python3 -m unittest discover -s production_log/production_floor/tests -t .
"""

import datetime as dt
import unittest

from production_log.production_floor import production_dashboard_rules as pd

D = dt.date
FG = "Finished Goods - VCL"


def se(station, run="Mary", typ="Manufacture", day="2026-12-05", extra=""):
	rem = (f"Capture v3 · run {run} · confirmed twice by x at 10:00 · Production 05-12-2026 Day Shift · "
	       f"Station {station} · Group Prince|A5|96|SR" + extra)
	return {"name": "MAT-STE-1", "posting_date": day, "stock_entry_type": typ, "remarks": rem}


class TestExerciseBooks(unittest.TestCase):
	def test_packing_counts_books_into_finished_goods(self):
		items = [{"item_code": "INS-X", "qty": 400, "s_warehouse": "Stores - VCL", "t_warehouse": None},
		         {"item_code": "BP-A5", "qty": 400, "s_warehouse": None, "t_warehouse": FG},
		         {"item_code": "CARTON", "qty": 5, "s_warehouse": "Stores - VCL", "t_warehouse": None}]
		e = pd.eb_entry(se("packing"), items, FG)
		self.assertEqual((e["stage"], e["qty"], e["unit"], e["operator"], e["shift"]), ("Packing", 400.0, "books", "Mary", "Day"))
		self.assertEqual((e["area"], e["product"], e["day"]), ("Exercise books", "BP A5 96pg SR", D(2026, 12, 5)))

	def test_inserts_count_the_ins_item(self):
		items = [{"item_code": "FOLD-1", "qty": 9000, "s_warehouse": "S", "t_warehouse": None},
		         {"item_code": "INS-A5-96", "qty": 3000, "s_warehouse": None, "t_warehouse": "S"}]
		self.assertEqual(pd.eb_entry(se("inserts"), items)["qty"], 3000.0)

	def test_covers_take_machine_and_operator(self):
		e = pd.eb_entry(se("covers", run="R1", extra=" · Machine Miller (asset A1) · Operator John"),
		                [{"item_code": "CB", "qty": 5000, "t_warehouse": "S"}])
		self.assertEqual((e["stage"], e["machine"], e["operator"], e["unit"]), ("Cover printing", "Miller", "John", "covers"))

	def test_transfers_top_ups_and_openings_are_not_production(self):
		items = [{"item_code": "X", "qty": 1, "t_warehouse": "S"}]
		self.assertIsNone(pd.eb_entry(se("covers", typ="Material Transfer"), items))
		self.assertIsNone(pd.eb_entry(se("folds", run="FOLD TOP-UP"), items))
		self.assertIsNone(pd.eb_entry(se("folds", run="OPENING"), items))
		self.assertTrue(pd.is_top_up("INSERTS TOP-UP"))

	def test_date_from_remarks_when_posting_date_missing(self):
		s = se("folds", day=None)
		self.assertEqual(pd.eb_entry(s, [{"qty": 10, "t_warehouse": "S"}])["day"], D(2026, 12, 5))


class TestOtherSources(unittest.TestCase):
	def test_ruling_reams_hours_waste(self):
		e = pd.ruling_entry({"name": "RR-1", "production_date": "2026-12-05", "shift": "Night Shift", "machine": "R-1",
		                     "operator": "Peter", "start_time": dt.timedelta(hours=22), "end_time": "02:30:00",
		                     "full_reams": 40, "balance_sheets": 250, "waste_kg": 3.5, "waste_basis": "reel", "stock_entry": ""})
		self.assertEqual((e["qty"], e["unit"], e["hours"], e["waste_kg"], e["shift"], e["posted"]), (40.5, "reams", 4.5, 3.5, "Night", False))

	def test_ruling_waste_without_basis_is_not_counted(self):
		e = pd.ruling_entry({"production_date": "2026-12-05", "sheets_counted": 1000, "waste_kg": 9})
		self.assertEqual((e["qty"], e["waste_kg"]), (2.0, 0.0))

	def test_floor_job(self):
		it = {"parent": "DAY-1", "department": "Carton", "machine": "Slotter", "customer_name": "Bidco", "job_name": "RSC 5 ply",
		      "actual_quantity": 1200, "uom": "pcs", "start_time": dt.datetime(2026, 12, 5, 8), "completed_time": dt.datetime(2026, 12, 5, 11, 30),
		      "notes": "Read from photo. Operator: Daniel. ok"}
		e = pd.floor_entry(it, "2026-12-05")
		self.assertEqual((e["area"], e["qty"], e["hours"], e["operator"], e["product"]), ("Carton", 1200.0, 3.5, "Daniel", "Bidco · RSC 5 ply"))
		self.assertIsNone(pd.floor_entry(dict(it, actual_quantity=0), "2026-12-05"))

	def test_stores_receipt_only_when_received(self):
		r = {"name": "SR-1", "receipt_date": "2026-12-05", "status": "Received", "received_cartons": 48, "machine": "Press 1", "stock_entry": "MAT-STE-9"}
		self.assertEqual(pd.stores_entry(r)["qty"], 48.0)
		self.assertIsNone(pd.stores_entry(dict(r, status="Open")))


class TestTotals(unittest.TestCase):
	def setUp(self):
		self.es = [
			pd.entry(day=D(2026, 12, 5), area="Ruling", stage="Ruling", machine="R-1", qty=40, unit="reams", hours=4),
			pd.entry(day=D(2026, 12, 5), area="Ruling", stage="Ruling", machine="R-1", qty=10, unit="reams"),
			pd.entry(day=D(2026, 12, 4), area="Exercise books", stage="Packing", qty=800, unit="books", operator="Mary"),
			pd.entry(day=D(2026, 12, 4), area="Carton", stage="Machine job", qty=500, unit="pcs", source="floor", hours=2, posted=False),
		]

	def test_rate_uses_only_timed_entries(self):
		r = [g for g in pd.group_entries(self.es, "Machine") if g["group"] == "R-1"][0]
		self.assertEqual((r["qty"], r["hours"], r["per_hour"], r["entries"]), (50.0, 4.0, 10.0, 2))

	def test_not_posted_counted(self):
		r = [g for g in pd.group_entries(self.es, "Area") if g["group"] == "Carton"][0]
		self.assertEqual(r["not_posted"], 1)

	def test_filters(self):
		self.assertEqual(len([e for e in self.es if pd.keep(e, {"area": "Ruling"})]), 2)
		self.assertEqual(len([e for e in self.es if pd.keep(e, {"operator": "mar"})]), 1)

	def test_chart_one_unit_stacked_by_area(self):
		c = pd.chart(self.es, D(2026, 12, 4), D(2026, 12, 5), "reams")
		self.assertEqual(c["data"]["labels"], ["Fri 04 Dec", "Sat 05 Dec"])
		self.assertEqual(c["data"]["datasets"], [{"name": "Ruling", "values": [0, 50.0]}])
		self.assertEqual(pd.chart(self.es, D(2026, 12, 4), D(2026, 12, 5))["title"], "Output per day, reams")

	def test_summary_headlines(self):
		cards = {c["label"]: c["value"] for c in pd.summary(self.es, pending_photo_lines=7, top_ups=2)}
		self.assertEqual(cards["Books packed"], 800)
		self.assertEqual(cards["Reams ruled"], 50)
		self.assertEqual(cards["Machine jobs, pcs"], 500)
		self.assertEqual(cards["Machine hours logged"], 6.0)
		self.assertEqual((cards["Photo lines not approved yet"], cards["Automatic top-ups"]), (7, 2))
		self.assertNotIn("Folds", cards)


if __name__ == "__main__":
	unittest.main()
