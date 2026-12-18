# Builds the Daily Production Sheet (form DPS-1): one A4 landscape page per department per day.
# Left half is filled at the START of the day (the plan), right half at the END of the day (what was made).
# Page 1 blank, page 2 a filled-in example. Then: node render.js
import os

HERE = os.path.dirname(os.path.abspath(__file__))

DEPTS = ["Computer Paper", "Ruling", "Exercise Books", "Carton", "Label", "ETR", "Printing"]
REASONS = [("D", "Machine down"), ("P", "Power cut"), ("M", "Material not ready"), ("S", "Staff short"),
           ("Q", "Quality / rework"), ("C", "Plan changed"), ("O", "Other (write it)")]
ROWS = 8

EXAMPLE = dict(
    date="18 / 12 / 26", dept="Computer Paper", shift="Day", planner="Peter", sup="Charles",
    staff_plan="9", staff_in="8", absent="Nelson", start_time="08:00", end_time="16:30",
    rows=[
        dict(jc="CPT-114", cust="EXPRESS MACHINERY 9½x11 2pt", m="Collator", plan="10", u="ctns", act="10", st="Done"),
        dict(jc="CPT-117", cust="NAIVAS 9½x11 1pt", m="M4", plan="25", u="ctns", act="18", st="Carry", why="D",
             note="M4 cutter jam 11-12:30"),
        dict(jc="CPT-120", cust="VIMIT plain reels", m="M3", plan="60", u="reels", act="60", st="Done"),
        dict(jc="CPT-121", cust="KENOL 2pt continuous", m="M1", plan="15", u="ctns", act="0", st="Carry", why="M",
             note="No 2pt paper, stores Mon"),
    ],
    extra=[dict(jc="CPT-125", cust="NAIVAS rush 1pt", m="M1", act="8", u="ctns", st="Done", note="Urgent, asked by Neema")],
    down="M4 1.5 h (cutter jam)", issues="KENOL needs 2pt paper",
)


def tick(label, on=False):
    return '<span class="tk"><i>%s</i>%s</span>' % ("<em>&#10003;</em>" if on else "", label)


def hand(v=""):
    return '<em class="hand">%s</em>' % v if v else ""


