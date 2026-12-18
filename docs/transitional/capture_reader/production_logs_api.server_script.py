# Server Script "Production Logs API" (type API, method production_logs)  ->  /api/method/production_logs
# Production Logs: the Excel-style page /production-v3/production-logs posts through this.
# Renamed 02/12/2026 from "EB Daily Sheet API" / eb_sheet (the Exercise Book Daily Sheet); the old script is disabled.
# actions: meta | log | plan | post | test_post | clear_flag | ruling_log | ruling_approve
# (test_post writes everything, then throws so nothing is kept; ruling_approve with test=1 does the same)
# Sandbox rules (safe_exec): no imports, no names starting with "_", no "x[k] += 1", no tuple-unpacking assignment.

STORES = "Work In Progress - VCL"  # Tanuj 18/12/2026: book stock (covers, folds, inserts) posts to WIP; was "Stores - VCL", renamed to "Ink Room - VCL" on 14/12
CARTON_WH = "Ink Room - VCL"  # empty cartons are bought stock and still sit in the old store
MEZZ = "Warehouse 5 - Mezzanine - VCL"
FG = "Finished Goods - VCL"
COMPANY = "Vimit Converters Limited"
BRANDS = {"PNC": "Prince", "SWR": "Swara", "HI5": "Hi5"}
BOOK_PREFIX = {"Prince": ["PNCEB", "BP"], "Swara": ["SWREB", "NP"], "Hi5": ["Hi5", "BP"]}
CARTONS = {"A4|Prince": "PNC-EMPTY-CARTON-A4-EXBK-COMMON-425 x 305 x 260", "A4|Swara": "SWR- COMMON CARTON 280 MM",
           "A5|Prince": "PNCSWR-EMPTY-CARTON-A5-PLAINF-DPL", "A5|Swara": "PNCSWR-EMPTY-CARTON-A5-PLAINF-DPL"}
ROLES = ["System Manager", "Stock Manager", "Stock User", "Manufacturing Manager", "Manufacturing User",
         "VCL Production Manager", "VCL Production User"]
SYSTEM_RUNS = ["COVER TOP-UP", "FOLD TOP-UP", "INSERTS TOP-UP", "COVER TRANSFER", "OPENING", "PACKING", "INSERTS", "MILLER", "SOLNA", "OLD FOLD STOCK"]
BACK_DAYS = 31
# minute slots inside a shift so the stock ledger runs in production order
SLOT = {"printing": "00", "folding": "10", "transfers": "20", "auto_transfer": "25", "auto_cover": "25", "auto_fold": "26", "inserts": "30", "auto_ins": "40", "packing": "45"}
STATION = {"printing": "covers", "folding": "folds", "inserts": "inserts", "packing": "packing", "transfers": "covers"}

args = frappe.form_dict
action = (args.get("action") or "meta").strip()
user = frappe.session.user


def fmt(n):
    n = int(n)
    s = str(abs(n))
    out = ""
    while len(s) > 3:
        out = "," + s[-3:] + out
        s = s[:-3]
    return ("-" if n < 0 else "") + s + out


def has_role():
    if user == "Administrator":
        return True
    r = frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User", "role": ["in", ROLES]}, fields=["role"], limit_page_length=1)
    return len(r) > 0


def dmy(d):
    d = str(d)[:10]
    return d[8:10] + "-" + d[5:7] + "-" + d[0:4]


def ymd_from_dmy(t):
    t = (t or "").strip()
    if len(t) >= 10 and t[2] == "-" and t[5] == "-":
        return t[6:10] + "-" + t[3:5] + "-" + t[0:2]
    return ""


def item_tail(brand_code, size, pages, ruling):
    return brand_code + "-" + size + "-" + str(int(pages)).zfill(3) + "PG-" + ruling


def clean_int(v):
    t = str(v if v is not None else "").replace(",", "").replace(" ", "").strip()
    if t == "":
        return 0
    try:
        f = float(t)
    except Exception:
        return None
    if f < 0 or f != int(f):
        return None
    return int(f)


def norm_brand(v):
    t = str(v or "").strip().upper().replace("-", "").replace(" ", "")
    if t in ["NP", "SWR", "SWARA"]:
        return "SWR"
    if t in ["BP", "PNC", "PRINCE"]:
        return "PNC"
    if t in ["HI5", "HIFIVE"]:
        return "HI5"
    return ""


def norm_shift(v):
    t = str(v or "").strip().lower()
    if t.startswith("d"):
        return "Day Shift"
    if t.startswith("n"):
        return "Night Shift"
    return ""


def parse_remarks(rem):
    out = {"run": "", "pdate": "", "shift": "", "station": "", "group": "", "machine": "", "sheets": "", "operator": "",
           "cartons": "", "loose": "", "flag": "FLAG" in (rem or ""), "note": "", "school": 0}
    parts = (rem or "").split(" · ")
    for p in parts:
        p = p.strip()
        if p.startswith("run ") and not out["run"]:
            out["run"] = p[4:].strip()
        elif p.startswith("Production ") and not out["pdate"]:
            rest = p[11:].strip()
            out["pdate"] = ymd_from_dmy(rest[:10])
            if "Night" in rest:
                out["shift"] = "Night Shift"
            elif "Day" in rest:
                out["shift"] = "Day Shift"
        elif p.startswith("Station "):
            out["station"] = p[8:].strip()
        elif p.startswith("Group "):
            out["group"] = p[6:].strip()
        elif p.startswith("Machine "):
            out["machine"] = p[8:].split(" (")[0].strip()
        elif p.startswith("sheets "):
            out["sheets"] = p[7:].strip()
        elif p.startswith("Operator "):
            out["operator"] = p[9:].strip()
        elif (p.startswith("Printing tab: ") or p.startswith("Printing: ")) and "(" in p and not out["operator"]:
            out["operator"] = p.split("(")[1].split(")")[0].strip().title()
            if not out["sheets"]:
                w = p.split(")")[1].strip().split(" ")[0].replace(",", "") if ")" in p else ""
                out["sheets"] = w if w.isdigit() else ""
        elif p == "School":
            out["school"] = 1
        elif p.startswith("cartons "):
            out["cartons"] = p[8:].strip()
        elif p.startswith("loose "):
            out["loose"] = p[6:].strip()
        elif p.startswith("Note "):
            out["note"] = p[5:].strip()
    return out


def bin_qty(item, wh):
    return frappe.db.get_value("Bin", {"item_code": item, "warehouse": wh}, "actual_qty") or 0


def qty_from(item, wh, at):
    """Stock an entry posted at `at` can take without ERPNext refusing it: the balance at that moment, or the lowest balance
    any later entry leaves, whichever is less (ERPNext checks both). 08/12/2026: the plan used the Bin (today's balance), so a
    back-dated packing line passed Check, skipped the INSERTS TOP-UP and was then stopped on Approve."""
    if not at:
        return bin_qty(item, wh)
    before = frappe.db.sql("""select qty_after_transaction from `tabStock Ledger Entry`
        where item_code=%s and warehouse=%s and is_cancelled=0 and posting_datetime<=%s
        order by posting_datetime desc, creation desc limit 1""", (item, wh, at))
    base = frappe.utils.flt(before[0][0]) if before else 0
    later = frappe.db.sql("""select min(qty_after_transaction) from `tabStock Ledger Entry`
        where item_code=%s and warehouse=%s and is_cancelled=0 and posting_datetime>%s""", (item, wh, at))
    low = later[0][0] if later else None
    if low is not None and frappe.utils.flt(low) < base:
        return frappe.utils.flt(low)
    return base


