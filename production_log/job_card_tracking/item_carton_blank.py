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


OPEN_TOP_AUTO = "Open Top (auto)"
OPEN_TOP_STYLES = (board.STYLE_TRAY, board.STYLE_ONE_FLAP)  # tray first: it wins a tie (no joint)
MAX_REEL_MM = 1500


def _plan(item, style):
	return board.board_plan({
		"product_type": board.CARTON,
		"product_type_carton": style,
		"ply": item.get("ctn_ply"),
		"ctn_length_mm": item.get("ctn_length_mm"),
		"ctn_width_mm": item.get("ctn_width_mm"),
		"ctn_height_mm": item.get("ctn_height_mm"),
	})


def open_top_choice(item):
	"""Tanuj 12/12/2026: for an open-top box, use whichever of tray or 1 flap
	takes less board. Compared on the PLANNED sheet (blank + trim), because the
	trim is bought too. A style whose narrow side plus trim is wider than the
	reel is never chosen. A tie goes to the tray, which needs no joint.

	Returns {"style", "options": [{"style", "blank_length", "blank_width", "area_m2", "fits"}],
	"saving_pct"}; style is "" when neither works.
	"""
	options = []
	for style in OPEN_TOP_STYLES:
		plan = _plan(item, style)
		if not plan["ok"]:
			continue
		area = plan["planned_length"] * plan["planned_width"] / 1000000.0
		fits = min(plan["planned_length"], plan["planned_width"]) <= MAX_REEL_MM
		options.append({"style": style, "blank_length": plan["blank_length"],
		                "blank_width": plan["blank_width"], "area_m2": round(area, 4), "fits": fits})
	usable = [o for o in options if o["fits"]]
	if not usable:
		return {"style": "", "options": options, "saving_pct": 0}
	best = min(usable, key=lambda o: o["area_m2"])  # min() keeps the first (tray) on a tie
	worst = max(o["area_m2"] for o in usable)
	saving = round((worst - best["area_m2"]) / worst * 100, 1) if worst else 0
	return {"style": best["style"], "options": options, "saving_pct": saving}


def effective_style(item):
	"""The style the blank is actually cut as (resolves Open Top (auto))."""
	style = (item.get("ctn_carton_type") or "").strip()
	if style == OPEN_TOP_AUTO:
		return open_top_choice(item)["style"]
	return style


# Flute take-up (Tanuj 12/12/2026): B = 1.36 is VCL's own figure (the carton BOMs:
# 125/125/125 B = 420 g/m2); C and E are typical industry factors until measured.
TAKE_UP = {"B": 1.36, "C": 1.45, "E": 1.25}
TRIM_PER_EDGE_MM = board.TRIM_PER_EDGE_MM


def _gsm(item, n):
	try:
		return float(item.get("ctn_layer_%d_gsm" % n) or 0)
	except (TypeError, ValueError):
		return 0.0


def board_grammage(item):
	"""g/m2 of the combined board: liners as they are, fluting x take-up."""
	ply = str(item.get("ctn_ply") or "").strip()
	k = TAKE_UP.get(str(item.get("ctn_flute") or "").strip().upper(), TAKE_UP["B"])
	if ply == "SFK":
		return _gsm(item, 1) + _gsm(item, 2) * k
	g = _gsm(item, 1) + _gsm(item, 2) * k + _gsm(item, 3)
	if ply == "5":
		g += _gsm(item, 4) * k + _gsm(item, 5)
	return g


def carton_weight_g(item, length=None, width=None):
	"""Board weight of one carton in grams: planned sheet (blank + trim) x grammage.

	The trim is counted because it is board bought for the carton. 0 when there is
	no blank or no board build-up.
	"""
	if length is None or width is None:
		length, width = blank_size(item)
	if not length or not width:
		return 0.0
	area = (length + 2 * TRIM_PER_EDGE_MM) * (width + 2 * TRIM_PER_EDGE_MM) / 1000000.0
	return round(area * board_grammage(item), 1)


def blank_size(item):
	"""(blank_length_mm, blank_width_mm) for an Item mapping; (0, 0) when no plan.

	Die-cut shapes and incomplete dimensions give (0, 0): there is no formula
	for them, and a stale figure would be worse than none.
	"""
	spec = {
		"product_type": board.CARTON,
		"product_type_carton": effective_style(item),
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
		_die_blank(doc)
		_set_weight(doc, doc.get("ctn_blank_length_mm"), doc.get("ctn_blank_width_mm"))
		return
	length, width = blank_size(doc)
	doc.ctn_blank_length_mm = length
	doc.ctn_blank_width_mm = width
	if (doc.get("ctn_carton_type") or "").strip() == OPEN_TOP_AUTO:
		doc.ctn_auto_style = effective_style(doc)
	else:
		doc.ctn_auto_style = ""
	_set_weight(doc, length, width)


def _set_weight(doc, length, width):
	"""Carton weight, and ERPNext's own Weight per Unit (Kg) so delivery notes carry it."""
	grams = carton_weight_g(doc, int(length or 0), int(width or 0))
	doc.ctn_weight_g = grams
	if grams:
		doc.weight_per_unit = round(grams / 1000.0, 4)
		doc.weight_uom = "Kg"


def _die_blank(doc):
	"""Die cut: take the blank from the linked Flatbed Die; without one, keep what was typed."""
	if not doc.get("ctn_die"):
		return
	import frappe

	die = frappe.db.get_value("Flatbed Die", doc.ctn_die, ["blank_length", "blank_width"], as_dict=True)
	if die and die.blank_length and die.blank_width:
		doc.ctn_blank_length_mm = die.blank_length
		doc.ctn_blank_width_mm = die.blank_width
