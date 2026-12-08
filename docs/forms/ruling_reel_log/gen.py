# builds ruling_sheet.html
def boxes(n, cls="b"):
    return '<span class="digits">' + ''.join('<i class="%s"></i>' % cls for _ in range(n)) + '</span>'
def tick(label):
    return '<span class="tk"><i></i>%s</span>' % label

OPS = ["Daniel", "Boniface", "Lamisi", "Mwololo", "Samuel", "Dennis", "Musau"]

def row(n, ex=None):
    ex = ex or {}
    def v(k, default=""):
        return ex.get(k, default)
    def dbox(k, n_):
        val = v(k)
        cells = [""] * n_
        if val:
            s = str(val).rjust(n_)
            cells = list(s)
        return '<span class="digits">' + ''.join('<i class="b">%s</i>' % (c.strip() and '<em>%s</em>' % c or '') for c in cells) + '</span>'
    def tk(label, key):
        on = v(key)
        return '<span class="tk"><i>%s</i>%s</span>' % ('<em>&#10003;</em>' if on else '', label)
    def tbox(key):
        t = v(key)
        if t:
            h, m = t.split(":")
            return '<span class="digits">' + ''.join('<i class="b"><em>%s</em></i>' % c for c in h.rjust(2)) + '<b class="colon">:</b>' + ''.join('<i class="b"><em>%s</em></i>' % c for c in m) + '</span>'
        return '<span class="digits">' + '<i class="b"></i>' * 2 + '<b class="colon">:</b>' + '<i class="b"></i>' * 2 + '</span>'
    return f'''<tr class="{'odd' if n % 2 else 'even'}">
<td class="no">{n}</td>
<td class="reel">{dbox('reel', 4)}<div class="sub">{tk('Carried over', 'carried')}</div></td>
<td class="time">{tbox('start')}<div class="sub lbl">start</div></td>
<td class="time">{tbox('end')}<div class="sub lbl">end</div></td>
<td class="paper">{tk('NP', 'np')} {tk('BP', 'bp')}<div class="sub">gsm&nbsp;{dbox('gsm', 2)}&nbsp;{tk('.5', 'half')}</div></td>
<td class="opt">{tk('61', 'w61')}<div class="sub">{tk('', 'wother')}<span class="line">{v('wtext')}</span></div></td>
<td class="opt">{tk('86', 'c86')} {tk('67', 'c67')}<div class="sub">{tk('', 'cother')}<span class="line">{v('ctext')}</span></div></td>
<td class="out">{tk('A4 SL', 'a4sl')} {tk('A4 SQ', 'a4sq')}<div class="sub">{tk('A5', 'a5')} {tk('Other', 'oother')}<span class="line">{v('otext')}</span></div></td>
<td class="w">{dbox('sw', 3)}</td>
<td class="w">{dbox('ew', 3)}<div class="sub">{tk('Reel finished', 'fin')}</div></td>
<td class="w">{dbox('reams', 2)}</td>
<td class="w">{dbox('bal', 3)}</td>
<td class="cm"><span class="hand">{v('cm')}</span></td>
<td class="no">{n}</td>
</tr>'''

