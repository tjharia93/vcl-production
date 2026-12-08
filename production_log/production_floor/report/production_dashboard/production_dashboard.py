# Copyright (c) 2026, VCL and contributors
# For license information, please see license.txt

"""Production Dashboard: what the production sheets say was made, for any date range.

Reads the photo-capture data (Daily Production Capture sheets and the VCL Capture Reading lines the
reader took off them), the same data as the 10:00 email. It only reads and stores nothing.
The rules (areas, units, what counts as missing) live in production_floor/capture_dashboard.py.
"""

import frappe
from frappe import _
from frappe.utils import add_days, getdate, today

from production_log.production_floor import capture_dashboard as cd

SHEET = "Daily Production Capture"
LINE = "VCL Capture Reading"
LINE_FIELDS = ["name", "capture", "status", "target", "production_date", "shift", "area", "summary",
               "data", "result", "approved_by", "approved_on"]


def execute(filters=None):
	filters = frappe._dict(filters or {})
	to_date = getdate(filters.get("to_date") or add_days(today(), -1))
	from_date = getdate(filters.get("from_date") or add_days(to_date, -6))
	if from_date > to_date:
		frappe.throw(_("From Date is after To Date."))
	if not (frappe.db.exists("DocType", SHEET) and frappe.db.exists("DocType", LINE)):
		return [], [], _("Photo capture is not set up on this site."), None, None

	sheets, lines = load(from_date, to_date)
	lines = [ln for ln in lines if cd.keep(ln, filters)]
	group_by = filters.get("group_by") or "Area"

	if group_by == "Line":
		columns, data = line_columns(), line_rows(lines)
	else:
		columns, data = group_columns(group_by), cd.group_lines(lines, group_by)

	return columns, data, None, cd.chart(lines, from_date, to_date), cd.summary(lines, sheets, from_date, to_date, getdate(add_days(today(), -1)))


def load(from_date, to_date):
	sheets = frappe.get_all(SHEET, filters={"date": ["between", [from_date, to_date]]},
	                        fields=["name", "date", "shift", "station", "read_status"], limit_page_length=0)
	readings = frappe.get_all(LINE, filters={"production_date": ["between", [from_date, to_date]]},
	                          fields=LINE_FIELDS, limit_page_length=0)
	if sheets:
		# Lines with no production date take their sheet's date.
		readings += frappe.get_all(LINE, filters={"production_date": ["is", "not set"],
		                                          "capture": ["in", [s.name for s in sheets]]},
		                           fields=LINE_FIELDS, limit_page_length=0)
	by_name = {s.name: s for s in sheets}
	other = sorted({r.capture for r in readings if r.capture and r.capture not in by_name})
	if other:
		for s in frappe.get_all(SHEET, filters={"name": ["in", other]},
		                        fields=["name", "date", "shift", "station", "read_status"], limit_page_length=0):
			by_name[s.name] = s
	lines = [cd.to_line(r, by_name.get(r.capture)) for r in readings]
	return sheets, [ln for ln in lines if ln["day"] and from_date <= ln["day"] <= to_date]


def group_columns(group_by):
	return [
		{"label": _(group_by), "fieldname": "group", "fieldtype": "Data", "width": 220},
		{"label": _("Unit"), "fieldname": "unit", "fieldtype": "Data", "width": 80},
		{"label": _("Quantity"), "fieldname": "qty", "fieldtype": "Float", "precision": 2, "width": 110},
		{"label": _("Hours"), "fieldname": "hours", "fieldtype": "Float", "precision": 1, "width": 80},
		{"label": _("Per hour"), "fieldname": "per_hour", "fieldtype": "Float", "precision": 1, "width": 90},
		{"label": _("Lines"), "fieldname": "lines", "fieldtype": "Int", "width": 70},
		{"label": _("Approved"), "fieldname": "approved", "fieldtype": "Int", "width": 90},
		{"label": _("Pending"), "fieldname": "pending", "fieldtype": "Int", "width": 80},
		{"label": _("iPad"), "fieldname": "duplicate", "fieldtype": "Int", "width": 60},
		{"label": _("Rejected"), "fieldname": "rejected", "fieldtype": "Int", "width": 80},
		{"label": _("Overrides"), "fieldname": "overrides", "fieldtype": "Int", "width": 90},
	]


def line_columns():
	return [
		{"label": _("Day"), "fieldname": "day", "fieldtype": "Date", "width": 100},
		{"label": _("Area"), "fieldname": "area", "fieldtype": "Data", "width": 130},
		{"label": _("Station"), "fieldname": "station", "fieldtype": "Data", "width": 150},
		{"label": _("Shift"), "fieldname": "shift", "fieldtype": "Data", "width": 60},
		{"label": _("Stage"), "fieldname": "stage", "fieldtype": "Data", "width": 110},
		{"label": _("Machine"), "fieldname": "machine", "fieldtype": "Data", "width": 110},
		{"label": _("Operator"), "fieldname": "operator", "fieldtype": "Data", "width": 110},
		{"label": _("What was read"), "fieldname": "what", "fieldtype": "Data", "width": 280},
		{"label": _("Quantity"), "fieldname": "qty", "fieldtype": "Float", "precision": 2, "width": 100},
		{"label": _("Unit"), "fieldname": "unit", "fieldtype": "Data", "width": 70},
		{"label": _("Hours"), "fieldname": "hours", "fieldtype": "Float", "precision": 1, "width": 70},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 90},
		{"label": _("Posted as"), "fieldname": "posted_as", "fieldtype": "Data", "width": 160},
		{"label": _("Reading"), "fieldname": "reading", "fieldtype": "Link", "options": LINE, "width": 120},
		{"label": _("Sheet"), "fieldname": "capture", "fieldtype": "Link", "options": SHEET, "width": 120},
	]


def line_rows(lines):
	rows = []
	for ln in sorted(lines, key=lambda x: (x["day"], cd.REPORTING.index(x["area"]) if x["area"] in cd.REPORTING else 99,
	                                      x["station"], x["shift"], x["reading"] or "")):
		row = dict(ln)
		if ln["override"]:
			row["status"] = ln["status"] + " (override)"
		rows.append(row)
	return rows
