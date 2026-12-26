# ETR daily log (layout accepted by Tanuj, 26/12/2026)

One A4 landscape sheet per shift for the ETR slitter (form ETR-1), to replace the hand-ruled two-page book. Same style as
the Computer Paper sheets (`computer_paper_logs`, PR 86): digit boxes, a job letter, one row per reel loaded, 10 rows.
It replaces the earlier ETR-1 prototype (one row per run, carton weight, no reel).

- Output is full cartons, rolls per carton and loose rolls, on the first row of the job only, so the total in rolls can be worked out.
- Job card No. is the number M3 writes for the printed reel (JC-174), so printing and slitting of one job can be matched.
- Reel ID is yy-xxxxx. Thermal paper items have no batch numbers in ERPNext yet, so most reels have no label; a reel printed on
  M3 takes its M3 reel No. in the number boxes with the year boxes empty.
- The example page is illustrative: 18 December 2026 book lines, with reel weights, reel split and loose rolls made up.

The capture reader's instructions (`production_log/capture_reader/reader.py`) describe this form: one line per job letter,
with the reels listed in its details. Not yet tried on a real filled-in sheet.

Rebuild: `python3 gen.py && node render.js` (writes `out/blank.pdf` and `out/example.pdf`).
