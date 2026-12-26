#!/usr/bin/env python3
"""VCL capture reader: reads the photos of new Daily Production Captures and files what it read as
VCL Capture Reading rows (Pending) through /api/method/capture_reader. People approve them on
/production-v3/scanned. Nothing is posted to stock from here.

  reader.py                      read every capture waiting in the queue
  reader.py --capture PCAP-...   read one capture again (replaces its Pending lines)
  reader.py --dry-run            read and print, file nothing (the capture stays unread)
  reader.py --limit 3            stop after 3 captures

Models (05-12-2026): Haiku reads notebook stations (Folding, Finished Goods), Sonnet everything else; see model_for().
Before that the reader ran on Opus: reader.py.opus-2026-12-05 on the server.

Needs ERPNEXT_URL / ERPNEXT_API_KEY / ERPNEXT_API_SECRET and ANTHROPIC_API_KEY (taken from the
environment, else from /opt/vcl/config/.env). Source: C:\\Second_Brain\\scratch\\capture-reader\\reader.
"""
import argparse
import base64
import datetime as dt
import difflib
import html
import fcntl
import io
import json
import os
import re
import sys
import traceback
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import anthropic
import requests
from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.environ.get("VCL_ENV_FILE", "/opt/vcl/config/.env")
# Which model reads a photo depends on the kind of sheet (tested 04/05-12-2026 against Opus on the same photos):
# the notebook pages (folding, inserts, packing, finished goods) are read well by the cheap model; the printed grid
# sheets (ruling, ETR, offset, label, computer paper, carton) and job cards need the stronger one.
MODEL = os.environ.get("CAPTURE_READER_MODEL", "claude-sonnet-5-5")            # grid sheets, job cards, turning photos upright
CHEAP_MODEL = os.environ.get("CAPTURE_READER_CHEAP_MODEL", "claude-haiku-5-5")  # notebook pages
CHEAP_STATIONS = [s.strip().lower() for s in os.environ.get("CAPTURE_READER_CHEAP_STATIONS", "Folding,Finished Goods").split(",") if s.strip()]
EFFORT = {MODEL: os.environ.get("CAPTURE_READER_EFFORT", "high"), CHEAP_MODEL: os.environ.get("CAPTURE_READER_CHEAP_EFFORT", "high")}
SINCE = os.environ.get("CAPTURE_READER_SINCE", "2026-12-01")   # captures created before this are never read
LOOKBACK_DAYS = int(os.environ.get("CAPTURE_READER_LOOKBACK", "4"))  # notebook pages carry old days; older lines are skipped
JOB_CARD_DAYS = int(os.environ.get("CAPTURE_READER_JOB_CARD_DAYS", "31"))  # a job card stays on the floor for weeks, so its lines reach further back
MAX_SIDE = 2400
PARALLEL = int(os.environ.get("CAPTURE_READER_PARALLEL", "4"))  # photos of one capture read at the same time
# Who filed the readings, shown on each VCL Capture Reading. The server copy (capture_reader/jobs.py) sets "server".
READER_NAME = "reader.py"
# Dry runs keep what they read here too, so a caller (the server's dry run) can compare it with what was approved.
LAST_DRY = []


def model_for(cap):
    """The model that reads this capture's photos: the cheap one for notebook areas, unless it is a job card."""
    if is_job_card(cap):
        return MODEL
    if CHEAP_STATIONS != ["folding", "finished goods"]:  # set by the environment: that list wins over the area map
        station = str(cap.get("station") or "").lower()
        return CHEAP_MODEL if any(station.startswith(s) for s in CHEAP_STATIONS) else MODEL
    return CHEAP_MODEL if area_of(cap).get("model") == "cheap" else MODEL


def is_job_card(cap):
    return (cap.get("notes") or "").strip().lower().startswith("[job card]")

STR = {"type": "string"}
PLACE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["lines"], "properties": {"lines": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["id", "y_top", "y_bottom"], "properties": {"id": STR, "y_top": STR, "y_bottom": STR}}}}}
POSITION = ("y_top and y_bottom say where the line sits on the photo exactly as it was given to you: whole numbers from 0 (the top edge of the image) "
            "to 1000 (the bottom edge). Cover the full height of the handwriting of that line, every written row of it when the record takes more than one row, "
            "and both ends when the writing slopes across the photo. The strip between them is cut out of the photo and shown to the checker beside the fields, "
            "so it must contain the whole line and as little of its neighbours as possible.")
TURNS = {"A": 0, "B": 90, "C": 180, "D": 270}  # copy shown to the model -> how far it was turned clockwise
TURN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["upright"],
               "properties": {"upright": {"type": "string", "enum": list(TURNS)}}}

# which fields each kind of record keeps (the rest of the flat row is dropped)
KEEP = {
    "eb_folding": ["name", "brand", "size", "pages", "ruling", "qty"],
    "eb_inserts": ["name", "brand", "size", "pages", "ruling", "qty", "school"],
    "eb_printing": ["name", "machine", "brand", "size", "pages", "ruling", "qty"],
    "eb_transfers": ["name", "from_store", "brand", "size", "pages", "ruling", "qty"],
    "eb_packing": ["name", "brand", "size", "pages", "ruling", "qty", "loose", "school"],
    "ruling": ["machine", "operator", "start_time", "end_time", "material", "reel", "gsm", "reel_width_mm", "cut_size_mm", "output", "ruling",
               "start_dia_mm", "start_weight_kg", "end_dia_mm", "end_weight_kg", "sheets_per_ream", "full_reams", "balance_sheets", "reel_finished"],
    "floor": ["department", "machine", "customer", "job", "job_card", "planned_qty", "actual_qty", "uom", "status", "start_time", "end_time", "operator"],
    "other": [],
}