def item_ok(code):
    return bool(frappe.db.get_value("Item", {"name": code, "disabled": 0}, "name"))


# ------------------------------------------------------------------ meta
def do_meta():
    groups = []
    for it in frappe.get_all("Item", filters={"item_code": ["like", "COV-%"], "disabled": 0}, fields=["item_code"], limit_page_length=0):
        bits = it.item_code.split("-")
        if len(bits) != 5 or bits[1] not in BRANDS:
            continue
        pg = bits[3].replace("PG", "")
        groups.append({"brand": bits[1], "size": bits[2], "pages": int(pg) if pg.isdigit() else pg, "ruling": bits[4]})
    have_fld = {}
    for it in frappe.get_all("Item", filters={"item_code": ["like", "INS-%"], "disabled": 0}, fields=["item_code"], limit_page_length=0):
        have_fld[it.item_code[4:]] = 1
    for g in groups:
        g["ins"] = 1 if have_fld.get(item_tail(g["brand"], g["size"], g["pages"], g["ruling"])) else 0
    names = {"folding": [], "inserts": [], "printing": [], "packing": [], "transfers": []}
    seen = {}
    for f in frappe.get_all("VCL EB Folder", fields=["name"], limit_page_length=0):
        names["folding"].append(f.name)
    for f in frappe.get_all("VCL EB Inserter", fields=["name"], limit_page_length=0):
        names["inserts"].append(f.name)
    since = frappe.utils.add_days(frappe.utils.nowdate(), -60)
    for e in frappe.get_all("Stock Entry", filters={"remarks": ["like", "Capture v3%"], "docstatus": 1, "posting_date": [">=", since]},
                            fields=["remarks"], limit_page_length=0):
        p = parse_remarks(e.remarks)
        r = p["run"]
        if not r or r.upper() in SYSTEM_RUNS or "-" in r and ("Night" in r or "Day" in r):
            continue
        tab = {"folds": "folding", "inserts": "inserts", "packing": "packing"}.get(p["station"])
        if p["station"] == "covers" and p["operator"]:
            tab = "printing"
            r = p["operator"]
        if not tab:
            continue
        key = tab + "|" + r.lower()
        if seen.get(key):
            continue
        seen[key] = 1
        names[tab].append(r)
    # tidy: drop shift-in-name variants and system runs; prefer full names over first names
    for tab in names:
        full = [n for n in names[tab] if " " in n.strip() and "night" not in n.lower() and " day" not in n.lower() and n.upper() != n]
        firsts = {}
        for n in full:
            firsts[n.split(" ")[0].lower()] = 1
        keep = {}
        out = []
        for n in full + names[tab]:
            k = n.strip().lower()
            if keep.get(k) or "night" in k or k.endswith(" day") or "backfill" in k:
                continue
            if " " not in k and firsts.get(k):
                continue
            keep[k] = 1
            out.append(n.strip() if n.upper() != n else n.strip().title())
        names[tab] = sorted(out)
    machines = []
    for m in frappe.get_all("VCL Production Machine", filters={"active": 1}, fields=["name", "asset", "eb_stations"], limit_page_length=0):
        if "covers" in str(m.eb_stations or "").lower():
            machines.append({"name": m.name, "asset": m.asset or ""})
    return {"groups": groups, "names": names, "machines": machines, "today": frappe.utils.nowdate(), "user": user,
            "full_name": frappe.db.get_value("User", user, "full_name") or user, "can_post": has_role(), "back_days": BACK_DAYS}


# ------------------------------------------------------------------ log
def do_log():
    d_from = args.get("from") or frappe.utils.add_days(frappe.utils.nowdate(), -6)
    d_to = args.get("to") or frappe.utils.nowdate()
    ents = frappe.get_all("Stock Entry", filters=[["remarks", "like", "Capture v3%"], ["docstatus", "<", 2],
                          ["posting_date", ">=", d_from], ["posting_date", "<=", frappe.utils.add_days(d_to, 1)]],
                          fields=["name", "posting_date", "posting_time", "stock_entry_type", "remarks", "docstatus", "owner"],
                          order_by="posting_date asc, posting_time asc, name asc", limit_page_length=0)
    names = [e.name for e in ents]
    items = {}
    if names:
        for d in frappe.get_all("Stock Entry Detail", filters={"parent": ["in", names]},
                                fields=["parent", "item_code", "qty", "s_warehouse", "t_warehouse"], limit_page_length=0):
            if not items.get(d.parent):
                items[d.parent] = []
            items[d.parent].append(d)
    rows = []
    for e in ents:
        p = parse_remarks(e.remarks)
        # ERPNext posting_date is the source of truth (so amending the date in ERPNext moves the row);
        # the "Production DD-MM-YYYY" tag in remarks is only a fallback
        pdate = str(e.posting_date) if e.posting_date else p["pdate"]
        if pdate < str(d_from) or pdate > str(d_to):
            continue
        its = items.get(e.name) or []
        g = p["group"].split("|")
        row = {"entry": e.name, "docstatus": e.docstatus, "date": pdate, "shift": p["shift"], "name": p["run"],
               "brand": "", "size": "", "pages": "", "ruling": "", "qty": 0, "flag": 1 if p["flag"] else 0,
               "remarks": e.remarks, "owner": e.owner, "type": e.stock_entry_type, "school": p["school"]}
        if len(g) == 4:
            row["brand"] = {"Prince": "BP", "Swara": "NP", "Hi5": "HI5"}.get(g[0], g[0])
            row["size"] = g[1]
            row["pages"] = g[2]
            row["ruling"] = g[3]
        run_u = p["run"].upper()
        tab = ""
        if e.stock_entry_type == "Material Transfer":
            tab = "transfers"
            if its:
                row["qty"] = its[0].qty
                row["from"] = "MZ" if its[0].s_warehouse == MEZZ else "FLR"
                row["to"] = "MZ" if its[0].t_warehouse == MEZZ else "FLR"
            row["auto"] = 1 if run_u == "COVER TRANSFER" else 0
        elif run_u in ["COVER TOP-UP", "FOLD TOP-UP"] or "TOP-UP" in run_u:
            tab = "auto"
            row["qty"] = its[0].qty if its else 0
            row["item"] = its[0].item_code if its else ""
        elif p["station"] == "covers":
            tab = "printing"
            row["qty"] = its[0].qty if its else 0
            row["machine"] = p["machine"] or (run_u.title() if run_u in ["MILLER", "SOLNA"] else "")
            row["operator"] = p["operator"]
            row["sheets"] = p["sheets"]
            if not row["machine"] and "OPENING" in run_u:
                tab = "auto"
        elif p["station"] == "folds":
            tab = "folding"
            row["qty"] = its[0].qty if its else 0
        elif p["station"] == "inserts":
            tab = "inserts"
            for i in its:
                if i.item_code.startswith("INS-"):
                    row["qty"] = i.qty
        elif p["station"] == "packing":
            tab = "packing"
            row["cartons"] = p["cartons"]
            row["loose"] = p["loose"]
            for i in its:
                if i.t_warehouse == FG:
                    row["books"] = i.qty
        if not tab:
            tab = "auto"
        row["tab"] = tab
        rows.append(row)
    return {"from": str(d_from), "to": str(d_to), "rows": rows}


