# Label machine sheets (draft, 26/12/2026)

One A4 landscape sheet per machine per shift (Propheteer, KDO, slitter rewinder), to replace the Label Department Production Planner.
Same style as the Computer Paper sheets (CP-M1 to CP-COL, v7), whose css this folder copies.
One row = one job on one reel (rewinder: one job at one station); a job letter ties a job's rows together.
Material codes follow the stock item codes (PPW, PPC, PPS, SG). There is no reel ID column: label reels have no batch number in ERPNext.
Stock is held in square metres per material and width, so width x metres run gives the paper used.
ORDER No. takes the sales order number (S) for now, or the job card number (J) once Label job cards are raised again.
PASS separates a second run of the same printed reel from new production, so metres are not counted twice.

Example pages are illustrative: customers, labels and most metres are from December 2026 sheets; order numbers, times, waste, rolls and some materials are made up.
Not yet in the capture reader's instructions.

Rebuild: `python3 gen.py && node render.js` (writes `out/blank.pdf` and `out/example.pdf`).
