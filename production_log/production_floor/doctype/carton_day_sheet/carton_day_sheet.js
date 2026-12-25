// Carton Day Sheet: the paper sheet as one phone page. Every tap calls the API; the form itself is never saved.
const CS_API = 'production_log.production_floor.carton_sheet.api';
const CS = {
	esc: (x) => frappe.utils.escape_html(x === null || x === undefined ? '' : String(x)),
	num: (x) => flt(x).toLocaleString('en-GB', { maximumFractionDigits: 2 }),
	st: (s) => (s === 'CORRUGATION' ? 'Corrugation and sheeting' : s),
	day: (d) => moment(d).format('ddd D MMM'),
	hm: (m) => (cint(m) >= 60 ? Math.floor(cint(m) / 60) + ' h ' + (cint(m) % 60) + ' min' : cint(m) + ' min'),
	call: (action, args, words) => frappe.call({ method: CS_API, type: 'POST', args: Object.assign({}, args, { action }), freeze: true, freeze_message: words || __('One moment') }).then((r) => r.message),
	btn: (label, act, k, cls) => `<button type="button" class="btn ${cls || 'btn-default'}" data-do="${act}"${k ? ` data-k="${CS.esc(k)}"` : ''}>${CS.esc(label)}</button>`,
	css: `<style>
.cs{font-size:15px;line-height:1.4;color:var(--text-color)}
.cs .cs-card{border:1px solid var(--border-color);border-radius:10px;padding:12px;margin:0 0 10px;background:var(--card-bg)}
.cs h4{font-size:16px;font-weight:600;margin:18px 0 8px}
.cs .cs-top{display:flex;justify-content:space-between;gap:10px;align-items:flex-start}
.cs .cs-grow{flex:1;min-width:0;overflow-wrap:anywhere}
.cs .cs-name{font-weight:600;overflow-wrap:anywhere}
.cs .cs-mute{color:var(--text-muted);font-size:13.5px}
.cs .cs-big{font-size:20px;font-weight:600;font-variant-numeric:tabular-nums}
.cs button{min-height:46px;border-radius:8px;font-size:15px;padding:8px 14px;white-space:normal}
.cs .cs-main{width:100%;min-height:52px;font-weight:600;margin-bottom:8px}
.cs .cs-two{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.cs .cs-two button{flex:1 1 96px}
.cs .cs-pill{white-space:nowrap;border-radius:999px;padding:3px 10px;font-size:13px;font-weight:600;background:var(--gray-100,#f3f3f3);color:var(--gray-800,#333)}
.cs .cs-run{background:var(--bg-green,#e4f5e9);color:var(--text-on-green,#14532d)}
.cs .cs-stop{background:var(--bg-red,#fdecea);color:var(--text-on-red,#8a1c12)}
.cs .cs-part{background:var(--bg-yellow,#fff7d6);color:var(--text-on-yellow,#5c4400)}
.cs .cs-chips{display:flex;gap:8px;overflow-x:auto;padding:2px 0 10px}.cs .cs-chips button{white-space:nowrap;flex:0 0 auto;border-radius:999px}
.cs .cs-chips .on{background:var(--gray-900,#171717);color:var(--gray-50,#fff);border-color:var(--gray-900,#171717)}
.cs .cs-note{border-radius:8px;padding:10px 12px;margin:0 0 10px;background:var(--bg-yellow,#fff7d6);color:var(--text-on-yellow,#5c4400)}
.cs .cs-ok{background:var(--bg-green,#e4f5e9);color:var(--text-on-green,#14532d)}
.cs .cs-row{border-top:1px solid var(--border-color);padding:9px 0}.cs .cs-row:first-child{border-top:0}
.cs-pick{max-height:52vh;overflow-y:auto}.cs-pick button{display:block;width:100%;text-align:left;border:0;border-top:1px solid var(--border-color);background:transparent;color:var(--text-color);padding:11px 4px;font-size:15px;white-space:normal;overflow-wrap:anywhere}
@media (max-width:767px){.modal-dialog .form-control{min-height:46px;font-size:16px}.modal-dialog .modal-footer button{min-height:46px;min-width:110px;font-size:15px}}
</style>`,

	async act(frm, action, args, words) {
		const v = await CS.call(action, Object.assign({ name: frm.doc.name }, args), words);
		if (!v) return null;
		if (v.warn) frappe.msgprint({ title: __('Please check'), message: CS.esc(v.warn), indicator: 'orange' });
		if (v.planned_on && v.planned_on !== v.name) frappe.show_alert({ message: 'Planned for ' + CS.day(v.planned_on.replace(/^(TEST-)?CDS-/, '').slice(0, 10)), indicator: 'green' });
		// The page is drawn from the answer. The form's own copy is refreshed behind it.
		if (v.name === frm.doc.name) { frm._cs = v; CS.draw(frm); }
		return v;
	},
	async load(frm) {
		const v = await frappe.call({ method: CS_API, type: 'POST', args: { action: 'view', name: frm.doc.name } }).then((r) => r.message);
		if (v && v.name === frm.doc.name) { frm._cs = v; CS.draw(frm); }
	},
	paint(frm, html) {
		const w = frm.fields_dict.board_html.$wrapper;
		w.html(CS.css + `<div class="cs">${html}</div>`);
		w.off('click.cs').on('click.cs', '[data-do]', function (e) {
			e.preventDefault();
			const f = CS.do[$(this).attr('data-do')];
			if (f) f(frm, $(this).attr('data-k'));
		});
	},
	only: () => localStorage.getItem('cs_station') || '',
	pill(r) {
		const c = { Running: 'cs-run', Stopped: 'cs-stop', 'Part done': 'cs-part', 'Not run': 'cs-part', Done: 'cs-run' }[r.status] || '';
		const t = { Done: 'Finished', 'Part done': 'Not finished' }[r.status] || r.status;
		return `<span class="cs-pill ${c}">${CS.esc(t)}</span>`;
	},
	run_card(v, r) {
		const open = v.status === 'Open';
		const u = CS.esc(r.uom);
		let facts = '';
		if (r.status === 'Planned') facts = r.plan ? `Plan ${CS.num(r.plan)} ${u}` : 'No quantity planned';
		if (r.status === 'Running') facts = `Started ${r.start}${r.plan ? ` · plan ${CS.num(r.plan)} ${u}` : ''}`;
		if (r.status === 'Stopped') facts = `Stopped at ${r.stopped_at}: ${CS.esc(r.stop_reason)}`;
		if (r.status === 'Not run') facts = CS.esc(r.reason);
		let out = '';
		if (r.status === 'Done' || r.status === 'Part done') {
			out = `<div style="margin-top:6px"><span class="cs-big">${CS.num(r.good)}</span> good${r.plan ? ` of ${CS.num(r.plan)}` : ''} ${u} · ${r.waste_counted ? 'waste ' + CS.num(r.waste) : 'waste not counted'}</div>`;
			facts = `${r.start} to ${r.end} · ran ${CS.hm(r.run_minutes)}${r.stop_minutes ? ` · stopped ${CS.hm(r.stop_minutes)}` : ''}`;
		} else if (r.stop_minutes) facts += ` · stopped ${CS.hm(r.stop_minutes)} so far`;
		const who = [r.machine_no ? 'Machine ' + r.machine_no : '', r.operator, r.material === 'N' ? 'material not ready' : '', r.note].filter(Boolean).map(CS.esc).join(' · ');
		let b = '';
		if (open) {
			if (r.status === 'Planned') b = CS.btn('Start', 'start', r.key, 'btn-primary') + CS.btn('Not run', 'not_run', r.key);
			if (r.status === 'Running') b = CS.btn('Stop', 'stop', r.key) + CS.btn('Finish', 'finish', r.key, 'btn-primary');
			if (r.status === 'Stopped') b = CS.btn('Restart', 'resume', r.key, 'btn-primary') + CS.btn('Finish', 'finish', r.key);
			b += CS.btn('More', 'more', r.key);
		} else b = CS.btn('Job total', 'total', r.key);
		return `<div class="cs-card"><div class="cs-top"><div class="cs-grow"><div class="cs-name">${CS.esc(r.label || r.job)}</div><div class="cs-mute">${CS.esc(r.job)}</div></div>${CS.pill(r)}</div>${out}
			<div class="cs-mute" style="margin-top:4px">${facts}</div>${who ? `<div class="cs-mute">${who}</div>` : ''}<div class="cs-two">${b}</div></div>`;
	},
	draw(frm) {
		if (frm.is_new()) {
			CS.paint(frm, `<div class="cs-note">One sheet per date and shift. If the sheet is already there, this opens it.</div>${CS.btn('Open the sheet', 'open', '', 'btn-primary cs-main')}`);
			return;
		}
		const v = frm._cs;
		if (!v || v.name !== frm.doc.name) return CS.paint(frm, '<div class="cs-mute">Loading</div>');
		const open = v.status === 'Open';
		const only = CS.only();
		let h = `<div class="cs-big" style="margin-bottom:10px">${moment(v.date).format('dddd D MMMM')}, ${v.shift.toLowerCase()} shift</div>`;
		h += v.is_test ? '<div class="cs-note"><b>Test only.</b> Practice as much as you like. This never goes to the daily record.</div>' : '';
		if (!open) h += `<div class="cs-note cs-ok">Closed and signed by <b>${CS.esc(v.closed_by)}</b>.${v.sent_on ? ' On the daily record since ' + CS.esc(v.sent_on.slice(11)) + '.' : ''}</div>`;
		if (open) {
			const p = v.people;
			const c = v.counts;
			h += `<div class="cs-two" style="margin:0 0 12px">${CS.btn((p.staff_counted ? '✓ ' : '') + 'People', 'people')}${CS.btn((c['08:00'] ? '✓ ' : '') + '08:00 count', 'count', '08:00')}${CS.btn((c['15:00'] ? '✓ ' : '') + '15:00 count', 'count', '15:00')}</div>`;
			h += CS.btn('Add a job', 'add', '', 'btn-primary cs-main');
		}
		const used = v.stations.filter((s) => v.runs.some((r) => r.station === s) || s === only);
		if (used.length > 1 || only) h += `<div class="cs-chips">${[''].concat(used).map((s) => `<button type="button" class="btn btn-default ${s === only ? 'on' : ''}" data-do="only" data-k="${CS.esc(s)}">${s ? CS.esc(CS.st(s)) : 'All'}</button>`).join('')}</div>`;
		const shown = v.runs.filter((r) => !only || r.station === only);
		if (!shown.length) h += `<div class="cs-card cs-mute">${only ? 'Nothing on ' + CS.esc(CS.st(only)) + ' yet.' : 'No jobs on this sheet yet.'}</div>`;
		let last = '';
		shown.forEach((r) => {
			if (r.station !== last) { h += `<h4>${CS.esc(CS.st(r.station))}${r.station === 'Printing' ? ' ★' : ''}</h4>`; last = r.station; }
			h += CS.run_card(v, r);
			if (r.station === 'Printing' && r === shown.filter((x) => x.station === 'Printing').slice(-1)[0] && (v.printing.run || v.printing.stopped)) {
				h += `<div class="cs-card"><b>Printing so far:</b> ran ${CS.hm(v.printing.run)}, stopped ${CS.hm(v.printing.stopped)}${v.printing.why.length && v.printing.why[0][1] ? `<div class="cs-mute">Most time lost to: ${CS.esc(v.printing.why[0][0])}, ${CS.hm(v.printing.why[0][1])}</div>` : ''}</div>`;
			}
		});
		const faults = v.stops.filter((s) => s.reason === '3 Breakdown');
		h += `<h4>Breakdowns</h4><div class="cs-card">${faults.map((s) => `<div class="cs-row"><div class="cs-name">${CS.esc(CS.st(s.station))}</div><div>${CS.esc(s.detail || 'No detail given')}</div><div class="cs-mute">${s.from} to ${s.to || (s.still_open ? 'still open' : 'now')}${s.fixed_by ? ' · fixed by ' + CS.esc(s.fixed_by) : ''}</div>${open ? `<div class="cs-two">${CS.btn(s.run && !s.to ? 'Add detail' : 'Update', 'fault', s.key)}</div>` : ''}</div>`).join('') || '<div class="cs-mute">None recorded.</div>'}
			${open ? `<div class="cs-two">${CS.btn('Report a fault on an idle machine', 'fault')}</div>` : ''}</div>`;
		h += `<h4>Paper and ink issued today</h4><div class="cs-card">${v.materials.map((m) => `<div class="cs-row"><div class="cs-top"><div class="cs-grow"><div class="cs-name">${CS.esc(m.label)}</div><div class="cs-mute">${CS.esc(m.item)}</div></div><b style="white-space:nowrap">${m.back ? 'Back ' : ''}${m.kg === null ? CS.num(m.qty) + ' ' + CS.esc(m.uom) : CS.num(m.kg) + ' kg'}</b></div><div class="cs-mute">${CS.esc([m.job || m.machine, m.person].filter(Boolean).join(' · '))}${m.posted ? '' : ' · waiting for stores to approve'}</div></div>`).join('') || '<div class="cs-mute">Nothing yet. Stores records it when the reel or ink leaves, so it is not typed again here.</div>'}
			<div class="cs-two">${CS.btn('Open the stores issue form', 'issue')}</div></div>`;
		if (open) {
			h += `<h4>End of shift</h4>${CS.btn('Plan a job for ' + CS.day(v.next_day), 'plan', '', 'btn-default cs-main')}`;
			h += v.runs.length ? CS.btn(v.problems.length ? `Close the sheet (${v.problems.length} to sort out)` : 'Close the sheet', 'close', '', 'btn-default cs-main') : '';
		} else {
			h += CS.btn('Copy for WhatsApp', 'copy', '', 'btn-primary cs-main');
			if (!v.is_test) h += CS.btn(v.sent_on ? 'Update the daily record' : 'Copy to the daily record', 'send', '', 'btn-default cs-main');
			h += CS.btn('Reopen the sheet', 'reopen', '', 'btn-default cs-main');
		}
		CS.paint(frm, h);
	},
	ask(title, fields, label, go) {
		const d = new frappe.ui.Dialog({ title, fields, primary_action_label: label, async primary_action(vals) {
			d.disable_primary_action();
			// A refused entry keeps the dialog open, so nothing has to be typed again.
			try { if ((await go(vals, d)) !== false) d.hide(); } catch (e) { /* the message is already on screen */ }
			d.enable_primary_action();
		} });
		d.show();
		return d;
	},
	time: (name, label) => ({ fieldname: name || 'time', label: label || 'Time', fieldtype: 'Data', reqd: 1, default: moment().format('HH:mm'), description: 'Hours and minutes. Change it if you are entering this late.' }),
	n: (name, label, more) => Object.assign({ fieldname: name, label, fieldtype: 'Data' }, more || {}),
	reason: (v) => ({ fieldname: 'reason', label: 'Reason', fieldtype: 'Select', options: [''].concat(v.reasons), reqd: 1 }),
	numeric(d, names) { names.forEach((n) => d.fields_dict[n] && d.fields_dict[n].$input && d.fields_dict[n].$input.attr({ inputmode: 'decimal', autocomplete: 'off' })); },

	async pick(frm, title, go) {
		const jobs = await CS.call('jobs', {}, __('Getting the open jobs'));
		const d = new frappe.ui.Dialog({ title, fields: [{ fieldname: 'q', fieldtype: 'Data', label: 'Find by customer, job or card number' }, { fieldname: 'list', fieldtype: 'HTML' }] });
		const show = () => {
			const t = (d.fields_dict.q.$input.val() || '').toLowerCase().split(/\s+/).filter(Boolean);
			const hit = jobs.filter((j) => { const s = (j.job + ' ' + j.customer + ' ' + j.spec).toLowerCase(); return t.every((x) => s.includes(x)); });
			d.fields_dict.list.$wrapper.html(CS.css + `<div class="cs-pick">${hit.map((j) => `<button type="button" data-j="${jobs.indexOf(j)}"><b>${CS.esc(j.spec)}</b><br>${j.customer ? CS.esc(j.customer) + '<br>' : ''}<span class="text-muted">${CS.esc(j.job)} · ${CS.num(j.qty)} pcs${j.ply ? ' · ' + CS.esc(j.ply) + ' ply' : ''}${j.due ? ' · due ' + CS.day(j.due) : ''}</span></button>`).join('') || '<p class="text-muted">No open carton job matches.</p>'}</div>`);
		};
		d.fields_dict.q.$input.on('input', show);
		d.fields_dict.list.$wrapper.on('click', '[data-j]', function () { d.hide(); go(jobs[cint($(this).attr('data-j'))]); });
		d.show();
		show();
	},
	job_fields: (v, j, more) => [
		{ fieldtype: 'HTML', options: `<p><b>${CS.esc(j.spec)}</b><br>${CS.esc([j.customer, j.job].filter(Boolean).join(' · '))}</p>` },
		{ fieldname: 'station', label: 'Workstation', fieldtype: 'Select', options: [''].concat(v.stations.map((s) => ({ value: s, label: CS.st(s) }))), default: CS.only(), reqd: 1 },
		CS.n('plan', 'Planned quantity', { default: j.qty ? String(j.qty) : '' }),
		{ fieldname: 'uom', label: 'Unit', fieldtype: 'Select', options: v.units, default: 'pcs', reqd: 1 },
	].concat(more),
	get: (frm, k) => frm._cs.runs.find((r) => r.key === k),
};
CS.do = {
	async open(frm) {
		const v = await CS.call('open', { date: frm.doc.sheet_date, shift: frm.doc.shift, is_test: frm.doc.is_test });
		if (v) frappe.set_route('Form', 'Carton Day Sheet', v.name);
	},
	only(frm, k) { localStorage.setItem('cs_station', k || ''); CS.draw(frm); },
	add(frm) {
		CS.pick(frm, 'Add a job', (j) => {
			const d = CS.ask('Add a job', CS.job_fields(frm._cs, j, [CS.n('machine_no', 'Machine no.', { description: 'Only if there is more than one at this workstation.' }), CS.n('operator', 'Operator'),
				{ fieldname: 'start', label: 'It is running now', fieldtype: 'Check', default: 1 }, Object.assign(CS.time('time', 'Started at'), { depends_on: 'start', reqd: 0 })]), 'Add', (x) => CS.act(frm, 'add', Object.assign({ job_type: j.job_type, job: j.job }, x, { start: x.start ? 1 : 0 })));
			CS.numeric(d, ['plan', 'time']);
		});
	},
	plan(frm) {
		const v = frm._cs;
		CS.pick(frm, 'Plan a job', (j) => {
			const d = CS.ask('Plan a job', CS.job_fields(v, j, [{ fieldname: 'date', label: 'For', fieldtype: 'Date', default: v.next_day, reqd: 1 }, { fieldname: 'shift', label: 'Shift', fieldtype: 'Select', options: ['Day', 'Night'], default: v.shift, reqd: 1 },
				{ fieldname: 'material', label: 'Is the material ready?', fieldtype: 'Select', options: ['', 'Y', 'N'], reqd: 1 }, CS.n('note', 'Issue, and who acts')]), 'Plan it', (x) => CS.act(frm, 'plan_next', Object.assign({ job_type: j.job_type, job: j.job }, x)));
			CS.numeric(d, ['plan']);
		});
	},
	start(frm, k) {
		const r = CS.get(frm, k);
		const d = CS.ask('Start on ' + CS.st(r.station), [CS.time('time', 'Started at'), CS.n('machine_no', 'Machine no.', { default: r.machine_no, description: 'Only if there is more than one at this workstation.' }), CS.n('operator', 'Operator', { default: r.operator })], 'Start', (x) => CS.act(frm, 'start', Object.assign({ run: k }, x)));
		CS.numeric(d, ['time']);
	},
	stop(frm, k) {
		const d = CS.ask('Stop', [CS.reason(frm._cs), CS.time('time', 'Stopped at'), CS.n('detail', 'What happened')], 'Stop', (x) => CS.act(frm, 'stop', Object.assign({ run: k }, x)));
		CS.numeric(d, ['time']);
	},
	resume(frm, k) {
		const r = CS.get(frm, k);
		const d = CS.ask('Restart', [CS.time('time', 'Restarted at')].concat(r.stop_reason === '3 Breakdown' ? [CS.n('fixed_by', 'Fixed by')] : []), 'Restart', (x) => CS.act(frm, 'resume', Object.assign({ run: k }, x)));
		CS.numeric(d, ['time']);
	},
	finish(frm, k) {
		const r = CS.get(frm, k);
		const d = CS.ask('Finish', [{ fieldtype: 'HTML', options: `<p><b>${CS.esc(r.label)}</b>${r.plan ? `<br>Plan ${CS.num(r.plan)} ${CS.esc(r.uom)}` : ''}</p>` }].concat(r.status === 'Planned' ? [CS.time('start_time', 'Started at')] : [], [
			CS.n('good', `Good output (${r.uom})`, { reqd: 1 }), CS.n('waste', `Waste (${r.uom})`, { description: 'Leave blank if it was not counted. Do not type 0 for that.' }), CS.time('time', 'Finished at'), CS.n('operator', 'Operator', { default: r.operator }), CS.n('note', 'Note', { default: r.note }),
			{ fieldname: 'unfinished', label: 'The job is not finished at this workstation', fieldtype: 'Check' }, { fieldname: 'carry', label: 'Plan the rest for ' + CS.day(frm._cs.next_day), fieldtype: 'Check', default: 1, depends_on: 'unfinished' }]),
		'Finish', (x) => CS.act(frm, 'finish', Object.assign({ run: k }, x, { unfinished: x.unfinished ? 1 : 0, carry: x.unfinished && x.carry ? 1 : 0 })));
		CS.numeric(d, ['good', 'waste', 'time', 'start_time']);
	},
	not_run(frm, k) {
		CS.ask('Not run', [CS.reason(frm._cs), CS.n('note', 'Note'), { fieldname: 'carry', label: 'Plan it for ' + CS.day(frm._cs.next_day), fieldtype: 'Check', default: 1 }], 'Mark as not run', (x) => CS.act(frm, 'not_run', Object.assign({ run: k }, x, { carry: x.carry ? 1 : 0 })));
	},
	more(frm, k) {
		const r = CS.get(frm, k);
		const d = new frappe.ui.Dialog({ title: r.label || r.job, fields: [{ fieldname: 'h', fieldtype: 'HTML' }] });
		const b = [['Job total, all days', 'total'], ['Issue paper or ink to this job', 'issue_job']];
		if (r.status === 'Planned') b.push(['It already ran. Enter the result', 'finish']);
		b.push(['Correct this entry', 'correct'], ['Remove from the sheet', 'remove']);
		d.fields_dict.h.$wrapper.html(CS.css + `<div class="cs">${b.map((x) => CS.btn(x[0], x[1], k, 'btn-default cs-main')).join('')}</div>`).on('click', '[data-do]', function () { d.hide(); CS.do[$(this).attr('data-do')](frm, k); });
		d.show();
	},
	correct(frm, k) {
		const r = CS.get(frm, k);
		const done = r.status === 'Done' || r.status === 'Part done';
		const f = [CS.n('plan', 'Planned quantity', { default: String(r.plan) }), { fieldname: 'uom', label: 'Unit', fieldtype: 'Select', options: frm._cs.units, default: r.uom }];
		if (done) f.push(CS.n('good', 'Good output', { default: String(r.good), reqd: 1 }), CS.n('waste', 'Waste', { default: r.waste_counted ? String(r.waste) : '', description: 'Blank means not counted.' }));
		if (r.start) f.push(CS.n('start_time', 'Started at', { default: r.start }));
		if (r.end) f.push(CS.n('time', 'Finished at', { default: r.end }));
		f.push(CS.n('machine_no', 'Machine no.', { default: r.machine_no }), CS.n('operator', 'Operator', { default: r.operator }), CS.n('note', 'Note', { default: r.note }));
		const d = CS.ask('Correct this entry', f, 'Save', (x) => CS.act(frm, 'correct', { run: k, plan: x.plan, uom: x.uom, good: x.good, waste: x.waste, start_time: x.start_time, time: x.time, machine_no: x.machine_no || '', operator: x.operator || '', note: x.note || '' }));
		CS.numeric(d, ['plan', 'good', 'waste', 'start_time', 'time']);
	},
	remove(frm, k) {
		const r = CS.get(frm, k);
		frappe.confirm(`Remove <b>${CS.esc(r.label || r.job)}</b> from this sheet, with its times and quantities?`, () => CS.act(frm, 'remove', { run: k }));
	},
	async total(frm, k) {
		const r = CS.get(frm, k);
		const t = await CS.call('job', { job_type: r.job_type, job: r.job, is_test: frm._cs.is_test }, __('Adding it up'));
		let h = `<p><b>${CS.esc(t.job.spec)}</b><br>${CS.esc([t.job.customer, t.job.job].filter(Boolean).join(' · '))}<br>Ordered ${CS.num(t.job.qty)} pcs</p><h5>Made so far</h5>`;
		h += t.made.length ? `<table class="table table-bordered"><tr><th>Workstation</th><th class="text-right">Good</th><th class="text-right">Waste</th><th class="text-right">Ran</th></tr>${t.made.map((m) => `<tr><td>${CS.esc(CS.st(m.station))}</td><td class="text-right">${CS.num(m.good)} ${CS.esc(m.uom)}</td><td class="text-right">${m.waste_counted ? CS.num(m.waste) : 'not counted'}</td><td class="text-right">${CS.hm(m.minutes)}</td></tr>`).join('')}</table>` : '<p class="text-muted">Nothing counted yet.</p>';
		h += `<h5>Paper and ink used</h5><p>Paper ${CS.num(t.paper_kg)} kg, ink ${CS.num(t.ink_kg)} kg.${t.waiting ? ` ${t.waiting} more ${t.waiting > 1 ? 'lines are' : 'line is'} waiting for stores to approve.` : ''}</p>`;
		if (t.waste_kg !== null) {
			h += `<p>${CS.num(t.finished_kg)} kg of good cartons counted at ${CS.esc(CS.st(t.finished_at))}, using the weight on the job card. `;
			h += t.waste_kg < 0 ? 'That is more than the paper issued to this job, so some of its paper has not been recorded against it.</p>' : `The difference is ${CS.num(t.waste_kg)} kg (${CS.num(t.waste_pct)}% of the paper). It includes anything still on the floor.</p>`;
		}
		frappe.msgprint({ title: 'Job total', message: h, wide: true });
	},
	count(frm, at) {
		const v = frm._cs;
		const c = v.counts[at] || { n: {}, by: v.people.owner_name };
		const key = (i) => 's' + i;
		const d = CS.ask('Jobs waiting at ' + at, [{ fieldtype: 'HTML', options: '<p>How many jobs are waiting in front of each workstation? Leave a box blank if you did not count it.</p>' }].concat(v.stations.map((s, i) => CS.n(key(i), CS.st(s), { default: c.n[s] === undefined ? '' : String(c.n[s]) })), [CS.n('by', 'Counted by', { default: c.by, reqd: 1 })]), 'Save', (x) => {
			const n = {};
			v.stations.forEach((s, i) => (n[s] = x[key(i)] === undefined ? '' : x[key(i)]));
			return CS.act(frm, 'count', { count_time: at, by: x.by, n: JSON.stringify(n) });
		});
		CS.numeric(d, v.stations.map((s, i) => key(i)));
	},
	people(frm) {
		const p = frm._cs.people;
		const yn = (name, label) => ({ fieldname: name, label, fieldtype: 'Select', options: ['', 'Y', 'N'], default: p[name] || '' });
		const d = CS.ask('People and walk-around', [CS.n('owner_name', 'Owner', { default: p.owner_name }), CS.n('staff_present', 'Staff present', { default: p.staff_counted ? String(p.staff_present) : '' }), CS.n('absent_names', 'Absent (names)', { default: p.absent_names }),
			yn('lunch_told', 'Lunch numbers given by 08:20'), yn('machines_ready', 'Machines ready'), yn('material_ok', 'Material matches plan'), yn('books_open', 'Machine books open'), yn('housekeeping_ok', 'Housekeeping and safety OK'), { fieldname: 'notes', label: 'Notes', fieldtype: 'Small Text', default: p.notes }], 'Save', (x) => {
			const a = {};
			['owner_name', 'staff_present', 'absent_names', 'lunch_told', 'machines_ready', 'material_ok', 'books_open', 'housekeeping_ok', 'notes'].forEach((f) => (a[f] = x[f] === undefined || x[f] === null ? '' : x[f]));
			return CS.act(frm, 'people', a);
		});
		CS.numeric(d, ['staff_present']);
	},
	fault(frm, k) {
		const v = frm._cs;
		const s = k ? v.stops.find((x) => x.key === k) : null;
		const f = s ? [] : [{ fieldname: 'station', label: 'Machine', fieldtype: 'Select', options: [''].concat(v.stations.map((x) => ({ value: x, label: CS.st(x) }))), reqd: 1 }, CS.time('time', 'Fault started at')];
		f.push(CS.n('detail', 'What is wrong', { default: s ? s.detail : '', reqd: 1 }));
		if (!(s && s.run && !s.to)) f.push(CS.n('fixed_at', 'Fixed at', { default: s ? s.to : '', description: 'Hours and minutes. Leave blank if it is not fixed.' }), { fieldname: 'still_open', label: 'Still open at the end of the shift', fieldtype: 'Check', default: s ? s.still_open : 0 });
		f.push(CS.n('fixed_by', 'Fixed by', { default: s ? s.fixed_by : '' }));
		const d = CS.ask(s ? 'Update the breakdown' : 'Report a fault', f, 'Save', (x) => CS.act(frm, 'breakdown', Object.assign({ key: k }, x, { still_open: x.still_open ? 1 : 0 })));
		CS.numeric(d, ['time', 'fixed_at']);
	},
	issue() { frappe.set_route('List', 'Stores Issue'); },
	issue_job(frm, k) {
		const r = CS.get(frm, k);
		frappe.new_doc('Stores Issue', { machine: r.station, job_type: r.job_type, job: r.job, is_test: frm._cs.is_test, issue_date: frm._cs.date });
	},
	close(frm) {
		const v = frm._cs;
		if (v.problems.length) return frappe.msgprint({ title: 'Before you close', message: '<ul>' + v.problems.map((x) => `<li>${CS.esc(x)}</li>`).join('') + '</ul>', indicator: 'orange' });
		CS.ask('Close the sheet', [CS.n('by', 'Signed by', { default: v.people.owner_name, reqd: 1 })], 'Close', (x) => CS.act(frm, 'close', x));
	},
	reopen(frm) { frappe.confirm('Open this sheet again so it can be changed?', () => CS.act(frm, 'reopen')); },
	copy(frm) { frappe.utils.copy_to_clipboard(frm._cs.text); },
	send(frm) {
		frappe.confirm('Copy these jobs to the daily production record for ' + CS.day(frm._cs.date) + '? Jobs you copied before are updated. Lines someone else typed are left alone.', async () => {
			const v = await CS.act(frm, 'send');
			if (v && v.sent) frappe.msgprint({ title: 'Daily record', message: `${v.sent.rows} job(s) are on <b>${CS.esc(v.sent.record || '')}</b>.` + (v.sent.left.length ? '<br><br>' + v.sent.left.map(CS.esc).join('<br>') : ''), indicator: v.sent.left.length ? 'orange' : 'green' });
		});
	},
};
frappe.ui.form.on('Carton Day Sheet', {
	refresh(frm) {
		frm.disable_save();
		frm.toggle_display(['sb_people', 'sb_all', 'sb_state'], !frm.is_new());
		frm.toggle_display(['sheet_date', 'shift', 'is_test'], frm.is_new());
		if (!frm.is_new()) {
			CS.load(frm);
			frm.add_custom_button(__('Refresh'), () => frm.reload_doc());
		}
		CS.draw(frm);
	},
});