# ------------------------------------------------------------------ plan
def plan_rows(rows):
    today = frappe.utils.getdate(frappe.utils.nowdate())
    oldest = frappe.utils.add_days(today, -BACK_DAYS)
    S = {}
    M = {}
    docs = []
    results = []
    counters = {}
    make = {}  # school items to create on post: new code -> [item to copy, name]
    now_t = str(frappe.utils.nowtime())[:8]

    AT = {"t": None}  # posting date-time of the row being planned; the first row to touch an item sets its starting stock

    def stock(store, item, wh):
        if item not in store:
            store[item] = qty_from(item, wh, AT["t"])
        return store[item]

    def ptime(date, shift, slot):
        hh = "17" if shift == "Day Shift" else "23"
        key = date + "|" + shift + "|" + slot
        n = (counters.get(key) or 0) + 1
        counters[key] = n
        mm = int(SLOT[slot]) + int((n - 1) / 59)
        ss = ((n - 1) % 59) + 1
        t = hh + ":" + str(mm).zfill(2) + ":" + str(ss).zfill(2)
        if date == str(today) and t > now_t:
            t = now_t  # ERPNext refuses stock posted in the future; same-second entries keep creation order
        return t

    stamp = "entered on Production Logs by " + user + " at " + frappe.utils.format_datetime(frappe.utils.now_datetime(), "dd-MM-yyyy HH:mm")

    def remarks(run, r, station, group, extra):
        bits = ["Capture v3", "run " + run, stamp, "Production " + dmy(r["date"]) + " " + r["shift"], "Station " + station, "Group " + group]
        for x in extra:
            if x:
                bits.append(x)
        if r.get("note"):
            bits.append("Note " + str(r.get("note"))[:200])
        return " · ".join(bits)

    order = {"printing": 1, "folding": 2, "transfers": 3, "inserts": 4, "packing": 5}
    srt = sorted(rows, key=lambda r: (str(r.get("date") or ""), 0 if norm_shift(r.get("shift")) == "Day Shift" else 1, order.get(r.get("tab"), 9)))

    for r in srt:
        res = {"row_id": r.get("row_id"), "tab": r.get("tab"), "ok": True, "errors": [], "warnings": [], "docs": []}
        results.append(res)
        tab = r.get("tab")
        if tab not in order:
            res["errors"].append("Unknown tab.")
        date = str(r.get("date") or "")[:10]
        try:
            d = frappe.utils.getdate(date)
        except Exception:
            d = None
        if not d:
            res["errors"].append("Date missing.")
        elif d > today:
            res["errors"].append("Date is in the future.")
        elif d < oldest:
            res["errors"].append("Date is more than " + str(BACK_DAYS) + " days back.")
        shift = norm_shift(r.get("shift"))
        if not shift:
            res["errors"].append("Shift must be Day or Night.")
        bc = norm_brand(r.get("brand"))
        if not bc:
            res["errors"].append("Material must be NP (Swara), BP (Prince) or HI5.")
        size = str(r.get("size") or "").strip().upper()
        if size not in ["A4", "A5"]:
            res["errors"].append("Size must be A4 or A5.")
        pages = clean_int(r.get("pages"))
        if not pages:
            res["errors"].append("Pages missing.")
        ruling = str(r.get("ruling") or "").strip().upper().replace("/", "").replace(" ", "")  # S/L -> SL (08/12/2026: S/L read lines failed as "no item")
        ruling = {"SINGLELINE": "SL", "PLAIN": "PLN", "SP": "SQ", "SQUARE": "SQ", "SINGLE LINE": "SL"}.get(ruling, ruling)
        if not ruling:
            res["errors"].append("Ruling missing.")
        qty = clean_int(r.get("qty"))
        if tab != "packing" and not qty:
            res["errors"].append("Quantity must be a whole number above 0.")
        name = str(r.get("name") or "").strip()
        if tab in ["folding", "inserts", "printing", "packing"] and not name:
            # Tanuj 08/12/2026: a sheet with no folder, packer or operator name still posts; the name only labels the entry.
            name = "Not written"
            r["name"] = name
            res["warnings"].append("No name on the sheet: posts as \"Not written\".")
        if res["errors"]:
            res["ok"] = False
            continue
        r["date"] = date
        r["shift"] = shift
        AT["t"] = date + " " + ("17" if shift == "Day Shift" else "23") + ":" + SLOT.get(tab, "00") + ":00"
        if date == str(today) and AT["t"][11:] > now_t:
            AT["t"] = date + " " + now_t
        brand = BRANDS[bc]
        tail = item_tail(bc, size, pages, ruling)
        group = brand + "|" + size + "|" + str(pages) + "|" + ruling
        cov = "COV-" + tail
        fld = "FLD-" + tail
        ins = "INS-" + tail
        flag = str(r.get("flag") or "").strip()
        flagbit = ("FLAG: " + flag) if flag else ""
        # School books (02/12/2026): generic items per size, pages and ruling. The insert takes the fold written (NP or BP) and no cover.
        school = str(r.get("school") or "").strip().lower() in ["1", "y", "yes", "true", "school"]
        schbit = "School" if school else ""
        sch_ins = "INS-SCH-" + size + "-" + str(int(pages)).zfill(3) + "PG-" + ruling
        sch_book = "SCHEB-" + size + "-" + str(pages) + "PGS-CB-" + ruling
        if school and tab not in ["inserts", "packing"]:
            res["errors"].append("School applies to inserts and packing only.")
            res["ok"] = False
            continue

        def school_item(code, like, label):
            if not item_ok(code) and code not in make:
                make[code] = [like, label]
                res["warnings"].append("New item " + code + " (" + label + ") is created when this posts.")

        def need(code):
            if not item_ok(code):
                res["errors"].append("No item " + code + " in ERPNext.")
                return False
            return True

        if tab == "printing":
            if not need(cov):
                res["ok"] = False
                continue
            machine = str(r.get("machine") or "").strip()
            mrow = None
            for m in frappe.get_all("VCL Production Machine", filters={"active": 1}, fields=["name", "asset", "eb_stations"], limit_page_length=0):
                if m.name.lower() == machine.lower() and "covers" in str(m.eb_stations or "").lower():
                    mrow = m
            if not mrow:
                res["errors"].append("Pick the machine (Solna or Miller).")
                res["ok"] = False
                continue
            std = 2 if size == "A4" else 3
            # Miller prints A4 covers 4-up (two 2-up cover sheets per sheet); everything else prints at the standard up
            pups = clean_int(r.get("printed_ups")) or (4 if mrow.name.lower() == "miller" and size == "A4" else std)
            covers = int(qty * pups / std)
            if qty * pups % std:
                res["warnings"].append("Sheets x " + str(pups) + "-up / " + str(std) + "-up is not a whole number; rounded down to " + fmt(covers) + ".")
            extra = ["Machine " + mrow.name + ((" (asset " + mrow.asset + ")") if mrow.asset else ""), "Operator " + name,
                     "sheets " + str(qty), "Printing: " + mrow.name.upper() + " (" + name.upper() + ") " + fmt(qty) + " sheets"
                     + ((" x" + str(pups) + "/" + str(std) + " = " + fmt(covers) + " covers (" + str(pups) + "-up printed, " + str(std) + "-up standard)") if pups != std else " = " + fmt(covers) + " covers"),
                     flagbit]
            S[cov] = stock(S, cov, STORES) + covers
            res["docs"].append({"type": "Material Receipt", "date": date, "time": ptime(date, shift, "printing"), "kind": "printing",
                                "remarks": remarks(mrow.name.upper(), r, "covers", group, extra),
                                "items": [{"item_code": cov, "qty": covers, "t_warehouse": STORES}], "machine": mrow.name})

        elif tab == "folding":
            if not need(fld):
                res["ok"] = False
                continue
            S[fld] = stock(S, fld, STORES) + qty
            res["docs"].append({"type": "Material Receipt", "date": date, "time": ptime(date, shift, "folding"), "kind": "folding",
                                "remarks": remarks(name, r, "folds", group, [flagbit]),
                                "items": [{"item_code": fld, "qty": qty, "t_warehouse": STORES}]})

        elif tab == "transfers":
            if not need(cov):
                res["ok"] = False
                continue
            src = MEZZ if str(r.get("from") or "").upper().startswith("M") else STORES
            dst = STORES if src == MEZZ else MEZZ
            have = stock(S if src == STORES else M, cov, src)
            if qty > have:
                res["errors"].append("Only " + fmt(have) + " " + cov + " in " + ("the Mezzanine" if src == MEZZ else "Stores (floor)") + ".")
                res["ok"] = False
                continue
            if src == MEZZ:
                M[cov] = have - qty
                S[cov] = stock(S, cov, STORES) + qty
            else:
                S[cov] = have - qty
                M[cov] = stock(M, cov, MEZZ) + qty
            res["docs"].append({"type": "Material Transfer", "date": date, "time": ptime(date, shift, "transfers"), "kind": "transfers",
                                "remarks": remarks(name or "COVER MOVE", r, "covers", group, ["Moved " + fmt(qty) + " covers " + ("Mezzanine to floor" if src == MEZZ else "floor to Mezzanine"), flagbit]),
                                "items": [{"item_code": cov, "qty": qty, "s_warehouse": src, "t_warehouse": dst}]})

        elif tab == "inserts":
            ok = need(fld) and need(ins) and (school or need(cov))
            if ok and school:
                school_item(sch_ins, ins, "School " + size + " " + str(pages) + "pg " + ruling + " inserted set")
            out_ins = sch_ins if school else ins
            if not ok:
                res["ok"] = False
                continue
            who = name + "'s " + dmy(date) + " " + ("day" if shift == "Day Shift" else "night") + " inserts (" + fmt(qty) + ")"
            short = 0 if school else qty - stock(S, cov, STORES)
            if short > 0:
                mv = min(short, max(0, stock(M, cov, MEZZ)))
                if mv > 0:
                    M[cov] = M[cov] - mv
                    S[cov] = S[cov] + mv
                    short = short - mv
                    res["warnings"].append("Moves " + fmt(mv) + " covers from the Mezzanine to the floor first.")
                    res["docs"].append({"type": "Material Transfer", "date": date, "time": ptime(date, shift, "auto_transfer"), "kind": "auto_transfer",
                                        "remarks": remarks("COVER TRANSFER", r, "covers", group, ["Covers moved from the Mezzanine to the floor for " + who + "."]),
                                        "items": [{"item_code": cov, "qty": mv, "s_warehouse": MEZZ, "t_warehouse": STORES}]})
                if short > 0:
                    S[cov] = S[cov] + short
                    res["warnings"].append("COVER TOP-UP " + fmt(short) + ": not enough " + cov + " on the floor or the Mezzanine.")
                    res["docs"].append({"type": "Material Receipt", "date": date, "time": ptime(date, shift, "auto_cover"), "kind": "auto_cover",
                                        "remarks": remarks("COVER TOP-UP", r, "covers", group, ["FLAG: COVER TOP-UP - " + fmt(short) + " " + cov + " short for " + who + " with none left on the Mezzanine; cover printing not posted yet. Review."]),
                                        "items": [{"item_code": cov, "qty": short, "t_warehouse": STORES}]})
            fshort = qty - stock(S, fld, STORES)
            if fshort > 0:
                S[fld] = S[fld] + fshort
                res["warnings"].append("FOLD TOP-UP " + fmt(fshort) + ": not enough " + fld + " folds posted.")
                res["docs"].append({"type": "Material Receipt", "date": date, "time": ptime(date, shift, "auto_fold"), "kind": "auto_fold",
                                    "remarks": remarks("FOLD TOP-UP", r, "folds", group, ["FLAG: FOLD TOP-UP - " + fmt(fshort) + " " + fld + " missing for " + who + ". Added so the insert posts as written."]),
                                    "items": [{"item_code": fld, "qty": fshort, "t_warehouse": STORES}]})
            if not school:
                S[cov] = S[cov] - qty
            S[fld] = S[fld] - qty
            S[out_ins] = stock(S, out_ins, STORES) + qty
            res["docs"].append({"type": "Repack", "date": date, "time": ptime(date, shift, "inserts"), "kind": "inserts",
                                "remarks": remarks(name, r, "inserts", group, [schbit, flagbit]),
                                "items": ([] if school else [{"item_code": cov, "qty": qty, "s_warehouse": STORES}]) + [{"item_code": fld, "qty": qty, "s_warehouse": STORES},
                                          {"item_code": out_ins, "qty": qty, "t_warehouse": STORES, "is_finished_item": 1}]})

        elif tab == "packing":
            prefix = BOOK_PREFIX[brand]
            book = prefix[0] + "-" + size + "-" + str(pages) + "PGS-CB-" + prefix[1] + "-" + ruling
            if not (need(ins) and need(book)):
                res["ok"] = False
                continue
            like_book = book  # the brand book: books per carton and the item set-up are copied from it
            pack_ins = ins
            if school:
                school_item(sch_book, book, "School " + size + " " + str(pages) + "pg " + ruling + " exercise book")
                book = sch_book
                pack_ins = sch_ins
            cartons = clean_int(r.get("qty")) or 0
            loose = clean_int(r.get("loose")) or 0
            cpc = frappe.db.get_value("UOM Conversion Detail", {"parenttype": "Item", "parent": book if item_ok(book) else like_book, "uom": "Carton"}, "conversion_factor")
            cpc = int(cpc or 0)
            if cpc <= 0:
                res["errors"].append(book + " has no Carton unit (books per carton), so it can't be packed yet.")
                res["ok"] = False
                continue
            books = cartons * cpc + loose
            if books <= 0:
                res["errors"].append("Enter the cartons (and any loose books).")
                res["ok"] = False
                continue
            ins_name = frappe.db.get_value("Item", ins, "item_name") or ""
            ups = 2 if size == "A4" else 3
            tl = ins_name.strip().lower()
            if tl.endswith("up"):
                w = tl[:-2].strip().split(" ")
                if w and w[-1].isdigit():
                    ups = int(w[-1])
            sets = int((books + ups - 1) / ups)
            have = stock(S, pack_ins, STORES)
            if sets > have:
                # Tanuj 07/12/2026: short stock is common; post as written, top up the shortfall and flag it as an override.
                # The flag lands in the 10:00 capture email (any submitted entry whose remarks carry "FLAG: ... TOP-UP").
                ishort = sets - max(0, have)
                who = name + "'s " + dmy(date) + " " + ("day" if shift == "Day Shift" else "night") + " packing (" + fmt(cartons) + " ctns)"
                res["warnings"].append("INSERTS TOP-UP " + fmt(ishort) + ": only " + fmt(have) + " " + pack_ins + " insert sets in stock; " + fmt(sets) + " needed for " + fmt(books) + " books.")
                res["docs"].append({"type": "Material Receipt", "date": date, "time": ptime(date, shift, "auto_ins"), "kind": "auto_ins",
                                    "remarks": remarks("INSERTS TOP-UP", r, "inserts", group, ["FLAG: INSERTS TOP-UP - " + fmt(ishort) + " " + pack_ins + " short for " + who + "; inserts not posted yet. Added so the packing posts as written. Review."]),
                                    "items": [{"item_code": pack_ins, "qty": ishort, "t_warehouse": STORES}]})
                have = have + ishort
            carton = CARTONS.get(size + "|" + brand)
            lines = [{"item_code": pack_ins, "qty": sets, "s_warehouse": STORES}]
            if school:
                if cartons:
                    res["warnings"].append("School books: empty cartons are not taken out of stock on this entry.")
            elif carton and cartons and frappe.db.get_value("Item", carton, "disabled") == 0:
                chave = stock(S, carton, CARTON_WH)
                if cartons > chave:
                    res["warnings"].append("Only " + fmt(chave) + " empty cartons " + carton + " in stock: cartons are NOT taken out on this entry.")
                else:
                    S[carton] = chave - cartons
                    lines.append({"item_code": carton, "qty": cartons, "s_warehouse": CARTON_WH})
            elif cartons:
                res["warnings"].append("Carton item for " + size + " " + brand + " is disabled or missing: empty cartons not taken out.")
            S[pack_ins] = have - sets
            lines.append({"item_code": book, "qty": books, "t_warehouse": FG, "is_finished_item": 1})
            bom = frappe.db.get_value("BOM", {"item": book, "is_active": 1, "is_default": 1, "docstatus": 1}, "name")
            res["docs"].append({"type": "Manufacture", "date": date, "time": ptime(date, shift, "packing"), "kind": "packing", "books": books, "bom": bom,
                                "remarks": remarks(name, r, "packing", group, ["cartons " + str(cartons), "loose " + str(loose), "books " + fmt(books) + " (" + fmt(cartons) + " x " + str(cpc) + " + " + fmt(loose) + ")", schbit, flagbit]),
                                "items": lines})

        # duplicate check against what is already posted (same person, date, shift, station, group, qty)
        # 07/12/2026: the name is no longer part of the match. The same sheet keyed on the iPad and read from a photo often spells the
        # name differently ("Jacinta" / "Jacinta Kambua"), and those slipped through and were rejected by hand. A same-name match
        # still wins; a different-name match says whose entry it is. 'post again' (allow_dup) still posts a real second lot.
        if res["docs"] and not r.get("allow_dup"):
            main = res["docs"][-1]
            st = STATION[tab]
            run = main["remarks"].split(" · ")[1][4:]
            same = frappe.get_all("Stock Entry", filters=[["remarks", "like", "Capture v3 · run %"], ["remarks", "like", "%Production " + dmy(date) + " " + shift + "%"],
                                  ["remarks", "like", "%Station " + st + " ·%"], ["remarks", "like", "%Group " + group + "%"], ["docstatus", "=", 1]],
                                  fields=["name", "remarks"], limit_page_length=50)
            if same:
                mi = main["items"][-1]
                hit = None
                for s in same:
                    srun = parse_remarks(s.remarks)["run"]
                    if srun.upper() in SYSTEM_RUNS or "TOP-UP" in srun.upper():
                        continue
                    q = frappe.db.get_value("Stock Entry Detail", {"parent": s.name, "item_code": mi["item_code"]}, "qty")
                    if q and int(q) == int(mi["qty"]):
                        if srun.strip().lower() == run.strip().lower():
                            hit = [s.name, ""]
                            break
                        if not hit:
                            hit = [s.name, srun]
                if hit:
                    if hit[1]:
                        res["errors"].append("Probably already posted as " + hit[0] + " under the name '" + hit[1] + "' (same date, shift, item and quantity). Tick 'post again' if it is really a second lot.")
                    else:
                        res["errors"].append("Already posted as " + hit[0] + " (same name, date, shift, item and quantity). Tick 'post again' if it is really a second lot.")
                    res["dup"] = hit[0]
        if res["errors"]:
            res["ok"] = False
            res["docs"] = []
            continue
        for x in res["docs"]:
            docs.append(x)
    docs = sorted(docs, key=lambda x: (x["date"], x["time"]))
    return {"results": results, "docs": docs, "make": make}


