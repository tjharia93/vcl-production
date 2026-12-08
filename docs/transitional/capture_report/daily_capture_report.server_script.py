# Daily production capture report: Server Script body (live-only, see README.md).
#
# Live records built from this one file:
#   - "Capture Daily Report"          Scheduler Event, Cron "0 10 * * *" (site time zone, Africa/Nairobi)
#   - "Capture Daily Report Preview"  API, api_method capture_daily_report (MODE = "api")
#
# safe_exec rules apply: no imports, no names starting with an underscore.
# It reads only. The one thing it does is send an email.
# Source: tjharia93/vcl-production docs/transitional/capture_report/

MODE = "scheduler"   # the API copy sets "api"

RECIPIENTS = ["tanuj.haria@vimit.com"]
SITE = "https://vimitconverters.frappe.cloud"
APPROVAL_PAGE = SITE + "/production-v3/scanned"
DAY_PAGE = SITE + "/production-v3/daily"

# Same list the /capture page uses for its In / Missing panel (REPORTING there).
REPORTING = ["Carton", "Computer Paper", "ETR", "Label", "Offset", "Mono Boxes", "Ruling",
             "Folding / Inserts / Packing", "General Stationery", "Stores - Inks", "Finished Goods"]

# Optional attachment: the reader's current rule set. Off until the reader uploads it.
# When on, the newest File whose file_name starts with RULES_PREFIX goes with the email.
# learn.py (or the in-app reader later) uploads it after its 22:30 run, e.g. capture_reader_rules_2026-12-07.md.
ATTACH_RULES = False
RULES_PREFIX = "capture_reader_rules"

# Overrides: the approval posts despite short stock and flags the reading. Until the custom field
# override (Check) / override_note exist live, the flag is the result text starting "OVERRIDE:".
OVERRIDE_PREFIX = "OVERRIDE:"
REPORT_TIME = "10:00:00"   # overrides approved between yesterday and today at this time

# Lines approved by the hourly auto-approval (Capture Reader Settings > Auto-approve Clean Lines) are signed
# by the reader's service user; they are listed so a person sees every line nobody looked at.
AUTO_USER = "capture.reader@vimit.com"

BADGE = {"Approved": '<span style="color:#1B7A45;font-weight:bold">&#10003; approved</span>',
         "Pending": '<span style="color:#B86B00;font-weight:bold">&#9203; pending</span>',
         "Duplicate": '<span style="color:#8A909E">= iPad</span>'}

TREND_DAYS = 6       # working days in the "not uploaded" grid
DONE_READ = ["Read", "Nothing found"]


def esc(s):
    s = "" if s is None else str(s)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def area_of(station):
    return str(station or "Other").split(" · ")[0].strip() or "Other"


def area_rank(a):
    return REPORTING.index(a) if a in REPORTING else len(REPORTING)


def is_override(r):
    return bool(r.get("override")) or str(r.result or "").startswith(OVERRIDE_PREFIX)


def override_text(r):
    if r.get("override_note"):
        return r.override_note
    t = str(r.result or "")
    if t.startswith(OVERRIDE_PREFIX):
        t = t[len(OVERRIDE_PREFIX):]
    return t.strip()


def ds(d):
    return str(frappe.utils.getdate(d))


WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def nice(d):
    # strftime is not usable in safe_exec (it imports), so the label is built by hand.
    d = frappe.utils.getdate(d)
    return WEEKDAYS[d.weekday()] + " " + str(d.day).zfill(2) + " " + MONTHS[d.month - 1]


def working_days_back(start, n, have):
    # Mon to Sat are working days; a Sunday counts only if something was uploaded for it.
    out = []
    d = frappe.utils.getdate(start)
    guard = 0
    while len(out) < n and guard < 40:
        if d.weekday() != 6 or ds(d) in have:
            out.append(ds(d))
        d = frappe.utils.add_days(d, -1)
        d = frappe.utils.getdate(d)
        guard += 1
    return out


def report_day(today, have):
    # The production day the 10:00 report is about: the last working day before today.
    return working_days_back(frappe.utils.add_days(today, -1), 1, have)[0]


def load(since):
    caps = frappe.get_all("Daily Production Capture",
                          filters={"date": [">=", since]},
                          fields=["name", "date", "shift", "station", "read_status", "creation"],
                          limit_page_length=0)
    capmap = {}
    for c in caps:
        capmap[c.name] = c
    rds = frappe.get_all("VCL Capture Reading",
                         fields=["name", "capture", "status", "target", "production_date", "shift",
                                 "summary", "result", "approved_by", "approved_on", "photo_no"],
                         limit_page_length=0)
    return {"caps": caps, "capmap": capmap, "rds": rds}


