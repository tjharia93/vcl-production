"""Runs the Server Script body against an in-memory fake of frappe.

python3 -m unittest docs/transitional/capture_report/test_daily_capture_report.py
"""
import datetime as dt
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "daily_capture_report.server_script.py")).read()


class D(dict):
    __getattr__ = dict.get


def getdate(d):
    if isinstance(d, dt.date):
        return d
    return dt.date.fromisoformat(str(d)[:10])


class Utils:
    def __init__(self, today):
        self.t = today

    def today(self):
        return self.t

    getdate = staticmethod(getdate)

    @staticmethod
    def add_days(d, n):
        return getdate(d) + dt.timedelta(days=n)


class Db:
    def __init__(self, service_user=None):
        self.service_user = service_user

    def get_single_value(self, doctype, field):
        return self.service_user if (doctype, field) == ("Capture Reader Settings", "service_user") else None


class Fake:
    def __init__(self, caps, rds, today, form=None, service_user=None):
        self.caps, self.rds = caps, rds
        self.db = Db(service_user)
        self.utils = Utils(today)
        self.form_dict = D(form or {})
        self.response = {}
        self.sent = []

    files = []

    def get_all(self, doctype, filters=None, fields=None, limit_page_length=None, order_by=None):
        if doctype == "File":
            return list(self.files)
        if doctype == "Daily Production Capture":
            since = getdate(filters["date"][1])
            return [c for c in self.caps if getdate(c.date) >= since]
        return list(self.rds)

    def sendmail(self, **kw):
        self.sent.append(kw)


def cap(name, date, station, shift="Day Shift", read="Read"):
    return D(name=name, date=date, station=station, shift=shift, read_status=read, creation=date)


def rd(capture, status, pdate=None, summary="line", result=None, approved_on=None, name=None, by=None):
    if result is None:
        result = "MAT-STE-1" if status == "Approved" else ""
    return D(name=name or capture + status, capture=capture, status=status, target="floor", production_date=pdate,
             shift="Day Shift", summary=summary, result=result, approved_on=approved_on,
             approved_by=(by or "tanuj") if approved_on else None, photo_no=1)


def run(fake, mode="scheduler", attach=False):
    src = SRC.replace('MODE = "scheduler"', 'MODE = "%s"' % mode)
    if attach:
        src = src.replace("ATTACH_RULES = False", "ATTACH_RULES = True")
    exec(compile(src, "script", "exec"), {"frappe": fake})
    return fake


CAPS = [
    cap("C1", "2026-12-05", "Carton"),
    cap("C2", "2026-12-05", "Offset · Miller"),
    cap("C3", "2026-12-05", "Offset · Solna", read=""),
    cap("C4", "2026-12-04", "Ruling", shift="Night Shift"),
]
RDS = [
    rd("C1", "Approved", "2026-12-05", "Slotting 400 pcs"),
    rd("C1", "Pending", "2026-12-05"),
    rd("C2", "Rejected", "2026-12-05"),
    rd("C4", "Pending", "2026-12-04"),
    rd("C4", "Duplicate", "2026-12-04"),
]


