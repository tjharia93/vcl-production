# Computer Paper machine sheets in the style of the ruling reel log (RUL-3): digit boxes, tick boxes,
# and a letter that ties rows together. Here the letter is the JOB; one row = one reel of paper loaded.
# Same columns in the same order for M1, M3, M4, Roland and the Collator; only the last output columns change.
# python3 gen.py && node render.js  ->  out/blank.pdf (one page per machine) and out/example.pdf
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = 10


def boxes(n, val=""):
    return "".join('<i class="b">%s</i>' % ("<em>%s</em>" % c if c.strip() else "") for c in str(val).rjust(n))


def tick(label, on=False):
    return '<span class="tk"><i>%s</i>%s</span>' % ("<em>&#10003;</em>" if on else "", label)


def digits(*parts):
    return '<span class="digits">%s</span>' % "".join(parts)


def num(key, n):
    return lambda r: digits(boxes(n, r.get(key, "")))


def words(key):
    return lambda r: '<span class="open">%s</span>' % ('<em class="w">%s</em>' % r[key] if r.get(key) else "")


def time(key):
    def cell(r):
        h, m = r[key].split(":") if r.get(key) else ("", "")
        return digits(boxes(2, h), '<b class="colon">:</b>', boxes(2, m))
    return cell


def paper(r):
    return digits(boxes(3, r.get("paper", "").ljust(3)), '<span class="g"></span>', boxes(1, r.get("col", "")))


def reel_id(r):
    year, _, n = r.get("reel", "").partition("-")
    return digits(boxes(2, year), '<b class="dash">&ndash;</b>', boxes(5, n))


def reel_ticks(r):
    a, b, c, d = (tick(t, r.get("out") == t) for t in ("1", "&frac34;", "&frac12;", "&frac14;"))
    return a + b + "<br>" + c + d


def done(r):
    return tick("Yes", r.get("done") == "Y") + tick("No", r.get("done") == "N")


# key, heading, width in mm (279 with the row number), cell, css class
COLS = [
    ("job", "JOB<br><small>A, B</small>", 7, num("job", 1), ""),
    ("jc", "JOB CARD<br>No.", 19.6, num("jc", 4), ""),
    ("cust", "CUSTOMER", 24.5, words("cust"), ""),
    ("size", "SIZE", 19, words("size"), ""),
    ("paper", "PAPER<br><small>type &nbsp;+ colour</small>", 21.4, paper, ""),
    ("gsm", "GSM", 16.1, num("gsm", 3), ""),
    ("reel", "REEL ID<br><small>year - number</small>", 36.7, reel_id, ""),
    ("kgin", "KG IN", 15.8, num("kg", 3), ""),
    ("kgleft", "KG<br>LEFT", 15.6, num("left", 3), ""),
    ("start", "START<br><small>time</small>", 22.4, time("start"), ""),
    ("end", "END<br><small>time</small>", 22.4, time("end"), ""),
    ("detail", None, 20, num("detail", 4), ""),
    ("out", None, 16.5, num("out", 3), ""),
    ("done", "JOB<br>FINISHED", 15, done, "done"),
]
assert abs(7 + sum(c[2] for c in COLS) - 279) < 0.01

JOB = "<b>Job</b> &rarr; A for the first job of the shift, B for the next. &nbsp; "
LETTER = JOB + "<b>One row for each reel on the machine</b>, all with the job's letter. "
FIRST = "<br><b>Every row:</b> job letter, paper, GSM, reel ID, kg in, kg left%s. &nbsp; <b>First row of the job only:</b> job card No., customer, size, %sjob finished."
CODES = "<b>Paper</b> &rarr; CB, CFB, CF, BND bond, MAN manila. &nbsp; <b>Colour</b> &rarr; W white, Y yellow, P pink, G green, B blue. &nbsp; "
REEL = "<b>Reel ID</b> &rarr; VCL-RL-20<b>26-01535</b>, write 26-01535. &nbsp; <b>Reel already on the machine</b> &rarr; write its ID again, kg in = kg left from before. &nbsp; <b>Reel finished</b> &rarr; kg left 0.<br>"
COMMON = "<b>Stock for store</b> &rarr; job card 0000, customer STORE. &nbsp; Whole kg only. &nbsp; No ditto marks."

