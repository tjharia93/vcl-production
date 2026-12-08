"""Production Dashboard: the rules behind the report, in plain Python (no frappe).

The report reads what the photo reader took off the production sheets (VCL Capture Reading, one
row per line on a sheet) and the sheets themselves (Daily Production Capture). It is the same data
the 10:00 email uses, so the two agree:

- a line's day is its production_date, or the sheet's date when that is empty;
- a sheet's area is the part of its station before " · " ("Offset · Miller" is Offset);
- rejected lines are left out unless asked for;
- an override is an approval whose result starts "OVERRIDE:" (or has the override tick).

Nothing here is stored. The report works it out each time it is opened.
"""

import datetime as dt
import json

# Same list as the /capture page and the 10:00 email (REPORTING there).
REPORTING = [
	"Carton",
	"Computer Paper",
	"ETR",
	"Label",
	"Offset",
	"Mono Boxes",
	"Ruling",
	"Folding / Inserts / Packing",
	"General Stationery",
	"Stores - Inks",
	"Finished Goods",
]

STATUSES = ["Approved", "Pending", "Duplicate", "Rejected"]
OVERRIDE_PREFIX = "OVERRIDE:"

# What each kind of line is called on the dashboard, and the unit its quantity is in.
STAGES = {
	"eb_folding": ("Folding", "folds"),
	"eb_inserts": ("Inserting", "sets"),
	"eb_printing": ("Cover printing", "covers"),
	"eb_transfers": ("Transfers", "books"),
	"eb_packing": ("Packing", "cartons"),
	"ruling": ("Ruling", "reams"),
	"floor": ("Machine job", ""),
	"other": ("Other", ""),
}

GROUPS = ["Day", "Area", "Station", "Shift", "Stage", "Machine", "Operator", "Customer"]


def txt(v):
	return " ".join(str(v if v is not None else "").split())


def num(v):
	t = str(v if v is not None else "").replace(",", "").replace(" ", "").strip()
	if not t:
		return 0.0
	try:
		return float(t)
	except ValueError:
		return 0.0


def area_of(station):
	return txt(str(station or "").split(" · ")[0]) or "Other"


def short_shift(shift):
	s = txt(shift).lower()
	if s.startswith("n"):
		return "Night"
	return "Day"


def as_date(v):
	if isinstance(v, dt.datetime):
		return v.date()
	if isinstance(v, dt.date):
		return v
	t = txt(v)[:10]
	return dt.date.fromisoformat(t) if t else None


def minutes(v):
	"""'9:30', '09.30', '0930', '9:30 pm' -> minutes after midnight; None when unreadable."""
	t = txt(v).lower()
	pm = t.endswith("pm")
	t = t.replace("am", "").replace("pm", "").replace(".", ":").strip()
	if not t:
		return None
	if ":" not in t and t.isdigit() and len(t) in (3, 4):
		t = t[:-2] + ":" + t[-2:]
	bits = t.split(":")
	if len(bits) < 2 or not bits[0].isdigit() or not bits[1][:2].isdigit():
		return None
	h, m = int(bits[0]), int(bits[1][:2])
	if pm and h < 12:
		h += 12
	if h > 23 or m > 59:
		return None
	return h * 60 + m


def run_hours(start, end):
	"""Hours between two clock times on a sheet; a run that ends 'before' it starts went past midnight."""
	a, b = minutes(start), minutes(end)
	if a is None or b is None or a == b:
		return 0.0
	if b < a:
		b += 1440
	return round((b - a) / 60.0, 2)


def is_override(reading):
	return bool(reading.get("override")) or txt(reading.get("result")).startswith(OVERRIDE_PREFIX)


def line_data(reading):
	d = reading.get("data")
	if isinstance(d, dict):
		return d
	try:
		d = json.loads(d or "{}")
	except (TypeError, ValueError):
		return {}
	return d if isinstance(d, dict) else {}


def quantity(target, d):
	"""(quantity, unit) the line says was produced."""
	unit = STAGES.get(target, ("", ""))[1]
	if target == "ruling":
		per = num(d.get("sheets_per_ream")) or 500
		sheets = num(d.get("sheets_counted")) or (num(d.get("full_reams")) * per + num(d.get("balance_sheets")))
		return round(sheets / per, 2), unit
	if target == "floor":
		return num(d.get("actual_qty")), (txt(d.get("uom")).lower() or "pcs")
	if target.startswith("eb_"):
		return num(d.get("qty")), unit
	return 0.0, unit


def to_line(reading, capture):
	"""One dashboard line from a reading and its sheet (capture may be None)."""
	capture = capture or {}
	target = txt(reading.get("target")) or "other"
	d = line_data(reading)
	qty, unit = quantity(target, d)
	day = as_date(reading.get("production_date")) or as_date(capture.get("date"))
	station = txt(capture.get("station")) or txt(reading.get("area")) or "Other"
	eb = target.startswith("eb_")
	status = txt(reading.get("status"))
	return {
		"reading": reading.get("name"),
		"capture": reading.get("capture"),
		"day": day,
		"area": area_of(station),
		"station": station,
		"shift": short_shift(reading.get("shift") or capture.get("shift")),
		"stage": STAGES.get(target, ("Other", ""))[0],
		"machine": txt(d.get("machine")) or txt(d.get("department")),
		"operator": txt(d.get("name") if eb else d.get("operator")),
		"customer": txt(d.get("customer")),
		"what": txt(reading.get("summary")),
		"qty": qty,
		"unit": unit,
		"hours": 0.0 if eb else run_hours(d.get("start_time"), d.get("end_time")),
		"status": status if status in STATUSES else "Pending",
		"override": is_override(reading),
		"posted_as": txt(reading.get("result")) if status == "Approved" else "",
	}


