"""Repeat check for exercise-book lines in the Server Script "Capture Reader API" (live 18/12/2026), run against an
in-memory fake of frappe.

python3 -m unittest docs/transitional/capture_reader/test_book_repeats.py

Folding and inserting books run across days, so each photo shows the earlier days again. A re-read of an earlier day must be
filed Duplicate even when its shift is read differently or its name is missing (same date, book and figures); a date one day
either side only gets "Likely repeat"; a new day must stay Pending.
"""
import datetime as dt
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "capture_reader_api.server_script.py")).read()
BODY = SRC.split('\nif action == "queue":')[0]


class D(dict):
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v


def getdate(d):
    if isinstance(d, dt.date):
        return d
    return dt.date.fromisoformat(str(d)[:10])


class Utils:
    getdate = staticmethod(getdate)

    @staticmethod
    def add_days(d, n):
        return getdate(d) + dt.timedelta(days=n)

    @staticmethod
    def date_diff(a, b):
        return (getdate(a) - getdate(b)).days

    @staticmethod
    def now():
        return "2026-12-18 10:00:00"


def match(row, f):
    field, op, val = f
    v = row.get(field)
    if op == "=":
        return v == val
    if op == "!=":
        return v != val
    if op == "in":
        return v in val
    if op == "is":
        return bool(v) == (val == "set")
    if op == "between":
        return str(val[0]) <= str(v)[:10] <= str(val[1])
    if op in (">=", "<=", "<", ">"):
        a, b = str(v), str(val)
        return {">=": a >= b, "<=": a <= b, "<": a < b, ">": a > b}[op]
    if op == "like":
        return val.strip("%") in str(v or "")
    raise AssertionError(op)


class Db:
    def __init__(self, fake):
        self.fake = fake

    def set_value(self, doctype, name, values, update_modified=True):
        if doctype == "VCL Capture Reading":
            row = [r for r in self.fake.reads if r["name"] == name][0]
            row.update(values if isinstance(values, dict) else {})


class Doc(D):
    def insert(self, ignore_permissions=False):
        n = len(FRAPPE.reads) + 1
        self["name"] = "PCR-%04d" % n
        self["creation"] = "2026-12-18 10:%02d:00" % n
        FRAPPE.reads.append(D(self))
        return self


class Fake:
    def __init__(self):
        self.reads = []
        self.db = Db(self)
        self.utils = Utils()
        self.response = {}

    def get_all(self, doctype, filters=None, fields=None, limit_page_length=None, order_by=None, pluck=None):
        if doctype != "VCL Capture Reading":
            return []
        fl = filters
        if isinstance(fl, dict):
            fl = [[k, v[0], v[1]] if isinstance(v, list) else [k, "=", v] for k, v in fl.items()]
        out = [D(r) for r in self.reads if all(match(r, f) for f in fl)]
        out.sort(key=lambda r: r["creation"])
        return out

    def get_doc(self, d):
        return Doc(d)

    def throw(self, msg):
        raise Exception(msg)

    def delete_doc(self, *a, **k):
        pass


FRAPPE = None


def load(form):
    global FRAPPE
    FRAPPE = Fake()
    FRAPPE.form_dict = D(form)
    FRAPPE.session = D(user="Administrator")
    g = {"frappe": FRAPPE, "json": json}
    exec(BODY, g)
    return g


def line(name, qty, date, shift="Day Shift", pages=96, ruling="SQ"):
    return {"target": "eb_folding", "date": date, "shift": shift, "photo": "/files/p.jpg",
            "data": {"name": name, "brand": "BP", "size": "A5", "pages": pages, "ruling": ruling, "qty": qty}}


def seed(g, capture, rows, status="Approved", photo="/files/old.jpg", at="2026-12-15 09:00:00"):
    for i, r in enumerate(rows):
        FRAPPE.reads.append(D({"name": capture + "-" + str(i), "capture": capture, "photo": photo, "photo_no": 1, "target": r["target"],
                               "production_date": r["date"], "shift": r["shift"], "data": json.dumps(r["data"]), "status": status,
                               "result": "", "creation": at}))


def submit(g, capture, rows):
    g["capture_row"] = lambda name: D(name=capture, date="2026-12-17", shift="Day Shift", station="Folding / Inserts / Packing")
    g["args"]["capture"] = capture
    g["args"]["rows"] = json.dumps(rows)
    g["posted_twin"] = lambda *a: ""
    res = g["do_submit"]()
    return {r["name"]: r for r in FRAPPE.reads if r["capture"] == capture}, res


