"""Carton Day Sheet checks that need no bench and no site:

    python3 -m unittest production_log.production_floor.tests.test_carton_sheet
"""
import ast
import datetime
import importlib.util
import pathlib
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("build_carton_sheet", ROOT / "scripts" / "transitional" / "build_carton_sheet.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class Refused(Exception):
	pass


def throw(message):
	raise Refused(message)


def seconds(a, b):
	read = datetime.datetime.fromisoformat
	return (read(a) - read(b)).total_seconds()


FAKE = types.SimpleNamespace(
	throw=throw,
	utils=types.SimpleNamespace(flt=lambda v, p=None: float(v or 0), cint=lambda v: int(v or 0), time_diff_in_seconds=seconds, formatdate=lambda d, f: str(d)),
)


def row(**k):
	base = dict(name="r1", workstation="Printing", job="JC", job_label="A", status="Planned", plan_qty=0, good_qty=0, waste_qty=0, start_time=None, end_time=None)
	return types.SimpleNamespace(**dict(base, **k))


def stop(**k):
	return types.SimpleNamespace(**dict(dict(run="r1", workstation="Printing", stop_from=None, stop_to=None, minutes=0), **k))


def validated(runs, stops=(), is_test=0):
	doc = types.SimpleNamespace(is_test=is_test, sheet_date="2026-12-28", shift="Day", runs=runs, stops=list(stops))
	exec(builder.build()["validate.py"], {"frappe": FAKE, "doc": doc})
	return doc


class TestLiveScripts(unittest.TestCase):
	def test_nothing_the_live_sandbox_refuses(self):
		for name in ("api.py", "validate.py", "key.py"):
			for node in ast.walk(ast.parse(builder.build()[name])):
				self.assertNotIsInstance(node, (ast.Import, ast.ImportFrom), name)
				if isinstance(node, ast.Name):
					self.assertFalse(node.id.startswith("_") or node.id == "printed", (name, node.id))
				if isinstance(node, ast.Attribute):
					self.assertFalse(node.attr.startswith("_") or node.attr in ("format", "format_map"), (name, node.attr))
				if isinstance(node, ast.AugAssign):
					self.assertIsInstance(node.target, ast.Name, name)

	def test_screens_call_the_live_method(self):
		for name in ("form.js", "list.js"):
			self.assertIn("vcl_carton_sheet", builder.build()[name])
			self.assertNotIn("production_log.production_floor", builder.build()[name])


class TestValidate(unittest.TestCase):
	def test_run_time_leaves_out_stops(self):
		r = row(status="Done", start_time="2026-12-28 08:00:00", end_time="2026-12-28 10:00:00")
		doc = validated([r], [stop(stop_from="2026-12-28 08:30:00", stop_to="2026-12-28 08:50:00")])
		self.assertEqual((r.run_minutes, r.stop_minutes, doc.progress), (100, 20, "1 of 1 finished"))

	def test_running_job_has_no_run_time_yet(self):
		r = row(status="Running", start_time="2026-12-28 08:00:00")
		validated([r])
		self.assertEqual(r.run_minutes, 0)

	def test_times_out_of_order_are_refused(self):
		with self.assertRaises(Refused):
			validated([row(start_time="2026-12-28 10:00:00", end_time="2026-12-28 09:00:00")])
		with self.assertRaises(Refused):
			validated([row()], [stop(stop_from="2026-12-28 10:00:00", stop_to="2026-12-28 09:00:00")])

	def test_negative_quantity_is_refused(self):
		with self.assertRaises(Refused):
			validated([row(good_qty=-1)])


if __name__ == "__main__":
	unittest.main()
