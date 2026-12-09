// Copyright (c) 2026, VCL and contributors
// Buttons for cutover: a dry run that files nothing, and a preview of tonight's lessons.

frappe.ui.form.on("Capture Reader Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Dry Run (20 captures)"), () => {
			frappe.confirm(
				__("Read 20 recent captures that already have approved lines, file nothing, and save what was read as a File? This uses the Claude API key."),
				() => frappe.call("production_log.capture_reader.jobs.start_dry_run", { captures: 20 }).then((r) => frappe.msgprint(r.message))
			);
		});
		frm.add_custom_button(__("Preview Lessons"), () => {
			frappe.call({ method: "production_log.capture_reader.jobs.learn_now", args: { dry_run: 1 }, freeze: true }).then((r) =>
				frappe.msgprint("<pre>" + frappe.utils.escape_html(JSON.stringify(r.message, null, 1)) + "</pre>")
			);
		});
		frm.add_custom_button(__("Preview Auto-approval"), () => {
			frappe.call({ method: "production_log.capture_reader.jobs.auto_approve_preview", freeze: true }).then((r) => {
				const names = (r.message && r.message.would_approve) || [];
				frappe.msgprint(names.length ? __("The next run would approve {0} line(s):", [names.length]) + "<br>" + names.join(", ") : __("Nothing to approve right now."));
			});
		});
	},
});
