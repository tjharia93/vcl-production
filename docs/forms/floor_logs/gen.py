# Builds the machine-wise floor logs (Carton, Label, ETR) in the RUL-2 style: page 1 blank, page 2 a filled-in example.
# Then: node render.js  (writes <name>.pdf, <name>-p1.png, <name>-p2.png for every <name>.html here)
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = 6


def boxes(n, val=""):
    cells = list(str(val).rjust(n)) if val else [""] * n
    return '<span class="digits">' + "".join('<i class="b">%s</i>' % ('<em>%s</em>' % c if c.strip() else "") for c in cells) + "</span>"


def time_boxes(val=""):
    h, m = val.split(":") if val else ("", "")
    return '<span class="digits">%s<b class="colon">:</b>%s</span>' % (boxes(2, h), boxes(2, m))


def dec_boxes(whole, frac, val=""):
    a, _, b = val.partition(".")
    return '<span class="digits">%s<b class="dot">.</b>%s</span>' % (boxes(whole, a), boxes(frac, b))


def tick(label, on=False):
    return '<span class="tk"><i>%s</i>%s</span>' % ("<em>&#10003;</em>" if on else "", label)


def jc(prefix, n, val=""):
    return '<span class="pre">%s</span>%s' % (prefix, boxes(n, val))


def line(val=""):
    return '<span class="wline"><em class="hand">%s</em></span>' % val


def status(v):
    return '<td class="status">%s%s</td>' % (tick("Done", v == "done"), tick("Continues", v == "cont"))


# Each column: (header html, width mm, cell function(row dict) -> td inner html). The last column is always JOB AT END.
FORMS = {
    "carton_log": dict(
        title="CARTON PRODUCTION LOG", code="CTN-1",
        machines=["Corrugation", "Pasting", "Creasing", "Printing", "Slotting", "Die cutting", "Stitching", "Gluing", "Bundling"],
        cols=[
            ("JOB CARD No.<br><small>last 4 digits</small>", 40, lambda r: jc("JC-CORR-", 4, r.get("jc", ""))),
            ("CUSTOMER<br><small>short name</small>", 50, lambda r: line(r.get("cust", ""))),
            ("START<br><small>time</small>", 27, lambda r: time_boxes(r.get("start", ""))),
            ("END<br><small>time</small>", 27, lambda r: time_boxes(r.get("end", ""))),
            ("PIECES<br>DONE", 34, lambda r: boxes(5, r.get("qty", ""))),
            ("WASTE<br><small>pieces</small>", 22, lambda r: boxes(3, r.get("waste", ""))),
            ("GLUE <small>kg</small><br><small>corr. / pasting</small>", 22, lambda r: boxes(3, r.get("glue", ""))),
        ],
        rules=["<b>Job card No.</b> &rarr; the last 4 digits printed on the job card (JC-CORR-2026-<b>0115</b>). No job card &rarr; leave it empty and write the customer and job in Notes.",
               "<b>Pieces done</b> = good pieces off this machine in this run. &nbsp; <b>Job at end</b> &rarr; Done when this machine has finished the job, Continues when it carries on later."],
        example=dict(machine="Corrugation", op="Wafula", rows=[
            dict(jc="0115", cust="NERAPH", start="8:00", end="10:30", qty="520", waste="12", glue="45", st="done"),
            dict(jc="0112", cust="ADDCARE", start="10:45", end="13:00", qty="1000", waste="25", glue="70", st="cont"),
            dict(jc="0102", cust="BEST MFG", start="14:00", end="16:30", qty="650", waste="8", glue="40", st="cont"),
        ])),
    "label_log": dict(
        title="LABEL PRODUCTION LOG", code="LBL-1",
        machines=["Flexo printing (Propheteer)", "Slitter rewinder"],
        cols=[
            ("JOB CARD No.<br><small>last 5 digits</small>", 42, lambda r: jc("JC-LBL-", 5, r.get("jc", ""))),
            ("CUSTOMER<br><small>short name</small>", 42, lambda r: line(r.get("cust", ""))),
            ("START<br><small>time</small>", 27, lambda r: time_boxes(r.get("start", ""))),
            ("END<br><small>time</small>", 27, lambda r: time_boxes(r.get("end", ""))),
            ("METRES<br>RUN", 34, lambda r: boxes(5, r.get("m", ""))),
            ("ROLLS<br>DONE", 22, lambda r: boxes(3, r.get("rolls", ""))),
            ("WASTE<br><small>metres</small>", 22, lambda r: boxes(3, r.get("waste", ""))),
        ],
        rules=["<b>Job card No.</b> &rarr; the last 5 digits printed on the job card (JC-LBL-2026-<b>00067</b>). No job card &rarr; leave it empty and write the customer and label in Notes.",
               "<b>Metres run</b> = good metres from the meter. &nbsp; <b>Rolls done</b> = finished rolls (slitter). &nbsp; <b>Job at end</b> &rarr; Done or Continues."],
        example=dict(machine="Flexo printing (Propheteer)", op="James", rows=[
            dict(jc="67", cust="ADDCARE", start="8:15", end="11:40", m="2100", rolls="", waste="40", st="done"),
            dict(jc="71", cust="BODACHEM", start="12:00", end="16:50", m="1100", rolls="", waste="25", st="cont"),
        ])),
    "etr_log": dict(
        title="ETR ROLL PRODUCTION LOG", code="ETR-1",
        machines=["ETR slitter", "Other:"],
        cols=[
            ("CUSTOMER<br><small>short name</small>", 50, lambda r: line(r.get("cust", ""))),
            ("PAPER<br><small>gsm</small>", 18, lambda r: boxes(2, r.get("gsm", ""))),
            ("ROLL SIZE <small>mm</small><br><small>width &times; diameter</small>", 38, lambda r: '<span class="digits">%s<b class="colon">&times;</b>%s</span>' % (boxes(2, r.get("w", "")), boxes(3, r.get("d", "")))),
            ("LENGTH<br><small>metres</small>", 22, lambda r: boxes(3, r.get("len", ""))),
            ("START<br><small>time</small>", 27, lambda r: time_boxes(r.get("start", ""))),
            ("END<br><small>time</small>", 27, lambda r: time_boxes(r.get("end", ""))),
            ("CARTONS<br>PACKED", 22, lambda r: boxes(3, r.get("ctn", ""))),
            ("ONE CARTON<br><small>kg</small>", 26, lambda r: dec_boxes(2, 2, r.get("kg", ""))),
        ],
        rules=["<b>Times</b> are 24-hour: 1 pm = 13:00, 4.30 pm = 16:30. &nbsp; One run per row: a new customer or roll size starts a new row.",
               "<b>Cartons packed</b> = full cartons. Loose rolls go in Notes. &nbsp; <b>Job at end</b> &rarr; Done or Continues."],
        example=dict(machine="ETR slitter", op="Raju", rows=[
            dict(cust="GILANI'S", gsm="70", w="79", d="80", len="45", start="8:00", end="12:40", ctn="9", kg="13.50", st="done"),
            dict(cust="LABH HARDWARE", gsm="70", w="79", d="80", len="45", start="12:40", end="16:30", ctn="6", kg="13.50", st="cont"),
        ])),
}


