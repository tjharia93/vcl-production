"""Blank size on the Item's Carton Spec tab, derived and never typed.

Tanuj 11/12/2026: blank length and width are calculated from the carton type
and dimensions, and are not editable. The arithmetic is the CPS board plan
(:mod:`cps_carton_board`), so an Item and a specification for the same carton
can never disagree on the blank.

``blank_size`` is pure. ``set_blank_size`` is the Item ``validate`` hook, so
Desk, REST and Data Import all get the same figures. The form script
(``public/js/item_carton.js``) shows the same numbers while typing; this hook is
the authority.
"""

from production_log.job_card_tracking import cps_carton_board as board


def is_carton_item(item_group):
	"""The Carton Spec tab shows for any item group containing "Carton"."""
	return "Carton" in (item_group or "")


def blank_size(item):
	"""(blank_length_mm, blank_width_mm) for an Item mapping; (0, 0) when no plan.

	Die-cut shapes and incomplete dimensions give (0, 0): there is no formula
	for them, and a stale figure would be worse than none.
	"""
	spec = {
		"product_type": board.CARTON,
		"product_type_carton": item.get("ctn_carton_type"),
		"ply": item.get("ctn_ply"),
		"ctn_length_mm": item.get("ctn_length_mm"),
		"ctn_width_mm": item.get("ctn_width_mm"),
		"ctn_height_mm": item.get("ctn_height_mm"),
	}
	plan = board.board_plan(spec)
	if not plan["ok"]:
		return 0, 0
	return plan["blank_length"], plan["blank_width"]


def set_blank_size(doc, method=None):
	"""Item validate: overwrite the blank size with the derived one.

	Die cut (Tanuj 12/12/2026): there is no formula, so the blank comes from the
	linked Flatbed Die when there is one, and otherwise stays as typed.
	"""
	if not is_carton_item(doc.get("item_group")):
		return
	if (doc.get("ctn_carton_type") or "").strip() == board.STYLE_DIE_CUT:
		if doc.get("ctn_die"):
			import frappe

			die = frappe.db.get_value("Flatbed Die", doc.ctn_die, ["blank_length", "blank_width"], as_dict=True)
			if die and die.blank_length and die.blank_width:
				doc.ctn_blank_length_mm = die.blank_length
				doc.ctn_blank_width_mm = die.blank_width
		return
	length, width = blank_size(doc)
	doc.ctn_blank_length_mm = length
	doc.ctn_blank_width_mm = width
