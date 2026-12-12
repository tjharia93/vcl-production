from . import __version__ as app_version

app_name = "production_log"
app_title = "Production Log"
app_publisher = "VCL"
app_description = "Production and Job Card Management App for Vimit Converters Ltd"
app_email = "admin@vcl.co.ke"
app_license = "MIT"
app_version = app_version

# Required Apps
# -------------
required_apps = ["erpnext"]

# Email review lives on the CRM v2 route. GET renders only; approval is POST.
website_route_rules = [
    {"from_route": "/sales-crm-v2/approve-cps", "to_route": "cps_first_order_approval"},
]

# Includes in <head>
# ------------------
# include_js = {"page,html" : "public/js/file.js"}
# include_css = {"page,html" : "public/css/file.css"}

# The Production Floor screen. A plain file rather than a bundle, so it works
# on a site that has not had `bench build` run since the deploy. Every selector
# in it is namespaced under .vcl-*, so loading it desk-wide cannot restyle
# anything that already exists.
#
# ⛔ BUMP ?v= ON EVERY CHANGE TO production_floor.css. This is not optional.
#
# `frappe.utils.jinja_globals.bundled_asset` only rewrites a path when it
# contains ".bundle." AND does NOT start with "/assets" - a real bundle gets a
# content hash from assets.json, which is what cache-busts it. This path starts
# with "/assets", so it is returned VERBATIM: no hash, no ?ver=. And nginx
# serves everything under /assets with:
#
#     cache-control: max-age=31536000, immutable
#
# "immutable" tells the browser never to revalidate. So without a version here
# a CSS change is invisible for a YEAR to anyone who has opened the screen
# before - the new JS ships, the old CSS stays, and the board renders as
# unstyled boxes. That happened on the phone on 2026-08-28.
#
# The query string is enough: nginx ignores it when finding the file, the
# browser treats it as a different cache key.
app_include_css = "/assets/production_log/css/production_floor.css?v=20260904"

# Home Pages
# ----------
# home_page = "login"

# Generators
# ----------
# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------
# add methods and filters to jinja environment
jinja = {
    "methods": [
        "production_log.utils.get_carton_svg",
        # Computer Paper job card prints (TRK-00342): CSRA rep, and who may see
        # the Production Copy. See job_card_tracking/cp_print.py.
        "production_log.job_card_tracking.cp_print.cp_csra_rep",
        "production_log.job_card_tracking.cp_print.cp_production_copy_allowed",
        "production_log.job_card_tracking.cp_print.cp_print_user",
        "production_log.job_card_tracking.cp_print.cp_print_side",
    ]
}

# Installation
# ------------
# before_install = "production_log.install.before_install"
after_install = "production_log.install.after_install"

# Fixtures sync AFTER post_model_sync patches, so anything that depends on a
# Print Format existing cannot be done in a patch — it has to run here.
after_migrate = "production_log.install.after_migrate"

# Uninstallation
# ------------
# before_uninstall = "production_log.install.before_uninstall"
# after_uninstall = "production_log.install.after_uninstall"

# Desk Notifications
# ------------------
# notification_config = "production_log.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways
# permission_query_conditions = {
#     "Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
# has_permission = {
#     "Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes
# override_doctype_class = {}

# Client Scripts on core DocTypes
# -------------------------------
# Desk-side CPS behaviour: the filtered specification list and price preview on
# Sales Order lines, and the control explanation and specification navigation on
# Item. Both are advisory — every value they set is re-derived server-side by
# so_spec_control on save and submit — and both are inert on a site where the
# custom fields have not landed yet.
doctype_js = {
	"Sales Order": "public/js/sales_order_cps.js",
	"Item": ["public/js/item_cps.js", "public/js/item_carton.js", "public/js/item_bom.js"],
}

