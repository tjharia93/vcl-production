#!/usr/bin/env python3
"""Nightly: learn from what the checkers corrected on Scanned Sheets.

Reads the edits and rejections people made to VCL Capture Reading lines since the last run (Version history), asks
Claude which of them show a rule worth teaching the reader, and adds those rules to the ERPNext Note
"Capture Reader Lessons". reader.py puts every line of that Note into its cached instructions, so the next photos are
read with them. Delete a line in the Note to drop a lesson; nothing else needs changing.

  learn.py                  learn from everything since the last run, add the lessons
  learn.py --dry-run        print what it would add, change nothing
  learn.py --since 2026-12-01   start from this date instead of the last run

Cron on vcl-intranet: 30 22 * * * (after the reader's last run of the day). Log: learn.log. Source:
C:\\Second_Brain\\scratch\\capture-reader\\reader\\learn.py
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys

import anthropic

HERE = os.path.dirname(os.path.abspath(__file__))
try:  # inside the production_log app (the server's nightly job)
    from production_log.capture_reader import reader as R
except ImportError:  # run as a script beside reader.py
    sys.path.insert(0, HERE)
    import reader as R  # noqa: E402

MODEL = os.environ.get("CAPTURE_LEARN_MODEL", "claude-sonnet-5-5")
STATE = os.path.join(HERE, "learn_state.json")
NOTE_TITLE = "Capture Reader Lessons"
MAX_LESSONS = int(os.environ.get("CAPTURE_LEARN_MAX", "40"))  # the Note is read with every photo; keep it short
MAX_NEW = 6
SKIP = {"_y", "_turn", "text", "details"}
HEADER = ("<p><strong>Rules the capture reader learned from the checkers' corrections on Scanned Sheets.</strong> "
          "Added each night by learn.py on vcl-intranet; the reader follows every line below with each photo it reads. "
          "Delete a line to drop that rule. Lines you write here yourself are followed too.</p>")
# what reader.py already does in code, so no lesson is needed for it
IN_CODE = ("ruling cut size and reel width written in cm are turned into mm; customers are matched to the ERPNext customer list "
           "(also close spellings); the machine is taken from the area chosen in the app when it names one; folding and inserting "
           "lines take the page owner's name; Vimit's own jobs are filed under VIMIT LTD; exact duplicates of posted lines are set aside; "
           "a ruling line with BL / BAL (carried-over reel) and no reel number gets the reel of the run before it when approved, so the "
           "reader must leave that reel empty")

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["summary", "lessons"], "properties": {
    "summary": {"type": "string"},
    "lessons": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                           "required": ["rule", "applies_to", "times_seen", "example"],
                                           "properties": {"rule": {"type": "string"}, "applies_to": {"type": "string"},
                                                          "times_seen": {"type": "string"}, "example": {"type": "string"}}}}}}

SYSTEM = """You improve the instructions of an automatic reader of hand-written production sheets at Vimit Converters Ltd (Nairobi, a paper converter). The reader turns each photo into lines; a checker compares each line with the photo, corrects it and approves it, or rejects it. You are given the corrections and rejections of one period and the lessons the reader already follows.

