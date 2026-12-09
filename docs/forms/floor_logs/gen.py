# Builds the machine-wise floor logs in the RUL-2 style: page 1 blank, page 2 a filled-in example.
# Carton: corrugation (reels in, board out), pasting (sheets in, boards out), converting (pieces in, good out).
# Labels: press (substrate metres in, master reels out), rewinding (master reel in, rolls out). ETR: rolls.
# Then: node render.js  (writes <name>.pdf, <name>-p1.png, <name>-p2.png for every <name>.html here)
import os

HERE = os.path.dirname(os.path.abspath(__file__))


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


def C(head, w, fn):
    return (head, w, fn)


JOB = ("Done", "Continues")
REEL = ("Finished", "Left on")
T_START = C("START<br><small>time</small>", 27, lambda r: time_boxes(r.get("start", "")))
T_END = C("END<br><small>time</small>", 27, lambda r: time_boxes(r.get("end", "")))
CARTON_JC = C("JOB CARD No.<br><small>last 4 digits</small>", 40, lambda r: jc("JC-CORR-", 4, r.get("jc", "")))
LABEL_JC = C("JOB CARD No.<br><small>last 5 digits</small>", 42, lambda r: jc("JC-LBL-", 5, r.get("jc", "")))
COMMON = "One sheet per machine per shift. &nbsp; One digit per box, filled from the right. &nbsp; No ditto marks."