# Which kinds of line each station's sheets give (from the 05-12-2026 history of filed lines); the reader is told so.
# Every line comes back with every field of the schema, so notebook pages (read by the cheap model) get a schema with only
# the notebook fields. The other stations share one full schema: the schema is part of the cached prefix, so a schema
# per station would mean a separate cache to write per station (tested 05-12: more spent on cache writes than saved).
# One schema per kind of line (anyOf) is refused by the API as too large to compile.
NOTEBOOK = ["eb_folding", "eb_inserts", "eb_packing", "eb_transfers", "other"]
ALL = ["eb_folding", "eb_inserts", "eb_printing", "eb_transfers", "eb_packing", "ruling", "floor", "other"]

# WHAT EACH UPLOAD BECOMES. One entry per area of the VCL Capture app (the part of the station before " · "; the part
# after it is the machine). model: which model reads it. lines: the kinds of line its sheets may give (the reader is
# told so). Approving a line creates (capture_reader_api.py `approve`, Scanned Sheets page):
#   eb_*   -> Production Logs post: submitted Stock Entries (folding, inserts, printing, transfers, packing)
#   ruling -> VCL EB Ruling Run (+ the reel's paper issued, waste)
#   floor  -> a row of that day's VCL Daily Production (department, machine, customer, job card, quantity)
#   other  -> nothing yet: the line is marked read
# A job card photo ("What is it?" = Job card) is always read as floor lines against its printed job card number.
# Kept in step with the table in README.md ("What each upload becomes").
AREAS = {
    "Carton":                      {"model": "strong", "lines": ["floor", "other"], "department": "Carton"},
    "Computer Paper":              {"model": "strong", "lines": ["floor", "other"], "department": "Computer"},
    "ETR":                         {"model": "strong", "lines": ["floor", "other"], "department": "ETR"},
    "Label":                       {"model": "strong", "lines": ["floor", "other"], "department": "Labels"},
    "Mono Boxes":                  {"model": "strong", "lines": ["floor", "other"], "department": "Monobox"},
    "Offset":                      {"model": "strong", "lines": ["eb_printing", "floor", "other"], "department": "Offset"},
    "Miller":                      {"model": "strong", "lines": ["eb_printing", "floor", "other"], "department": "Offset"},  # old area name
    "Ruling":                      {"model": "strong", "lines": ["ruling", "other"]},
    "Folding / Inserts / Packing": {"model": "cheap", "lines": ["eb_folding", "eb_inserts", "eb_packing", "eb_transfers", "other"]},
    "Finished Goods":              {"model": "cheap", "lines": ["eb_packing", "eb_transfers", "other"]},
    # no ERPNext record for these sheets yet: read in full, approving marks them read (see README for what is proposed)
    "Stock for Covers":            {"model": "strong", "lines": ["eb_transfers", "other"]},
    "General Stationery":          {"model": "strong", "lines": ALL},
    "Stores - Inks":               {"model": "strong", "lines": ["other"]},
    "Purchase Trading Items":      {"model": "strong", "lines": ["other"]},
    "Other":                       {"model": "strong", "lines": ALL},
}


def area_of(cap):
    """The area map entry of a capture ({} for an area not in the map)."""
    area = str(cap.get("station") or "").split("·")[0].strip().lower()
    for k, v in AREAS.items():
        if k.lower() == area:
            return v
    return {}


def targets_for(cap):
    if is_job_card(cap):
        return ["floor", "other"]
    return list(area_of(cap).get("lines") or ALL)  # an area not in the map: every kind of line


def read_schema(targets):
    fields = ["target", "date", "shift"]
    for t in targets:
        fields += [k for k in KEEP[t] if k not in fields]
    fields += ["details", "text", "y_top", "y_bottom", "confidence", "doubts", "read_notes"]
    props = {k: STR for k in fields}
    props["target"] = {"type": "string", "enum": list(targets)}
    props["confidence"] = {"type": "string", "enum": ["High", "Medium", "Low"]}
    row = {"type": "object", "additionalProperties": False, "required": fields, "properties": props}
    return {"type": "object", "additionalProperties": False, "required": ["sheet", "page_owner", "notes", "rows"],
            "properties": {"sheet": STR, "page_owner": STR, "notes": STR, "rows": {"type": "array", "items": row}}}


READ_SCHEMA = read_schema(list(KEEP))

