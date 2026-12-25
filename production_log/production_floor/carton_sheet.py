"""Carton Day Sheet: the Carton department's daily paper sheet, entered on a phone.

One sheet per date and shift. The phone never saves the form: every tap calls ``api`` with
an action, the sheet is locked, changed and saved, and the phone redraws. Several people can
work on one sheet at the same time without overwriting each other.

This file is also the source of the two Server Scripts that run on the live site until this
app is deployed (``scripts/transitional/build_carton_sheet.py``). So everything between the
SHARED markers must run inside Frappe's safe_exec: no imports, no names starting with "_",
no ``x[k] += 1``, no ``str.format``, no variable called "printed".
"""

import json

import frappe

# --- SHARED START ---
DT = "Carton Day Sheet"
ROLES = ["VCL CRM Sponsor"]  # Closed to everyone else until the pilot. Change here AND in the DocType's permissions.
COMPANY = "Vimit Converters Limited"
# Order of work on the floor. Names are VCL Production Machine records.
STATIONS = ["CORRUGATION", "Pasting", "Creasing", "Printing", "Die Cutting", "Slotting", "Stitching", "Gluing", "Bundling"]
PRINTING = "Printing"
OPERATION = {"CORRUGATION": "Corrugation", "Die Cutting": "Die Cutting"}
REASONS = ["1 No material", "2 Setup / changeover", "3 Breakdown", "4 No operator", "5 No job", "6 QC hold", "7 Other"]
OPEN_CARD = ["Open", "Planned", "In Production", "Packing Pending"]
DEAD_ORDER = ["Completed", "Stopped", "Closed", "Cancelled"]
UNITS = ["pcs", "sheets", "metres", "kg", "cartons", "reels"]  # the units VCL Daily Production takes
PEOPLE = ["owner_name", "staff_present", "staff_counted", "absent_names", "lunch_told", "machines_ready", "material_ok", "books_open", "housekeeping_ok", "notes"]
cs_flt = frappe.utils.flt
cs_cint = frappe.utils.cint


def cs_minutes(a, b):
	return int(round(frappe.utils.time_diff_in_seconds(str(b), str(a)) / 60.0, 0))


def cs_clock(value):
	return str(value)[11:16] if value else ""


def cs_station(name):
	return {"CORRUGATION": "Corrugation and sheeting"}.get(name, name)


def cs_num(value):
	v = cs_flt(value, 2)
	whole = str(int(v))
	out = ""
	while len(whole) > 3:
		out = "," + whole[-3:] + out
		whole = whole[:-3]
	return whole + out + ("" if v == int(v) else "." + str(v).split(".")[1])


def cs_run(doc, key):
	for r in doc.runs:
		if r.name == key:
			return r
	frappe.throw("That job is no longer on this sheet. Refresh and try again.")


def cs_open_stop(doc, run_name):
	for s in doc.stops:
		if s.run == run_name and not s.stop_to:
			return s
	return None


def set_key(doc):
	"""The name of the sheet: one per date and shift, with practice sheets apart."""
	doc.sheet_key = ("TEST-" if doc.is_test else "") + "CDS-" + str(doc.sheet_date) + "-" + doc.shift


def validate_sheet(doc):
	"""Runs on every save, however the sheet was changed."""
	names = {}
	for r in doc.runs:
		if cs_flt(r.plan_qty) < 0 or cs_flt(r.good_qty) < 0 or cs_flt(r.waste_qty) < 0:
			frappe.throw("Quantities cannot be below zero.")
		if r.end_time and not r.start_time:
			frappe.throw(cs_station(r.workstation) + ", " + (r.job_label or r.job or "") + ": there is a finish time but no start time.")
		if r.start_time and r.end_time and str(r.end_time) < str(r.start_time):
			frappe.throw(cs_station(r.workstation) + ", " + (r.job_label or r.job or "") + ": it finishes before it starts.")
		names[r.name] = r
	lost = {}
	for s in doc.stops:
		if s.stop_from and s.stop_to:
			if str(s.stop_to) < str(s.stop_from):
				frappe.throw("A stop on " + cs_station(s.workstation) + " ends before it starts.")
			s.minutes = cs_minutes(s.stop_from, s.stop_to)
		else:
			s.minutes = 0
		if s.run and s.run in names:
			lost[s.run] = lost.get(s.run, 0) + s.minutes
	done = 0
	for r in doc.runs:
		r.stop_minutes = lost.get(r.name, 0)
		r.run_minutes = max(cs_minutes(r.start_time, r.end_time) - r.stop_minutes, 0) if (r.start_time and r.end_time) else 0
		if r.status in ("Done", "Part done"):
			done = done + 1
	doc.title = ("TEST " if doc.is_test else "") + "Carton, " + frappe.utils.formatdate(doc.sheet_date, "dd/MM/yyyy") + ", " + doc.shift
	doc.progress = str(done) + " of " + str(len(doc.runs)) + " finished" if doc.runs else "Nothing planned"


