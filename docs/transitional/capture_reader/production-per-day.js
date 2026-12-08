/* Production per day - /production-v3/daily. Read only.
   Ruling runs and floor jobs come from capture_reader day_view; exercise-book entries from production_logs log.
   Rates: ruling = weight of the sheets made / hours of the run; floor = quantity done / hours of the job. */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var open = {};
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function csrf() { return (window.frappe && frappe.csrf_token) || window.csrf_token || ''; }
  function dmy(d) { d = String(d || '').slice(0, 10); return d ? d.slice(8, 10) + '/' + d.slice(5, 7) + '/' + d.slice(0, 4) : ''; }
  function dayName(d) { return ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'][new Date(d + 'T12:00:00').getDay()]; }
  function today() { var d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); }
  function addDays(ymd, n) { var d = new Date(ymd + 'T12:00:00'); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); }
  function n0(x) { return Math.round(Number(x || 0)).toLocaleString(); }
  function n1(x) { return (Math.round(Number(x || 0) * 10) / 10).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 }); }
  function hrs(m) { return m ? n1(m / 60) : ''; }
  function rate(q, m) { return q && m ? q / (m / 60) : 0; }
  function api(method, action, extra) {
    var body = Object.assign({ action: action }, extra || {});
    return fetch('/api/method/' + method, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Frappe-CSRF-Token': csrf() }, body: JSON.stringify(body) })
      .then(function (r) { return r.text().then(function (t) {
        var j = {}; try { j = JSON.parse(t); } catch (e) { }
        if (!r.ok) { var m = j.exception || ('Error ' + r.status); try { m = JSON.parse(JSON.parse(j._server_messages)[0]).message; } catch (e) { } throw new Error(String(m).replace(/<[^>]+>/g, '')); }
        return j.message;
      }); });
  }
  var EB = { folding: ['Folding', 'folds'], inserts: ['Inserting', 'sets'], printing: ['Cover printing', 'covers'], packing: ['Packing', 'cartons'] };
  var link = function (path, name) { return name ? '<a href="/app/' + path + '/' + esc(name) + '" target="_blank" rel="noopener">' + esc(name) + '</a>' : ''; };

  function build(dv, log) {
    var days = {}, get = function (d) { return days[d] || (days[d] = { date: d, ruling: [], eb: [], floor: [] }); };
    dv.ruling.forEach(function (r) { get(r.date).ruling.push(r); });
    dv.floor.forEach(function (r) { get(r.date).floor.push(r); });
    (log.rows || []).forEach(function (r) { if (EB[r.tab] && r.docstatus === 1) get(r.date).eb.push(r); });
    return Object.keys(days).sort().reverse().map(function (d) {
      var x = days[d], t = { kg: 0, reams: 0, mins: 0, kgTimed: 0, paper: 0, waste: 0, folds: 0, sets: 0, cartons: 0, books: 0, covers: 0, jobs: x.floor.length };
      x.ruling.forEach(function (r) { t.kg += r.sheet_kg; t.reams += r.reams; t.paper += r.paper_kg; if (r.waste_kg != null) t.waste += r.waste_kg; if (r.mins) { t.mins += r.mins; t.kgTimed += r.sheet_kg; } });
      x.eb.forEach(function (r) {
        if (r.tab === 'folding') t.folds += Number(r.qty || 0); else if (r.tab === 'inserts') t.sets += Number(r.qty || 0); else if (r.tab === 'printing') t.covers += Number(r.qty || 0);
        else if (r.tab === 'packing') { t.cartons += Number(r.cartons || 0); t.books += Number(r.books || 0); }
      });
      x.t = t;
      return x;
    });
  }

  function rulingHtml(rows) {
    if (!rows.length) return '';
    var order = { 'Day Shift': 0, 'Night Shift': 1 };
    var when = function (r) { var p = String(r.start || '').split(':'), m = (parseInt(p[0], 10) || 0) * 60 + (parseInt(p[1], 10) || 0); return (order[r.shift] || 0) * 3000 + (r.shift === 'Night Shift' && m < 720 ? m + 1440 : m); };
    rows = rows.slice().sort(function (a, b) { return a.machine < b.machine ? -1 : a.machine > b.machine ? 1 : when(a) - when(b); });
    var h = '<div class="sec"><h3>Ruling runs</h3><div class="scroll"><table><tr><th>Machine</th><th>Shift</th><th>Operator</th><th>Time</th><th class="n">Hours</th><th>Output</th><th class="n">Reams</th><th class="n">Sheets kg</th>' +
      '<th class="n">Kg / hour</th><th class="n">Reams / hour</th><th class="n">Paper out kg</th><th class="n">Waste kg</th><th>Posting</th></tr>';
    var line = function (label, g, cls) {
      return '<tr class="' + cls + '"><td colspan="4">' + esc(label) + '</td><td class="n">' + hrs(g.mins) + '</td><td></td><td class="n">' + n1(g.reams) + '</td><td class="n">' + n1(g.kg) + '</td><td class="n rate">' + (g.mins ? n1(rate(g.kgT, g.mins)) : '') +
        '</td><td class="n">' + (g.mins ? n1(rate(g.reamsT, g.mins)) : '') + '</td><td class="n">' + n1(g.paper) + '</td><td class="n">' + (g.wasteN ? n1(g.waste) : '') + '</td><td></td></tr>';
    };
    var zero = function () { return { mins: 0, reams: 0, kg: 0, kgT: 0, reamsT: 0, paper: 0, waste: 0, wasteN: 0, n: 0 }; }, all = zero(), cur = null, mc = '';
    var add = function (g, r) { g.n++; g.reams += r.reams; g.kg += r.sheet_kg; g.paper += r.paper_kg; if (r.waste_kg != null) { g.waste += r.waste_kg; g.wasteN++; } if (r.mins) { g.mins += r.mins; g.kgT += r.sheet_kg; g.reamsT += r.reams; } };
    rows.forEach(function (r, i) {
      if (r.machine !== mc) { if (cur && cur.n > 1) h += line(mc + ' total', cur, 'sub'); cur = zero(); mc = r.machine; }
      add(cur, r); add(all, r);
      h += '<tr><td>' + esc(r.machine) + '</td><td>' + esc(String(r.shift || '').replace(' Shift', '')) + '</td><td>' + esc(r.operator) + '</td><td class="mono">' + esc(r.start && r.end ? r.start + ' – ' + r.end : r.start || '') + '</td><td class="n">' + (hrs(r.mins) || '<span class="mute">no times</span>') +
        '</td><td>' + esc(r.output) + (r.material ? ' ' + esc(r.material) : '') + (r.other_job ? '<span class="tag">' + esc(r.other_job) + '</span>' : '') + '</td><td class="n">' + n1(r.reams) + '</td><td class="n">' + (r.sheet_kg ? n1(r.sheet_kg) : '<span class="mute">?</span>') +
        '</td><td class="n rate">' + (r.mins && r.sheet_kg ? n1(rate(r.sheet_kg, r.mins)) : '') + '</td><td class="n">' + (r.mins ? n1(rate(r.reams, r.mins)) : '') + '</td><td class="n">' + (r.paper_kg ? n1(r.paper_kg) : '<span class="mute">none</span>') +
        '</td><td class="n">' + (r.waste_kg != null ? n1(r.waste_kg) : '') + '</td><td>' + link('vcl-eb-ruling-run', r.name) + (r.stock_entry ? ' ' + link('stock-entry', r.stock_entry) : '') + (r.status && r.status !== 'Approved' ? '<span class="tag">' + esc(r.status) + '</span>' : '') + '</td></tr>';
      if (i === rows.length - 1 && cur.n > 1) h += line(mc + ' total', cur, 'sub');
    });
    h += line('All ruling', all, 'tot') + '</table></div><div class="note">Kg / hour is the weight of the sheets made divided by the hours between the start and end time on the sheet. Runs with no times are left out of the rate. Waste is the estimate.</div></div>';
    return h;
  }
  function ebHtml(rows) {
    if (!rows.length) return '';
    var ord = ['folding', 'inserts', 'printing', 'packing'];
    rows = rows.slice().sort(function (a, b) { return ord.indexOf(a.tab) - ord.indexOf(b.tab) || String(a.name).localeCompare(String(b.name)); });
    var h = '<div class="sec"><h3>Exercise books</h3><div class="scroll"><table><tr><th>Step</th><th>Person / machine</th><th>Shift</th><th>Book</th><th class="n">Quantity</th><th></th><th>Posting</th></tr>', tab = '', sum = 0, cnt = 0;
    var close = function () { if (tab && cnt > 1) h += '<tr class="sub"><td colspan="4">' + EB[tab][0] + ' total</td><td class="n">' + n0(sum) + '</td><td>' + EB[tab][1] + '</td><td></td></tr>'; };
    rows.forEach(function (r) {
      if (r.tab !== tab) { close(); tab = r.tab; sum = 0; cnt = 0; }
      var q = r.tab === 'packing' ? Number(r.cartons || 0) : Number(r.qty || 0); sum += q; cnt++;
      var who = r.tab === 'printing' ? [r.machine, r.operator].filter(Boolean).join(' · ') || r.name : r.name;
      h += '<tr><td>' + EB[r.tab][0] + '</td><td>' + esc(who) + '</td><td>' + esc(String(r.shift || '').replace(' Shift', '')) + '</td><td>' + esc([r.size, r.pages ? r.pages + 'pg' : '', r.ruling, r.brand].filter(Boolean).join(' ')) + (r.school ? '<span class="tag">School</span>' : '') +
        '</td><td class="n">' + n0(q) + '</td><td>' + EB[r.tab][1] + (r.tab === 'packing' ? ' <span class="mute">(' + n0(r.books) + ' books' + (Number(r.loose) ? ', ' + n0(r.loose) + ' loose' : '') + ')</span>' : '') + '</td><td>' + link('stock-entry', r.entry) + '</td></tr>';
    });
    close();
    return h + '</table></div></div>';
  }
  function floorHtml(rows) {
    if (!rows.length) return '';
    rows = rows.slice().sort(function (a, b) { return (a.department + a.machine).localeCompare(b.department + b.machine); });
    var h = '<div class="sec"><h3>Floor jobs</h3><div class="scroll"><table><tr><th>Department</th><th>Machine</th><th>Customer</th><th>Job</th><th class="n">Done</th><th></th><th class="n">Planned</th><th>Time</th><th class="n">Hours</th><th class="n">Per hour</th><th>Status</th><th>Job card</th><th>Day</th></tr>';
    rows.forEach(function (r) {
      h += '<tr><td>' + esc(r.department) + '</td><td>' + esc(r.machine) + '</td><td>' + esc(r.customer) + '</td><td>' + esc(r.job) + '</td><td class="n">' + n0(r.qty) + '</td><td>' + esc(r.uom) + '</td><td class="n">' + (r.planned ? n0(r.planned) : '') +
        '</td><td class="mono">' + esc(r.start && r.end && r.mins ? r.start + ' – ' + r.end : r.start || '') + '</td><td class="n">' + hrs(r.mins) + '</td><td class="n rate">' + (r.mins && r.qty ? n0(rate(r.qty, r.mins)) : '') + '</td><td>' + esc(r.status) + '</td><td>' + esc(r.job_card) + '</td><td>' + link('vcl-daily-production', r.day) + '</td></tr>';
    });
    return h + '</table></div></div>';
  }
  function draw(days, from, to) {
    if (!days.length) { $('pd-out').innerHTML = '<div class="panel"><div class="empty">Nothing posted for these dates.</div></div>'; return; }
    var h = '<div class="panel"><div class="ph"><h2>Totals by day</h2><span class="meta">' + esc(dmy(from) + ' to ' + dmy(to)) + '</span></div><div class="sec"><div class="scroll"><table><tr><th>Date</th><th class="n">Ruling kg</th><th class="n">Reams</th><th class="n">Run hours</th><th class="n">Kg / hour</th><th class="n">Waste kg</th>' +
      '<th class="n">Folds</th><th class="n">Insert sets</th><th class="n">Covers printed</th><th class="n">Cartons packed</th><th class="n">Books packed</th><th class="n">Floor jobs</th></tr>';
    var z = function (v, f) { return v ? f(v) : '<span class="mute">–</span>'; };
    days.forEach(function (x) {
      var t = x.t;
      h += '<tr><td><a href="#pd-' + x.date + '" data-go="' + x.date + '">' + esc(dayName(x.date).slice(0, 3) + ' ' + dmy(x.date)) + '</a></td><td class="n">' + z(t.kg, n1) + '</td><td class="n">' + z(t.reams, n1) + '</td><td class="n">' + z(t.mins / 60, n1) + '</td><td class="n rate">' + (t.mins ? n1(rate(t.kgTimed, t.mins)) : '<span class="mute">–</span>') +
        '</td><td class="n">' + z(t.waste, n1) + '</td><td class="n">' + z(t.folds, n0) + '</td><td class="n">' + z(t.sets, n0) + '</td><td class="n">' + z(t.covers, n0) + '</td><td class="n">' + z(t.cartons, n0) + '</td><td class="n">' + z(t.books, n0) + '</td><td class="n">' + z(t.jobs, n0) + '</td></tr>';
    });
    h += '</table></div></div></div>';
    days.forEach(function (x, i) {
      var t = x.t, isOpen = open[x.date] != null ? open[x.date] : i === 0, chips = [];
      if (t.kg) chips.push('Ruling <b>' + n1(t.kg) + ' kg</b>' + (t.mins ? ' · <b>' + n1(rate(t.kgTimed, t.mins)) + ' kg/h</b>' : ''));
      if (t.folds) chips.push('Folds <b>' + n0(t.folds) + '</b>');
      if (t.sets) chips.push('Sets <b>' + n0(t.sets) + '</b>');
      if (t.covers) chips.push('Covers <b>' + n0(t.covers) + '</b>');
      if (t.cartons) chips.push('Packed <b>' + n0(t.cartons) + ' ctns</b>');
      if (t.jobs) chips.push('Floor jobs <b>' + t.jobs + '</b>');
      h += '<details class="panel" id="pd-' + x.date + '" data-d="' + x.date + '"' + (isOpen ? ' open' : '') + '><summary class="ph"><h2>' + esc(dayName(x.date) + ' ' + dmy(x.date)) + '</h2><span class="meta">' + (x.ruling.length + x.eb.length + x.floor.length) + ' postings</span><span class="chips">' +
        chips.map(function (c) { return '<span class="chip">' + c + '</span>'; }).join('') + '</span></summary>' + rulingHtml(x.ruling) + ebHtml(x.eb) + floorHtml(x.floor) + '</details>';
    });
    $('pd-out').innerHTML = h;
  }
  function load() {
    var from = $('pd-from').value, to = $('pd-to').value;
    Array.prototype.forEach.call(document.querySelectorAll('#pd-out details[data-d]'), function (d) { open[d.getAttribute('data-d')] = d.open; });
    return Promise.all([api('capture_reader', 'day_view', { from: from, to: to }), api('production_logs', 'log', { from: from, to: to }).catch(function () { return { rows: [] }; })]).then(function (res) {
      $('pd-user').textContent = String(res[0].user || '').split('@')[0];
      draw(build(res[0], res[1]), from, to);
    }).catch(function (e) {
      $('pd-out').innerHTML = '<div class="panel"><div class="empty">' + (/signed in|permission|403/i.test(e.message) ? 'Sign in with your ERPNext login to see this page. <a href="/login?redirect-to=/production-v3/daily">Sign in</a>' : esc(e.message)) + '</div></div>';
    });
  }
  function start() {
    var vp = document.querySelector('meta[name=viewport]');
    if (!vp) { vp = document.createElement('meta'); vp.name = 'viewport'; document.head.appendChild(vp); }
    vp.setAttribute('content', 'width=device-width, initial-scale=1');
    $('pd-to').value = today(); $('pd-from').value = addDays(today(), -6);
    $('pd-from').onchange = $('pd-to').onchange = $('pd-refresh').onclick = function () { load(); };
    $('pd-out').addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('[data-go]');
      if (!a) return;
      var d = document.getElementById('pd-' + a.getAttribute('data-go'));
      if (d) { d.open = true; d.scrollIntoView({ block: 'start' }); e.preventDefault(); }
    });
    load();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
