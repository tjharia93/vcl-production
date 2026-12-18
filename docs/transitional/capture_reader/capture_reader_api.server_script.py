# Server Script "Capture Reader API" (type API, method capture_reader)  ->  /api/method/capture_reader
# Scanned sheets: the photo reader (reader.py on vcl-intranet) files what it read from a Daily Production Capture
# as VCL Capture Reading rows (status Pending). People check them on /production-v3/scanned and approve.
# actions: queue | claim | submit | fail | list | save | reject | reopen | mark | approve | set_aside | recheck | retag | move_photo | reread
# Exercise-book rows (eb_*) are posted by the page through production_logs (action post), then recorded here with "mark".
# Ruling, floor and other rows are written by "approve" here. test=1 writes, then throws so nothing is kept.
# Sandbox rules (safe_exec): no imports, no names starting with "_", no "x[k] += 1", no tuple-unpacking assignment.

PCAP = "Daily Production Capture"
READ = "VCL Capture Reading"
ROLES = ["System Manager", "Stock Manager", "Stock User", "Manufacturing Manager", "Manufacturing User",
         "VCL Production Manager", "VCL Production User"]
TARGETS = ["eb_folding", "eb_inserts", "eb_printing", "eb_transfers", "eb_packing", "ruling", "floor", "other"]
KEY_FIELDS = {
    "eb_folding": ["name", "brand", "size", "pages", "ruling", "qty"],
    "eb_inserts": ["name", "brand", "size", "pages", "ruling", "qty"],
    "eb_printing": ["name", "machine", "brand", "size", "pages", "ruling", "qty"],
    "eb_transfers": ["from", "brand", "size", "pages", "ruling", "qty"],
    "eb_packing": ["name", "brand", "size", "pages", "ruling", "qty", "loose"],
    "ruling": ["machine", "operator", "start_time", "full_reams", "balance_sheets"],
    "floor": ["department", "machine", "customer", "job", "actual_qty", "start_time"],
    "other": ["text"],
}
READER_SINCE = "2026-12-01"  # captures created before this were handled by hand; the reader never reads them
UOMS = ["pcs", "cartons", "reels", "reams", "sheets", "kg", "metres"]

args = frappe.form_dict
action = (args.get("action") or "list").strip()
user = frappe.session.user
test = str(args.get("test") or "") in ["1", "true"]


def has_role():
    if user == "Administrator":
        return True
    r = frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User", "role": ["in", ROLES]}, fields=["role"], limit_page_length=1)
    return len(r) > 0


def need_role():
    if not has_role():
        frappe.throw("Scanned sheets need a Stock, Manufacturing or VCL Production role.")


def jload(v, default):
    if v is None or v == "":
        return default
    if isinstance(v, str):
        return json.loads(v)
    return v


def txt(v):
    return " ".join(str(v if v is not None else "").split())


def num(v):
    t = str(v if v is not None else "").replace(",", "").replace(" ", "").strip()
    if t == "":
        return 0
    try:
        return float(t)
    except Exception:
        return 0


def whole(v):
    return int(num(v))


def norm_shift(v):
    t = str(v or "").strip().lower()
    if t.startswith("n"):
        return "Night Shift"
    if t.startswith("d"):
        return "Day Shift"
    return ""


def ymd(v):
    t = str(v or "").strip()[:10]
    try:
        return str(frappe.utils.getdate(t)) if t else ""
    except Exception:
        return ""


def hms(v):
    # "9:30", "09.30", "0930" -> "09:30:00"; "" when unreadable
    t = str(v or "").strip().lower().replace(".", ":").replace("am", "").replace("pm", "").strip()
    if not t:
        return ""
    if ":" not in t and t.isdigit() and len(t) in [3, 4]:
        t = t[:-2] + ":" + t[-2:]
    bits = t.split(":")
    if len(bits) < 2 or not bits[0].isdigit() or not bits[1][:2].isdigit():
        return ""
    h = int(bits[0])
    m = int(bits[1][:2])
    if h > 23 or m > 59:
        return ""
    return str(h).zfill(2) + ":" + str(m).zfill(2) + ":00"


def row_key(target, date, shift, d):
    bits = [target, date or "", shift or ""]
    for f in KEY_FIELDS.get(target, ["text"]):
        bits.append(txt(d.get(f)).lower())
    return "|".join(bits)[:140]


def summary(target, d):
    if target.startswith("eb_"):
        bits = [d.get("name") or d.get("machine") or "", d.get("size"), str(d.get("pages") or "") + "pg", d.get("ruling"), d.get("brand"),
                "= " + str(d.get("qty") or "")]
        if txt(d.get("school")) == "1":
            bits.insert(0, "SCHOOL")
        if target == "eb_packing":
            bits.append("ctns" + ((" + " + str(d.get("loose")) + " loose") if num(d.get("loose")) else ""))
        return txt(" ".join([str(b) for b in bits if b]))[:140]
    if target == "ruling":
        return txt(str(d.get("machine") or "") + " " + str(d.get("operator") or "") + " " + str(d.get("start_time") or "") + "-" + str(d.get("end_time") or "")
                   + " " + str(d.get("full_reams") or "0") + " reams + " + str(d.get("balance_sheets") or "0"))[:140]
    if target == "floor":
        return txt(str(d.get("machine") or d.get("department") or "") + " · " + str(d.get("customer") or "") + " · " + str(d.get("job") or "")
                   + " · " + str(d.get("actual_qty") or "") + " " + str(d.get("uom") or ""))[:140]
    return txt(d.get("text") or d.get("details") or "")[:140]


def capture_row(name):
    c = frappe.db.get_value(PCAP, name, ["name", "date", "shift", "station", "notes", "owner", "creation", "read_status", "read_on", "read_note"], as_dict=True)
    if not c:
        frappe.throw("No capture " + str(name) + ".")
    return c


def photos_of(name):
    return [p.photo for p in frappe.get_all("Daily Production Capture Photo", filters={"parent": name, "parenttype": PCAP}, fields=["photo", "idx"], order_by="idx asc", limit_page_length=0)]


# ------------------------------------------------------------------ reader side
def do_queue():
    need_role()
    since = ymd(args.get("since")) or READER_SINCE
    if since < READER_SINCE:
        since = READER_SINCE
    out = []
    for c in frappe.get_all(PCAP, filters=[["creation", ">=", since + " 00:00:00"]], fields=["name", "date", "shift", "station", "notes", "read_status", "creation"],
                            order_by="creation asc", limit_page_length=200):
        if c.read_status:
            continue
        c["photos"] = photos_of(c.name)
        out.append(c)
    return out


def do_claim():
    need_role()
    c = capture_row(args.get("capture"))
    force = str(args.get("force") or "") == "1"
    if c.read_status and not force:
        return {"ok": False, "read_status": c.read_status}
    frappe.db.set_value(PCAP, c.name, {"read_status": "Reading", "read_on": frappe.utils.now(), "read_note": ""}, update_modified=False)
    c["photos"] = photos_of(c.name)
    return {"ok": True, "capture": c}


def do_fail():
    need_role()
    c = capture_row(args.get("capture"))
    frappe.db.set_value(PCAP, c.name, {"read_status": "Failed", "read_on": frappe.utils.now(), "read_note": txt(args.get("note"))[:500]}, update_modified=False)
    return {"ok": True}


# 07/12/2026: a reading of an exercise-book line that the iPad (or Production Logs) already posted is filed as Duplicate when it
# is read, so it never waits for a person. Matched on production date, shift, station, book group and quantity; the name is NOT
# matched, because the photo and the iPad often spell it differently. "Keep, it is real" on the page turns it back into Pending.
EB_STATION = {"eb_folding": "folds", "eb_inserts": "inserts", "eb_printing": "covers", "eb_packing": "packing"}
EB_BRAND = {"NP": "Swara", "SWR": "Swara", "SWARA": "Swara", "BP": "Prince", "PNC": "Prince", "PRINCE": "Prince", "HI5": "Hi5", "HIFIVE": "Hi5"}
EB_RULING = {"PLAIN": "PLN", "SP": "SQ", "SQUARE": "SQ", "SINGLE LINE": "SL"}


def eb_group(d):
    brand = EB_BRAND.get(txt(d.get("brand")).upper().replace("-", "").replace(" ", ""))
    size = txt(d.get("size")).upper()
    pages = whole(d.get("pages"))
    ruling = txt(d.get("ruling")).upper()
    ruling = EB_RULING.get(ruling, ruling)
    if not brand or size not in ["A4", "A5"] or not pages or not ruling:
        return ""
    return brand + "|" + size + "|" + str(pages) + "|" + ruling


def dmy_dash(d):
    d = str(d)[:10]
    return d[8:10] + "-" + d[5:7] + "-" + d[0:4]


def posted_twin(target, date, shift, d):
    """Name of a submitted stock entry that already holds this exercise-book line, or ''."""
    st = EB_STATION.get(target)
    group = eb_group(d)
    qty = whole(d.get("qty"))
    if not st or not group or not date or not shift or (qty <= 0 and target != "eb_packing"):
        return ""
    if txt(d.get("school")) == "1":
        return ""  # school items are made on post; leave them to a person
    ents = frappe.get_all("Stock Entry", filters=[["remarks", "like", "Capture v3 · run %"], ["remarks", "like", "%Production " + dmy_dash(date) + " " + shift + "%"],
                          ["remarks", "like", "%Station " + st + " ·%"], ["remarks", "like", "%Group " + group + "%"], ["docstatus", "=", 1]],
                          fields=["name", "remarks"], order_by="creation asc", limit_page_length=50)
    for e in ents:
        rem = e.remarks or ""
        run = rem.split(" · ")[1][4:].upper() if len(rem.split(" · ")) > 1 else ""
        if "TOP-UP" in run or run in ["COVER TRANSFER", "OPENING", "OLD FOLD STOCK"]:
            continue
        if target == "eb_printing":
            if (" · sheets " + str(qty) + " · ") in rem:
                return e.name
        elif target == "eb_packing":
            loose = whole(d.get("loose"))
            if (" · cartons " + str(qty) + " · ") in rem and (" · loose " + str(loose) + " · ") in rem:
                return e.name
        else:
            pre = "FLD-" if target == "eb_folding" else "INS-"
            for it in frappe.get_all("Stock Entry Detail", filters={"parent": e.name}, fields=["item_code", "qty"], limit_page_length=0):
                if str(it.item_code).startswith(pre) and int(it.qty) == qty:
                    return e.name
    return ""


# 07/12/2026 (Tanuj): the floor keeps writing in the same book, so a page is photographed again on later days. A line that was
# already captured (same kind, date, shift, who/what, see same_line) is filed as Duplicate "Already captured as ..." and never waits
# for a person. If its figures differ from the earlier line, it waits flagged "Changed since approval" with old and new figures.
QTY_FIELDS = {"eb_folding": ["qty"], "eb_inserts": ["qty"], "eb_printing": ["qty"], "eb_transfers": ["qty"], "eb_packing": ["qty", "loose"],
              "ruling": ["full_reams", "balance_sheets"], "floor": ["actual_qty"]}


def first_word(v):
    w = "".join([ch if ch.isalnum() else " " for ch in txt(v).lower()]).split()
    return w[0] if w else ""


def same_line(target, d, od):
    """Same piece of work on the sheet (not the figures): who / what / where."""
    if target.startswith("eb_"):
        if eb_group(d) != eb_group(od) or not eb_group(d):
            return False
        if target == "eb_printing":
            return txt(d.get("machine")).lower() == txt(od.get("machine")).lower()
        if target == "eb_transfers":
            return txt(d.get("from")).lower()[:1] == txt(od.get("from")).lower()[:1]
        return first_word(d.get("name")) != "" and first_word(d.get("name")) == first_word(od.get("name"))
    if target == "ruling":
        return txt(d.get("machine")).lower() == txt(od.get("machine")).lower() and hms(d.get("start_time")) != "" and hms(d.get("start_time")) == hms(od.get("start_time"))
    if target == "floor":
        if txt(d.get("machine")).lower() != txt(od.get("machine")).lower():
            return False
        jc = txt(d.get("job_card"))
        if jc or txt(od.get("job_card")):
            return jc == txt(od.get("job_card"))
        return first_word(d.get("customer")) != "" and first_word(d.get("customer")) == first_word(od.get("customer"))
    return False