def cs_gate():
	if not frappe.get_all("Has Role", filters={"parent": frappe.session.user, "parenttype": "User", "role": ["in", ROLES]}, limit_page_length=1):
		frappe.throw("The carton sheet is not open to you yet.")


def cs_arg(key, default=None):
	v = frappe.form_dict.get(key)
	return default if v is None or v == "" else v


def cs_sheet(must_be_open=True):
	"""The sheet, locked until this call ends, so two phones take turns."""
	doc = frappe.get_doc(DT, cs_arg("name"), for_update=True)
	doc.check_permission("write")
	if must_be_open and doc.status == "Closed":
		frappe.throw("This sheet is closed. Reopen it to change it.")
	return doc


def cs_time(doc, text, label="time"):
	"""HH:MM on this sheet's shift. A night shift runs past midnight into the next date."""
	now = frappe.utils.now_datetime()
	if not text:
		return str(now)[:19]
	bits = str(text).split(":")
	if len(bits) < 2 or not bits[0].isdigit() or not bits[1].isdigit() or int(bits[0]) > 23 or int(bits[1]) > 59:
		frappe.throw("Type the " + label + " as hours and minutes, for example 14:30.")
	day = str(doc.sheet_date)
	if doc.shift == "Night" and int(bits[0]) < 12:
		day = str(frappe.utils.add_days(day, 1))
	at = day + " " + ("0" + bits[0])[-2:] + ":" + ("0" + bits[1])[-2:] + ":00"
	if frappe.utils.time_diff_in_seconds(at, str(now)) > 300:
		frappe.throw("The " + label + " " + at[11:16] + " has not come yet.")
	return at


def cs_qty(key, label):
	"""None when left blank: blank means not counted, which is not the same as 0."""
	v = cs_arg(key)
	if v is None:
		return None
	t = str(v).replace(",", "").strip()
	if not t.replace(".", "", 1).isdigit():
		frappe.throw(label + " must be a number.")
	return cs_flt(t)


def cs_job(job_type, job):
	"""What the phone shows for a job, whichever kind of card it is on."""
	if job_type == "Job Card Carton":
		c = frappe.db.get_value(job_type, job, ["name", "customer_name", "specification_name", "job_description", "quantity_ordered", "ply", "due_date", "docstatus", "job_status", "release_state", "approximate_weight_grams"], as_dict=True)
		if not c:
			frappe.throw(str(job) + " was not found.")
		spec = c.specification_name or c.job_description or ""
		block = ""
		if c.docstatus != 1:
			block = "it is not submitted" if c.docstatus == 0 else "it was cancelled"
		elif c.job_status not in OPEN_CARD:
			block = "it is " + str(c.job_status or "").lower()
		elif c.release_state in ("Held", "Re-held"):
			block = "it is held and not released yet"
		return {"job_type": job_type, "job": c.name, "customer": c.customer_name or "", "spec": spec, "qty": cs_flt(c.quantity_ordered), "ply": c.ply or "", "due": str(c.due_date or ""), "block": block, "grams": cs_flt(c.approximate_weight_grams)}
	if job_type == "Work Order":
		w = frappe.db.get_value(job_type, job, ["name", "production_item", "item_name", "qty", "sales_order", "expected_delivery_date", "docstatus", "status"], as_dict=True)
		if not w:
			frappe.throw(str(job) + " was not found.")
		block = ""
		if w.docstatus != 1:
			block = "it is not submitted" if w.docstatus == 0 else "it was cancelled"
		elif w.status in DEAD_ORDER:
			block = "it is " + w.status.lower()
		cust = frappe.db.get_value("Sales Order", w.sales_order, "customer") if w.sales_order else ""
		return {"job_type": job_type, "job": w.name, "customer": cust or "", "spec": w.item_name or w.production_item, "qty": cs_flt(w.qty), "ply": "", "due": str(w.expected_delivery_date or ""), "block": block, "grams": 0}
	frappe.throw("Choose a carton job card or a carton work order.")


def cs_label(j):
	return (" · ".join([x for x in [j["customer"], j["spec"]] if x]))[:140]


def cs_new_run(doc, station, job, plan, uom, extra):
	if station not in STATIONS or not frappe.db.exists("VCL Production Machine", station):
		frappe.throw("Choose the workstation.")
	if uom not in UNITS:
		frappe.throw("Choose the unit.")
	data = {"workstation": station, "job_type": job["job_type"], "job": job["job"], "job_label": cs_label(job), "plan_qty": plan, "uom": uom, "status": "Planned"}
	for k in extra:
		data[k] = extra[k]
	return doc.append("runs", data)


