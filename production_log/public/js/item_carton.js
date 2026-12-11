// Carton Spec tab: blank length and width follow the carton type and dimensions.
// The fields are read-only; the Item validate hook
// (production_log.job_card_tracking.item_carton_blank) is the authority and
// uses the same board plan as the Customer Product Specification
// (cps_carton_board.py): flap = (W + 6) // 2, joint tab 30 mm.
(() => {
	const TAB = 30;
	const blank = (doc) => {
		const t = doc.ctn_carton_type || "";
		const L = cint(doc.ctn_length_mm), W = cint(doc.ctn_width_mm), H = cint(doc.ctn_height_mm);
		if (!t || t === "Die Cut" || doc.ctn_ply === "SFK" || L <= 0 || W <= 0) return [0, 0];
		if (t === "Tray") return [L + 2 * H, W + 2 * H];
		if (H <= 0) return [0, 0];
		const flap = Math.floor((W + 6) / 2);
		const length = 2 * L + 2 * W + TAB;
		return t === "1 Flap RSC" ? [length, H + flap] : [length, flap + H + flap];
	};
	const update = (frm) => {
		if (!(frm.doc.item_group || "").includes("Carton")) return;
		const [l, w] = blank(frm.doc);
		if (cint(frm.doc.ctn_blank_length_mm) !== l) frm.set_value("ctn_blank_length_mm", l);
		if (cint(frm.doc.ctn_blank_width_mm) !== w) frm.set_value("ctn_blank_width_mm", w);
	};
	const handlers = {};
	["ctn_carton_type", "ctn_ply", "ctn_length_mm", "ctn_width_mm", "ctn_height_mm", "item_group"]
		.forEach((f) => (handlers[f] = update));
	frappe.ui.form.on("Item", handlers);
})();
