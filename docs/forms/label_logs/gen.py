# Label machine sheets in the style of the Computer Paper sheets (CP-M1 to CP-COL, v7).
# One page per machine: Propheteer, KDO and the slitter rewinder. One row = one job on one reel.
# python3 gen.py && node render.js  ->  out/blank.pdf and out/example.pdf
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


def thousands(key):
    def cell(r):
        v = str(r.get(key, "")).rjust(6)
        return digits(boxes(3, v[:3]), '<span class="g"></span>', boxes(3, v[3:]))
    return cell


def words(key):
    return lambda r: '<span class="open">%s</span>' % ('<em class="w">%s</em>' % r[key] if r.get(key) else "")


def time(key):
    def cell(r):
        h, m = r[key].split(":") if r.get(key) else ("", "")
        return digits(boxes(2, h), '<b class="colon">:</b>', boxes(2, m))
    return cell


def done(r):
    return tick("Yes", r.get("done") == "Y") + tick("No", r.get("done") == "N")


def order(r):
    v = r.get("so", "")
    return digits(boxes(1, "S" if v else ""), '<span class="g"></span>', boxes(4, v))


# heading, width in mm (279 with the row number), cell, css class
FIRST = [
    ("JOB<br><small>A, B</small>", 7, num("job", 1), ""),
    ("ORDER No.<br><small>S or J + number</small>", 28, order, ""),
    ("CUSTOMER", 34, words("cust"), ""),
    ("LABEL<br><small>name or size</small>", 34, words("label"), ""),
    ("ORDERED<br><small>labels</small>", 31, thousands("qty"), ""),
]
LAST = [
    ("START<br><small>time</small>", 22.4, time("start"), ""),
    ("END<br><small>time</small>", 22.4, time("end"), ""),
    ("JOB<br>FINISHED", 15, done, "done"),
]
PRESS = FIRST + [
    ("MATERIAL<br><small>code</small>", 16.6, lambda r: digits(boxes(3, r.get("mat", "").ljust(3))), ""),
    ("WIDTH<br><small>reel, mm</small>", 17.6, num("width", 3), ""),
    ("METRES<br>RUN", 21.4, num("m", 4), ""),
    ("WASTE<br><small>metres</small>", 14.6, num("waste", 3), ""),
    ("PASS<br><small>1 or 2</small>", 8, num("pas", 1), ""),
] + LAST
REWIND = FIRST + [
    ("STATION<br><small>1 to 6</small>", 14, num("st", 1), ""),
    ("GOOD<br>ROLLS", 21, num("rolls", 4), ""),
    ("LABELS<br>PER ROLL", 26, num("per", 5), ""),
    ("REJECTED<br>ROLLS", 17.2, num("rej", 3), ""),
] + LAST
for cols in (PRESS, REWIND):
    assert abs(7 + sum(c[1] for c in cols) - 279) < 0.01, sum(c[1] for c in cols)

JOB = "<b>Job</b> &rarr; A for the first job of the shift, B for the next. &nbsp; "
ONCE = "<br><b>First row of the job only:</b> customer and label (always), order No. (if there is one), ordered, job finished. &nbsp; <b>Every row:</b> job letter, "
COMMON = ("<b>Order No.</b> &rarr; leave empty if there is none. Sales order: S and its number, SAL-ORD-2026-0<b>0342</b> is S 0342. Job card: J and its number, JC-LBL-2026-0<b>0067</b> is J 0067.<br>"
          "<b>Stock for store</b> &rarr; customer STORE. &nbsp; <b>Ordered</b> &rarr; write 25K as 25 000. &nbsp; No ditto marks.")
PRESS_TOP = (JOB + "<b>One row for each reel run.</b> A second reel for the same job goes on the next row with the same letter."
             + ONCE + "material, reel width, metres run, waste, pass, times.")
PRESS_BOTTOM = ("<b>Material</b> &rarr; PPW PP white, PPC PP clear, PPS PP silver, THR thermal, SG semi-gloss. &nbsp; "
                "<b>Reel width</b> &rarr; mm, never metres. &nbsp; <b>Metres run</b> &rarr; metres through the press, waste included.<br>"
                "<b>Pass</b> &rarr; 1 the first time a reel goes through a press, 2 when the same printed reel goes through again, on this press or the other.<br>" + COMMON)