def build(today):
    since = frappe.utils.add_days(today, -30)
    data = load(since)
    caps = data["caps"]
    capmap = data["capmap"]
    rds = data["rds"]
    have = set([ds(c.date) for c in caps])
    day = report_day(today, have)
    days = working_days_back(day, TREND_DAYS, have)

    # Uploads by day and area
    up = {}
    for c in caps:
        k = ds(c.date)
        a = area_of(c.station)
        up.setdefault(k, {}).setdefault(a, []).append(c)

    # Readings for the report day, by area
    st = {"Approved": 0, "Pending": 0, "Rejected": 0, "Duplicate": 0}
    by_area = {}
    lines = []
    pending_all = {}
    overrides = []
    auto = []
    auto_user = auto_approver()
    win_from = ds(frappe.utils.add_days(today, -1)) + " " + REPORT_TIME
    win_to = ds(today) + " " + REPORT_TIME
    for r in rds:
        cap = capmap.get(r.capture)
        a = area_of(cap.station) if cap else "Other"
        pd = ds(r.production_date) if r.production_date else (ds(cap.date) if cap else "")
        if is_override(r) and r.approved_on and win_from <= str(r.approved_on)[:19] < win_to:
            overrides.append([r, cap, pd])
        if r.status == "Approved" and r.approved_by == auto_user and r.approved_on and win_from <= str(r.approved_on)[:19] < win_to:
            auto.append([r, cap, pd])
        if r.status == "Pending":
            pa = pending_all.setdefault(pd, {})
            pa[a] = pa.get(a, 0) + 1
        if pd != day:
            continue
        s = r.status if r.status in st else "Pending"
        st[s] = st[s] + 1
        row = by_area.setdefault(a, {"Approved": 0, "Pending": 0, "Rejected": 0, "Duplicate": 0})
        row[s] = row[s] + 1
        if s != "Rejected":
            lines.append([a, (cap.station if cap else a), (r.shift or (cap.shift if cap else "") or "Day Shift"), r])

    todays = up.get(day, {})
    missing = [a for a in REPORTING if a not in todays]
    unread = [c for c in caps if ds(c.date) == day and (c.read_status or "") not in DONE_READ]

    # ---------- HTML ----------
    td = 'style="padding:4px 8px;border-bottom:1px solid #e3e6ee"'
    th = 'style="padding:4px 8px;border-bottom:2px solid #2B3990;text-align:left;background:#EEF0FB"'
    num = 'style="padding:4px 8px;border-bottom:1px solid #e3e6ee;text-align:right"'
    h = []
    h.append('<div style="font-family:Arial,sans-serif;font-size:14px;color:#1C1C1E;max-width:760px">')
    h.append('<h2 style="color:#2B3990;margin:0 0 4px">Production capture: ' + esc(nice(day)) + '</h2>')
    h.append('<p style="margin:0 0 12px;color:#4A4F5C">Report of ' + esc(nice(today)) +
             ' 10:00. Sheets uploaded for ' + str(len(REPORTING) - len(missing)) + ' of ' +
             str(len(REPORTING)) + ' areas. Lines read: <b>' + str(st["Approved"]) + ' approved</b>, <b>' +
             str(st["Pending"]) + ' pending</b>, ' + str(st["Rejected"]) + ' rejected, ' +
             str(st["Duplicate"]) + ' duplicate.' +
             (' <b style="color:#C0392B">' + str(len(overrides)) + ' override(s)</b> since the last report.' if overrides else '') +
             '</p>')

    # 0. Overrides: approvals that posted despite short stock, since the last report
    if overrides:
        h.append('<h3 style="color:#C0392B;margin:16px 0 4px">Overrides since the last report: ' + str(len(overrides)) + '</h3>')
        h.append('<table style="border-collapse:collapse;width:100%"><tr><th ' + th + '>Reading</th><th ' + th +
                 '>Day</th><th ' + th + '>Station</th><th ' + th + '>What was overridden</th><th ' + th + '>Approved by</th></tr>')
        overrides.sort(key=lambda x: str(x[0].approved_on))
        for o in overrides:
            r = o[0]
            h.append('<tr><td ' + td + '>' + esc(r.name) + '</td><td ' + td + '>' + esc(nice(o[2]) if o[2] else "") +
                     '</td><td ' + td + '>' + esc(o[1].station if o[1] else "") + '</td><td ' + td + '>' +
                     esc(override_text(r)) + '</td><td ' + td + '>' + esc(r.approved_by or "") + '</td></tr>')
        h.append('</table>')

    # 0a. Approved automatically: nobody looked at these, so they are listed one by one
    if auto:
        h.append('<h3 style="color:#2B3990;margin:16px 0 4px">Approved automatically since the last report: ' + str(len(auto)) + '</h3>')
        h.append('<p style="margin:0 0 4px;color:#4A4F5C;font-size:12px">Reader sure, no doubt, stock check passed. '
                 'Ruling is never approved automatically. To stop it, untick Auto-approve Clean Lines in Capture Reader Settings.</p>')
        h.append('<table style="border-collapse:collapse;width:100%"><tr><th ' + th + '>Reading</th><th ' + th +
                 '>Day</th><th ' + th + '>Station</th><th ' + th + '>Line</th><th ' + th + '>Posted</th></tr>')
        auto.sort(key=lambda x: (x[2], str(x[0].approved_on)))
        for o in auto:
            r = o[0]
            h.append('<tr><td ' + td + '>' + esc(r.name) + '</td><td ' + td + '>' + esc(nice(o[2]) if o[2] else "") +
                     '</td><td ' + td + '>' + esc(o[1].station if o[1] else "") + '</td><td ' + td + '>' +
                     esc(r.summary or "") + '</td><td ' + td + '>' + esc(r.result or "") + '</td></tr>')
        h.append('</table>')

    # 0b. What the sheets say happened (approved and not yet approved)
    h.append('<h3 style="color:#2B3990;margin:16px 0 4px">Production read from the sheets, ' + esc(nice(day)) + '</h3>')
    h.append('<p style="margin:0 0 4px;color:#4A4F5C;font-size:12px">' + BADGE["Approved"] + ' approved and posted, ' +
             BADGE["Pending"] + ' read but not approved yet, ' + BADGE["Duplicate"] +
             ' already posted from the iPad. Rejected lines are left out.</p>')
    if lines:
        lines.sort(key=lambda x: (area_rank(x[0]), x[1], x[2], x[3].photo_no or 0))
        h.append('<table style="border-collapse:collapse;width:100%"><tr><th ' + th + '>Station</th><th ' + th +
                 '>Shift</th><th ' + th + '>What was read</th><th ' + th + '></th><th ' + th + '>Posted as</th></tr>')
        last_area = None
        for ln in lines:
            r = ln[3]
            if ln[0] != last_area:
                last_area = ln[0]
                h.append('<tr><td colspan="5" style="padding:8px 8px 2px;font-weight:bold;color:#1D2766">' + esc(ln[0]) + '</td></tr>')
            s = r.status if r.status in BADGE else "Pending"
            h.append('<tr><td ' + td + '>' + esc(ln[1]) + '</td><td ' + td + '>' + esc(str(ln[2]).split(" ")[0]) +
                     '</td><td ' + td + '>' + esc(r.summary or r.target) + '</td><td ' + td + '>' + BADGE[s] +
                     '</td><td ' + td + '>' + esc((r.result or "") if s == "Approved" else "") + '</td></tr>')
        h.append('</table>')
    else:
        h.append('<p style="margin:0">Nothing read for this day yet.</p>')

    # 1. Not uploaded
    h.append('<h3 style="color:#C0392B;margin:16px 0 4px">Not uploaded for ' + esc(nice(day)) + '</h3>')
    if missing:
        h.append('<p style="margin:0">' + esc(", ".join(missing)) + '</p>')
    else:
        h.append('<p style="margin:0">Every area has uploaded.</p>')
    if unread:
        h.append('<p style="margin:4px 0 0;color:#B86B00">' + str(len(unread)) +
                 ' uploaded sheet(s) not read yet: ' +
                 esc(", ".join([area_of(c.station) + " (" + (c.read_status or "waiting") + ")" for c in unread])) + '</p>')

    # 2. By area for the day
    h.append('<h3 style="color:#2B3990;margin:16px 0 4px">By area, ' + esc(nice(day)) + '</h3>')
    h.append('<table style="border-collapse:collapse;width:100%"><tr><th ' + th + '>Area</th><th ' + th +
             '>Sheets</th><th ' + th + '>Approved</th><th ' + th + '>Pending</th><th ' + th +
             '>Rejected</th><th ' + th + '>Duplicate</th></tr>')
    areas = list(REPORTING) + sorted([a for a in set(list(todays.keys()) + list(by_area.keys())) if a not in REPORTING])
    for a in areas:
        sheets = todays.get(a, [])
        row = by_area.get(a, {"Approved": 0, "Pending": 0, "Rejected": 0, "Duplicate": 0})
        if sheets:
            shifts = {}
            for c in sheets:
                sh = (c.shift or "Day Shift").split(" ")[0]
                shifts[sh] = shifts.get(sh, 0) + 1
            sheet_txt = ", ".join([str(shifts[k]) + " " + k.lower() for k in sorted(shifts.keys())])
        else:
            sheet_txt = '<span style="color:#C0392B;font-weight:bold">Missing</span>'
        h.append('<tr><td ' + td + '>' + esc(a) + '</td><td ' + td + '>' + sheet_txt + '</td><td ' + num + '>' +
                 str(row["Approved"]) + '</td><td ' + num + '>' +
                 ('<b style="color:#B86B00">' + str(row["Pending"]) + '</b>' if row["Pending"] else '0') +
                 '</td><td ' + num + '>' + str(row["Rejected"]) + '</td><td ' + num + '>' + str(row["Duplicate"]) + '</td></tr>')
    h.append('</table>')

    # 3. Pending backlog, all days
    total_pending = sum([sum(v.values()) for v in pending_all.values()])
    h.append('<h3 style="color:#B86B00;margin:16px 0 4px">Waiting for approval, all days: ' + str(total_pending) + ' lines</h3>')
    if total_pending:
        h.append('<table style="border-collapse:collapse;width:100%"><tr><th ' + th + '>Production day</th><th ' + th +
                 '>Pending lines by area</th><th ' + th + '>Total</th></tr>')
        for pd in sorted(pending_all.keys()):
            parts = pending_all[pd]
            txt = ", ".join([a + " " + str(parts[a]) for a in sorted(parts.keys())])
            h.append('<tr><td ' + td + '>' + esc(nice(pd) if pd else "No date") + '</td><td ' + td + '>' + esc(txt) +
                     '</td><td ' + num + '>' + str(sum(parts.values())) + '</td></tr>')
        h.append('</table>')
    h.append('<p style="margin:6px 0 0"><a href="' + APPROVAL_PAGE + '">Open the approval page</a></p>')

    # 5. Not uploaded, last working days
    h.append('<h3 style="color:#2B3990;margin:16px 0 4px">Uploads, last ' + str(len(days)) + ' working days</h3>')
    h.append('<table style="border-collapse:collapse"><tr><th ' + th + '>Area</th>')
    for d in days[::-1]:
        h.append('<th ' + th + '>' + esc(nice(d)) + '</th>')
    h.append('</tr>')
    for a in REPORTING:
        h.append('<tr><td ' + td + '>' + esc(a) + '</td>')
        for d in days[::-1]:
            n = len(up.get(d, {}).get(a, []))
            cell = str(n) if n else '<span style="color:#C0392B">&#10007;</span>'
            h.append('<td ' + num + '>' + cell + '</td>')
        h.append('</tr>')
    h.append('</table>')

    h.append('<p style="margin:16px 0 0;color:#8A909E;font-size:12px">Sheets are counted by the date chosen on upload. '
             'Lines count by their production date. Day view: <a href="' + DAY_PAGE + '">' + DAY_PAGE + '</a></p>')
    h.append('</div>')

    subject = ("Production capture " + nice(day) + ": " + str(st["Approved"]) + " approved, " +
               str(st["Pending"]) + " pending, " + str(len(missing)) + " areas not uploaded" +
               (", " + str(len(overrides)) + " overrides" if overrides else "") +
               (", " + str(len(auto)) + " auto-approved" if auto else ""))
    return {"day": day, "subject": subject, "html": "".join(h), "missing": missing, "counts": st,
            "pending_total": total_pending, "overrides": [o[0].name for o in overrides], "auto_approved": [o[0].name for o in auto]}


def auto_approver():
    u = frappe.db.get_single_value("Capture Reader Settings", "service_user")
    return u or AUTO_USER


def rules_file():
    if not ATTACH_RULES:
        return None
    rows = frappe.get_all("File", filters={"file_name": ["like", RULES_PREFIX + "%"]},
                          fields=["name", "file_name", "creation"], order_by="creation desc",
                          limit_page_length=1)
    return rows[0] if rows else None


def send(rep):
    message = rep["html"]
    attachments = []
    f = rules_file()
    if f:
        attachments = [{"fid": f.name}]
        message = message + ('<p style="color:#8A909E;font-size:12px">Attached: reading rules ' +
                             esc(f.file_name) + ' (uploaded ' + esc(str(f.creation)[:16]) + ').</p>')
    # No **kwargs: RestrictedPython routes those through a guard Frappe may not provide.
    frappe.sendmail(recipients=RECIPIENTS, subject=rep["subject"], message=message,
                    attachments=attachments, now=True)


if MODE == "scheduler":
    send(build(frappe.utils.today()))
else:
    rep = build(frappe.form_dict.get("today") or frappe.utils.today())
    if frappe.form_dict.get("send"):
        send(rep)
    frappe.response["message"] = rep
