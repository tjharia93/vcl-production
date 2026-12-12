// "Create BOM" on the Item (Tanuj 12/12/2026): build a product's BOM from a dialog
// instead of the BOM form. One builder per product type; cartons only for now.
// A builder = { applies(frm), dialog(frm) }. To add computer paper, labels, ETR or
// monobox later, add an entry to BUILDERS; the button picks the first that applies.
(() => {
	const COMPANY_DEFAULT = () => frappe.defaults.get_user_default("Company");
	const esc = (s) => frappe.utils.escape_html(String(s == null ? "" : s));

	// ---- shared: create the BOM, optionally submit and make it the default ----
	const createBom = async (frm, items, operations, submitDefault) => {
		// One line per item: layers cut from the same reel item are summed.
		const merged = {};
		items.forEach((r) => {
			if (!r.item_code || !(flt(r.qty) > 0)) return;
			merged[r.item_code] = (merged[r.item_code] || 0) + flt(r.qty);
		});
		const lines = Object.entries(merged).map(([item_code, qty]) => ({ item_code, qty: flt(qty, 6) }));
		if (!lines.length) frappe.throw(__("Add at least one raw material with a quantity."));
		const ops = operations.filter((o) => o.operation && o.workstation)
			.map((o) => ({ operation: o.operation, workstation: o.workstation, time_in_mins: flt(o.time_in_mins) || 0.05 }));
		const doc = {
			doctype: "BOM",
			item: frm.doc.name,
			company: COMPANY_DEFAULT(),
			quantity: 1,
			is_active: 1,
			is_default: 0,
			allow_alternative_item: 1,
			rm_cost_as_per: "Valuation Rate",
			with_operations: ops.length ? 1 : 0,
			items: lines,
			operations: ops,
		};
		let saved = (await frappe.call({ method: "frappe.client.insert", args: { doc }, freeze: true, freeze_message: __("Creating BOM…") })).message;
		if (submitDefault) {
			saved = (await frappe.call({ method: "frappe.client.submit", args: { doc: saved }, freeze: true })).message;
			await frappe.call({ method: "frappe.client.set_value", args: { doctype: "BOM", name: saved.name, fieldname: "is_default", value: 1 } });
		}
		frappe.show_alert({ message: __("BOM {0} {1}", [saved.name, submitDefault ? "submitted and set as default" : "saved as draft"]), indicator: "green" });
		frappe.set_route("Form", "BOM", saved.name);
	};

	// ---- cartons ----
	const CARTON_ROUTE = [
		["Corrugation", "Corrugator 01"],
		["Sheeting", "Sheeting Machine 01"],
		["Pasting", "Pasting 01"],
		["Creasing", "Creasing 01"],
		["Printing", "SM102"],
		["Slotting", "Slotter 01"],
		["Stitching", "Stitcher 01"],
	];
	const DEFAULT_BOARD = "BROWN TEST LINER-1200-125";
	const TAKE_UP = { B: 1.36, C: 1.45, E: 1.25 };

	const carton = {
		applies: (frm) => (frm.doc.item_group || "").includes("Carton"),
		async dialog(frm) {
			const d0 = frm.doc;
			const grams = flt(d0.ctn_weight_g);
			if (!grams) {
				frappe.msgprint(__("Fill the Carton Spec tab first (type, size and board) so the carton weight is worked out."));
				frm.scroll_to_field("ctn_carton_type");
				return;
			}
			// Defaults from the current default BOM, if any: its board item and inks.
			let oldBoard = DEFAULT_BOARD, oldInks = [];
			if (d0.default_bom) {
				const b = await frappe.db.get_doc("BOM", d0.default_bom);
				const board = (b.items || []).find((r) => !(r.item_code || "").toUpperCase().startsWith("INK"));
				if (board) oldBoard = board.item_code;
				oldInks = (b.items || []).filter((r) => (r.item_code || "").toUpperCase().startsWith("INK"))
					.map((r) => ({ item_code: r.item_code, grams: flt((r.qty / (b.quantity || 1)) * 1000, 3) }));
			}
			const k = TAKE_UP[(d0.ctn_flute || "").toUpperCase()] || TAKE_UP.B;
			const n = d0.ctn_ply === "5" ? 5 : d0.ctn_ply === "SFK" ? 2 : 3;
			const layers = [];
			for (let i = 1; i <= n; i++) {
				const gsm = cint(d0["ctn_layer_" + i + "_gsm"]);
				const fluting = i % 2 === 0;
				layers.push({ layer: `Layer ${i}${fluting ? " (fluting)" : i === 1 ? " (outside)" : ""}`, gsm, item_code: oldBoard, share: gsm * (fluting ? k : 1) });
			}
			const totalShare = layers.reduce((a, l) => a + l.share, 0) || 1;
			const boardRows = (waste) => layers.map((l) => ({
				layer: l.layer, gsm: l.gsm, item_code: l.item_code,
				kg: flt((grams / 1000) * (1 + flt(waste) / 100) * (l.share / totalShare), 5),
			}));
			const printed = d0.ctn_print === "Printed";
			const nInk = Math.max(cint(d0.ctn_print_colours), oldInks.length);
			const inkRows = printed ? Array.from({ length: nInk }, (_, i) => oldInks[i] || { item_code: "", grams: 0.25 }) : [];
			const routeRows = CARTON_ROUTE.filter(([op]) => printed || op !== "Printing")
				.map(([operation, workstation]) => ({ operation, workstation, time_in_mins: 0.05 }));

			const d = new frappe.ui.Dialog({
				title: __("Create BOM: {0}", [d0.item_name || d0.name]),
				size: "extra-large",
				fields: [
					{ fieldtype: "HTML", fieldname: "head", options:
						`<div class="small text-muted">One BOM for <b>1 carton</b>. Board weight <b>${esc(grams)} g</b> from the Carton Spec tab` +
						` (${esc(d0.ctn_auto_style || d0.ctn_carton_type)}, blank ${esc(d0.ctn_blank_length_mm)} × ${esc(d0.ctn_blank_width_mm)} mm + trim), split across the layers by their weight.</div>` },
					{ fieldtype: "Section Break", label: __("1. Board") },
					{ fieldtype: "Float", fieldname: "waste", label: __("Waste allowance (%)"), default: 0,
						description: __("Added on top of the board weight."),
						change: () => {
							const fresh = boardRows(d.get_value("waste"));
							(d.fields_dict.board.df.data || []).forEach((r, i) => { if (fresh[i]) r.kg = fresh[i].kg; });
							d.fields_dict.board.grid.refresh();
						} },
					{ fieldtype: "Table", fieldname: "board", label: __("Board by layer"), cannot_add_rows: true, in_place_edit: true,
						data: boardRows(0), get_data: () => boardRows(0),
						fields: [
							{ fieldtype: "Data", fieldname: "layer", label: __("Layer"), in_list_view: 1, read_only: 1, columns: 2 },
							{ fieldtype: "Int", fieldname: "gsm", label: "GSM", in_list_view: 1, read_only: 1, columns: 1 },
							{ fieldtype: "Link", fieldname: "item_code", label: __("Reel item"), options: "Item", in_list_view: 1, reqd: 1, columns: 5 },
							{ fieldtype: "Float", fieldname: "kg", label: __("Kg per carton"), in_list_view: 1, precision: 5, columns: 2 },
						] },
					...(printed ? [
						{ fieldtype: "Section Break", label: __("2. Ink") },
						{ fieldtype: "Table", fieldname: "ink", label: __("Ink per colour"), in_place_edit: true, data: inkRows, get_data: () => inkRows,
							fields: [
								{ fieldtype: "Link", fieldname: "item_code", label: __("Ink item"), options: "Item", in_list_view: 1, columns: 6,
									get_query: () => ({ filters: { item_code: ["like", "INK%"] } }) },
								{ fieldtype: "Float", fieldname: "grams", label: __("Grams per carton"), in_list_view: 1, columns: 3 },
							] },
					] : []),
					{ fieldtype: "Section Break", label: printed ? __("3. Route") : __("2. Route") },
					{ fieldtype: "Table", fieldname: "route", label: __("Operations in order (delete any this job skips)"), in_place_edit: true,
						data: routeRows, get_data: () => routeRows,
						fields: [
							{ fieldtype: "Link", fieldname: "operation", label: __("Operation"), options: "Operation", in_list_view: 1, reqd: 1, columns: 4 },
							{ fieldtype: "Link", fieldname: "workstation", label: __("Workstation"), options: "Workstation", in_list_view: 1, reqd: 1, columns: 4 },
							{ fieldtype: "Float", fieldname: "time_in_mins", label: __("Minutes per carton"), in_list_view: 1, columns: 2 },
						] },
					{ fieldtype: "Section Break", label: __("Finish") },
					{ fieldtype: "Check", fieldname: "submit_default", label: __("Submit and make it the default BOM"), default: 0,
						description: __("Leave unticked to get a draft you can check first. Allow Alternative Item is always ticked.") },
				],
				primary_action_label: __("Create BOM"),
				async primary_action(v) {
					const board = d.fields_dict.board.df.data || [];
					const ink = printed ? (d.fields_dict.ink.df.data || []) : [];
					const route = d.fields_dict.route.df.data || [];
					const items = board.map((r) => ({ item_code: r.item_code, qty: r.kg }))
						.concat(ink.map((r) => ({ item_code: r.item_code, qty: flt(r.grams) / 1000 })));
					d.hide();
					await createBom(frm, items, route, v.submit_default);
				},
			});
			d.show();
		},
	};

	const BUILDERS = [carton];

	frappe.ui.form.on("Item", {
		refresh(frm) {
			if (frm.is_new()) return;
			const b = BUILDERS.find((x) => x.applies(frm));
			if (!b) return;
			frm.add_custom_button(__("Create BOM"), () => b.dialog(frm), __("Create"));
		},
	});
})();