# Document Events
# ---------------
# Hook on document methods and events
# CPS control over Sales Order lines lives here, not in the Compass API, because
# Compass is only one of four write paths - Desk, REST and Data Import must hit
# the same rules. Every handler is inert until Selling Settings
# custom_cps_control_enabled is ticked.
doc_events = {
	# Always-on capture reading: an upload queues its read. Inert until
	# Capture Reader Settings > Enabled is ticked. See capture_reader/jobs.py.
	"Daily Production Capture": {
		"after_insert": "production_log.capture_reader.jobs.on_capture_saved",
		"on_update": "production_log.capture_reader.jobs.on_capture_saved",
	},
	"Workstation Type": {
		"validate": "production_log.api.workstation_type.validate_stage_position",
	},
	"Sales Order": {
		"validate": [
			"production_log.job_card_tracking.so_spec_control.validate",
			# Customer cartons (Item "Made for Customer") sell to that customer only.
			"production_log.job_card_tracking.item_customer_lock.validate_sales_order",
		],
		"on_submit": "production_log.job_card_tracking.so_spec_control.on_submit",
		"on_cancel": [
			"production_log.job_card_tracking.so_spec_control.on_cancel",
			# Draft cards on a cancelled order re-evaluate (check 1 fails, non-overridable).
			"production_log.job_card_tracking.release.on_sales_order_change",
		],
		# §7c/d: an amended or cancelled order re-evaluates the cards whose
		# release fingerprint names it.
		"on_update_after_submit": "production_log.job_card_tracking.release.on_sales_order_change",
	},
	# §4: Quotation lines for controlled Items, Warn mode until Tanuj changes it.
	"Quotation": {
		"validate": "production_log.job_card_tracking.so_spec_control.validate_quotation",
	},
	# §5: IQ -> CPS price transfer on the workflow reaching Approved, and the
	# revocation on Cancelled. Internal Quotation is a site-defined doctype;
	# these fire only where it exists.
	"Internal Quotation": {
		"on_update": "production_log.job_card_tracking.iq_price_transfer.on_iq_update",
		"on_update_after_submit": "production_log.job_card_tracking.iq_price_transfer.on_iq_update",
		"on_cancel": "production_log.job_card_tracking.iq_price_transfer.on_iq_cancel",
	},
	# §7c: a revised spec, a status or approval change re-evaluates its cards.
	"Customer Product Specification": {
		"on_update_after_submit": "production_log.job_card_tracking.release.on_spec_change",
		"on_cancel": "production_log.job_card_tracking.release.on_spec_change",
	},
	# §7: an artwork version marked or superseded re-evaluates the cards bound to it.
	"CPS Artwork Version": {
		"on_update": "production_log.job_card_tracking.release.on_artwork_change",
	},
	"Item": {
		"validate": [
			# Config first: an Item that requires a specification without naming
			# which kind is refused before anything is derived from it.
			"production_log.job_card_tracking.so_spec_control.validate_item_config",
			"production_log.job_card_tracking.so_spec_control.derive_item_control_flag",
			# Carton Spec tab: blank size is derived from type + dimensions, never typed.
			"production_log.job_card_tracking.item_carton_blank.set_blank_size",
		],
	},
	# Work Orders numbered by department: CTN-WO-, CP-WO-, LBL-WO-, ETR-WO-, MBX-WO-.
	"Work Order": {
		"before_insert": "production_log.production_log.work_order_naming.set_series",
	},
	"Item Group": {
		"validate": "production_log.job_card_tracking.so_spec_control.validate_item_group_config",
		"on_update": "production_log.job_card_tracking.so_spec_control.enqueue_group_rederive",
	},
}

# Scheduled Tasks
# ---------------
scheduler_events = {
	# EOD Gemba PDF auto-generated at 17:00 EAT daily + pushed to Telegram.
	# Per White Paper v4 §4.4. Cron in EAT = UTC+3.
	"cron": {
		"0 14 * * *": [  # 14:00 UTC = 17:00 EAT
			"production_log.api.gemba.scheduled_eod_run",
		],
		# Weekly chase on Printed specifications that still say nothing about
		# their artwork. Replaces the submit gate removed on 2026-08-07 — see
		# job_card_tracking/artwork_chase_rules.py. Sends nothing on a week with
		# nothing outstanding; the run is logged either way.
		"0 13 * * 5": [  # 13:00 UTC Friday = 16:00 EAT
			"production_log.api.artwork_chase.scheduled_weekly_run",
		],
		# Push approved CPS prices into the price list. Before the working day,
		# so the list is current when anyone opens it. The sweep exists for the
		# case no event can cover: a price approved today with an effective date
		# of next Monday changes the spec's rate ON Monday, and nothing fires on
		# Monday. Mails only when the refusal set actually changes.
		"30 3 * * *": [  # 03:30 UTC = 06:30 EAT
			"production_log.job_card_tracking.cps_price_mirror.scheduled_daily_run",
		],
		# Capture reader (inert until Capture Reader Settings > Enabled): queue waiting
		# captures and free stuck claims; and the nightly lessons, which run only on
		# the 22:30 EAT tick (the code checks Nairobi time itself, so the scheduler's
		# time zone does not matter).
		"*/5 * * * *": [
			"production_log.capture_reader.jobs.sweep",
		],
		"30 * * * *": [
			"production_log.capture_reader.jobs.nightly_learn",
		],
		# Approve the capture lines nobody needs to look at (off until Capture Reader Settings >
		# Auto-approve Clean Lines is ticked; never ruling). Tanuj 08/12/2026.
		"15 * * * *": [
			"production_log.capture_reader.jobs.hourly_auto_approve",
		],
	},
}