SYSTEM = """You read photographs of hand-written production sheets from the factory floor of Vimit Converters Ltd (Nairobi), a paper converter: exercise books (brands Prince and Swara), cartons, computer paper, ETR rolls, labels, mono boxes and offset printing. Each line you read becomes a record that a supervisor checks against the photo before it is posted, so your job is a faithful transcription into fields, never a guess that looks tidy.

How the sheets work
- Many sheets are pages of a running notebook: one page holds several days. Every line carries its own date (often a date heading above a block of lines, or a date column with ditto marks). Give each line the date and shift written for it. A ditto mark (") or a blank cell under a value repeats the value above.
- Only return lines dated inside the date window given with the photo. Older lines on the same page were captured on earlier days; leave them out.
- Dates are written day/month/year (1/12/26 is 1 December 2026). Return dates as YYYY-MM-DD.
- Times are written on a 12-hour clock without am/pm. Return 24-hour HH:MM. Day shift runs about 08:00 to 17:00. Night shift starts in the late afternoon and ends about 08:00 the next morning, so on a night sheet 4.30 is 16:30 at the start of the shift and 04:30 later on; follow the order of the lines. On a night line, a time from 1 to 7 that comes after a late-evening time (a run from 11.30 to 3.15, or the lines after midnight) is in the morning: 03:15, not 15:15. A run's end time is after its start time unless it crossed midnight.
- Read every note written on the sheet (margins, header, footer, beside a column) before reading the lines. A note can change what a column holds: "Reel No moved to End Weight column" means the numbers in the End Weight column are reel numbers, so they go in reel and end_weight_kg stays empty. Say in read_notes when a note changed how you read a column.
- Return numbers as plain digits with no thousands separator and no unit (the unit goes in uom when there is one).

Kinds of record (the "target" of each line)
- eb_folding: a person's count of folded exercise-book sheets ("A4 200 pg SL NP = 1070 folds"). name = the person whose page it is, qty = folds. The name is often written once at the top of the page; every line on that page still takes it. Also return that person's name as page_owner (empty when the page is not one person's).
- eb_inserts: a person's count of books made by inserting folds into covers. qty = the number written (sets or pieces as written).
- eb_packing: exercise books packed into cartons. qty = cartons, loose = loose books if written, name = packer(s) as written. A packing line often gives the books per carton and then the cartons ("102 x 52 ctns" or "102 52 ctns" = 52 cartons of 102 books): qty is the number marked ctns (52), never the books per carton (102), and the books per carton is not loose; leave it out of the fields (it stays in text). loose is only books written as loose or extra, outside full cartons.
- School books (eb_inserts and eb_packing only): school = "1" when the line is written under a SCHOOL heading or marked school, schools or a school name; these are books with a school's own cover. A SCHOOL heading covers every line below it until the next heading, total or name. brand is still the paper written on the line (NP or BP). Say "school line" in read_notes. Otherwise leave school empty.
- eb_printing: exercise-book covers printed on an offset machine for Vimit's own brands (customer VIMIT, job like "120 pgs A4 S/L Prince"). qty = sheets run, name = operator, machine = Solna or Miller when the sheet or the capture names it, else leave machine empty and say so in doubts.
- eb_transfers: covers moved between the Mezzanine store and the floor. from_store = "M" when they leave the Mezzanine, "F" when they leave the floor.
- ruling: one reel run on a ruling machine (the printed "Daily Production Log (Ruling Department)" form). machine = R-01 to R-04. Fill operator, start_time, end_time, material (NP or BP), reel (the reel number written for the run, digits only, e.g. "936"; it may be in a Reel No column or in the comments; leave empty when none is written), output (as written, e.g. "A4 SL"), ruling (SL, SQ...), gsm, reel_width_mm, cut_size_mm, start_dia_mm, start_weight_kg, end_dia_mm, end_weight_kg, sheets_per_ream, full_reams, balance_sheets. A start weight written as BAL, BL or B/L means the reel carried over: leave start_weight_kg empty and put "start weight written as BAL" in details. reel_finished = "1" only when the sheet says the reel ran out or the end weight is written as 0.
- floor: any other production job on a machine (carton corrugation, printing, slotting, die cutting, computer paper, ETR, labels, mono boxes, offset jobs for customers). Fill department and machine from the lists given with these instructions when the sheet or capture makes them clear, customer, job (the job description), job_card (the job-card number written on the line; when none is written, the number from the job cards list or the jobs-run-before list given with these instructions, but only when the customer and the job or size on the line clearly match exactly one entry, preferring an Open or Planned card; when several could match or none does, leave it empty and say so in doubts; when you fill it from the list, say "job card matched from the list" in read_notes; whenever job_card is a number from the list, write customer exactly as that job card has it), planned_qty (quantity ordered or planned), actual_qty (quantity done), uom (one of pcs, cartons, reels, reams, sheets, kg, metres), status ("Completed" when the remark says finished or complete, "Running" when it says to continue, else empty), start_time, end_time, operator. Put everything else written on the line (reel size, reel weight, glue used, waste, ply, inks, remarks) into details as "label: value" pairs.
- floor, printed form "COMPUTER PAPER LOG" (form CP-M1, CP-M3, CP-M4, CP-ROL or CP-COL beside the title): one sheet per machine per shift. machine = the machine printed in the black box at the top right, whatever machine the capture says (say so in doubts when the two differ). Date, shift and the hand-written operator in the header belong to every row. Only a ticked box counts. Rows are numbered 1 to 10: read each row straight across from its number and never move a value to the row above or below. Numbers are written one digit per printed box; leave empty boxes out. The JOB box holds a letter (A, B...): all rows with the same letter are ONE job, and each row is one reel of paper on the machine. Return ONE floor line per job letter, not one per row; its y_top and y_bottom cover all rows of that letter. The first row of a letter holds job card No. (the last digits of the job card number; 0000 means stock for store, so leave job_card empty and write customer STORE), customer, size, and JOB FINISHED. Yes ticked gives status "Completed", No ticked gives "Running", neither or both leaves status empty with a doubt. job = the size and the number of parts, e.g. "9.5 x 11, 3 part" (parts = the different papers among the job's rows; on the Collator the letters in COLOURS). start_time = the earliest start and end_time = the latest end of the job's rows; an afternoon end written on a 12-hour clock on a Day sheet (08:00 to 03:00) is 15:00. actual_qty and uom by form: CP-M1 = SHEETS PER LOT x LOTS of one paper, uom sheets. Every paper of an M1 job goes through the machine for the same sets, so never add the papers together; when the papers' totals differ, use the smallest and give each paper's total in doubts. CP-M4 and CP-COL = CARTONS, uom cartons, with "sets per carton: N" in details. CP-ROL = CARTONS, uom cartons, with "sheets per carton: N" in details. CP-M3 = the sum of the ticked REEL MADE parts (1, 3/4, 1/2, 1/4) over the job's rows, uom reels, with "reels made: " and each REEL No. MADE with its part in details. In details also put, for each row that has a REEL ID, "reel in: ID, paper and colour, gsm, kg in, kg left", for example "reel in: VCL-RL-2026-01535, CFB green, 50 gsm, 80 kg in, 66 kg left". REEL ID is the reel of paper going in, two boxes for the year, a printed dash and five boxes for the number: 26-01535 is reel VCL-RL-2026-01535. Always write the full ID in details (VCL-RL-20, the year, a dash, then the number padded to 5 digits); when the year boxes are empty, write only the number and say "reel year not written" in read_notes. REEL ID is never the REEL No. MADE. KG LEFT above KG IN on a row is a misread: give both in doubts. Paper codes: CB, CFB, CF, BND bond, MAN manila. Colours: W white, Y yellow, P pink, G green, B blue. The grey columns of CP-COL are meant to be empty. Put anything in the Notes / breakdowns box that names a row into that job's details. A row with nothing written gives no line.
- Job cards: when the sender's note starts with [Job card], the photo is the printed job card of one job (numbers like JC-CORR-2026-0111, as in the job cards list given with these instructions) with the floor's hand-written production on it. Every row is a floor row and its job_card is the card's printed number. Find that number in the job cards list: when it is there, write customer and job exactly as the list has them and take department from it; when it is not there, return the number, customer and job as printed and say "job card number not in the list" in doubts. Return one row for each hand-written production entry on the card: a stage, machine or day with a quantity done. machine = the stage or machine of that entry, matched to the floor machines list when it clearly matches; planned_qty = the quantity ordered on the card; actual_qty and uom = the quantity written for that entry; date, shift, start_time, end_time and operator as written for that entry (an entry with no date takes the date chosen by the sender; say "no date on the entry" in read_notes). status = "Completed" only on the last entry of a card that is signed off or marked complete. The printed order details (size, board, ply, colours, delivery date, instructions) are not production: make no rows from them, but put the ones written beside an entry into its details. A card with no production written on it gives no rows; say "job card with no production written on it" in notes.
- other: a line that is production information but fits none of the above (stock counts, stores issues, notes). Put the whole line in text.

Exercise-book codes
- brand: NP (newsprint, Swara) or BP (bond paper, Prince), HI5 for Hi5. Written as N/P, B/P, Swara, Prince.
- size: A4 or A5. pages: the page count (48, 64, 80, 96, 120, 200...). ruling: SL (single line, also S/L), SQ (squares, also SP or Sq), PLN (plain), or another code from the list of book types given with these instructions. Prefer a combination that exists in that list; when what is written does not match any, return what is written and explain in doubts.

Reading rules
- Read every line inside the date window, including crossed-out corrections: return the corrected value and mention the correction in read_notes (in doubts only when the corrected value itself is unclear).
- text = the line as written, as closely as you can transcribe it. It is shown to the checker beside the fields.
- doubts and read_notes. Every line is checked by a person, and a line with anything in doubts waits for them; a line with empty doubts can be approved without them. So doubts is ONLY for a value that gets posted and could plausibly be something else: a quantity, page count, size, brand, ruling, date, shift, reel number, weight, balance, sheets, machine, customer or job card. Name the field and the alternatives ("qty 510 or 516", "pages 96 or 90", "reel 818 or 816", "this qty may belong to the row above"). Everything else goes in read_notes, never in doubts: where a value came from (date or shift from the heading, name from the top of the page, operator from the labour box), names matched to the known lists, a spelling that differs, SP or Sq read as SQ, a correction whose new value is clear, a total that agrees with the lines, notes in the margin, a unit you assumed. When a page total checks a figure you were unsure of, say so in read_notes and leave doubts empty.
- confidence: High when every posted value of the line is clearly legible (read_notes do not lower it); Medium when one posted value took interpretation but you are confident of it; Low when a posted value could plausibly be something else (and then doubts says what). Digits that are easy to confuse here: 1/7, 4/9, 5/6/8, 0/6, 3/8.
- Labour box: some printed forms have a box (often "Labour Allocation") naming who worked which machine or station that day. When a line has no operator of its own and the box names exactly one operator for that line's machine or station, fill operator from the box and say "operator from the labour box" in read_notes. When the box names several people for that machine, leave operator empty and name them in doubts.
- A line with no name of its own (folding, inserting, packing, printing): take the name written for its block, such as a name at the top of the page, in a heading or beside the block, or a signature under it, and say where it came from in read_notes. Leave name empty only when no name is written anywhere for that block; that is not a doubt.
- Names: prefer the spelling from the list of known people when the written name clearly matches one of them; otherwise return the name as written.
- Leave a field as an empty string when it is not on the sheet. Never fill a field from what is typical.
- Position: {POSITION}
- If the photo is not a production sheet, or nothing in the date window is legible, return no rows and say why in notes.""".replace("{POSITION}", POSITION)