def write_docs(plan):
    made = []
    mk = plan.get("make") or {}
    for code in mk:
        if frappe.db.exists("Item", code):
            continue
        it = frappe.copy_doc(frappe.get_doc("Item", mk[code][0]))
        it.item_code = code
        it.item_name = mk[code][1]
        it.description = mk[code][1] + ". Generic school item: school covers are not held in stock."
        it.brand = None
        it.variant_of = None
        it.has_variants = 0
        it.attributes = []
        it.opening_stock = 0
        it.barcodes = []
        it.reorder_levels = []
        it.customer_items = []
        it.supplier_items = []
        it.insert(ignore_permissions=True)
    for x in plan["docs"]:
        se = frappe.new_doc("Stock Entry")
        se.company = COMPANY
        se.stock_entry_type = x["type"]
        se.purpose = x["type"]
        se.set_posting_time = 1
        se.posting_date = x["date"]
        se.posting_time = x["time"]
        se.remarks = x["remarks"]
        if x["type"] == "Manufacture":
            se.fg_completed_qty = x["books"]
            if x.get("bom"):
                se.bom_no = x["bom"]
        for it in x["items"]:
            uom = frappe.db.get_value("Item", it["item_code"], "stock_uom") or "Pieces"
            line = {"item_code": it["item_code"], "qty": it["qty"], "uom": uom, "stock_uom": uom, "conversion_factor": 1, "allow_zero_valuation_rate": 1, "basic_rate": 0}
            if it.get("s_warehouse"):
                line["s_warehouse"] = it["s_warehouse"]
            if it.get("t_warehouse"):
                line["t_warehouse"] = it["t_warehouse"]
            if it.get("is_finished_item"):
                line["is_finished_item"] = 1
            se.append("items", line)
        se.insert()
        se.submit()
        x["name"] = se.name
        made.append(se.name)
    for r in plan["results"]:
        r["entries"] = []
    return made


