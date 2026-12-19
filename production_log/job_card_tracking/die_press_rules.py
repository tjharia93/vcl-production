"""Which press a die runs on, read from its die number.

Imports nothing from Frappe, so it is tested under plain ``unittest``
(``test_die_press_rules.py``). The die register on the network drive
(``06. PRODUCTION/LABEL DEPARTMENT/DIE sizes.xlsx``) numbers the dies per
press, so the numbers repeat: KDO #23 and Profeteer #23 are different dies.
The master therefore stores the number with a press prefix, ``KDO-23`` or
``PRO-23``, and the Press field is filled from that prefix.
"""

PREFIX_TO_PRESS = (
	("KDO", "KDO"),
	("PRO", "Profeteer"),
)


def press_from_die_number(die_number):
	"""``"KDO-23"`` -> ``"KDO"``, ``"pro 7"`` -> ``"Profeteer"``; else ``None``."""
	text = (die_number or "").strip().upper()
	for prefix, press in PREFIX_TO_PRESS:
		if text.startswith(prefix):
			rest = text[len(prefix):].lstrip(" -#")
			if rest[:1].isdigit():
				return press
	return None