class BookRepeats(unittest.TestCase):
    def statuses(self, got):
        return [got[n]["status"] for n in sorted(got)]

    def test_shift_read_differently_is_duplicate(self):
        # Mary's Friday was read Day before; the new photo reads it as Night
        g = load({})
        seed(g, "CAP-A", [line("Mary Mutindi", 1200, "2026-12-11")])
        got, _ = submit(g, "CAP-B", [line("Mary Mutindi", 1200, "2026-12-11", "Night Shift"), line("Mary Mutindi", 1000, "2026-12-13")])
        self.assertEqual(self.statuses(got), ["Duplicate", "Pending"])
        first = got[sorted(got)[0]]["result"]
        self.assertTrue(first.startswith("Already captured as CAP-A-0"))
        self.assertIn("different shift or no name", first)

    def test_blank_name_is_duplicate(self):
        # some of Matha's lines come back with no name
        g = load({})
        seed(g, "CAP-A", [line("Matha", 900, "2026-12-12", "Night Shift")])
        got, _ = submit(g, "CAP-B", [line("", 900, "2026-12-12", "Night Shift")])
        self.assertEqual(self.statuses(got), ["Duplicate"])

    def test_other_worker_same_figures_is_not_a_repeat(self):
        # Mary and Jacinta often write the same figures: both named, so both stay
        g = load({})
        seed(g, "CAP-A", [line("Mary Mutindi", 1200, "2026-12-11")])
        got, _ = submit(g, "CAP-B", [line("Jacinta Kambua", 1200, "2026-12-11")])
        self.assertEqual(self.statuses(got), ["Pending"])

    def test_other_book_or_figures_is_not_a_repeat(self):
        g = load({})
        seed(g, "CAP-A", [line("Joyce", 1000, "2026-12-11")])
        got, _ = submit(g, "CAP-B", [line("Joyce", 1000, "2026-12-11", pages=48), line("Joyce", 1100, "2026-12-11", "Night Shift")])
        self.assertEqual(self.statuses(got), ["Pending", "Pending"])
        # a different shift with different figures is separate work, never "Changed since approval"
        self.assertFalse(any(str(got[n]["result"]).startswith("Changed") for n in got))

    def test_one_day_off_waits_as_likely_repeat(self):
        # Mary did 1,100 of 200pg on both 11 and 17: real repeats happen, so a date off is never filed by itself
        g = load({})
        seed(g, "CAP-A", [line("Peris", 1100, "2026-12-11")])
        got, _ = submit(g, "CAP-B", [line("Peris", 1100, "2026-12-12"), line("Peris", 1100, "2026-12-14")])
        rows = [got[n] for n in sorted(got)]
        self.assertEqual([r["status"] for r in rows], ["Pending", "Pending"])
        self.assertTrue(rows[0]["result"].startswith("Likely repeat of CAP-A-0"))
        self.assertEqual(rows[1]["result"], "")

    def test_same_shift_and_name_still_duplicate(self):
        g = load({})
        seed(g, "CAP-A", [line("Regina Ndulu", 1000, "2026-12-16")])
        got, _ = submit(g, "CAP-B", [line("Regina Ndulu", 1000, "2026-12-16")])
        rows = [got[n] for n in sorted(got)]
        self.assertEqual(rows[0]["status"], "Duplicate")
        self.assertNotIn("different shift", rows[0]["result"])

    def test_recheck_dry_run_then_apply(self):
        g = load({})
        seed(g, "CAP-A", [line("Mary", 1200, "2026-12-11")])
        seed(g, "CAP-B", [line("Mary", 1200, "2026-12-11", "Night Shift"), line("Mary", 900, "2026-12-12")], status="Pending", at="2026-12-16 09:00:00")
        g["posted_twin"] = lambda *a: ""
        out = g["do_recheck"]()
        self.assertEqual(out["counts"]["duplicate"], 1)
        self.assertTrue(all(r["status"] != "Duplicate" for r in FRAPPE.reads))  # dry run writes nothing
        g["args"]["apply"] = "1"
        g["do_recheck"]()
        b = [r for r in FRAPPE.reads if r["capture"] == "CAP-B"]
        self.assertEqual([r["status"] for r in b], ["Duplicate", "Pending"])


class Sandbox(unittest.TestCase):
    def test_script_passes_restricted_python(self):
        try:
            from RestrictedPython import compile_restricted
        except ImportError:
            self.skipTest("RestrictedPython not installed")
        compile_restricted(SRC, "<server script>", "exec")


if __name__ == "__main__":
    unittest.main()