class TestReport(unittest.TestCase):
    def test_monday_covers_saturday(self):
        f = run(Fake(CAPS, RDS, "2026-12-07"))
        self.assertEqual(len(f.sent), 1)
        self.assertIn("Sat 05 Dec", f.sent[0]["subject"])
        self.assertIn("1 approved, 1 pending", f.sent[0]["subject"])

    def test_missing_areas_and_unread(self):
        f = run(Fake(CAPS, RDS, "2026-12-07"), mode="api")
        rep = f.response["message"]
        self.assertEqual(rep["day"], "2026-12-05")
        self.assertNotIn("Carton", rep["missing"])
        self.assertNotIn("Offset", rep["missing"])
        self.assertIn("Ruling", rep["missing"])
        self.assertEqual(len(rep["missing"]), 9)
        self.assertEqual(rep["pending_total"], 2)
        self.assertIn("not read yet", rep["html"])
        self.assertIn("Slotting 400 pcs", rep["html"])
        self.assertEqual(f.sent, [])

    def test_sunday_with_uploads_counts(self):
        caps = CAPS + [cap("C9", "2026-12-06", "Label")]
        f = run(Fake(caps, RDS, "2026-12-07"), mode="api")
        self.assertEqual(f.response["message"]["day"], "2026-12-06")

    def test_tuesday_covers_monday(self):
        f = run(Fake(CAPS, RDS, "2026-12-08"), mode="api")
        rep = f.response["message"]
        self.assertEqual(rep["day"], "2026-12-07")
        self.assertEqual(len(rep["missing"]), 11)

    def test_rules_attachment_off_by_default(self):
        f = Fake(CAPS, RDS, "2026-12-07")
        f.files = [D(name="F1", file_name="capture_reader_rules_2026-12-06.md", creation="2026-12-06 22:31:00")]
        run(f)
        self.assertEqual(f.sent[0]["attachments"], [])

    def test_rules_attachment_when_on(self):
        f = Fake(CAPS, RDS, "2026-12-07")
        f.files = [D(name="F1", file_name="capture_reader_rules_2026-12-06.md", creation="2026-12-06 22:31:00")]
        run(f, attach=True)
        self.assertEqual(f.sent[0]["attachments"], [{"fid": "F1"}])
        self.assertIn("capture_reader_rules_2026-12-06.md", f.sent[0]["message"])

    def test_rules_attachment_on_but_no_file(self):
        f = run(Fake(CAPS, RDS, "2026-12-07"), attach=True)
        self.assertEqual(f.sent[0]["attachments"], [])

    def test_production_read_shows_approved_and_pending_not_rejected(self):
        rds = RDS + [rd("C1", "Pending", "2026-12-05", "Creasing 1000 pcs"),
                     rd("C2", "Rejected", "2026-12-05", "Wrong line 99")]
        html = run(Fake(CAPS, rds, "2026-12-07"), mode="api").response["message"]["html"]
        i = html.index("Production read from the sheets")
        j = html.index("Not uploaded for")
        part = html[i:j]
        self.assertIn("Slotting 400 pcs", part)
        self.assertIn("MAT-STE-1", part)
        self.assertIn("Creasing 1000 pcs", part)
        self.assertIn("pending</span>", part)
        self.assertNotIn("Wrong line 99", part)

    def test_overrides_in_window(self):
        rds = RDS + [
            rd("C1", "Approved", "2026-12-05", "Inserts 1260", name="PCR-1",
               result="OVERRIDE: Cover top-up 1,260 x COVER via MAT-STE-2026-00980", approved_on="2026-12-07 07:18:00.5"),
            rd("C1", "Approved", "2026-12-05", "Inserts old", name="PCR-OLD",
               result="OVERRIDE: old one", approved_on="2026-12-06 09:59:00"),
            rd("C1", "Approved", "2026-12-04", "Plain", name="PCR-2", approved_on="2026-12-07 07:20:00"),
        ]
        f = run(Fake(CAPS, rds, "2026-12-07"), mode="api")
        rep = f.response["message"]
        self.assertEqual(rep["overrides"], ["PCR-1"])
        self.assertIn("Cover top-up 1,260 x COVER via MAT-STE-2026-00980", rep["html"])
        self.assertIn("1 overrides", rep["subject"])

    def test_no_overrides_section_when_none(self):
        rep = run(Fake(CAPS, RDS, "2026-12-07"), mode="api").response["message"]
        self.assertNotIn("Overrides since", rep["html"])
        self.assertNotIn("overrides", rep["subject"])

    def test_auto_approved_listed(self):
        rds = RDS + [
            rd("C1", "Approved", "2026-12-05", "Folding A4 120 SL 1390", name="PCR-A1", result="Posted MAT-STE-2026-01100",
               approved_on="2026-12-07 08:15:00", by="capture.reader@vimit.com"),
            rd("C1", "Approved", "2026-12-05", "By hand", name="PCR-H1", approved_on="2026-12-07 08:20:00"),
            rd("C1", "Approved", "2026-12-04", "Old auto", name="PCR-A0", approved_on="2026-12-05 11:00:00", by="capture.reader@vimit.com"),
        ]
        rep = run(Fake(CAPS, rds, "2026-12-07"), mode="api").response["message"]
        self.assertEqual(rep["auto_approved"], ["PCR-A1"])
        self.assertIn("Approved automatically since the last report: 1", rep["html"])
        self.assertIn("Folding A4 120 SL 1390", rep["html"])
        self.assertIn("1 auto-approved", rep["subject"])

    def test_auto_user_from_settings(self):
        rds = RDS + [rd("C1", "Approved", "2026-12-05", "x", name="PCR-A2", approved_on="2026-12-07 08:15:00", by="svc@vimit.com")]
        rep = run(Fake(CAPS, rds, "2026-12-07", service_user="svc@vimit.com"), mode="api").response["message"]
        self.assertEqual(rep["auto_approved"], ["PCR-A2"])

    def test_no_auto_section_when_none(self):
        rep = run(Fake(CAPS, RDS, "2026-12-07"), mode="api").response["message"]
        self.assertNotIn("Approved automatically", rep["html"])

    def test_html_escaped(self):
        rds = RDS + [rd("C1", "Approved", "2026-12-05", "<script>x</script>")]
        f = run(Fake(CAPS, rds, "2026-12-07"), mode="api")
        self.assertNotIn("<script>", f.response["message"]["html"])

    def test_restricted_python_compiles(self):
        try:
            from RestrictedPython import compile_restricted
        except ImportError:
            self.skipTest("RestrictedPython not installed")
        code = compile_restricted(SRC, "<serverscript>", "exec")

        def names(co):
            out = set(co.co_names)
            for c in co.co_consts:
                if hasattr(c, "co_names"):
                    out |= names(c)
            return out

        # Frappe's safe_exec does not provide this guard: tuple unpacking of a call fails live.
        self.assertNotIn("_unpack_sequence_", names(code))
        # strftime imports inside safe_exec and fails with KeyError: '__import__'.
        self.assertNotIn("strftime", names(code))
        # Builtins missing from Frappe's safe_exec that have bitten this script.
        self.assertNotIn("reversed", names(code))
        self.assertNotIn("_apply_", names(code))


if __name__ == "__main__":
    unittest.main()