def cs_next_day(day):
	d = frappe.utils.getdate(frappe.utils.add_days(day, 1))
	return str(frappe.utils.add_days(d, 1)) if d.weekday() == 6 else str(d)


def cs_open_day(day, shift, is_test):
	"""The sheet for a date and shift, made on first use. Returns the locked document."""
	if shift not in ("Day", "Night"):
		frappe.throw("Choose Day or Night.")
	key = ("TEST-" if is_test else "") + "CDS-" + str(frappe.utils.getdate(day)) + "-" + shift
	# Two phones opening the first sheet of the day take turns here, so only one of them makes it.
	frappe.db.sql("select name from `tabVCL Production Machine` where name = %s for update", (PRINTING,))
	if not frappe.db.sql("select name from `tabCarton Day Sheet` where name = %s for update", (key,)):
		before = frappe.get_all(DT, filters={"owner_name": ["is", "set"]}, pluck="owner_name", order_by="creation desc", limit_page_length=1)
		doc = frappe.get_doc({"doctype": DT, "sheet_key": key, "sheet_date": str(frappe.utils.getdate(day)), "shift": shift, "is_test": is_test, "status": "Open", "owner_name": before[0] if before else None})
		doc.insert()
		return doc
	return frappe.get_doc(DT, key, for_update=True)


def cs_kg(qty, uom):
	u = (uom or "").lower()
	return cs_flt(qty) if u == "kg" else cs_flt(qty) * 1000 if u == "tonne" else None


def cs_issued(where, values):
	"""Labels issued or returned on the Stores Issue form. The voucher says whether it is posted."""
	if not frappe.db.exists("DocType", "Stores Issue"):
		return []
	rows = frappe.db.sql("""select p.name, p.direction, p.issue_date, p.is_test, p.machine, p.job_type, p.job, p.person, l.tag, l.kind, l.item_code, l.item_name, l.qty, l.uom, se.docstatus as ds
		from `tabStores Line` l join `tabStores Issue` p on p.name = l.parent and l.parenttype = 'Stores Issue'
		left join `tabStock Entry` se on se.name = p.voucher
		where """ + where + """ order by p.creation, l.idx""", values, as_dict=True)
	out = []
	for r in rows:
		if r.ds == 2:
			continue
		out.append({"form": r.name, "back": 1 if r.direction == "Return to stores" else 0, "date": str(r.issue_date), "machine": r.machine, "job": r.job, "person": r.person, "label": r.tag or r.item_code, "kind": r.kind, "item": r.item_name or r.item_code,
			"qty": cs_flt(r.qty, 3), "uom": r.uom, "kg": cs_kg(r.qty, r.uom), "posted": 1 if r.ds == 1 else 0})
	return out


def cs_day_material(doc):
	return cs_issued("p.issue_date = %(day)s and p.is_test = %(test)s and (p.machine in %(stations)s or p.job_type = 'Job Card Carton' or (p.job_type = 'Work Order' and p.job like 'CTN-%%'))",
		{"day": str(doc.sheet_date), "test": cs_cint(doc.is_test), "stations": tuple(STATIONS)})


def cs_job_total(job_type, job, is_test):
	"""One job across every sheet: what each station made, and the paper and ink issued to it."""
	j = cs_job(job_type, job)
	rows = frappe.db.sql("""select r.workstation, r.uom, sum(r.good_qty) as good, sum(r.waste_qty) as waste, sum(r.waste_counted) as wc, sum(r.run_minutes) as mins, sum(r.stop_minutes) as lost, count(*) as runs
		from `tabCarton Run` r join `tabCarton Day Sheet` p on p.name = r.parent and r.parenttype = 'Carton Day Sheet'
		where r.job_type = %s and r.job = %s and p.is_test = %s and r.good_counted = 1 group by r.workstation, r.uom""", (job_type, job, is_test), as_dict=True)
	made = []
	for st in STATIONS:
		for r in rows:
			if r.workstation == st:
				made.append({"station": st, "good": cs_flt(r.good), "waste": cs_flt(r.waste), "waste_counted": cs_cint(r.wc), "uom": r.uom, "minutes": cs_cint(r.mins), "stopped": cs_cint(r.lost), "runs": r.runs})
	moves = cs_issued("p.job_type = %(t)s and p.job = %(j)s and p.is_test = %(test)s", {"t": job_type, "j": job, "test": is_test})
	paper = 0
	ink = 0
	waiting = 0
	for m in moves:
		if not m["posted"]:
			waiting = waiting + 1
			continue
		sign = -1 if m["back"] else 1
		if m["kg"] is None:
			continue
		if m["kind"] == "Reel":
			paper = paper + sign * m["kg"]
		elif m["kind"] == "Ink or chemical":
			ink = ink + sign * m["kg"]
	out = {"job": j, "made": made, "moves": moves, "paper_kg": cs_flt(paper, 1), "ink_kg": cs_flt(ink, 2), "waiting": waiting, "waste_kg": None}
	last = [m for m in made if m["uom"] == "pcs"]
	if last and j["grams"] > 0 and paper > 0:
		out["finished_kg"] = cs_flt(last[-1]["good"] * j["grams"] / 1000.0, 1)
		out["finished_at"] = last[-1]["station"]
		out["waste_kg"] = cs_flt(paper - out["finished_kg"], 1)
		out["waste_pct"] = cs_flt(100.0 * out["waste_kg"] / paper, 1)
	return out


