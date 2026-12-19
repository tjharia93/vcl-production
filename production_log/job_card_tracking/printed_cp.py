"""Printed computer paper: make the customer's own Item from a Desk pop-up.

Tanuj 19/12/2026: when the generic "Computer Paper Pre-Printed" item is picked
on a Quotation or Sales Order line, a pop-up (public/js/printed_cp_item.js)
collects the printed details and this module creates a NEW Item for that
customer's job, instead of a Customer Product Specification. The new item then
goes Item > BOM > Work Order, like the customer cartons (carton-items pattern,
11/12/2026). The rules (naming, sheets, validation) are in printed_cp_rules.py.

Who may call it: sales staff raise quotations but have no Item create right on
the site, so the insert runs with ignore_permissions after this module checks
the caller's role itself (a screen guard is not a permission).
"""

import json

import frappe
from frappe import _

from production_log.job_card_tracking import printed_cp_rules as rules
from production_log.job_card_tracking.cps_rules import CONTROL_MODE_EXEMPT, CONTROL_MODE_FIELD

TEMPLATE = "Computer Paper Pre-Printed"
PLATE_ITEM = "Plate Charge"
CUSTOMER_FIELD = "custom_customer_lblname"
ALLOWED_ROLES = {
	"Sales User", "Sales Manager", "Sales Master Manager",
	"Item Manager", "Stock Manager", "Manufacturing Manager", "System Manager",
}
SIZE_ATTRIBUTE = "Computer Paper Size"
PART_ATTRIBUTE = "Part"


def _check_role():
	if not ALLOWED_ROLES.intersection(frappe.get_roles()):
		frappe.throw(_("Only sales or item staff can create printed computer paper items."),
			frappe.PermissionError)


def _has(fieldname):
	return frappe.get_meta("Item").has_field(fieldname)


def _picked(item_code):
	if not item_code or not frappe.db.exists("Item", item_code):
		frappe.throw(_("Item {0} not found.").format(item_code))
	return frappe.get_doc("Item", item_code)


def is_generic(item):
	"""True for the shared pre-printed items the pop-up should replace."""
	if item.get("has_variants") or item.get("disabled"):
		return False
	if _has("cp_form_name") and item.get("cp_form_name"):
		return False  # already a customer's own printed item
	return item.get("variant_of") == TEMPLATE or (item.name or "").startswith(TEMPLATE)


def size_and_parts(item):
	size = parts = None
	for row in item.get("attributes") or []:
		if row.attribute == SIZE_ATTRIBUTE:
			size = rules.normalise_size(row.attribute_value)
		elif row.attribute == PART_ATTRIBUTE:
			parts = rules.parse_parts(row.attribute_value)
	if not size or not parts:
		name_size, name_parts = rules.size_and_parts_from_name(item.item_name or item.name)
		size = size or name_size
		parts = parts or name_parts
	return size, parts


def _party_name(party_type, party):
	if party_type == "Customer":
		return frappe.db.get_value("Customer", party, "customer_name") or party
	if party_type == "Lead":
		lead = frappe.db.get_value("Lead", party, ["company_name", "lead_name"], as_dict=True) or {}
		return lead.get("company_name") or lead.get("lead_name") or party
	return party


def _plate_rate(price_list):
	rows = frappe.get_all(
		"Item Price",
		filters={"item_code": PLATE_ITEM, "price_list": price_list or "Standard Selling",
			"customer": ["is", "not set"]},
		fields=["price_list_rate"], order_by="modified desc", limit=1)
	return rows[0].price_list_rate if rows else None


def _existing_for(party_type, party):
	"""This customer's printed items already made, newest first."""
	if party_type != "Customer" or not _has(CUSTOMER_FIELD) or not _has("cp_form_name"):
		return []
	return frappe.get_all(
		"Item",
		filters={CUSTOMER_FIELD: party, "cp_form_name": ["is", "set"], "disabled": 0},
		pluck="name", order_by="creation desc", limit=50)


@frappe.whitelist()
def context(item_code, party_type=None, party=None, price_list=None):
	"""What the pop-up shows for a picked item. ``generic`` false = no pop-up."""
	_check_role()
	item = _picked(item_code)
	if not is_generic(item):
		return {"generic": False}
	size, parts = size_and_parts(item)
	return {
		"generic": True,
		"item_code": item.name,
		"size": size,
		"parts": parts,
		"colours": list(rules.COLOUR_CODES),
		"party_name": _party_name(party_type, party) if party else None,
		"plate_rate": _plate_rate(price_list),
		"plate_item_exists": bool(frappe.db.exists("Item", PLATE_ITEM)),
		"existing": _existing_for(party_type, party) if party else [],
	}


