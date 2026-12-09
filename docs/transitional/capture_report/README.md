# Daily production capture report (10:00 EAT)

One Server Script body, `daily_capture_report.server_script.py`, installed on the live site twice:

| Live record | Type | Setting | `MODE` |
|---|---|---|---|
| `Capture Daily Report` | Scheduler Event | Cron `0 10 * * *` (site time zone Africa/Nairobi) | `scheduler` |
| `Capture Daily Report Preview` | API | `api_method` = `capture_daily_report` | `api` |

The preview returns the report as JSON (`subject`, `html`, `missing`, `counts`, `pending_total`) without
sending: `/api/method/capture_daily_report`. Add `today=YYYY-MM-DD` to see another day's report, and
`send=1` to email it now.

## What it reports
The report day is the last working day before today (Mon to Sat; a Sunday only when something was
uploaded for it), so Monday's report covers Saturday.
- Not uploaded: areas of the `/capture` page's `REPORTING` list with no Daily Production Capture for
  the report day (station `Offset · Miller` counts as area `Offset`, the same rule as that page), and
  uploaded sheets the reader has not read yet.
- By area: sheets per shift and the reading lines Approved / Pending / Rejected / Duplicate. Lines are
  counted by their `production_date` (the capture date when empty).
- Waiting for approval: every Pending line, all days, by production day and area.
- Overrides since the last report (yesterday 10:00 to today 10:00 by `approved_on`): approvals that
  posted despite short stock (covers on inserts, folds on folding, inputs on packing) with an automatic
  top-up. A reading counts when its `result` starts with `OVERRIDE:` (the approval writes that); the
  text after it is shown. If the `override` / `override_note` custom fields are added later, add them
  to the `fields` list in `load()` and they are used too.
- Production read from the sheets: every non-rejected line of the day by area, station and shift, as
  the reader summarised it, marked approved (with the Stock Entry it posted), pending, or already
  posted from the iPad.
- A grid of uploads per area for the last six working days.

It only reads. Recipients are `RECIPIENTS` at the top of the script.

Installed live on 2026-12-07 (07:03 EAT test email sent); first scheduled run 2026-12-08 10:00 EAT.

## Optional attachment: the reading rules
`ATTACH_RULES = False` for now. Set it to `True` (in the Scheduler Event copy) once the reader uploads
its rule set as a File named `capture_reader_rules...` (e.g. `capture_reader_rules_2026-12-07.md`, one per
nightly `learn.py` run, with what changed overnight at the top). The newest such File is attached by
its id; no file content is read by the script.

## Changing it
Edit the file here, run the tests, then paste the body into both live records (set `MODE = "api"` in
the preview). The tests run the body against a fake `frappe` and through RestrictedPython, which
refuses things `safe_exec` refuses (imports, `x[k] += 1`, names starting with `_`), and check
for the ones that only failed live: `a, b = f()`, `strftime`, `reversed`, `**kwargs`:

    pip install RestrictedPython
    python3 -m unittest docs/transitional/capture_report/test_daily_capture_report.py

Retire both records when the capture flow moves into the app.