def figures(target, d):
    return [num(d.get(f)) for f in QTY_FIELDS.get(target, [])]


def captured_before(target, date, shift, d, capture, before):
    """[status, note] when this line was already captured on another photo; [] when it is new.
    status "Duplicate" = same figures; "Changed" = same line, different figures."""
    if target not in QTY_FIELDS:
        return []
    f = [["target", "=", target], ["production_date", "=", date], ["capture", "!=", capture], ["status", "in", ["Approved", "Pending"]]]
    if before:
        f.append(["creation", "<", before])
    changed = []
    likely = []
    for o in frappe.get_all(READ, filters=f, fields=["name", "capture", "status", "data", "result", "shift"], order_by="creation asc", limit_page_length=300):
        od = jload(o.data, {})
        if txt(od.get("_hold")):
            continue
        if not same_line(target, d, od) or (shift and o.shift and o.shift != shift):
            # 07/12/2026 (photo audit): re-reads of the same line often differ on operator, customer, job text, machine left
            # blank, or the book read differently. Same kind, date and figures (machine only when both have one) is a LIKELY
            # repeat: it waits with a note and a one-tap "Set aside as repeat"; never filed automatically.
            fig = figures(target, d)
            ma = txt(d.get("machine")).lower()
            mb = txt(od.get("machine")).lower()
            if not likely and fig and fig[0] > 0 and fig == figures(target, od) and (not ma or not mb or ma == mb):
                likely = ["Likely", "Likely repeat of " + o.name + " on " + o.capture + " (" + o.status + "): same kind, date and figures. Set it aside if it is the same line."]
            continue
        if figures(target, d) == figures(target, od):
            if o.status == "Pending" and str(o.result or "").startswith("Changed since approval"):
                continue
            return ["Duplicate", "Already captured as " + o.name + " on " + o.capture + " (" + o.status + "). Set aside when read."]
        if o.status == "Approved" and not changed:
            was = ", ".join([k + " " + txt(od.get(k)) for k in QTY_FIELDS[target]])
            now = ", ".join([k + " " + txt(d.get(k)) for k in QTY_FIELDS[target]])
            changed = ["Changed", "Changed since approval: " + o.name + " on " + o.capture + " had " + was + "; this photo reads " + now + ". A correction, or a misread?"]
    return changed or likely


# 18/12/2026 (Tanuj): folding and inserting books are kept one per worker and run across days, on one page or two, so every
# photo of a book shows the earlier days again and the reader reads the whole page each time. A re-read of an earlier day can come
# back with the other shift (Mary's Friday read as night), a date a day off, or no name (some of Matha's lines), and then it
# escaped captured_before, which needs the same date, shift and name. For these books a line is matched instead against the earlier
# lines of the SAME WORKER'S BOOK by book (brand, size, pages, ruling) and quantity, each earlier line used once:
#   same date, any shift                -> Duplicate "Already captured as ..., an earlier page of <worker>'s book"
#   up to BOOK_NEAR days off            -> waits as "Likely repeat ..." with the one-tap set aside (never filed by itself: a
#                                          new page can hold only new days, and a worker often folds the same book and
#                                          quantity two days running)
# A line with no name takes the name most written on the other lines of its photo (the book's owner). Earlier lines that are
# themselves copies (same worker, book, quantity and date) count once, so a copy of an old day can't swallow a new day.
BOOK_TARGETS = ["eb_folding", "eb_inserts"]
BOOK_NEAR = 2


def name_key(v):
    return "".join([ch for ch in first_word(v) if ch.isalpha()])


def one_edit(a, b):
    """True when a and b differ by at most one letter added, dropped or changed (Matha / Martha)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        t = a
        a = b
        b = t
    i = 0
    while i < len(a) and a[i] == b[i]:
        i = i + 1
    if len(a) == len(b):
        return a[i + 1:] == b[i + 1:]
    return a[i:] == b[i + 1:]


def same_worker(a, b):
    if not a or not b:
        return False
    if a == b:
        return True
    if len(a) < 4 or len(b) < 4:
        return False
    return a.startswith(b) or b.startswith(a) or one_edit(a, b)


def page_worker(datas):
    """[key, name as written] of the name most written on one photo's lines, or ["", ""]."""
    count = {}
    shown = {}
    for d in datas:
        k = name_key(d.get("name"))
        if k:
            count[k] = (count.get(k) or 0) + 1
            if not shown.get(k):
                shown[k] = txt(d.get("name"))
    best = ""
    for k in count:
        if not best or count[k] > count[best]:
            best = k
    return [best, shown.get(best) or ""]


def day_gap(a, b):
    return abs(frappe.utils.date_diff(a, b))


def book_pool(target, worker, lo, hi, capture, before, skip):
    """Earlier lines of this worker's book: one per (book, quantity, date), oldest first."""
    f = [["target", "=", target], ["production_date", ">=", lo], ["production_date", "<=", hi], ["capture", "!=", capture],
         ["status", "in", ["Approved", "Pending", "On hold"]]]
    if before:
        f.append(["creation", "<", before])
    rows = frappe.get_all(READ, filters=f, fields=["name", "capture", "photo", "photo_no", "status", "data", "result", "production_date", "shift"],
                          order_by="creation asc", limit_page_length=2000)
    by_photo = {}
    for o in rows:
        o["d"] = jload(o.data, {})
        pk = o.capture + "|" + str(o.photo or o.photo_no or "")
        by_photo.setdefault(pk, []).append(o["d"])
    owner = {}
    for pk in by_photo:
        owner[pk] = page_worker(by_photo[pk])[0]
    out = []
    seen = {}
    for o in rows:
        if skip.get(o.name) or txt(o.d.get("_hold")) or str(o.result or "").startswith("Changed since approval"):
            continue
        who = name_key(o.d.get("name")) or owner.get(o.capture + "|" + str(o.photo or o.photo_no or ""))
        group = eb_group(o.d)
        qty = whole(o.d.get("qty"))
        if not same_worker(who, worker) or not group or qty <= 0:
            continue
        k = group + "|" + str(qty) + "|" + str(o.production_date)[:10]
        if seen.get(k):
            continue
        seen[k] = 1
        out.append({"name": o.name, "capture": o.capture, "status": o.status, "date": str(o.production_date)[:10], "shift": o.shift or "",
                    "group": group, "qty": qty, "used": 0})
    return out


def book_repeats(lines, pool):
    """lines: [{"i", "date", "shift", "group", "qty"}] of one worker's book on this photo set; pool from book_pool.
    Returns {i: [status, pool line]} with status "Duplicate" or "Likely"."""
    out = {}
    for rule in [[0, "Duplicate"], [BOOK_NEAR, "Likely"]]:
        for ln in lines:
            if out.get(ln["i"]):
                continue
            best = None
            for p in pool:
                if p["used"] or p["group"] != ln["group"] or p["qty"] != ln["qty"]:
                    continue
                gap = day_gap(p["date"], ln["date"])
                if gap > rule[0]:
                    continue
                score = gap * 2 + (0 if p["shift"] == ln["shift"] else 1)
                if best is None or score < best[0]:
                    best = [score, p]
            if best:
                best[1]["used"] = 1
                out[ln["i"]] = [rule[1], best[1]]
    return out


def book_note(ln, p, status, worker):
    was = p["date"] + " " + (p["shift"] or "")
    now = ln["date"] + " " + (ln["shift"] or "")
    diff = "" if txt(was) == txt(now) else " (read here as " + txt(now) + ", there as " + txt(was) + ")"
    if status == "Duplicate":
        # starts "Already captured" so the page treats it as settled (shown under All sheets with Keep)
        return "Already captured as " + p["name"] + " on " + p["capture"] + " (" + p["status"] + "), an earlier page of " + worker + "'s book" + diff + ". Set aside when read."
    return "Likely repeat of " + p["name"] + " on " + p["capture"] + " (" + p["status"] + "): same worker, book and quantity on " + p["date"] + ", " + str(day_gap(p["date"], ln["date"])) + " days from this line. Set it aside if it is the same line."


def book_check(capture, items, before, skip):
    """items: [{"i", "photo", "target", "date", "shift", "d"}] read from one capture. Fills a blank name from its photo's other
    lines (in d) and returns {i: [status, note]} for the lines that repeat an earlier page of the same book."""
    photos = {}
    for it in items:
        if it["target"] in BOOK_TARGETS:
            photos.setdefault(it["target"] + "|" + str(it["photo"]), []).append(it)
    out = {}
    books = {}
    for pk in photos:
        owner = page_worker([it["d"] for it in photos[pk]])
        for it in photos[pk]:
            d = it["d"]
            who = name_key(d.get("name"))
            if not who and owner[0]:
                who = owner[0]
                d["name"] = owner[1]
                d["_notes"] = txt(txt(d.get("_notes")) + "; name " + owner[1] + " from the other lines on this photo").lstrip("; ")
            group = eb_group(d)
            qty = whole(d.get("qty"))
            if not who or not group or qty <= 0 or txt(d.get("_hold")):
                continue
            bk = it["target"] + "|" + who
            books.setdefault(bk, {"target": it["target"], "worker": who, "shown": txt(d.get("name")), "lines": []})
            books[bk]["lines"].append({"i": it["i"], "date": it["date"], "shift": it["shift"], "group": group, "qty": qty})
    for bk in books:
        b = books[bk]
        dates = [ln["date"] for ln in b["lines"]]
        lo = str(frappe.utils.add_days(min(dates), 0 - BOOK_NEAR))[:10]
        hi = str(frappe.utils.add_days(max(dates), BOOK_NEAR))[:10]
        pool = book_pool(b["target"], b["worker"], lo, hi, capture, before, skip)
        hits = book_repeats(b["lines"], pool)
        for ln in b["lines"]:
            h = hits.get(ln["i"])
            if h:
                out[ln["i"]] = [h[0], book_note(ln, h[1], h[0], b["shown"])]
    return out


def do_recheck():
    """Run the already-captured / already-posted checks over Pending lines (dry run unless apply=1)."""
    need_role()
    apply = str(args.get("apply") or "") == "1"
    f = {"status": "Pending"}
    if args.get("from"):
        f["production_date"] = [">=", ymd(args.get("from"))]
    out = {"duplicate": [], "changed": [], "likely": [], "posted": [], "named": [], "apply": apply}
    rows = []
    for r in frappe.get_all(READ, filters=f, fields=["name", "capture", "photo", "photo_no", "target", "production_date", "shift", "data", "creation", "result"], order_by="creation asc", limit_page_length=0):
        r["d"] = jload(r.data, {})
        if txt(r.d.get("_hold")) or str(r.result or "").startswith("Changed since approval") or str(r.result or "").startswith("Likely repeat") or str(r.result or "").startswith("Marked as a real second line"):
            continue
        rows.append(r)
    # 18/12/2026: book lines (folding, inserts) are matched per worker's book, one capture at a time, oldest first; a line found
    # to be a repeat here is no longer an "earlier line" for later captures, so the dry run counts the same as apply=1.
    book = {}
    gone = {}
    caps = []
    by_cap = {}
    for r in rows:
        if not by_cap.get(r.capture):
            by_cap[r.capture] = []
            caps.append(r.capture)
        by_cap[r.capture].append(r)
    for cap in caps:
        items = []
        for r in by_cap[cap]:
            items.append({"i": r.name, "photo": r.photo or r.photo_no, "target": r.target, "d": r.d, "date": str(r.production_date)[:10], "shift": r.shift or "",
                          "was": txt(r.d.get("name"))})
        hits = book_check(cap, items, str(by_cap[cap][0].creation), gone)
        for it in items:
            if txt(it["d"].get("name")) != it["was"]:
                out["named"].append([it["i"], txt(it["d"].get("name"))])
                if apply:
                    frappe.db.set_value(READ, it["i"], {"data": json.dumps(it["d"]), "summary": summary(it["target"], it["d"])})
            if hits.get(it["i"]):
                book[it["i"]] = hits[it["i"]]
                if hits[it["i"]][0] == "Duplicate":
                    gone[it["i"]] = 1
    for r in rows:
        d = r.d
        date = str(r.production_date)[:10]
        se = posted_twin(r.target, date, r.shift, d) if r.target in EB_STATION else ""
        if se:
            out["posted"].append([r.name, se])
            if apply:
                frappe.db.set_value(READ, r.name, {"status": "Duplicate", "result": "Already posted as " + se + " (set aside on recheck by " + user + ")."})
            continue
        hit = book.get(r.name) or captured_before(r.target, date, r.shift, d, r.capture, str(r.creation))
        if hit and hit[0] == "Duplicate":
            out["duplicate"].append([r.name, hit[1]])
            if apply:
                frappe.db.set_value(READ, r.name, {"status": "Duplicate", "result": hit[1].replace("Set aside when read.", "Set aside on recheck by " + user + ".")})
        elif hit:
            out["changed" if hit[0] == "Changed" else "likely"].append([r.name, hit[1]])
            if apply:
                frappe.db.set_value(READ, r.name, {"result": hit[1]})
    out["counts"] = {"posted": len(out["posted"]), "duplicate": len(out["duplicate"]), "changed": len(out["changed"]), "likely": len(out["likely"]), "named": len(out["named"])}
    return out


