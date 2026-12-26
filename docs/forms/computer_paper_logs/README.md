# Computer Paper machine sheets (draft, 26/12/2026)

One A4 landscape sheet per machine per shift, to replace the hand-ruled books of M1, M3, M4, Roland and the Collator.
Styled on the ruling reel log in use on the floor (RUL-3): digit boxes for numbers, tick boxes (the operator name is written by hand), and a letter that ties rows
together. Here the letter is the job; one row = one reel of paper loaded (M3: one reel made; Collator: one job), 10 rows.
Reel ID = yy-xxxx: the year and the last 4 digits of the batch number (VCL-RL-2026-01535 is 26-1535).
The year is needed because the reel counter restarts each January. Four digits cover 9,999 reels a year. A carried-over reel is written again with its kg left as kg in.
Same columns in the same order on every sheet; only the last output columns change by machine.
On M4 the cartons go on the first row of the job only, so they are not counted twice. M1's "2000 x 5" is sheets per lot x lots.
The Collator's GSM, reel ID and kg boxes are greyed out: its book does not record them.

Example pages are illustrative: based on December 2026 book pages, with some job card numbers, kg and times made up.
The capture reader's instructions (`production_log/capture_reader/reader.py`) describe these forms: one line per job letter,
with the reels loaded listed in its details. Not yet tried on a real filled-in sheet.

Rebuild: `python3 gen.py && node render.js` (writes `out/blank.pdf` and `out/example.pdf`).
