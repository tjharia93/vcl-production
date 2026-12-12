"""Work Orders numbered by department (Tanuj 11/12/2026).

A carton Work Order reads CTN-WO-2026-00001, computer paper CP-WO-..., and so
on, so the printed Work Order on the floor says which department it belongs
to. The series is picked from the production Item's group (or any parent
group) when the Work Order is first saved. Anything not matched keeps
ERPNext's MFG-WO-. A series somebody chose by hand is left alone.
"""

DEFAULT_SERIES = "MFG-WO-.YYYY.-"

# First match wins, checked against the item group and each of its parents.
# (series, test on a group name)
DEPARTMENTS = (
	("CTN-WO-.YYYY.-", lambda g: "carton" in g),
	("MBX-WO-.YYYY.-", lambda g: "monobox" in g),
	("ETR-WO-.YYYY.-", lambda g: g.startswith("etr")),
	("LBL-WO-.YYYY.-", lambda g: "label" in g),
	("CP-WO-.YYYY.-", lambda g: g.startswith("computer paper")),
)

ALL_SERIES = [DEFAULT_SERIES] + [s for s, _ in DEPARTMENTS]


def series_for(group_chain):
	"""The series for an item whose group, then parents, are ``group_chain``."""
	for group in group_chain:
		name = (group or "").strip().lower()
		for series, test in DEPARTMENTS:
			if name and test(name):
				return series
	return DEFAULT_SERIES


def _group_chain(item_group):
	import frappe

	chain, seen = [], set()
	while item_group and item_group not in seen and len(chain) < 10:
		seen.add(item_group)
		chain.append(item_group)
		item_group = frappe.db.get_value("Item Group", item_group, "parent_item_group")
	return chain


def set_series(doc, method=None):
	"""Work Order before_insert."""
	import frappe

	if doc.get("naming_series") and doc.naming_series != DEFAULT_SERIES:
		return
	group = frappe.db.get_value("Item", doc.production_item, "item_group") if doc.get("production_item") else None
	doc.naming_series = series_for(_group_chain(group))


def ensure_series_options():
	"""after_migrate: the Work Order naming_series Select must offer every series."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter("Work Order", "naming_series", "options", "\n".join(ALL_SERIES), "Text",
	                     validate_fields_for_doctype=False)
