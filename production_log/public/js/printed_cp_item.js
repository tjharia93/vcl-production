// Printed computer paper: create the customer's own Item from a pop-up.
//
// Tanuj 19/12/2026. On a Quotation or Sales Order line, picking the generic
// "Computer Paper Pre-Printed" item opens this pop-up. It collects the printed
// details and the server (production_log.job_card_tracking.printed_cp) creates a
// new Item for this customer's job, then the line is switched to it. No Customer
// Product Specification is made: the item goes Item > BOM > Work Order.
//
// The server checks the caller's role and every value; this screen only
// collects and cleans input.

(() => {
	const METHOD = "production_log.job_card_tracking.printed_cp";

	function party_of(frm) {
		if (frm.doctype === "Quotation") {
			return { party_type: frm.doc.quotation_to, party: frm.doc.party_name };
		}
		return { party_type: "Customer", party: frm.doc.customer };
	}

	function colour_code(values, parts) {
		const codes = { White: "W", Pink: "P", Yellow: "Y", Blue: "B", Green: "G" };
		let out = "";
		for (let i = 1; i <= parts; i++) out += codes[values[`part_${i}`]] || "?";
		return out;
	}

	function preview_name(ctx, values) {
		const form = (values.form_name || "").replace(/\s+/g, " ").trim() || "…";
		return `${ctx.party_name} - ${form} - ${ctx.size} - ${ctx.parts} Part - ${colour_code(values, ctx.parts)}`;
	}

	function open_dialog(frm, row, ctx) {
		const { party_type, party } = party_of(frm);
		const who = ctx.party_name || party;
		const colour_options = [""].concat(ctx.colours);
		const part_fields = [];
		for (let i = 1; i <= ctx.parts; i++) {
			if (i > 1) part_fields.push({ fieldtype: "Column Break" });
			part_fields.push({
				fieldname: `part_${i}`, label: __("Part {0}", [i]) + (i === 1 ? " " + __("(top)") : ""),
				fieldtype: "Select", options: colour_options.join("\n"),
				mandatory_depends_on: "eval:!doc.use_existing",
			});
		}

		const fields = [
			{ fieldtype: "Section Break", label: __("From the {0}", [__(frm.doctype)]) },
			{ fieldname: "who", label: __("Customer"), fieldtype: "Data", read_only: 1, default: who },
			{ fieldname: "size", label: __("Size"), fieldtype: "Data", read_only: 1, default: ctx.size },
			{ fieldtype: "Column Break" },
			{ fieldname: "picked", label: __("Picked item"), fieldtype: "Data", read_only: 1, default: ctx.item_code },
			{ fieldname: "parts", label: __("Parts"), fieldtype: "Int", read_only: 1, default: ctx.parts },
		];
		if ((ctx.existing || []).length) {
			fields.push(
				{ fieldtype: "Section Break", label: __("Already made for {0}", [who]) },
				{
					fieldname: "use_existing", label: __("Use one of these instead"), fieldtype: "Select",
					options: [""].concat(ctx.existing).join("\n"),
					description: __("Leave blank to make a new item."),
				},
			);
		}
		fields.push(
			{ fieldtype: "Section Break", label: __("The job"), depends_on: "eval:!doc.use_existing" },
			{
				fieldname: "form_name", label: __("Form name (what is printed on it)"), fieldtype: "Data",
				mandatory_depends_on: "eval:!doc.use_existing",
				description: __("Becomes part of the item name, for example Delivery Note."),
			},
			{ fieldtype: "Section Break", label: __("Paper colour of each part (top sheet first)"),
				depends_on: "eval:!doc.use_existing" },
			...part_fields,
			{ fieldtype: "Section Break", depends_on: "eval:!doc.use_existing" },
			{ fieldname: "print_colours", label: __("Number of print colours"), fieldtype: "Select",
				options: "1\n2\n3\n4\n5\n6", default: "1" },
			{ fieldtype: "Column Break" },
			{ fieldname: "numbering", label: __("Numbering required"), fieldtype: "Check" },
			{ fieldtype: "Section Break", label: __("Plates"), depends_on: "eval:!doc.use_existing" },
			{ fieldname: "plates", label: __("Customer pays for plates (adds a Plate Charge line)"),
				fieldtype: "Check", default: ctx.plate_item_exists ? 1 : 0, read_only: ctx.plate_item_exists ? 0 : 1,
				description: ctx.plate_item_exists ? "" : __("No Plate Charge item on this site.") },
			{ fieldname: "plate_count", label: __("Number of plates"), fieldtype: "Int", default: 1,
				depends_on: "plates", description: __("Defaults to the number of print colours.") },
			{ fieldtype: "Column Break" },
			{ fieldname: "plate_rate", label: __("Rate per plate (ex VAT)"), fieldtype: "Data",
				depends_on: "plates", default: ctx.plate_rate ? format_number(ctx.plate_rate, null, 2) : "" },
			{ fieldtype: "Section Break", label: __("Artwork and price"), depends_on: "eval:!doc.use_existing" },
			{ fieldname: "artwork", label: __("Artwork (optional, becomes the item image)"), fieldtype: "Attach Image" },
			{ fieldname: "price", label: __("Price per carton for {0} (ex VAT, optional)", [who]), fieldtype: "Data" },
			{ fieldtype: "Column Break" },
			{ fieldname: "notes", label: __("Notes (perforation, punching…)"), fieldtype: "Small Text" },
			{ fieldtype: "Section Break", label: __("Item to be created"), depends_on: "eval:!doc.use_existing" },
			{ fieldname: "name_preview", fieldtype: "HTML" },
		);

		const d = new frappe.ui.Dialog({
			title: __("New printed computer paper item"),
			size: "large",
			fields,
			primary_action_label: __("Create item"),
			primary_action(values) {
				if (values.use_existing) {
					d.hide();
					switch_line(frm, row, { item_code: values.use_existing, existed: true });
					return;
				}
				const colours = [];
				for (let i = 1; i <= ctx.parts; i++) colours.push(values[`part_${i}`]);
				const payload = {
					item_code: ctx.item_code, party_type, party,
					price_list: frm.doc.selling_price_list,
					form_name: values.form_name, colours,
					print_colours: values.print_colours, numbering: values.numbering ? 1 : 0,
					plates: values.plates ? 1 : 0, plate_count: values.plate_count,
					plate_rate: values.plate_rate, artwork: values.artwork,
					price: values.price, notes: values.notes,
				};
				d.get_primary_btn().prop("disabled", true);
				frappe.call({
					method: `${METHOD}.create_item`,
					args: { payload: JSON.stringify(payload) },
					freeze: true,
					freeze_message: __("Creating the item…"),
				}).then((r) => {
					d.hide();
					switch_line(frm, row, r.message);
				}).always(() => d.get_primary_btn().prop("disabled", false));
			},
		});

		const refresh_preview = () => {
			const values = d.get_values(true) || {};
			d.fields_dict.name_preview.$wrapper.html(
				`<div style="background:var(--blue-50,#eef4fb);border:1px solid var(--blue-200,#cfe0f4);
				border-radius:6px;padding:10px 12px;font-weight:600">${frappe.utils.escape_html(preview_name(ctx, values))}</div>
				<div class="text-muted small" style="margin-top:6px">${__("House pack, UOM {0}, {1} only, no CPS. Replaces the line.", [row.uom || row.stock_uom || "Carton", frappe.utils.escape_html(who)])}</div>`);
		};
		["form_name"].concat([...Array(ctx.parts).keys()].map((i) => `part_${i + 1}`)).forEach((fn) => {
			d.fields_dict[fn].df.onchange = refresh_preview;
			d.fields_dict[fn].$input && d.fields_dict[fn].$input.on("input", refresh_preview);
		});
		d.fields_dict.print_colours.df.onchange = () => {
			d.set_value("plate_count", cint(d.get_value("print_colours")) || 1);
		};
		d.show();
		refresh_preview();
	}

	function switch_line(frm, row, res) {
		row.__printed_cp_done = 1;
		frappe.model.set_value(row.doctype, row.name, "item_code", res.item_code).then(() => {
			frappe.after_ajax(() => {
				if (res.price != null) frappe.model.set_value(row.doctype, row.name, "rate", res.price);
				if (res.plates && res.plate_item && !(frm.doc.items || []).some((r) => r.item_code === res.plate_item)) {
					const plate = frm.add_child("items");
					plate.__printed_cp_done = 1;
					frappe.model.set_value(plate.doctype, plate.name, "item_code", res.plate_item).then(() => {
						frappe.model.set_value(plate.doctype, plate.name, "qty", res.plate_count);
						frappe.after_ajax(() => {
							if (res.plate_rate != null) frappe.model.set_value(plate.doctype, plate.name, "rate", res.plate_rate);
							frm.refresh_field("items");
						});
					});
				}
				frm.refresh_field("items");
			});
		});
		frappe.show_alert({
			message: res.existed
				? __("Using {0}", [res.item_code])
				: __("Created {0}. Save the {1} to keep the change.", [res.item_code, __(frm.doctype)]),
			indicator: "green",
		}, 7);
	}

	function check_row(frm, row) {
		if (!row || !row.item_code || row.__printed_cp_done || frm.doc.docstatus !== 0) return;
		const { party_type, party } = party_of(frm);
		frappe.call({
			method: `${METHOD}.context`,
			args: { item_code: row.item_code, party_type, party, price_list: frm.doc.selling_price_list },
		}).then((r) => {
			const ctx = r.message || {};
			if (!ctx.generic) return;
			if (!party) {
				frappe.msgprint(__("Pick the customer first, then pick {0} again.", [row.item_code]));
				return;
			}
			if (!ctx.size || !ctx.parts) {
				frappe.msgprint(__("Cannot read the size and parts of {0}.", [row.item_code]));
				return;
			}
			open_dialog(frm, row, ctx);
		});
	}

	function add_button(frm) {
		if (frm.doc.docstatus !== 0) return;
		const rows = (frm.doc.items || []).filter((r) => (r.item_code || "").startsWith("Computer Paper Pre-Printed"));
		if (!rows.length) return;
		frm.add_custom_button(__("Printed computer paper item"), () => {
			rows.forEach((r) => (r.__printed_cp_done = 0));
			check_row(frm, rows[0]);
		}, __("Create"));
	}

	const line_events = {
		item_code(frm, cdt, cdn) {
			check_row(frm, locals[cdt][cdn]);
		},
	};
	frappe.ui.form.on("Quotation Item", line_events);
	frappe.ui.form.on("Sales Order Item", line_events);
	frappe.ui.form.on("Quotation", { refresh: add_button });
	frappe.ui.form.on("Sales Order", { refresh: add_button });
})();
