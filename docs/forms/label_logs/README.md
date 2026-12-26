# Label daily log (26/12/2026)

One A4 landscape sheet per machine per shift (Propheteer, KDO, slitter rewinder), to replace the Label Department Production Planner.
Same style as the Computer Paper sheets (CP-M1 to CP-COL, v7), whose css this folder copies.
One row = one job on one reel (rewinder: one job at one station); a job letter ties a job's rows together.
Material codes follow the stock item codes (PPW, PPC, PPS, SG). There is no reel ID column: label reels have no batch number in ERPNext.
Stock is held in square metres per material and width, so width x metres run gives the paper used.
Customer and label name identify the job. ORDER No. is filled only when there is a number: S for a sales order, J for a job card (most label work had neither in December 2026).
PASS separates a second run of the same printed reel from new production, so metres are not counted twice.

Example pages are illustrative: customers, labels and most metres are from December 2026 sheets; order numbers, times, waste, rolls and some materials are made up.
The capture reader's instructions (`production_log/capture_reader/reader.py`) describe these forms: one line per job letter.
Press lines count metres of the first pass only; rewinder lines count labels. Not yet tried on a real filled-in sheet.

Rebuild: `python3 gen.py && node render.js` (writes `out/blank.pdf` and `out/example.pdf`).