MACHINES = [
    dict(code="LBL-PRO", name="PROPHETEER", cols=PRESS, top=PRESS_TOP, bottom=PRESS_BOTTOM, date="181226", op="James", rows=[
        dict(job="A", so="0351", cust="Masco", label="Aquaken", qty="50000", mat="PPW", width="130", m="800", waste="20", pas="1", start="08:00", end="09:10", done="Y"),
        dict(job="B", cust="Stallion", label="PLD 181", qty="30000", mat="PPW", width="130", m="400", waste="15", pas="1", start="09:30", end="10:05", done="Y"),
        dict(job="C", cust="Khetia", label="Plain 27 &times; 27", qty="250000", mat="THR", width="240", m="1500", waste="10", pas="1", start="10:20", end="11:40", done="N"),
        dict(job="C", mat="THR", width="240", m="1500", waste="10", pas="1", start="11:50", end="13:05"),
        dict(job="D", so="0354", cust="Sine &amp; Sline", label="Price tag 300", qty="185000", mat="PPW", width="116", m="1950", waste="40", pas="1", start="14:00", end="16:20", done="Y")]),
    dict(code="LBL-KDO", name="KDO", cols=PRESS, top=PRESS_TOP, bottom=PRESS_BOTTOM, date="191226", op="Edgar", rows=[
        dict(job="A", so="0355", cust="Sine &amp; Sline", label="Price tag 250", qty="155000", mat="PPW", width="116", m="1550", waste="30", pas="1", start="08:00", end="10:15", done="Y"),
        dict(job="B", so="0356", cust="Sine &amp; Sline", label="Price tag 200", qty="45000", mat="PPW", width="116", m="450", waste="10", pas="1", start="10:30", end="11:10", done="Y"),
        dict(job="C", so="0357", cust="Sine &amp; Sline", label="Price tag 500", qty="110000", mat="PPW", width="116", m="1100", waste="25", pas="1", start="11:25", end="13:00", done="N")]),
    dict(code="LBL-RW", name="REWINDER", cols=REWIND,
         top=JOB + "<b>One row for each station and roll size.</b> The same job on another station goes on the next row with the same letter."
             + ONCE + "station, good rolls, labels per roll, rejected rolls, times.",
         bottom="<b>Labels made</b> = good rolls &times; labels per roll, worked out in the office. &nbsp; <b>Part roll</b> &rarr; its own row: good rolls 1, and the labels on it.<br>" + COMMON,
         date="191226", op="(name)", rows=[
        dict(job="A", so="0351", cust="Masco", label="Aquaken", qty="50000", st="1", rolls="30", per="1000", rej="1", start="08:00", end="10:30", done="Y"),
        dict(job="A", st="2", rolls="20", per="1000", rej="0", start="08:15", end="10:00"),
        dict(job="B", so="0354", cust="Sine &amp; Sline", label="Price tag 300", qty="185000", st="1", rolls="120", per="1000", rej="2", start="11:00", end="16:00", done="N")]),
]


def page(m, example):
    cols = m["cols"]
    heads = '<th class="no"></th>' + "".join("<th>%s</th>" % c[0] for c in cols)
    body = ""
    for n in range(ROWS):
        r = m["rows"][n] if example and n < len(m["rows"]) else {}
        body += '<tr><td class="no">%d</td>%s</tr>' % (n + 1, "".join('<td class="%s">%s</td>' % (c[3], c[2](r)) for c in cols))
    group = '<col style="width:7mm">' + "".join('<col style="width:%smm">' % c[1] for c in cols)
    d = m["date"] if example else " " * 6
    date = digits(boxes(2, d[:2]), '<b class="colon">/</b>', boxes(2, d[2:4]), '<b class="colon">/</b>', boxes(2, d[4:]))
    op = '<em class="w">%s</em>' % m["op"] if example else ""
    return f'''<section class="page"><i class="fid tl"></i><i class="fid tr"></i><i class="fid bl"></i><i class="fid br"></i>
{'<div class="example">EXAMPLE</div>' if example else ''}
<header><h1>LABEL DAILY LOG</h1><span class="sub">Vimit Converters Ltd &nbsp;·&nbsp; one machine, one shift per sheet &nbsp;·&nbsp; form {m["code"]}</span><span class="mach">{m["name"]}</span></header>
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
