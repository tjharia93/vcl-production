# Builds the daily planning sheets (Computer Paper, Carton, ETR, Label), one page per department per day,
# in the same style as the machine logs: page 1 blank, page 2 a filled-in example. Then: node render.js
# The plan says which job runs on which machine and how much; the machine logs record what was actually done.
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def boxes(n, val=""):
    cells = list(str(val).rjust(n)) if val else [""] * n
    return '<span class="digits">' + "".join('<i class="b">%s</i>' % ('<em>%s</em>' % c if c.strip() else "") for c in cells) + "</span>"


def tick(label, on=False):
    return '<span class="tk"><i>%s</i>%s</span>' % ("<em>&#10003;</em>" if on else "", label)


def jc(prefix, n, val=""):
    return '<span class="pre">%s</span>%s' % (prefix, boxes(n, val))


def line(val=""):
    return '<span class="wline"><em class="hand">%s</em></span>' % val


def date_boxes(val=""):
    d, m = val.split("/") if val else ("", "")
    return '<span class="digits">%s<b class="colon">/</b>%s</span>' % (boxes(2, d), boxes(2, m))


def C(head, w, fn):
    return (head, w, fn)


def qty(key, n, head, w):
    return C(head, w, lambda r: boxes(n, r.get(key, "")))


def machines_tick(names):
    return C("MACHINE<br><small>tick one</small>", 13 * len(names) + 4,
             lambda r: "".join(tick(m, r.get("m") == m) for m in names))


DUE = C("DUE<br><small>day / month</small>", 26, lambda r: date_boxes(r.get("due", "")))
CUST = C("CUSTOMER &nbsp;/&nbsp; JOB", 52, lambda r: line(r.get("cust", "")))

FORMS = {
    "plan_computer_paper": dict(
        title="COMPUTER PAPER DAILY PLAN", code="CPT-PLAN", dept="Computer Paper",
        stations=["M1", "M3", "M4", "Collator"],
        cols=[C("JOB CARD No.<br><small>last 5 digits</small>", 42, lambda r: jc("JC-CPT-", 5, r.get("jc", ""))),
              CUST,
              qty("ord", 5, "ORDERED<br><small>qty</small>", 32),
              machines_tick(["M1", "M3", "M4", "Coll."]),
              qty("plan", 5, "PLANNED<br>TODAY", 32),
              C("UNIT<br><small>tick one</small>", 28, lambda r: tick("ctns", r.get("u") == "ctns") + tick("reels", r.get("u") == "reels")),
              DUE],
        example=dict(sup="Charles", rows=[
            dict(jc="114", cust="EXPRESS MACHINERY 9½x11 2pt", ord="20", m="Coll.", plan="10", u="ctns", due="12/12"),
            dict(jc="117", cust="NAIVAS 9½x11 1pt", ord="50", m="M4", plan="25", u="ctns", due="15/12"),
            dict(jc="120", cust="VIMIT plain reels", ord="200", m="M3", plan="60", u="reels", due="20/12")],
            labour=[("Charles", "Collator"), ("Frank", "M4"), ("Caleb", "M1"), ("Nelson", "M3")])),
    "plan_carton": dict(
        title="CARTON DAILY PLAN", code="CTN-PLAN", dept="Carton",
        stations=["Corrugation", "Pasting", "Creasing", "Print &amp; slot", "Die cut", "Stitch / glue", "Bundling"],
        small=True,
        cols=[C("JOB CARD No.<br><small>last 4 digits</small>", 34, lambda r: jc("JC-CORR-", 4, r.get("jc", ""))),
              C("CUSTOMER &nbsp;/&nbsp; JOB", 46, lambda r: line(r.get("cust", ""))),
              qty("ord", 5, "ORDERED<br><small>pieces</small>", 28)] +
             [qty(k, 4, h, 23) for k, h in [("c", "CORRUG.<br><small>sheets</small>"), ("p", "PASTING<br><small>boards</small>"),
                                            ("k", "CREASING<br><small>pcs</small>"), ("s", "PRINT &amp;<br>SLOT <small>pcs</small>"),
                                            ("d", "DIE CUT<br><small>pcs</small>"), ("g", "STITCH /<br>GLUE <small>pcs</small>"),
                                            ("b", "BUNDLING<br><small>bundles</small>")]],
        example=dict(sup="William", rows=[
            dict(jc="0115", cust="NERAPH foil 45x90", ord="500", c="1040", p="510", k="510", s="510", g="500", b="20"),
            dict(jc="0112", cust="ADDCARE Velvex 12x500g", ord="1000", c="2000", p="1000"),
            dict(jc="0102", cust="BEST MFG 4x4L brown", ord="1000", s="1000", g="1000", b="40")],
            labour=[("Wafula", "Corrugation"), ("Peter", "Pasting"), ("Collins", "Print &amp; slot"), ("William", "Stitch / glue"), ("Geoffrey", "Bundling")])),
    "plan_etr": dict(
        title="ETR DAILY PLAN", code="ETR-PLAN", dept="ETR",
        stations=["ETR slitter"],
        cols=[CUST,
              C("PAPER<br><small>gsm</small>", 18, lambda r: boxes(2, r.get("gsm", ""))),
              C("ROLL SIZE <small>mm</small><br><small>width &times; diameter</small>", 38,
                lambda r: '<span class="digits">%s<b class="colon">&times;</b>%s</span>' % (boxes(2, r.get("w", "")), boxes(3, r.get("d", "")))),
              qty("len", 3, "LENGTH<br><small>metres</small>", 22),
              qty("ord", 4, "ORDERED<br><small>cartons</small>", 28),
              qty("plan", 3, "PLANNED<br>TODAY <small>ctns</small>", 26),
              DUE],
        example=dict(sup="Raju", rows=[
            dict(cust="GILANI'S SUPERMARKET", gsm="70", w="79", d="80", len="45", ord="30", plan="12", due="10/12"),
            dict(cust="LABH HARDWARE", gsm="70", w="79", d="80", len="45", ord="20", plan="8", due="11/12")],
            labour=[("Raju", "ETR slitter")])),
    "plan_label": dict(
        title="LABEL DAILY PLAN", code="LBL-PLAN", dept="Labels",
        stations=["Press", "Rewinding"],
        cols=[C("JOB CARD No.<br><small>last 5 digits</small>", 42, lambda r: jc("JC-LBL-", 5, r.get("jc", ""))),
              CUST,
              qty("ord", 6, "ORDERED<br><small>labels</small>", 38),
              qty("pm", 5, "PRESS<br><small>metres</small>", 32),
              qty("rr", 3, "REWINDING<br><small>rolls</small>", 24),
              C("READY<br><small>tick</small>", 36, lambda r: tick("Plate", r.get("pl")) + tick("Die", r.get("die"))),
              DUE],
        example=dict(sup="James", rows=[
            dict(jc="67", cust="ADDCARE Velvex green", ord="10000", pm="2100", rr="48", pl=1, die=1, due="10/12"),
            dict(jc="71", cust="BODACHEM 20x15", ord="10000", pm="1100", rr="", pl=1, due="12/12")],
            labour=[("James", "Press"), ("Edgar", "Rewinding")])),
}