def do_submit():
    need_role()
    c = capture_row(args.get("capture"))
    rows = jload(args.get("rows"), [])
    if not isinstance(rows, list) or len(rows) > 400:
        frappe.throw("Send a list of up to 400 rows.")
    replace = str(args.get("replace") or "") == "1"
    old = frappe.get_all(READ, filters={"capture": c.name}, fields=["name", "status"], limit_page_length=0)
    if old and not replace:
        frappe.throw(c.name + " already has " + str(len(old)) + " reading(s). Send replace=1 to read it again.")
    for o in old:
        if o.status in ["Pending", "Duplicate"]:
            frappe.delete_doc(READ, o.name, ignore_permissions=True, force=True)
    made = []
    dups = 0
    seen = {}
    items = []
    for r in rows:
        target = r.get("target")
        if target not in TARGETS:
            target = "other"
        items.append({"i": len(items), "photo": r.get("photo") or whole(r.get("photo_no")), "target": target, "d": r.get("data") or {},
                      "date": ymd(r.get("date")) or str(c.date)[:10], "shift": norm_shift(r.get("shift")) or c.shift})
    book = book_check(c.name, items, "", {})
    for it in items:
        r = rows[it["i"]]
        target = it["target"]
        d = it["d"]
        date = it["date"]
        shift = it["shift"]
        key = row_key(target, date, shift, d)
        status = "Pending"
        note = ""
        if seen.get(key):
            status = "Duplicate"
            note = "Same line twice in this capture (" + seen[key] + ")."
        else:
            twin = frappe.get_all(READ, filters={"row_key": key, "status": ["in", ["Pending", "Approved", "On hold"]], "capture": ["!=", c.name]}, fields=["name", "capture", "status"], limit_page_length=1)
            if twin:
                status = "Duplicate"
                note = "Same line was already read on " + twin[0].capture + " (" + twin[0].name + ", " + twin[0].status + ")."
            jc = txt(d.get("job_card"))
            if status == "Pending" and target == "floor" and jc:
                # the same work can arrive twice: on the area's daily sheet and on the photographed job card
                for o in frappe.get_all(READ, filters={"target": "floor", "production_date": date, "status": ["in", ["Pending", "Approved", "On hold"]], "capture": ["!=", c.name],
                                                       "data": ["like", "%" + jc + "%"]}, fields=["name", "capture", "status", "data"], limit_page_length=50):
                    od = jload(o.data, {})
                    if txt(od.get("job_card")) == jc and num(od.get("actual_qty")) == num(d.get("actual_qty")) and txt(od.get("machine")).lower() == txt(d.get("machine")).lower():
                        status = "Duplicate"
                        note = "Same job card, machine, date and quantity as " + o.name + " on " + o.capture + " (" + o.status + ")."
                        break
        if status == "Pending" and target in EB_STATION:
            se = posted_twin(target, date, shift, d)
            if se:
                status = "Duplicate"
                note = "Already posted as " + se + " (same date, shift, book and quantity; set aside when read)."
        if status == "Pending" and book.get(it["i"]):
            if book[it["i"]][0] == "Duplicate":
                status = "Duplicate"
            note = book[it["i"]][1]
        elif status == "Pending":
            hit = captured_before(target, date, shift, d, c.name, "")
            if hit and hit[0] == "Duplicate":
                status = "Duplicate"
                note = hit[1]
            elif hit:
                note = hit[1]
        doc = frappe.get_doc({
            "doctype": READ, "capture": c.name, "photo": r.get("photo") or "", "photo_no": whole(r.get("photo_no")), "area": c.station,
            "target": target, "production_date": date, "shift": shift, "summary": summary(target, d), "data": json.dumps(d),
            "confidence": r.get("confidence") if r.get("confidence") in ["High", "Medium", "Low"] else "Medium",
            "doubts": txt(r.get("doubts"))[:1000], "status": status, "result": note, "row_key": key, "reader": txt(args.get("reader"))[:140],
        })
        doc.insert(ignore_permissions=True)
        if status == "Duplicate":
            dups = dups + 1
        else:
            seen[key] = doc.name
        made.append(doc.name)
    state = "Read" if made else "Nothing found"
    frappe.db.set_value(PCAP, c.name, {"read_status": state, "read_on": frappe.utils.now(), "read_note": txt(args.get("note"))[:500]}, update_modified=False)
    return {"capture": c.name, "read_status": state, "readings": made, "duplicates": dups}


def do_unplaced():
    """Lines still to check that have no position on their photo yet, one group per photo."""
    need_role()
    f = {"status": ["in", ["Pending", "Duplicate", "On hold"]], "photo": ["is", "set"]}
    if args.get("capture"):
        f["capture"] = args.get("capture")
    groups = {}
    out = []
    for r in frappe.get_all(READ, filters=f, fields=["name", "capture", "photo", "photo_no", "summary", "data"], order_by="capture asc, photo_no asc, creation asc", limit_page_length=0):
        d = jload(r.data, {})
        if d.get("_y"):
            continue
        k = r.capture + "|" + r.photo
        if k not in groups:
            groups[k] = {"capture": r.capture, "photo": r.photo, "photo_no": r.photo_no, "lines": []}
            out.append(groups[k])
        groups[k]["lines"].append({"name": r.name, "text": txt(d.get("text") or r.summary)[:300]})
    return out


def do_place():
    """Keep where a line sits on its photo. Only the position and the turn change; the line is not otherwise touched."""
    need_role()
    n = 0
    for m in jload(args.get("marks"), []):
        raw = frappe.db.get_value(READ, m.get("name"), "data")
        if raw is None:
            continue
        d = jload(raw, {})
        bits = str(m.get("y") or "").split(",")
        if len(bits) != 2 or not bits[0].isdigit() or not bits[1].isdigit():
            continue
        d["_y"] = bits[0] + "," + bits[1]
        if str(m.get("turn") or "").isdigit():
            if int(m.get("turn")):
                d["_turn"] = str(int(m.get("turn")))
            elif "_turn" in d:
                d.pop("_turn")
        frappe.db.set_value(READ, m.get("name"), "data", json.dumps(d), update_modified=False)
        n = n + 1
    return {"placed": n}


# ------------------------------------------------------------------ page side
JC_TYPES = [["Job Card Carton", "Carton", "customer_name", "quantity_ordered", "job_size"], ["Job Card Label", "Labels", "customer", "quantity_ordered", "job_size"],
            ["Job Card Computer Paper", "Computer", "customer", "quantity_ordered", "job_size"], ["Job Card ETR", "ETR", "customer", "order_qty", ""],
            ["Job Card Monobox", "Monobox", "customer", "quantity_ordered", "sheet_size"]]


def job_cards():
    """Submitted job cards still open or planned, or raised in the last 90 days, plus the jobs the floor has run before."""
    since = str(frappe.utils.add_days(frappe.utils.nowdate(), -90))
    cards = []
    for t in JC_TYPES:
        fields = ["name", "job_status", "creation", "specification_name", t[2] + " as customer", t[3] + " as qty"]
        if t[4]:
            fields.append(t[4] + " as size")
        for r in frappe.get_all(t[0], filters={"docstatus": 1}, fields=fields, order_by="creation desc", limit_page_length=400):
            if r.job_status in ("Open", "Planned") or str(r.creation)[:10] >= since:
                cards.append({"name": r.name, "department": t[1], "customer": txt(r.customer), "job": txt(r.specification_name), "size": txt(r.get("size")),
                              "qty": frappe.utils.flt(r.qty), "job_status": r.job_status})
    known = frappe.get_all("VCL Production Job", filters={"production_job_card": ["is", "set"]}, fields=["customer_name", "job_name", "production_job_card", "last_used_date"],
                           order_by="last_used_date desc", limit_page_length=200)
    return {"cards": cards, "known": known}


# One person written two ways on the sheets (owner, 04/12/2026): the short name always becomes the full name.
SAME_PERSON = {"Regina": "Regina Ndulu", "Joyce": "Joyce Mutuse"}


def do_lookups():
    """Names to match against: people by kind of line (from approved lines and ruling runs, most used first) and ERPNext customers."""
    need_role()
    since = str(frappe.utils.add_days(frappe.utils.nowdate(), -120))
    seen = {}
    for r in frappe.get_all(READ, filters={"status": "Approved", "production_date": [">=", since]}, fields=["target", "data"], limit_page_length=0):
        d = jload(r.data, {})
        v = txt(d.get("operator") if r.target in ["ruling", "floor"] else d.get("name"))
        if not v or r.target not in TARGETS:
            continue
        if r.target not in seen:
            seen[r.target] = {}
        seen[r.target][v] = seen[r.target].get(v, 0) + 1
    if "ruling" not in seen:
        seen["ruling"] = {}
    for r in frappe.get_all("VCL EB Ruling Run", filters={"production_date": [">=", since]}, fields=["operator"], limit_page_length=0):
        v = txt(r.operator)
        if v:
            seen["ruling"][v] = seen["ruling"].get(v, 0) + 1
    people = {}
    for t in seen:
        people[t] = [x[1] for x in sorted([[0 - seen[t][v], v] for v in seen[t]])]
    customers = [c.name for c in frappe.get_all("Customer", filters={"disabled": 0}, fields=["name"], order_by="name asc", limit_page_length=0)]
    return {"people": people, "customers": customers, "same": SAME_PERSON}


def do_list():
    need_role()
    d_to = ymd(args.get("to")) or frappe.utils.nowdate()
    d_from = ymd(args.get("from")) or str(frappe.utils.add_days(d_to, -7))
    caps = frappe.get_all(PCAP, filters=[["date", ">=", d_from], ["date", "<=", d_to]],
                          fields=["name", "date", "shift", "station", "notes", "owner", "creation", "read_status", "read_on", "read_note"],
                          order_by="date desc, creation desc", limit_page_length=500)
    names = [c.name for c in caps]
    by = {}
    if names:
        rul_runs = {}
        for r in frappe.get_all(READ, filters={"capture": ["in", names]},
                                fields=["name", "capture", "photo", "photo_no", "target", "production_date", "shift", "summary", "data", "confidence", "doubts",
                                        "status", "result", "approved_by", "approved_on", "modified"],
                                order_by="photo_no asc, creation asc", limit_page_length=0):
            r["data"] = jload(r.data, {})
            if r.target == "ruling" and r.status in ["Pending", "Duplicate", "On hold"]:
                dd = r["data"]
                dk = str(r.production_date)[:10]
                if dk not in rul_runs:
                    rul_runs[dk] = frappe.get_all("VCL EB Ruling Run", filters={"production_date": dk},
                                                  fields=["name", "production_date", "shift", "machine", "start_time", "full_reams", "balance_sheets", "reel"], limit_page_length=0)
                hit = run_match(r.production_date, r.shift, dd, rul_runs[dk])
                if hit:
                    hit["kept"] = 1 if str(dd.get("not_dup") or "") == "1" else 0
                    r["run_match"] = hit
                ex = rul_extra(r.production_date, r.shift, dd)
                if ex["reel_info"]:
                    r["reel_info"] = ex["reel_info"]
                r["paper"] = ex["paper"]
            if not by.get(r.capture):
                by[r.capture] = []
            by[r.capture].append(r)
    owners = {}
    for c in caps:
        c["photos"] = photos_of(c.name)
        c["readings"] = by.get(c.name) or []
        if c.owner not in owners:
            owners[c.owner] = frappe.db.get_value("User", c.owner, "full_name") or c.owner
        c["sent_by"] = owners[c.owner]
    machines = frappe.get_all("VCL Production Machine", filters={"active": 1}, fields=["name", "department", "eb_stations"], order_by="department asc, display_order asc", limit_page_length=0)
    jc = job_cards()
    dept = frappe.get_meta("VCL Daily Production Item").get_field("department")
    return {"captures": caps, "machines": machines, "departments": [x for x in str(dept.options or "").split("\n") if x], "uoms": UOMS, "job_cards": jc["cards"], "leftovers": reel_leftovers(), "waste": waste_summary(d_from, d_to),
            "from": d_from, "to": d_to, "reader_since": READER_SINCE, "user": user, "can_post": has_role(), "today": frappe.utils.nowdate()}


