"""Pure rules of the server-side capture reader: no frappe, no network, so they run under plain unittest.

The reader itself (reader.py, learn.py) is the vcl-intranet code, copied unchanged in what it reads and how;
jobs.py runs it inside ERPNext. What is decided here is only *when* it runs and what the morning rules file says.
"""
import datetime as dt
from zoneinfo import ZoneInfo

EAT = ZoneInfo("Africa/Nairobi")
LEARN_HOUR = 22  # the nightly lessons run at 22:30 EAT, after the reader's last read of the day (as learn.py's cron did)
RULES_FILE_PREFIX = "capture_reader_rules_"  # the 10:00 report attaches the newest File whose name starts with this


def now_eat(utc_now=None):
	"""The time in Nairobi, whatever the server's own clock or time zone."""
	utc_now = utc_now or dt.datetime.now(dt.timezone.utc)
	if utc_now.tzinfo is None:
		utc_now = utc_now.replace(tzinfo=dt.timezone.utc)
	return utc_now.astimezone(EAT)


def in_reading_hours(when, start_hour, end_hour):
	"""True from start_hour:00 up to (not including) end_hour:00, EAT. vcl-intranet read 06:00 to 22:59."""
	start_hour = int(start_hour or 0)
	end_hour = int(end_hour or 0)
	if end_hour <= start_hour:  # unset (a Single saved before the fields existed reads 0 / 0) or nonsense: the default
		start_hour, end_hour = 6, 23
	return start_hour <= when.hour < end_hour


def is_learning_time(when):
	"""The hourly :30 tick that falls at 22:30 EAT."""
	return when.hour == LEARN_HOUR


def stale_before(now, minutes):
	"""Claims older than this are taken to be stuck: the reader that took them died or was switched off."""
	return now - dt.timedelta(minutes=int(minutes or 15))


def rules_file_name(day):
	return "%s%s.md" % (RULES_FILE_PREFIX, day.isoformat())


def rules_markdown(day, added, lessons, summary=""):
	"""The morning rules file: what was learned overnight first, then every rule the reader now follows."""
	out = ["# Capture reader rules, %s" % day.strftime("%d-%m-%Y"), ""]
	out.append("## Added overnight (%d)" % len(added))
	out.append("")
	if summary:
		out += [summary.strip(), ""]
	out += ["- " + a for a in added] if added else ["Nothing new last night."]
	out += ["", "## All rules the reader follows (%d)" % len(lessons), ""]
	out += ["- " + x for x in lessons] if lessons else ["No rules yet."]
	out += ["", "They live in the ERPNext Note \"Capture Reader Lessons\". Delete a line there to drop a rule.", ""]
	return "\n".join(out)


# ---------------------------------------------------------------- hourly auto-approval (Tanuj 08/12/2026)
# A line goes through without a person only when nothing about it needs one. Ruling never does: it issues reel paper.
EB_TAB = {"eb_printing": "printing", "eb_folding": "folding", "eb_inserts": "inserts", "eb_packing": "packing"}
STAGE_ORDER = ["eb_printing", "eb_folding", "eb_inserts", "eb_packing", "floor", "other"]
NOT_YET = ("Likely repeat", "Changed since approval")
DONE_READING = ("Read", "Nothing found")


def eb_row(r):
	"""The row Production Logs plans and posts for an exercise-book reading (same as the scanned sheets page sends)."""
	d = r.get("data") or {}
	return {
		"row_id": r["name"], "tab": EB_TAB[r["target"]], "date": str(r.get("production_date") or "")[:10], "shift": r.get("shift") or "",
		"name": d.get("name") or "", "machine": d.get("machine") or "", "from": d.get("from") or "M",
		"brand": d.get("brand") or "", "size": d.get("size") or "", "pages": d.get("pages") or "", "ruling": d.get("ruling") or "",
		"qty": d.get("qty") or "", "loose": d.get("loose") or "", "school": 1 if str(d.get("school") or "") == "1" else 0,
		"note": "Reading %s read from photo %s (approved automatically)" % (r["name"], r.get("capture") or ""),
	}


def why_not_auto(r, read_status, plan=None, machines=()):
	"""Empty when the reading can be approved with no one looking; else the first reason it waits for a person."""
	d = r.get("data") or {}
	t = r.get("target") or ""
	if r.get("status") != "Pending":
		return "not pending"
	if t not in STAGE_ORDER:
		return "ruling and transfers are always checked by a person" if t else "no kind"
	if read_status not in DONE_READING:
		return "sheet still being read"
	if str(d.get("_hold") or "").strip():
		return "on hold"
	if (r.get("confidence") or "") == "Low":
		return "reader unsure"
	if str(r.get("doubts") or "").strip():
		return "reader doubt"
	if str(r.get("result") or "").startswith(NOT_YET):
		return "possible repeat or changed since approval"
	if t in EB_TAB:
		if not plan:
			return "stock check not run"
		if plan.get("errors"):
			return "stock check fails"
		if plan.get("dup"):
			return "already posted"
		if any("New item" in w for w in plan.get("warnings") or []):
			return "would create a new item"
	if t == "floor":
		if str(d.get("machine") or "").strip().lower() not in {m.lower() for m in machines}:
			return "no machine"
		if not str(d.get("customer") or "").strip() or not str(d.get("job") or "").strip():
			return "no customer or job"
	return ""


def auto_pick(captures, plans, machines):
	"""Readings to approve now, in stage order (printing, folding, inserts, packing, then floor and other lines).
	captures: the capture_reader list (each with read_status and readings); plans: Production Logs plan results by row_id."""
	out = []
	for c in captures:
		for r in c.get("readings") or []:
			if not why_not_auto(r, c.get("read_status"), plans.get(r.get("name")), machines):
				out.append(r)
	out.sort(key=lambda r: (STAGE_ORDER.index(r["target"]), str(r.get("production_date") or ""), 0 if r.get("shift") == "Day Shift" else 1, r["name"]))
	return out
