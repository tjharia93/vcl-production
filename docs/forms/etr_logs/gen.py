# ETR slitter sheet in the style of the Computer Paper sheets (CP-M1 to CP-COL, v7): same digit boxes, job letters and
# reel ID. One row = one reel loaded; the job's rolls and cartons go on its first row only.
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


def words(key):
    return lambda r: '<span class="open">%s</span>' % ('<em class="w">%s</em>' % r[key] if r.get(key) else "")


def time(key):
    def cell(r):
        h, m = r[key].split(":") if r.get(key) else ("", "")
        return digits(boxes(2, h), '<b class="colon">:</b>', boxes(2, m))
    return cell


def reel_id(r):
    year, _, n = r.get("reel", "").partition("-")
    return digits(boxes(2, year), '<b class="dash">&ndash;</b>', boxes(5, n))


def done(r):
    return tick("Yes", r.get("done") == "Y") + tick("No", r.get("done") == "N")


def size(r):
    w, _, d = r.get("size", "").partition("x")
    return digits(boxes(2, w), '<b class="colon">&times;</b>', boxes(2, d))


# heading, width in mm (279 with the row number), cell, css class
COLS = [
    ("JOB<br><small>A, B</small>", 7, num("job", 1), ""),
    ("JOB CARD<br>No.", 20.2, num("jc", 4), ""),
    ("CUSTOMER<br><small>or PLAIN</small>", 24, words("cust"), ""),
    ("ROLL SIZE<br><small>width &times; diameter</small>", 23.4, size, ""),
    ("METRES<br><small>per roll</small>", 11.6, num("m", 2), ""),
    ("GSM", 11.2, num("gsm", 2), ""),
    ("REEL ID<br><small>year - number</small>", 36.7, reel_id, ""),
    ("KG IN", 15.6, num("kg", 3), ""),
    ("KG<br>LEFT", 15.6, num("left", 3), ""),
    ("START<br><small>time</small>", 22.4, time("start"), ""),
    ("END<br><small>time</small>", 22.4, time("end"), ""),
    ("FULL<br>CARTONS", 15.8, num("ctn", 3), ""),
    ("ROLLS PER<br>CARTON", 15.9, num("per", 3), ""),
    ("LOOSE<br>ROLLS", 15.6, num("loose", 3), ""),
    ("JOB<br>FINISHED", 14.6, done, "done"),
]
assert abs(7 + sum(c[1] for c in COLS) - 279) < 0.01, sum(c[1] for c in COLS)

MACHINES = [
    dict(code="ETR-1", name="ETR",
         top="<b>Job</b> &rarr; A for the first job of the shift, B for the next. A new customer, roll size or metres is a new job. &nbsp; "
             "<b>One row for each reel on the machine</b>, all with the job's letter.<br>"
             "<b>Every row:</b> job letter, GSM, reel ID, kg in, kg left. &nbsp; <b>First row of the job only:</b> job card No., customer, roll size, metres, times, full cartons, rolls per carton, loose rolls, job finished.",
         bottom="<b>Job card No.</b> &rarr; the number M3 used for the job, JC-<b>174</b> is 174. Leave empty if there is none. &nbsp; <b>Plain rolls</b> &rarr; customer PLAIN.<br>"
                "<b>Reel ID</b> &rarr; from the label, VCL-RL-20<b>26-01535</b>, write 26-01535. &nbsp; <b>Reel printed on M3</b> &rarr; year boxes empty, write its M3 reel No. &nbsp; <b>No label</b> &rarr; leave empty.<br>"
                "<b>Reel already on the machine</b> &rarr; write it again, kg in = kg left from before. &nbsp; <b>Reel finished</b> &rarr; kg left 0. &nbsp; Whole kg only. &nbsp; <b>Times</b> &rarr; 24-hour, 5.30 pm is 17:30. &nbsp; No ditto marks.",
         date="181226", op="(name)", rows=[
            dict(job="A", jc="174", cust="Mathai", size="79x80", m="45", gsm="70", reel="-8", kg="252", left="150", start="08:00", end="12:30", ctn="8", per="50", loose="0", done="Y"),
            dict(job="B", cust="PLAIN", size="79x80", m="45", gsm="70", kg="90", left="0", start="12:30", end="17:30", ctn="12", per="50", loose="20", done="N"),
            dict(job="B", gsm="70", kg="165", left="98")]),
]


def page(m, example):
    heads = '<th class="no"></th>' + "".join("<th>%s</th>" % c[0] for c in COLS)
    body = ""
    for n in range(ROWS):
        r = m["rows"][n] if example and n < len(m["rows"]) else {}
        body += '<tr><td class="no">%d</td>%s</tr>' % (n + 1, "".join(
            '<td class="%s">%s</td>' % (cls, cell(r)) for _, _, cell, cls in COLS))
    group = '<col style="width:7mm">' + "".join('<col style="width:%smm">' % c[1] for c in COLS)
    d = m["date"] if example else " " * 6
    date = digits(boxes(2, d[:2]), '<b class="colon">/</b>', boxes(2, d[2:4]), '<b class="colon">/</b>', boxes(2, d[4:]))
    op = '<em class="w">%s</em>' % m["op"] if example else ""
    return f'''<section class="page"><i class="fid tl"></i><i class="fid tr"></i><i class="fid bl"></i><i class="fid br"></i>
{'<div class="example">EXAMPLE</div>' if example else ''}
<header><h1>ETR DAILY LOG</h1><span class="sub">Vimit Converters Ltd &nbsp;·&nbsp; one shift per sheet &nbsp;·&nbsp; form {m["code"]}</span><span class="mach">{m["name"]}</span></header>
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
