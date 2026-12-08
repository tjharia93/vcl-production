# Ruling — Reel Log (RUL-2)

Printed A4 landscape form for the ruling machines, replacing the "Daily Production Log (Ruling Department)" sheet.
Page 1 is the blank form, page 2 a filled-in example to pin up beside the machines.

Why each part is there (review of 89 held ruling lines, 08/12/2026):
- REEL No. column with digit boxes: reel numbers were written in Comments or the End Weight column and read by order ("818 or 816"); 44 lines had none.
- Carried over tick: carried-over reels were written BL/BAL with no number, so no paper could be issued.
- Digit boxes for weights, reams and loose sheets (under 500): "54 or 534", balances over 500.
- Machine and operator ticked once in the header (one sheet per machine per shift): operator spellings and ditto marks. Paper, GSM, cut size, reel width and output stay per row (they change reel to reel), in boxes; sizes labelled cm: 86 cm filed as 860 mm.
- Six numbered rows, every other row shaded, no notes column (notes go in the box below with the row number): right-hand columns were read a row off.
- No end weight (operators rarely weigh the reel off; approval works paper used out from reams + loose sheets). REEL AT END is Finished / Left on, so a blank is never read as "not finished".
- Start/end diameter dropped (they were written as 1000 or 1249 on every reel).
- Corner squares help straighten the photo. QC/ink boxes and start/end diameter dropped.

The reader's prompt (`production_log/capture_reader/reader.py`, SYSTEM, ruling) describes both the old and the new form.

Rebuild: `python3 gen.py && node render.js` (Playwright Chromium) writes `ruling_sheet.html`, `ruling_sheet.pdf`, `p1.png`, `p2.png`.
