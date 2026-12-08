# Copyright (c) 2026, VCL and contributors
# For license information, please see license.txt

"""Production Dashboard: what was actually produced, for any date range.

Reads posted production only: exercise-book Stock Entries ("Capture v3"), ruling runs, machine jobs
on the daily production board, and computer-paper cartons received into stores. It reads and stores
nothing. The rules (what counts, units, totals) live in production_floor/production_dashboard_rules.py.
"""

import frappe
from frappe import _
from frappe.utils import add_days, getdate, today

from production_log.production_floor import production_dashboard_rules as pd

FG = "Finished Goods - VCL"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	to_date = getdate(filters.get("to_date") or add_days(today(), -1))
	from_date = getdate(filters.get("from_date") or add_days(to_date, -6))
	if from_date > to_date:
		frappe.throw(_("From Date is after To Date."))

	entries, top_ups = load(from_date, to_date)
	entries = [e for e in entries if e["day"] and from_date <= e["day"] <= to_date and pd.keep(e, filters)]
	group_by = filters.get("group_by") or "Area"

	if group_by == "Entry":
		columns, data = entry_columns(), entry_rows(entries)
	else:
		columns, data = group_columns(group_by), pd.group_entries(entries, group_by)

	message = None
	if not entries:
		message = _("No posted production in this range.")
	chart = pd.chart(entries, from_date, to_date, filters.get("chart_unit"))
	return columns, data, message, chart, pd.summary(entries, pending_photo_lines(from_date, to_date), top_ups)


def has(doctype):
	return bool(frappe.db.exists("DocType", doctype))


def load(from_date, to_date):
	out, top_ups = [], 0

	# Exercise books: Capture v3 Stock Entries, submitted
	ses = frappe.get_all("Stock Entry",
	                     filters=[["remarks", "like", "Capture v3%"], ["docstatus", "=", 1],
	                              ["posting_date", "between", [from_date, to_date]]],
	                     fields=["name", "posting_date", "stock_entry_type", "remarks"], limit_page_length=0)
	items = {}
	if ses:
		for d in frappe.get_all("Stock Entry Detail", filters={"parent": ["in", [s.name for s in ses]]},
		                        fields=["parent", "item_code", "qty", "s_warehouse", "t_warehouse"], limit_page_length=0):
			items.setdefault(d.parent, []).append(d)
	for s in ses:
		if pd.is_top_up(pd.parse_remarks(s.remarks)["run"]):
			top_ups += 1
		e = pd.eb_entry(s, items.get(s.name), FG)
		if e:
			out.append(e)

	# Ruling runs
	if has("VCL EB Ruling Run"):
		for r in frappe.get_all("VCL EB Ruling Run",
		                        filters=[["production_date", "between", [from_date, to_date]]],
		                        fields=["name", "production_date", "shift", "machine", "operator", "start_time", "end_time",
		                                "output", "ruling", "other_job", "sheets_per_ream", "full_reams", "balance_sheets",
		                                "sheets_counted", "waste_kg", "waste_basis", "stock_entry", "review_status"],
		                        limit_page_length=0):
			if (r.review_status or "") != "Rejected":
				out.append(pd.ruling_entry(r))

	# Machine jobs on the daily production board (not demo days)
	days = {d.name: d.production_date for d in frappe.get_all(
		"VCL Daily Production", filters={"production_date": ["between", [from_date, to_date]], "is_demo": 0},
		fields=["name", "production_date"], limit_page_length=0)}
	if days:
		for it in frappe.get_all("VCL Daily Production Item",
		                         filters={"parent": ["in", list(days)], "parenttype": "VCL Daily Production"},
		                         fields=["parent", "department", "machine", "customer_name", "job_name", "actual_quantity",
		                                 "uom", "start_time", "completed_time", "notes"], limit_page_length=0):
			e = pd.floor_entry(it, days[it.parent])
			if e:
				out.append(e)

	# Computer paper cartons weighed into stores
	for r in frappe.get_all("VCL Stores Receipt", filters={"receipt_date": ["between", [from_date, to_date]]},
	                        fields=["name", "receipt_date", "machine", "weigher", "title", "status",
	                                "received_cartons", "stock_entry"], limit_page_length=0):
		e = pd.stores_entry(r)
		if e:
			out.append(e)
	return out, top_ups


def pending_photo_lines(from_date, to_date):
	"""Lines read off production photos for these days that nobody has approved yet: production not posted."""
	if not has("VCL Capture Reading"):
		return 0
	return frappe.db.count("VCL Capture Reading", {"status": "Pending",
	                                               "production_date": ["between", [from_date, to_date]]})


def group_columns(group_by):
	return [
		{"label": _(group_by), "fieldname": "group", "fieldtype": "Data", "width": 240},
		{"label": _("Unit"), "fieldname": "unit", "fieldtype": "Data", "width": 80},
		{"label": _("Quantity"), "fieldname": "qty", "fieldtype": "Float", "precision": 0, "width": 120},
		{"label": _("Hours"), "fieldname": "hours", "fieldtype": "Float", "precision": 1, "width": 80},
		{"label": _("Per hour"), "fieldname": "per_hour", "fieldtype": "Float", "precision": 1, "width": 90},
		{"label": _("Waste kg"), "fieldname": "waste_kg", "fieldtype": "Float", "precision": 1, "width": 90},
		{"label": _("Entries"), "fieldname": "entries", "fieldtype": "Int", "width": 80},
		{"label": _("Not posted to stock"), "fieldname": "not_posted", "fieldtype": "Int", "width": 140},
	]


def entry_columns():
	return [
		{"label": _("Day"), "fieldname": "day", "fieldtype": "Date", "width": 100},
		{"label": _("Area"), "fieldname": "area", "fieldtype": "Data", "width": 130},
		{"label": _("Stage"), "fieldname": "stage", "fieldtype": "Data", "width": 130},
		{"label": _("Shift"), "fieldname": "shift", "fieldtype": "Data", "width": 60},
		{"label": _("Machine"), "fieldname": "machine", "fieldtype": "Data", "width": 110},
		{"label": _("Operator"), "fieldname": "operator", "fieldtype": "Data", "width": 120},
		{"label": _("Product / job"), "fieldname": "product", "fieldtype": "Data", "width": 240},
		{"label": _("Quantity"), "fieldname": "qty", "fieldtype": "Float", "precision": 0, "width": 100},
		{"label": _("Unit"), "fieldname": "unit", "fieldtype": "Data", "width": 70},
		{"label": _("Hours"), "fieldname": "hours", "fieldtype": "Float", "precision": 1, "width": 70},
		{"label": _("Waste kg"), "fieldname": "waste_kg", "fieldtype": "Float", "precision": 1, "width": 80},
		{"label": _("Source"), "fieldname": "ref_doctype", "fieldtype": "Link", "options": "DocType", "width": 140},
		{"label": _("Record"), "fieldname": "ref", "fieldtype": "Dynamic Link", "options": "ref_doctype", "width": 150},
	]


def entry_rows(entries):
	rows = []
	for e in sorted(entries, key=lambda x: (x["day"], x["area"], x["stage"], x["machine"], x["ref"] or "")):
		row = dict(e)
		row["ref_doctype"] = pd.SOURCES.get(e["source"], "")
		rows.append(row)
	return rows
