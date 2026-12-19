import frappe


def after_install():
	"""Run after app installation.

	Anything the app needs at install time belongs here, not in a patch:
	``install_app()`` marks every line of patches.txt as completed WITHOUT
	running it, so a patch that reaches outside the app's own doctypes never
	executes on a fresh site and migrate will never retry it — the Patch Log
	already says it is done.
	"""
	from production_log.patches.v9_0 import setup_monobox
	from production_log.patches.v10_4 import add_item_price_cps_field
	from production_log.production_floor import install as production_floor

	setup_monobox.execute()

	# The CPS price mirror's ownership mark on Item Price. Reaches outside the
	# app's own doctypes, so on a fresh site its patch is stamped done without
	# ever running — see this function's docstring. Idempotent; both routes may
	# run on the same site.
	add_item_price_cps_field.execute()

	# The Production Floor module seeds its own roles, Settings Single, machine
	# master and Select options. Called here rather than left to its patch for
	# the reason in this function's docstring: on a fresh install the patch is
	# stamped done without running.
	production_floor.after_install()

	# Always-on capture reading: its service user (a record outside the app's doctypes).
	from production_log.capture_reader.install import ensure_service_user

	ensure_service_user()

	# TRK-00342: the Release to Production role. Reaches outside the app's
	# doctypes (Role), so it is called here as well as from its patch.
	from production_log.patches.v10_7 import add_release_to_production_role

	add_release_to_production_role.execute()

	# CR21: packing permlevel rules. Needs the role above, so it runs after it.
	from production_log.patches.v10_7 import restrict_cp_packing_fields

	restrict_cp_packing_fields.execute()

	# Stream A (TRK-00432): Selling Settings / IQ fields, the CPS Approver role
	# and the eight approval rules. All reach outside the app - same trap.
	from production_log.patches.v11_0 import add_cps_gate_settings, seed_cps_approval, add_release_hold_reasons

	add_cps_gate_settings.execute()
	seed_cps_approval.execute()
	add_release_hold_reasons.execute()
	from production_log.job_card_tracking import cps_first_order_price
	cps_first_order_price.after_migrate()
	# Printed computer paper pop-up fields on Item (Production Spec tab).
	from production_log.job_card_tracking import printed_cp
	printed_cp.ensure_custom_fields()

	frappe.msgprint(
		"Production Log installed. "
		"Open the VCL Production workspace to start creating Customer "
		"Product Specifications and Job Cards."
	)


def after_migrate():
	"""Run at the end of every migrate, after fixtures have synced.

	The default print format Property Setter cannot be set from a patch. Frappe
	runs post_model_sync patches BEFORE sync_fixtures, so on the migrate that
	first ships a Print Format the patch looks for a record that does not exist
	yet, skips, and is then marked done forever. That is exactly what happened
	to the Monobox traveller on the 2026-08-05 deploy: the doctypes, workspace
	links and Custom Field options all landed, and the one step gated on the
	fixture silently did not.

	Idempotent — make_property_setter overwrites, and the guards make a missing
	target a no-op.
	"""
	from production_log.patches.v9_0 import setup_monobox
	from production_log.production_floor import install as production_floor

	setup_monobox.set_default_print_format()
	backfill_die_names()
	backfill_die_setup_status()
	retire_dies_stopgap_client_script()
	production_floor.after_migrate()
	from production_log.capture_reader.install import ensure_service_user

	ensure_service_user()
	# §1 grandfather stamp: runs here, not in a patch, so it retries on every
	# migrate until the migration authority is set and every spec is stamped.
	from production_log.job_card_tracking import cps_lifecycle
	cps_lifecycle.after_migrate()
	# Printed computer paper pop-up fields on Item. Runs here too: the
	# site already has the app installed, so after_install never fires on it.
	from production_log.job_card_tracking import printed_cp
	printed_cp.ensure_custom_fields()
	# Both v11_0 patches return early when their schema is absent at patch time
	# (post_model_sync on a first deploy is fine, but a stamped-not-run install
	# is not). Re-running them here is the retry path; both are idempotent.
	from production_log.patches.v11_0 import migrate_vat_inclusive_rows, seed_cps_approval
	seed_cps_approval.execute()
	migrate_vat_inclusive_rows.execute()
	# Existing submitted/cancelled orders already used the first-order allowance.
	# Runs after schema sync, and retries idempotently on subsequent migrations.
	from production_log.job_card_tracking import cps_first_order_price
	cps_first_order_price.after_migrate()


def backfill_die_names():
	"""Fill Die Name on dies saved before the field existed.

	Runs here, not in a patch: custom_die_name arrives with sync_fixtures,
	which Frappe runs AFTER post_model_sync patches — a patch would look for a
	field that does not exist yet, skip, and be marked done forever.

	Idempotent: only rows whose stored value differs are touched, and the
	write is a plain db_set so nothing re-validates or bumps modified.
	"""
	if not frappe.db.has_column("Dies", "custom_die_name"):
		return

	from production_log.job_card_tracking.doctype.dies.dies import get_die_name

	updated = 0
	fields = ["name", "length", "width", "across_ups", "round_ups", "teeth", "custom_die_name"]
	for die in frappe.get_all("Dies", fields=fields):
		derived = get_die_name(die.length, die.width, die.across_ups, die.round_ups, die.teeth)
		if (die.custom_die_name or "") == derived:
			continue
		frappe.db.set_value("Dies", die.name, "custom_die_name", derived, update_modified=False)
		updated += 1

	if updated:
		print(f"Dies: Die Name backfilled on {updated} record(s)")


def backfill_die_setup_status():
	"""Fill Setup Status on dies saved before the field existed.

	Same reasoning as backfill_die_names: the field arrives with
	sync_fixtures, which runs after post_model_sync patches, so a patch
	cannot do this.
	"""
	if not frappe.db.has_column("Dies", "custom_setup_status"):
		return

	from production_log.job_card_tracking.doctype.dies.dies import get_setup_status

	updated = 0
	fields = ["name", "length", "across_ups", "round_ups", "teeth", "custom_setup_status"]
	for die in frappe.get_all("Dies", fields=fields):
		derived = get_setup_status(die.length, die.across_ups, die.round_ups, die.teeth)
		if (die.custom_setup_status or "") == derived:
			continue
		frappe.db.set_value("Dies", die.name, "custom_setup_status", derived, update_modified=False)
		updated += 1

	if updated:
		print(f"Dies: Setup Status backfilled on {updated} record(s)")


def retire_dies_stopgap_client_script():
	"""Delete the transitional Client Scripts now that dies.js ships in the app.

	Created live on 2026-08-17 so the preview, layout and list status worked
	before this deploy. They carry the same code, guarded by
	``window.__VCL_DIES_VIZ__`` / ``window.__VCL_DIES_LIST__``,
	so leaving it would be harmless but duplicated — and a second copy of a
	form script is exactly how the two versions drift.
	"""
	names = [
		"Dies — Die Name, Preview & Layout (stopgap)",
		"Dies — List status (stopgap)",
	]
	for name in names:
		if frappe.db.exists("Client Script", name):
			frappe.delete_doc("Client Script", name, ignore_permissions=True)
			print(f"Deleted transitional Client Script: {name}")
	frappe.db.commit()
