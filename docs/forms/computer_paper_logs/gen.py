# Computer Paper machine sheets: the same columns, in the same order, for M1, M3, M4, Roland and the Collator.
# Only the two output headings change by machine. One row = one paper part.
# python3 gen.py && node render.js  ->  out/blank.pdf (one page per machine) and out/example.pdf
import os

HERE = os.path.dirname(os.path.abspath(__file__))

# key, heading, width in mm (279 in all)
COLS = [
    ("jc", "JOB CARD<br>No.", 25),
    ("cust", "CUSTOMER", 40),
    ("size", "SIZE", 22),
    ("part", "PART<br><small>1 of 3</small>", 15),
    ("paper", "PAPER<br><small>type and colour</small>", 25),
    ("gsm", "GSM", 13),
    ("kgin", "KG IN<br><small>on machine + added</small>", 26),
    ("kgleft", "KG LEFT", 16),
    ("start", "START<br><small>time</small>", 16),
    ("end", "END<br><small>time</small>", 16),
    ("detail", None, 20),
    ("out", None, 20),
    ("done", "JOB<br>FINISHED?", 17),
]
CARTON_RULE = "<b>Two papers in one job</b> &rarr; one row each. Write the cartons on the first row only."
NEXT = "its other papers need only job card No., part, paper, GSM and kg."

MACHINES = [
    dict(code="CP-M1", name="M1", detail="COUNT<br><small>e.g. 2000 &times; 5</small>", out="SHEETS<br>MADE",
         rule="<b>One row for each paper part.</b> &nbsp; First row of a job: fill every box. After that, its other papers need only job card No., part, paper, GSM, kg and sheets.",
         date="221226", op="David / Nganga", rows=[
            dict(jc="JC-118", cust="Uniscope", size="9.5 &times; 11", part="1 of 3", paper="CB White", gsm="55", kgin="82", kgleft="47", start="8:10", end="16:30", detail="2000 &times; 4", out="8,000", done="N"),
            dict(jc="JC-118", part="2 of 3", paper="CFB Green", gsm="50", kgin="34", kgleft="0", detail="2000 &times; 4", out="8,000"),
            dict(jc="JC-118", part="3 of 3", paper="CF Yellow", gsm="55", kgin="102", kgleft="69", detail="2000 &times; 4", out="8,000")]),
    dict(code="CP-M3", name="M3", detail="REEL No.", out="REELS<br>MADE", size="SIZE<br><small>width &times; length</small>",
         rule="<b>One row for each reel made.</b> &nbsp; Part reels: write &frac14;, &frac12; or &frac34;.",
         date="171226", op="(name)", rows=[
            dict(jc="JC-174", cust="Mathais", size="400 mm &times; 8800 m", part="1 of 1", paper="(type, colour)", gsm="70", kgin="252", kgleft="0", start="8:00", end="12:30", detail="8", out="1", done="N"),
            dict(jc="JC-174", cust="Mathais", size="400 mm &times; 8800 m", part="1 of 1", paper="(type, colour)", gsm="70", kgin="252", kgleft="0", start="12:45", end="16:30", detail="9", out="1", done="N")]),
    dict(code="CP-M4", name="M4", detail="SETS PER<br>CARTON", out="CARTONS<br>MADE",
         rule=CARTON_RULE + " &nbsp; First row of a job: fill every box; " + NEXT,
         date="221226", op="Frank", rows=[
            dict(jc="JC-120", cust="Magunas", size="9.5 &times; 11", part="1 of 2", paper="CB White", gsm="55", kgin="5 + 82", kgleft="11", start="8:00", end="13:00", detail="800", out="24", done="Y"),
            dict(jc="JC-120", part="2 of 2", paper="CF White", gsm="55", kgin="35 + 144", kgleft="103"),
            dict(jc="JC-121", cust="A-Tech", size="9.5 &times; 11", part="1 of 2", paper="CB White", gsm="55", kgin="11 + 82", kgleft="40", start="13:30", end="16:28", detail="900", out="15", done="N"),
            dict(jc="JC-121", part="2 of 2", paper="CF White", gsm="55", kgin="103", kgleft="50")]),
    dict(code="CP-ROL", name="ROLAND", detail="SHEETS PER<br>CARTON", out="CARTONS<br>MADE",
         rule="<b>One row for each job.</b> &nbsp; Change of size or paper &rarr; start a new row.",
         date="181226", op="(name)", rows=[
            dict(jc="STORE", cust="Store", size="12.5 &times; 11", part="1 of 1", paper="Manila", gsm="150", kgin="420", kgleft="180", start="8:15", end="13:00", detail="1000", out="40", done="N"),
            dict(jc="JC-121", cust="A-Tech", size="9.5 &times; 11", part="1 of 1", paper="Bond White", gsm="58", kgin="310", kgleft="225", start="13:30", end="16:00", detail="1000", out="20", done="Y")]),
    dict(code="CP-COL", name="COLLATOR", detail="SETS PER<br>CARTON", out="CARTONS<br>MADE", na=("gsm", "kgin", "kgleft"),
         part="PARTS<br><small>how many</small>", paper="PAPER<br><small>colours in order</small>",
         rule="<b>One row for each job.</b> &nbsp; Grey boxes are not needed on this machine.",
         date="171226", op="Charles", rows=[
            dict(jc="JC-115", cust="Excel Chemicals", size="11.7 &times; 8", part="4", paper="W G Y P", start="8:00", end="16:30", detail="450", out="30", done="N")]),
]
COMMON = ("<b>Every row has a job card No.</b> Stock for store &rarr; write STORE. &nbsp; "
          "<b>No ditto marks.</b> &nbsp; Times are 24-hour: 4.30 pm = 16:30. &nbsp; New sheet every shift.")