MACHINES = [
    dict(code="CP-M1", name="M1",
         detail=("SHEETS<br>PER LOT", None, None), out=("LOTS", None, None),
         top=LETTER + FIRST % ("", "times, "),
         bottom=REEL + CODES + "<br><b>2000 &times; 5</b> &rarr; sheets per lot 2000, lots 5, once for each paper, on its first reel. &nbsp; " + COMMON,
         date="221226", op="David / Nganga", rows=[
            dict(job="A", jc="118", cust="Uniscope", size="9.5 &times; 11", paper="CB", col="W", gsm="55", reel="26-01502", kg="82", left="47", start="08:10", end="16:30", detail="2000", out="4", done="N"),
            dict(job="A", paper="CFB", col="G", gsm="50", reel="26-01488", kg="20", left="0", detail="2000", out="4"),
            dict(job="A", paper="CFB", col="G", gsm="50", reel="26-01535", kg="80", left="66"),
            dict(job="A", paper="CF", col="Y", gsm="55", reel="26-01497", kg="102", left="69", detail="2000", out="4")]),
    dict(code="CP-M3", name="M3",
         size="SIZE<br><small>mm &times; metres</small>",
         reel=("REEL ID IN<br><small>year - number</small>", None, None),
         detail=("REEL No.<br>MADE", None, None), out=("REEL<br>MADE", reel_ticks, "four"),
         top=JOB + "<b>One row for each reel made</b>, all with the job's letter. A second reel loaded for it &rarr; next row."
             + FIRST % (", times, reel No. made, reel made", ""),
         bottom=REEL + CODES + "<br><b>Reel made</b> &rarr; 1 for a full reel, or the part made. &nbsp; " + COMMON,
         date="171226", op="(name)", rows=[
            dict(job="A", jc="174", cust="Mathais", size="400 &times; 8800", paper="BND", col="W", gsm="70", reel="26-01461", kg="252", left="0", start="08:00", end="12:30", detail="8", out="1", done="N"),
            dict(job="A", paper="BND", col="W", gsm="70", reel="26-01462", kg="252", left="126", start="12:45", end="16:30", detail="9", out="&frac12;")]),
    dict(code="CP-M4", name="M4",
         detail=("SETS PER<br>CARTON", None, None), out=("CARTONS", None, None),
         top=LETTER + FIRST % ("", "times, sets per carton, cartons, "), bottom=REEL + CODES + "<br>" + COMMON,
         date="221226", op="Frank", rows=[
            dict(job="A", jc="120", cust="Magunas", size="9.5 &times; 11", paper="CB", col="W", gsm="55", reel="26-01470", kg="5", left="0", start="08:00", end="13:00", detail="800", out="24", done="Y"),
            dict(job="A", paper="CB", col="W", gsm="55", reel="26-01471", kg="82", left="11"),
            dict(job="A", paper="CF", col="W", gsm="55", reel="26-01480", kg="35", left="0"),
            dict(job="A", paper="CF", col="W", gsm="55", reel="26-01787", kg="144", left="103"),
            dict(job="B", jc="121", cust="A-Tech", size="9.5 &times; 11", paper="CB", col="W", gsm="55", reel="26-01471", kg="11", left="0", start="13:30", end="16:28", detail="900", out="15", done="N"),
            dict(job="B", paper="CB", col="W", gsm="55", reel="26-01472", kg="82", left="40"),
            dict(job="B", paper="CF", col="W", gsm="55", reel="26-01787", kg="103", left="50")]),
    dict(code="CP-ROL", name="ROLAND",
         detail=("SHEETS PER<br>CARTON", None, None), out=("CARTONS", None, None),
         top=LETTER + FIRST % ("", "times, sheets per carton, cartons, "), bottom=REEL + CODES + "<br>" + COMMON,
         date="181226", op="Bridget", rows=[
            dict(job="A", jc="0000", cust="STORE", size="12.5 &times; 11", paper="MAN", gsm="150", reel="26-01420", kg="420", left="180", start="08:15", end="13:00", detail="1000", out="40", done="N"),
            dict(job="B", jc="121", cust="A-Tech", size="9.5 &times; 11", paper="BND", col="W", gsm="58", reel="26-01433", kg="310", left="225", start="13:30", end="16:00", detail="1000", out="20", done="Y")]),
    dict(code="CP-COL", name="COLLATOR", na=("gsm", "reel", "kgin", "kgleft"),
         paper=("COLOURS<br><small>in order</small>", lambda r: digits(boxes(4, r.get("cols", "").ljust(4))), None),
         detail=("SETS PER<br>CARTON", None, None), out=("CARTONS", None, None),
         top=JOB + "<b>One row for each job</b>, every white box filled.<br>"
             "<b>Colours</b> &rarr; one box per part, top part first: W white, Y yellow, P pink, G green, B blue. &nbsp; A fifth part goes in Notes.",
         bottom="Grey boxes are not needed on this machine.<br>" + COMMON.replace("Whole kg only. &nbsp; ", ""),
         date="171226", op="Charles", rows=[
            dict(job="A", jc="115", cust="Excel Chemicals", size="11.7 &times; 8", cols="WGYP", start="08:00", end="16:30", detail="450", out="30", done="N")]),
]


