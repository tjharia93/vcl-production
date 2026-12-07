# Capture reader on the ERPNext server

Photo reading moves off vcl-intranet into this app (`production_log/capture_reader/`), so a photo is read
within minutes of upload whether or not that machine is on. Plan, with the reasons:
https://claude.ai/artifact/2ZUxgTZEtsLHdLmt3yvJap

## What runs where

| When | What | Code |
| --- | --- | --- |
| A Daily Production Capture is saved with photos | One read job for that capture, `long` queue | `jobs.on_capture_saved` -> `read_capture_job` |
| Every 5 minutes, 06:00-23:00 EAT | Queues captures still waiting; frees claims stuck in Reading for 15 minutes (last 24 h only) | `jobs.sweep` |
| 22:30 EAT (hourly tick, Nairobi time checked in code) | New lessons into the Note "Capture Reader Lessons"; saves `capture_reader_rules_YYYY-MM-DD.md` | `jobs.nightly_learn` |

`reader.py` and `learn.py` here are the vcl-intranet copies (as in `docs/transitional/capture_reader/reader/`)
with three small changes: the reader name on each reading is set by the caller ("server ..."), dry runs keep what
they read in `LAST_DRY`, and `learn.py`'s Claude call is a function (`propose`) the server can call. What they
read and how is unchanged. `local_erp.LocalErp` serves their ERPNext calls in-process, through the same Server
Script "Capture Reader API" (claim / submit / fail), so the server and vcl-intranet can never read the same
capture twice.

Nothing runs until **Capture Reader Settings > Enabled** is ticked and a Claude API key is saved there.

## Cutover

1. Merge and deploy on Frappe Cloud, then migrate. The build installs `anthropic` (pyproject). Migrate creates
   Capture Reader Settings (unticked) and the service user `capture.reader@vimit.com` with the VCL Production User
   role (`capture_reader/install.py`, from `after_migrate`).
2. Check the scheduler is on: Frappe Cloud site dashboard, or Scheduled Job Log entries for
   `capture_reader.jobs.sweep` within 5 minutes of step 4. No sweep and no lessons run without it; uploads
   still queue reads.
3. Create a key in the Claude Console in its own workspace with a monthly spend limit (start at $50). Paste it
   into Capture Reader Settings > Claude API Key. Never in git or chat.
4. Press **Dry Run (20 captures)**. It reads 20 recent captures that already have approved lines, files nothing,
   and saves `capture_reader_dry_run_....json` (what it read beside what was approved). Compare before going on.
5. At a quiet hour (13:00 EAT, between the upload peaks): stop the reader and learn crons on vcl-intranet, then
   tick Enabled. Watch Last Activity and the Scanned Sheets page through the 16:00 uploads.
6. Turn on the rules attachment of the 10:00 email: `ATTACH_RULES = True` in Server Script "Capture Daily Report"
   once the first `capture_reader_rules_...md` File exists (after the first 22:30 run).
7. Leave vcl-intranet's reader installed but off for two weeks; then remove it and revoke its Claude key and
   Tanuj's ERPNext API key it used.

## Rollback (about two minutes)

Untick Enabled, restart the reader and learn crons on vcl-intranet. A capture the server held in Reading is
freed by vcl-intranet only with `reader.py --capture <name>` (its queue skips captures in Reading), or by the
server's sweep once re-enabled. Nothing needs undoing: readings land in the same table either way.

## Tests

    python3 -m unittest discover -s production_log/capture_reader -p 'test_*.py' -t .

The `learn` tests skip without `anthropic`, `Pillow` and `requests` installed.