FORMS = {
    "carton_1_corrugation": dict(
        title="CORRUGATION LOG", code="CTN-C", dept="Carton", compact=True,
        machines=["Corrugator 01", "Corrugator 02", "Sheeter"],
        extra=("Starch / glue used this shift", lambda E: boxes(3, "60" if E else "") + "&nbsp;kg"),
        tables=[
            dict(title="IN &nbsp;·&nbsp; reels loaded", rows=4, rh=12, end=("REEL AT END", REEL), cols=[
                CARTON_JC,
                C("REEL No.", 34, lambda r: boxes(4, r.get("reel", ""))),
                C("USED AS<br><small>tick one</small>", 44, lambda r: tick("Liner", r.get("as") == "L") + tick("Flute", r.get("as") == "F")),
                C("START WEIGHT<br><small>kg</small>", 34, lambda r: boxes(4, r.get("kg", ""))),
                C("REEL WIDTH<br><small>cm</small>", 30, lambda r: boxes(3, r.get("w", "")))]),
            dict(title="OUT &nbsp;·&nbsp; board made", rows=4, rh=12, end=("JOB AT END", JOB), cols=[
                CARTON_JC, T_START, T_END,
                C("SHEETS OUT<br><small>good sheets</small>", 36, lambda r: boxes(5, r.get("sheets", ""))),
                C("WASTE<br><small>kg</small>", 26, lambda r: boxes(3, r.get("waste", "")))]),
        ],
        rules=["<b>Every reel on the machine gets a row</b>, liner and flute. &nbsp; Carried-over reel &rarr; still write its number, leave start weight empty."],
        example=dict(machine="Corrugator 01", op="Wafula", tables=[
            [dict(jc="0115", reel="1152", kg="866", w="120", st="Finished", **{"as": "L"}),
             dict(jc="0115", reel="1160", kg="512", w="120", st="Left on", **{"as": "F"}),
             dict(jc="0112", reel="1149", kg="", w="115", st="Left on", **{"as": "L"})],
            [dict(jc="0115", start="8:00", end="11:30", sheets="1040", waste="18", st="Done"),
             dict(jc="0112", start="11:45", end="16:30", sheets="1500", waste="22", st="Continues")],
        ])),
    "carton_2_pasting": dict(
        title="PASTING LOG", code="CTN-P", dept="Carton",
        machines=["Pasting machine", "Pressing machine"],
        extra=("Glue used this shift", lambda E: boxes(3, "35" if E else "") + "&nbsp;kg"),
        tables=[dict(rows=6, rh=17, end=("JOB AT END", JOB), cols=[
            CARTON_JC,
            C("PLY<br><small>tick one</small>", 28, lambda r: tick("3", r.get("ply") == "3") + tick("5", r.get("ply") == "5")),
            T_START, T_END,
            C("SHEETS IN<br><small>from corrugation</small>", 36, lambda r: boxes(5, r.get("sin", ""))),
            C("BOARDS OUT<br><small>good</small>", 36, lambda r: boxes(5, r.get("out", ""))),
            C("REJECTS<br><small>boards</small>", 26, lambda r: boxes(3, r.get("rej", "")))])],
        rules=["<b>Sheets in</b> = single-face sheets taken from corrugation. &nbsp; <b>Boards out</b> = good pasted boards. &nbsp; <b>Rejects</b> = boards thrown out (bond failure)."],
        example=dict(machine="Pasting machine", op="Peter", tables=[[
            dict(jc="0115", ply="3", start="8:00", end="10:40", sin="1040", out="510", rej="10", st="Done"),
            dict(jc="0102", ply="3", start="11:00", end="15:30", sin="1300", out="640", rej="5", st="Continues")]])),
    "carton_3_converting": dict(
        title="CARTON CONVERTING LOG", code="CTN-K", dept="Carton",
        machines=["Creasing &amp; slitting", "Printing &amp; slotting", "Die cutting", "Stitching", "Gluing", "Bundling"],
        extra=("Ink / glue used this shift", lambda E: boxes(3, "4" if E else "") + "&nbsp;kg"),
        tables=[dict(rows=6, rh=17, end=("JOB AT END", JOB), cols=[
            CARTON_JC, T_START, T_END,
            C("PIECES IN<br><small>received</small>", 36, lambda r: boxes(5, r.get("pin", ""))),
            C("GOOD OUT", 36, lambda r: boxes(5, r.get("out", ""))),
            C("REJECTS", 26, lambda r: boxes(3, r.get("rej", ""))),
            C("BUNDLES<br><small>bundling only</small>", 26, lambda r: boxes(3, r.get("bun", "")))])],
        rules=["<b>Pieces in</b> = boards or pieces this machine received. &nbsp; <b>Good out</b> = good pieces passed on. &nbsp; <b>Rejects</b> = pieces thrown out here."],
        example=dict(machine="Printing &amp; slotting", op="Collins", tables=[[
            dict(jc="0115", start="8:00", end="10:15", pin="510", out="502", rej="8", st="Done"),
            dict(jc="0102", start="10:30", end="16:40", pin="1000", out="986", rej="14", st="Continues")]])),
    "label_1_press": dict(
        title="LABEL PRESS LOG", code="LBL-P", dept="Labels",
        machines=["Flexo press (Propheteer)"],
        extra=None,
        tables=[dict(rows=6, rh=17, end=("JOB AT END", JOB), cols=[
            LABEL_JC,
            C("SUBSTRATE REEL<br><small>batch No. as on its label</small>", 46, lambda r: line(r.get("batch", ""))),
            C("METER AT START<br><small>metres</small>", 36, lambda r: boxes(5, r.get("m0", ""))),
            C("METER AT END<br><small>metres</small>", 36, lambda r: boxes(5, r.get("m1", ""))),
            C("MASTER<br>REELS OUT", 22, lambda r: boxes(2, r.get("mr", ""))),
            C("WASTE<br><small>metres</small>", 26, lambda r: boxes(3, r.get("waste", ""))),
            T_START])],
        rules=["<b>One row per substrate reel.</b> &nbsp; Meter at start / end = the press metre counter when the reel goes on and comes off. &nbsp; Tag every master reel with the job card No."],
        example=dict(machine="Flexo press (Propheteer)", op="James", tables=[[
            dict(jc="67", batch="PP-2211", m0="0", m1="2100", mr="2", waste="40", start="8:15", st="Done"),
            dict(jc="71", batch="TH-0934", m0="2100", m1="3200", mr="1", waste="25", start="12:00", st="Continues")]])),
    "label_2_rewinding": dict(
        title="LABEL REWINDING LOG", code="LBL-S", dept="Labels",
        machines=["Station 1", "Station 2", "Station 3", "Station 4", "Station 5", "Station 6"],
        extra=None,
        tables=[dict(rows=6, rh=17, end=("JOB AT END", JOB), cols=[
            LABEL_JC,
            C("PASSES", 20, lambda r: boxes(2, r.get("passes", ""))),
            C("ROLLS<br>PER PASS", 22, lambda r: boxes(2, r.get("rpp", ""))),
            C("GOOD<br>ROLLS", 26, lambda r: boxes(3, r.get("rolls", ""))),
            C("LABELS<br>PER ROLL", 36, lambda r: boxes(5, r.get("lpr", ""))),
            C("WASTE<br><small>metres</small>", 26, lambda r: boxes(3, r.get("waste", ""))),
            T_START, T_END])],
        rules=["<b>One row per master reel.</b> &nbsp; Good rolls = passes &times; rolls per pass, less any rolls rejected (write those in Notes)."],
        example=dict(machine="Station 1", op="Edgar", tables=[[
            dict(jc="67", passes="12", rpp="4", rolls="48", lpr="1000", waste="15", start="8:30", end="12:10", st="Done")]])),
    "etr_log": dict(
        title="ETR ROLL PRODUCTION LOG", code="ETR-1", dept="ETR",
        machines=["ETR slitter"],
        extra=None,
        tables=[dict(rows=6, rh=17, end=("JOB AT END", JOB), cols=[
            C("CUSTOMER<br><small>short name</small>", 50, lambda r: line(r.get("cust", ""))),
            C("PAPER<br><small>gsm</small>", 18, lambda r: boxes(2, r.get("gsm", ""))),
            C("ROLL SIZE <small>mm</small><br><small>width &times; diameter</small>", 38, lambda r: '<span class="digits">%s<b class="colon">&times;</b>%s</span>' % (boxes(2, r.get("w", "")), boxes(3, r.get("d", "")))),
            C("LENGTH<br><small>metres</small>", 22, lambda r: boxes(3, r.get("len", ""))),
            T_START, T_END,
            C("CARTONS<br>PACKED", 22, lambda r: boxes(3, r.get("ctn", ""))),
            C("ONE CARTON<br><small>kg</small>", 26, lambda r: dec_boxes(2, 2, r.get("kg", "")))])],
        rules=["<b>Times</b> are 24-hour: 1 pm = 13:00, 4.30 pm = 16:30. &nbsp; One run per row: a new customer or roll size starts a new row. &nbsp; Loose rolls go in Notes."],
        example=dict(machine="ETR slitter", op="Raju", tables=[[
            dict(cust="GILANI'S", gsm="70", w="79", d="80", len="45", start="8:00", end="12:40", ctn="9", kg="13.50", st="Done"),
            dict(cust="LABH HARDWARE", gsm="70", w="79", d="80", len="45", start="12:40", end="16:30", ctn="6", kg="13.50", st="Continues")]])),
}


