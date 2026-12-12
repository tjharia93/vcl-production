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
			// One BOM per item and kind (Tanuj 12/12/2026): other reel widths are Item
			// Alternatives, so older BOMs are deactivated, except one an open Work Order
			// still runs on. An item made both plain and printed keeps one of each: only
			// older BOMs of the same kind (with or without a Printing operation) go.
			const printedBom = (b) => (b.operations || []).some((o) => o.operation === "Printing");
			const isPrinted = printedBom(saved);
			const older = await frappe.db.get_list("BOM", {
				filters: { item: frm.doc.name, docstatus: 1, is_active: 1, name: ["!=", saved.name] }, fields: ["name"], limit: 50 });
			const kept = [];
			for (const { name } of older) {
				if (printedBom(await frappe.db.get_doc("BOM", name)) !== isPrinted) continue;
				const open = await frappe.db.get_list("Work Order", {
					filters: { bom_no: name, docstatus: ["<", 2], status: ["not in", ["Completed", "Stopped", "Closed", "Cancelled"]] }, fields: ["name"], limit: 1 });
				if (open.length) { kept.push(`${name} (${open[0].name})`); continue; }
				await frappe.call({ method: "frappe.client.set_value", args: { doctype: "BOM", name, fieldname: "is_active", value: 0 } });
			}
			if (kept.length) frappe.msgprint(__("Kept active until their Work Orders finish: {0}", [kept.join(", ")]));
		}
		frappe.show_alert({ message: __("BOM {0} {1}", [saved.name, submitDefault ? "submitted and set as default; older BOMs deactivated" : "saved as draft"]), indicator: "green" });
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
	const TRIM = 10;
	// Placeholder machine speeds (m/min) until Tanuj gives the real ones.
	const SPEED = { corrugator: 50, sheeter: 50, paster: 50 };
	// Reel items are named "<family>-<width mm>-<gsm>", e.g. BROWN TEST LINER-1200-125.
	const REEL = /^(.*)-(\d{3,4})-(\d{2,3})$/;
	const reelOf = (code) => {
		const m = REEL.exec(code || "");
		return m ? { family: m[1], width: cint(m[2]), gsm: m[3] } : null;
	};
	// Every enabled reel width of the same family and GSM: { width: item_code }.
	const RATE = {}; // valuation rate per kg of each reel item seen
	const reelWidths = async (code) => {
		const r = reelOf(code);
		if (!r) return {};
		const rows = await frappe.db.get_list("Item", {
			filters: { name: ["like", `${r.family}-%-${r.gsm}`], disabled: 0 }, fields: ["name", "valuation_rate"], limit: 200 });
		const map = {};
		rows.forEach(({ name, valuation_rate }) => {
			const x = reelOf(name);
			if (x && x.family === r.family && x.gsm === r.gsm) { map[x.width] = name; RATE[name] = flt(valuation_rate); }
		});
		return map;
	};
	// Reel options (Tanuj 12/12/2026): blanks run side by side with their width across
	// the reel; trim comes off the two reel edges only, not between blanks, so
	// ups = (reel - 2 x trim) // blank width. Board per carton = reel width / ups x sheet
	// length x grammage; corrugator, sheeter and paster metres per carton fall with the ups.
	const reelOptions = (widths, blankW, acrossMm, alongMm, netKg, speeds) => widths.map((W) => {
		const ups = Math.floor((W - 2 * TRIM) / blankW);
		if (!ups) return null;
		const used = ups * blankW + 2 * TRIM;
		const metres = alongMm / 1000 / ups;
		return {
			W, ups, used,
			trim: ((W - ups * blankW) / W) * 100,
			kg: netKg * (W / ups / acrossMm),
			corr: metres / (flt(speeds.corrugator) || SPEED.corrugator),
			sheet: metres / (flt(speeds.sheeter) || SPEED.sheeter),
			paste: metres / (flt(speeds.paster) || SPEED.paster),
		};
	}).filter(Boolean);

	const carton = {
		applies: (frm) => (frm.doc.item_group || "").includes("Carton"),
		async dialog(frm) {
			const d0 = frm.doc;
			const grams = flt(d0.ctn_weight_g);
			const bl = cint(d0.ctn_blank_length_mm), bw = cint(d0.ctn_blank_width_mm);
			if (!grams || !bl || !bw) {
				frappe.msgprint(__("Fill the Carton Spec tab first (type, size and board) so the blank and carton weight are worked out."));
				frm.scroll_to_field("ctn_carton_type");
				return;
			}
			const across = bw + 2 * TRIM, along = bl + 2 * TRIM, netKg = grams / 1000;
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

			// Reel widths on offer: those of the board item's family (all layers start on it).
			const families = {};
			for (const code of new Set(layers.map((l) => l.item_code))) families[code] = await reelWidths(code);
			const widths = Object.keys(families[oldBoard] || {}).map(cint).sort((a, b) => a - b);
			const speeds = { ...SPEED };
			let options = reelOptions(widths, bw, across, along, netKg, speeds);
			const best = () => options.slice().sort((a, b) =>
				(a.kg - b.kg) || ((a.W === reelOf(oldBoard)?.width ? 0 : 1) - (b.W === reelOf(oldBoard)?.width ? 0 : 1)) || (b.ups - a.ups))[0];
			let pick = best();

			const boardKg = () => (pick ? pick.kg : netKg);
			const boardRows = (waste) => layers.map((l) => ({
				layer: l.layer, gsm: l.gsm,
				item_code: (pick && (families[l.item_code] || {})[pick.W]) || l.item_code,
				kg: flt(boardKg() * (1 + flt(waste) / 100) * (l.share / totalShare), 5),
			}));
			const printed = d0.ctn_print === "Printed";
			const nInk = Math.max(cint(d0.ctn_print_colours), oldInks.length);
			const inkRows = printed ? Array.from({ length: nInk }, (_, i) => oldInks[i] || { item_code: "", grams: 0.25 }) : [];
			// Corrugation, Sheeting and Pasting run the big sheet, so their time per carton falls with the ups.
			const SHEET_OPS = { Corrugation: "corr", Sheeting: "sheet", Pasting: "paste" };
			const routeTime = (op) => (pick && SHEET_OPS[op] ? flt(pick[SHEET_OPS[op]], 4) : 0.05);
			const routeRows = CARTON_ROUTE.filter(([op]) => printed || op !== "Printing")
				.map(([operation, workstation]) => ({ operation, workstation, time_in_mins: routeTime(operation) }));

			const SHOW = 4;
			let showAll = false;
			const optionsHtml = () => {
				if (!widths.length) return `<div class="small text-muted">${esc(oldBoard)} is not named as a reel (family-width-gsm), so no reel options. Board = carton weight plus waste.</div>`;
				if (!options.length) return `<div class="small" style="color:#B45309;">The blank (${bw} mm) plus edge trim is wider than every ${esc(reelOf(oldBoard).family)} reel.</div>`;
				const low = Math.min(...options.map((o) => o.kg));
				// Least board first; the best few show, the rest behind "show all".
				const sorted = options.slice().sort((a, b) => (a.kg - b.kg) || (b.ups - a.ups) || (a.W - b.W));
				const shown = showAll ? sorted : sorted.filter((o, i) => i < SHOW || (pick && o.W === pick.W));
				const rows = shown.map((o) => {
					const on = pick && o.W === pick.W;
					return `<tr data-reel="${o.W}" style="cursor:pointer;${on ? "font-weight:700;background:#ECFDF5;" : ""}">` +
						`<td>${on ? "✓ " : ""}${o.W}</td><td>${o.ups}</td><td>${o.used}</td>` +
						`<td style="${o.trim > 10 ? "color:#B45309;" : ""}">${o.trim.toFixed(1)}%</td>` +
						`<td>${(o.kg * 1000).toFixed(1)}${Math.abs(o.kg - low) < 1e-9 ? " ★" : ""}</td>` +
						(() => { const rate = RATE[(families[oldBoard] || {})[o.W]] || 0;
							return rate ? `<td>${(o.kg * rate).toFixed(2)}</td>` : `<td style="color:#B45309;">no rate: costs 0</td>`; })() +
						`<td>${o.corr.toFixed(4)}</td><td>${o.sheet.toFixed(4)}</td><td>${o.paste.toFixed(4)}</td></tr>`;
				}).join("");
				return `<div class="small text-muted" style="margin-bottom:4px;">Blank ${bw} × ${bl} mm, width across the reel, blanks side by side with ${TRIM} mm trim on each reel edge only; sheet length ${along} mm (${TRIM} mm trim each end). ` +
					`Net carton ${grams} g. ★ = least board. Click a row to use that reel.</div>` +
					`<div style="overflow-x:auto;"><table class="table table-bordered table-sm" style="font-size:12px;margin:0;">` +
					`<tr><th>Reel (mm)</th><th>Ups</th><th>Width used</th><th>Trimmed off (2 edges + left over)</th><th>Board g per carton</th><th>Board cost per carton</th>` +
					`<th>Corrugator min per carton</th><th>Sheeter min per carton</th><th>Paster min per carton</th></tr>${rows}</table></div>` +
					(sorted.length > SHOW ? `<a class="small" data-toggle-reels="1" style="cursor:pointer;">${showAll ? "Show the best " + SHOW + " only" : "Show all " + sorted.length + " reel widths"}</a>` : "");
			};

			const d = new frappe.ui.Dialog({
				title: __("Create BOM: {0}", [d0.item_name || d0.name]),
				size: "extra-large",
				fields: [
					{ fieldtype: "HTML", fieldname: "head", options:
						`<div class="small text-muted">One BOM for <b>1 carton</b> (${esc(d0.ctn_auto_style || d0.ctn_carton_type)}). Board comes from the reel you pick below, split across the layers by their weight.</div>` },
					{ fieldtype: "Section Break", label: __("1. Reel width") },
					{ fieldtype: "Float", fieldname: "corr_speed", label: __("Corrugator speed (m/min)"), default: SPEED.corrugator,
						description: __("Placeholder until the real speed is known."), change: () => recalc() },
					{ fieldtype: "Column Break" },
					{ fieldtype: "Float", fieldname: "sheet_speed", label: __("Sheeter speed (m/min)"), default: SPEED.sheeter,
						description: __("Placeholder until the real speed is known."), change: () => recalc() },
					{ fieldtype: "Column Break" },
					{ fieldtype: "Float", fieldname: "paste_speed", label: __("Paster speed (m/min)"), default: SPEED.paster,
						description: __("Placeholder until the real speed is known."), change: () => recalc() },
					{ fieldtype: "Section Break" },
					{ fieldtype: "HTML", fieldname: "reels" },
					{ fieldtype: "Section Break", label: __("2. Board") },
					{ fieldtype: "Float", fieldname: "waste", label: __("Extra waste (%)"), default: 0,
						description: __("Start-up and damage, on top of the reel edge trim above."),
						change: () => applyPick() },
					{ fieldtype: "Table", fieldname: "board", label: __("Board by layer"), cannot_add_rows: true, in_place_edit: true,
						data: boardRows(0), get_data: () => boardRows(0),
						fields: [
							{ fieldtype: "Data", fieldname: "layer", label: __("Layer"), in_list_view: 1, read_only: 1, columns: 2 },
							{ fieldtype: "Int", fieldname: "gsm", label: "GSM", in_list_view: 1, read_only: 1, columns: 1 },
							{ fieldtype: "Link", fieldname: "item_code", label: __("Reel item"), options: "Item", in_list_view: 1, reqd: 1, columns: 5 },
							{ fieldtype: "Float", fieldname: "kg", label: __("Kg per carton"), in_list_view: 1, precision: 5, columns: 2 },
						] },
					...(printed ? [
						{ fieldtype: "Section Break", label: __("3. Ink") },
						{ fieldtype: "Table", fieldname: "ink", label: __("Ink per colour"), in_place_edit: true, data: inkRows, get_data: () => inkRows,
							fields: [
								{ fieldtype: "Link", fieldname: "item_code", label: __("Ink item"), options: "Item", in_list_view: 1, columns: 6,
									get_query: () => ({ filters: { item_code: ["like", "INK%"] } }) },
								{ fieldtype: "Float", fieldname: "grams", label: __("Grams per carton"), in_list_view: 1, columns: 3 },
							] },
					] : []),
					{ fieldtype: "Section Break", label: printed ? __("4. Route") : __("3. Route") },
					{ fieldtype: "Table", fieldname: "route", label: __("Operations in order (delete any this job skips). Corrugation, Sheeting and Pasting follow the reel."), in_place_edit: true,
						data: routeRows, get_data: () => routeRows,
						fields: [
							{ fieldtype: "Link", fieldname: "operation", label: __("Operation"), options: "Operation", in_list_view: 1, reqd: 1, columns: 4 },
							{ fieldtype: "Link", fieldname: "workstation", label: __("Workstation"), options: "Workstation", in_list_view: 1, reqd: 1, columns: 4 },
							{ fieldtype: "Float", fieldname: "time_in_mins", label: __("Minutes per carton"), in_list_view: 1, precision: 4, columns: 2 },
						] },
					{ fieldtype: "Section Break", label: __("Finish") },
					{ fieldtype: "Check", fieldname: "submit_default", label: __("Submit and make it the default BOM"), default: 0,
						description: __("Replaces this item's other BOMs (deactivated, unless an open Work Order uses one). Leave unticked to get a draft you can check first. Allow Alternative Item is always ticked, so the other reel widths can be swapped in on the Work Order.") },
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
			// Picking a reel sets the board items and kg, and the corrugator and sheeter times.
			const applyPick = () => {
				const fresh = boardRows(d.get_value("waste"));
				(d.fields_dict.board.df.data || []).forEach((r, i) => { if (fresh[i]) { r.kg = fresh[i].kg; r.item_code = fresh[i].item_code; } });
				d.fields_dict.board.grid.refresh();
				(d.fields_dict.route.df.data || []).forEach((r) => {
					if (SHEET_OPS[r.operation]) r.time_in_mins = routeTime(r.operation);
				});
				d.fields_dict.route.grid.refresh();
				d.fields_dict.reels.$wrapper.html(optionsHtml());
			};
			const recalc = () => {
				speeds.corrugator = d.get_value("corr_speed");
				speeds.sheeter = d.get_value("sheet_speed");
				speeds.paster = d.get_value("paste_speed");
				options = reelOptions(widths, bw, across, along, netKg, speeds);
				if (pick) pick = options.find((o) => o.W === pick.W) || best();
				applyPick();
			};
			d.fields_dict.reels.$wrapper.html(optionsHtml());
			d.fields_dict.reels.$wrapper.on("click", "tr[data-reel]", function () {
				pick = options.find((o) => o.W === cint(this.dataset.reel)) || pick;
				applyPick();
			});
			d.fields_dict.reels.$wrapper.on("click", "a[data-toggle-reels]", () => {
				showAll = !showAll;
				d.fields_dict.reels.$wrapper.html(optionsHtml());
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