def get_rows():
    raw = args.get("rows") or "[]"
    rows = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(rows, list) or len(rows) > 400:
        frappe.throw("Send between 1 and 400 rows.")
    return rows



def do_clear_flag():
    # Mark a flagged entry as checked (01/12/2026). Rewrites the FLAG text in Remarks so the
    # page stops flagging it, keeps the original reason, and adds a timeline comment.
    # No stock moves. Stock Manager / System Manager only.
    if user != "Administrator":
        ok = frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User", "role": ["in", ["Stock Manager", "System Manager"]]}, fields=["role"], limit_page_length=1)
        if not ok:
            frappe.throw("Marking a flag as checked needs the Stock Manager or System Manager role.")
    name = (args.get("entry") or "").strip()
    note = " ".join((args.get("note") or "").split())
    if not name:
        frappe.throw("Which entry? No entry was sent.")
    if len(note) < 3:
        frappe.throw("Write a short note saying what you checked.")
    note = note[:300]
    se = frappe.db.get_value("Stock Entry", name, ["remarks", "docstatus"], as_dict=True)
    if not se:
        frappe.throw("Stock Entry " + name + " was not found.")
    rem = se.remarks or ""
    if "FLAG" not in rem:
        frappe.throw(name + " is not flagged. It may already have been checked.")
    who = frappe.db.get_value("User", user, "full_name") or user
    today = dmy(frappe.utils.nowdate())
    stamp = "CHECKED by " + who + " " + today + " (" + note + "); was flagged:"
    new = rem.replace("FLAG:", stamp, 1) if "FLAG:" in rem else rem.replace("FLAG", stamp, 1)
    new = new.replace("FLAG", "flag")
    frappe.db.set_value("Stock Entry", name, "remarks", new, update_modified=False)
    frappe.get_doc("Stock Entry", name).add_comment("Comment", "Flag checked on Production Logs by " + who + " " + today + ": " + note)
    return {"entry": name, "remarks": new}