def keep(line, filters):
	"""Whether a line passes the dashboard's filters (dates are applied when loading)."""
	status = filters.get("status")
	if status:
		if line["status"] != status:
			return False
	elif line["status"] == "Rejected":
		return False
	for f in ("area", "shift", "stage"):
		if filters.get(f) and line[f] != filters.get(f):
			return False
	if filters.get("station") and filters.get("station").lower() not in line["station"].lower():
		return False
	if filters.get("machine") and filters.get("machine").lower() not in line["machine"].lower():
		return False
	return True


def group_key(line, group_by):
	if group_by == "Day":
		return line["day"].isoformat() if line["day"] else "(no date)"
	return line.get(group_by.lower()) or "(blank)"


def group_lines(lines, group_by):
	"""Totals per group and unit: quantity, hours, and lines by status. Sorted the way people read them."""
	out = {}
	for ln in lines:
		key = (group_key(ln, group_by), ln["unit"])
		g = out.get(key)
		if g is None:
			g = out[key] = {"group": key[0], "unit": key[1], "qty": 0.0, "hours": 0.0, "lines": 0,
			                "approved": 0, "pending": 0, "duplicate": 0, "rejected": 0, "overrides": 0}
		g["qty"] += ln["qty"]
		g["hours"] += ln["hours"]
		g["lines"] += 1
		g[ln["status"].lower()] += 1
		if ln["override"]:
			g["overrides"] += 1
	rows = list(out.values())
	for g in rows:
		g["qty"] = round(g["qty"], 2)
		g["hours"] = round(g["hours"], 2)
		g["per_hour"] = round(g["qty"] / g["hours"], 1) if g["hours"] else None

	def order(g):
		if group_by == "Area":
			rank = REPORTING.index(g["group"]) if g["group"] in REPORTING else len(REPORTING)
			return (rank, g["group"], g["unit"])
		return (g["group"], g["unit"])

	return sorted(rows, key=order)


def working_days(from_date, to_date, uploaded_days):
	"""Mon to Sat in the range; a Sunday only when something was uploaded for it."""
	out, d = [], from_date
	while d <= to_date:
		if d.weekday() != 6 or d in uploaded_days:
			out.append(d)
		d += dt.timedelta(days=1)
	return out


def missing_uploads(captures, from_date, to_date):
	"""{day: [areas with no sheet]} for each working day in the range."""
	have = {}
	for c in captures:
		day = as_date(c.get("date"))
		if day:
			have.setdefault(day, set()).add(area_of(c.get("station")))
	out = {}
	for day in working_days(from_date, to_date, set(have)):
		out[day] = [a for a in REPORTING if a not in have.get(day, set())]
	return out


def chart(lines, from_date, to_date):
	"""Lines per day, stacked by status: is the reading and approving keeping up?"""
	days = []
	d = from_date
	while d <= to_date:
		days.append(d)
		d += dt.timedelta(days=1)
	if len(days) > 62:
		days = days[-62:]
	shown = [s for s in STATUSES if any(ln["status"] == s for ln in lines)] or ["Approved", "Pending"]
	counts = {(s, day): 0 for s in shown for day in days}
	for ln in lines:
		k = (ln["status"], ln["day"])
		if k in counts:
			counts[k] += 1
	colours = {"Approved": "#1B7A45", "Pending": "#B86B00", "Duplicate": "#8A909E", "Rejected": "#C0392B"}
	return {
		"data": {
			"labels": [day.strftime("%a %d %b") for day in days],
			"datasets": [{"name": s, "values": [counts[(s, day)] for day in days]} for s in shown],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"colors": [colours[s] for s in shown],
		"height": 260,
	}


def summary(lines, captures, from_date, to_date, upload_until=None):
	"""The cards across the top. Uploads are only chased up to upload_until (yesterday: today's sheets
	come in the next morning)."""
	st = {s: 0 for s in STATUSES}
	for ln in lines:
		st[ln["status"]] += 1
	until = min(to_date, upload_until) if upload_until else to_date
	miss = missing_uploads(captures, from_date, until) if from_date <= until else {}
	gaps = sum(len(v) for v in miss.values())
	last = max(miss) if miss else None
	in_range = [c for c in captures if as_date(c.get("date")) and from_date <= as_date(c.get("date")) <= to_date]
	unread = [c for c in in_range if txt(c.get("read_status")) not in ("Read", "Nothing found")]
	overrides = sum(1 for ln in lines if ln["override"])
	cards = [
		{"label": "Sheets uploaded", "value": len(in_range), "indicator": "Blue", "datatype": "Int"},
		{"label": "Lines approved", "value": st["Approved"], "indicator": "Green", "datatype": "Int"},
		{"label": "Lines pending", "value": st["Pending"], "indicator": "Orange" if st["Pending"] else "Green", "datatype": "Int"},
		{"label": "Already posted from iPad", "value": st["Duplicate"], "indicator": "Grey", "datatype": "Int"},
		{"label": "Sheets not read yet", "value": len(unread), "indicator": "Orange" if unread else "Green", "datatype": "Int"},
		{"label": "Area-days not uploaded", "value": gaps, "indicator": "Red" if gaps else "Green", "datatype": "Int"},
		{"label": "Overrides", "value": overrides, "indicator": "Red" if overrides else "Green", "datatype": "Int"},
	]
	if last is not None:
		cards.append({
			"label": "Not uploaded " + last.strftime("%a %d %b"),
			"value": ", ".join(miss[last]) or "None",
			"indicator": "Red" if miss[last] else "Green",
			"datatype": "Data",
		})
	return cards