ROWS = 8


def boxes(s):
    return "".join('<i class="b">%s</i>' % ("<em>%s</em>" % c if c.strip() else "") for c in s)


def tick(label, on=False):
    return '<span class="tk"><i>%s</i>%s</span>' % ("<em>&#10003;</em>" if on else "", label)


def hand(v):
    return '<em class="w">%s</em>' % v if v else ""


def page(m, example):
    na = m.get("na", ())
    heads = '<th class="no"></th>'
    for key, head, _ in COLS:
        heads += '<th class="%s">%s</th>' % ("out" if key == "detail" else "", m.get(key) or head)
    body = ""
    for n in range(ROWS):
        r = m["rows"][n] if example and n < len(m["rows"]) else {}
        tds = ""
        for key, _, _ in COLS:
            cls = "na" if key in na else "out" if key == "detail" else ""
            val = tick("Yes", r.get("done") == "Y") + tick("No", r.get("done") == "N") if key == "done" else hand(r.get(key))
            tds += '<td class="%s">%s</td>' % (cls, val)
        body += '<tr class="%s"><td class="no">%d</td>%s</tr>' % ("shade" if n % 2 else "", n + 1, tds)
    cols = '<col style="width:8mm">' + "".join('<col style="width:%dmm">' % c[2] for c in COLS)
    d = m["date"] if example else " " * 6
    date = '<span class="digits">%s<b class="colon">/</b>%s<b class="colon">/</b>%s</span>' % (boxes(d[:2]), boxes(d[2:4]), boxes(d[4:]))
    return f'''<section class="page"><i class="fid tl"></i><i class="fid tr"></i><i class="fid bl"></i><i class="fid br"></i>
{'<div class="example">EXAMPLE</div>' if example else ''}
<header><h1>COMPUTER PAPER LOG</h1><span class="sub">form {m["code"]}</span><span class="mach">{m["name"]}</span></header>
<div class="grid"><div class="f"><label>Date</label>{date}</div>
<div class="f"><label>Shift</label>{tick("Day", example)}{tick("Night")}</div>
<div class="f"><label>Operator</label><span class="wline">{hand(m["op"]) if example else ""}</span></div></div>
<table><colgroup>{cols}</colgroup><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table>
<div class="rules"><div>{m["rule"]}</div><div>{COMMON}</div></div>
<div class="foot"><div class="box big"><label>Notes / breakdowns (write the row number)</label></div>
<div class="box"><label>Operator sign</label></div><div class="box"><label>Supervisor sign</label></div></div>
</section>'''


assert 8 + sum(c[2] for c in COLS) == 279
css = "".join(open(os.path.join(HERE, f)).read() for f in ("base.css", "extra.css"))
os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
for name, ex in (("blank", False), ("example", True)):
    with open(os.path.join(HERE, "out", name + ".html"), "w") as fh:
        fh.write('<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s</body></html>'
                 % (css, "".join(page(m, ex) for m in MACHINES)))