def cs_problems(doc):
	"""Why the sheet cannot be closed yet."""
	out = []
	for r in doc.runs:
		who = cs_station(r.workstation) + ", " + (r.job_label or r.job)
		if r.status in ("Running", "Stopped"):
			out.append(who + ": still " + r.status.lower() + ". Finish it first.")
		elif r.status == "Planned":
			out.append(who + ": planned but not started. Finish it, or mark it as not run with the reason.")
		elif r.status in ("Done", "Part done") and not r.good_counted:
			out.append(who + ": the good output has not been counted.")
	for s in doc.stops:
		if not s.run and not s.stop_to and not s.still_open:
			out.append("Breakdown on " + cs_station(s.workstation) + ": give the time it was fixed, or mark it still open.")
	return out


def cs_lines(doc):
	"""The whole sheet as text, for WhatsApp."""
	out = ["*Carton, " + frappe.utils.formatdate(doc.sheet_date, "dd/MM/yyyy") + ", " + doc.shift.lower() + " shift*" + (" (TEST)" if doc.is_test else "")]
	if doc.staff_counted:
		out.append("Staff present: " + str(doc.staff_present) + ("; absent: " + doc.absent_names if doc.absent_names else ""))
	for st in STATIONS:
		mine = [r for r in doc.runs if r.workstation == st]
		if mine:
			out.append("")
			out.append("*" + cs_station(st) + "*")
		for r in mine:
			t = "- " + (r.job_label or "") + " (" + r.job + "): "
			if r.status in ("Done", "Part done"):
				t = t + ((cs_num(r.good_qty) + " good") if r.good_counted else "not counted") + ((" of " + cs_num(r.plan_qty)) if r.plan_qty else "") + " " + r.uom
				if r.waste_qty:
					t = t + ", waste " + cs_num(r.waste_qty)
				if r.stop_minutes:
					t = t + ", stopped " + str(r.stop_minutes) + " min"
				if r.status == "Part done":
					t = t + ", not finished"
			elif r.status == "Not run":
				t = t + "not run, " + (r.reason[2:].lower() if r.reason else "no reason given")
			else:
				t = t + r.status.lower()
			out.append(t)
	bad = [s for s in doc.stops if s.reason == "3 Breakdown"]
	if bad:
		out.append("")
		out.append("*Breakdowns*")
		for s in bad:
			out.append("- " + cs_station(s.workstation) + " " + cs_clock(s.stop_from) + " to " + (cs_clock(s.stop_to) or "still open") + (": " + s.detail if s.detail else ""))
	return "\n".join(out)


