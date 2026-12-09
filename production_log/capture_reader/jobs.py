"""Always-on capture reading: reader.py and learn.py run inside ERPNext as background jobs.

  upload   -> on_capture_saved queues read_capture_job for that capture (long queue, one job per capture)
  every 5' -> sweep re-queues captures still waiting, and claims stuck in Reading (vcl-intranet's minute poll)
  22:30    -> nightly_learn adds the night's lessons to the Note and saves the morning rules file

Nothing runs until Capture Reader Settings > Enabled is ticked and a Claude API key is saved there. Unticking it
stops every job at its next step; vcl-intranet's reader can then take over again (both claim through the same
Server Script, so they never read the same capture twice). Plan: docs/transitional/capture_reader/SERVER_READER.md.
"""
import datetime as dt
import json

import frappe

from production_log.capture_reader import rules

SETTINGS = "Capture Reader Settings"
PCAP = "Daily Production Capture"
JOB = "production_log.capture_reader.jobs.read_capture_job"


# ---------------------------------------------------------------- settings and the service user


def settings():
	if not frappe.db.exists("DocType", SETTINGS):
		return None
	return frappe.get_cached_doc(SETTINGS)


def is_on(s=None):
	s = s or settings()
	return bool(s and s.enabled)


def api_key(s):
	key = s.get_password("anthropic_api_key", raise_exception=False)
	if not key:
		raise RuntimeError("No Claude API key in Capture Reader Settings.")
	return key


def client(s):
	import anthropic

	# max_retries: the SDK retries rate limits, overloads and dropped connections itself (default 2).
	return anthropic.Anthropic(api_key=api_key(s), max_retries=2)


def use_settings(s):
	"""Point the copied reader at this site: models from Settings, readings signed as the server."""
	from production_log.capture_reader import learn as L
	from production_log.capture_reader import reader as R

	strong = (s.strong_model or "").strip() or R.MODEL
	cheap = (s.cheap_model or "").strip() or R.CHEAP_MODEL
	R.MODEL, R.CHEAP_MODEL = strong, cheap
	R.EFFORT = {strong: "high", cheap: "high"}
	R.READER_NAME = "server"
	L.MODEL = strong
	return R, L


class as_service_user:
	"""Run as the service user, so readings and Note edits are signed by it, not by whoever uploaded."""

	def __init__(self, s):
		self.user = (s.service_user or "").strip() or "Administrator"

	def __enter__(self):
		self.before = frappe.session.user
		frappe.set_user(self.user)

	def __exit__(self, *exc):
		frappe.set_user(self.before)


def note(s, text):
	"""Last thing the reader did, shown on the Settings page."""
	frappe.db.set_single_value(SETTINGS, "last_activity", ("%s  %s" % (frappe.utils.now(), text))[:1000])
	frappe.db.commit()


# ---------------------------------------------------------------- reading


def on_capture_saved(doc, method=None):
	"""doc_events hook on Daily Production Capture. Queues a read once the capture has photos and no reader has it."""
	if doc.get("read_status") or not doc.get("photos"):
		return
	if not is_on():
		return
	enqueue_read(doc.name)


def enqueue_read(capture, force=False):
	frappe.enqueue(
		JOB,
		queue="long",
		timeout=1500,
		job_id="capture-reader::" + capture,
		deduplicate=True,  # a capture saved twice in a row is read once
		enqueue_after_commit=True,
		capture=capture,
		force=force,
	)


def reads_today():
	return frappe.db.count(PCAP, {"read_on": [">=", frappe.utils.nowdate() + " 00:00:00"], "read_status": ["is", "set"]})


def read_capture_job(capture, force=False):
	s = settings()
	if not is_on(s):
		return
	if not rules.in_reading_hours(rules.now_eat(), s.reading_from_hour, s.reading_to_hour):
		return  # the first sweep inside the hours picks it up
	if s.daily_capture_limit and reads_today() >= s.daily_capture_limit:
		note(s, "Daily limit of %s captures reached; %s waits for tomorrow." % (s.daily_capture_limit, capture))
		return
	if not frappe.get_all("Daily Production Capture Photo", filters={"parent": capture, "parenttype": PCAP}, limit=1):
		return  # photos not attached yet; the save that adds them queues it again
	R, _ = use_settings(s)
	from production_log.capture_reader.local_erp import LocalErp

	with as_service_user(s):
		erp = LocalErp()
		got = erp.call("capture_reader", action="claim", capture=capture, force="1" if force else "")
		if not got.get("ok"):
			return  # vcl-intranet, another worker or a person has it
		cap = got["capture"]
		cap["date"] = str(cap["date"])[:10]
		try:
			ctx = R.context(erp)
			n = R.read_capture(erp, client(s), ctx, cap, False, bool(force))
			note(s, "Read %s (%s): %d line(s)." % (capture, cap.get("station"), n))
		except Exception as e:
			frappe.db.rollback()
			frappe.log_error(title="Capture reader: %s" % capture, message=frappe.get_traceback())
			erp.call("capture_reader", action="fail", capture=capture, note=str(e)[:400])
			note(s, "FAILED %s: %s" % (capture, str(e)[:300]))


