"""Fill Dies.press from the die number prefix (KDO-23 -> KDO, PRO-22 -> Profeteer).

The 19/12/2026 load from the drive's die register wrote die numbers with a
press prefix before the Press field existed. Only sets a value on existing
rows, and only where Press is still empty, so it is safe to re-run.
"""

import frappe

from production_log.job_card_tracking.die_press_rules import press_from_die_number


def execute():
	if not frappe.db.has_column("Dies", "press"):
		return
	filled = 0
	for row in frappe.get_all("Dies", fields=["name", "die_number", "press"]):
		if row.press:
			continue
		press = press_from_die_number(row.die_number)
		if press:
			frappe.db.set_value("Dies", row.name, "press", press, update_modified=False)
			filled += 1
	print("Dies: press filled on {0} records".format(filled))