ROWS = 8


def page(f, example=False):
    E = example
    ex = f["example"] if E else {}
    rows = ""
    for n in range(1, ROWS + 1):
        r = ex["rows"][n - 1] if E and n <= len(ex["rows"]) else {}
        rows += '<tr class="%s"><td class="no">%d</td>%s<td></td></tr>' % (
            "shade" if n % 2 == 0 else "", n, "".join("<td>%s</td>" % c[2](r) for c in f["cols"]))
    cols = '<col style="width:7mm">' + "".join('<col style="width:%smm">' % c[1] for c in f["cols"]) + "<col>"
    heads = '<th class="no">PRI-<br>ORITY</th>' + "".join("<th>%s</th>" % c[0] for c in f["cols"]) + "<th></th>"
    # labour: name lines down the side, one tick column per station
    lab = ex.get("labour", [])
    st = f["stations"]
    lrows = ""
    for i in range(4):
        name, where = lab[i] if i < len(lab) else ("", "")
        lrows += "<tr><td class='lname'>%s</td>%s</tr>" % (line(name), "".join("<td>%s</td>" % tick("", where == s) for s in st))
    labour = '<table class="lab"><thead><tr><th class="lname">LABOUR &nbsp;·&nbsp; name</th>%s</tr></thead><tbody>%s</tbody></table>' % (
        "".join("<th>%s</th>" % s.upper() for s in st), lrows)
    date = '<span class="digits">%s<b class="colon">/</b>%s<b class="colon">/</b>%s</span>' % (
        boxes(2, "09" if E else ""), boxes(2, "12" if E else ""), boxes(2, "26" if E else ""))
    stamp = '<div class="example">EXAMPLE</div>' if E else ""
    return f'''<section class="page plan{' small' if f.get('small') else ''}">
<i class="fid tl"></i><i class="fid tr"></i><i class="fid bl"></i><i class="fid br"></i>
{stamp}
<header><h1>{f["title"]}</h1><span class="sub">Vimit Converters Ltd &nbsp;·&nbsp; {f["dept"]} &nbsp;·&nbsp; one sheet per day &nbsp;·&nbsp; form {f["code"]}</span></header>
<div class="grid">
 <div class="f"><label>Date</label>{date}</div>
 <div class="f"><label>Shift</label>{tick('Day', E)}{tick('Night')}</div>
 <div class="f"><label>Supervisor</label><span class="wline op"><em class="hand">{ex.get("sup", "")}</em></span></div>
</div>
<table><colgroup>{cols}</colgroup><thead><tr>{heads}</tr></thead><tbody>{rows}</tbody></table>
<div class="lower">
 {labour}
 <div class="side">
  <div class="rules"><div><b>Plan only.</b> What was actually made goes on each machine's log.</div><div>Priority 1 runs first. &nbsp; One digit per box, filled from the right. &nbsp; Job card No. = last digits printed on the card.</div></div>
  <div class="box sig"><label>Planned by (sign)</label></div>
  <div class="box sig"><label>Production manager (sign)</label></div>
 </div>
</div>
</section>'''


for old in [x for x in os.listdir(HERE) if x.endswith((".html", ".png", ".pdf"))]:
    os.remove(os.path.join(HERE, old))
css = "".join(open(os.path.join(HERE, x)).read() for x in ("base.css", "extra.css", "plan.css"))
for name, f in FORMS.items():
    html = '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s%s</body></html>' % (css, page(f), page(f, True))
    open(os.path.join(HERE, name + ".html"), "w").write(html)