# Testing
# -------
# before_tests = "production_log.install.before_tests"

# Overriding Methods
# ------------------------------
# override_whitelisted_methods = {
#     "frappe.desk.doctype.event.event.get_events": "production_log.event.get_events"
# }

# Fixtures
# --------
fixtures = [
	{
		"dt": "Print Format",
		"filters": [
			[
				"name", "in", [
					"Carton Job Card",
					# v2 is the reworked carton traveller. Source of truth for the markup is
					# carton_jobcard_v2.html alongside this doctype; the fixture is what a
					# deploy actually applies.
					"Carton Jobcard v2",
					"Label Job Traveller",
					"Computer Paper Job Traveller",
					# NOTE: "ETR Job Traveller" is declared here but has never been
					# exported into fixtures/print_format.json. Left as-is rather than
					# silently starting to overwrite the live copy.
					"ETR Job Traveller",
					# Monobox: source of truth is monobox_job_traveller.html alongside
					# the doctype, exported here by scripts/sync_print_format_fixtures.py.
					"Monobox Job Traveller",
					"Customer Product Spec",
					"Customer Product Spec (Calculated)",
					# Standard ERPNext Work Order for cartons (11/12/2026). Source of truth:
					# production_log/print_templates/carton_work_order.html.
					"Carton Work Order",
				]
			]
		],
	},
	{
		"dt": "Custom Field",
		"filters": [
			[
				"dt", "in", [
					"Workstation Type",
					"Workstation",
					"Job Card Computer Paper",
					"Job Card Label",
					"Job Card Carton",
					"Job Card ETR",
					# CPS carried 17 Custom Fields that existed only in the database —
					# linked_item, the unified print_type/print_side (White Paper v4
					# §2.1), the two weight fields, revision_notes, and the Board Plan.
					# Rebuilding the site from this app would not have reproduced them.
					"Customer Product Specification",
					# Dies carries four: the derived Die Name and the three
					# layout fields the form script draws into (the column
					# break plus the two HTML canvases). Custom Fields rather
					# than DocFields because Frappe Cloud blocks DocField
					# writes, so this is the only shape that is identical
					# live and in the repo.
					"Dies",
				]
			]
		],
	},
	{
		# Computer paper Production Spec tab on Item (sets per carton, parts, colour
		# code, colour/sheet/gsm per part). Filtered by name, not by dt, so this app
		# never exports or overwrites Item fields owned by other apps.
		"dt": "Custom Field",
		"filters": [["name", "like", "Item-cp\\_%"]],
	},
	{
		# Carton Spec tab on Item (type, size, ply, flute, joint, print, blank, board
		# layers), shown only for item groups whose name contains "Carton" (incl. Empty Cartons).
		"dt": "Custom Field",
		"filters": [["name", "like", "Item-ctn\\_%"]],
	},
	{
		# CPS form behaviour that lives as Client Script records rather than in the
		# bundled JS. The Board Plan script is deliberately NOT here — it moved into
		# customer_product_specification.js so it has a single source of truth.
		# Being a fixture means migrate overwrites Desk edits to these two.
		"dt": "Client Script",
		"filters": [["dt", "in", ["Customer Product Specification"]]],
	},
	# No Item Client Script fixture: the live "Item - Carton Blank Size" script
	# (11/12/2026) is a stopgap until this app ships public/js/item_carton.js.
	# Disable it after the deploy so the form does not run the formula twice.
]

# Boot Session
# ------------
# boot_session = "production_log.boot.boot_session"