def sweep():
	"""Every 5 minutes: queue what is waiting, and free claims stuck in Reading (a reader died mid-capture)."""
	s = settings()
	if not is_on(s) or not rules.in_reading_hours(rules.now_eat(), s.reading_from_hour, s.reading_to_hour):
		return
	from production_log.capture_reader import reader as R
	from production_log.capture_reader.local_erp import LocalErp

	now = frappe.utils.now_datetime()
	stuck = frappe.get_all(
		PCAP,
		filters=[
			["read_status", "=", "Reading"],
			["read_on", "<", rules.stale_before(now, s.stale_claim_minutes)],
			["read_on", ">", now - dt.timedelta(days=1)],  # never re-read old ones left in Reading long ago
		],
		pluck="name",
	)
	for name in stuck:
		enqueue_read(name, force=True)
	with as_service_user(s):
		waiting = LocalErp().call("capture_reader", action="queue", since=R.SINCE) or []
	for cap in waiting:
		if cap.get("photos"):
			enqueue_read(cap["name"])


# ---------------------------------------------------------------- nightly lessons


def nightly_learn():
	"""Hourly at :30; does its work on the 22:30 EAT tick only (the scheduler's clock may not be Nairobi's)."""
	s = settings()
	if is_on(s) and rules.is_learning_time(rules.now_eat()):
		learn(s)


def learn(s=None, dry_run=False):
	"""learn.py's main(), with the Note and the last-run mark in ERPNext. Always leaves a dated rules file."""
	s = s or settings()
	R, L = use_settings(s)
	from production_log.capture_reader.local_erp import LocalErp

	today = rules.now_eat().date()
	started = frappe.utils.now()
	since = str(s.lessons_last_run or (today - dt.timedelta(days=1)).isoformat())
	added, summary = [], ""
	with as_service_user(s):
		erp = LocalErp()
		fixes, rejects = L.corrections(erp, since)
		row = L.get_note(erp)
		have = L.lessons_in(row["content"]) if row else []
		advance = True
		if (fixes or rejects) and len(have) >= L.MAX_LESSONS:
			summary = "The Note already has %d rules (the most the reader takes): nothing added. Tidy the Note." % len(have)
			advance = False
		elif fixes or rejects:
			new, summary, _ = L.propose(client(s), have, fixes, rejects, model=L.MODEL)
			added = L.lesson_paras(new, today)
		if dry_run:
			return {"since": since, "fixes": len(fixes), "rejects": len(rejects), "would_add": added, "summary": summary}
		if added:
			import html

			body = "".join("<p>%s</p>" % html.escape(p) for p in added)
			if row:
				doc = frappe.get_doc("Note", row["name"])
				doc.content = (doc.content or L.HEADER) + body
				doc.save(ignore_permissions=True)
			else:
				frappe.get_doc({"doctype": "Note", "title": L.NOTE_TITLE, "public": 0, "content": L.HEADER + body}).insert(
					ignore_permissions=True
				)
			have = have + added
		save_rules_file(today, added, have, summary)
	if advance:
		frappe.db.set_single_value(SETTINGS, "lessons_last_run", started)
	note(s, "Lessons since %s: %d corrected, %d rejected, %d rule(s) added." % (since, len(fixes), len(rejects), len(added)))
	return {"added": added, "summary": summary}


def save_rules_file(day, added, lessons, summary):
	"""The file the 10:00 report email attaches (newest File named capture_reader_rules_...)."""
	frappe.get_doc(
		{
			"doctype": "File",
			"file_name": rules.rules_file_name(day),
			"is_private": 1,
			"content": rules.rules_markdown(day, added, lessons, summary),
		}
	).save(ignore_permissions=True)
	frappe.db.commit()


# ---------------------------------------------------------------- buttons on the Settings page


@frappe.whitelist()
def start_dry_run(captures=20):
	"""Read recent captures that already have approved lines, file nothing, and save what was read for comparison."""
	frappe.only_for("System Manager")
	frappe.enqueue("production_log.capture_reader.jobs.dry_run_job", queue="long", timeout=3600, captures=int(captures))
	return "Dry run queued. The result is saved as a File named capture_reader_dry_run_... and shown under Last activity."


