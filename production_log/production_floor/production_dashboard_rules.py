"""Production Dashboard: the rules behind the report, in plain Python (no frappe).

The dashboard shows production that was actually posted, from four places:

- Exercise books: the "Capture v3" Stock Entries (iPad, Production Logs page, and approved photo
  lines all post these). Covers printed, folds, inserts and books packed. Transfers and the automatic
  top-ups are stock moves, not production, so they are left out (top-ups are counted as overrides).
- Ruling: VCL EB Ruling Run (reams ruled, run hours, waste kg).
- Machine jobs: VCL Daily Production Item (carton, offset, computer paper, labels, monobox, reel to
  reel), the quantity done on each job.
- Computer paper into stores: VCL Stores Receipt, cartons weighed in.

Each source is turned into the same kind of "entry", then totalled. Nothing is stored.
"""

import datetime as dt

EB_AREA = "Exercise books"
EB_STAGES = {"covers": ("Cover printing", "covers"), "folds": ("Folding", "folds"),
             "inserts": ("Inserting", "sets"), "packing": ("Packing", "books")}
TRANSFER = "Material Transfer"
BRAND_SHORT = {"Prince": "BP", "Swara": "NP", "Hi5": "HI5"}

GROUPS = ["Area", "Day", "Stage", "Machine", "Operator", "Product", "Shift"]
SOURCES = {"eb": "Stock Entry", "ruling": "VCL EB Ruling Run", "floor": "VCL Daily Production",
           "stores": "VCL Stores Receipt"}

# The headline cards, in order: (label, unit, stage or None for any stage in that unit)
HEADLINES = [
	("Books packed", "books", "Packing"),
	("Covers printed", "covers", "Cover printing"),
	("Folds", "folds", "Folding"),
	("Inserts", "sets", "Inserting"),
	("Reams ruled", "reams", "Ruling"),
	("CP cartons into stores", "cartons", "Received into stores"),
]


# ---------------------------------------------------------------- small helpers
def txt(v):
	return " ".join(str(v if v is not None else "").split())


def num(v):
	if isinstance(v, (int, float)):
		return float(v)
	t = txt(v).replace(",", "").replace(" ", "")
	try:
		return float(t) if t else 0.0
	except ValueError:
		return 0.0


def as_date(v):
	if isinstance(v, dt.datetime):
		return v.date()
	if isinstance(v, dt.date):
		return v
	t = txt(v)[:10]
	if not t:
		return None
	try:
		return dt.date.fromisoformat(t)
	except ValueError:
		return None


def short_shift(v):
	t = txt(v).lower()
	if t.startswith("n"):
		return "Night"
	if t.startswith("d"):
		return "Day"
	return ""


