"""Pure rules for creating a printed computer paper Item from the Desk pop-up.

Tanuj 19/12/2026: a printed computer paper job becomes its OWN Item (not a
Customer Product Specification), so it can go through Item > BOM > Work Order
like the customer cartons. The pop-up opens on a Quotation or Sales Order line
when the generic "Computer Paper Pre-Printed" item is picked. Size and parts
come from that picked item; the user gives the form name, the paper colour of
each part (top sheet first), the number of print colours, numbering yes/no,
plates, artwork and an optional price.

No frappe import here: everything below is tested with plain unittest.
"""

import re

# Paper colour -> one-letter code used at the end of the item name (top sheet
# first, as on the jobs book: WPY = white, pink, yellow).
COLOUR_CODES = {
	"White": "W",
	"Pink": "P",
	"Yellow": "Y",
	"Blue": "B",
	"Green": "G",
}

# NCR sheet types by number of parts, top sheet first.
PART_SHEETS = {
	1: ["Bond"],
	2: ["CB", "CF"],
	3: ["CB", "CFB", "CF"],
	4: ["CB", "CFB", "CFB", "CF"],
}

# NCR reel grammage (Tanuj confirmed 09/12/2026). Bond varies by job: left blank.
SHEET_GSM = {"CB": 55, "CFB": 50, "CF": 55}

# House (standard, purple sticker) pack for 9.5 x 11: sets per carton.
HOUSE_SETS_9_5_X_11 = {1: 1400, 2: 600, 3: 400, 4: 400}

MAX_PARTS = 4
MAX_PRINT_COLOURS = 6
ITEM_CODE_MAX = 140


class RuleError(ValueError):
	"""A user-facing refusal; the message is shown as is."""


def parse_parts(value):
	"""'3 Part', '3', 3, '3PT' -> 3. None when no number is found."""
	if value is None:
		return None
	match = re.search(r"(\d+)", str(value))
	return int(match.group(1)) if match else None


def normalise_size(value):
	"""'9.5x11', '9.5 X 11', ' 9.5 x 11 ' -> '9.5 x 11'. Other text is tidied only."""
	text = re.sub(r"\s+", " ", str(value or "")).strip()
	match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+(?:\.\d+)?)", text)
	if match:
		return "{} x {}".format(match.group(1), match.group(2))
	return text


def size_and_parts_from_name(name):
	"""Fallback when the picked item has no variant attributes.

	'Computer Paper Pre-Printed 9.5x11 3 Part' -> ('9.5 x 11', 3).
	"""
	text = str(name or "")
	size = None
	match = re.search(r"(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+(?:\.\d+)?)", text)
	if match:
		size = normalise_size(match.group(0))
	parts = None
	match = re.search(r"(\d+)\s*-?\s*(?:part|pt|ply)\b", text, re.IGNORECASE)
	if match:
		parts = int(match.group(1))
	return size, parts


def clean_text(value):
	"""Collapse spaces and strip; keeps the user's case."""
	return re.sub(r"\s+", " ", str(value or "")).strip()


def parse_amount(value):
	"""Loose money input: '3,275.90', ' 3 275.9 ', 3275.9 -> 3275.9; blank -> None."""
	if value is None:
		return None
	if isinstance(value, (int, float)):
		return float(value)
	text = re.sub(r"[,\s]", "", str(value)).replace("KES", "").replace("kes", "")
	if not text:
		return None
	try:
		return float(text)
	except ValueError:
		raise RuleError("'{}' is not an amount.".format(value))


def colour_code(colours):
	"""['White', 'Pink', 'Yellow'] -> 'WPY'."""
	return "".join(COLOUR_CODES[c] for c in colours)


def item_code(customer_name, form_name, size, parts, colours):
	"""'UNISCOPE - Delivery Note - 9.5 x 11 - 3 Part - WPY'.

	The form name is shortened if the whole code would pass Frappe's 140
	character limit; every other piece is kept.
	"""
	customer_name = clean_text(customer_name)
	form_name = clean_text(form_name)
	tail = " - {} - {} Part - {}".format(normalise_size(size), parts, colour_code(colours))
	head = customer_name + " - "
	room = ITEM_CODE_MAX - len(head) - len(tail)
	if room < 3:
		raise RuleError("The customer name is too long to build an item code.")
	if len(form_name) > room:
		form_name = form_name[:room].rstrip()
	return head + form_name + tail


