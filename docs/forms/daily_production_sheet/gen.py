# Builds the Daily Production Sheet (form DPS-1), one version per department: one A4 landscape page per day.
# Left half is filled at the START of the day (the plan), right half at the END of the day (what was made).
# Each department's PDF has the blank page and a filled-in example. Then: node render.js
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

REASONS = [("D", "Machine down"), ("P", "Power cut"), ("M", "Material not ready"), ("S", "Staff short"),
           ("Q", "Quality / rework"), ("C", "Plan changed"), ("O", "Other (write it)")]
ROWS = 8

# key: file name. first = (header, pre-printed prefix[, sub-heading]) of the first column.
# machines/units are pre-printed ticks; mwrite = a written column instead of machine ticks.
DEPTS = {
    "1_computer_paper": dict(
        name="COMPUTER PAPER", code="DPS-CP", first=("JOB CARD No.", "JC-CPT-"),
        mhead="MACHINE", machines=["M1", "M2", "M3", "M4", "Roland", "Coll. 1", "Coll. 2"], mcols=3,
        units=["ctns", "reels"], mw=47,
        ex=dict(planner="Peter", sup="Charles", staff=("9", "8"), absent="Nelson", down="M4 1.5 h",
                issues="KENOL needs 2pt paper", rows=[
                    dict(f="114", cust="EXPRESS MACH. 9½x11 2pt", m="Coll. 1", plan="10", u="ctns", act="10", st="Done"),
                    dict(f="117", cust="NAIVAS 9½x11 1pt", m="M4", plan="25", u="ctns", act="18", st="Carry", why="D", note="M4 cutter jam 11-12:30"),
                    dict(f="120", cust="VIMIT plain reels", m="M3", plan="60", u="reels", act="60", st="Done"),
                    dict(f="125", cust="NAIVAS rush 1pt", m="M1", u="ctns", act="8", st="Done", new=True, note="Urgent, asked by sales")])),
    "2_ruling": dict(
        name="RULING", code="DPS-RUL", first=("PAPER", "", "NP / BP, gsm"), cust="OUTPUT &nbsp;/&nbsp; RULING",
        mhead="MACHINE", machines=["R-01", "R-02", "R-03", "R-04"], mcols=2,
        units=["reels", "reams"], mw=30,
        ex=dict(staff=("7", "7"), rows=[
            dict(f="NP 50", cust="A4 SL", m="R-01", plan="3", u="reels", act="3", st="Done"),
            dict(f="NP 45", cust="A4 SQ", m="R-02", plan="2", u="reels", act="1", st="Carry", why="M", note="Second reel not issued till 2 pm"),
            dict(f="BP 44", cust="A5 SL", m="R-03", plan="2", u="reels", act="2", st="Done")])),
    "3_exercise_books": dict(
        name="EXERCISE BOOKS", code="DPS-EB", first=("ORDER No.", ""), cust="BOOK &nbsp;<small>pages, size, ruling, brand</small>",
        mhead="STAGE", machines=["Folding", "Inserts", "Packing"], mcols=1,
        units=["sheets", "books", "ctns"], mw=24,
        ex=dict(planner="Pravin", staff=("14", "13"), rows=[
            dict(cust="96 pgs A5 S/L Prince", m="Folding", plan="20000", u="sheets", act="18300", st="Carry", why="S", note="One folder absent"),
            dict(cust="96 pgs A5 S/L Prince", m="Inserts", plan="15000", u="books", act="15200", st="Done"),
            dict(cust="96 pgs A5 S/L Prince", m="Packing", plan="80", u="ctns", act="80", st="Done")])),
    "4_carton": dict(
        name="CARTON", code="DPS-CTN", first=("JOB CARD No.", "JC-CORR-"),
        mhead="STAGE", machines=["Corrugation", "Pasting", "Creasing", "Print &amp; slot", "Die cut", "Stitch / glue", "Bundling"], mcols=2,
        units=["sheets", "boards", "pcs", "bundles"], mw=44, rows=7, rowh=16,
        ex=dict(planner="Nadeem", sup="William", staff=("12", "12"), rows=[
            dict(f="0115", cust="NERAPH foil 45x90", m="Corrugation", plan="1040", u="sheets", act="1040", st="Done"),
            dict(f="0115", cust="NERAPH foil 45x90", m="Pasting", plan="510", u="boards", act="510", st="Done"),
            dict(f="0115", cust="NERAPH foil 45x90", m="Print &amp; slot", plan="510", u="pcs", act="300", st="Carry", why="Q", note="Print off-register, reset plate"),
            dict(f="0102", cust="BEST MFG 4x4L brown", m="Stitch / glue", plan="1000", u="pcs", act="1000", st="Done")])),
    "5_label": dict(
        name="LABEL", code="DPS-LBL", first=("JOB CARD No.", "JC-LBL-"),
        mhead="MACHINE &nbsp;/&nbsp; STAGE", machines=["Propheteer", "KDO 02", "KDO 03", "Rewinding"], mcols=2,
        units=["metres", "rolls", "labels"], mw=42,
        ex=dict(planner="Pravin", sup="James", staff=("5", "5"), rows=[
            dict(f="67", cust="ADDCARE Velvex green", m="Propheteer", plan="2100", u="metres", act="2100", st="Done"),
            dict(f="67", cust="ADDCARE Velvex green", m="Rewinding", plan="48", u="rolls", act="40", st="Carry", why="C", note="Rush job put in at 2 pm"),
            dict(f="71", cust="BODACHEM 20x15", m="KDO 02", plan="1100", u="metres", act="0", st="Carry", why="M", note="Plate not ready")])),
    "6_etr": dict(
        name="ETR", code="DPS-ETR", first=("ROLL SIZE", "", "width x dia, mm"),
        mhead="PAPER &nbsp;·&nbsp; LENGTH", mwrite=("gsm", "metres"), mw=26,
        units=["rolls", "ctns"],
        ex=dict(planner="Peter", sup="Raju", staff=("2", "2"), rows=[
            dict(f="79 x 80", cust="GILANI'S SUPERMARKET", m="70 · 45", plan="12", u="ctns", act="12", st="Done"),
            dict(f="79 x 80", cust="LABH HARDWARE", m="70 · 45", plan="8", u="ctns", act="5", st="Carry", why="P", note="Power off 2-3:30")])),
    "7_printing": dict(
        name="PRINTING", code="DPS-PRT", first=("JOB CARD / ORDER", ""),
        mhead="MACHINE", machines=["Solna", "Miller", "Kord"], mcols=1,
        units=["sheets", "pcs"], mw=24,
        ex=dict(planner="Peter", staff=("4", "4"), rows=[
            dict(cust="VIMIT covers 96 pgs A5 Prince", m="Solna", plan="6000", u="sheets", act="6000", st="Done"),
            dict(cust="VIMIT covers 120 pgs A4 S/L", m="Miller", plan="4000", u="sheets", act="2500", st="Carry", why="D", note="Miller roller change")])),
}