def page(f, example=False):
    E = example
    ex = f["example"] if E else {}
    rows = ""
    for n in range(1, ROWS + 1):
        r = ex["rows"][n - 1] if E and n <= len(ex["rows"]) else {}
        cells = "".join("<td>%s</td>" % c[2](r) for c in f["cols"])
        rows += '<tr class="%s"><td class="no">%d</td>%s%s</tr>' % ("shade" if n % 2 == 0 else "", n, cells, status(r.get("st", "")))
    cols = '<col style="width:7mm">' + "".join('<col style="width:%dmm">' % c[1] for c in f["cols"]) + '<col style="width:27mm">'
    heads = '<th class="no"></th>' + "".join("<th>%s</th>" % c[0] for c in f["cols"]) + "<th>JOB AT END<br><small>tick one</small></th>"
    date = '<span class="digits">%s<b class="colon">/</b>%s<b class="colon">/</b>%s</span>' % (
        boxes(2, "08" if E else ""), boxes(2, "12" if E else ""), boxes(2, "26" if E else ""))
    mach = "".join(tick(m, E and m == ex["machine"]) for m in f["machines"])
    if "Other:" in f["machines"]:
        mach += '<span class="wline short"></span>'
    stamp = '<div class="example">EXAMPLE</div>' if E else ""
    rules = "".join("<div>%s</div>" % x for x in f["rules"] + ["One sheet per machine per shift. &nbsp; One digit per box, filled from the right. &nbsp; No ditto marks."])
    return f'''<section class="page">
<i class="fid tl"></i><i class="fid tr"></i><i class="fid bl"></i><i class="fid br"></i>
{stamp}
<header><h1>{f["title"]}</h1><span class="sub">Vimit Converters Ltd &nbsp;·&nbsp; one sheet per machine per shift &nbsp;·&nbsp; form {f["code"]}</span></header>
<div class="grid">
 <div class="f"><label>Date</label>{date}</div>
 <div class="f"><label>Shift</label>{tick('Day', E)}{tick('Night')}</div>
 <div class="f"><label>Operator</label><span class="wline op"><em class="hand">{ex.get("op", "")}</em></span></div>
 <div class="f s3"><label>Machine</label>{mach}</div>
</div>
<table><colgroup>{cols}</colgroup>
<thead><tr>{heads}</tr></thead>
<tbody>{rows}</tbody></table>
<div class="rules">{rules}</div>
<div class="foot">
 <div class="box big"><label>Notes / breakdowns (write the row number)</label></div>
 <div class="box"><label>Operator sign</label></div>
 <div class="box"><label>Supervisor sign</label></div>
</div>
</section>'''


css = open(os.path.join(HERE, "base.css")).read() + open(os.path.join(HERE, "extra.css")).read()
for name, f in FORMS.items():
    html = '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s%s</body></html>' % (css, page(f), page(f, True))
    open(os.path.join(HERE, name + ".html"), "w").write(html)