def table(t, data):
    head, opts = t["end"]
    rows = ""
    for n in range(1, t["rows"] + 1):
        r = data[n - 1] if n <= len(data) else {}
        cells = "".join("<td>%s</td>" % c[2](r) for c in t["cols"])
        end = '<td class="status">%s%s</td>' % (tick(opts[0], r.get("st") == opts[0]), tick(opts[1], r.get("st") == opts[1]))
        rows += '<tr class="%s" style="height:%smm"><td class="no">%d</td>%s%s</tr>' % ("shade" if n % 2 == 0 else "", t["rh"], n, cells, end)
    cols = '<col style="width:7mm">' + "".join('<col style="width:%smm">' % c[1] for c in t["cols"]) + '<col style="width:30mm"><col>'
    heads = '<th class="no"></th>' + "".join("<th>%s</th>" % c[0] for c in t["cols"]) + "<th>%s<br><small>tick one</small></th><th></th>" % head
    cap = '<div class="tcap">%s</div>' % t["title"] if t.get("title") else ""
    return '%s<table><colgroup>%s</colgroup><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
        cap, cols, heads, rows.replace("</tr>", "<td></td></tr>"))


def page(f, example=False):
    E = example
    ex = f["example"] if E else {}
    tables = "".join(table(t, ex["tables"][i] if E else []) for i, t in enumerate(f["tables"]))
    date = '<span class="digits">%s<b class="colon">/</b>%s<b class="colon">/</b>%s</span>' % (
        boxes(2, "09" if E else ""), boxes(2, "12" if E else ""), boxes(2, "26" if E else ""))
    mach = "".join(tick(m, E and m == ex["machine"]) for m in f["machines"])
    extra = '<div class="f ex"><label class="wide">%s</label>%s</div>' % (f["extra"][0], f["extra"][1](E)) if f["extra"] else ""
    stamp = '<div class="example">EXAMPLE</div>' if E else ""
    rules = "".join("<div>%s</div>" % x for x in f["rules"] + [COMMON])
    return f'''<section class="page{' compact' if f.get('compact') else ''}">
<i class="fid tl"></i><i class="fid tr"></i><i class="fid bl"></i><i class="fid br"></i>
{stamp}
<header><h1>{f["title"]}</h1><span class="sub">Vimit Converters Ltd &nbsp;·&nbsp; {f["dept"]} &nbsp;·&nbsp; form {f["code"]}</span></header>
<div class="grid">
 <div class="f"><label>Date</label>{date}</div>
 <div class="f"><label>Shift</label>{tick('Day', E)}{tick('Night')}</div>
 <div class="f"><label>Operator</label><span class="wline op"><em class="hand">{ex.get("op", "")}</em></span></div>
 <div class="f s2"><label>Machine</label>{mach}</div>
 {extra}
</div>
{tables}
<div class="rules">{rules}</div>
<div class="foot">
 <div class="box big"><label>Notes / breakdowns (write the row number)</label></div>
 <div class="box"><label>Operator sign</label></div>
 <div class="box"><label>Supervisor sign</label></div>
</div>
</section>'''


for old in [x for x in os.listdir(HERE) if x.endswith((".html", ".png", ".pdf"))]:
    os.remove(os.path.join(HERE, old))
css = open(os.path.join(HERE, "base.css")).read() + open(os.path.join(HERE, "extra.css")).read()
for name, f in FORMS.items():
    html = '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s%s</body></html>' % (css, page(f), page(f, True))
    open(os.path.join(HERE, name + ".html"), "w").write(html)