def tick(label, on=False):
    return '<span class="tk"><i>%s</i>%s</span>' % ("<em>&#10003;</em>" if on else "", label)


def hand(v=""):
    return '<em class="hand">%s</em>' % v if v else ""


def tgrid(items, cols, on):
    return '<div class="tg" style="grid-template-columns:repeat(%d,auto)">%s</div>' % (cols, "".join(tick(i, i == on) for i in items))


def page(d, example=False):
    ex = d["ex"] if example else {}
    rows = ""
    ucols = 2 if len(d["units"]) > 3 else 1
    nrows = d.get("rows", ROWS)
    for n in range(1, nrows + 1):
        r = ex["rows"][n - 1] if example and n <= len(ex["rows"]) else {}
        no = "+" if r.get("new") else str(n)
        pre = '<span class="pre">%s</span>' % d["first"][1] if d["first"][1] else ""
        if "mwrite" in d:
            mcell = '<td class="w num">%s</td>' % hand(r.get("m", ""))
        else:
            mcell = '<td class="tgc">%s</td>' % tgrid(d["machines"], d["mcols"], r.get("m"))
        rows += f'''<tr class="{'shade' if n % 2 == 0 else ''}">
<td class="no">{no}</td><td class="w">{pre}{hand(r.get('f', ''))}</td><td class="w l">{hand(r.get('cust', ''))}</td>
{mcell}<td class="w num">{hand(r.get('plan', ''))}</td><td class="tgc">{tgrid(d['units'], ucols, r.get('u'))}</td>
<td class="split"></td>
<td class="w num">{hand(r.get('act', ''))}</td><td class="tgc st">{tick('Done', r.get('st') == 'Done')}{tick('Carry over', r.get('st') == 'Carry')}</td>
<td class="w num">{hand(r.get('why', ''))}</td><td class="w l">{hand(r.get('note', ''))}</td></tr>'''
    codes = " &nbsp; ".join("<b>%s</b> %s" % c for c in REASONS)
    stamp = '<div class="example">EXAMPLE</div>' if example else ""
    fsub = '<br><small>%s</small>' % d["first"][2] if len(d["first"]) > 2 else ""
    msub = '<br><small>tick one</small>' if "machines" in d else '<br><small>%s</small>' % " · ".join(d["mwrite"])
    mw = d["mw"]
    uw = 30 if ucols > 1 else 20
    cw = 118 - mw - uw
    staged = d["mhead"].startswith(("STAGE", "MACHINE &"))

    def f(label, v="", w=""):
        return f'<div class="f"><label>{label}</label><span class="wline {w}">{hand(v)}</span></div>'

    st = ex.get("staff", ("", ""))
    return f'''<section class="page" style="--rowh:{d.get('rowh', 12.5)}mm">
{stamp}
<header><h1>{d['name']} &nbsp;·&nbsp; DAILY PRODUCTION SHEET</h1><span class="sub">Vimit Converters Ltd &nbsp;·&nbsp; one sheet per day &nbsp;·&nbsp; form {d['code']}</span></header>
<div class="top">
 <div class="f"><label>Date</label><span class="wline s">{hand('18 / 12 / 26' if example else '')}</span></div>
 <div class="f"><label>Shift</label>{tick('Day', example)}{tick('Night')}</div>
 {f('Planned by', ex.get('planner', ''), 'm')}
 {f('Supervisor', ex.get('sup', ''), 'm')}
</div>
<table>
<colgroup><col style="width:8mm"><col style="width:25mm"><col style="width:{cw}mm"><col style="width:{mw}mm"><col style="width:18mm"><col style="width:{uw}mm">
<col style="width:2.5mm"><col style="width:18mm"><col style="width:24mm"><col style="width:14mm"><col></colgroup>
<thead>
<tr class="band"><th colspan="6" class="am">START OF DAY &nbsp;·&nbsp; the plan &nbsp;·&nbsp; planner, before work starts</th><th class="split"></th>
<th colspan="4" class="pm">END OF DAY &nbsp;·&nbsp; what was made &nbsp;·&nbsp; supervisor, at close</th></tr>
<tr><th>No.</th><th>{d['first'][0]}{fsub}</th><th>{d.get('cust', 'CUSTOMER &nbsp;/&nbsp; JOB')}</th><th>{d['mhead']}{msub}</th><th>PLANNED<br>TODAY</th><th>UNIT<br><small>tick one</small></th><th class="split"></th>
<th>ACTUAL<br>MADE</th><th>JOB IS</th><th>REASON<br><small>if short</small></th><th>WHAT HAPPENED</th></tr>
</thead><tbody>{rows}</tbody></table>
<div class="codes"><b>REASON CODES</b> &nbsp; {codes}</div>
<div class="lower">
 <div class="box am">
  <div class="cap">START OF DAY</div>
  <div class="pair">{f('Staff planned', st[0], 's')}{f('Staff present', st[1], 's')}</div>
  {f('Absent (names)', ex.get('absent', ''))}
  <div class="pair">{f('Sign', '', 'm')}{f('Time', '08:00' if example else '', 's')}</div>
 </div>
 <div class="box pm">
  <div class="cap">END OF DAY</div>
  {f('Machines down (which, hours)', ex.get('down', ''))}
  {f('Problems for tomorrow', ex.get('issues', ''))}
  <div class="pair">{f('Sign', '', 'm')}{f('Time', '16:30' if example else '', 's')}</div>
 </div>
 <div class="rules">
  <div>Morning: one line per job{' and stage' if staged else ''}, in the order it should run. Evening: write what was really made, <b>0</b> if it did not run.</div>
  <div>Short or not run: tick <b>Carry over</b> and it goes on tomorrow's sheet first. Work not on the plan: add it on a spare line with <b>+</b>.</div>
  <div>Hand the sheet to Gloria at the end of the day.</div>
 </div>
</div>
</section>'''