def not_held(doc):
    if txt(jload(doc.data, {}).get("_hold")):
        frappe.throw(doc.name + " is on hold for review. Release it first.")


def pending_doc(name):
    doc = frappe.get_doc(READ, name)
    if doc.status not in ["Pending", "Duplicate"]:
        frappe.throw(name + " is " + doc.status + ", not Pending.")
    return doc


def do_save():
    need_role()
    doc = pending_doc(args.get("name"))
    d = jload(args.get("data"), None)
    target = args.get("target") or doc.target
    if target not in TARGETS:
        frappe.throw("Unknown kind of record.")
    if d is not None:
        doc.data = json.dumps(d)
    else:
        d = jload(doc.data, {})
    doc.target = target
    doc.production_date = ymd(args.get("date")) or doc.production_date
    doc.shift = norm_shift(args.get("shift")) or doc.shift
    doc.summary = summary(target, d)
    doc.row_key = row_key(target, str(doc.production_date), doc.shift, d)
    if doc.status == "Duplicate" and str(args.get("keep") or "") == "1":
        doc.status = "Pending"
        doc.result = "Marked as a real second line by " + user + "."
    doc.save(ignore_permissions=True)
    return {"name": doc.name, "summary": doc.summary, "status": doc.status}


def do_reject():
    need_role()
    names = jload(args.get("names"), [])
    reason = txt(args.get("reason"))[:300]
    done = []
    for n in names:
        doc = pending_doc(n)
        doc.status = "Rejected"
        doc.result = "Rejected by " + user + (": " + reason if reason else ".")
        doc.approved_by = user
        doc.approved_on = frappe.utils.now()
        doc.save(ignore_permissions=True)
        done.append(n)
    return {"rejected": done}


def do_set_aside():
    """Set lines aside as Duplicate (not Rejected): already posted, or the same work read twice. Reversible with save keep=1."""
    need_role()
    names = jload(args.get("names"), [])
    reason = txt(args.get("reason"))[:300]
    done = []
    for n in names:
        doc = pending_doc(n)
        not_held(doc)
        doc.status = "Duplicate"
        doc.result = (reason or "Set aside as a duplicate") + " (" + user + ")."
        doc.save(ignore_permissions=True)
        done.append(n)
    return {"set_aside": done}


def do_reopen():
    need_role()
    doc = frappe.get_doc(READ, args.get("name"))
    if doc.status != "Rejected":
        frappe.throw("Only a rejected line can be reopened.")
    doc.status = "Pending"
    doc.result = "Reopened by " + user + "."
    doc.save(ignore_permissions=True)
    return {"name": doc.name}


def do_hold():
    """Put a waiting line on hold while the floor is asked about it. It cannot be approved until it is released."""
    need_role()
    doc = frappe.get_doc(READ, args.get("name"))
    if doc.status != "Pending":
        frappe.throw(doc.name + " is " + doc.status + "; only a waiting line can be put on hold.")
    reason = txt(args.get("reason"))[:500]
    if not reason:
        frappe.throw("Say what needs checking.")
    d = jload(doc.data, {})
    d["_hold"] = reason
    d["_hold_by"] = user
    d["_hold_on"] = str(frappe.utils.now())[:16]
    doc.data = json.dumps(d)
    doc.result = "On hold for review by " + user + ": " + reason
    doc.save(ignore_permissions=True)
    return {"name": doc.name, "status": doc.status}


def do_release():
    need_role()
    doc = frappe.get_doc(READ, args.get("name"))
    d = jload(doc.data, {})
    if doc.status != "Pending" or not d.get("_hold"):
        frappe.throw(doc.name + " is not on hold.")
    was = txt(d.get("_hold"))
    for k in ["_hold", "_hold_by", "_hold_on"]:
        if k in d:
            d.pop(k)
    doc.data = json.dumps(d)
    doc.result = "Released from hold by " + user + ((" (was: " + was + ")") if was else "") + "."
    doc.save(ignore_permissions=True)
    return {"name": doc.name, "status": doc.status}


def stamp(doc, result):
    doc.status = "Approved"
    doc.result = result[:1000]
    doc.approved_by = user
    doc.approved_on = frappe.utils.now()
    doc.save(ignore_permissions=True)


def do_mark():
    # the page posted exercise-book rows through production_logs; record which stock entries each reading became
    need_role()
    marks = jload(args.get("marks"), [])
    done = []
    for m in marks:
        doc = pending_doc(m.get("name"))
        not_held(doc)
        if not doc.target.startswith("eb_"):
            frappe.throw(doc.name + " is not an exercise-book line.")
        ents = m.get("entries") or []
        good = []
        for e in ents:
            rem = frappe.db.get_value("Stock Entry", {"name": e, "docstatus": 1}, "remarks") or ""
            if doc.name in rem:
                good.append(e)
        if not good:
            frappe.throw("No posted stock entry carries " + doc.name + "; nothing marked.")
        # an automatic top-up (covers, folds or inserts short) is an override: the 10:00 email lists every result starting "OVERRIDE:"
        ups = []
        for e in good:
            rem = frappe.db.get_value("Stock Entry", e, "remarks") or ""
            if "FLAG:" in rem and "TOP-UP" in rem:
                ups.append(rem.split("FLAG:")[1].split(" · ")[0].strip() + " (" + e + ")")
        res = "Posted " + ", ".join(good) + " by " + user + "."
        if ups:
            res = "OVERRIDE: " + "; ".join(ups) + ". " + res
        stamp(doc, res)
        done.append(doc.name)
    return {"marked": done}


# >>> reel block (shared: edit capture-reader/reel_block.py, then run `node sync_reel.mjs`; do not edit the copies)
# Paper reels on ruling runs (02/12/2026, Tanuj: "take the paper out where possible; once material movement is written into
# ERPNext this becomes a check"). Approving a ruling run takes the paper out of the reel it names: a submitted Material Issue on the
# reel's batch, logged in Reel Movement (same as the reel card's Issue). When stores have already issued that reel on the reel card,
# nothing is posted: the run is only checked against what stores issued. A reel left with REEL_WASTE_KG or less is used up (waste).
# A run whose start weight is written BAL carries the reel over from the run before it on the same machine.
RULING_REF = "ruling:"
REEL_WASTE_KG = 35
REEL_RUN_DT = "VCL EB Ruling Run"
REEL_PAPER_ACCOUNT = "5111.3 - Paper used - Exercise Books - VCL"  # paper ruled goes here, on its own line (Tanuj 02/12/2026)


def reel_s(v):
    return str(v or "").strip()


def reel_kg(v):
    return str(round(frappe.utils.flt(v), 1))


def reel_find(t, width):
    t = reel_s(t).upper()
    if not t:
        return ""
    if frappe.db.exists("Reel Intake", t):
        return t
    digits = "".join([c for c in t if c.isdigit()])
    if not digits:
        return ""
    rows = frappe.get_all("Reel Intake", filters={"name": ["like", "%-" + digits[-5:].zfill(5)]}, fields=["name", "width_mm"], limit_page_length=20)
    if len(rows) > 1 and width:
        rows = [r for r in rows if int(r.width_mm or 0) == int(width)]
    return rows[0].name if len(rows) == 1 else ""


def reel_from_text(t):
    # "reel no: 936", "comment reel ref: 881" -> "936" / "881"
    low = reel_s(t).lower()
    i = low.find("reel")
    while i >= 0:
        seg = low[i + 4:i + 24]
        num_s = ""
        for ch in seg:
            if ch.isdigit():
                num_s = num_s + ch
            elif num_s:
                break
            elif ch not in " :.#-norefumb":
                break
        if len(num_s) >= 2:
            return num_s
        i = low.find("reel", i + 4)
    return ""


def reel_is_bal(t):
    low = " " + reel_s(t).lower().replace(":", " ").replace(";", " ").replace(",", " ").replace(".", " ").replace("/", "") + " "
    return (" bal " in low) or (" bl " in low) or ("balance reel" in low)


def reel_state(rid):
    r = frappe.db.get_value("Reel Intake", rid, ["name", "item_code", "batch", "custom_on_hold", "status", "width_mm", "gsm", "material_description", "declared_net_kg", "custom_weighed_kg"], as_dict=True)
    st = {"reel": rid, "item": r.item_code, "batch": r.batch, "hold": 1 if r.custom_on_hold else 0, "status": r.status, "width_mm": r.width_mm, "gsm": r.gsm,
          "description": r.material_description, "warehouse": "", "left": 0, "stores_issued": 0, "ruling_used": 0, "uom": "Kg"}
    # no weight on the reel at all (a container received before its weights were known): the weight found at ruling may fill it in
    st["no_weight"] = 1 if (not frappe.utils.flt(r.declared_net_kg) and not frappe.utils.flt(r.custom_weighed_kg) and r.status not in ["Stock received", "Voided"]) else 0
    if r.batch:
        rows = frappe.db.sql("""select sbe.warehouse, sum(sbe.qty) from `tabSerial and Batch Entry` sbe
            join `tabSerial and Batch Bundle` sbb on sbb.name = sbe.parent
            where sbe.batch_no = %s and sbb.docstatus = 1 and sbb.is_cancelled = 0 group by sbe.warehouse""", (r.batch,))
        for x in rows:
            if frappe.utils.flt(x[1]) > st["left"]:
                st["warehouse"] = x[0]
                st["left"] = frappe.utils.flt(x[1])
    if r.item_code:
        st["uom"] = frappe.db.get_value("Item", r.item_code, "stock_uom") or "Kg"
    for m in frappe.get_all("Reel Movement", filters={"reel": rid, "action": ["in", ["Issue", "Used up"]]}, fields=["qty", "source_ref"], limit_page_length=0):
        if not str(m.source_ref or "").startswith(RULING_REF):
            st["stores_issued"] = st["stores_issued"] + frappe.utils.flt(m.qty)
    for x in frappe.get_all(REEL_RUN_DT, filters={"reel": rid}, fields=["paper_used_kg"], limit_page_length=0):
        st["ruling_used"] = st["ruling_used"] + frappe.utils.flt(x.paper_used_kg)
    return st


def reel_sheet_kg(width, cut, gsm, sheets):
    # weight of the sheets counted: sheets x reel width x cut length x gsm. A cut size under 200 is taken as centimetres (86 = 860 mm).
    width = frappe.utils.flt(width)
    cut = frappe.utils.flt(cut)
    gsm = frappe.utils.flt(gsm)
    if cut and cut < 200:
        cut = cut * 10
    if not (width and cut and gsm and sheets):
        return 0
    return round(sheets * (width / 1000.0) * (cut / 1000.0) * gsm / 1000.0, 1)