Write a lesson only when the corrections show something the reader will meet again and can act on from the photo:
- the same kind of correction on two or more lines (the same field changed the same way), or one correction that states a clear rule of how a sheet is written (a column that means something else, a unit, an abbreviation, a person's usual spelling, which machine a person works);
- never a one-off misread digit or a guess about a single line;
- never something already done in code (listed in the request) or already covered by an existing lesson;
- never a rule that contradicts what the sheet itself says or the reader's instructions (given in the request);
- never a rule that makes the reader fill a field with a guess. A lesson may say what a written word, code or column means, or which fixed value a kind of line always has (a stage column that is one machine, a product only one customer buys), but not "do not leave it empty" for values that are simply not written.

Each lesson is one short instruction to the reader, in plain words, naming the area or kind of line it applies to and the field, e.g. "Ruling sheets: the operator written 'Bone' or 'Bonne' is Bonnie." Use the corrected value as the right one: the checker looked at the photo. Rejected lines with no reason are often lines already filed from an earlier photo, not reading mistakes; only learn from them when the same thing is rejected again and again for a reason you can see. Return at most %d lessons, best first, and an empty list when nothing qualifies. summary: one or two sentences on what the corrections showed.""" % MAX_NEW


def log(*a):
    print(dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def get_note(erp):
    rows = erp.rows("Note", ["name", "content"], [["title", "=", NOTE_TITLE]], 1)
    return rows[0] if rows else None


def lessons_in(content):
    """The lesson lines of the Note: every paragraph or list item except the header."""
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", content or "")
    out = []
    for line in html.unescape(re.sub(r"<[^>]+>", "", text)).split("\n"):
        line = line.strip(" \t•-")
        if line and not line.startswith("Rules the capture reader learned"):
            out.append(line)
    return out


def corrections(erp, since):
    """What was read and what the checker made of it, per line changed since `since`."""
    vers = erp.rows("Version", ["docname", "data", "creation"], [["ref_doctype", "=", "VCL Capture Reading"], ["creation", ">=", since]], 5000)
    vers.sort(key=lambda v: v["creation"])
    first, rejected = {}, {}
    for v in vers:
        d = json.loads(v["data"] or "{}")
        for f, a, b in d.get("changed", []):
            if f == "data" and v["docname"] not in first:
                first[v["docname"]] = a  # the data as the reader filed it
            if f == "status" and b == "Rejected":
                rejected[v["docname"]] = ""
            if f == "result" and str(b).startswith("Rejected"):
                rejected[v["docname"]] = str(b).split(":", 1)[1].strip() if ":" in str(b) else ""
    names = sorted(set(first) | set(rejected))
    lines = {}
    for i in range(0, len(names), 40):
        for r in erp.rows("VCL Capture Reading", ["name", "area", "target", "status", "data", "doubts", "production_date", "shift"],
                          [["name", "in", names[i:i + 40]]], 100):
            lines[r["name"]] = r
    fixes, rejects = [], []
    for n in names:
        r = lines.get(n)
        if not r:
            continue
        now = json.loads(r["data"] or "{}")
        if n in first and r["status"] != "Rejected":
            try:
                was = json.loads(first[n] or "{}")
            except ValueError:
                continue
            changed = {k: [was.get(k, ""), now.get(k, "")] for k in set(was) | set(now)
                       if k not in SKIP and str(was.get(k) or "") != str(now.get(k) or "")}
            if changed:
                fixes.append({"line": n, "area": r["area"], "kind": r["target"], "as_written": now.get("text", ""),
                              "reader_doubts": (r["doubts"] or "")[:200], "changed (read -> corrected)": changed})
        if n in rejected and not rejected[n].lower().startswith("already"):
            rejects.append({"line": n, "area": r["area"], "kind": r["target"], "as_written": now.get("text", ""),
                            "reason": rejected[n] or "(none given)"})
    return fixes, rejects


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--since")
    a = ap.parse_args()
    R.load_env()
    erp = R.Erp()
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    since = a.since or state.get("last") or (dt.date.today() - dt.timedelta(days=1)).isoformat()
    started = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fixes, rejects = corrections(erp, since)
    note = get_note(erp)
    have = lessons_in(note["content"]) if note else []
    log("since %s: %d corrected line(s), %d rejected with a reason or none, %d lesson(s) in the Note" % (since, len(fixes), len(rejects), len(have)))
    if not fixes and not rejects:
        if not a.dry_run:
            json.dump({"last": started}, open(STATE, "w"))
        return
    if len(have) >= MAX_LESSONS:
        log("the Note already has %d lessons (max %d): nothing added; tidy the Note first" % (len(have), MAX_LESSONS))
        return
    new, summary, u = propose(anthropic.Anthropic(), have, fixes, rejects)
    log("asked %s: %d in, %d out tokens (about $%.3f). %s" % (MODEL, u.input_tokens, u.output_tokens,
                                                               u.input_tokens / 1e6 * 2 + u.output_tokens / 1e6 * 10, summary))
    paras = lesson_paras(new)
    for p in paras:
        log("  + " + p)
    if a.dry_run:
        log("dry run: nothing written")
        return
    if paras:
        body = "".join("<p>%s</p>" % html.escape(p) for p in paras)
        if note:
            erp.s.put(erp.url + "/api/resource/Note/" + note["name"], json={"content": (note["content"] or HEADER) + body}, timeout=60).raise_for_status()
        else:
            erp.s.post(erp.url + "/api/resource/Note", json={"title": NOTE_TITLE, "public": 0, "content": HEADER + body}, timeout=60).raise_for_status()
    json.dump({"last": started}, open(STATE, "w"))
    log("added %d lesson(s)" % len(paras))


def propose(client, have, fixes, rejects, model=None):
    """Ask Claude for new lessons. Returns (lessons, summary, usage); at most MAX_NEW, and never past MAX_LESSONS."""
    req = ("The reader's instructions:\n<instructions>\n%s\n</instructions>\n\nAlready done in code: %s.\n\nLessons the reader already follows:\n%s\n\n"
           "Corrected lines (%d):\n%s\n\nRejected lines (%d):\n%s"
           % (R.SYSTEM, IN_CODE, "\n".join("- " + h for h in have) or "(none)", len(fixes), json.dumps(fixes[:300], ensure_ascii=False),
              len(rejects), json.dumps(rejects[:150], ensure_ascii=False)))
    with client.messages.stream(model=model or MODEL, max_tokens=16000, system=SYSTEM, messages=[{"role": "user", "content": req}],
                                output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}}) as s:
        msg = s.get_final_message()
    if msg.stop_reason == "refusal":
        raise RuntimeError("the model declined to propose lessons")
    out = json.loads("".join(b.text for b in msg.content if b.type == "text"))
    return out["lessons"][:max(0, min(MAX_NEW, MAX_LESSONS - len(have)))], out["summary"], msg.usage


def lesson_paras(new, today=None):
    """The Note paragraphs for new lessons, stamped with the day they were learned."""
    stamp = (today or dt.date.today()).strftime("%d-%m")
    return ["%s (learned %s from %s correction(s); e.g. %s)" % (x["rule"].strip(), stamp, x["times_seen"].strip(), x["example"].strip()[:160])
            for x in new]


if __name__ == "__main__":
    main()