def cs_view(doc, extra=None):
	"""Everything the phone draws, in one answer."""
	runs = []
	order = {}
	for i in range(len(STATIONS)):
		order[STATIONS[i]] = i
	for r in doc.runs:
		s = cs_open_stop(doc, r.name)
		runs.append({"key": r.name, "station": r.workstation, "job_type": r.job_type, "job": r.job, "label": r.job_label, "plan": cs_flt(r.plan_qty), "good": cs_flt(r.good_qty), "counted": cs_cint(r.good_counted), "waste": cs_flt(r.waste_qty), "waste_counted": cs_cint(r.waste_counted),
			"uom": r.uom, "status": r.status, "machine_no": r.machine_no, "operator": r.operator, "start": cs_clock(r.start_time), "end": cs_clock(r.end_time), "run_minutes": r.run_minutes, "stop_minutes": r.stop_minutes, "reason": r.reason,
			"note": r.note, "material": r.material_ready, "stopped_at": cs_clock(s.stop_from) if s else "", "stop_reason": s.reason if s else "", "order": order.get(r.workstation, 99)})
	runs = sorted(runs, key=lambda x: x["order"])
	stops = [{"key": s.name, "run": s.run, "station": s.workstation, "from": cs_clock(s.stop_from), "to": cs_clock(s.stop_to), "minutes": s.minutes, "reason": s.reason, "detail": s.detail, "fixed_by": s.fixed_by, "still_open": s.still_open} for s in doc.stops]
	counts = {}
	for c in doc.counts:
		counts.setdefault(c.count_time, {"by": c.counted_by, "n": {}})["n"][c.workstation] = c.jobs_waiting
	people = {}
	for k in PEOPLE:
		people[k] = doc.get(k)
	press = [r for r in runs if r["station"] == PRINTING]
	why = {}
	for s in stops:
		if s["station"] == PRINTING and s["reason"]:
			why[s["reason"]] = why.get(s["reason"], 0) + cs_cint(s["minutes"])
	out = {"name": doc.name, "date": str(doc.sheet_date), "shift": doc.shift, "is_test": cs_cint(doc.is_test), "status": doc.status, "closed_by": doc.closed_by_name, "sent_on": str(doc.sent_on or "")[:16], "runs": runs, "stops": stops, "counts": counts, "people": people,
		"stations": STATIONS, "reasons": REASONS, "units": UNITS, "next_day": cs_next_day(doc.sheet_date), "problems": cs_problems(doc) if doc.status == "Open" else [], "materials": cs_day_material(doc),
		"printing": {"run": sum([cs_cint(r["run_minutes"]) for r in press]), "stopped": sum([cs_cint(r["stop_minutes"]) for r in press]), "why": sorted([[k, why[k]] for k in why], key=lambda x: -x[1])}, "text": cs_lines(doc)}
	for k in extra or {}:
		out[k] = extra[k]
	return out


def cs_send(doc):
	"""Copies the finished sheet onto VCL Daily Production, the office record the reports already read."""
	day = frappe.db.get_value("VCL Daily Production", {"production_date": str(doc.sheet_date), "is_demo": 0}, "name")
	if day:
		rec = frappe.get_doc("VCL Daily Production", day, for_update=True)
		if rec.status == "Closed":
			frappe.throw(day + " is closed. Reopen that day first.")
	else:
		rec = frappe.get_doc({"doctype": "VCL Daily Production", "production_date": str(doc.sheet_date), "status": "Open"})
	mine = {}
	for x in rec.get("items"):
		mine[x.name] = x
	ours = {}
	if mine:
		for x in frappe.get_all("Carton Run", filters={"daily_row": ["in", list(mine)], "parenttype": DT}, pluck="daily_row", limit_page_length=0):
			ours[x] = 1
	left = []
	done = []
	for r in doc.runs:
		if r.status not in ("Done", "Part done", "Not run"):
			continue
		row = mine.get(r.daily_row) if r.daily_row else None
		if not row:
			same = [x for x in rec.get("items") if x.name not in ours and x.machine == r.workstation and r.job in (x.production_job_card, x.erpnext_work_order)]
			if same:
				left.append(cs_station(r.workstation) + ", " + r.job + " was already on the daily record, so it was left as it is.")
				continue
			row = rec.append("items", {"department": "Carton", "machine": r.workstation, "source": "Job Card" if r.job_type == "Job Card Carton" else "ERPNext"})
		parts = r.job_label.split(" · ") if r.job_label else [""]
		row.customer_name = parts[0] if len(parts) > 1 else COMPANY
		row.job_name = parts[-1] or r.job
		if r.job_type == "Work Order":
			row.erpnext_work_order = r.job
			row.erpnext_item = frappe.db.get_value("Work Order", r.job, "production_item")
			row.erpnext_job_card = frappe.db.get_value("Job Card", {"work_order": r.job, "operation": OPERATION.get(r.workstation, r.workstation), "docstatus": ["<", 2]}, "name")
		else:
			row.production_job_card = r.job
		row.planned_quantity = cs_flt(r.plan_qty)
		row.actual_quantity = cs_flt(r.good_qty)
		row.uom = r.uom
		row.status = {"Done": "Completed", "Part done": "Carried Forward", "Not run": "Not Started"}[r.status]
		row.start_time = r.start_time
		row.completed_time = r.end_time
		why = []
		for s in doc.stops:
			if s.run == r.name and s.reason and s.reason not in why:
				why.append(s.reason)
		row.reason = r.reason or ", ".join(why) or ("Not finished on the shift" if r.status == "Part done" else None)
		bits = ["From " + doc.name]
		if r.waste_counted:
			bits.append("waste " + cs_num(r.waste_qty) + " " + r.uom)
		if r.stop_minutes:
			bits.append("stopped " + str(r.stop_minutes) + " min")
		if r.operator:
			bits.append("operator " + r.operator)
		if r.note:
			bits.append(r.note)
		row.notes = ". ".join(bits)
		done.append([r, row])
	if done:
		if rec.is_new():
			rec.insert()
		else:
			rec.save()
	for pair in done:
		pair[0].daily_row = pair[1].name
	doc.sent_on = frappe.utils.now()
	doc.daily_record = rec.name if done else day
	return {"record": doc.daily_record, "rows": len(done), "left": left}