def reel_waste_est(sheet_kg, sw, ew, finished, rt):
    """Waste on a ruling run = paper used less the calculated weight of the sheets made. An estimate (Tanuj 02/12/2026: show it to get an idea).
    Paper used comes from, in order: what was taken out of the reel, start less end weight, or the start weight when the reel was finished
    in the run (ticked, or within REEL_WASTE_KG of the sheet weight). basis "" = cannot tell."""
    out = {"kg": 0, "basis": ""}
    sheet_kg = frappe.utils.flt(sheet_kg)
    sw = frappe.utils.flt(sw)
    ew = frappe.utils.flt(ew)
    if not sheet_kg:
        return out
    weighed = sw and ew and sw > ew
    used = frappe.utils.flt(rt.get("used")) if rt.get("stock_entry") else 0
    if used and (weighed or used > sheet_kg + 0.05):
        out["kg"] = round(used - sheet_kg, 1)
        out["basis"] = "reel stock"
    elif used:
        return out
    elif weighed:
        out["kg"] = round(sw - ew - sheet_kg, 1)
        out["basis"] = "start less end weight"
    elif sw and (finished or sw - sheet_kg <= REEL_WASTE_KG):
        out["kg"] = round(sw - sheet_kg, 1)
        out["basis"] = "start weight"
    return out


def reel_when(date, shift, start):
    # sort key for a run. A night shift runs past midnight, so its early-morning times (03:00) come after its evening ones (23:00).
    night = "night" in reel_s(shift).lower()
    t = reel_s(start).zfill(8)
    hh = t[:2]
    if night and hh.isdigit() and int(hh) < 12:
        t = str(int(hh) + 24) + t[2:]
    return str(date)[:10] + ("1" if night else "0") + t


def reel_carry(machine, date, shift, start, skip):
    """The reel still on the machine: the reel of the run just before this one on the same machine, if it has paper left.
    Only a run in the same shift or the shift straight before counts, so a missing shift never hands over the wrong reel."""
    me = reel_when(date, shift, start)
    night = "night" in reel_s(shift).lower()
    prev = (str(date)[:10] + "0") if night else (str(frappe.utils.add_days(str(date)[:10], -1))[:10] + "1")
    ok_from = [me[:11], prev]
    runs = frappe.get_all(REEL_RUN_DT, filters={"machine": machine, "production_date": ["<=", str(date)[:10]], "review_status": "Approved"},
                          fields=["name", "reel", "production_date", "shift", "start_time"], order_by="production_date desc, creation desc", limit_page_length=40)
    best = None
    for r in runs:
        if r.name == skip:
            continue
        k = reel_when(r.production_date, r.shift, r.start_time)
        if k < me and k[:11] in ok_from and (best is None or k > best["k"]):
            best = {"k": k, "run": r.name, "reel": reel_s(r.reel)}
    if not best or not best["reel"] or not frappe.db.exists("Reel Intake", best["reel"]):
        return None
    st = reel_state(best["reel"])
    if st["left"] <= 0.0005:
        return None
    st["carried_from"] = best["run"]
    return st


def reel_issue(c):
    """c: ref, soft, date, shift, start, machine, operator, source, skip_run, reel, bal, width, gsm, cut, sw, ew, finished, sheets.
    Returns {"reel", "used", "stock_entry", "note"}. With soft=1 a problem becomes a CHECK note instead of stopping the approval."""
    out = {"reel": "", "used": 0, "stock_entry": "", "note": "", "value": 0, "account": ""}
    notes = []

    def stop(msg):
        if c.get("soft"):
            notes.append("CHECK: " + msg + " Paper not taken out.")
            out["note"] = " ".join(notes)
            return out
        frappe.throw(c["ref"] + ": " + msg)

    asked = reel_s(c.get("reel"))
    rid = ""
    st = None
    if asked:
        rid = reel_find(asked, frappe.utils.cint(c.get("width")))
        if not rid:
            return stop("reel \"" + asked + "\" was not found in ERPNext (or more than one reel matches). Correct the reel number, or clear it to approve without taking paper out.")
        st = reel_state(rid)
    elif c.get("bal"):
        st = reel_carry(c["machine"], c["date"], c["shift"], c.get("start"), c.get("skip_run"))
        if not st:
            out["note"] = "Carried-over reel (BAL), but the run before it on " + c["machine"] + " is not approved with a reel that still has paper: paper not taken out."
            return out
        rid = st["reel"]
        notes.append("Reel carried over from " + st["carried_from"] + ".")
    else:
        out["note"] = "No reel number: paper not taken out of stock."
        return out
    if frappe.db.exists("Reel Movement", {"source_ref": RULING_REF + c["ref"]}):
        out["reel"] = rid
        out["note"] = "Paper for this run was already taken out of reel " + rid + "."
        return out
    out["reel"] = rid
    w = frappe.utils.cint(c.get("width"))
    g = frappe.utils.flt(c.get("gsm"))
    if w and st["width_mm"] and int(st["width_mm"]) != w:
        notes.append("CHECK: sheet says " + str(w) + " mm, reel " + rid + " is " + str(int(st["width_mm"])) + " mm.")
    if g and st["gsm"] and abs(frappe.utils.flt(st["gsm"]) - g) > 0.6:
        notes.append("CHECK: sheet says " + str(g) + " gsm, reel " + rid + " is " + str(st["gsm"]) + " gsm.")
    sw = frappe.utils.flt(c.get("sw"))
    ew = frappe.utils.flt(c.get("ew"))
    if asked and st.get("no_weight") and sw >= 20 and sw <= 3000:
        # Tanuj 03/12/2026: the weight written at ruling becomes the reel's weight ONLY when the reel information has none.
        frappe.db.set_value("Reel Intake", rid, {"declared_net_kg": sw, "custom_known_qty_by": frappe.session.user, "custom_known_qty_at": frappe.utils.now()})
        notes.append("Reel " + rid + " had no weight in ERPNext: the start weight " + reel_kg(sw) + " kg from the sheet was saved as its weight. The reel still has to be received into stock.")
    finished = 1 if c.get("finished") else 0
    need = None  # None = everything left on the reel
    how = "reel finished"
    if sw and ew and sw > ew:
        need = sw - ew
        how = "start less end weight"
    elif not finished:
        need = reel_sheet_kg(c.get("width") or st["width_mm"], c.get("cut"), c.get("gsm") or st["gsm"], c.get("sheets"))
        how = "worked out from the sheets counted"
        if not need:
            notes.append("No end weight and not enough detail to work out the paper used: nothing taken out of reel " + rid + ".")
            out["note"] = " ".join(notes)
            return out
    if st["stores_issued"] > 0:
        # stores already record this reel's issue: this run is a check, not a second posting
        used = need if need is not None else max(0, st["stores_issued"] - st["ruling_used"])
        total = st["ruling_used"] + used
        diff = st["stores_issued"] - total
        line = "Check only, nothing posted: stores issued " + reel_kg(st["stores_issued"]) + " kg of reel " + rid + "; ruling runs account for " + reel_kg(total) + " kg (" + how + ")."
        if abs(diff) > max(5, 0.03 * st["stores_issued"]):
            line = line + " DIFFERENCE " + reel_kg(diff) + " kg: review."
        else:
            line = line + " They agree."
        notes.append(line)
        out["used"] = round(used, 1)
        out["note"] = " ".join(notes)
        return out
    if st["hold"]:
        return stop("reel " + rid + " is on hold. Release it first, or clear the reel number.")
    if not st["batch"] or not st["warehouse"] or st["left"] <= 0.0005:
        notes.append("CHECK: ERPNext holds nothing on reel " + rid + " (" + reel_s(st["status"]) + "), so no paper was taken out.")
        out["used"] = round(need or 0, 1)
        out["note"] = " ".join(notes)
        return out
    left = st["left"]
    q = left if need is None else need
    if q > left + 0.0005:
        notes.append("CHECK: the run used " + reel_kg(q) + " kg but reel " + rid + " only held " + reel_kg(left) + " kg; took what was there.")
        q = left
    waste = 0
    if need is not None and 0.0005 < left - q <= REEL_WASTE_KG:
        waste = left - q
        q = left
    used_up = 1 if (finished or left - q < 0.0005) else 0
    company = frappe.db.get_value("Warehouse", st["warehouse"], "company") or "Vimit Converters Limited"
    dflt = frappe.get_all("Item Default", filters={"parent": st["item"], "parenttype": "Item", "company": company}, fields=["expense_account", "buying_cost_center"], limit_page_length=1)
    acct = REEL_PAPER_ACCOUNT if frappe.db.exists("Account", REEL_PAPER_ACCOUNT) else ((dflt[0].expense_account if dflt else None) or "5111 - Cost of Goods Sold - VCL")
    cc = (dflt[0].buying_cost_center if dflt else None) or "Main - VCL"
    pdate = str(c["date"])[:10]
    ptime = "17:00:00" if "night" not in reel_s(c["shift"]).lower() else "23:59:00"
    if pdate >= str(frappe.utils.nowdate()):
        pdate = str(frappe.utils.nowdate())
        ptime = str(frappe.utils.nowtime())[:8]
    se = frappe.get_doc({"doctype": "Stock Entry", "stock_entry_type": "Material Issue", "purpose": "Material Issue", "company": company,
                         "set_posting_time": 1, "posting_date": pdate, "posting_time": ptime,
                         "remarks": "Reel " + rid + ": " + reel_kg(q) + " " + st["uom"] + " issued to " + c["machine"] + " (Ruling), run by " + reel_s(c.get("operator")) + ", " + how
                                    + ((", including " + reel_kg(waste) + " kg waste") if waste else "") + ". " + reel_s(c.get("source")) + " Approved by " + user + "."
                                    + (" Reel used up." if used_up else ""),
                         "items": [{"item_code": st["item"], "qty": q, "uom": st["uom"], "stock_uom": st["uom"], "conversion_factor": 1, "s_warehouse": st["warehouse"],
                                    "use_serial_batch_fields": 1, "batch_no": st["batch"], "expense_account": acct, "cost_center": cc}]})
    se.flags.ignore_permissions = True
    se.insert(ignore_permissions=True)
    se.submit()
    mv = frappe.get_doc({"doctype": "Reel Movement", "reel": rid, "item_code": st["item"], "batch_no": st["batch"], "action": "Used up" if used_up else "Issue", "qty": q,
                         "stock_uom": st["uom"], "qty_before": left, "qty_after": 0 if used_up else left - q, "from_warehouse": st["warehouse"], "department": "Ruling",
                         "machine": c["machine"], "person": reel_s(c.get("operator")) or user,
                         "reason": "Ruling run " + pdate + " " + reel_s(c["shift"]) + ", " + how + ((", " + reel_kg(waste) + " kg waste") if waste else ""),
                         "stock_entry": se.name, "source_ref": RULING_REF + c["ref"]})
    mv.insert(ignore_permissions=True)
    notes.append("Took " + reel_kg(q) + " kg out of reel " + rid + " (" + how + ((": " + reel_kg(q - waste) + " kg in the sheets, " + reel_kg(waste) + " kg waste") if waste else "") + "), "
                 + se.name + ". " + (reel_kg(left - q) + " kg left on the reel." if not used_up else "Reel used up."))
    if not used_up and left - q <= 2 * REEL_WASTE_KG:
        notes.append("CHECK: that is just over the " + str(REEL_WASTE_KG) + " kg waste limit. If the reel is finished, approve the rest as waste on the Scanned Sheets page.")
    out["used"] = round(q, 1)
    out["stock_entry"] = se.name
    out["value"] = round(frappe.utils.flt(frappe.db.get_value("Stock Entry", se.name, "total_outgoing_value")), 2)
    out["account"] = acct
    if out["value"]:
        notes.append("Value KES " + frappe.utils.fmt_money(out["value"], 0) + " to " + acct + ".")
    out["note"] = " ".join(notes)
    return out
# <<< reel block