def page(E=None):
    ex = E or {}
    rows = ""
    for n in range(1, ROWS + 1):
        r = ex["rows"][n - 1] if E and n <= len(ex["rows"]) else {}
        if E and not r and n - len(ex["rows"]) - 1 < len(ex["extra"]):
            r = dict(ex["extra"][n - len(ex["rows"]) - 1], new=True)
        no = "+" if r.get("new") else str(n)
        status = tick("Done", r.get("st") == "Done") + tick("Carry over", r.get("st") == "Carry")
        rows += f'''<tr class="{'shade' if n % 2 == 0 else ''}">
<td class="no">{no}</td><td class="w">{hand(r.get('jc', ''))}</td><td class="w l">{hand(r.get('cust', ''))}</td>
<td class="w">{hand(r.get('m', ''))}</td><td class="w num">{hand(r.get('plan', ''))}</td><td class="w">{hand(r.get('u', ''))}</td>
<td class="split"></td>
<td class="w num">{hand(r.get('act', ''))}</td><td class="st">{status}</td><td class="w code">{hand(r.get('why', ''))}</td>
<td class="w l">{hand(r.get('note', ''))}</td></tr>'''
    depts = "".join(tick(d, ex.get("dept") == d) for d in DEPTS)
    codes = " &nbsp; ".join("<b>%s</b> %s" % c for c in REASONS)
    stamp = '<div class="example">EXAMPLE</div>' if E else ""

    def f(label, v="", w=""):
        return f'<div class="f"><label>{label}</label><span class="wline {w}">{hand(v)}</span></div>'

    return f'''<section class="page">
{stamp}
<header><h1>DAILY PRODUCTION SHEET</h1><span class="sub">Vimit Converters Ltd &nbsp;·&nbsp; one sheet per department per day &nbsp;·&nbsp; form DPS-1</span></header>
<div class="top">
 <div class="f"><label>Date</label><span class="wline s">{hand(ex.get('date', ''))}</span></div>
 <div class="f"><label>Shift</label>{tick('Day', ex.get('shift') == 'Day')}{tick('Night')}</div>
 <div class="f depts"><label>Department</label>{depts}</div>
</div>
<table>
<colgroup><col style="width:8mm"><col style="width:24mm"><col style="width:64mm"><col style="width:22mm"><col style="width:20mm"><col style="width:16mm">
<col style="width:2.5mm"><col style="width:18mm"><col style="width:24mm"><col style="width:14mm"><col></colgroup>
<thead>
<tr class="band"><th colspan="6" class="am">START OF DAY &nbsp;·&nbsp; the plan &nbsp;·&nbsp; planner, before work starts</th><th class="split"></th>
<th colspan="4" class="pm">END OF DAY &nbsp;·&nbsp; what was made &nbsp;·&nbsp; supervisor, at close</th></tr>
<tr><th>No.</th><th>JOB CARD No.</th><th>CUSTOMER &nbsp;/&nbsp; JOB</th><th>MACHINE</th><th>PLANNED<br>TODAY</th><th>UNIT<br><small>ctns, reels, pcs</small></th><th class="split"></th>
<th>ACTUAL<br>MADE</th><th>JOB IS</th><th>REASON<br><small>if short</small></th><th>WHAT HAPPENED</th></tr>
</thead><tbody>{rows}</tbody></table>
<div class="codes"><b>REASON CODES</b> &nbsp; {codes}</div>
<div class="lower">
 <div class="box am">
  <div class="cap">START OF DAY</div>
  <div class="pair">{f('Staff planned', ex.get('staff_plan', ''), 's')}{f('Staff present', ex.get('staff_in', ''), 's')}</div>
  {f('Absent (names)', ex.get('absent', ''))}
  <div class="pair">{f('Planned by', ex.get('planner', ''), 'm')}{f('Time', ex.get('start_time', ''), 's')}</div>
 </div>
 <div class="box pm">
  <div class="cap">END OF DAY</div>
  {f('Machines down (which, hours)', ex.get('down', ''))}
  {f('Problems for tomorrow', ex.get('issues', ''))}
  <div class="pair">{f('Supervisor', ex.get('sup', ''), 'm')}{f('Time', ex.get('end_time', ''), 's')}</div>
 </div>
 <div class="rules">
  <div>Morning: one line per job, in the order it should run. Evening: write what was really made, <b>0</b> if the job did not run.</div>
  <div>Short or not run: tick <b>Carry over</b> and it goes on tomorrow's sheet first. A job not on the plan: add it on a spare line with <b>+</b>.</div>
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
h1 { font-size: 18pt; margin: 0; letter-spacing: 0.5pt; }
header .sub { font-size: 9pt; color: #333; }
.top { display: flex; align-items: center; gap: 7mm; margin-top: 3mm; padding: 2.5mm 0; border-top: 0.5mm solid #000; border-bottom: 0.5mm solid #000; }
.f { display: flex; align-items: center; font-size: 9pt; gap: 2mm; }
.f label { font-size: 7.5pt; font-weight: bold; text-transform: uppercase; color: #333; white-space: nowrap; }
.depts .tk { margin-right: 3mm; }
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
td { border-bottom: 0.3mm solid #000; border-left: 0.2mm solid #aaa; padding: 0; height: 12.5mm; position: relative; vertical-align: middle; text-align: center; }
td.no { border-left: none; font-weight: bold; font-size: 12pt; }
td.split + td { border-left: 0.5mm solid #000; }
tbody tr.shade td { background: #efefef; }
td.w em.hand { bottom: 1.5mm; }
td.num em.hand, td.code em.hand { justify-content: center; }
td.l em.hand { font-size: 10pt; }
td.unit, td.st { text-align: left; padding-left: 1.5mm; }
td.unit .tk, td.st .tk { display: flex; margin: 0.5mm 0; font-size: 7.5pt; }
td.unit .tk i, td.st .tk i { width: 3.6mm; height: 3.6mm; }
td.st .tk i { width: 4.2mm; height: 4.2mm; } td.st .tk { margin: 1mm 0; font-size: 8pt; }
.lower { display: grid; grid-template-columns: 1fr 1fr 0.85fr; gap: 4mm; margin-top: 2.5mm; align-items: start; }
.codes { font-size: 8pt; margin-top: 2mm; }
.codes b { margin-left: 2mm; }
.box { border: 0.3mm solid #000; padding: 0 2mm 2mm; display: flex; flex-direction: column; gap: 2.2mm; }
.box .cap { font-size: 7.5pt; font-weight: bold; letter-spacing: 0.4pt; color: #fff; background: #000; margin: 0 -2mm; padding: 0.8mm 2mm; }
.box.pm .cap { background: #555; }
.pair { display: flex; gap: 4mm; } .pair .f { flex: 1; }
.rules { font-size: 8pt; line-height: 1.45; color: #222; display: flex; flex-direction: column; gap: 1.2mm; }
.example { position: absolute; top: 3mm; left: 50%; transform: translateX(-50%); border: 0.4mm solid #1a3aa8; color: #1a3aa8; font-weight: bold; font-size: 10pt; padding: 0.3mm 4mm; letter-spacing: 2pt; background: #fff; }
'''

if __name__ == "__main__":
    html = '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s%s</body></html>' % (
        CSS, page(), page(EXAMPLE))
    open(os.path.join(HERE, "daily_production_sheet.html"), "w").write(html)