CSS = '''
@page { size: A4 landscape; margin: 0; }
* { box-sizing: border-box; }
body { margin: 0; font-family: "DejaVu Sans", Arial, sans-serif; color: #000; }
.page { width: 297mm; height: 210mm; padding: 9mm 9mm 8mm; position: relative; page-break-after: always; overflow: hidden; }
header { display: flex; align-items: baseline; gap: 5mm; }
h1 { font-size: 17pt; margin: 0; letter-spacing: 0.5pt; }
header .sub { font-size: 9pt; color: #333; }
.top { display: flex; align-items: center; gap: 8mm; margin-top: 3mm; padding: 2.5mm 0; border-top: 0.5mm solid #000; border-bottom: 0.5mm solid #000; }
.f { display: flex; align-items: center; font-size: 9pt; gap: 2mm; }
.f label { font-size: 7.5pt; font-weight: bold; text-transform: uppercase; color: #333; white-space: nowrap; }
.tk { display: inline-flex; align-items: center; gap: 1.2mm; margin-right: 2.5mm; white-space: nowrap; font-size: 8.5pt; }
.tk i { display: inline-block; width: 4.5mm; height: 4.5mm; border: 0.3mm solid #000; background: #fff; position: relative; font-style: normal; flex: none; }
.wline { display: inline-block; border-bottom: 0.3mm solid #000; height: 6mm; flex: 1; min-width: 20mm; position: relative; }
.wline.s { flex: none; width: 24mm; } .wline.m { flex: none; width: 42mm; }
em { font-style: italic; color: #1a3aa8; position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: 10pt; }
em.hand { position: absolute; left: 1mm; right: 1mm; bottom: 0.3mm; top: auto; justify-content: flex-start; font-size: 11pt; white-space: nowrap; }
table { width: 100%; border-collapse: collapse; margin-top: 3mm; table-layout: fixed; }
th { font-size: 7pt; font-weight: bold; line-height: 1.15; padding: 1.2mm 0.5mm; border-bottom: 0.5mm solid #000; text-align: center; vertical-align: bottom; }
th small { font-weight: normal; }
tr.band th { font-size: 8pt; letter-spacing: 0.4pt; color: #fff; background: #000; padding: 1.3mm; border: none; }
tr.band th.pm { background: #555; }
th.split, td.split { background: #fff !important; border: none !important; padding: 0; }
td { border-bottom: 0.3mm solid #000; border-left: 0.2mm solid #aaa; padding: 0; height: var(--rowh); position: relative; vertical-align: middle; text-align: center; }
td.no { border-left: none; font-weight: bold; font-size: 12pt; }
td.split + td { border-left: 0.5mm solid #000; }
tbody tr.shade td { background: #efefef; }
td.w em.hand { bottom: 1.5mm; }
td.num em.hand { justify-content: center; }
td.l em.hand { font-size: 10pt; }
.pre { position: absolute; top: 0.8mm; left: 1mm; font-size: 6.5pt; color: #444; }
td.tgc { text-align: left; padding: 0.6mm 1.2mm; }
.tg { display: grid; gap: 0.6mm 1.6mm; align-items: center; }
.tg .tk { margin: 0; font-size: 7pt; gap: 0.9mm; }
.tg .tk i { width: 3.4mm; height: 3.4mm; }
.tg .tk i em { font-size: 8pt; }
td.st .tk { display: flex; margin: 1mm 0; font-size: 8pt; }
td.st .tk i { width: 4.2mm; height: 4.2mm; }
.codes { font-size: 8pt; margin-top: 2mm; }
.codes b { margin-left: 2mm; }
.lower { display: grid; grid-template-columns: 1fr 1fr 0.85fr; gap: 4mm; margin-top: 2.5mm; align-items: start; }
.box { border: 0.3mm solid #000; padding: 0 2mm 2mm; display: flex; flex-direction: column; gap: 2.2mm; }
.box .cap { font-size: 7.5pt; font-weight: bold; letter-spacing: 0.4pt; color: #fff; background: #000; margin: 0 -2mm; padding: 0.8mm 2mm; }
.box.pm .cap { background: #555; }
.pair { display: flex; gap: 4mm; } .pair .f { flex: 1; }
.rules { font-size: 8pt; line-height: 1.45; color: #222; display: flex; flex-direction: column; gap: 1.2mm; }
.example { position: absolute; top: 3mm; left: 50%; transform: translateX(-50%); border: 0.4mm solid #1a3aa8; color: #1a3aa8; font-weight: bold; font-size: 10pt; padding: 0.3mm 4mm; letter-spacing: 2pt; background: #fff; }
'''


def doc(body):
    return '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s</body></html>' % (CSS, body)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for old in os.listdir(OUT):
        os.remove(os.path.join(OUT, old))
    for key, d in DEPTS.items():
        open(os.path.join(OUT, key + ".html"), "w").write(doc(page(d) + page(d, True)))
    open(os.path.join(OUT, "0_all_departments_blank.html"), "w").write(doc("".join(page(d) for d in DEPTS.values())))