def reel_leftovers():
    """Reels a ruling run left with a little paper, over the automatic waste limit: writing the rest off as waste needs a person's approval."""
    seen = {}
    out = []
    for m in frappe.get_all("Reel Movement", filters={"source_ref": ["like", RULING_REF + "%"], "action": "Issue"},
                            fields=["reel", "machine", "person", "stock_entry", "source_ref", "creation"], order_by="creation desc", limit_page_length=300):
        if seen.get(m.reel):
            continue
        seen[m.reel] = 1
        st = reel_state(m.reel)
        if st["left"] > 0.0005 and st["left"] <= 2 * REEL_WASTE_KG and st["stores_issued"] <= 0 and not st["hold"]:
            out.append({"reel": m.reel, "left": round(st["left"], 1), "description": st["description"], "warehouse": st["warehouse"], "machine": m.machine,
                        "person": m.person, "run_ref": str(m.source_ref)[len(RULING_REF):], "stock_entry": m.stock_entry})
    return out


def do_reel_waste():
    # approve the paper left on a reel as waste: issues what is left and marks the reel used up
    need_role()
    rid = txt(args.get("reel"))
    if not frappe.db.exists("Reel Intake", rid):
        frappe.throw("Reel " + rid + " was not found.")
    st = reel_state(rid)
    left = st["left"]
    if left <= 0.0005:
        frappe.throw("ERPNext holds nothing on reel " + rid + ".")
    if left > 2 * REEL_WASTE_KG:
        frappe.throw("Reel " + rid + " still holds " + reel_kg(left) + " kg. Only " + str(2 * REEL_WASTE_KG) + " kg or less can be approved as waste here.")
    if st["hold"]:
        frappe.throw("Reel " + rid + " is on hold.")
    company = frappe.db.get_value("Warehouse", st["warehouse"], "company") or "Vimit Converters Limited"
    dflt = frappe.get_all("Item Default", filters={"parent": st["item"], "parenttype": "Item", "company": company}, fields=["expense_account", "buying_cost_center"], limit_page_length=1)
    acct = REEL_PAPER_ACCOUNT if frappe.db.exists("Account", REEL_PAPER_ACCOUNT) else ((dflt[0].expense_account if dflt else None) or "5111 - Cost of Goods Sold - VCL")
    cc = (dflt[0].buying_cost_center if dflt else None) or "Main - VCL"
    se = frappe.get_doc({"doctype": "Stock Entry", "stock_entry_type": "Material Issue", "purpose": "Material Issue", "company": company,
                         "posting_date": frappe.utils.nowdate(),
                         "remarks": "Reel " + rid + ": " + reel_kg(left) + " " + st["uom"] + " left after ruling approved as waste by " + user + ". Reel used up.",
                         "items": [{"item_code": st["item"], "qty": left, "uom": st["uom"], "stock_uom": st["uom"], "conversion_factor": 1, "s_warehouse": st["warehouse"],
                                    "use_serial_batch_fields": 1, "batch_no": st["batch"], "expense_account": acct, "cost_center": cc}]})
    se.flags.ignore_permissions = True
    se.insert(ignore_permissions=True)
    se.submit()
    mv = frappe.get_doc({"doctype": "Reel Movement", "reel": rid, "item_code": st["item"], "batch_no": st["batch"], "action": "Used up", "qty": left, "stock_uom": st["uom"],
                         "qty_before": left, "qty_after": 0, "from_warehouse": st["warehouse"], "department": "Ruling", "machine": "Ruling", "person": user,
                         "reason": "Left after ruling, approved as waste", "stock_entry": se.name, "source_ref": RULING_REF + "waste:" + rid})
    mv.insert(ignore_permissions=True)
    value = round(frappe.utils.flt(frappe.db.get_value("Stock Entry", se.name, "total_outgoing_value")), 2)
    msg = reel_kg(left) + " kg on reel " + rid + " written off as waste, " + se.name + ", value KES " + frappe.utils.fmt_money(value, 0) + " to " + acct + "."
    if test:
        frappe.throw("TEST OK, nothing kept: " + msg)
    return {"reel": rid, "kg": round(left, 1), "stock_entry": se.name, "value": value, "message": msg}


def reel_plan(d, st):
    p = reel_plan0(d, st)
    rt = {}
    if st and st.get("reel") and p.get("take") and not p.get("empty") and p.get("check") is None:
        rt = {"stock_entry": "x", "used": p["take"]}
    p["west"] = reel_waste_est(p["sheet_kg"], p["sw"], p["ew"], p["finished"], rt) if p.get("sum") and "sw" in p else {"kg": 0, "basis": ""}
    return p


def waste_summary(d_from, d_to):
    # waste estimate on the approved ruling runs for the dates, by machine and by operator
    runs = frappe.get_all("VCL EB Ruling Run", filters=[["production_date", ">=", d_from], ["production_date", "<=", d_to], ["review_status", "=", "Approved"]],
                          fields=["name", "machine", "operator", "reel_width_mm", "cut_size_mm", "gsm", "sheets_counted", "waste_kg", "waste_basis", "other_job"], limit_page_length=0)
    by = {"machine": {}, "operator": {}}
    tot = {"runs": 0, "sheet_kg": 0, "waste_kg": 0, "unknown": 0}
    for r in runs:
        if txt(r.other_job):
            continue
        if not txt(r.waste_basis):
            tot["unknown"] = tot["unknown"] + 1
            continue
        sk = reel_sheet_kg(r.reel_width_mm, r.cut_size_mm, r.gsm, r.sheets_counted)
        wk = frappe.utils.flt(r.waste_kg)
        tot["runs"] = tot["runs"] + 1
        tot["sheet_kg"] = tot["sheet_kg"] + sk
        tot["waste_kg"] = tot["waste_kg"] + wk
        for dim in ["machine", "operator"]:
            key = txt(r.get(dim)) or "(blank)"
            if key not in by[dim]:
                by[dim][key] = {"name": key, "runs": 0, "sheet_kg": 0, "waste_kg": 0}
            g = by[dim][key]
            g["runs"] = g["runs"] + 1
            g["sheet_kg"] = g["sheet_kg"] + sk
            g["waste_kg"] = g["waste_kg"] + wk
    out = {"total": tot, "machine": [], "operator": []}
    for dim in ["machine", "operator"]:
        out[dim] = sorted([by[dim][x] for x in by[dim]], key=lambda g: g["name"])
    return out


def reel_plan0(d, st):
    """What approving this ruling line would take out of the reel, and the sum behind it. Shown on the page before approving; posts nothing."""
    reams = whole(d.get("full_reams"))
    spr = whole(d.get("sheets_per_ream")) or 500
    bal = whole(d.get("balance_sheets"))
    sheets = reams * spr + bal
    has = st and st.get("reel")
    width = num(d.get("reel_width_mm")) or (frappe.utils.flt(st.get("width_mm")) if has else 0)
    gsm = num(d.get("gsm")) or (frappe.utils.flt(st.get("gsm")) if has else 0)
    cut = num(d.get("cut_size_mm"))
    cut_mm = cut * 10 if (cut and cut < 200) else cut
    sw = num(d.get("start_weight_kg"))
    ew = num(d.get("end_weight_kg"))
    finished = 1 if str(d.get("reel_finished") or "") in ["1", "true", "True", "yes"] else 0
    sheet_kg = reel_sheet_kg(width, cut, gsm, sheets)
    p = {"sheets": sheets, "sheet_kg": sheet_kg, "weighed": round(sw - ew, 1) if (sw and ew and sw > ew) else 0, "take": 0, "waste": 0, "left_after": None, "how": "", "warn": ""}
    p["reams"] = reams
    p["spr"] = spr
    p["bal"] = bal
    p["width"] = width
    p["cut_mm"] = cut_mm
    p["gsm"] = gsm
    p["sw"] = sw
    p["ew"] = ew
    p["finished"] = finished
    p["reel_left"] = round(frappe.utils.flt(st.get("left")), 1) if has else None
    p["waste_limit"] = REEL_WASTE_KG
    p["sum"] = (str(reams) + " reams x " + str(spr) + (" + " + str(bal) if bal else "") + " = " + frappe.utils.fmt_money(sheets, 0) + " sheets") if sheets else "No sheets counted"
    if sheet_kg:
        p["sum"] = p["sum"] + " x " + str(int(width)) + " mm x " + str(int(cut_mm)) + " mm x " + str(round(gsm, 1)) + " gsm = " + reel_kg(sheet_kg) + " kg of paper in the sheets"
    elif sheets:
        miss = [x[0] for x in [["reel width", width], ["cut size", cut], ["gsm", gsm]] if not x[1]]
        p["sum"] = p["sum"] + ". Weight of the sheets cannot be worked out: no " + ", ".join(miss)
    need = None
    if p["weighed"]:
        need = p["weighed"]
        p["how"] = "start weight " + reel_kg(sw) + " less end weight " + reel_kg(ew)
        if sheet_kg and abs(need - sheet_kg) > max(10, 0.1 * sheet_kg):
            p["warn"] = "Weighed " + reel_kg(need) + " kg but the sheets weigh " + reel_kg(sheet_kg) + " kg: check the weights and the count."
    elif finished:
        p["how"] = "reel marked finished: everything left on it"
    elif sheet_kg:
        need = sheet_kg
        p["how"] = "no end weight, so the weight of the sheets"
    else:
        p["how"] = "no weights and the sheets cannot be weighed: nothing will be taken"
        return p
    if not has:
        p["take"] = round(need or sheet_kg or 0, 1)
        return p
    left = frappe.utils.flt(st.get("left"))
    if left <= 0.0005 and frappe.utils.flt(st.get("stores_issued")) <= 0:
        p["empty"] = 1
        p["take"] = 0
        p["left_after"] = 0
        return p
    if frappe.utils.flt(st.get("stores_issued")) > 0:
        p["take"] = 0
        p["check"] = round(need if need is not None else max(0, frappe.utils.flt(st.get("stores_issued")) - frappe.utils.flt(st.get("ruling_used"))), 1)
        return p
    q = left if need is None else need
    if q > left + 0.0005:
        p["warn"] = (p["warn"] + " " if p["warn"] else "") + "Run needs " + reel_kg(q) + " kg but the reel holds " + reel_kg(left) + " kg: only that will be taken."
        q = left
    if need is not None and 0.0005 < left - q <= REEL_WASTE_KG:
        p["waste"] = round(left - q, 1)
        q = left
    p["take"] = round(q, 1)
    p["left_after"] = round(left - q, 1)
    return p


def rul_extra(date, shift, dd):
    # the reel a ruling line names (or carries over) and what approving would take out of it
    info = None
    if txt(dd.get("reel")):
        rid = reel_find(dd.get("reel"), whole(dd.get("reel_width_mm")))
        info = reel_state(rid) if rid else {"reel": "", "missing": 1}
    elif reel_is_bal(dd.get("details")):
        info = reel_carry(txt(dd.get("machine")), date, shift, hms(dd.get("start_time")), "") or {"reel": "", "bal": 1}
    if info:
        info["asked"] = txt(dd.get("reel"))
    p = reel_plan(dd, info or {})
    if txt(dd.get("other_job")):
        p["other"] = txt(dd.get("other_job"))
        p["take"] = 0
        p["waste"] = 0
        p["west"] = {"kg": 0, "basis": ""}
    return {"reel_info": info, "paper": p}


def do_line_info():
    # fresh reel details and paper sum for one ruling line, right after a field on it is changed
    need_role()
    doc = frappe.get_doc(READ, txt(args.get("name")))
    if doc.target != "ruling":
        return {}
    return rul_extra(doc.production_date, doc.shift, jload(doc.data, {}))


def rul_machine(v):
    machine = txt(v).upper().replace("RULING", "R").replace(" ", "").replace(".", "-")
    if machine.startswith("R") and "-" not in machine and machine[1:].isdigit():
        machine = "R-" + machine[1:].zfill(2)
    return machine


def rul_mins(v):
    t = reel_s(v)
    p = t.split(":")
    if len(p) < 2 or not p[0].isdigit() or not p[1].isdigit():
        return None
    return int(p[0]) * 60 + int(p[1])


