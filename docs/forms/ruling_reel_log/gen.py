# Builds ruling_sheet.html (page 1 blank form, page 2 filled-in example). Then: node render.js
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OPS = ["Daniel", "Boniface", "Lamisi", "Mwololo", "Samuel", "Dennis", "Musau"]
ROWS = 6


def boxes(n, val=""):
    """n digit boxes, the value (if any) filled from the right."""
    cells = list(str(val).rjust(n)) if val else [""] * n
    return '<span class="digits">' + "".join('<i class="b">%s</i>' % ('<em>%s</em>' % c if c.strip() else "") for c in cells) + "</span>"


def time_boxes(val=""):
    h, m = val.split(":") if val else ("", "")
    return '<span class="digits">%s<b class="colon">:</b>%s</span>' % (boxes(2, h), boxes(2, m))


def letters(val=""):
    return boxes(2, val)


def gsm_boxes(val=""):
    a, _, b = val.partition(".")
    return '<span class="digits">%s<b class="dot">.</b>%s</span>' % (boxes(2, a), boxes(1, b))


def out_boxes(val=""):
    size, _, rul = val.partition(" ")
    return '<span class="digits">%s<b class="gap"></b>%s</span>' % (boxes(2, size), boxes(2, rul))


def tick(label, on=False):
    return '<span class="tk"><i>%s</i>%s</span>' % ("<em>&#10003;</em>" if on else "", label)


def row(n, ex):
    g = ex.get
    return f'''<tr class="{'shade' if n % 2 == 0 else ''}">
<td class="no">{n}</td>
<td>{boxes(4, g('reel', ''))}</td>
<td class="tickcell">{tick('', g('carried'))}</td>
<td class="time-c">{time_boxes(g('start', ''))}</td>
<td class="time-c">{time_boxes(g('end', ''))}</td>
<td>{letters(g('paper', ''))}</td>
<td>{gsm_boxes(g('gsm', ''))}</td>
<td>{boxes(2, g('cut', ''))}</td>
<td>{boxes(2, g('width', ''))}</td>
<td>{out_boxes(g('out', ''))}</td>
<td>{boxes(3, g('sw', ''))}</td>
<td>{boxes(3, g('ew', ''))}</td>
<td class="tickcell">{tick('', g('fin'))}</td>
<td>{boxes(2, g('reams', ''))}</td>
<td>{boxes(3, g('bal', ''))}</td>
</tr>'''


def page(example=False):
    ex = {}
    if example:
        ex = {
            1: dict(reel="1035", out="A4 SL", paper="NP", gsm="45.0", cut="86", width="61", carried=1, start="7:30", end="9:10", fin=1, reams="16", bal="339"),
            2: dict(reel="1107", out="A4 SL", paper="NP", gsm="45.0", cut="86", width="61", start="9:25", end="11:50", sw="370", fin=1, reams="28", bal="288"),
            3: dict(reel="831", out="A4 SL", paper="NP", gsm="42.5", cut="86", width="61", start="12:05", end="14:20", sw="354", fin=1, reams="28", bal="40"),
            4: dict(reel="853", out="A5 SQ", paper="BP", gsm="50.0", cut="67", width="61", start="14:35", end="17:00", sw="366", ew="148", reams="17", bal="5"),
        }
    E = example
    rows = "".join(row(i, ex.get(i, {})) for i in range(1, ROWS + 1))
    date = '<span class="digits">%s<b class="colon">/</b>%s<b class="colon">/</b>%s</span>' % (
        boxes(2, "07" if E else ""), boxes(2, "12" if E else ""), boxes(2, "26" if E else ""))
    stamp = '<div class="example">EXAMPLE</div>' if E else ""
    return f'''<section class="page">
<i class="fid tl"></i><i class="fid tr"></i><i class="fid bl"></i><i class="fid br"></i>
{stamp}
<header><h1>RULING REEL LOG</h1><span class="sub">Vimit Converters Ltd &nbsp;·&nbsp; one sheet per machine per shift &nbsp;·&nbsp; form RUL-2</span></header>

<div class="grid">
 <div class="f"><label>Date</label>{date}</div>
 <div class="f"><label>Shift</label>{tick('Day', E)}{tick('Night')}</div>
 <div class="f"><label>Machine</label>{''.join(tick(m, E and m == 'R-01') for m in ['R-01', 'R-02', 'R-03', 'R-04'])}</div>
 <div class="f s4"><label>Operator</label>{''.join(tick(o, E and o == 'Mwololo') for o in OPS)}{tick('Other')}<span class="line"></span></div>
</div>

<table>
<colgroup><col class="c-no"><col class="c-reel"><col class="c-tick"><col class="c-time"><col class="c-time"><col class="c-paper"><col class="c-gsm"><col class="c-cm"><col class="c-cm"><col class="c-out"><col class="c-kg"><col class="c-kg"><col class="c-tick"><col class="c-reams"><col class="c-bal"></colgroup>
<thead><tr>
<th class="no"></th>
<th>REEL No.</th>
<th>CARRIED<br>OVER</th>
<th>START<br><small>time</small></th>
<th>END<br><small>time</small></th>
<th>PAPER<br><small>NP / BP</small></th>
<th>GSM</th>
<th>CUT<br>SIZE <small>cm</small></th>
<th>REEL<br>WIDTH <small>cm</small></th>
<th>OUTPUT<br><small>A4 SL</small></th>
<th>START<br>WEIGHT <small>kg</small></th>
<th>END<br>WEIGHT <small>kg</small></th>
<th>REEL<br>FINISHED</th>
<th>FULL<br>REAMS</th>
<th>LOOSE<br>SHEETS</th>
</tr></thead>
<tbody>{rows}</tbody>
</table>

<div class="rules">
 <div><b>Carried over</b> &rarr; still write the reel number. Leave start weight empty.</div>
 <div><b>Reel finished</b> &rarr; tick it. Leave end weight empty. &nbsp; Not finished &rarr; weigh it, write end weight.</div>
 <div><b>Loose sheets</b> are under 500. &nbsp; One digit per box. &nbsp; No ditto marks.</div>
</div>

<div class="foot">
 <div class="box big"><label>Notes / breakdowns (write the row number)</label></div>
 <div class="box"><label>Operator sign</label></div>
 <div class="box"><label>Supervisor sign</label></div>
</div>
</section>'''


css = open(os.path.join(HERE, "style.css")).read()
html = '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>%s%s</body></html>' % (css, page(), page(True))
open(os.path.join(HERE, "ruling_sheet.html"), "w").write(html)