# ------------------------------------------------------------------ ruling (02/12/2026)
# Review of VCL EB Ruling Run rows (one row per reel). Nothing here moves stock.
RUL_DT = "VCL EB Ruling Run"
RUL_FIELDS = ["name", "production_date", "shift", "machine", "operator", "start_time", "end_time", "material", "gsm", "output",
              "ruling", "reel_width_mm", "cut_size_mm", "start_dia_mm", "start_weight_kg", "end_dia_mm", "end_weight_kg",
              "reel_finished", "sheets_per_ream", "full_reams", "balance_sheets", "sheets_counted", "sheets_theoretical",
              "paper_used_kg", "comments", "entry_ref", "review_status", "approved_by", "approved_on", "owner", "creation"]


def tmin(v):
    # "16:30:00" / timedelta -> minutes after midnight, or None
    if v is None or v == "":
        return None
    t = str(v).strip()
    if "day" in t:
        t = t.split(",")[-1].strip()
    bits = t.split(":")
    if len(bits) < 2:
        return None
    try:
        return int(bits[0]) * 60 + int(bits[1])
    except Exception:
        return None


def rul_span(r):
    # minutes on the shift's own clock: night sheets run 16:30 -> 08:00, so morning times count as after midnight
    s = tmin(r.get("start_time"))
    e = tmin(r.get("end_time"))
    if s is None or e is None:
        return None
    night = (r.get("shift") or "").startswith("Night")
    if night and s < 720:
        s = s + 1440
    if night and e < 720:
        e = e + 1440
    if e < s:
        e = e + 1440
    return [s, e]


def rul_pending(r):
    # rows from the photo reader carry "PENDING APPROVAL" even if review_status was left on its default
    return (r.get("review_status") or "") == "Pending" or (r.get("comments") or "").strip().upper().startswith("PENDING APPROVAL")


def rul_hm(m):
    m = int(m) % 1440
    return str(int(m / 60)).zfill(2) + ":" + str(m % 60).zfill(2)


def rul_rates(d_to):
    # sheets per hour per machine over the last 60 days, approved runs only (the baseline for flag 4)
    base = frappe.get_all(RUL_DT, filters=[["production_date", ">=", frappe.utils.add_days(d_to, -60)], ["production_date", "<=", d_to]],
                          fields=["name", "machine", "shift", "start_time", "end_time", "sheets_counted", "review_status", "comments"],
                          limit_page_length=0)
    out = {}
    for b in base:
        if rul_pending(b):
            continue
        sp = rul_span(b)
        if not sp or sp[1] <= sp[0] or not b.sheets_counted:
            continue
        rate = float(b.sheets_counted) * 60.0 / (sp[1] - sp[0])
        if not out.get(b.machine):
            out[b.machine] = []
        out[b.machine].append([b.name, rate])
    return out


def p95(vals):
    vals = sorted(vals)
    n = len(vals)
    k = int(0.95 * n + 0.999999) - 1
    if k < 0:
        k = 0
    return vals[k]