def run_match(date, shift, d, runs):
    """A saved ruling run this line looks like. runs = that date's runs (fetched once). Returns {"run", "exact", "why"} or None."""
    machine = rul_machine(d.get("machine"))
    start = rul_mins(hms(d.get("start_time")))
    reams = whole(d.get("full_reams"))
    bal = whole(d.get("balance_sheets"))
    reel = reel_find(d.get("reel"), whole(d.get("reel_width_mm"))) if txt(d.get("reel")) else ""
    best = None
    for x in runs:
        if str(x.production_date)[:10] != str(date)[:10] or x.shift != shift or x.machine != machine:
            continue
        why = []
        xs = rul_mins(x.start_time)
        same_start = start is not None and xs is not None and start == xs
        if same_start:
            why.append("same start time")
        elif start is not None and xs is not None and abs(start - xs) <= 30:
            why.append("start time within 30 minutes")
        same_out = int(x.full_reams or 0) == reams and int(x.balance_sheets or 0) == bal and (reams or bal)
        if same_out:
            why.append("same reams and balance")
        if reel and reel_s(x.reel) == reel:
            why.append("same reel")
        if not why:
            continue
        m = {"run": x.name, "exact": 1 if (same_start and same_out) else 0, "why": ", ".join(why), "score": len(why) + (2 if same_start and same_out else 0)}
        if best is None or m["score"] > best["score"]:
            best = m
    return best


def run_minutes(start, end):
    # minutes a run took from its two clock times; a run that ends "before" it starts went past midnight
    a = rul_mins(start)
    b = rul_mins(end)
    if a is None or b is None or a == b:
        return 0
    if b < a:
        b = b + 1440
    return b - a


def do_day_view():
    """What was actually produced each day, one row per posting: ruling runs and floor jobs (exercise-book entries come from production_logs log)."""
    need_role()
    d_to = ymd(args.get("to")) or frappe.utils.nowdate()
    d_from = ymd(args.get("from")) or str(frappe.utils.add_days(d_to, -6))
    ruling = []
    for r in frappe.get_all("VCL EB Ruling Run", filters=[["production_date", ">=", d_from], ["production_date", "<=", d_to]],
                            fields=["name", "production_date", "shift", "machine", "operator", "start_time", "end_time", "material", "gsm", "reel_width_mm", "cut_size_mm",
                                    "output", "ruling", "reel", "other_job", "sheets_per_ream", "full_reams", "balance_sheets", "sheets_counted", "paper_used_kg",
                                    "waste_kg", "waste_basis", "stock_entry", "review_status", "entry_ref"],
                            order_by="production_date asc, machine asc, start_time asc", limit_page_length=0):
        sheets = whole(r.sheets_counted) or (whole(r.full_reams) * (whole(r.sheets_per_ream) or 500) + whole(r.balance_sheets))
        mins = run_minutes(r.start_time, r.end_time)
        ruling.append({"name": r.name, "date": str(r.production_date), "shift": r.shift, "machine": r.machine, "operator": txt(r.operator), "start": reel_s(r.start_time)[:5].rstrip(":"),
                       "end": reel_s(r.end_time)[:5].rstrip(":"), "mins": mins, "material": txt(r.material), "output": txt(r.output) or txt(r.ruling), "reel": txt(r.reel),
                       "other_job": txt(r.other_job), "sheets": sheets, "reams": round(sheets / float(whole(r.sheets_per_ream) or 500), 2),
                       "sheet_kg": reel_sheet_kg(r.reel_width_mm, r.cut_size_mm, r.gsm, sheets), "paper_kg": frappe.utils.flt(r.paper_used_kg),
                       "waste_kg": frappe.utils.flt(r.waste_kg) if txt(r.waste_basis) else None, "stock_entry": txt(r.stock_entry), "status": txt(r.review_status), "ref": txt(r.entry_ref)})
    floor = []
    days = frappe.get_all("VCL Daily Production", filters=[["production_date", ">=", d_from], ["production_date", "<=", d_to]], fields=["name", "production_date", "status"], limit_page_length=0)
    by_day = {}
    for d in days:
        by_day[d.name] = d
    if days:
        for it in frappe.get_all("VCL Daily Production Item", filters={"parent": ["in", [d.name for d in days]], "parenttype": "VCL Daily Production"},
                                 fields=["name", "parent", "idx", "department", "machine", "customer_name", "job_name", "planned_quantity", "actual_quantity", "uom", "status",
                                         "start_time", "completed_time", "production_job_card", "notes"], order_by="parent asc, idx asc", limit_page_length=0):
            mins = 0
            if it.start_time and it.completed_time:
                secs = frappe.utils.time_diff_in_seconds(it.completed_time, it.start_time)
                if secs < 0:
                    secs = secs + 86400
                mins = int(secs / 60)
            notes = txt(it.notes)
            op = ""
            if "Operator: " in notes:
                op = notes.split("Operator: ")[1].split(".")[0].strip()
            floor.append({"day": it.parent, "date": str(by_day[it.parent].production_date), "department": txt(it.department), "machine": txt(it.machine), "customer": txt(it.customer_name),
                          "job": txt(it.job_name), "planned": frappe.utils.flt(it.planned_quantity), "qty": frappe.utils.flt(it.actual_quantity), "uom": txt(it.uom), "status": txt(it.status),
                          "start": str(it.start_time or "")[11:16], "end": str(it.completed_time or "")[11:16], "mins": mins, "job_card": txt(it.production_job_card), "operator": op,
                          "scanned": 1 if "Read from photo" in notes else 0})
    return {"from": d_from, "to": d_to, "ruling": ruling, "floor": floor, "user": user}


def approve_ruling(doc, d):
    machine = txt(d.get("machine")).upper().replace("RULING", "R").replace(" ", "").replace(".", "-")
    if machine.startswith("R") and "-" not in machine and machine[1:].isdigit():
        machine = "R-" + machine[1:].zfill(2)
    if machine not in ["R-01", "R-02", "R-03", "R-04"]:
        frappe.throw(doc.name + ": machine must be R-01 to R-04.")
    operator = txt(d.get("operator"))
    if not operator:
        frappe.throw(doc.name + ": operator missing.")
    start = hms(d.get("start_time"))
    end = hms(d.get("end_time"))
    reams = whole(d.get("full_reams"))
    bal = whole(d.get("balance_sheets"))
    spr = whole(d.get("sheets_per_ream")) or 500
    if reams <= 0 and bal <= 0:
        frappe.throw(doc.name + ": no reams or balance sheets.")
    same = frappe.get_all("VCL EB Ruling Run", filters={"production_date": doc.production_date, "shift": doc.shift, "machine": machine, "start_time": start or ["is", "not set"],
                                                        "full_reams": reams, "balance_sheets": bal}, fields=["name"], limit_page_length=1)
    if same:
        frappe.throw(doc.name + ": already saved as " + same[0].name + " (same machine, date, shift, start time and reams).")
    if str(d.get("not_dup") or "") != "1":
        near = run_match(doc.production_date, doc.shift, d, frappe.get_all("VCL EB Ruling Run", filters={"production_date": doc.production_date, "shift": doc.shift, "machine": machine},
                                                                     fields=["name", "production_date", "shift", "machine", "start_time", "full_reams", "balance_sheets", "reel"], limit_page_length=0))
        if near:
            frappe.throw(doc.name + ": looks like ruling run " + near["run"] + " already saved (" + near["why"] + "). Reject it, or press \"It is a different run\" and approve again.")
    sw = num(d.get("start_weight_kg"))
    ew = num(d.get("end_weight_kg"))
    counted = reams * spr + bal
    finished = 1 if str(d.get("reel_finished") or "") in ["1", "true", "True", "yes"] else 0
    used = 0
    if sw and ew:
        used = sw - ew
    elif sw and finished:
        used = sw
    other = txt(d.get("other_job"))[:140]
    if other:
        orid = reel_find(d.get("reel"), whole(d.get("reel_width_mm"))) if txt(d.get("reel")) else ""
        rt = {"reel": orid, "used": 0, "stock_entry": "", "value": 0, "account": "",
              "note": "OTHER JOB (not exercise books): " + other + ". Paper not taken out of stock here" + ((": issue reel " + orid + " on the reel card") if orid else "") + "."}
    else:
      rt = reel_issue({"ref": doc.name, "soft": 0, "date": doc.production_date, "shift": doc.shift, "start": start, "machine": machine, "operator": operator,
                     "source": "Ruling line " + doc.name + " read from photo " + doc.capture + ".", "skip_run": "", "reel": d.get("reel"),
                     "bal": reel_is_bal(d.get("details")), "width": d.get("reel_width_mm"), "gsm": d.get("gsm"), "cut": d.get("cut_size_mm"),
                     "sw": sw, "ew": ew, "finished": finished, "sheets": counted})
    if rt["reel"] and not other:
        used = rt["used"]
    west = {"kg": 0, "basis": ""} if other else reel_waste_est(reel_sheet_kg(d.get("reel_width_mm"), d.get("cut_size_mm"), d.get("gsm"), counted), sw, ew, finished, rt)
    mat = txt(d.get("material")).upper().replace("/", "").replace(" ", "")
    comments = "Read from photo " + doc.capture + " (" + doc.name + "), approved by " + user + "."
    if txt(d.get("details")):
        comments = comments + " " + txt(d.get("details"))
    if txt(doc.doubts):
        comments = comments + " Reader doubts: " + txt(doc.doubts)
    if rt["note"]:
        comments = rt["note"] + " " + comments
    run = frappe.get_doc({
        "doctype": "VCL EB Ruling Run", "production_date": doc.production_date, "shift": doc.shift, "machine": machine, "operator": operator,
        "start_time": start or None, "end_time": end or None, "material": mat if mat in ["NP", "BP"] else "", "gsm": num(d.get("gsm")),
        "reel_width_mm": whole(d.get("reel_width_mm")), "cut_size_mm": whole(d.get("cut_size_mm")), "output": txt(d.get("output")), "ruling": txt(d.get("ruling")),
        "start_dia_mm": whole(d.get("start_dia_mm")), "start_weight_kg": sw, "end_dia_mm": whole(d.get("end_dia_mm")), "end_weight_kg": ew,
        "reel_finished": finished, "sheets_per_ream": spr, "full_reams": reams, "balance_sheets": bal, "paper_used_kg": used, "sheets_counted": counted,
        "comments": comments[:1000], "entry_ref": doc.name, "waste_kg": west["kg"], "waste_basis": west["basis"], "other_job": other, "reel": rt["reel"], "stock_entry": rt["stock_entry"], "review_status": "Approved", "approved_by": user, "approved_on": frappe.utils.now(),
    })
    run.insert(ignore_permissions=True)
    return "Saved ruling run " + run.name + ". " + rt["note"] + ((" Waste estimate " + reel_kg(west["kg"]) + " kg (from " + west["basis"] + ").") if west["basis"] else "")


