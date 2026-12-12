// Carton Spec tab: blank length and width follow the carton type and dimensions,
// and a flat-blank drawing (field ctn_blank_drawing) shows how they were built.
// The size fields are read-only; the Item validate hook
// (production_log.job_card_tracking.item_carton_blank) is the authority and
// uses the same board plan as the Customer Product Specification
// (cps_carton_board.py): flap = (W + 6) // 2, joint tab 30 mm, tray = L+2H x W+2H.
(() => {
	const TAB = 30, TRIM = 10, MAX_REEL = 1500, AUTO = "Open Top (auto)";
	const rawBlank = (t, doc) => {
		const L = cint(doc.ctn_length_mm), W = cint(doc.ctn_width_mm), H = cint(doc.ctn_height_mm);
		if (!t || t === "Die Cut" || doc.ctn_ply === "SFK" || L <= 0 || W <= 0) return [0, 0];
		if (t === "Tray") return [L + 2 * H, W + 2 * H];
		if (H <= 0) return [0, 0];
		const flap = Math.floor((W + 6) / 2);
		const length = 2 * L + 2 * W + TAB;
		return t === "1 Flap RSC" ? [length, H + flap] : [length, flap + H + flap];
	};
	// Open Top (auto), Tanuj 12/12/2026: tray or 1 flap, whichever takes less board
	// (planned sheet = blank + trim). Must fit the reel; a tie goes to the tray.
	const openTop = (doc) => {
		const options = ["Tray", "1 Flap RSC"].map((style) => {
			const [l, w] = rawBlank(style, doc);
			const area = ((l + 2 * TRIM) * (w + 2 * TRIM)) / 1e6;
			return { style, l, w, area, fits: l > 0 && Math.min(l, w) + 2 * TRIM <= MAX_REEL };
		}).filter((o) => o.l > 0);
		const usable = options.filter((o) => o.fits);
		if (!usable.length) return { style: "", options, saving: 0 };
		const best = usable.reduce((a, b) => (b.area < a.area ? b : a));
		const worst = Math.max(...usable.map((o) => o.area));
		return { style: best.style, options, saving: worst ? Math.round(((worst - best.area) / worst) * 1000) / 10 : 0 };
	};
	const effective = (doc) => (doc.ctn_carton_type === AUTO ? openTop(doc).style : doc.ctn_carton_type || "");
	const dims = (doc) => ({
		t: effective(doc),
		L: cint(doc.ctn_length_mm),
		W: cint(doc.ctn_width_mm),
		H: cint(doc.ctn_height_mm),
	});
	const blank = (doc) => rawBlank(effective(doc), doc);
	// Weight per carton (g) = planned sheet (blank + trim) x board grammage.
	// Flute take-up: B 1.36 is VCL's (carton BOMs, 125/125/125 B = 420 g/m2); C, E typical.
	const TAKE_UP = { B: 1.36, C: 1.45, E: 1.25 };
	const grammage = (doc) => {
		const g = (n) => flt(doc["ctn_layer_" + n + "_gsm"]);
		const k = TAKE_UP[(doc.ctn_flute || "").toUpperCase()] || TAKE_UP.B;
		if (doc.ctn_ply === "SFK") return g(1) + g(2) * k;
		let t = g(1) + g(2) * k + g(3);
		if (doc.ctn_ply === "5") t += g(4) * k + g(5);
		return t;
	};
	const weightG = (doc) => {
		const l = cint(doc.ctn_blank_length_mm), w = cint(doc.ctn_blank_width_mm);
		if (!l || !w) return 0;
		return Math.round(((l + 2 * TRIM) * (w + 2 * TRIM) / 1e6) * grammage(doc) * 10) / 10;
	};
	const setWeight = (frm) => {
		const g = weightG(frm.doc);
		if (flt(frm.doc.ctn_weight_g) !== g) frm.set_value("ctn_weight_g", g);
		if (g) {
			const kg = Math.round(g * 10) / 10000;
			if (flt(frm.doc.weight_per_unit) !== kg) frm.set_value("weight_per_unit", kg);
			if (frm.doc.weight_uom !== "Kg") frm.set_value("weight_uom", "Kg");
		}
		bomCheck(frm);
	};
	// Check against the default BOM's board (every non-ink line in Kg), never overwriting it.
	const bomCheck = (frm) => {
		const f = frm.fields_dict.ctn_bom_check;
		if (!f || !f.$wrapper) return;
		const g = flt(frm.doc.ctn_weight_g);
		if (!frm.doc.default_bom || !g) return f.$wrapper.html("");
		frappe.db.get_doc("BOM", frm.doc.default_bom).then((bom) => {
			const qty = flt(bom.quantity) || 1;
			const kg = (bom.items || []).filter((r) => !(r.item_code || "").toUpperCase().startsWith("INK") && (r.stock_uom || "").toLowerCase() === "kg")
				.reduce((a, r) => a + flt(r.stock_qty), 0) / qty;
			if (!kg) return f.$wrapper.html(`<div class="small text-muted">BOM ${frappe.utils.escape_html(bom.name)} has no board in Kg to compare.</div>`);
			// The BOM charges the reel width used (edge trim) plus waste, so it sits above
			// the net carton; amber only when it is below the carton or far above it.
			const bomG = kg * 1000, gap = ((bomG - g) / g) * 100, big = gap < -2 || gap > 30;
			const note = gap < -2 ? `${gap.toFixed(0)}%: less board than the carton needs. Check the BOM.`
				: gap > 30 ? `+${gap.toFixed(0)}% over the net carton: check the reel width and waste.`
				: `${gap >= 0 ? "+" : ""}${gap.toFixed(1)}% over the net carton (reel edge trim and waste).`;
			f.$wrapper.html(`<div class="small" style="padding:6px 8px;border-radius:4px;background:${big ? "#FFF7ED" : "#F0FDF4"};border-left:3px solid ${big ? "#F59E0B" : "#0E9E5A"};">` +
				`BOM board: <b>${bomG.toFixed(1)} g</b> per carton (${frappe.utils.escape_html(bom.name)}) · ${big ? `<b>${note}</b>` : note}</div>`);
		});
	};

	// ---- drawing -------------------------------------------------------------
	const BLUE = "#2B3990", CREASE = "#E8590C", INK = "#1F2937", MUTED = "#6B7280";
	const esc = (s) => frappe.utils.escape_html(String(s));
	const rect = (x, y, w, h, fill, label) =>
		`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${INK}" stroke-width="1.2"/>` +
		(label && w > 40 && h > 14
			? `<text x="${x + w / 2}" y="${y + h / 2}" text-anchor="middle" dominant-baseline="middle" font-size="11" fill="${INK}">${esc(label)}</text>`
			: "");
	const crease = (x1, y1, x2, y2) =>
		`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${CREASE}" stroke-width="1.3" stroke-dasharray="6,4"/>`;
	const txt = (x, y, s, opts = "") =>
		`<text x="${x}" y="${y}" font-size="11" fill="${MUTED}" ${opts}>${esc(s)}</text>`;
	const dimH = (x1, x2, y, label) =>
		`<line x1="${x1}" y1="${y}" x2="${x2}" y2="${y}" stroke="${BLUE}" stroke-width="1" marker-start="url(#ca)" marker-end="url(#ca)"/>` +
		`<text x="${(x1 + x2) / 2}" y="${y - 5}" text-anchor="middle" font-size="12" font-weight="700" fill="${BLUE}">${esc(label)}</text>`;
	const dimV = (y1, y2, x, label) =>
		`<line x1="${x}" y1="${y1}" x2="${x}" y2="${y2}" stroke="${BLUE}" stroke-width="1" marker-start="url(#ca)" marker-end="url(#ca)"/>` +
		`<text x="${x - 6}" y="${(y1 + y2) / 2}" text-anchor="middle" font-size="12" font-weight="700" fill="${BLUE}" transform="rotate(-90 ${x - 6} ${(y1 + y2) / 2})">${esc(label)}</text>`;

	const autoSummary = (doc) => {
		const c = openTop(doc);
		if (!c.options.length) return "";
		const rows = c.options.map((o) =>
			`<tr${o.style === c.style ? ' style="font-weight:700;background:#ECFDF5;"' : ""}><td>${o.style === c.style ? "✓ " : ""}${esc(o.style)}</td>` +
			`<td>${o.l} × ${o.w}</td><td>${o.area.toFixed(3)} m²</td><td>${o.fits ? "" : "too wide for the reel"}</td></tr>`).join("");
		return `<div class="small" style="margin:0 0 8px;"><b>Open Top (auto):</b> ${c.style ? `cut as <b>${esc(c.style)}</b>, ${c.saving}% less board than the other style` : "neither style fits the reel"}.` +
			`<table class="table table-bordered table-sm" style="max-width:520px;margin-top:4px;font-size:11px;"><tr><th>Style</th><th>Blank (mm)</th><th>Board with trim</th><th></th></tr>${rows}</table></div>`;
	};

	// Die cut: no formula. Show the attached die design, the die and the blank typed or taken from it.
	const dieCut = (doc) => {
		const url = doc.ctn_die_drawing || "";
		const bl = cint(doc.ctn_blank_length_mm), bw = cint(doc.ctn_blank_width_mm);
		const facts = [
			doc.ctn_die ? `Die ${esc(doc.ctn_die)}` : "No die linked",
			bl && bw ? `blank ${bl} × ${bw} mm` : "blank size not entered",
		].join(" · ");
		let body;
		if (!url) {
			body = `<div class="text-muted small" style="padding:18px;">Attach the die design (PDF or image) in Die Drawing to see it here.</div>`;
		} else if (/\.(png|jpe?g|gif|webp|svg)$/i.test(url)) {
			body = `<a href="${encodeURI(url)}" target="_blank"><img src="${encodeURI(url)}" style="max-width:100%;max-height:420px;display:block;margin:auto;"></a>`;
		} else if (/\.pdf$/i.test(url)) {
			body = `<iframe src="${encodeURI(url)}#view=FitH" style="width:100%;height:440px;border:0;"></iframe>` +
				`<div class="small"><a href="${encodeURI(url)}" target="_blank">Open the die drawing</a></div>`;
		} else {
			body = `<div class="small" style="padding:12px;"><a href="${encodeURI(url)}" target="_blank">Open the die drawing</a></div>`;
		}
		return `<div style="border:1px solid #E5E7EB;border-radius:6px;background:#FAFAFA;padding:8px;margin:4px 0 8px;">` +
			`<div style="font-weight:700;color:${BLUE};margin-bottom:6px;">Die cut · ${facts}</div>${body}</div>`;
	};

	const svg = (doc) => {
		const { t, L, W, H } = dims(doc);
		const [bl, bw] = blank(doc);
		if (t === "Die Cut") return dieCut(doc);
		const autoNote = doc.ctn_carton_type === AUTO ? autoSummary(doc) : "";
		if (!bl || !bw) {
			const why = t === "Die Cut" ? "Die cut: no standard blank, follow the die drawing."
				: doc.ctn_ply === "SFK" ? "SFK: single-face board, no blank."
				: "Fill in carton type, length, width and height to see the blank.";
			return `<div class="text-muted small" style="padding:8px 0;">${esc(why)}</div>`;
		}
		const ox = 46, oy = 40, maxW = 600, maxH = 260;
		const s = Math.min(maxW / bl, maxH / bw);
		const X = (mm) => ox + mm * s, Y = (mm) => oy + mm * s;
		let body = "";
		const cols = [], rows = [];
		if (t === "Tray") {
			cols.push([0, H, "Wall"], [H, L, "Base"], [H + L, H, "Wall"]);
			rows.push([0, H, "wall"], [H, W, "base"], [H + W, H, "wall"]);
			cols.forEach(([cx, cw], i) => rows.forEach(([ry, rh], j) => {
				const corner = i !== 1 && j !== 1;
				const isBase = i === 1 && j === 1;
				const fill = corner ? "#F3F4F6" : isBase ? "#E7E0F4" : "#DDE1F2";
				const label = corner ? "ear" : isBase ? `Base ${L} × ${W}` : (i === 1 ? `${L} × ${H}` : `${H} × ${W}`);
				body += rect(X(cx), Y(ry), cw * s, rh * s, fill, label);
			}));
			body += crease(X(H), Y(0), X(H), Y(bw)) + crease(X(H + L), Y(0), X(H + L), Y(bw));
			body += crease(X(0), Y(H), X(bl), Y(H)) + crease(X(0), Y(H + W), X(bl), Y(H + W));
			body += txt(X(H / 2), Y(bw) + 16, `${H}`, 'text-anchor="middle"') +
				txt(X(H + L / 2), Y(bw) + 16, `${L}`, 'text-anchor="middle"') +
				txt(X(H + L + H / 2), Y(bw) + 16, `${H}`, 'text-anchor="middle"');
			body += txt(X(bl) + 6, Y(H / 2) + 4, `${H}`) + txt(X(bl) + 6, Y(H + W / 2) + 4, `${W}`) + txt(X(bl) + 6, Y(H + W + H / 2) + 4, `${H}`);
		} else {
			const one = t === "1 Flap RSC";
			const flap = Math.floor((W + 6) / 2);
			const panels = [[0, TAB, "Tab"], [TAB, L, `Front ${L}`], [TAB + L, W, `Side ${W}`], [TAB + L + W, L, `Back ${L}`], [TAB + 2 * L + W, W, `Side ${W}`]];
			const bodyY = one ? 0 : flap;
			for (const [px, pw, label] of panels) {
				const isTab = label === "Tab";
				body += rect(X(px), Y(bodyY), pw * s, H * s, isTab ? "#F7D8D8" : "#E2E4F4", isTab ? "" : label);
				if (isTab) continue;
				body += rect(X(px), Y(bodyY + H), pw * s, flap * s, "#DDE1F2", "flap");
				if (!one) body += rect(X(px), Y(0), pw * s, flap * s, "#DDE1F2", "flap");
			}
			for (const x of [TAB, TAB + L, TAB + L + W, TAB + 2 * L + W]) body += crease(X(x), Y(bodyY), X(x), Y(bodyY + H));
			body += crease(X(TAB), Y(bodyY + H), X(bl), Y(bodyY + H));
			if (!one) body += crease(X(TAB), Y(flap), X(bl), Y(flap));
			for (const [px, pw, label] of panels)
				body += txt(X(px + pw / 2), Y(bw) + 16, label === "Tab" ? `${TAB}` : `${pw}`, 'text-anchor="middle"');
			let yy = 0;
			for (const [h, lbl] of (one ? [[H, "H"], [flap, "flap"]] : [[flap, "flap"], [H, "H"], [flap, "flap"]])) {
				body += txt(X(bl) + 6, Y(yy + h / 2) + 4, `${h} ${lbl}`);
				yy += h;
			}
		}
		const w = Math.max(X(bl) + 70, 520), h = Y(bw) + 44;
		const head = dimH(X(0), X(bl), oy - 8, `Blank length ${bl} mm`);
		const side = dimV(Y(0), Y(bw), ox - 14, `Blank width ${bw} mm`);
		const note = `<text x="${ox}" y="${h - 8}" font-size="10" fill="${MUTED}">Inside ${L} × ${W} × ${H} mm · ${esc(t)} · orange dashes = creases</text>`;
		return `<div style="overflow-x:auto;margin:4px 0 8px;"><svg viewBox="0 0 ${w} ${h}" width="100%" style="max-width:${w}px;background:#FAFAFA;border:1px solid #E5E7EB;border-radius:6px;">` +
			`<defs><marker id="ca" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${BLUE}"/></marker></defs>` +
			head + side + body + note + `</svg></div>` + autoNote;
	};

	// Closed (assembled) carton: oblique view, L across the front, W receding, H up.
	const assembled = (doc) => {
		const { t, L, W, H } = dims(doc);
		const [bl] = blank(doc);
		if (!bl || H <= 0) return "";
		const open = t === "Tray" || t === "1 Flap RSC";
		const DX = 0.5, DY = 0.3;
		const s = Math.min(230 / (L + W * DX), 190 / (H + W * DY));
		const l = L * s, h = H * s, dx = W * s * DX, dy = W * s * DY;
		const ox = 56, oy = 26 + dy;
		const vw = ox + l + dx + 70, vh = oy + h + 50;
		const P = (pts) => pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
		const top = [[ox, oy], [ox + l, oy], [ox + l + dx, oy - dy], [ox + dx, oy - dy]];
		const right = [[ox + l, oy], [ox + l + dx, oy - dy], [ox + l + dx, oy - dy + h], [ox + l, oy + h]];
		let g = "";
		if (open) {
			// inside back wall and the far edge, seen through the open top
			g += `<polygon points="${P(top)}" fill="#C1C5E1" stroke="${INK}" stroke-width="1"/>`;
			g += `<polygon points="${P([[ox + dx, oy - dy], [ox + l + dx, oy - dy], [ox + l + dx, oy - dy + Math.min(h, dy * 2)], [ox + dx, oy - dy + Math.min(h, dy * 2)]])}" fill="#AEB4DA" stroke="none"/>`;
		} else {
			g += `<polygon points="${P(top)}" fill="#BCC2E5" stroke="${INK}" stroke-width="1.4"/>`;
			// outer flaps meet along the middle of the top
			g += `<line x1="${ox + dx / 2}" y1="${oy - dy / 2}" x2="${ox + l + dx / 2}" y2="${oy - dy / 2}" stroke="${INK}" stroke-width="1" stroke-dasharray="4,3"/>`;
		}
		g += `<polygon points="${P(right)}" fill="#C9CEEA" stroke="${INK}" stroke-width="1.4"/>`;
		g += `<rect x="${ox}" y="${oy}" width="${l}" height="${h}" fill="#D1D5ED" stroke="${INK}" stroke-width="1.6"/>`;
		if (open) g += `<polygon points="${P(top)}" fill="none" stroke="${INK}" stroke-width="1.4"/>`;
		// dimensions
		g += dimH(ox, ox + l, oy + h + 18, `L ${L}`);
		g += dimV(oy, oy + h, ox - 14, `H ${H}`);
		g += `<line x1="${ox + l + 8}" y1="${oy + h}" x2="${ox + l + dx + 8}" y2="${oy - dy + h}" stroke="${BLUE}" stroke-width="1" marker-start="url(#ca)" marker-end="url(#ca)"/>`;
		g += `<text x="${ox + l + dx / 2 + 14}" y="${oy + h - dy / 2 + 14}" font-size="12" font-weight="700" fill="${BLUE}">W ${W}</text>`;
		const cap = t === "Tray" ? "Tray, open top" : t === "1 Flap RSC" ? "Open top (1 flap)" : "Closed";
		g += `<text x="${(ox + (l + dx) / 2).toFixed(1)}" y="${vh - 8}" text-anchor="middle" font-size="11" fill="${MUTED}">${esc(cap)} · inside ${L} × ${W} × ${H} mm</text>`;
		return `<svg viewBox="0 0 ${vw.toFixed(0)} ${vh.toFixed(0)}" width="100%" style="max-width:${vw.toFixed(0)}px;background:#FAFAFA;border:1px solid #E5E7EB;border-radius:6px;">` +
			`<defs><marker id="ca" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${BLUE}"/></marker></defs>` + g + `</svg>`;
	};
	const both = (doc) => {
		const closed = assembled(doc);
		if (!closed) return svg(doc);
		return `<div style="display:flex;flex-wrap:wrap;gap:12px;align-items:flex-start;">` +
			`<div style="flex:1 1 240px;max-width:340px;">${closed}</div>` +
			`<div style="flex:3 1 360px;min-width:0;">${svg(doc)}</div></div>`;
	};

	const draw = (frm) => {
		const flat = frm.fields_dict.ctn_blank_drawing;
		const closed = frm.fields_dict.ctn_closed_drawing;
		if (closed && closed.$wrapper) {
			// Closed carton sits beside the size fields; the flat blank under the blank sizes.
			closed.$wrapper.html(assembled(frm.doc));
			if (flat && flat.$wrapper) flat.$wrapper.html(svg(frm.doc));
		} else if (flat && flat.$wrapper) {
			flat.$wrapper.html(both(frm.doc));
		}
	};
	const update = (frm) => {
		if (!(frm.doc.item_group || "").includes("Carton")) return;
		if (frm.doc.ctn_carton_type === "Die Cut") { setWeight(frm); return draw(frm); } // typed, or taken from the die
		const [l, w] = blank(frm.doc);
		if (cint(frm.doc.ctn_blank_length_mm) !== l) frm.set_value("ctn_blank_length_mm", l);
		if (cint(frm.doc.ctn_blank_width_mm) !== w) frm.set_value("ctn_blank_width_mm", w);
		const auto = frm.doc.ctn_carton_type === AUTO ? effective(frm.doc) : "";
		if ((frm.doc.ctn_auto_style || "") !== auto) frm.set_value("ctn_auto_style", auto);
		setWeight(frm);
		draw(frm);
	};
	const fromDie = (frm) => {
		if (!frm.doc.ctn_die) return draw(frm);
		frappe.db.get_value("Flatbed Die", frm.doc.ctn_die, ["blank_length", "blank_width"]).then((r) => {
			const d = (r && r.message) || {};
			if (cint(d.blank_length) && cint(d.blank_width)) {
				frm.set_value("ctn_blank_length_mm", cint(d.blank_length));
				frm.set_value("ctn_blank_width_mm", cint(d.blank_width));
			}
			draw(frm);
		});
	};
	const dieTyped = (frm) => { if (frm.doc.ctn_carton_type === "Die Cut") { setWeight(frm); draw(frm); } };
	const handlers = { refresh: (frm) => { draw(frm); bomCheck(frm); }, ctn_die: fromDie, ctn_die_drawing: draw,
		ctn_blank_length_mm: dieTyped, ctn_blank_width_mm: dieTyped, default_bom: bomCheck };
	["ctn_flute", "ctn_layer_1_gsm", "ctn_layer_2_gsm", "ctn_layer_3_gsm", "ctn_layer_4_gsm", "ctn_layer_5_gsm"]
		.forEach((f) => (handlers[f] = (frm) => (frm.doc.item_group || "").includes("Carton") && setWeight(frm)));
	["ctn_carton_type", "ctn_ply", "ctn_length_mm", "ctn_width_mm", "ctn_height_mm", "item_group"]
		.forEach((f) => (handlers[f] = update));
	frappe.ui.form.on("Item", handlers);
})();
