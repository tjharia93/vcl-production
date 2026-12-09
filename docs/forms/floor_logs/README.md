# Machine-wise floor logs (prototypes, 08/12/2026)

Carton (CTN-C corrugation: reels in / board out; CTN-P pasting: sheets in / boards out; CTN-K converting: pieces in / good out), Label (LBL-P press: substrate metres in / master reels out; LBL-S rewinding: master reel in / rolls out) and ETR (ETR-1) production logs in the same style as the ruling RUL-2 form:
one sheet per machine per shift, six numbered rows, digit boxes, job card number boxes with the prefix printed,
"Job at end: Done / Continues" ticks. Page 1 blank, page 2 filled-in example.

Today Carton and Label only have the department "Production Planner" (planned vs actual per stage, actuals mostly blank);
ETR is written in a machine book across a two-page spread. These logs would sit beside the planner, not replace it.
Not yet in the reader's instructions: add them once the layout is agreed.

Rebuild: `python3 gen.py && node render.js`.
