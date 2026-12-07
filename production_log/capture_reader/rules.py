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