def approve_floor(doc, d, meta):
    machine = txt(d.get("machine"))
    mrow = None
    for m in meta["machines"]:
        if m.name.lower() == machine.lower():
            mrow = m
    if not mrow:
        frappe.throw(doc.name + ": pick a machine from the list (\"" + machine + "\" is not one).")
    department = txt(d.get("department")) or mrow.department
    if department not in meta["departments"]:
        department = mrow.department
    customer = txt(d.get("customer"))
    job = txt(d.get("job"))
    if not customer or not job:
        frappe.throw(doc.name + ": customer and job are both needed.")
    uom = txt(d.get("uom")).lower()
    if uom not in UOMS:
        uom = "pcs"
    status = txt(d.get("status")) or "Completed"
    if status not in ["Planned", "Not Started", "Running", "Paused", "Completed", "Carried Forward"]:
        status = "Completed"
    date = str(doc.production_date)
    day_name = frappe.db.get_value("VCL Daily Production", {"production_date": date}, "name")
    if day_name:
        day = frappe.get_doc("VCL Daily Production", day_name)
        if day.status == "Closed":
            frappe.throw(doc.name + ": production day " + date + " is Closed.")
    else:
        day = frappe.get_doc({"doctype": "VCL Daily Production", "production_date": date, "status": "Open", "submitted_by": user})
    actual = num(d.get("actual_qty"))
    for it in day.get("items") or []:
        if it.machine == mrow.name and txt(it.customer_name).lower() == customer.lower() and txt(it.job_name).lower() == job.lower() and frappe.utils.flt(it.actual_quantity) == actual:
            frappe.throw(doc.name + ": the same machine, customer, job and quantity is already on " + day.name + ".")
    st = hms(d.get("start_time"))
    en = hms(d.get("end_time"))
    notes = "Read from photo " + doc.capture + " (" + doc.name + ")."
    for label in [["operator", "Operator"], ["details", "Details"]]:
        if txt(d.get(label[0])):
            notes = notes + " " + label[1] + ": " + txt(d.get(label[0])) + "."
    paper = []
    for label in [["material", "", ""], ["gsm", "", " gsm"], ["reel_width_mm", "reel width ", " mm"], ["cut_size_mm", "cut ", " mm"], ["output", "output ", ""], ["reel", "reel no ", ""],
                  ["start_dia_mm", "start dia ", ""], ["start_weight_kg", "start ", " kg"], ["end_dia_mm", "end dia ", ""], ["end_weight_kg", "end ", " kg"]]:
        if txt(d.get(label[0])):
            paper.append(label[1] + txt(d.get(label[0])) + label[2])
    if whole(d.get("full_reams")) or whole(d.get("balance_sheets")):
        spr = whole(d.get("sheets_per_ream")) or 500
        paper.append(str(whole(d.get("full_reams"))) + " reams x " + str(spr) + " + " + str(whole(d.get("balance_sheets"))) + " = " + str(whole(d.get("full_reams")) * spr + whole(d.get("balance_sheets"))) + " sheets")
    if paper:
        notes = notes + " Paper: " + ", ".join(paper) + "."
    if txt(doc.doubts):
        notes = notes + " Reader doubts: " + txt(doc.doubts)
    day.append("items", {
        "department": department, "machine": mrow.name, "customer_name": customer, "job_name": job, "planned_quantity": num(d.get("planned_qty")),
        "actual_quantity": actual, "uom": uom, "status": status, "start_time": (date + " " + st) if st else None,
        "completed_time": (date + " " + en) if en else None, "notes": notes[:1000], "source": "Manual",
        "production_job_card": txt(d.get("job_card"))[:140],
    })
    if day_name:
        day.save(ignore_permissions=True)
    else:
        day.insert(ignore_permissions=True)
    return "Added to production day " + day.name + " (" + mrow.name + ")."


def do_approve():
    need_role()
    names = jload(args.get("names"), [])
    if not names:
        frappe.throw("Nothing chosen.")
    meta = {"machines": frappe.get_all("VCL Production Machine", filters={"active": 1}, fields=["name", "department"], limit_page_length=0),
            "departments": [x for x in str(frappe.get_meta("VCL Daily Production Item").get_field("department").options or "").split("\n") if x]}
    keyed = []
    for n in names:
        kd = frappe.db.get_value(READ, n, ["target", "production_date", "shift", "data"], as_dict=True)
        k = ""
        if kd and kd.target == "ruling":
            k = reel_when(kd.production_date, kd.shift, hms(jload(kd.data, {}).get("start_time")))
        keyed.append([k, len(keyed), n])
    names = [x[2] for x in sorted(keyed)]
    done = []
    for n in names:
        doc = pending_doc(n)
        not_held(doc)
        if doc.status == "Duplicate":
            frappe.throw(n + " is marked Duplicate. Use \"Keep, it is real\" first.")
        d = jload(doc.data, {})
        if doc.target.startswith("eb_"):
            frappe.throw(n + " is an exercise-book line; it posts through Production Logs.")
        if doc.target == "ruling":
            res = approve_ruling(doc, d)
        elif doc.target == "floor":
            res = approve_floor(doc, d, meta)
        else:
            res = "Recorded as read by " + user + ". No ERPNext record type for this sheet yet."
        stamp(doc, res)
        done.append({"name": n, "result": res})
    if test:
        frappe.throw("TEST OK, nothing kept: " + str(len(done)) + " line(s) would be approved. " + " ".join([x["result"] for x in done])[:600])
    return {"approved": done}


# ------------------------------------------------------------------ sheets: retag, move a photo, read again (08/12/2026, Tanuj)
def cap_note(old, add):
    return (str(old or "").strip() + "\n" + add).strip()


def do_retag():
    """Change a sheet's area, date or shift. Lines to check that carry the sheet's old date and shift follow it; lines read
    with another date (notebook pages hold several days) and approved lines keep theirs."""
    need_role()
    c = capture_row(args.get("capture"))
    station = txt(args.get("station")) or c.station
    date = ymd(args.get("date")) or str(c.date)
    shift = norm_shift(args.get("shift")) or c.shift
    if date > frappe.utils.nowdate():
        frappe.throw("The date is in the future.")
    old_date = str(c.date)[:10]
    said = []
    if station != c.station:
        said.append("area " + txt(c.station) + " -> " + station)
    if date != old_date:
        said.append("date " + old_date + " -> " + date)
    if shift != c.shift:
        said.append(str(c.shift) + " -> " + shift)
    if not said:
        return {"changed": 0, "lines": 0}
    moved = 0
    if date != old_date or shift != c.shift:
        for r in frappe.get_all(READ, filters={"capture": c.name, "status": ["in", ["Pending", "Duplicate"]], "production_date": old_date, "shift": c.shift}, pluck="name", limit_page_length=0):
            frappe.db.set_value(READ, r, {"production_date": date, "shift": shift})
            moved = moved + 1
    frappe.db.set_value(PCAP, c.name, {"station": station, "date": date, "shift": shift,
                                       "notes": cap_note(c.notes, "Retagged by " + user + " on " + frappe.utils.now()[:16] + ": " + "; ".join(said) + ".")})
    return {"changed": 1, "lines": moved}


def lines_on(capture, no):
    """Readings of one photo. A reading with no photo number belongs to photo 1 (as the page shows it)."""
    out = []
    for r in frappe.get_all(READ, filters={"capture": capture}, fields=["name", "photo_no", "status"], limit_page_length=0):
        pn = frappe.utils.cint(r.photo_no) or 1
        if pn == no:
            out.append(r)
    return out


def do_move_photo():
    """Move one photo, with the lines read from it, to another sheet or to a new sheet.
    A photo with no lines that lands on a new sheet is read again there (with the new area); one with lines keeps them."""
    need_role()
    src = capture_row(args.get("capture"))
    no = frappe.utils.cint(args.get("photo_no"))
    sdoc = frappe.get_doc(PCAP, src.name)
    rows = sorted(sdoc.photos, key=lambda x: x.idx)
    if no < 1 or no > len(rows):
        frappe.throw("No photo " + str(no) + " on " + src.name + ".")
    if src.read_status == "Reading":
        frappe.throw(src.name + " is being read right now. Try again in a few minutes.")
    row = rows[no - 1]
    mine = lines_on(src.name, no)
    to = txt(args.get("to"))
    if to and to == src.name:
        frappe.throw("Pick another sheet.")
    if to:
        t = capture_row(to)
        if t.read_status == "Reading":
            frappe.throw(t.name + " is being read right now. Try again in a few minutes.")
        if mine and not t.read_status:
            frappe.throw(t.name + " has not been read yet, so its photos would be read again with these lines. Move this photo to a new sheet instead.")
        tdoc = frappe.get_doc(PCAP, t.name)
        tdoc.append("photos", {"photo": row.photo, "caption": row.caption})
        tdoc.notes = cap_note(tdoc.notes, "Photo " + str(no) + " of " + src.name + " moved here by " + user + " on " + frappe.utils.now()[:16] + ".")
        tdoc.save(ignore_permissions=True)
    else:
        station = txt(args.get("station")) or src.station
        date = ymd(args.get("date")) or str(src.date)
        if date > frappe.utils.nowdate():
            frappe.throw("The date is in the future.")
        shift = norm_shift(args.get("shift")) or src.shift
        tdoc = frappe.get_doc({"doctype": PCAP, "date": date, "shift": shift, "station": station,
                               "notes": "[Moved] Photo " + str(no) + " of " + src.name + ", moved by " + user + " on " + frappe.utils.now()[:16] + ".",
                               "read_status": "Read" if mine else "", "read_note": (str(len(mine)) + " line(s) came with the photo from " + src.name + ".") if mine else "",
                               "photos": [{"photo": row.photo, "caption": row.caption}]})
        tdoc.insert(ignore_permissions=True)
    new_no = len(frappe.get_all("Daily Production Capture Photo", filters={"parent": tdoc.name, "parenttype": PCAP}, limit_page_length=0))
    for r in mine:
        frappe.db.set_value(READ, r.name, {"capture": tdoc.name, "photo_no": new_no})
    # the photos after it on the old sheet move up one place, and so do their lines
    for r in frappe.get_all(READ, filters={"capture": src.name}, fields=["name", "photo_no"], limit_page_length=0):
        pn = frappe.utils.cint(r.photo_no) or 1
        if pn > no:
            frappe.db.set_value(READ, r.name, "photo_no", pn - 1)
    sdoc.remove(row)
    left = len(sdoc.photos)
    deleted = 0
    if not left and not frappe.get_all(READ, filters={"capture": src.name}, limit_page_length=1):
        frappe.delete_doc(PCAP, src.name, ignore_permissions=True)
        deleted = 1
    else:
        sdoc.notes = cap_note(sdoc.notes, "Photo " + str(no) + " moved to " + tdoc.name + " by " + user + " on " + frappe.utils.now()[:16] + ".")
        sdoc.save(ignore_permissions=True)
    return {"to": tdoc.name, "lines": len(mine), "deleted": deleted, "read": 0 if (mine or to) else 1}


def do_reread():
    """Read a sheet again (after its area was corrected, say). Only when nothing on it has been approved or rejected."""
    need_role()
    c = capture_row(args.get("capture"))
    if c.read_status == "Reading":
        frappe.throw(c.name + " is being read right now.")
    if str(c.creation)[:10] < READER_SINCE:
        frappe.throw(c.name + " was sent before the reader started; it was entered by hand.")
    rs = frappe.get_all(READ, filters={"capture": c.name}, fields=["name", "status"], limit_page_length=0)
    kept = [r for r in rs if r.status not in ["Pending", "Duplicate"]]
    if kept:
        frappe.throw(str(len(kept)) + " line(s) on this sheet are already approved or rejected, so it can't be read again. Move the photo that needs reading to a new sheet instead.")
    for r in rs:
        frappe.delete_doc(READ, r.name, ignore_permissions=True, force=True)
    frappe.db.set_value(PCAP, c.name, {"read_status": "", "read_note": "Read again: asked by " + user + " on " + frappe.utils.now()[:16] + "."})
    return {"cleared": len(rs)}


if action == "queue":
    frappe.response["message"] = do_queue()
elif action == "claim":
    frappe.response["message"] = do_claim()
elif action == "submit":
    frappe.response["message"] = do_submit()
elif action == "unplaced":
    frappe.response["message"] = do_unplaced()
elif action == "place":
    frappe.response["message"] = do_place()
elif action == "fail":
    frappe.response["message"] = do_fail()
elif action == "line_info":
    frappe.response["message"] = do_line_info()
elif action == "reel_waste":
    frappe.response["message"] = do_reel_waste()
elif action == "day_view":
    frappe.response["message"] = do_day_view()
elif action == "job_cards":
    frappe.response["message"] = job_cards()
elif action == "lookups":
    frappe.response["message"] = do_lookups()
elif action == "list":
    frappe.response["message"] = do_list()
elif action == "save":
    frappe.response["message"] = do_save()
elif action == "reject":
    frappe.response["message"] = do_reject()
elif action == "hold":
    frappe.response["message"] = do_hold()
elif action == "release":
    frappe.response["message"] = do_release()
elif action == "recheck":
    frappe.response["message"] = do_recheck()
elif action == "set_aside":
    frappe.response["message"] = do_set_aside()
elif action == "reopen":
    frappe.response["message"] = do_reopen()
elif action == "mark":
    frappe.response["message"] = do_mark()
elif action == "approve":
    frappe.response["message"] = do_approve()
elif action == "retag":
    frappe.response["message"] = do_retag()
elif action == "move_photo":
    frappe.response["message"] = do_move_photo()
elif action == "reread":
    frappe.response["message"] = do_reread()
else:
    frappe.throw("Unknown action.")
