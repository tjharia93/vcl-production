"""Book repeat check of the Server Script "Capture Reader API" (18/12/2026), run against an in-memory fake of frappe.

python3 -m unittest docs/transitional/capture_reader/test_book_repeats.py

Folding and inserting books run across days, so each photo shows the earlier days again. A re-read of an earlier day must be
filed Duplicate even when its shift is read differently or its name is missing; a new day must stay Pending.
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
    def test_shift_read_differently_is_duplicate(self):
        # Mary's Friday was read Day before; the new photo reads it as Night
        g = load({})
        seed(g, "CAP-A", [line("Mary Mutindi", 1200, "2026-12-11")])
        got, _ = submit(g, "CAP-B", [line("Mary Mutindi", 1200, "2026-12-11", "Night Shift"), line("Mary Mutindi", 1000, "2026-12-12")])
        st = [got[n]["status"] for n in sorted(got)]
        self.assertEqual(st, ["Duplicate", "Pending"])
        self.assertTrue(got[sorted(got)[0]]["result"].startswith("Already captured as CAP-A-0"))
        self.assertIn("read here as 2026-12-11 Night Shift", got[sorted(got)[0]]["result"])

    def test_blank_name_takes_book_owner(self):
        # some of Matha's lines come back with no name
        g = load({})
        seed(g, "CAP-A", [line("Matha", 800, "2026-12-11", "Night Shift"), line("Matha", 900, "2026-12-12", "Night Shift")])
        got, _ = submit(g, "CAP-B", [line("Matha", 800, "2026-12-11", "Night Shift"), line("", 900, "2026-12-12", "Night Shift"),
                                     line("", 700, "2026-12-13", "Night Shift")])
        rows = [got[n] for n in sorted(got)]
        self.assertEqual([r["status"] for r in rows], ["Duplicate", "Duplicate", "Pending"])
        third = json.loads(rows[2]["data"])
        self.assertEqual(third["name"], "Matha")
        self.assertIn("from the other lines on this photo", third["_notes"])

    def test_spelling_of_worker(self):
        g = load({})
        seed(g, "CAP-A", [line("Martha", 800, "2026-12-11")])
        got, _ = submit(g, "CAP-B", [line("Matha", 800, "2026-12-11")])
        self.assertEqual(list(got.values())[0]["status"], "Duplicate")

    def test_other_worker_same_figures_is_not_a_repeat(self):
        # Mary and Jacinta often write the same figures: different books
        g = load({})
        seed(g, "CAP-A", [line("Mary Mutindi", 1200, "2026-12-11")])
        got, _ = submit(g, "CAP-B", [line("Jacinta Kambua", 1200, "2026-12-11")])
        self.assertEqual(list(got.values())[0]["status"], "Pending")

    def test_same_figures_on_a_new_day_stays_new(self):
        # the earlier Friday line is used once: Saturday with the same book and quantity is new work
        g = load({})
        seed(g, "CAP-A", [line("Joyce", 1000, "2026-12-11")])
        got, _ = submit(g, "CAP-B", [line("Joyce", 1000, "2026-12-11"), line("Joyce", 1000, "2026-12-12")])
        st = [got[n]["status"] for n in sorted(got)]
        self.assertEqual(st, ["Duplicate", "Pending"])

    def test_date_off_waits_as_likely_repeat(self):
        # a date read a day or two off waits with the one-tap set aside; further off is left alone
        g = load({})
        seed(g, "CAP-A", [line("Peris", 1100, "2026-12-11"), line("Peris", 600, "2026-12-11", pages=48)])
        got, _ = submit(g, "CAP-B", [line("Peris", 1100, "2026-12-12"), line("Peris", 600, "2026-12-15", pages=48)])
        rows = [got[n] for n in sorted(got)]
        self.assertEqual([r["status"] for r in rows], ["Pending", "Pending"])
        self.assertTrue(rows[0]["result"].startswith("Likely repeat of CAP-A-0"))
        self.assertEqual(rows[1]["result"], "")

    def test_new_page_with_only_the_new_day_is_not_filed(self):
        # Regina's "Thu 17 new page": Wed 16 is not on it, so Thu 17 must not be filed as Wed 16
        g = load({})
        seed(g, "CAP-A", [line("Regina Ndulu", 1000, "2026-12-16")])
        got, _ = submit(g, "CAP-B", [line("Regina Ndulu", 1000, "2026-12-17")])
        self.assertEqual(list(got.values())[0]["status"], "Pending")

    def test_copies_of_an_old_day_count_once(self):
        # Friday read twice before (once wrongly as Night, never set aside): a new Saturday must still be new
        g = load({})
        seed(g, "CAP-A", [line("Mary", 1200, "2026-12-11")])
        seed(g, "CAP-B", [line("Mary", 1200, "2026-12-11", "Night Shift")], status="Pending", at="2026-12-16 09:00:00")
        got, _ = submit(g, "CAP-C", [line("Mary", 1200, "2026-12-11"), line("Mary", 1200, "2026-12-12")])
        st = [got[n]["status"] for n in sorted(got)]
        self.assertEqual(st, ["Duplicate", "Pending"])

    def test_recheck_dry_run_sets_aside_old_repeats(self):
        g = load({})
        seed(g, "CAP-A", [line("Mary", 1200, "2026-12-11")])
        seed(g, "CAP-B", [line("Mary", 1200, "2026-12-11", "Night Shift"), line("", 900, "2026-12-12")], status="Pending", at="2026-12-16 09:00:00")
        g["posted_twin"] = lambda *a: ""
        out = g["do_recheck"]()
        self.assertEqual(out["counts"]["duplicate"], 1)
        self.assertEqual(out["counts"]["named"], 1)
        self.assertEqual(out["counts"]["likely"], 0)
        self.assertTrue(all(r["status"] != "Duplicate" for r in FRAPPE.reads))  # dry run writes nothing
        g["args"]["apply"] = "1"
        g["do_recheck"]()
        b = [r for r in FRAPPE.reads if r["capture"] == "CAP-B"]
        self.assertEqual([r["status"] for r in b], ["Duplicate", "Pending"])
        self.assertEqual(json.loads(b[1]["data"])["name"], "Mary")


class Sandbox(unittest.TestCase):
    def test_script_passes_restricted_python(self):
        try:
            from RestrictedPython import compile_restricted
        except ImportError:
            self.skipTest("RestrictedPython not installed")
        compile_restricted(SRC, "<server script>", "exec")


if __name__ == "__main__":
    unittest.main()
