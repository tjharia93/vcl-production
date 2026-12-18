# Daily Production Sheet (form DPS-1), one per department (18/12/2026)

One A4 landscape page per department per day. Left half filled at the start of the day by the planner (job,
machine or stage ticked, planned quantity, unit ticked, in running order); right half at the end of the day by
the supervisor (actual made, Done / Carry over, reason code if short, what happened). Below: staff planned and
present, machines down, problems for tomorrow, sign and time for each half.

Versions: Computer Paper (M1-M4, Roland, Collator 1/2), Ruling (R-01 to R-04), Exercise Books (Folding, Inserts,
Packing), Carton (7 stages, 7 rows), Label (Propheteer, KDO 02/03, Rewinding), ETR (written paper gsm and length),
Printing (Solna, Miller, Kord). Each PDF: blank page + filled example. `0_all_departments_blank.pdf` = all 7 blanks.

Rebuild: `python3 gen.py && node render.js` (writes to `out/`).