def page(example=False):
    ex_rows = {}
    if example:
        ex_rows = {
            1: dict(reel="1035", carried=1, start="7:30", end="9:10", np=1, gsm="45", w61=1, c86=1, a4sl=1, sw="", ew="", fin=1, reams="16", bal="339"),
            2: dict(reel="1107", start="9:25", end="11:50", np=1, gsm="45", w61=1, c86=1, a4sl=1, sw="370", ew="", fin=1, reams="28", bal="288"),
            3: dict(reel="831", start="12:05", end="14:20", np=1, gsm="42", half=1, w61=1, c86=1, a4sl=1, sw="354", ew="", fin=1, reams="28", bal="40"),
            4: dict(reel="853", start="14:35", end="17:00", np=1, gsm="45", w61=1, c86=1, a4sl=1, sw="366", ew="148", reams="17", bal="5", cm="Reel left on machine"),
        }
    rows = "".join(row(i, ex_rows.get(i)) for i in range(1, 9))
    date = ('<span class="digits">' + ''.join('<i class="b"><em>%s</em></i>' % c for c in "07") + '<b class="colon">/</b>' + ''.join('<i class="b"><em>%s</em></i>' % c for c in "12") + '<b class="colon">/</b>' + ''.join('<i class="b"><em>%s</em></i>' % c for c in "26") + '</span>') if example else (boxes(2) + '<b class="colon">/</b>' + boxes(2) + '<b class="colon">/</b>' + boxes(2))
    def htk(label, on=False):
        return '<span class="tk big"><i>%s</i>%s</span>' % ('<em>&#10003;</em>' if on else '', label)
    shift = htk("Day", example) + htk("Night")
    mach = "".join(htk(m, example and m == "R-01") for m in ["R-01", "R-02", "R-03", "R-04"])
    ops = "".join(htk(o, example and o == "Mwololo") for o in OPS) + htk("Other:") + '<span class="line long"></span>'
    SHEET = ('<span class="digits"><i class="b"><em>1</em></i></span> of <span class="digits"><i class="b"><em>1</em></i></span>') if example else (boxes(1) + ' of ' + boxes(1))
    stamp = '<div class="example">FILLED-IN EXAMPLE</div>' if example else ''
    return f'''<section class="page">
<i class="fid tl"></i><i class="fid tr"></i><i class="fid bl"></i><i class="fid br"></i>
{stamp}
<header>
 <div class="title"><b>Vimit Converters Ltd</b> &nbsp;·&nbsp; Ruling &mdash; Reel Log <span class="code">RUL-2</span></div>
 <div class="rule">ONE SHEET PER MACHINE PER SHIFT &nbsp;·&nbsp; ONE ROW PER REEL &nbsp;·&nbsp; ONE DIGIT PER BOX &nbsp;·&nbsp; NO DITTO MARKS</div>
</header>
<div class="head">
 <div class="cell"><span class="hl">Date</span>{date}</div>
 <div class="cell"><span class="hl">Shift</span>{shift}</div>
 <div class="cell"><span class="hl">Machine</span>{mach}</div>
 <div class="cell"><span class="hl">Sheet</span>{SHEET}</div>
</div>
<div class="head"><div class="cell wide"><span class="hl">Operator</span>{ops}</div></div>
<table><colgroup><col class="c-no"><col class="c-reel"><col class="c-time"><col class="c-time"><col class="c-paper"><col class="c-opt"><col class="c-cut"><col class="c-out"><col class="c-w3"><col class="c-ew"><col class="c-w2"><col class="c-w3"><col class="c-cm"><col class="c-no"></colgroup>
<thead><tr>
<th class="no">Row</th>
<th>REEL No.<small>last digits on the reel label</small></th>
<th>START<small>time</small></th>
<th>END<small>time</small></th>
<th>PAPER<small>tick one + gsm</small></th>
<th>REEL WIDTH<small>cm</small></th>
<th>CUT SIZE<small>cm</small></th>
<th>OUTPUT</th>
<th>START WEIGHT<small>kg</small></th>
<th>END WEIGHT<small>kg left on reel</small></th>
<th>FULL REAMS<small>500 sheets</small></th>
<th>BALANCE<small>loose sheets 0&ndash;499</small></th>
<th>NOTES</th>
<th class="no">Row</th>
</tr></thead>
<tbody>{rows}</tbody>
</table>
<div class="foot">
 <div class="box"><b>Breakdowns</b> &nbsp;time / row / what happened / action<div class="lines"><span></span><span></span></div></div>
 <div class="box qc"><b>QC</b> {tick('Colour')} {tick('Registration')} {tick('Cut size')}<div>Ink issued {boxes(2)} kg</div></div>
 <div class="box sig"><b>Operator sign</b><div class="lines"><span></span></div></div>
 <div class="box sig"><b>Supervisor sign</b><div class="lines"><span></span></div></div>
</div>
<div class="fine">Carried over = the reel was already on the machine from the last shift: still write its number, leave START WEIGHT empty. &nbsp; Reel finished = nothing left: tick it and leave END WEIGHT empty. &nbsp; Reel not finished = weigh it and write END WEIGHT. &nbsp; 500 or more loose sheets = add a ream. &nbsp; Wrong digit: cross out all the boxes of that value and write it again in NOTES. &nbsp; New operator during the shift = start a new sheet.</div>
</section>'''

css = open(__import__('os').path.join(__import__('os').path.dirname(__file__), 'style.css')).read()
html = f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}</style></head><body>{page()}{page(True)}</body></html>'
open(__import__('os').path.join(__import__('os').path.dirname(__file__), 'ruling_sheet.html'), 'w').write(html)