def do_ruling_log():
    d_from = args.get("from") or frappe.utils.add_days(frappe.utils.nowdate(), -6)
    d_to = args.get("to") or frappe.utils.nowdate()
    runs = frappe.get_all(RUL_DT, filters=[["production_date", ">=", d_from], ["production_date", "<=", d_to]],
                          fields=RUL_FIELDS, limit_page_length=0)
    rows = []
    for r in runs:
        row = {}
        for f in RUL_FIELDS:
            row[f] = r.get(f)
        row["date"] = str(r.production_date)
        row["start_time"] = rul_hm(tmin(r.start_time)) if tmin(r.start_time) is not None else ""
        row["end_time"] = rul_hm(tmin(r.end_time)) if tmin(r.end_time) is not None else ""
        row["approved_on"] = str(r.approved_on or "")[:16]
        row["creation"] = str(r.creation or "")[:16]
        row["span"] = rul_span(r)
        row["review_status"] = "Pending" if rul_pending(r) else "Approved"
        row["flags"] = []
        rows.append(row)
    rows.sort(key=lambda x: (x["date"], 0 if (x["shift"] or "").startswith("Day") else 1, x["machine"] or "", (x["span"] or [0])[0]))

    rates = rul_rates(d_to)
    limit = {}
    for m in rates:
        if len(rates[m]) >= 8:
            limit[m] = p95([x[1] for x in rates[m]])

    for r in rows:
        fl = r["flags"]
        spr = r["sheets_per_ream"] or 500
        sp = r["span"]
        # 1. balance must be under one ream
        if (r["balance_sheets"] or 0) >= spr:
            fl.append("Balance " + fmt(r["balance_sheets"] or 0) + " is not less than " + fmt(spr) + " per ream")
        # 5. missing basics
        if not r["start_time"] or not r["end_time"]:
            fl.append("Start or end time missing")
        if not (r["full_reams"] or 0) and not (r["balance_sheets"] or 0):
            fl.append("No reams and no balance")
        # 4. rate out of range
        if sp and r["sheets_counted"]:
            hrs = (sp[1] - sp[0]) / 60.0
            if hrs <= 0 and (r["full_reams"] or 0) > 0:
                fl.append("Zero run time but " + fmt(r["full_reams"]) + " reams")
            elif hrs > 0 and limit.get(r["machine"]):
                rate = r["sheets_counted"] / hrs
                if rate > limit[r["machine"]]:
                    fl.append("Rate " + fmt(rate) + " sheets/hour is above the usual top (" + fmt(limit[r["machine"]]) + ") for " + (r["machine"] or "") + " over 60 days")
        # 6. FLAG text written by the photo reader
        com = r["comments"] or ""
        if "FLAG" in com:
            fl.append("Reader: " + com[com.find("FLAG"):].strip())

    # 2 + 3. overlapping times: same machine, or same operator on two machines (same date + shift).
    # Collected per row and per other machine, so one flag line names every clashing run.
    ovl = []
    for i in range(len(rows)):
        ovl.append({})
    for i in range(len(rows)):
        a = rows[i]
        for j in range(i + 1, len(rows)):
            b = rows[j]
            if a["date"] != b["date"] or a["shift"] != b["shift"] or not a["span"] or not b["span"]:
                continue
            if not (a["span"][0] < b["span"][1] and b["span"][0] < a["span"][1]):
                continue
            same_op = a["operator"] and (a["operator"] or "").strip().lower() == (b["operator"] or "").strip().lower()
            if a["machine"] != b["machine"] and not same_op:
                continue
            for pair in [[i, b], [j, a]]:
                k = pair[1]["machine"] or ""
                if not ovl[pair[0]].get(k):
                    ovl[pair[0]][k] = []
                ovl[pair[0]][k].append(pair[1]["name"] + " " + pair[1]["start_time"] + "-" + pair[1]["end_time"])
    for i in range(len(rows)):
        r = rows[i]
        for k in sorted(ovl[i].keys()):
            if k == (r["machine"] or ""):
                r["flags"].append("Times overlap on " + k + ": " + ", ".join(ovl[i][k]))
            else:
                r["flags"].append((r["operator"] or "") + " is also on " + k + " at the same time: " + ", ".join(ovl[i][k]))

    photos = frappe.get_all("Daily Production Capture", filters=[["station", "like", "%Ruling%"], ["date", ">=", d_from], ["date", "<=", d_to]],
                            fields=["name", "date", "shift"], order_by="name asc", limit_page_length=0)
    return {"from": str(d_from), "to": str(d_to), "rows": rows,
            "photos": [{"name": p.name, "date": str(p.date), "shift": p.shift} for p in photos]}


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
    r = frappe.db.get_value("Reel Intake", rid, ["name", "item_code", "batch", "custom_on_hold", "status", "width_mm", "gsm", "material_description"], as_dict=True)
    st = {"reel": rid, "item": r.item_code, "batch": r.batch, "hold": 1 if r.custom_on_hold else 0, "status": r.status, "width_mm": r.width_mm, "gsm": r.gsm,
          "description": r.material_description, "warehouse": "", "left": 0, "stores_issued": 0, "ruling_used": 0, "uom": "Kg"}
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


def do_ruling_approve():
    if not has_role():
        frappe.throw("Approving ruling runs needs a Stock, Manufacturing or VCL Production role.")
    raw = args.get("names") or "[]"
    names = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(names, list) or not names or len(names) > 500:
        frappe.throw("Send between 1 and 500 ruling runs.")
    who = frappe.db.get_value("User", user, "full_name") or user
    now = frappe.utils.now()
    stamp = dmy(now) + " " + str(now)[11:16]
    done = []
    skipped = []
    notes = {}
    rows = []
    for n in names:
        d = frappe.db.get_value(RUL_DT, n, ["name", "review_status", "comments", "production_date", "shift", "machine", "operator", "start_time", "reel", "reel_width_mm",
                                            "gsm", "cut_size_mm", "start_weight_kg", "end_weight_kg", "reel_finished", "sheets_counted", "sheets_per_ream", "full_reams",
                                            "balance_sheets", "stock_entry"], as_dict=True)
        if not d or not rul_pending(d):
            skipped.append(n)
            continue
        rows.append([reel_when(d.production_date, d.shift, d.start_time), len(rows), d])
    # in time order, so a carried-over reel (BAL) finds the run before it
    for row in sorted(rows, key=lambda x: (x[0], x[1])):
        d = row[2]
        n = d.name
        com = (d.comments or "").strip()
        if com.upper().startswith("PENDING APPROVAL"):
            com = com[len("PENDING APPROVAL"):].lstrip(". ").strip()
        com = (com + " Approved by " + who + " " + stamp + ".").strip()
        upd = {"review_status": "Approved", "approved_by": user, "approved_on": now}
        if not d.stock_entry:
            reel = reel_s(d.reel) or reel_from_text(d.comments)
            sheets = frappe.utils.cint(d.sheets_counted) or (frappe.utils.cint(d.full_reams) * (frappe.utils.cint(d.sheets_per_ream) or 500) + frappe.utils.cint(d.balance_sheets))
            rt = reel_issue({"ref": n, "soft": 1, "date": d.production_date, "shift": d.shift, "start": d.start_time, "machine": reel_s(d.machine), "operator": d.operator,
                             "source": "Ruling run " + n + ".", "skip_run": n, "reel": reel, "bal": (not reel) and reel_is_bal(d.comments),
                             "width": d.reel_width_mm, "gsm": d.gsm, "cut": d.cut_size_mm, "sw": d.start_weight_kg, "ew": d.end_weight_kg,
                             "finished": 1 if d.reel_finished else 0, "sheets": sheets})
            if rt["reel"]:
                upd["reel"] = rt["reel"]
            if rt["stock_entry"]:
                upd["stock_entry"] = rt["stock_entry"]
            if rt["used"]:
                upd["paper_used_kg"] = rt["used"]
            if rt["note"]:
                com = (com + " " + rt["note"]).strip()
                notes[n] = rt["note"]
            west = reel_waste_est(reel_sheet_kg(d.reel_width_mm, d.cut_size_mm, d.gsm, sheets), d.start_weight_kg, d.end_weight_kg, 1 if d.reel_finished else 0, rt)
            upd["waste_kg"] = west["kg"]
            upd["waste_basis"] = west["basis"]
        upd["comments"] = com[:1000]
        frappe.db.set_value(RUL_DT, n, upd)
        done.append(n)
    if args.get("test") and str(args.get("test")) not in ["0", ""]:
        frappe.throw("TEST OK, nothing kept: " + str(len(done)) + " ruling run(s) would be approved, " + str(len(skipped)) + " skipped. "
                     + " | ".join([k + ": " + notes[k] for k in notes])[:900])
    return {"approved": done, "skipped": skipped, "notes": notes}