def minutes(v):
	"""'9:30', '09.30', '0930', '9:30:00', a time or datetime -> minutes after midnight; None when unreadable."""
	if isinstance(v, dt.datetime):
		return v.hour * 60 + v.minute
	if isinstance(v, dt.time):
		return v.hour * 60 + v.minute
	if isinstance(v, dt.timedelta):  # how MariaDB time columns come back
		return int(v.total_seconds() // 60) % 1440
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
	"""Hours between two clock times; a run that ends 'before' it starts went past midnight."""
	if isinstance(start, dt.datetime) and isinstance(end, dt.datetime):
		secs = (end - start).total_seconds()
		if secs < 0:
			secs += 86400
		return round(secs / 3600.0, 2) if secs < 86400 else 0.0
	a, b = minutes(start), minutes(end)
	if a is None or b is None or a == b:
		return 0.0
	if b < a:
		b += 1440
	return round((b - a) / 60.0, 2)


def entry(**kw):
	e = {"day": None, "area": "", "stage": "", "machine": "", "operator": "", "product": "", "shift": "",
	     "qty": 0.0, "unit": "", "hours": 0.0, "waste_kg": 0.0, "posted": True, "source": "", "ref": ""}
	e.update(kw)
	return e


# ---------------------------------------------------------------- exercise books
def parse_remarks(rem):
	"""The parts of a Capture v3 Stock Entry's remarks the dashboard needs.
	"Capture v3 · run Mary · ... · Production 05-12-2026 Day Shift · Station folds · Group Prince|A5|96|SR · Machine Miller (asset X)" """
	out = {"run": "", "pdate": None, "shift": "", "station": "", "group": "", "machine": "", "operator": "", "cartons": ""}
	for p in (rem or "").split(" · "):
		p = p.strip()
		if p.startswith("Capture v3") and not out["run"]:
			continue
		if p.startswith("run ") and not out["run"]:
			out["run"] = p[4:].strip()
		elif p.startswith("Production ") and not out["pdate"]:
			rest = p[11:].strip()
			d = rest[:10]
			try:
				out["pdate"] = dt.date(int(d[6:10]), int(d[3:5]), int(d[0:2]))
			except ValueError:
				pass
			out["shift"] = short_shift(rest[10:].strip())
		elif p.startswith("Station "):
			out["station"] = p[8:].strip()
		elif p.startswith("Group "):
			out["group"] = p[6:].strip()
		elif p.startswith("Machine "):
			out["machine"] = p[8:].split(" (")[0].strip()
		elif p.startswith("Operator "):
			out["operator"] = p[9:].strip()
		elif (p.startswith("Printing tab: ") or p.startswith("Printing: ")) and "(" in p and not out["operator"]:
			out["operator"] = p.split("(")[1].split(")")[0].strip().title()
		elif p.startswith("cartons "):
			out["cartons"] = p[8:].strip()
	return out


def product_of(group):
	g = txt(group).split("|")
	if len(g) != 4:
		return txt(group)
	return f"{BRAND_SHORT.get(g[0], g[0])} {g[1]} {g[2]}pg {g[3]}"


def is_top_up(run):
	return "TOP-UP" in txt(run).upper()


def eb_entry(se, items, fg_warehouse="Finished Goods - VCL"):
	"""One Capture v3 Stock Entry -> a production entry, or None for transfers, top-ups and opening counts."""
	if se.get("stock_entry_type") == TRANSFER:
		return None
	p = parse_remarks(se.get("remarks"))
	run_u = p["run"].upper()
	if is_top_up(run_u) or "OPENING" in run_u or p["station"] not in EB_STAGES:
		return None
	stage, unit = EB_STAGES[p["station"]]
	items = items or []
	qty = 0.0
	if p["station"] == "inserts":
		qty = sum(num(i.get("qty")) for i in items if txt(i.get("item_code")).startswith("INS-"))
	elif p["station"] == "packing":
		qty = sum(num(i.get("qty")) for i in items if i.get("t_warehouse") == fg_warehouse)
	else:
		made = [i for i in items if i.get("t_warehouse") and not i.get("s_warehouse")]
		qty = num((made or items or [{}])[0].get("qty"))
	machine = p["machine"]
	operator = p["operator"] if p["station"] == "covers" else p["run"]
	if p["station"] == "covers" and not machine and run_u in ("MILLER", "SOLNA"):
		machine, operator = run_u.title(), p["operator"]
	return entry(day=as_date(se.get("posting_date")) or p["pdate"], area=EB_AREA, stage=stage, machine=machine,
	             operator=operator, product=product_of(p["group"]), shift=p["shift"], qty=qty, unit=unit,
	             source="eb", ref=se.get("name"))


# ---------------------------------------------------------------- ruling, floor, stores
def ruling_entry(r):
	per = num(r.get("sheets_per_ream")) or 500
	sheets = num(r.get("sheets_counted")) or (num(r.get("full_reams")) * per + num(r.get("balance_sheets")))
	other = txt(r.get("other_job"))
	return entry(day=as_date(r.get("production_date")), area="Ruling", stage="Ruling", machine=txt(r.get("machine")),
	             operator=txt(r.get("operator")), product=other or txt(r.get("output")) or txt(r.get("ruling")),
	             shift=short_shift(r.get("shift")), qty=round(sheets / per, 2), unit="reams",
	             hours=run_hours(r.get("start_time"), r.get("end_time")),
	             waste_kg=num(r.get("waste_kg")) if txt(r.get("waste_basis")) else 0.0,
	             posted=bool(txt(r.get("stock_entry"))), source="ruling", ref=r.get("name"))


def operator_from_notes(notes):
	n = txt(notes)
	return n.split("Operator: ")[1].split(".")[0].strip() if "Operator: " in n else ""


def floor_entry(item, day):
	qty = num(item.get("actual_quantity"))
	if qty <= 0:
		return None
	start, end = item.get("start_time"), item.get("completed_time")
	product = " · ".join(x for x in (txt(item.get("customer_name")), txt(item.get("job_name"))) if x)
	return entry(day=as_date(day), area=txt(item.get("department")) or "Other", stage="Machine job",
	             machine=txt(item.get("machine")), operator=operator_from_notes(item.get("notes")), product=product,
	             shift=short_shift(item.get("shift")) or "", qty=qty, unit=txt(item.get("uom")).lower() or "pcs",
	             hours=run_hours(start, end) if start and end else 0.0, source="floor", ref=item.get("parent"))


def stores_entry(r):
	if txt(r.get("status")) != "Received":
		return None
	return entry(day=as_date(r.get("receipt_date")), area="Computer", stage="Received into stores",
	             machine=txt(r.get("machine")), operator=txt(r.get("weigher")), product=txt(r.get("title")),
	             qty=num(r.get("received_cartons")), unit="cartons", posted=bool(txt(r.get("stock_entry"))),
	             source="stores", ref=r.get("name"))


# ---------------------------------------------------------------- filters, totals, chart, cards
def keep(e, filters):
	for f in ("area", "stage", "shift"):
		if filters.get(f) and e[f] != filters.get(f):
			return False
	for f in ("machine", "operator", "product"):
		if filters.get(f) and filters.get(f).lower() not in e[f].lower():
			return False
	return True


def group_key(e, group_by):
	if group_by == "Day":
		return e["day"].isoformat() if e["day"] else "(no date)"
	return e.get(group_by.lower()) or "(blank)"


def group_entries(entries, group_by):
	"""Totals per group and unit: quantity, hours, rate, waste, entries."""
	out = {}
	for e in entries:
		key = (group_key(e, group_by), e["unit"])
		g = out.get(key)
		if g is None:
			g = out[key] = {"group": key[0], "unit": key[1], "qty": 0.0, "hours": 0.0, "timed_qty": 0.0,
			                "waste_kg": 0.0, "entries": 0, "not_posted": 0}
		g["qty"] += e["qty"]
		g["entries"] += 1
		g["waste_kg"] += e["waste_kg"]
		if e["hours"]:
			g["hours"] += e["hours"]
			g["timed_qty"] += e["qty"]
		if not e["posted"]:
			g["not_posted"] += 1
	rows = list(out.values())
	for g in rows:
		g["per_hour"] = round(g["timed_qty"] / g["hours"], 1) if g["hours"] else None
		for k in ("qty", "hours", "waste_kg"):
			g[k] = round(g[k], 2)
		del g["timed_qty"]
	if group_by in ("Area", "Stage", "Machine", "Operator", "Product"):
		return sorted(rows, key=lambda g: (g["unit"], -g["qty"], g["group"]))
	return sorted(rows, key=lambda g: (g["group"], g["unit"]))


def units_by_use(entries):
	"""Units in the order of how much they appear (the chart picks the first by default)."""
	count = {}
	for e in entries:
		count[e["unit"]] = count.get(e["unit"], 0) + 1
	return sorted(count, key=lambda u: (-count[u], u))


def chart(entries, from_date, to_date, unit=None):
	"""Quantity per day in one unit, one bar part per area."""
	unit = unit or (units_by_use(entries) or ["books"])[0]
	days, d = [], from_date
	while d <= to_date:
		days.append(d)
		d += dt.timedelta(days=1)
	days = days[-62:]
	areas = sorted({e["area"] for e in entries if e["unit"] == unit}) or [""]
	totals = {(a, day): 0.0 for a in areas for day in days}
	for e in entries:
		k = (e["area"], e["day"])
		if e["unit"] == unit and k in totals:
			totals[k] += e["qty"]
	return {
		"title": "Output per day, " + unit,
		"data": {
			"labels": [day.strftime("%a %d %b") for day in days],
			"datasets": [{"name": a or unit, "values": [round(totals[(a, day)], 2) for day in days]} for a in areas],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
		"height": 260,
	}


def headline_total(entries, unit, stage):
	return round(sum(e["qty"] for e in entries if e["unit"] == unit and (stage is None or e["stage"] == stage)), 2)


def summary(entries, pending_photo_lines=0, top_ups=0):
	cards = []
	for label, unit, stage in HEADLINES:
		v = headline_total(entries, unit, stage)
		if v:
			cards.append({"label": label, "value": v, "indicator": "Blue", "datatype": "Float"})
	floor = {}
	for e in entries:
		if e["source"] == "floor":
			floor[e["unit"]] = floor.get(e["unit"], 0) + e["qty"]
	for u in sorted(floor):
		cards.append({"label": "Machine jobs, " + u, "value": round(floor[u], 2), "indicator": "Blue", "datatype": "Float"})
	hours = round(sum(e["hours"] for e in entries), 1)
	waste = round(sum(e["waste_kg"] for e in entries), 1)
	cards.append({"label": "Machine hours logged", "value": hours, "indicator": "Grey", "datatype": "Float"})
	if waste:
		cards.append({"label": "Ruling waste kg", "value": waste, "indicator": "Orange", "datatype": "Float"})
	cards.append({"label": "Photo lines not approved yet", "value": pending_photo_lines,
	              "indicator": "Orange" if pending_photo_lines else "Green", "datatype": "Int"})
	cards.append({"label": "Automatic top-ups", "value": top_ups, "indicator": "Red" if top_ups else "Green", "datatype": "Int"})
	return cards