def page(m, example):
    na = m.get("na", ())
    cols = []
    for key, head, w, cell, cls in COLS:
        o = m.get(key)
        if isinstance(o, tuple):
            head, cell, cls = o[0], o[1] or cell, o[2] or cls
        elif o:
            head = o
        cols.append((key, head, w, cell, cls))
    heads = '<th class="no"></th>' + "".join("<th>%s</th>" % c[1] for c in cols)
    body = ""
    for n in range(ROWS):
        r = m["rows"][n] if example and n < len(m["rows"]) else {}
        body += '<tr><td class="no">%d</td>%s</tr>' % (n + 1, "".join(
            '<td class="na"></td>' if key in na else '<td class="%s">%s</td>' % (cls, cell(r)) for key, _, _, cell, cls in cols))
    group = '<col style="width:7mm">' + "".join('<col style="width:%smm">' % c[2] for c in cols)
    d = m["date"] if example else " " * 6
    date = digits(boxes(2, d[:2]), '<b class="colon">/</b>', boxes(2, d[2:4]), '<b class="colon">/</b>', boxes(2, d[4:]))
    op = '<em class="w">%s</em>' % m["op"] if example else ""
    return f'''<section class="page"><i class="fid tl"></i><i class="fid tr"></i><i class="fid bl"></i><i class="fid br"></i>
{'<div class="example">EXAMPLE</div>' if example else ''}
<header><h1>COMPUTER PAPER LOG</h1><span class="sub">Vimit Converters Ltd &nbsp;·&nbsp; one shift per sheet &nbsp;·&nbsp; form {m["code"]}</span><span class="mach">{m["name"]}</span></header>
<div class="grid"><div class="f"><label>Date</label>{date}</div>
<div class="f"><label>Shift</label>{tick("Day", example)}{tick("Night")}</div>
<div class="f"><label>Sheet</label><span class="wline sh"></span>of<span class="wline sh"></span></div>
<div class="f ops"><label>Operator</label><span class="wline">{op}</span></div></div>
<div class="rules top">{m["top"]}</div>
<table><colgroup>{group}</colgroup><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table>
<div class="rules">{m["bottom"]}</div>
<div class="foot"><div class="box big"><label>Notes / breakdowns (write the row number)</label></div>
<div class="box"><label>Operator sign</label></div><div class="box"><label>Supervisor sign</label></div></div>
</section>'''


css = "".join(open(os.path.join(HERE, f)).read() for f in ("base.css", "extra.css"))
os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
for name, ex in (("blank", False), ("example", True)):
    with open(os.path.join(HERE, "out", name + ".html"), "w") as fh:
        fh.write('<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s</body></html>'
                 % (css, "".join(page(m, ex) for m in MACHINES)))