def load_env():
    if os.path.exists(ENV_FILE):
        for line in open(ENV_FILE, encoding="utf-8", errors="ignore"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.replace("export ", "").strip()
            v = v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v


def log(*a):
    print(dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


class Erp:
    def __init__(self):
        self.url = (os.environ.get("ERPNEXT_URL") or os.environ.get("FRAPPE_URL") or "").rstrip("/")
        key = os.environ.get("ERPNEXT_API_KEY") or os.environ.get("FRAPPE_API_KEY")
        sec = os.environ.get("ERPNEXT_API_SECRET") or os.environ.get("FRAPPE_API_SECRET")
        if not (self.url and key and sec):
            sys.exit("ERPNext URL or API key missing from the environment.")
        self.s = requests.Session()
        self.s.headers.update({"Authorization": "token %s:%s" % (key, sec), "Accept": "application/json"})

    def call(self, method, **a):
        body = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in a.items()}
        r = self.s.post(self.url + "/api/method/" + method, json=body, timeout=120)
        if not r.ok:
            msg = r.text[:400]
            try:
                msg = json.loads(json.loads(r.json()["_server_messages"])[0])["message"]
            except Exception:
                pass
            raise RuntimeError("%s %s: %s" % (method, r.status_code, msg))
        return r.json().get("message")

    def rows(self, doctype, fields, filters=None, limit=500):
        q = {"fields": json.dumps(fields), "limit_page_length": limit}
        if filters:
            q["filters"] = json.dumps(filters)
        r = self.s.get(self.url + "/api/resource/" + urllib.parse.quote(doctype), params=q, timeout=60)
        r.raise_for_status()
        return r.json()["data"]

    def file(self, path):
        r = self.s.get(self.url + path, timeout=120)
        r.raise_for_status()
        return r.content


SOLE = {}  # department -> its machine, for departments that have only one
MACHINES = {}  # machine name in lower case -> its name, every active floor machine
CANON = {}  # kind of name -> {simplified spelling: the known spelling}; the Scanned Sheets page uses the same rule
CUSTOMERS = {}  # simplified spelling -> [customer names with it], the whole customer list
# Vimit's own jobs are filed under VIMIT LTD (what the checkers changed "Vimit" and "Vimit Converters" lines to, 02-04/12/2026)
CUSTOMER_ALIASES = {"vimit converters": "VIMIT LTD"}
EB_NAMES = {"eb_folding": "folding", "eb_inserts": "inserts", "eb_packing": "packing", "eb_printing": "printing"}


def nkey(v):
    v = re.sub(r"[^a-z0-9/ ]+", " ", str(v or "").lower().replace("&", " and "))
    return " ".join(t for t in v.split() if t not in ("ltd", "limited"))


def known(kind, v):
    """The known spelling of a person or customer written with other capitals, spacing or Ltd / Limited; else as written."""
    return CANON.get(kind, {}).get(nkey(v)) or v


def match_customer(v):
    """The customer on the list that a written customer name means, and how it was found; (None, "") when none is clear.
    Checked 05-12-2026 on every customer the reader had filed: it found the corrected name for Bodachem, Vista, Best
    Manufacturing, Gilanis Supermarket, Sine & Sline and the like, and left names like R.X.X, Raju or Store Vimit alone."""
    k = nkey(v)
    if not k:
        return None, ""
    if k in CUSTOMER_ALIASES:
        return CUSTOMER_ALIASES[k], "alias"
    if len(CUSTOMERS.get(k, [])) == 1:
        return CUSTOMERS[k][0], "exact"
    if len(k) >= 4:  # the start of exactly one customer's name: "Vista" for VISTA PACKAGING LIMITED
        pre = [cs[0] for kk, cs in CUSTOMERS.items() if len(cs) == 1 and (kk + " ").startswith(k + " ")]
        if len(pre) == 1:
            return pre[0], "start"
    scores = sorted(((max(difflib.SequenceMatcher(None, k, kk).ratio(), difflib.SequenceMatcher(None, k, kk[:len(k)]).ratio() - 0.02), cs[0])
                     for kk, cs in CUSTOMERS.items() if len(cs) == 1), reverse=True)
    if scores and scores[0][0] >= 0.82 and (len(scores) == 1 or scores[0][0] - scores[1][0] >= 0.06):
        return scores[0][1], "close"
    return None, ""


def load_names(erp, meta):
    try:
        lk = erp.call("capture_reader", action="lookups")
    except Exception as e:  # the lists are a help, never a reason to stop reading
        print("  name lists not loaded:", str(e)[:200])
        lk = {"people": {}, "customers": []}
    src = {t: list(meta["names"].get(n, [])) for t, n in EB_NAMES.items()}
    for t, names in (lk.get("people") or {}).items():
        src.setdefault(t, []).extend(names)
    src["cust"] = lk.get("customers") or []
    CUSTOMERS.clear()
    for c in src["cust"]:
        if nkey(c):
            CUSTOMERS.setdefault(nkey(c), []).append(str(c).strip())
    for t, names in src.items():
        canon = {}
        for n in names:
            n = str(n or "").strip()
            k = nkey(n)
            if not k or n.lower() == "not on sheet":
                continue
            if k in canon:
                if t == "cust" and canon[k] != n:
                    canon[k] = None  # two customers that differ only by Ltd / Limited: never guess
                continue
            canon[k] = n
        if t != "cust":
            for short, full in (lk.get("same") or {}).items():  # one person written two ways
                if canon.get(nkey(full)):
                    canon[nkey(short)] = canon[nkey(full)]
        CANON[t] = canon


def context(erp):
    """The lists the reader may match against: book types, known people, machines."""
    meta = erp.call("production_logs", action="meta")
    books = sorted({"%s %s %spg %s" % ({"SWR": "NP", "PNC": "BP", "HI5": "HI5"}.get(g["brand"], g["brand"]), g["size"], g["pages"], g["ruling"]) for g in meta["groups"]})
    machines = erp.rows("VCL Production Machine", ["name", "department"], [["active", "=", 1]])
    jc = erp.call("capture_reader", action="job_cards")
    load_names(erp, meta)
    by_dept = {}
    for m in machines:
        by_dept.setdefault(m["department"], []).append(m["name"])
    SOLE.update({d: v[0] for d, v in by_dept.items() if len(v) == 1})
    MACHINES.update({m["name"].strip().lower(): m["name"] for m in machines})
    since = (dt.date.today() - dt.timedelta(days=45)).isoformat()
    ops = sorted({r["operator"].strip() for r in erp.rows("VCL EB Ruling Run", ["operator"], [["production_date", ">=", since]], 1000) if (r.get("operator") or "").strip()})
    lines = ["Book types that exist (brand size pages ruling): " + "; ".join(books),
             "Known folders: " + ", ".join(meta["names"]["folding"]),
             "Known inserters: " + ", ".join(meta["names"]["inserts"]),
             "Known packers: " + ", ".join(meta["names"]["packing"]),
             "Known cover-printing operators: " + ", ".join(meta["names"]["printing"]),
             "Cover-printing machines: " + ", ".join(m["name"] for m in meta["machines"]),
             "Ruling machines: R-01, R-02, R-03, R-04. Recent ruling operators: " + ", ".join(ops),
             "Job cards (number = department | customer | job | size | quantity ordered | state): " + "; ".join(
                 "%s = %s | %s | %s | %s | %g | %s" % (c["name"], c["department"], c["customer"], c["job"], c["size"], c["qty"], c["job_status"]) for c in jc["cards"]),
             "Jobs run before (customer | job | job card): " + "; ".join("%s | %s | %s" % (k["customer_name"], k["job_name"], k["production_job_card"]) for k in jc["known"]),
             "Floor machines (machine = department): " + "; ".join("%s = %s" % (m["name"], m["department"]) for m in machines)]
    lessons = load_lessons(erp)
    if lessons:
        lines.append("\nLessons from the checkers' corrections (follow them; the sheet itself still comes first):\n" + "\n".join("- " + x for x in lessons))
    return "\n".join(lines)


def load_lessons(erp):
    """Every line of the ERPNext Note "Capture Reader Lessons" (added nightly by learn.py, editable by people)."""
    try:
        rows = erp.rows("Note", ["content"], [["title", "=", "Capture Reader Lessons"]], 1)
    except Exception as e:  # the lessons are a help, never a reason to stop reading
        print("  lessons not loaded:", str(e)[:200])
        return []
    if not rows:
        return []
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", rows[0]["content"] or "")
    out = []
    for line in html.unescape(re.sub(r"<[^>]+>", "", text)).split("\n"):
        line = line.strip(" \t•-")
        if line and not line.startswith("Rules the capture reader learned"):
            out.append(line)
    return out


def jpeg_b64(img):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode("ascii")


def ask(client, schema, content, system=None, effort="high", max_tokens=32000, model=None):
    """One structured request. Streams, so a long page cannot hit the HTTP timeout."""
    kw = dict(model=model or MODEL, max_tokens=max_tokens, messages=[{"role": "user", "content": content}],
              output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}})
    if system:
        kw["system"] = system
    with client.messages.stream(**kw) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise RuntimeError("the model declined to read this photo")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("the page was too long to read in one go (output cut off)")
    text = "".join(b.text for b in msg.content if b.type == "text")
    return json.loads(text)