def sheets_for(parts):
	return list(PART_SHEETS.get(parts) or [])


def house_sets(size, parts):
	"""Sets per carton of the house pack, or None when not known for this size."""
	if normalise_size(size) != "9.5 x 11":
		return None
	return HOUSE_SETS_9_5_X_11.get(parts)


def validate_request(req, parts):
	"""Check and clean what the pop-up sent. Returns a cleaned dict.

	``req`` keys: form_name, colours (list, top first), print_colours,
	numbering (bool), plates (bool), plate_count, plate_rate, price, notes.
	"""
	if not parts or parts < 1 or parts > MAX_PARTS:
		raise RuleError("Parts must be 1 to {} (got {}).".format(MAX_PARTS, parts))

	form_name = clean_text(req.get("form_name"))
	if not form_name:
		raise RuleError("Give the form name, for example Delivery Note.")

	colours = [clean_text(c).title() for c in (req.get("colours") or [])]
	colours = [c for c in colours if c]
	if len(colours) != parts:
		raise RuleError("Pick a paper colour for each of the {} parts.".format(parts))
	unknown = [c for c in colours if c not in COLOUR_CODES]
	if unknown:
		raise RuleError("Unknown paper colour: {}.".format(", ".join(unknown)))

	try:
		print_colours = int(str(req.get("print_colours") or "").strip())
	except ValueError:
		raise RuleError("Number of print colours must be a whole number.")
	if print_colours < 1 or print_colours > MAX_PRINT_COLOURS:
		raise RuleError("Number of print colours must be 1 to {}.".format(MAX_PRINT_COLOURS))

	plates = bool(req.get("plates"))
	plate_count = 0
	plate_rate = None
	if plates:
		try:
			plate_count = int(str(req.get("plate_count") or print_colours).strip())
		except ValueError:
			raise RuleError("Number of plates must be a whole number.")
		if plate_count < 1:
			raise RuleError("Number of plates must be at least 1.")
		plate_rate = parse_amount(req.get("plate_rate"))
		if plate_rate is not None and plate_rate < 0:
			raise RuleError("The plate rate cannot be negative.")

	price = parse_amount(req.get("price"))
	if price is not None and price < 0:
		raise RuleError("The price cannot be negative.")

	return {
		"form_name": form_name,
		"colours": colours,
		"print_colours": print_colours,
		"numbering": bool(req.get("numbering")),
		"plates": plates,
		"plate_count": plate_count,
		"plate_rate": plate_rate,
		"price": price,
		"notes": clean_text(req.get("notes")),
	}


def production_spec_values(parts, colours, size):
	"""Values for the Item's Production Spec tab (cp_* fields)."""
	values = {
		"cp_parts": parts,
		"cp_colour_code": colour_code(colours),
	}
	sets = house_sets(size, parts)
	if sets:
		values["cp_sets_per_carton"] = sets
	for i, (colour, sheet) in enumerate(zip(colours, sheets_for(parts)), start=1):
		values["cp_part_{}_colour".format(i)] = colour
		values["cp_part_{}_sheet".format(i)] = sheet
		gsm = SHEET_GSM.get(sheet)
		if gsm:
			values["cp_part_{}_gsm".format(i)] = gsm
	return values


def description(req, size, parts):
	"""Plain-text item description: what production needs to read."""
	lines = [
		"Printed computer paper: {}, {} x {} part ({}).".format(
			req["form_name"], normalise_size(size), parts, colour_code(req["colours"])),
		"Paper, top sheet first: {}.".format(", ".join(req["colours"])),
		"Print colours: {}. Numbering: {}.".format(
			req["print_colours"], "yes" if req["numbering"] else "no"),
	]
	if req.get("notes"):
		lines.append("Notes: {}".format(req["notes"]))
	return "\n".join(lines)
