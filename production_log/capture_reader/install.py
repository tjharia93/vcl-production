"""The capture reader's service user. Runs from after_install / after_migrate (it creates records, so not a patch).

Idempotent: creates the user once, gives it the one role the "Capture Reader API" Server Script asks for, and points
Capture Reader Settings at it if nothing is set. It never logs in: jobs run inside the server with frappe.set_user,
so it has no password and no API key.
"""
import frappe

SERVICE_USER = "capture.reader@vimit.com"
ROLE = "VCL Production User"  # in the Server Script's ROLES list; lets it claim, file readings and edit the lessons Note
DEFAULTS = {
	"reading_from_hour": 6,
	"reading_to_hour": 23,
	"stale_claim_minutes": 15,
	"strong_model": "claude-sonnet-5-5",
	"cheap_model": "claude-haiku-5-5",
}


def ensure_service_user():
	if not frappe.db.exists("DocType", "Capture Reader Settings"):
		return
	if not frappe.db.exists("User", SERVICE_USER):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": SERVICE_USER,
				"first_name": "Capture",
				"last_name": "Reader",
				"user_type": "System User",
				"send_welcome_email": 0,
				"enabled": 1,
			}
		)
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
	if frappe.db.exists("Role", ROLE) and not frappe.db.exists("Has Role", {"parent": SERVICE_USER, "role": ROLE}):
		frappe.get_doc("User", SERVICE_USER).add_roles(ROLE)
	if not frappe.db.get_single_value("Capture Reader Settings", "service_user"):
		frappe.db.set_single_value("Capture Reader Settings", "service_user", SERVICE_USER)
	# The DocType's defaults are not applied to a Single that already exists: fill blanks (0). Not the daily
	# limit, where 0 means no limit.
	for field, value in DEFAULTS.items():
		if not frappe.db.get_single_value("Capture Reader Settings", field):
			frappe.db.set_single_value("Capture Reader Settings", field, value)