@frappe.whitelist(methods=["POST"])
def create_item(payload):
	"""Create the customer's printed item. Returns {item_code, existed, price}."""
	_check_role()
	req = json.loads(payload) if isinstance(payload, str) else dict(payload)
	picked = _picked(req.get("item_code"))
	if not is_generic(picked):
		frappe.throw(_("{0} is not the generic pre-printed item.").format(picked.name))
	size, parts = size_and_parts(picked)
	if not size or not parts:
		frappe.throw(_("Cannot read the size and parts of {0}.").format(picked.name))

	party_type, party = req.get("party_type"), req.get("party")
	if not party:
		frappe.throw(_("Pick the customer before creating a printed item."))
	party_name = _party_name(party_type, party)

	try:
		clean = rules.validate_request(req, parts)
		code = rules.item_code(party_name, clean["form_name"], size, parts, clean["colours"])
	except rules.RuleError as exc:
		frappe.throw(str(exc), title=_("Printed computer paper"))

	existed = bool(frappe.db.exists("Item", code))
	if not existed:
		_insert_item(code, picked, size, parts, clean, party_type, party, party_name,
			req.get("artwork"))

	price = None
	if clean["price"] is not None:
		price = _set_price(code, req.get("price_list"), party_type, party, clean["price"],
			picked.stock_uom)

	return {
		"item_code": code,
		"existed": existed,
		"price": price,
		"plates": clean["plates"],
		"plate_count": clean["plate_count"],
		"plate_rate": clean["plate_rate"],
		"plate_item": PLATE_ITEM if frappe.db.exists("Item", PLATE_ITEM) else None,
	}


def _insert_item(code, picked, size, parts, clean, party_type, party, party_name, artwork):
	item = frappe.new_doc("Item")
	item.update({
		"item_code": code,
		"item_name": code,
		"item_group": picked.item_group,
		"stock_uom": picked.stock_uom,
		"is_stock_item": picked.is_stock_item,
		"include_item_in_manufacturing": 1,
		"is_sales_item": 1,
		"is_purchase_item": 0,
		"description": rules.description(clean, size, parts),
		"weight_per_unit": picked.get("weight_per_unit"),
		"weight_uom": picked.get("weight_uom"),
	})
	for row in picked.get("uoms") or []:
		item.append("uoms", {"uom": row.uom, "conversion_factor": row.conversion_factor})
	for row in picked.get("item_defaults") or []:
		item.append("item_defaults", {"company": row.company,
			"default_warehouse": row.default_warehouse})

	values = rules.production_spec_values(parts, clean["colours"], size)
	values.update({
		"cp_form_name": clean["form_name"],
		"cp_print_colours": clean["print_colours"],
		"cp_numbering_required": 1 if clean["numbering"] else 0,
		CONTROL_MODE_FIELD: CONTROL_MODE_EXEMPT,
	})
	customer_df = frappe.get_meta("Item").get_field(CUSTOMER_FIELD)
	if customer_df:
		if customer_df.fieldtype == "Link":
			if party_type == "Customer":
				values[CUSTOMER_FIELD] = party
		else:
			values[CUSTOMER_FIELD] = party_name
	for fieldname, value in values.items():
		if _has(fieldname):
			item.set(fieldname, value)

	if artwork:
		item.image = artwork
	item.flags.ignore_permissions = True
	item.insert()

	if artwork:
		file_name = frappe.db.get_value(
			"File", {"file_url": artwork, "attached_to_name": ["is", "not set"]}, "name")
		if file_name:
			frappe.db.set_value("File", file_name,
				{"attached_to_doctype": "Item", "attached_to_name": item.name})
	return item


def _set_price(code, price_list, party_type, party, rate, uom):
	price_list = price_list or "Standard Selling"
	customer = party if party_type == "Customer" else None
	filters = {"item_code": code, "price_list": price_list,
		"customer": customer or ["is", "not set"]}
	name = frappe.db.get_value("Item Price", filters, "name")
	if name:
		doc = frappe.get_doc("Item Price", name)
		doc.price_list_rate = rate
	else:
		doc = frappe.new_doc("Item Price")
		doc.update({"item_code": code, "price_list": price_list, "uom": uom,
			"price_list_rate": rate})
		if customer:
			doc.customer = customer
	doc.flags.ignore_permissions = True
	doc.save()
	return rate


# --- schema -----------------------------------------------------------------

def custom_fields():
	"""Three Production Spec fields the pop-up fills. Created in after_migrate."""
	return {"Item": [
		{"fieldname": "cp_form_name", "label": "Form Name", "fieldtype": "Data",
			"insert_after": "cp_customer_pack_for",
			"description": "Printed job, e.g. Delivery Note. Set by the printed computer paper pop-up."},
		{"fieldname": "cp_print_colours", "label": "Print Colours", "fieldtype": "Int",
			"insert_after": "cp_form_name"},
		{"fieldname": "cp_numbering_required", "label": "Numbering Required", "fieldtype": "Check",
			"default": "0", "insert_after": "cp_print_colours"},
	]}


def ensure_custom_fields():
	"""Idempotent; runs on every migrate (records are created here, not in a patch)."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(custom_fields(), ignore_validate=True, update=True)