def cs_do(action):
	cs_gate()
	if action == "open":
		doc = cs_open_day(cs_arg("date", frappe.utils.nowdate()), cs_arg("shift", "Day"), cs_cint(cs_arg("is_test", 0)))
		return cs_view(doc)
	if action == "view":
		doc = frappe.get_doc(DT, cs_arg("name"))
		doc.check_permission("read")
		return cs_view(doc)
	if action == "jobs":
		out = []
		for n in frappe.get_all("Job Card Carton", filters={"docstatus": 1, "job_status": ["in", OPEN_CARD]}, pluck="name", order_by="creation desc", limit_page_length=200):
			out.append(cs_job("Job Card Carton", n))
		for n in frappe.get_all("Work Order", filters={"docstatus": 1, "name": ["like", "CTN-%"], "status": ["not in", DEAD_ORDER]}, pluck="name", order_by="creation desc", limit_page_length=200):
			out.append(cs_job("Work Order", n))
		return [j for j in out if not j["block"]]
	if action == "job":
		return cs_job_total(cs_arg("job_type"), cs_arg("job"), cs_cint(cs_arg("is_test", 0)))

	doc = cs_sheet(action != "reopen")
	extra = {}
	run_key = cs_arg("run")
	if action in ("add", "plan_next"):
		job = cs_job(cs_arg("job_type"), cs_arg("job"))
		if job["block"]:
			frappe.throw(job["job"] + " cannot be put on the sheet: " + job["block"] + ".")
		plan = cs_qty("plan", "The planned quantity") or 0
		more = {"machine_no": cs_arg("machine_no"), "operator": cs_arg("operator"), "note": cs_arg("note"), "material_ready": cs_arg("material")}
		to = doc
		if action == "plan_next":
			day = str(frappe.utils.getdate(cs_arg("date", cs_next_day(doc.sheet_date))))
			if day <= str(doc.sheet_date):
				frappe.throw("Choose a later date.")
			to = cs_open_day(day, cs_arg("shift", "Day"), cs_cint(doc.is_test))
			if to.status == "Closed":
				frappe.throw("The sheet for that day is already closed.")
		row = cs_new_run(to, cs_arg("station"), job, plan, cs_arg("uom", "pcs"), more)
		to.save()
		if action == "add" and cs_cint(cs_arg("start", 0)):
			action = "start"
			run_key = row.name
		else:
			return cs_view(doc, {"planned_on": to.name})
	if action == "start":
		r = cs_run(doc, run_key)
		if r.status != "Planned":
			frappe.throw("This job is already " + r.status.lower() + ".")
		job = cs_job(r.job_type, r.job)
		if job["block"]:
			frappe.throw(r.job + " cannot start: " + job["block"] + ".")
		if cs_arg("machine_no"):
			r.machine_no = cs_arg("machine_no")
		if cs_arg("operator"):
			r.operator = cs_arg("operator")
		for x in doc.runs:
			if x.name != r.name and x.workstation == r.workstation and x.status in ("Running", "Stopped") and (x.machine_no or "").strip().lower() == (r.machine_no or "").strip().lower():
				frappe.throw(cs_station(r.workstation) + (" " + r.machine_no if r.machine_no else "") + " is still on " + (x.job_label or x.job) + ". Finish that first. If this is another machine, type its number.")
		r.start_time = cs_time(doc, cs_arg("time"), "start time")
		r.status = "Running"
	elif action == "stop":
		r = cs_run(doc, run_key)
		if r.status != "Running":
			frappe.throw("Only a running job can be stopped.")
		if cs_arg("reason") not in REASONS:
			frappe.throw("Choose the reason.")
		at = cs_time(doc, cs_arg("time"), "stop time")
		cs_after(doc, r, at)
		doc.append("stops", {"run": r.name, "workstation": r.workstation, "job": r.job, "stop_from": at, "reason": cs_arg("reason"), "detail": cs_arg("detail")})
		r.status = "Stopped"
	elif action == "resume":
		r = cs_run(doc, run_key)
		s = cs_open_stop(doc, r.name)
		if r.status != "Stopped" or not s:
			frappe.throw("This job is not stopped.")
		at = cs_time(doc, cs_arg("time"), "restart time")
		if at[:16] < str(s.stop_from)[:16]:
			frappe.throw("It stopped at " + cs_clock(s.stop_from) + ", so it cannot restart at " + at[11:16] + ".")
		s.stop_to = max(at, str(s.stop_from)[:19])
		s.fixed_by = cs_arg("fixed_by") or s.fixed_by
		r.status = "Running"
	elif action == "finish":
		r = cs_run(doc, run_key)
		if r.status not in ("Planned", "Running", "Stopped"):
			frappe.throw("This job is already finished. Use Correct to change it.")
		if r.status == "Planned":
			if not cs_arg("start_time"):
				frappe.throw("Type the time it started.")
			r.start_time = cs_time(doc, cs_arg("start_time"), "start time")
		good = cs_qty("good", "Good output")
		if good is None:
			frappe.throw("Count the good output first. Type 0 only if nothing good came off.")
		waste = cs_qty("waste", "Waste")
		at = cs_time(doc, cs_arg("time"), "finish time")
		s = cs_open_stop(doc, r.name)
		if s:
			if at[:16] < str(s.stop_from)[:16]:
				frappe.throw("It stopped at " + cs_clock(s.stop_from) + ", so it cannot finish at " + at[11:16] + ".")
			s.stop_to = max(at, str(s.stop_from)[:19])
		cs_after(doc, r, at)
		r.end_time = max(at, str(r.start_time)[:19])
		r.good_qty = good
		r.good_counted = 1
		r.waste_qty = waste or 0
		r.waste_counted = 0 if waste is None else 1
		if cs_arg("operator"):
			r.operator = cs_arg("operator")
		if cs_arg("note"):
			r.note = cs_arg("note")
		r.status = "Part done" if cs_cint(cs_arg("unfinished", 0)) else "Done"
		if r.status == "Part done" and cs_cint(cs_arg("carry", 0)):
			extra["planned_on"] = cs_carry(doc, r, max(cs_flt(r.plan_qty) - good, 0))
		if r.plan_qty and good > cs_flt(r.plan_qty) * 1.1:
			extra["warn"] = "Good output is " + cs_num(good) + ", more than the " + cs_num(r.plan_qty) + " planned. Correct it if that is a slip."
	elif action == "not_run":
		r = cs_run(doc, run_key)
		if r.status != "Planned":
			frappe.throw("This job has already started.")
		if cs_arg("reason") not in REASONS:
			frappe.throw("Choose the reason.")
		r.status = "Not run"
		r.reason = cs_arg("reason")
		if cs_arg("note"):
			r.note = cs_arg("note")
		if cs_cint(cs_arg("carry", 0)):
			extra["planned_on"] = cs_carry(doc, r, cs_flt(r.plan_qty))
	elif action == "correct":
		r = cs_run(doc, run_key)
		good = cs_qty("good", "Good output")
		waste = cs_qty("waste", "Waste")
		plan = cs_qty("plan", "The planned quantity")
		if plan is not None:
			r.plan_qty = plan
		if cs_arg("uom") in UNITS:
			r.uom = cs_arg("uom")
		for k in ["machine_no", "operator", "note"]:
			if k in frappe.form_dict:
				r.set(k, cs_arg(k))
		if r.status in ("Done", "Part done"):
			if good is None:
				frappe.throw("Good output cannot be blank on a finished job.")
			r.good_qty = good
			r.waste_qty = waste or 0
			r.waste_counted = 0 if waste is None else 1
		if r.start_time and cs_arg("start_time") and cs_arg("start_time")[:5] != cs_clock(r.start_time):
			r.start_time = cs_time(doc, cs_arg("start_time"), "start time")
		if r.end_time and cs_arg("time") and cs_arg("time")[:5] != cs_clock(r.end_time):
			r.end_time = cs_time(doc, cs_arg("time"), "finish time")
		for s in doc.stops:
			if s.run == r.name and ((r.start_time and str(s.stop_from)[:16] < str(r.start_time)[:16]) or (r.end_time and s.stop_to and str(s.stop_to)[:16] > str(r.end_time)[:16])):
				frappe.throw("There is a stop from " + cs_clock(s.stop_from) + " to " + cs_clock(s.stop_to) + " on this job. The new times leave it outside.")
	elif action == "remove":
		r = cs_run(doc, run_key)
		if r.daily_row:
			frappe.throw("This job is already on the daily record, so it stays here. Use Correct instead.")
		doc.set("stops", [s for s in doc.stops if s.run != r.name])
		doc.set("runs", [x for x in doc.runs if x.name != r.name])
	elif action == "count":
		at = cs_arg("count_time")
		if at not in ("08:00", "15:00"):
			frappe.throw("Choose the 08:00 or the 15:00 count.")
		if not cs_arg("by"):
			frappe.throw("Type who counted.")
		n = json.loads(cs_arg("n", "{}"))
		doc.set("counts", [c for c in doc.counts if c.count_time != at])
		for st in STATIONS:
			v = n.get(st)
			if v is not None and str(v).strip() != "":
				if not str(v).strip().isdigit():
					frappe.throw(cs_station(st) + ": type a whole number of jobs, or leave it blank.")
				doc.append("counts", {"count_time": at, "workstation": st, "jobs_waiting": int(str(v).strip()), "counted_by": cs_arg("by")})
	elif action == "people":
		for k in PEOPLE:
			if k in frappe.form_dict and k != "staff_counted":
				v = cs_arg(k)
				if k == "staff_present":
					v = cs_qty(k, "Staff present")
					doc.staff_counted = 0 if v is None else 1
					v = int(v or 0)
				doc.set(k, v)
	elif action == "breakdown":
		# A fault on a machine that has no job on it. A fault during a job is a stop on that job.
		if cs_arg("key"):
			s = [x for x in doc.stops if x.name == cs_arg("key")]
			if not s:
				frappe.throw("That breakdown is no longer on this sheet.")
			s = s[0]
		else:
			if cs_arg("station") not in STATIONS:
				frappe.throw("Choose the machine.")
			s = doc.append("stops", {"workstation": cs_arg("station"), "reason": "3 Breakdown", "stop_from": cs_time(doc, cs_arg("time"), "start of the fault")})
		if cs_arg("detail"):
			s.detail = cs_arg("detail")
		if not s.detail:
			frappe.throw("Say what is wrong.")
		if cs_arg("fixed_by"):
			s.fixed_by = cs_arg("fixed_by")
		if cs_arg("fixed_at") and not (s.run and not s.stop_to):
			s.stop_to = cs_time(doc, cs_arg("fixed_at"), "time it was fixed")
		s.still_open = 0 if s.stop_to else cs_cint(cs_arg("still_open", 0))
	elif action == "close":
		if not doc.runs:
			frappe.throw("There is nothing on this sheet yet.")
		bad = cs_problems(doc)
		if bad:
			frappe.throw("Not ready to close:<br>" + "<br>".join([frappe.utils.escape_html(x) for x in bad]))
		if not cs_arg("by"):
			frappe.throw("Type who is signing the sheet.")
		doc.status = "Closed"
		doc.closed_by_name = cs_arg("by")
		doc.closed_on = frappe.utils.now()
	elif action == "reopen":
		if doc.status != "Closed":
			frappe.throw("This sheet is already open.")
		doc.status = "Open"
		doc.closed_by_name = None
		doc.closed_on = None
	else:
		frappe.throw("Unknown action.")
	doc.save()
	return cs_view(doc, extra)