def dry_run_job(captures=20):
	s = settings()
	R, _ = use_settings(s)
	from production_log.capture_reader.local_erp import LocalErp

	names = frappe.get_all(
		"VCL Capture Reading", filters={"status": "Approved"}, pluck="capture", order_by="creation desc", limit=500
	)
	picked = list(dict.fromkeys(n for n in names if n))[:captures]
	out = []
	R.LAST_DRY.clear()
	with as_service_user(s):
		erp = LocalErp()
		ctx = R.context(erp)
		c = client(s)
		for name in picked:
			cap = frappe.db.get_value(PCAP, name, ["name", "date", "shift", "station", "notes"], as_dict=True)
			if not cap:
				continue
			cap = json.loads(frappe.as_json(cap))
			cap["date"] = str(cap["date"])[:10]
			cap["photos"] = frappe.get_all(
				"Daily Production Capture Photo", filters={"parent": name, "parenttype": PCAP}, pluck="photo", order_by="idx"
			)
			try:
				R.read_capture(erp, c, ctx, cap, True, False)
			except Exception as e:
				R.LAST_DRY.append({"capture": name, "error": str(e)[:400]})
		for got in R.LAST_DRY:
			approved = frappe.get_all(
				"VCL Capture Reading",
				filters={"capture": got["capture"], "status": "Approved"},
				fields=["name", "target", "data", "photo_no"],
			)
			out.append({"read_now": got, "approved_before": approved})
	frappe.get_doc(
		{
			"doctype": "File",
			"file_name": "capture_reader_dry_run_%s.json" % rules.now_eat().strftime("%Y-%m-%d_%H%M"),
			"is_private": 1,
			"content": frappe.as_json(out),
		}
	).save(ignore_permissions=True)
	note(s, "Dry run done: %d capture(s) read, nothing filed." % len(out))


@frappe.whitelist()
def learn_now(dry_run=1):
	"""Run the lessons step now (dry run by default: shows what it would add, writes nothing)."""
	frappe.only_for("System Manager")
	return learn(dry_run=frappe.utils.cint(dry_run))


# ---------------------------------------------------------------- hourly auto-approval


def hourly_auto_approve():
	"""Hourly at :15, in reading hours, when Capture Reader Settings > Auto-approve clean lines is ticked.
	Approves the readings nobody needs to look at (rules.why_not_auto), signed by the service user, so the
	10:00 email can list them. Ruling never goes through here."""
	s = settings()
	if not is_on(s) or not s.get("auto_approve") or not rules.in_reading_hours(rules.now_eat(), s.reading_from_hour, s.reading_to_hour):
		return
	auto_approve(s)


def auto_approve(s=None, dry_run=False):
	from production_log.capture_reader.local_erp import LocalErp

	s = s or settings()
	erp = LocalErp()
	today = frappe.utils.nowdate()
	done, failed = [], []
	with as_service_user(s):
		lst = erp.call("capture_reader", action="list", **{"from": frappe.utils.add_days(today, -int(s.get("auto_approve_days") or 14)), "to": today})
		caps = lst.get("captures") or []
		machines = [m["name"] for m in lst.get("machines") or []]
		eb = [r for c in caps for r in c.get("readings") or [] if r.get("status") == "Pending" and r.get("target") in rules.EB_TAB]
		plans = {}
		if eb:
			for x in (erp.call("production_logs", action="plan", rows=[rules.eb_row(r) for r in eb]) or {}).get("results") or []:
				plans[x.get("row_id")] = x
		pick = rules.auto_pick(caps, plans, machines)
		if dry_run:
			return {"would_approve": [r["name"] for r in pick]}
		for t in rules.STAGE_ORDER:
			rows = [r for r in pick if r["target"] == t]
			if not rows:
				continue
			if t in rules.EB_TAB:
				try:
					res = erp.call("production_logs", action="post", rows=[rules.eb_row(r) for r in rows], post_good_only=1)
					marks = []
					for x in res.get("results") or []:
						if x.get("ok") and x.get("entries"):
							marks.append({"name": x["row_id"], "entries": x["entries"]})
						else:
							failed.append(x.get("row_id"))
					if marks:
						erp.call("capture_reader", action="mark", marks=marks)
						done += [m["name"] for m in marks]
				except Exception:
					frappe.db.rollback()
					frappe.log_error(title="Capture auto-approve: %s" % t, message=frappe.get_traceback())
					failed += [r["name"] for r in rows]
			else:
				for r in rows:  # one at a time, so one bad line does not hold back the others
					try:
						erp.call("capture_reader", action="approve", names=[r["name"]])
						done.append(r["name"])
					except Exception:
						frappe.db.rollback()
						failed.append(r["name"])
	if done or failed:
		note(s, "auto-approved %d line(s)%s" % (len(done), (", %d not approved: %s" % (len(failed), ", ".join(failed[:10]))) if failed else ""))
	return {"approved": done, "failed": failed}


@frappe.whitelist()
def auto_approve_preview():
	"""Settings page button: which lines the next run would approve, without approving anything."""
	frappe.only_for("System Manager")
	return auto_approve(settings(), dry_run=True)
