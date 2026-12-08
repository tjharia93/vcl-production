# Ruling — Reel Log (RUL-2)

Printed A4 landscape form for the ruling machines, replacing the "Daily Production Log (Ruling Department)" sheet.
Page 1 is the blank form, page 2 a filled-in example to pin up beside the machines.

Why each part is there (review of 89 held ruling lines, 08/12/2026):
- REEL No. column with digit boxes: reel numbers were written in Comments or the End Weight column and read by order ("818 or 816"); 44 lines had none.
- Carried over tick: carried-over reels were written BL/BAL with no number, so no paper could be issued.
- Digit boxes for weights, reams and balance; balance labelled 0-499: "54 or 534", balances over 500.
- Machine and operator ticked once in the header (one sheet per machine per shift): operator spellings and ditto marks.
- Reel width and cut size ticks, printed in cm: 86 cm filed as 860 mm.
- Row numbers at both ends, heavy row lines, every other row shaded: right-hand columns were read a row off.
- Reel finished tick and END WEIGHT = kg left on reel: end weight was never filled in.
- Start/end diameter dropped (they were written as 1000 or 1249 on every reel).
- Corner squares help straighten the photo.

The reader's prompt (`production_log/capture_reader/reader.py`, SYSTEM, ruling) describes both the old and the new form.

Rebuild: `python3 gen.py && node render.js` (Playwright Chromium) writes `ruling_sheet.html`, `ruling_sheet.pdf`, `p1.png`, `p2.png`.
