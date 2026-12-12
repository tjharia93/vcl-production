"""Customer cartons are sold only to the customer they are made for.

Tanuj 11/12/2026: a printed carton is set up as its own Item (no Customer
Product Specification), so the customer lock lives on the Item. Tanuj 12/12/2026:
one customer field on Item, "Customer Name" (``custom_customer_lblname``); the
Carton Spec tab's "Made for Customer" (``ctn_customer``) is retired and hidden.
The lock applies to carton groups only (not bought "Empty Cartons"), because
about 195 label and other items also carry a Customer Name and were never
locked. A Sales Order line for a locked Item
under any other customer is refused, on every write path (Desk, Compass, REST,
Data Import), because this runs on Sales Order ``validate``.

Sales Invoices are deliberately not checked: they arrive from the QuickBooks
sync, which must not fail on a rule it cannot see.
"""

import frappe
from frappe import _

LOCK_FIELD = "custom_customer_lblname"


def foreign_lines(customer, lines, owners):
	"""Lines whose item is made for a different customer.

	``lines``: iterable of (idx, item_code). ``owners``: item_code -> customer
	(only items that have one). Returns [(idx, item_code, owner)].
	"""
	out = []
	for idx, item_code in lines:
		owner = owners.get(item_code)
		if owner and owner != customer:
			out.append((idx, item_code, owner))
	return out


def validate_sales_order(doc, method=None):
	if not frappe.get_meta("Item").has_field(LOCK_FIELD):
		return
	codes = sorted({row.item_code for row in doc.get("items") or [] if row.item_code})
	if not codes:
		return
	owners = dict(frappe.get_all(
		"Item", filters=[["name", "in", codes], [LOCK_FIELD, "is", "set"],
			["item_group", "like", "%Carton%"], ["item_group", "!=", "Empty Cartons"]],
		fields=["name", LOCK_FIELD], as_list=True))
	bad = foreign_lines(doc.customer, [(r.idx, r.item_code) for r in doc.get("items") or []], owners)
	if bad:
		frappe.throw("<br>".join(
			_("Row {0}: {1} is made for {2} only, not {3}.").format(idx, code, owner, doc.customer)
			for idx, code, owner in bad), title=_("Customer carton"))
