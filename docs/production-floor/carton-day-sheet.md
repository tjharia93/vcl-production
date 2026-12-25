# Carton Day Sheet

The Carton department's daily paper sheet, filled in on a phone. One record per date and shift.

## How it maps to the paper
| Paper | Here |
|---|---|
| 1 People and walk-around | People |
| 2 Machine plan and actuals, page 2 run and stop log | Carton Run: start, stop, restart, finish. Run and stop minutes are worked out |
| 3 Queue count | 08:00 and 15:00 count. Blank stays blank, 0 is a real 0 |
| 4 Breakdowns | Any stop with reason 3, plus faults on idle machines |
| 5, 6 Material and inks issued | Read from Stores Issue. Not typed again |
| 7 Plan for tomorrow | Planned jobs on the next working day's sheet |
| Owner signature | Close the sheet |

## Rules
- Jobs come from submitted, open Job Card Cartons and from submitted `CTN-` Work Orders.
- One running job per workstation and machine number.
- A sheet closes only when every job is finished or marked not run, and every finished job has a count.
- "Copy to the daily record" writes the closed sheet to VCL Daily Production. It updates its own rows and
  never touches a row that came from anywhere else. Test sheets cannot be copied.
- Nothing here moves stock or changes a job card.
- Access: `ROLES` in `carton_sheet.py` and the DocType permissions, both to be changed at the pilot.

## The live stand-in
`python3 scripts/transitional/build_carton_sheet.py <dir>` writes the scripts and DocTypes that run on the live
site before this app is deployed. After deploy and migrate, delete the live Server Scripts and Client Scripts
named `VCL Carton Sheet*`. The migrate takes over the custom DocTypes and keeps their records (tested on a copy).