def cs_after(doc, r, at):
	"""A time on a job cannot be before the job started or before its last stop ended."""
	if at[:16] < str(r.start_time)[:16]:
		frappe.throw("It started at " + cs_clock(r.start_time) + ", so " + at[11:16] + " is too early.")
	for s in doc.stops:
		if s.run == r.name and s.stop_to and at[:16] < str(s.stop_to)[:16]:
			frappe.throw("It was stopped until " + cs_clock(s.stop_to) + ", so " + at[11:16] + " is too early.")


def cs_carry(doc, r, qty):
	to = cs_open_day(cs_next_day(doc.sheet_date), doc.shift, cs_cint(doc.is_test))
	if to.status == "Closed":
		frappe.throw("The next day's sheet is already closed, so the rest cannot be carried to it.")
	for x in to.runs:
		if x.workstation == r.workstation and x.job == r.job and x.status == "Planned":
			return to.name
	cs_new_run(to, r.workstation, cs_job(r.job_type, r.job), qty, r.uom, {"machine_no": r.machine_no, "note": "Carried from " + frappe.utils.formatdate(doc.sheet_date, "dd/MM/yyyy")})
	to.save()
	return to.name


def cs_main():
	action = frappe.form_dict.get("action")
	if action != "send":
		return cs_do(action)
	# Kept apart from the rest: this is the one action that writes outside the carton sheet.
	cs_gate()
	doc = cs_sheet(False)
	if doc.is_test:
		frappe.throw("This is a test sheet. It never goes to the daily record.")
	if doc.status != "Closed":
		frappe.throw("Close the sheet first.")
	res = cs_send(doc)
	doc.save()
	return cs_view(doc, {"sent": res})
# --- SHARED END ---


@frappe.whitelist()
def api(action=None):
	"""One entry point, so the live Server Script and this module answer the same calls."""
	return cs_main()