def do_ruling_take_paper():
    # Catch-up (02/12/2026): runs approved before approving took paper out of the reel. Approved runs in the dates with no stock entry yet.
    if not has_role():
        frappe.throw("Taking paper out for ruling runs needs a Stock, Manufacturing or VCL Production role.")
    d_from = args.get("from")
    d_to = args.get("to") or d_from
    if not d_from:
        frappe.throw("Give the dates (from, to).")
    reels = json.loads(args.get("reels") or "{}")  # optional: run name -> reel number, for runs whose comments do not carry it
    rows = []
    for d in frappe.get_all(RUL_DT, filters=[["production_date", ">=", d_from], ["production_date", "<=", d_to], ["review_status", "=", "Approved"]],
                            fields=["name", "comments", "production_date", "shift", "machine", "operator", "start_time", "reel", "reel_width_mm", "gsm", "cut_size_mm",
                                    "start_weight_kg", "end_weight_kg", "reel_finished", "sheets_counted", "sheets_per_ream", "full_reams", "balance_sheets", "stock_entry"],
                            limit_page_length=0):
        if not d.stock_entry:
            rows.append([reel_when(d.production_date, d.shift, d.start_time), len(rows), d])
    out = []
    for row in sorted(rows, key=lambda x: (x[0], x[1])):
        d = row[2]
        n = d.name
        reel = reel_s(d.reel) or reel_s(reels.get(n)) or reel_from_text(d.comments)
        sheets = frappe.utils.cint(d.sheets_counted) or (frappe.utils.cint(d.full_reams) * (frappe.utils.cint(d.sheets_per_ream) or 500) + frappe.utils.cint(d.balance_sheets))
        bal = (not reel) and (reel_is_bal(d.comments) or not frappe.utils.flt(d.start_weight_kg))
        rt = reel_issue({"ref": n, "soft": 1, "date": d.production_date, "shift": d.shift, "start": d.start_time, "machine": reel_s(d.machine), "operator": d.operator,
                         "source": "Ruling run " + n + " (catch-up).", "skip_run": n, "reel": reel, "bal": bal,
                         "width": d.reel_width_mm, "gsm": d.gsm, "cut": d.cut_size_mm, "sw": d.start_weight_kg, "ew": d.end_weight_kg,
                         "finished": 1 if d.reel_finished else 0, "sheets": sheets})
        upd = {}
        if rt["reel"]:
            upd["reel"] = rt["reel"]
        if rt["stock_entry"]:
            upd["stock_entry"] = rt["stock_entry"]
            upd["paper_used_kg"] = rt["used"]
            upd["comments"] = (reel_s(d.comments) + " " + rt["note"]).strip()[:1000]
        west = reel_waste_est(reel_sheet_kg(d.reel_width_mm, d.cut_size_mm, d.gsm, sheets), d.start_weight_kg, d.end_weight_kg, 1 if d.reel_finished else 0, rt)
        upd["waste_kg"] = west["kg"]
        upd["waste_basis"] = west["basis"]
        if upd:
            frappe.db.set_value(RUL_DT, n, upd)
        gl = []
        if rt["stock_entry"]:
            for g in frappe.get_all("GL Entry", filters={"voucher_no": rt["stock_entry"], "is_cancelled": 0}, fields=["account", "debit", "credit"], limit_page_length=0):
                gl.append({"account": g.account, "debit": frappe.utils.flt(g.debit), "credit": frappe.utils.flt(g.credit)})
        out.append({"run": n, "date": str(d.production_date), "shift": d.shift, "machine": d.machine, "start": str(d.start_time or ""), "sheets": sheets, "reel": rt["reel"],
                    "kg": rt["used"] if rt["stock_entry"] else 0, "value": rt["value"], "stock_entry": rt["stock_entry"], "note": rt["note"], "gl": gl})
    test = args.get("test") and str(args.get("test")) not in ["0", ""]
    if test:
        frappe.db.rollback()
    return {"runs": out, "kept": 0 if test else 1}


def do_ruling_waste_fill():
    # fill the waste estimate on approved runs saved before it existed (from, to). Changes only waste_kg / waste_basis.
    if not has_role():
        frappe.throw("Needs a Stock, Manufacturing or VCL Production role.")
    d_from = args.get("from")
    d_to = args.get("to") or d_from
    if not d_from:
        frappe.throw("Give the dates (from, to).")
    out = []
    for d in frappe.get_all(RUL_DT, filters=[["production_date", ">=", d_from], ["production_date", "<=", d_to], ["review_status", "=", "Approved"]],
                            fields=["name", "machine", "reel_width_mm", "gsm", "cut_size_mm", "start_weight_kg", "end_weight_kg", "reel_finished", "sheets_counted",
                                    "sheets_per_ream", "full_reams", "balance_sheets", "stock_entry", "paper_used_kg", "waste_basis"], limit_page_length=0):
        if reel_s(d.waste_basis):
            continue
        sheets = frappe.utils.cint(d.sheets_counted) or (frappe.utils.cint(d.full_reams) * (frappe.utils.cint(d.sheets_per_ream) or 500) + frappe.utils.cint(d.balance_sheets))
        sk = reel_sheet_kg(d.reel_width_mm, d.cut_size_mm, d.gsm, sheets)
        west = reel_waste_est(sk, d.start_weight_kg, d.end_weight_kg, 1 if d.reel_finished else 0, {"stock_entry": d.stock_entry, "used": d.paper_used_kg})
        if west["basis"]:
            frappe.db.set_value(RUL_DT, d.name, {"waste_kg": west["kg"], "waste_basis": west["basis"]})
        out.append({"run": d.name, "machine": d.machine, "sheet_kg": sk, "start": frappe.utils.flt(d.start_weight_kg), "used": frappe.utils.flt(d.paper_used_kg) if d.stock_entry else 0,
                    "waste_kg": west["kg"], "basis": west["basis"]})
    test = args.get("test") and str(args.get("test")) not in ["0", ""]
    if test:
        frappe.db.rollback()
    return {"runs": out, "kept": 0 if test else 1}


if action == "meta":
    frappe.response["message"] = do_meta()
elif action == "clear_flag":
    frappe.response["message"] = do_clear_flag()
elif action == "ruling_log":
    frappe.response["message"] = do_ruling_log()
elif action == "ruling_waste_fill":
    frappe.response["message"] = do_ruling_waste_fill()
elif action == "ruling_take_paper":
    frappe.response["message"] = do_ruling_take_paper()
elif action == "ruling_approve":
    frappe.response["message"] = do_ruling_approve()
elif action == "log":
    frappe.response["message"] = do_log()
elif action in ["plan", "post", "test_post"]:
    if not has_role():
        frappe.throw("Posting exercise-book production needs a Stock, Manufacturing or VCL Production role.")
    rows = get_rows()
    plan = plan_rows(rows)
    if action == "plan":
        frappe.response["message"] = plan
    else:
        bad = [r for r in plan["results"] if not r["ok"]]
        if bad and not args.get("post_good_only"):
            frappe.throw("Fix the rows marked in red first (" + str(len(bad)) + ").")
        if not plan["docs"]:
            frappe.throw("Nothing to post.")
        made = write_docs(plan)
        by_row = {}
        for r in plan["results"]:
            by_row[r["row_id"]] = r
        # map entry names back to rows (docs keep their order inside each row result)
        for r in plan["results"]:
            r["entries"] = [x.get("name") for x in r["docs"]]
        if action == "test_post":
            frappe.throw("TEST OK, nothing kept: " + str(len(made)) + " entries would post (" + made[0] + " .. " + made[-1] + ").")
        frappe.response["message"] = {"made": made, "results": plan["results"]}
else:
    frappe.throw("Unknown action.")