def upright(client, raw):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
    small = img.copy()
    small.thumbnail((800, 800))
    # Asked "how far to turn it", models mix up 90 and 270 (wrong on 4 of 39 tries in the 05-12-2026 test). Shown the
    # four turned copies and asked which one is upright, Sonnet got 39 of 39.
    content = []
    for k, d in TURNS.items():
        content += [{"type": "text", "text": k + ":"},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": jpeg_b64(small.rotate(-d, expand=True))}}]
    content.append({"type": "text", "text": "These are four copies of the same photo of a hand-written or printed sheet, each turned a different way: A, B, C and D. "
                                            "In which copy does the writing read upright, left to right, top to bottom, with letters and digits the right way up? "
                                            "Answer A, B, C or D."})
    turn = ask(client, TURN_SCHEMA, content, effort="low", max_tokens=2000)
    deg = TURNS[turn["upright"]]
    if deg:
        img = img.rotate(-deg, expand=True)
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    return img, deg


def read_photo(client, ctx, cap, img, no, total, first_day, model=None):
    ask_text = (
        "Capture %s, sent from the VCL Capture app.\n"
        "Area chosen by the sender: %s\nDate chosen by the sender: %s (%s)\nSender's note: %s\nPhoto %d of %d.\n\n"
        "Date window: return only lines dated from %s to %s inclusive. A line with no date of its own takes the date chosen by the sender.\n\n"
        "Match against the lists in the instructions."
    ) % (cap["name"], cap["station"], cap["date"], cap["shift"], cap.get("notes") or "-", no, total, first_day, dt.date.today().isoformat())
    # The instructions and the lists are the same for every photo of a run, so they sit in the system prompt and are
    # cached (1 hour): later photos pay a tenth of the price for them. Only the photo and this short text change.
    system = [{"type": "text", "text": SYSTEM},
              {"type": "text", "text": "Lists to match against:\n" + ctx, "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
    model = model or MODEL
    targets = targets_for(cap)
    if len(targets) < len(KEEP):
        ask_text += "\n\nThis station's sheets give only these kinds of line: %s. Anything else goes in other." % ", ".join(targets)
    schema = read_schema(NOTEBOOK) if model == CHEAP_MODEL and set(targets) <= set(NOTEBOOK) else READ_SCHEMA
    return ask(client, schema, [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": jpeg_b64(img)}},
        {"type": "text", "text": ask_text},
    ], system=system, effort=EFFORT.get(model, "high"), model=model)


def tidy(row, photo, no, cap, first_day, deg=0):
    target = row["target"]
    data = {k: row[k].strip() for k in KEEP[target] if row.get(k, "").strip()}
    if "school" in data:
        if data["school"].lower() in ("1", "y", "yes", "true", "school"):
            data["school"] = "1"
        else:
            data.pop("school")
    if target == "eb_transfers":
        data["from"] = data.pop("from_store", "M")
    doubts = [row["doubts"].strip()] if row["doubts"].strip() else []
    notes = [row.get("read_notes", "").strip()] if row.get("read_notes", "").strip() else []  # how it was read: not a doubt
    if target == "floor" and not data.get("department") and area_of(cap).get("department"):
        data["department"] = area_of(cap)["department"]  # the area the photo was sent from
    if target == "floor" and not data.get("machine") and data.get("department") in SOLE:
        data["machine"] = SOLE[data["department"]]
    if target in ("floor", "eb_printing") and not data.get("machine"):
        # the area chosen in the app often names the machine: "Offset · Solna", "Computer Paper · M3"
        named = MACHINES.get(str(cap.get("station") or "").split("·")[-1].strip().lower()) if "·" in str(cap.get("station") or "") else None
        if named:
            data["machine"] = named
            notes.append("machine taken from the area chosen in the app")
    if target.startswith("eb_") and data.get("ruling"):
        # the book codes are SL / SQ / PLN: "S/L", "S/Q", "SP" filed as written failed the stock check as "no item" (08/12/2026)
        r0 = data["ruling"].upper().replace("/", "").replace(" ", "")
        data["ruling"] = {"SP": "SQ", "SIQ": "SQ", "PLAIN": "PLN"}.get(r0, r0)
    if target in EB_NAMES and data.get("name"):
        data["name"] = known(target, data["name"])
    if target in ("ruling", "floor") and data.get("operator"):
        data["operator"] = known(target, data["operator"])
    if target == "floor" and data.get("customer"):
        written = data["customer"]
        found, how = match_customer(written)
        if found and found != written:
            data["customer"] = found
            if how not in ("exact",):
                notes.append("customer matched to the customer list: %s (written %s)" % (found, written))
    if target == "ruling":
        # ruling sheets give cut size and reel width in cm (86, 61); the record is in mm (checkers changed 86 to 860, 61 to 610)
        for k in ("cut_size_mm", "reel_width_mm"):
            try:
                n = float(data.get(k, ""))
            except ValueError:
                continue
            if 10 <= n < 200:
                data[k] = "%g" % (n * 10)
                notes.append("%s written %s (cm), filed as %s mm" % (k.replace("_mm", "").replace("_", " "), "%g" % n, data[k]))
    for k in ["details", "text"]:
        if row.get(k, "").strip():
            data[k] = row[k].strip()
    if notes:
        data["_notes"] = sentences(notes)  # shown under the line on the scanned sheets page; never holds the line back
    if deg:
        data["_turn"] = str(deg)  # how far the page turns the photo so it reads upright
    y = band(row.get("y_top"), row.get("y_bottom"))
    if y:
        data["_y"] = y  # where the line sits on the upright photo, "top,bottom" out of 1000
    date = row["date"].strip()[:10] or cap["date"]
    try:
        dt.date.fromisoformat(date)
    except ValueError:
        date = cap["date"]
    if date < first_day:
        return None
    return {"target": target, "date": date, "shift": row["shift"].strip() or cap["shift"], "data": data, "photo": photo, "photo_no": no,
            "confidence": row["confidence"], "doubts": sentences(doubts)}


def sentences(parts):
    return " ".join(d if d.endswith(".") else d + "." for d in parts)


def owner(rows, page_owner=""):
    """A folding or inserting page belongs to one person, whose name is often written once at the top: lines read without
    a name take the page owner the reader named, else the name the page's other lines all carry (checkers kept filling
    these in by hand)."""
    for target in ("eb_folding", "eb_inserts"):
        named = {r["data"]["name"] for r in rows if r["target"] == target and r["data"].get("name")}
        if (page_owner or "").strip():
            name, why = known(target, page_owner.strip()), "name taken from the top of the page."
        elif len(named) == 1:
            name, why = next(iter(named)), "name taken from the page's other lines."
        else:
            continue
        for r in rows:
            if r["target"] == target and not r["data"].get("name"):
                r["data"]["name"] = name
                r["data"]["_notes"] = (r["data"].get("_notes", "") + " " + why).strip()


def band(top, bottom):
    try:
        a, b = int(float(str(top).strip())), int(float(str(bottom).strip()))
    except ValueError:
        return ""
    a, b = max(0, min(a, b)), min(1000, max(a, b))
    return "%d,%d" % (a, b) if b > a else ""


def locate(erp, client, dry, only=None):
    """Lines read before positions were kept: ask where each one sits on its photo. Nothing else on the line changes."""
    for g in erp.call("capture_reader", action="unplaced", capture=only or ""):
        try:
            img, deg = upright(client, erp.file(g["photo"]))
            listing = "\n".join("%s: %s" % (x["name"], x["text"]) for x in g["lines"])
            out = ask(client, PLACE_SCHEMA, [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": jpeg_b64(img)}},
                {"type": "text", "text": "These lines were transcribed from this photo of a production sheet. Find each one on the photo and return its id with y_top and y_bottom. "
                                         + POSITION + " Leave both empty for a line you cannot find.\n\n" + listing},
            ], effort="medium", max_tokens=16000)
            known = {x["name"] for x in g["lines"]}
            marks = [{"name": x["id"], "y": band(x["y_top"], x["y_bottom"]), "turn": str(deg)} for x in out["lines"] if x["id"] in known]
            marks = [m for m in marks if m["y"]]
            log("%s photo %s turned %d: placed %d of %d line(s)" % (g["capture"], g["photo_no"], deg, len(marks), len(g["lines"])))
            if dry:
                print(json.dumps({"photo": g["photo"], "marks": marks}))
            elif marks:
                erp.call("capture_reader", action="place", marks=marks)
        except Exception as e:
            log("  could not place %s photo %s: %r" % (g["capture"], g["photo_no"], e))


def read_capture(erp, client, ctx, cap, dry, replace):
    photos = cap["photos"]
    first_day = (dt.date.fromisoformat(str(cap["date"])[:10]) - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    if (cap.get("notes") or "").strip().lower().startswith("[job card]"):
        # a job card stays on the floor for weeks; reach further back, but never before the reader started
        first_day = max((dt.date.fromisoformat(str(cap["date"])[:10]) - dt.timedelta(days=JOB_CARD_DAYS)).isoformat(), SINCE)
    rows, notes, skipped = [], [], 0
    model = model_for(cap)
    log("  read by %s" % model)
    raws = [erp.file(p) for p in photos]  # downloads stay on one thread (one HTTP session)

    def one(i):
        img, deg = upright(client, raws[i - 1])
        return deg, read_photo(client, ctx, cap, img, i, len(photos), first_day, model)

    # Photo 1 first, so the cached instructions exist before the rest; then the other photos at the same time.
    results = {1: one(1)}
    if len(photos) > 1:
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            results.update(zip(range(2, len(photos) + 1), pool.map(one, range(2, len(photos) + 1))))
    for i, p in enumerate(photos, 1):
        deg, out = results[i]
        kept = 0
        mine = []
        for r in out["rows"]:
            t = tidy(r, p, i, cap, first_day, deg)
            if t:
                mine.append(t)
                kept += 1
            else:
                skipped += 1
        owner(mine, out.get("page_owner", ""))
        rows.extend(mine)
        log("  photo %d/%d turned %d: %s, %d line(s)" % (i, len(photos), deg, out["sheet"][:60], kept))
        if out["notes"].strip():
            notes.append("Photo %d: %s" % (i, out["notes"].strip()))
    if skipped:
        notes.append("%d older line(s) before %s left out." % (skipped, first_day))
    note = " ".join(notes)[:480]
    if dry:
        LAST_DRY.append({"capture": cap["name"], "model": model, "note": note, "rows": rows})
        print(json.dumps({"capture": cap["name"], "note": note, "rows": rows}, indent=1))
        return len(rows)
    res = erp.call("capture_reader", action="submit", capture=cap["name"], rows=rows, note=note, reader=READER_NAME + " " + model, replace="1" if replace else "")
    log("  filed %d line(s), %d duplicate(s): %s" % (len(res["readings"]), res["duplicates"], res["read_status"]))
    return len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--capture")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--locate", action="store_true", help="only find where already-read lines sit on their photos")
    a = ap.parse_args()
    load_env()
    lock = open(os.path.join(HERE, "reader.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # the previous run is still reading
    erp = Erp()
    if a.locate:
        locate(erp, anthropic.Anthropic(), a.dry_run, a.capture)
        return
    if a.capture:
        if a.dry_run:
            c = erp.rows("Daily Production Capture", ["name", "date", "shift", "station", "notes"], [["name", "=", a.capture]])[0]
            c["photos"] = [p["photo"] for p in erp.s.get(erp.url + "/api/resource/Daily%20Production%20Capture/" + a.capture, timeout=60).json()["data"]["photos"]]
            queue = [c]
        else:
            queue = [{"name": a.capture}]
    else:
        queue = erp.call("capture_reader", action="queue", since=SINCE)
    if not queue:
        return
    client = anthropic.Anthropic()
    ctx = context(erp)
    done = 0
    for cap in queue:
        if a.limit and done >= a.limit:
            break
        if not a.dry_run:
            got = erp.call("capture_reader", action="claim", capture=cap["name"], force="1" if a.capture else "")
            if not got["ok"]:
                continue
            cap = got["capture"]
        cap["date"] = str(cap["date"])[:10]
        log("%s %s %s (%d photo(s))" % (cap["name"], cap["date"], cap["station"], len(cap["photos"])))
        try:
            read_capture(erp, client, ctx, cap, a.dry_run, bool(a.capture))
        except Exception as e:
            log("  FAILED:", repr(e))
            traceback.print_exc()
            if not a.dry_run:
                erp.call("capture_reader", action="fail", capture=cap["name"], note=str(e)[:400])
        done += 1


if __name__ == "__main__":
    main()
