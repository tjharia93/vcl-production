/* Production Logs - /production-v3/production-logs (was the Exercise Book Daily Sheet). Source: C:\Second_Brain\scratch\production-logs\ ; deploy with deploy.mjs.
   Posts through the API Server Script "Production Logs API" (method production_logs). Build 1796203764667 */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
  var fmt = function (n) { n = Number(n || 0); return n.toLocaleString('en-GB'); };
  var LS = 'ebs.pending.v1';
  var TEST = /[?&]test=1\b/.test(location.search); // Post runs the server's test_post: writes, then rolls everything back

  var ICON = {
    printing: '<svg viewBox="0 0 24 24"><path d="M6 9V3h12v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M7 14h10v7H7z"/></svg>',
    ruling: '<svg viewBox="0 0 24 24"><circle cx="6" cy="7" r="3"/><path d="M9 7h12"/><path d="M3 13h18M3 17h18M3 21h18"/></svg>',
    folding: '<svg viewBox="0 0 24 24"><path d="M4 5h16l-3 7 3 7H4l3-7z"/></svg>',
    inserts: '<svg viewBox="0 0 24 24"><path d="M4 4h7a3 3 0 0 1 3 3v13a2 2 0 0 0-2-2H4z"/><path d="M20 4h-4a3 3 0 0 0-3 3"/><path d="M20 4v14h-6"/></svg>',
    transfers: '<svg viewBox="0 0 24 24"><path d="M7 7h13l-4-4"/><path d="M17 17H4l4 4"/></svg>',
    packing: '<svg viewBox="0 0 24 24"><path d="M3 7l9-4 9 4v10l-9 4-9-4z"/><path d="M3 7l9 4 9-4"/><path d="M12 11v10"/></svg>',
    checks: '<svg viewBox="0 0 24 24"><path d="M12 3l9 16H3z"/><path d="M12 10v4"/><path d="M12 17h.01"/></svg>'
  };

  /* Column order follows each Excel log tab (EXERCISE BOOK PROD 26.xlsx), with NP/BP/HI5 in one MATERIAL column. */
  var C = {
    date: { key: 'date', label: 'Date', type: 'date', w: 96 },
    name: { key: 'name', label: 'Name', type: 'name', w: 150 },
    shift: { key: 'shift', label: 'Shift', type: 'shift', w: 62 },
    pages: { key: 'pages', label: 'Pages', type: 'pages', w: 62, r: 1 },
    mat: { key: 'mat', label: 'NP / BP', type: 'mat', w: 70 },
    ruling: { key: 'ruling', label: 'Ruling', type: 'ruling', w: 66 },
    size: { key: 'size', label: 'Size', type: 'size', w: 56 },
    machine: { key: 'machine', label: 'Machine', type: 'machine', w: 90 },
    note: { key: 'note', label: 'Note', type: 'text', w: 170 },
    from: { key: 'from', label: 'From', type: 'loc', w: 60 },
    to: { key: 'to', label: 'To', type: 'loc', w: 60 },
    school: { key: 'school', label: 'School', type: 'text', w: 60 }
  };
  function q(label, w) { return { key: 'qty', label: label, type: 'int', w: w || 84, r: 1 }; }
  var TABS = {
    printing: { label: 'Printing', unit: 'sheets', help: 'Covers printed. Miller A4 sheets are 4-up, so they count double as covers.',
      cols: [C.date, C.machine, Object.assign({}, C.name, { label: 'Operator' }), C.shift, C.pages, C.mat, C.ruling, C.size, q('Sheets'), { key: 'printed_ups', label: 'Printed ups', type: 'int', w: 74, r: 1 }, { key: 'covers', label: '= Covers', type: 'calc', w: 84, r: 1 }, C.note],
      excel: ['date', 'machine', 'name', 'shift', 'pages', 'np', 'bp', 'hi5', 'schools', 'ruling', 'size', 'qty', 'skip', 'skip', 'printed_ups', 'note', 'skip'] },
    folding: { label: 'Folding', unit: 'folds', help: 'Folds made, one row per person per book.',
      cols: [C.date, C.name, C.shift, C.pages, C.mat, C.ruling, C.size, q('Folds'), C.note],
      excel: ['date', 'name', 'shift', 'pages', 'np', 'bp', 'ruling', 'size', 'qty', 'skip'] },
    inserts: { label: 'Inserts', unit: 'sets', help: 'Covers put on folds. Covers short on the floor are moved from the Mezzanine, then topped up and flagged. School books: type Y under School; the folds are taken, our covers are not.',
      cols: [C.date, C.name, C.shift, C.pages, C.mat, C.size, C.ruling, q('Sets'), C.note, C.school],
      excel: ['date', 'name', 'shift', 'pages', 'np', 'bp', 'hi5', 'schools', 'size', 'ruling', 'qty', 'skip', 'skip'] },
    transfers: { label: 'Cover moves', unit: 'covers', help: 'Covers moved between the Mezzanine (MZ) and the floor (FLR).',
      cols: [C.date, C.shift, C.name, C.pages, C.mat, C.size, C.ruling, C.from, C.to, q('Covers'), C.note],
      excel: ['date', 'shift', 'name', 'pages', 'np', 'bp', 'hi5', 'schools', 'size', 'ruling', 'from', 'to', 'qty', 'note', 'skip'] },
    packing: { label: 'Packing', unit: 'cartons', help: 'Full cartons packed (and loose books). Takes inserts and empty cartons, puts books into Finished Goods.',
      cols: [C.date, C.name, C.shift, C.pages, C.mat, C.size, C.ruling, q('Cartons', 74), { key: 'loose', label: 'Loose', type: 'int', w: 64, r: 1 }, C.note, C.school],
      excel: ['date', 'name', 'shift', 'pages', 'np', 'bp', 'size', 'ruling', 'qty', 'loose', 'note'] },
    ruling: { label: 'Ruling', unit: 'reams', help: 'Ruling machine runs, one row per reel. Rows read from a photo come in as Pending: check them against the sheet and Approve. Nothing here moves stock.' },
    checks: { label: 'Checks', unit: '', help: 'Automatic top-ups, Mezzanine moves, flagged entries and ruling runs to approve in the dates shown. Review these.' }
  };
  var ORDER = ['printing', 'ruling', 'folding', 'inserts', 'transfers', 'packing', 'checks'];
  function entryTab(t) { return t !== 'checks' && t !== 'ruling'; } // tabs with typed rows that post stock

  var S = { tab: 'folding', meta: null, log: [], rul: [], rphotos: [], pending: {}, shift: 'Day', filter: '', lastPlan: null, busy: false };

  /* ---------- helpers ---------- */
  function csrf() { return (window.frappe && frappe.csrf_token) || window.csrf_token || ''; }
  function api(action, extra, method) {
    var body = Object.assign({ action: action }, extra || {});
    if (method === 'GET') {
      var qs = Object.keys(body).map(function (k) { return k + '=' + encodeURIComponent(body[k]); }).join('&');
      return fetch('/api/method/production_logs?' + qs, { credentials: 'same-origin', headers: { Accept: 'application/json' } }).then(handle);
    }
    return fetch('/api/method/production_logs', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Frappe-CSRF-Token': csrf() }, body: JSON.stringify(body) }).then(handle);
  }
  function handle(r) {
    return r.text().then(function (t) {
      var j = {}; try { j = JSON.parse(t); } catch (e) { j = {}; }
      if (!r.ok) {
        var m = '';
        try { if (j._server_messages) m = JSON.parse(JSON.parse(j._server_messages)[0]).message; } catch (e) {}
        m = (m || j.exception || ('HTTP ' + r.status)).replace(/<[^>]+>/g, ' ');
        throw new Error(m);
      }
      return j.message;
    });
  }
  function iso(d) { var x = new Date(d.getTime() - d.getTimezoneOffset() * 60000); return x.toISOString().slice(0, 10); }
  function today() { return (S.meta && S.meta.today) || iso(new Date()); }
  function addDays(s, n) { var d = new Date(s + 'T12:00:00'); d.setDate(d.getDate() + n); return iso(d); }
  function showDate(s) { return s && s.length >= 10 ? s.slice(8, 10) + '/' + s.slice(5, 7) + '/' + s.slice(0, 4) : (s || ''); }
  var MON = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };
  function parseDate(t) {
    t = String(t || '').trim();
    if (!t) return '';
    var m;
    if ((m = t.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/))) return m[1] + '-' + pad(m[2]) + '-' + pad(m[3]);
    if (/^\d{5}(\.\d+)?$/.test(t)) { var d = new Date(Date.UTC(1899, 11, 30) + Math.floor(+t) * 86400000); return d.toISOString().slice(0, 10); }
    if ((m = t.match(/^(\d{1,2})[\/.\- ]([A-Za-z]{3})[A-Za-z]*[\/.\- ](\d{2,4})$/))) { var mo = MON[m[2].toLowerCase()]; if (mo) return yr(m[3]) + '-' + pad(mo) + '-' + pad(m[1]); }
    if ((m = t.match(/^(\d{1,2})[\/.\-](\d{1,2})(?:[\/.\-](\d{2,4}))?$/))) {
      var y = m[3] ? yr(m[3]) : today().slice(0, 4);
      return y + '-' + pad(m[2]) + '-' + pad(m[1]);
    }
    if ((m = t.match(/^(\d{1,2})$/))) return today().slice(0, 8) + pad(m[1]);
    return 'bad:' + t;
  }
  function pad(n) { n = String(+n); return n.length < 2 ? '0' + n : n; }
  function yr(y) { y = String(y); return y.length === 2 ? '20' + y : y; }
  function normMat(v) {
    var t = String(v || '').trim().toUpperCase().replace(/[- ]/g, '');
    if (['NP', 'SWR', 'SWARA'].indexOf(t) >= 0) return 'NP';
    if (['BP', 'PNC', 'PRINCE'].indexOf(t) >= 0) return 'BP';
    if (['HI5', 'HIFIVE'].indexOf(t) >= 0) return 'HI5';
    return String(v || '').trim().toUpperCase();
  }
  function normShift(v) { var t = String(v || '').trim().toLowerCase(); return t[0] === 'd' ? 'Day' : t[0] === 'n' ? 'Night' : String(v || '').trim(); }
  function normRuling(v) { var t = String(v || '').trim().toUpperCase(); return { PLAIN: 'PLN', SP: 'SQ', 'SQUARE': 'SQ' }[t] || t; }
  function normLoc(v) { var t = String(v || '').trim().toUpperCase(); return t.indexOf('M') === 0 ? 'MZ' : t.indexOf('F') === 0 ? 'FLR' : t; }
  function intOf(v) { var t = String(v == null ? '' : v).replace(/[, ]/g, '').trim(); if (t === '') return null; var n = Number(t); return isFinite(n) ? n : NaN; }
  var BRANDCODE = { NP: 'SWR', BP: 'PNC', HI5: 'HI5' };
  function groupOk(r, needIns) {
    if (!S.meta) return true;
    var bc = BRANDCODE[r.mat]; var p = intOf(r.pages);
    return S.meta.groups.some(function (g) { return g.brand === bc && g.size === r.size && +g.pages === p && g.ruling === r.ruling && (!needIns || g.ins); });
  }
  function stdUps(r) { return r.size === 'A5' ? 3 : 2; }
  function defUps(r) { return (String(r.machine || '').toLowerCase() === 'miller' && r.size === 'A4') ? 4 : stdUps(r); }
  function coversOf(r) { var s = intOf(r.qty); if (!s) return ''; var p = intOf(r.printed_ups) || defUps(r); return Math.floor(s * p / stdUps(r)); }
  function uid() { return 'r' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }
  function editable(tab) { return TABS[tab].cols.filter(function (c) { return c.type !== 'calc'; }); }
  function isBlank(r, tab) { return editable(tab).every(function (c) { return c.key === 'date' || c.key === 'shift' || !String(r[c.key] == null ? '' : r[c.key]).trim(); }); }

  function save() { try { localStorage.setItem(LS, JSON.stringify(S.pending)); } catch (e) {} }
  function load() { try { S.pending = JSON.parse(localStorage.getItem(LS) || '{}') || {}; } catch (e) { S.pending = {}; } }
  function rowsOf(tab) { if (!S.pending[tab]) S.pending[tab] = []; return S.pending[tab]; }
  function ensureBlank(tab) {
    var rows = rowsOf(tab), n = 0;
    for (var i = rows.length - 1; i >= 0 && isBlank(rows[i], tab); i--) n++;
    while (n < 3) { rows.push({ id: uid() }); n++; }
  }

  /* ---------- validation ---------- */
  function validate(r, tab) {
    var e = {};
    if (isBlank(r, tab)) return e;
    var d = r.date;
    if (!d) e.date = 'Date missing';
    else if (d.indexOf('bad:') === 0) e.date = 'Write the date as dd/mm/yyyy';
    else if (d > today()) e.date = 'Date is in the future';
    else if (d < addDays(today(), -((S.meta && S.meta.back_days) || 31))) e.date = 'More than ' + ((S.meta && S.meta.back_days) || 31) + ' days back';
    if (r.shift !== 'Day' && r.shift !== 'Night') e.shift = 'Day or Night';
    if (tab !== 'transfers' && !String(r.name || '').trim()) e.name = 'Name missing';
    if (['NP', 'BP', 'HI5'].indexOf(r.mat) < 0) e.mat = 'NP, BP or HI5';
    if (r.size !== 'A4' && r.size !== 'A5') e.size = 'A4 or A5';
    if (!intOf(r.pages)) e.pages = 'Pages';
    if (!r.ruling) e.ruling = 'Ruling';
    var qn = intOf(r.qty);
    if (tab !== 'packing' || !intOf(r.loose)) { if (!qn || qn < 0 || qn % 1) e.qty = 'Whole number above 0'; }
    if (tab === 'printing') {
      var ms = ((S.meta && S.meta.machines) || []).map(function (m) { return m.name.toLowerCase(); });
      if (ms.indexOf(String(r.machine || '').toLowerCase()) < 0) e.machine = 'Pick ' + ((S.meta && S.meta.machines) || []).map(function (m) { return m.name; }).join(' or ');
      var pu = intOf(r.printed_ups); if (pu !== null && (!pu || pu % 1)) e.printed_ups = 'Ups';
    }
    if (tab === 'transfers') {
      if (['MZ', 'FLR'].indexOf(r.from) < 0) e.from = 'MZ or FLR';
      if (['MZ', 'FLR'].indexOf(r.to) < 0 || r.to === r.from) e.to = 'The other place';
    }
    if (tab === 'packing') { var l = intOf(r.loose); if (l !== null && (isNaN(l) || l < 0 || l % 1)) e.loose = 'Whole number'; }
    if (!e.mat && !e.size && !e.pages && !e.ruling && !groupOk(r, tab === 'inserts' || tab === 'packing')) {
      e.ruling = 'No ' + ({ NP: 'Swara', BP: 'Prince', HI5: 'Hi5' }[r.mat]) + ' ' + r.size + ' ' + r.pages + 'pg ' + r.ruling + ' item in ERPNext';
      e.pages = e.ruling;
    }
    return e;
  }

  /* ---------- rendering ---------- */
  function renderTabs() {
    var h = '';
    // FP&A KPI-card look: label, big figure with its unit, then what is waiting
    ORDER.forEach(function (t) {
      var v, unit, sub, todo = 0;
      if (t === 'checks') {
        todo = S.log.filter(function (r) { return r.tab === 'auto' || r.flag || (r.tab === 'transfers' && r.auto); }).length + rulChecks().length;
        v = todo; unit = 'to review'; sub = todo ? 'top-ups, flags, ruling' : 'nothing to review';
      } else if (t === 'ruling') {
        todo = S.rul.filter(rulPending).length;
        v = sumOf(S.rul, 'full_reams'); unit = 'reams'; sub = todo ? '<span class="warn">' + todo + ' to approve</span>' : S.rul.length + ' runs, all approved';
      } else {
        var posted = S.log.filter(function (r) { return r.tab === t; });
        todo = rowsOf(t).filter(function (r) { return !isBlank(r, t); }).length;
        v = posted.reduce(function (a, r) { return a + (t === 'packing' ? (+r.cartons || 0) : (+r.qty || 0)); }, 0);
        unit = t === 'printing' ? 'covers' : TABS[t].unit;
        sub = todo ? '<span class="warn">' + todo + ' to post</span>' : posted.length + ' posted';
      }
      h += '<button class="tab' + (todo ? ' a' : '') + (S.tab === t ? ' on' : '') + '" data-tab="' + t + '"><span class="l"><span class="ic">' + ICON[t] + '</span>' + TABS[t].label + '</span>' +
        '<span class="v">' + fmt(v) + ' <small>' + esc(unit) + '</small></span><span class="s">' + sub + '</span></button>';
    });
    $('ebs-tabs').innerHTML = h;
  }

  function cellInput(c, r, tab, errs) {
    var v = r[c.key] == null ? '' : r[c.key];
    if (c.type === 'date') v = v ? (v.indexOf('bad:') === 0 ? v.slice(4) : showDate(v)) : '';
    var list = { name: 'ebs-dl-name', shift: 'ebs-dl-shift', mat: 'ebs-dl-mat', size: 'ebs-dl-size', ruling: 'ebs-dl-ruling', pages: 'ebs-dl-pages', machine: 'ebs-dl-machine', loc: 'ebs-dl-loc' }[c.type];
    var ph = '';
    if (c.type === 'date') ph = showDate($('ebs-date').value || today());
    if (c.type === 'shift') ph = S.shift;
    if (c.key === 'printed_ups') ph = String(defUps(r));
    var bad = errs[c.key];
    return '<td class="' + (bad ? 'bad' : '') + (c.r ? ' r' : '') + '"' + (bad ? ' title="' + esc(bad) + '"' : '') + '><input data-k="' + c.key + '" value="' + esc(v) + '"' +
      (list ? ' list="' + list + '"' : '') + (ph ? ' placeholder="' + esc(ph) + '"' : '') + (c.r ? ' style="text-align:right"' : '') +
      (c.type === 'int' || c.type === 'pages' ? ' inputmode="numeric"' : '') + ' autocomplete="off" spellcheck="false"></td>';
  }

  function statusCell(r) {
    var s = r.status || {};
    if (s.entries && s.entries.length) return '<span class="pill ok">Posted</span>';
    if (s.errors && s.errors.length) {
      return '<span class="msgs"><span class="e">' + esc(s.errors.join(' ')) + '</span>' + (s.dup ? ' <label style="white-space:nowrap"><input type="checkbox" data-dup="1"' + (r.allow_dup ? ' checked' : '') + '> post again</label>' : '') + '</span>';
    }
    if (s.warnings && s.warnings.length) return '<span class="msgs"><span class="w">' + esc(s.warnings.join(' ')) + '</span></span>';
    if (s.checked) return '<span class="pill ok">Ready</span>';
    return '';
  }

  function matchFilter(r) {
    if (S.only === 'draft' && r.docstatus !== 0) return false;
    if (S.only === 'flag' && !r.flag) return false;
    if (!S.filter) return true;
    var t = [r.name, r.operator, r.machine, r.mat || r.brand, r.size, r.pages, r.ruling, r.entry].join(' ').toLowerCase();
    return S.filter.toLowerCase().split(/\s+/).every(function (w) { return t.indexOf(w) >= 0; });
  }

  function postedCells(c, r, tab) {
    var v;
    switch (c.key) {
      case 'date': v = showDate(r.date); break;
      case 'shift': v = (r.shift || '').replace(' Shift', ''); break;
      case 'mat': v = r.brand; break;
      case 'name': v = tab === 'printing' ? (r.operator || '') : r.name; break;
      case 'machine': v = r.machine; break;
      case 'qty': v = tab === 'printing' ? (r.sheets ? fmt(r.sheets) : '') : tab === 'packing' ? (r.cartons || '') : fmt(r.qty); break;
      case 'covers': v = fmt(r.qty); break;
      case 'loose': v = r.loose || ''; break;
      case 'school': v = r.school ? 'Y' : ''; break;
      case 'printed_ups': v = ''; break;
      case 'note': v = ''; break;
      default: v = r[c.key] == null ? '' : r[c.key];
    }
    return '<td class="' + (c.r ? 'r' : '') + (c.key === 'qty' || c.key === 'covers' ? ' num' : '') + '">' + esc(v) + '</td>';
  }

  function render(focus) {
    renderTabs();
    var tab = S.tab, T = TABS[tab];
    $('ebs-ttl').textContent = T.label;
    $('ebs-help').textContent = T.help;
    var showEntry = entryTab(tab);
    $('ebs-addrows').style.display = showEntry ? '' : 'none';
    $('ebs-clear').style.display = showEntry ? '' : 'none';
    updateOnly(tab);
    rulAllBtn();
    if (tab === 'checks') return renderChecks();
    if (tab === 'ruling') return renderRuling();
    ensureBlank(tab);
    var cols = T.cols;
    var h = '<table class="g"><thead><tr><th class="r">#</th>' + cols.map(function (c) { return '<th' + (c.r ? ' class="r"' : '') + ' style="min-width:' + c.w + 'px">' + esc(c.label) + '</th>'; }).join('') + '<th>Status / entry</th><th></th></tr></thead><tbody>';
    var posted = S.log.filter(function (r) { return r.tab === tab && matchFilter(r); });
    posted.sort(function (a, b) { return (a.date + a.shift + (a.name || '')).localeCompare(b.date + b.shift + (b.name || '')) || (a.entry || '').localeCompare(b.entry || ''); });
    var last = '', n = 0;
    posted.forEach(function (r) {
      var k = r.date + '|' + r.shift;
      if (k !== last) {
        last = k;
        var grp = posted.filter(function (x) { return x.date + '|' + x.shift === k; });
        var tot = grp.reduce(function (a, x) { return a + (tab === 'packing' ? (+x.cartons || 0) : (+x.qty || 0)); }, 0);
        var d = new Date(r.date + 'T12:00:00');
        h += '<tr class="day"><td colspan="' + (cols.length + 3) + '">' + d.toLocaleDateString('en-GB', { weekday: 'short' }) + ' ' + showDate(r.date) + ' · ' + esc((r.shift || 'shift not recorded').replace(' Shift', ' shift')) + ' · ' + grp.length + ' rows posted · ' + fmt(tot) + ' ' + (tab === 'printing' ? 'covers' : T.unit) + '</td></tr>';
      }
      n++;
      h += '<tr class="posted' + (r.docstatus === 0 ? ' draft' : '') + '"><td class="rn">' + n + '</td>' + cols.map(function (c) { return postedCells(c, r, tab); }).join('') +
        '<td class="st"><a class="ent"' + (r.docstatus === 0 ? ' data-draft="' + esc(r.entry) + '"' : '') + ' target="_blank" href="/app/stock-entry/' + encodeURIComponent(r.entry) + '" title="' + esc(r.remarks) + '">' + esc(r.entry) + '</a> ' +
        (r.docstatus === 0 ? '<span class="pill draft" data-draft="' + esc(r.entry) + '" style="cursor:pointer" title="Click to review and submit">Draft</span>' : '') + (r.flag ? ' <span class="pill warn" data-why="' + esc(r.entry) + '" style="cursor:pointer" title="Click to see why">FLAG</span>' : '') + '</td><td></td></tr>' +
        (r.flag && S.only === 'flag' ? '<tr class="flagwhy"><td></td><td colspan="' + (cols.length + 2) + '" style="white-space:normal;background:var(--amberw);color:var(--amber);font-size:12px;padding:6px 10px">' + esc(flagWhy(r.remarks)) + '</td></tr>' : '');
    });
    if (posted.length) h += '<tr class="day"><td colspan="' + (cols.length + 3) + '">New rows to post</td></tr>';
    rowsOf(tab).forEach(function (r, i) {
      var errs = isBlank(r, tab) ? {} : validate(r, tab);
      h += '<tr class="pending" data-id="' + r.id + '"><td class="rn">' + (i + 1) + '</td>' + cols.map(function (c) {
        if (c.type === 'calc') return '<td class="calc" data-calc="' + c.key + '">' + (c.key === 'covers' ? esc(coversOf(r) === '' ? '' : fmt(coversOf(r))) : '') + '</td>';
        return cellInput(c, r, tab, errs);
      }).join('') + '<td class="st">' + statusCell(r) + '</td><td class="x"><button title="Remove row" data-del="1">×</button></td></tr>';
    });
    h += '</tbody></table>';
    S.rendering = true;
    try { $('ebs-gridwrap').innerHTML = h; } finally { S.rendering = false; }
    renderFoot();
    renderBar();
    if (focus) {
      var tr = document.querySelector('#ebs-gridwrap tr[data-id="' + focus.id + '"]');
      var inp = tr && tr.querySelector('input[data-k="' + focus.k + '"]');
      if (inp) { inp.focus(); try { inp.setSelectionRange(inp.value.length, inp.value.length); } catch (e) {} }
    }
  }

  function renderChecks() {
    var rows = S.log.filter(function (r) { return (r.tab === 'auto' || r.flag || (r.tab === 'transfers' && r.auto)) && matchFilter(r); });
    // ruling runs that are Pending or flagged, in the same row shape (entry links to the ruling run)
    rulChecks().filter(rulMatch).forEach(function (r) {
      rows.push({ date: r.date, shift: r.shift, name: 'Ruling ' + (r.machine || '') + ' ' + (r.operator || ''), brand: r.output, qty: r.full_reams || 0, entry: r.name, rul: 1,
        remarks: r.flags.length ? r.flags.join(' · ') : 'Pending approval' });
    });
    rows.sort(function (a, b) { return (a.date + a.shift).localeCompare(b.date + b.shift) || a.entry.localeCompare(b.entry); });
    if (!rows.length) { S.rendering = true; try { $('ebs-gridwrap').innerHTML = '<div class="empty">Nothing to review in these dates.</div>'; } finally { S.rendering = false; } renderFoot(); renderBar(); return; }
    var h = '<table class="g"><thead><tr><th>Date</th><th>Shift</th><th>What</th><th>Book</th><th class="r">Qty</th><th>Entry</th><th>Why (from the entry)</th></tr></thead><tbody>';
    rows.forEach(function (r) {
      var why = r.rul ? '' : (r.remarks || '').split(' · ').filter(function (p) { return /FLAG|Covers moved|Moved /.test(p); }).join(' · ');
      h += '<tr class="posted"><td>' + showDate(r.date) + '</td><td>' + esc((r.shift || '').replace(' Shift', '')) + '</td><td>' + esc(r.name) + '</td><td>' + esc([r.brand, r.size, r.pages && r.pages + 'pg', r.ruling].filter(Boolean).join(' ')) +
        '</td><td class="r num">' + fmt(r.qty || r.books || 0) + (r.rul ? ' reams' : '') + '</td><td><a class="ent" target="_blank" href="' + (r.rul ? '/app/vcl-eb-ruling-run/' : '/app/stock-entry/') + encodeURIComponent(r.entry) + '">' + esc(r.entry) + '</a></td><td style="white-space:normal;min-width:320px">' + esc(why || r.remarks) + '</td></tr>';
    });
    S.rendering = true;
    try { $('ebs-gridwrap').innerHTML = h + '</tbody></table>'; } finally { S.rendering = false; }
    renderFoot(); renderBar();
  }

  function renderFoot() {
    var tab = S.tab;
    if (tab === 'checks') { $('ebs-foot').innerHTML = '<span>Top-ups add stock that was never recorded as made: replace them when the real printing or folding figures arrive.</span>'; return; }
    if (tab === 'ruling') {
      var rd = S.rul.filter(function (r) { return r.shift === 'Day Shift'; }), rn = S.rul.filter(function (r) { return r.shift === 'Night Shift'; });
      var np = S.rul.filter(rulPending).length;
      $('ebs-foot').innerHTML = '<span>Ruled ' + showDate($('ebs-from').value) + ' to ' + showDate($('ebs-to').value) + ': <b>' + fmt(sumOf(S.rul, 'full_reams')) + '</b> reams, <b>' + fmt(sumOf(S.rul, 'sheets_counted')) + '</b> sheets (day ' + fmt(sumOf(rd, 'sheets_counted')) + ', night ' + fmt(sumOf(rn, 'sheets_counted')) + ')</span>' +
        '<span>Pending: <b' + (np ? ' style="color:var(--amber)"' : '') + '>' + np + '</b> run' + (np === 1 ? '' : 's') + '</span>' +
        '<span style="color:var(--ink3)">To correct a value, open the RUL entry in ERPNext. Waste % shows only for reels weighed before and after, or finished.</span>';
      return;
    }
    var posted = S.log.filter(function (r) { return r.tab === tab; });
    var val = function (r) { return tab === 'packing' ? (+r.cartons || 0) : (+r.qty || 0); };
    var day = posted.filter(function (r) { return r.shift === 'Day Shift'; }).reduce(function (a, r) { return a + val(r); }, 0);
    var night = posted.filter(function (r) { return r.shift === 'Night Shift'; }).reduce(function (a, r) { return a + val(r); }, 0);
    var pend = rowsOf(tab).filter(function (r) { return !isBlank(r, tab); });
    var pq = pend.reduce(function (a, r) { return a + (tab === 'printing' ? (+coversOf(r) || 0) : (intOf(r.qty) || 0)); }, 0);
    var u = tab === 'printing' ? 'covers' : TABS[tab].unit;
    $('ebs-foot').innerHTML = '<span>Posted ' + showDate($('ebs-from').value) + ' to ' + showDate($('ebs-to').value) + ': <b>' + fmt(day + night) + '</b> ' + u + ' (day ' + fmt(day) + ', night ' + fmt(night) + ')</span>' +
      '<span>Not posted yet: <b>' + pend.length + '</b> rows, <b>' + fmt(pq) + '</b> ' + u + '</span>' +
      '<span style="color:var(--ink3)">Keys: Enter = down, Tab = right, ↑ ↓ move, Ctrl+D = copy from the row above. Paste from Excel with Ctrl+V on the Date cell.</span>';
  }

  function allPending() {
    var out = [];
    ORDER.forEach(function (t) { if (!entryTab(t)) return; rowsOf(t).forEach(function (r) { if (!isBlank(r, t)) out.push({ tab: t, r: r }); }); });
    return out;
  }
  function renderBar() {
    var p = allPending();
    var bad = p.filter(function (x) { return Object.keys(validate(x.r, x.tab)).length; }).length;
    var byTab = {};
    p.forEach(function (x) { byTab[x.tab] = (byTab[x.tab] || 0) + 1; });
    var parts = Object.keys(byTab).map(function (t) { return byTab[t] + ' ' + TABS[t].label.toLowerCase(); });
    $('ebs-barinfo').innerHTML = p.length ? '<b>' + p.length + ' row' + (p.length > 1 ? 's' : '') + ' to post</b> (' + esc(parts.join(', ')) + ')' + (bad ? ' · <span style="color:var(--red)">' + bad + ' with a problem (red cells)</span>' : '') : 'Nothing waiting. Type rows above or paste them from Excel.';
    $('ebs-check').disabled = !p.length || S.busy || !S.meta.can_post;
    $('ebs-post').disabled = !p.length || S.busy || !S.meta.can_post;
    if (!S.meta.can_post) $('ebs-barinfo').innerHTML += ' · <span style="color:var(--amber)">Your login can view but not post (needs a Stock, Manufacturing or VCL Production role).</span>';
  }

  function banner(text, kind) { var b = $('ebs-banner'); b.className = 'banner show ' + (kind || 'info'); b.innerHTML = text; if (!text) b.className = 'banner'; }

  function datalists() {
    var m = S.meta, h = '';
    function dl(id, vals) { h += '<datalist id="' + id + '">' + vals.map(function (v) { return '<option value="' + esc(v) + '">'; }).join('') + '</datalist>'; }
    var names = (m.names[S.tab] || []).slice();
    S.log.forEach(function (r) { var n = S.tab === 'printing' ? r.operator : r.name; if (r.tab === S.tab && n && names.indexOf(n) < 0 && n.toUpperCase() !== n) names.push(n); });
    if (S.tab === 'printing') ['Robert', 'Obadiah'].forEach(function (n) { if (names.map(function (x) { return x.toLowerCase(); }).indexOf(n.toLowerCase()) < 0) names.push(n); });
    dl('ebs-dl-name', names.sort());
    dl('ebs-dl-shift', ['Day', 'Night']);
    dl('ebs-dl-mat', ['NP', 'BP', 'HI5']);
    dl('ebs-dl-size', ['A4', 'A5']);
    var rul = {}, pg = {};
    m.groups.forEach(function (g) { rul[g.ruling] = 1; pg[g.pages] = 1; });
    dl('ebs-dl-ruling', Object.keys(rul).sort());
    dl('ebs-dl-pages', Object.keys(pg).sort(function (a, b) { return a - b; }));
    dl('ebs-dl-machine', m.machines.map(function (x) { return x.name; }));
    dl('ebs-dl-loc', ['MZ', 'FLR']);
    var d = $('ebs-dls'); if (!d) { d = document.createElement('div'); d.id = 'ebs-dls'; document.body.appendChild(d); }
    d.innerHTML = h;
  }

  /* ---------- editing ---------- */
  function findRow(tr) { var id = tr && tr.getAttribute('data-id'); return rowsOf(S.tab).filter(function (r) { return r.id === id; })[0]; }
  function prevRow(r) { var rows = rowsOf(S.tab); var i = rows.indexOf(r); for (var j = i - 1; j >= 0; j--) if (!isBlank(rows[j], S.tab)) return rows[j]; return null; }
  function autofill(r) {
    var p = prevRow(r);
    if (!r.date) r.date = (p && p.date) || $('ebs-date').value || today();
    if (!r.shift) r.shift = (p && p.shift) || S.shift;
    if (S.tab === 'printing' && !r.machine && p) r.machine = p.machine;
    if (S.tab === 'transfers' && !r.from && p) { r.from = p.from; r.to = p.to; }
  }
  function normalise(k, v) {
    switch (k) {
      case 'date': return parseDate(v);
      case 'shift': return normShift(v);
      case 'mat': return normMat(v);
      case 'size': return String(v || '').trim().toUpperCase();
      case 'school': return /^(y|yes|1|x|s|sch|school)$/i.test(String(v || '').trim()) ? 'Y' : '';
      case 'ruling': return normRuling(v);
      case 'from': case 'to': return normLoc(v);
      case 'name': {
        var t = String(v || '').trim(), names = (S.meta.names[S.tab] || []);
        var hit = names.filter(function (n) { return n.toLowerCase() === t.toLowerCase(); })[0];
        if (!hit && t) hit = names.filter(function (n) { return n.toLowerCase().split(' ')[0] === t.toLowerCase(); })[0];
        return hit || (t === t.toUpperCase() ? t.toLowerCase().replace(/\b\w/g, function (c) { return c.toUpperCase(); }) : t);
      }
      case 'machine': { var mm = S.meta.machines.filter(function (x) { return x.name.toLowerCase() === String(v || '').trim().toLowerCase().split(' ')[0]; })[0]; return mm ? mm.name : String(v || '').trim(); }
      default: return String(v == null ? '' : v).trim();
    }
  }
  function onInput(e) {
    var inp = e.target; if (!inp.getAttribute || !inp.getAttribute('data-k')) return;
    var tr = inp.closest('tr'); var r = findRow(tr); if (!r) return;
    var wasBlank = isBlank(r, S.tab);
    r[inp.getAttribute('data-k')] = inp.value;
    if (wasBlank && !isBlank(r, S.tab)) {
      autofill(r);
      tr.querySelectorAll('input[data-k]').forEach(function (x) { var k = x.getAttribute('data-k'); if (k === 'date' && r.date) x.value = showDate(r.date); else if (k !== inp.getAttribute('data-k') && r[k] != null && x.value === '') x.value = r[k]; });
    }
    r.status = null;
    var c = tr.querySelector('[data-calc="covers"]'); if (c) { var tmp = Object.assign({}, r, { size: normalise('size', r.size), machine: normalise('machine', r.machine) }); c.textContent = coversOf(tmp) === '' ? '' : fmt(coversOf(tmp)); }
    save();
  }
  function onBlur(e) {
    var inp = e.target; if (!inp.getAttribute || !inp.getAttribute('data-k')) return;
    if (S.rendering || !inp.isConnected) return; // a redraw removed the focused cell: its old value must not overwrite the row
    var tr = inp.closest('tr'); var r = findRow(tr); if (!r) return;
    var k = inp.getAttribute('data-k');
    r[k] = normalise(k, inp.value);
    inp.value = k === 'date' ? (r.date.indexOf('bad:') === 0 ? r.date.slice(4) : showDate(r.date)) : r[k];
    refreshRow(tr, r);
    save();
    renderTabs(); renderFoot(); renderBar();
  }
  function refreshRow(tr, r) {
    var errs = isBlank(r, S.tab) ? {} : validate(normRow(r), S.tab);
    tr.querySelectorAll('input[data-k]').forEach(function (x) {
      var k = x.getAttribute('data-k'), td = x.parentNode;
      td.classList.toggle('bad', !!errs[k]); if (errs[k]) td.title = errs[k]; else td.removeAttribute('title');
      if (k === 'printed_ups') x.placeholder = String(defUps(normRow(r)));
    });
    var st = tr.querySelector('td.st'); if (st) st.innerHTML = statusCell(r);
    var c = tr.querySelector('[data-calc="covers"]'); if (c) c.textContent = coversOf(normRow(r)) === '' ? '' : fmt(coversOf(normRow(r)));
  }
  function normRow(r) {
    var o = Object.assign({}, r);
    ['date', 'shift', 'mat', 'size', 'ruling', 'from', 'to', 'machine'].forEach(function (k) { if (o[k] != null && o[k] !== '') o[k] = normalise(k, o[k]); });
    if (o.date && o.date.indexOf('-') === 4) {} else if (o.date) o.date = parseDate(o.date);
    return o;
  }
  function move(inp, dr, dc) {
    var tr = inp.closest('tr'), k = inp.getAttribute('data-k');
    var rows = Array.prototype.slice.call(document.querySelectorAll('#ebs-gridwrap tr.pending'));
    var i = rows.indexOf(tr);
    if (dr) {
      var j = i + dr;
      if (j >= rows.length) { rowsOf(S.tab).push({ id: uid() }); var keep = findRow(tr); render(); rows = Array.prototype.slice.call(document.querySelectorAll('#ebs-gridwrap tr.pending')); tr = rows[rowsOf(S.tab).indexOf(keep)]; j = rows.indexOf(tr) + dr; }
      if (j < 0 || j >= rows.length) return;
      var t = rows[j].querySelector('input[data-k="' + k + '"]'); if (t) { t.focus(); t.select(); }
    }
  }
  function onKey(e) {
    var inp = e.target; if (!inp.getAttribute || !inp.getAttribute('data-k')) return;
    if (e.key === 'Enter') { e.preventDefault(); inp.blur(); move(document.activeElement && document.activeElement.getAttribute && document.activeElement.getAttribute('data-k') ? document.activeElement : inp, e.shiftKey ? -1 : 1); return; }
    if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && !e.altKey) { e.preventDefault(); var k = inp.getAttribute('data-k'), tr = inp.closest('tr'); onBlur({ target: inp }); var t2 = tr.querySelector('input[data-k="' + k + '"]'); move(t2 || inp, e.key === 'ArrowDown' ? 1 : -1); return; }
    if ((e.ctrlKey || e.metaKey) && (e.key === 'd' || e.key === 'D')) {
      e.preventDefault();
      var r = findRow(inp.closest('tr')), k2 = inp.getAttribute('data-k'), rows = rowsOf(S.tab), i = rows.indexOf(r);
      if (i > 0) { inp.value = rows[i - 1][k2] == null ? '' : (k2 === 'date' ? showDate(rows[i - 1][k2]) : rows[i - 1][k2]); onInput({ target: inp }); onBlur({ target: inp }); }
    }
  }
  function onPaste(e) {
    var inp = e.target; if (!inp.getAttribute || !inp.getAttribute('data-k')) return;
    var text = (e.clipboardData || window.clipboardData).getData('text');
    if (!text || (text.indexOf('\t') < 0 && text.indexOf('\n') < 0)) return;
    e.preventDefault();
    S.rendering = true; try { inp.blur(); } finally { S.rendering = false; }
    var lines = text.replace(/\r/g, '').split('\n').filter(function (l) { return l.trim() !== ''; });
    var grid = lines.map(function (l) { return l.split('\t'); });
    var tab = S.tab, T = TABS[tab], ed = editable(tab);
    var startKey = inp.getAttribute('data-k'), startCol = ed.map(function (c) { return c.key; }).indexOf(startKey);
    var r0 = findRow(inp.closest('tr')), rows = rowsOf(tab), at = rows.indexOf(r0);
    var width = Math.max.apply(null, grid.map(function (g) { return g.length; }));
    // Excel layout = separate NP and BP columns (each blank, NP, BP or HI-5), pasted from the Date column
    var npI = T.excel.indexOf('np'), bpI = T.excel.indexOf('bp');
    var looksExcel = grid.filter(function (g) { return !/^(date|name)$/i.test(String(g[0] || '').trim()); }).every(function (g) {
      var a = String(g[npI] || '').trim().toUpperCase(), b = String(g[bpI] || '').trim().toUpperCase().replace('-', '');
      return (a === '' || a === 'NP') && (b === '' || b === 'BP' || b === 'HI5') && (a || b);
    });
    var excel = startCol === 0 && width >= T.excel.indexOf('qty') + 1 && looksExcel;
    var added = 0, skipped = 0;
    grid.forEach(function (cells) {
      if (excel && /^(date|name)$/i.test(String(cells[0] || '').trim())) { skipped++; return; }
      var r = rows[at]; if (!r) { r = { id: uid() }; rows.push(r); }
      at++;
      if (excel) {
        var mat = '';
        T.excel.forEach(function (k, ix) {
          var v = String(cells[ix] == null ? '' : cells[ix]).trim();
          if (k === 'skip') return;
          if (k === 'np') { if (v) mat = 'NP'; return; }
          if (k === 'bp') { if (v) mat = /hi/i.test(v) ? 'HI5' : 'BP'; return; }
          if (k === 'hi5') { if (v) mat = 'HI5'; return; }
          if (k === 'schools') { if (v) mat = 'SCHOOLS'; return; }
          r[k] = v;
        });
        r.mat = mat;
      } else {
        cells.forEach(function (v, ix) { var c = ed[startCol + ix]; if (c) r[c.key] = String(v).trim(); });
      }
      Object.keys(r).forEach(function (k) { if (['id', 'status', 'allow_dup'].indexOf(k) < 0) r[k] = normalise(k, r[k]); });
      autofill(r);
      r.status = null;
      added++;
    });
    save(); render();
    banner('Pasted ' + added + ' row' + (added === 1 ? '' : 's') + (excel ? ' in the Excel layout' : '') + (skipped ? ' (skipped ' + skipped + ' header row)' : '') + '. Check the red cells, then press <b>Check &amp; post</b>.', 'info');
  }

  /* ---------- check & post ---------- */
  function payload() {
    return allPending().map(function (x) {
      var r = normRow(x.r);
      return { row_id: x.r.id, tab: x.tab, date: r.date, shift: r.shift, name: r.name, brand: r.mat, size: r.size, pages: r.pages, ruling: r.ruling,
        qty: r.qty, machine: r.machine, printed_ups: x.tab === 'printing' ? (r.printed_ups || defUps(r)) : '', from: r.from, to: r.to,
        loose: r.loose, note: r.note, school: r.school ? 1 : 0, allow_dup: x.r.allow_dup ? 1 : 0 };
    });
  }
  function applyResults(results) {
    var byId = {};
    results.forEach(function (x) { byId[x.row_id] = x; });
    ORDER.forEach(function (t) {
      if (!entryTab(t)) return;
      rowsOf(t).forEach(function (r) {
        var x = byId[r.id]; if (!x) return;
        r.status = { checked: 1, errors: x.errors || [], warnings: x.warnings || [], dup: x.dup || '', entries: x.entries || [] };
      });
    });
  }
  function check(thenPost) {
    var p = payload();
    var bad = allPending().filter(function (x) { return Object.keys(validate(normRow(x.r), x.tab)).length; });
    if (bad.length) {
      S.tab = bad[0].tab; render();
      banner(bad.length + ' row' + (bad.length > 1 ? 's have' : ' has') + ' a red cell. Hover a red cell to see what is wrong, fix it, then try again.', 'bad');
      return;
    }
    S.busy = true; renderBar(); banner('Checking ' + p.length + ' rows against live stock…', 'info');
    api('plan', { rows: JSON.stringify(p) }).then(function (res) {
      S.busy = false; S.lastPlan = res; applyResults(res.results); save(); render();
      var errs = res.results.filter(function (x) { return !x.ok; });
      if (errs.length) {
        var t = errs[0].tab; S.tab = t; render();
        banner(errs.length + ' row' + (errs.length > 1 ? 's' : '') + ' can\'t post yet: see the red text in the Status column' + (errs.some(function (x) { return x.dup; }) ? ' (tick "post again" only if it really is a second lot)' : '') + '.', 'bad');
        if (!thenPost) return;
      } else banner('', '');
      if (thenPost) openModal(res);
      else if (!errs.length) banner('All ' + p.length + ' rows check out. Press <b>Check &amp; post</b> to post them.', 'ok');
    }).catch(function (e) { S.busy = false; renderBar(); banner('Check failed: ' + esc(e.message), 'bad'); });
  }
  function openModal(res) {
    var docs = res.docs, errs = res.results.filter(function (x) { return !x.ok; });
    var auto = docs.filter(function (d) { return d.kind.indexOf('auto') === 0; });
    var tops = docs.filter(function (d) { return d.kind === 'auto_cover' || d.kind === 'auto_fold'; });
    var rowsOk = res.results.filter(function (x) { return x.ok; }).length;
    $('ebs-mtitle').textContent = 'Post ' + rowsOk + ' row' + (rowsOk === 1 ? '' : 's') + ' to ERPNext?';
    $('ebs-msub').textContent = docs.length + ' stock entries will be created and submitted. Nothing is saved until you press Post now.';
    var label = { printing: 'Covers printed', folding: 'Folds', transfers: 'Cover move', inserts: 'Inserts', packing: 'Packing', auto_transfer: 'Auto: Mezzanine to floor', auto_cover: 'Auto: COVER TOP-UP', auto_fold: 'Auto: FOLD TOP-UP' };
    var h = '<div class="kpis"><div class="kpi"><div class="l">Rows</div><div class="v">' + rowsOk + '</div></div><div class="kpi"><div class="l">Entries</div><div class="v">' + docs.length + '</div></div>' +
      '<div class="kpi"><div class="l">Auto moves</div><div class="v">' + (auto.length - tops.length) + '</div></div><div class="kpi"><div class="l">Top-ups (flagged)</div><div class="v" style="color:' + (tops.length ? 'var(--amber)' : 'inherit') + '">' + tops.length + '</div></div></div>';
    if (errs.length) h += '<div class="banner show bad">' + errs.length + ' row' + (errs.length > 1 ? 's are' : ' is') + ' left out (red in the sheet) and stay on the sheet to fix.</div>';
    if (tops.length) h += '<div class="banner show warn">Top-ups add covers or folds that were never recorded as made, so the inserts can post as written. They are flagged for review on the Checks tab.</div>';
    h += '<table class="pv"><thead><tr><th>Date</th><th>Time</th><th>What</th><th>Who</th><th>Book</th><th>Items</th></tr></thead><tbody>';
    docs.forEach(function (d) {
      var bits = d.remarks.split(' · ');
      var who = (bits[1] || '').replace(/^run /, '');
      var grp = (bits.filter(function (b) { return b.indexOf('Group ') === 0; })[0] || '').slice(6).split('|').join(' ');
      var items = d.items.map(function (i) { return (i.s_warehouse && !i.t_warehouse ? '− ' : i.s_warehouse ? '⇄ ' : '+ ') + fmt(i.qty) + ' ' + i.item_code + (i.s_warehouse && i.t_warehouse ? (i.s_warehouse.indexOf('Mezz') >= 0 ? ' (MZ→FLR)' : ' (FLR→MZ)') : i.t_warehouse && i.t_warehouse.indexOf('Finished') >= 0 ? ' (FG)' : ''); }).join('<br>');
      h += '<tr class="' + (d.kind.indexOf('auto') === 0 ? 'auto' : '') + '"><td>' + showDate(d.date) + '</td><td class="mono">' + d.time.slice(0, 5) + '</td><td>' + esc(label[d.kind] || d.kind) + '</td><td>' + esc(who) + '</td><td>' + esc(grp) + '</td><td class="mono" style="font-size:12px">' + items + '</td></tr>';
    });
    $('ebs-mbody').innerHTML = h + '</tbody></table>';
    $('ebs-mnote').textContent = 'Posting is final: to undo, cancel the entry in ERPNext.';
    $('ebs-mgo').disabled = !docs.length;
    $('ebs-mgo').textContent = errs.length ? 'Post the ' + rowsOk + ' good rows' : 'Post now';
    $('ebs-modal').classList.add('show');
  }
  function post() {
    var p = payload(), errsFirst = (S.lastPlan && S.lastPlan.results || []).filter(function (x) { return !x.ok; }).length;
    $('ebs-mgo').disabled = true; $('ebs-mgo').textContent = 'Posting…';
    S.busy = true; renderBar();
    api(TEST ? 'test_post' : 'post', { rows: JSON.stringify(p), post_good_only: errsFirst ? 1 : 0 }).then(function (res) {
      S.busy = false;
      $('ebs-modal').classList.remove('show');
      applyResults(res.results);
      var done = {};
      res.results.forEach(function (x) { if (x.ok && x.entries && x.entries.length) done[x.row_id] = 1; });
      ORDER.forEach(function (t) { if (entryTab(t)) S.pending[t] = rowsOf(t).filter(function (r) { return !done[r.id]; }); });
      save();
      var made = res.made || [];
      banner('Posted ' + Object.keys(done).length + ' rows as ' + made.length + ' stock entries (' + esc(made[0]) + (made.length > 1 ? ' to ' + esc(made[made.length - 1]) : '') + ').' + (res.results.some(function (x) { return !x.ok; }) ? ' Rows with a problem are still on the sheet.' : ''), 'ok');
      refreshLog();
    }).catch(function (e) {
      S.busy = false; $('ebs-mgo').disabled = false; $('ebs-mgo').textContent = 'Post now';
      $('ebs-modal').classList.remove('show');
      banner('Nothing was posted: ' + esc(e.message) + ' The sheet is unchanged; reloading what is in ERPNext so you can see where it stands.', 'bad');
      refreshLog();
    });
  }

  /* ---------- draft review / submit + refresh (01/12/2026) ---------- */
  var D = { name: null, doc: null, busy: false };
  function flagWhy(t) { t = String(t || ''); var m = t.match(/FLAG:?\s*([\s\S]*)/); return (m ? m[1] : t).trim() || 'No reason written in the remarks.'; }
  function dmy(s) { s = String(s || ''); return s.length >= 10 ? s.slice(8, 10) + '/' + s.slice(5, 7) + '/' + s.slice(0, 4) : s; }
  function dModal() {
    var m = $('ebs-dmodal');
    if (m) return m;
    m = document.createElement('div');
    m.className = 'modal'; m.id = 'ebs-dmodal';
    m.innerHTML = '<div class="box" style="max-width:760px">' +
      '<div class="mh"><h2 id="ebs-dtitle">Draft entry</h2><div class="sub" id="ebs-dsub" style="margin:4px 0 0"></div></div>' +
      '<div class="mb" id="ebs-dbody"></div>' +
      '<div class="mf"><span class="sp" id="ebs-dnote"></span>' +
      '<button class="btn" id="ebs-dopen">Open in ERPNext</button>' +
      '<button class="btn" id="ebs-dback">Back to the sheet</button>' +
      '<button class="btn pri" id="ebs-dgo" disabled>Submit</button></div></div>';
    ($('ebs-modal') ? $('ebs-modal').parentNode : document.body).appendChild(m);
    m.addEventListener('click', function (e) { if (e.target === m && !D.busy) closeDraft(); });
    $('ebs-dback').addEventListener('click', function () { if (!D.busy) closeDraft(); });
    $('ebs-dopen').addEventListener('click', function () { if (D.name) window.open('/app/stock-entry/' + encodeURIComponent(D.name), '_blank'); });
    $('ebs-dgo').addEventListener('click', submitDraft);
    return m;
  }
  function dNote(text, kind) { var n = $('ebs-dnote'); n.innerHTML = text || ''; n.style.color = kind === 'bad' ? 'var(--red)' : kind === 'ok' ? 'var(--green)' : ''; }
  function closeDraft() { var m = $('ebs-dmodal'); if (m) m.classList.remove('show'); D.name = null; D.doc = null; }
  function openDraft(name, why) {
    var m = dModal();
    D.name = name; D.doc = null; D.busy = false; D.why = !!why;
    $('ebs-dtitle').textContent = why ? 'Why ' + name + ' is flagged' : 'Submit draft ' + name + '?';
    $('ebs-dsub').textContent = 'Loading the entry from ERPNext...';
    $('ebs-dbody').innerHTML = '';
    $('ebs-dgo').disabled = true; $('ebs-dgo').textContent = 'Submit';
    dNote('');
    m.classList.add('show');
    fetch('/api/method/frappe.client.get?doctype=' + encodeURIComponent('Stock Entry') + '&name=' + encodeURIComponent(name), { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      .then(handle)
      .then(function (res) {
        if (D.name !== name) return;
        var d = res || {}; D.doc = d;
        $('ebs-dsub').textContent = (d.stock_entry_type || d.purpose || 'Stock Entry') + ' · posting ' + dmy(d.posting_date) + ' ' + String(d.posting_time || '').slice(0, 5);
        var rows = (d.items || []).map(function (i) {
          return '<tr><td>' + esc(i.item_code) + '<div style="font-size:11px;color:var(--ink3)">' + esc(i.item_name || '') + '</div></td>' +
            '<td class="r num">' + fmt(i.qty) + ' ' + esc(i.uom || i.stock_uom || '') + '</td>' +
            '<td>' + esc(i.s_warehouse || '') + '</td><td>' + esc(i.t_warehouse || '') + '</td></tr>';
        }).join('');
        $('ebs-dbody').innerHTML =
          '<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="text-align:left;border-bottom:1px solid var(--line)"><th>Item</th><th class="r">Qty</th><th>From</th><th>To</th></tr></thead><tbody>' + rows + '</tbody></table>' +
          (d.remarks ? '<div style="margin-top:10px;font-size:12px;color:var(--ink2)">' + esc(d.remarks) + '</div>' : '');
        if (/FLAG/.test(d.remarks || '')) $('ebs-dbody').innerHTML = '<div style="background:var(--amberw);color:var(--amber);border-radius:8px;padding:10px 12px;margin-bottom:12px;font-size:13px"><b>Flagged:</b> ' + esc(flagWhy(d.remarks)) + '</div>' + $('ebs-dbody').innerHTML;
        $('ebs-dgo').style.display = d.docstatus === 0 ? '' : 'none';
        if (why && /FLAG/.test(d.remarks || '')) {
          $('ebs-dbody').innerHTML += '<label for="ebs-dcheck" style="display:block;margin-top:14px;font-size:12px;font-weight:600">What did you check?</label>' +
            '<textarea id="ebs-dcheck" rows="2" maxlength="300" placeholder="e.g. Confirmed with Esther, 9,260 is right" style="width:100%;margin-top:4px;padding:8px;border:1px solid var(--line);border-radius:8px;font:inherit;font-size:13px"></textarea>';
          $('ebs-dgo').style.display = ''; $('ebs-dgo').disabled = false; $('ebs-dgo').textContent = 'Mark as checked';
          dNote('Takes the flag off the sheet. No stock moves.');
          return;
        }
        if (d.docstatus === 0) { D.why = false; $('ebs-dgo').disabled = false; dNote('Submitting moves the stock in ERPNext.'); }
        else if (why) { dNote(d.docstatus === 1 ? 'Submitted.' : 'Cancelled.'); }
        else { dNote(d.docstatus === 1 ? 'Already submitted.' : 'This entry is cancelled.', 'bad'); refreshLog(); }
      })
      .catch(function (e) { if (D.name === name) { $('ebs-dsub').textContent = ''; dNote('Could not load the entry: ' + esc(e.message), 'bad'); } });
  }
  function submitDraft() {
    if (!D.doc || D.busy) return;
    if (D.why) return checkFlag();
    var name = D.name;
    D.busy = true; $('ebs-dgo').disabled = true; $('ebs-dgo').textContent = 'Submitting...'; dNote('');
    fetch('/api/method/frappe.client.submit', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Frappe-CSRF-Token': csrf() },
      body: JSON.stringify({ doc: D.doc }) })
      .then(handle)
      .then(function () {
        D.busy = false; closeDraft();
        banner('Submitted ' + esc(name) + '. The stock has moved in ERPNext.', 'ok');
        refreshLog();
      })
      .catch(function (e) {
        D.busy = false; $('ebs-dgo').disabled = false; $('ebs-dgo').textContent = 'Submit';
        dNote('Not submitted: ' + esc(e.message), 'bad');
      });
  }
  function checkFlag() {
    var name = D.name, box = $('ebs-dcheck'), note = box ? box.value.trim() : '';
    if (note.length < 3) { dNote('Write what you checked first.', 'bad'); if (box) box.focus(); return; }
    D.busy = true; $('ebs-dgo').disabled = true; $('ebs-dgo').textContent = 'Saving...'; dNote('');
    api('clear_flag', { entry: name, note: note }, 'POST')
      .then(function () {
        D.busy = false; closeDraft();
        banner('Flag cleared on ' + esc(name) + '. Your note is in its Remarks and timeline.', 'ok');
        refreshLog();
      })
      .catch(function (e) {
        D.busy = false; $('ebs-dgo').disabled = false; $('ebs-dgo').textContent = 'Mark as checked';
        dNote('Not cleared: ' + esc(e.message), 'bad');
      });
  }
  function quickRefresh(btn) {
    if (btn.disabled) return;
    btn.disabled = true; var t = btn.textContent; btn.textContent = 'Refreshing...';
    Promise.resolve(refreshLog()).then(function () {
      btn.disabled = false; btn.textContent = t;
      var now = new Date(); btn.title = 'Last refreshed ' + pad(now.getHours()) + ':' + pad(now.getMinutes());
    });
  }
  document.addEventListener('click', function (e) {
    var dr = e.target.closest && e.target.closest('[data-draft]');
    if (dr) { e.preventDefault(); e.stopPropagation(); openDraft(dr.getAttribute('data-draft')); return; }
    var wy = e.target.closest && e.target.closest('[data-why]');
    if (wy) { e.preventDefault(); e.stopPropagation(); openDraft(wy.getAttribute('data-why'), true); return; }
    var rb = e.target.closest && e.target.closest('#ebs-refresh');
    if (rb) { e.preventDefault(); quickRefresh(rb); }
  }, true);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && D.name && !D.busy) closeDraft(); });
  /* Draft / Flagged filter (01/12/2026): narrows the posted rows; kept across Refresh and tab changes */
  function updateOnly(tab) {
    var seg = $('ebs-only'); if (!seg) return;
    seg.style.display = tab === 'checks' ? 'none' : '';
    var rows = (S.log || []).filter(function (r) { return r.tab === tab; });
    var nd = rows.filter(function (r) { return r.docstatus === 0; }).length;
    var nf = rows.filter(function (r) { return !!r.flag; }).length;
    if (tab === 'ruling') { nd = S.rul.filter(rulPending).length; nf = S.rul.filter(function (r) { return r.flags && r.flags.length; }).length; } // Draft = Pending runs
    [].forEach.call(seg.querySelectorAll('button'), function (b) {
      var o = b.getAttribute('data-o');
      b.classList.toggle('on', (S.only || '') === o);
      b.textContent = o === 'draft' ? 'Draft (' + nd + ')' : o === 'flag' ? 'Flagged (' + nf + ')' : 'All';
    });
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('#ebs-only button');
    if (!b) return;
    e.preventDefault();
    S.only = b.getAttribute('data-o') || '';
    render();
  });

  /* ---------- data ---------- */
  function refreshLog() {
    var f = $('ebs-from').value, t = $('ebs-to').value;
    // ruling runs load beside the stock log; they never enter S.log, so no stock total counts them
    var rul = api('ruling_log', { from: f, to: t }, 'GET').then(function (res) { S.rul = res.rows || []; S.rphotos = res.photos || []; })
      .catch(function (e) { S.rul = []; S.rphotos = []; banner('Could not load the ruling runs: ' + esc(e.message), 'bad'); });
    return Promise.all([api('log', { from: f, to: t }, 'GET'), rul]).then(function (res) { S.log = res[0].rows || []; datalists(); render(); })
      .catch(function (e) { banner('Could not load the posted rows: ' + esc(e.message), 'bad'); });
  }
  function setRange(a, b) { $('ebs-from').value = a; $('ebs-to').value = b; refreshLog(); }

  /* ---------- ruling review (02/12/2026): read-only grid of VCL EB Ruling Run + approve ---------- */
  function sumOf(rows, k) { return rows.reduce(function (a, r) { return a + (+r[k] || 0); }, 0); }
  function rulPending(r) { return r.review_status === 'Pending'; }
  function rulChecks() { return S.rul.filter(function (r) { return rulPending(r) || (r.flags && r.flags.length); }); }
  function rulMatch(r) {
    if (S.tab === 'ruling' && S.only === 'draft' && !rulPending(r)) return false;
    if (S.tab === 'ruling' && S.only === 'flag' && !(r.flags && r.flags.length)) return false;
    if (!S.filter) return true;
    var t = [r.machine, r.operator, r.output, r.name].join(' ').toLowerCase();
    return S.filter.toLowerCase().split(/\s+/).every(function (w) { return t.indexOf(w) >= 0; });
  }
  function rulTime(r) {
    if (!r.start_time && !r.end_time) return '–';
    var nxt = r.span && r.span[1] >= 1440 ? ' ⁺¹' : '';
    return (r.start_time || '?') + '–' + (r.end_time || '?') + nxt;
  }
  function rulWaste(r) {
    // same as v2 eb_ruling.js waste(): theoretical sheets = kg × 1000 ÷ (gsm × reel × cut ÷ 10⁶); waste = 1 − counted ÷ theoretical
    var kg = +r.paper_used_kg || 0;
    if (!kg && +r.start_weight_kg && +r.end_weight_kg) kg = r.start_weight_kg - r.end_weight_kg;
    if (!kg && r.reel_finished && +r.start_weight_kg) kg = +r.start_weight_kg;
    if (!(kg > 0) || !+r.gsm || !+r.reel_width_mm || !+r.cut_size_mm || !+r.sheets_counted) return '';
    var theo = kg * 1000 / (r.gsm * r.reel_width_mm * r.cut_size_mm / 1e6);
    return (Math.round((1 - r.sheets_counted / theo) * 1000) / 10).toFixed(1) + '%';
  }
  function dashPair(a, b) { return (a ? fmt(a) : '–') + ' / ' + (b ? fmt(b) : '–'); }
  function rulPhoto(date, shift) {
    var p = S.rphotos.filter(function (x) { return x.date === date && x.shift === shift; })[0] || S.rphotos.filter(function (x) { return x.date === date; })[0];
    return p ? ' · <a class="ent" target="_blank" href="/app/daily-production-capture/' + encodeURIComponent(p.name) + '" title="The ruling sheet photo for this day">Photo ' + esc(p.name) + ' ↗</a>' : '';
  }
  var RCOLS = [['Machine', 0], ['Operator', 0], ['Time', 0], ['Paper', 0], ['Output', 0], ['Reel mm', 1], ['Start dia / kg', 1], ['End dia / kg', 1], ['Cut mm', 1], ['Reams', 1], ['Bal.', 1], ['Sheets', 1], ['Waste %', 1], ['Status', 0], ['Entry', 0]];
  function renderRuling() {
    var can = S.meta && S.meta.can_post;
    var rows = S.rul.filter(rulMatch);
    var ncol = RCOLS.length + 1;
    var h = '<table class="g"><thead><tr><th class="r">#</th>' + RCOLS.map(function (c) { return '<th' + (c[1] ? ' class="r"' : '') + '>' + c[0] + '</th>'; }).join('') + '</tr></thead><tbody>';
    if (!rows.length) h += '<tr><td colspan="' + ncol + '"><div class="empty">' + (S.rul.length ? 'No ruling runs match the filter.' : 'No ruling runs in these dates.') + '</div></td></tr>';
    var last = '', n = 0;
    rows.forEach(function (r, i) {
      var k = r.date + '|' + r.shift;
      if (k !== last) {
        last = k;
        var grp = rows.filter(function (x) { return x.date + '|' + x.shift === k; });
        var pend = grp.filter(rulPending);
        var d = new Date(r.date + 'T12:00:00');
        h += '<tr class="day"><td colspan="' + ncol + '"><span style="display:flex;align-items:center;gap:8px"><span>' + d.toLocaleDateString('en-GB', { weekday: 'short' }) + ' ' + showDate(r.date) + ' · ' + esc((r.shift || 'shift not recorded').replace(' Shift', ' shift')) + ' · ' + grp.length + ' run' + (grp.length === 1 ? '' : 's') + ' · ' + fmt(sumOf(grp, 'full_reams')) + ' reams · ' + fmt(sumOf(grp, 'sheets_counted')) + ' sheets' + rulPhoto(r.date, r.shift) + '</span>' +
          (pend.length && can ? '<span style="flex:1"></span><button class="btn sm" data-rapprove="' + esc(pend.map(function (x) { return x.name; }).join(',')) + '">Approve all (' + pend.length + ')</button>' : '') + '</span></td></tr>';
      }
      n++;
      var st = rulPending(r)
        ? '<span class="pill warn"' + (can ? ' data-rapprove="' + esc(r.name) + '" style="cursor:pointer" title="Click to approve this run"' : ' title="Waiting for approval"') + '>Pending</span>'
        : '<span class="pill ok" title="' + esc(r.approved_by ? 'Approved by ' + r.approved_by + (r.approved_on ? ' on ' + showDate(r.approved_on.slice(0, 10)) + ' ' + r.approved_on.slice(11, 16) : '') : 'Approved (keyed in by hand)') + '">Approved</span>';
      st += (r.flags || []).map(function (f) { return ' <span class="pill bad" title="' + esc(f) + '">Flag</span>'; }).join('');
      var cells = [esc(r.machine), esc(r.operator), '<span class="mono">' + esc(rulTime(r)) + '</span>', esc([r.material, r.gsm].filter(Boolean).join(' ')), esc(r.output),
        r.reel_width_mm || '', dashPair(r.start_dia_mm, r.start_weight_kg), dashPair(r.end_dia_mm, r.end_weight_kg), r.cut_size_mm || '',
        fmt(r.full_reams), fmt(r.balance_sheets), '<b>' + fmt(r.sheets_counted) + '</b>', rulWaste(r), st,
        '<a class="ent" target="_blank" href="/app/vcl-eb-ruling-run/' + encodeURIComponent(r.name) + '" title="' + esc(r.comments) + '">' + esc(r.name) + '</a>'];
      h += '<tr class="posted"><td class="rn">' + n + '</td>' + cells.map(function (c, ci) { return '<td class="' + (RCOLS[ci][1] ? 'r' : '') + (ci === 11 ? ' num' : '') + (ci === 13 ? ' st' : '') + '">' + c + '</td>'; }).join('') + '</tr>';
      if (S.only === 'flag' && r.flags && r.flags.length) h += '<tr class="flagwhy"><td></td><td colspan="' + (ncol - 1) + '" style="white-space:normal;background:var(--amberw);color:var(--amber);font-size:12px;padding:6px 10px">' + esc(r.flags.join(' · ')) + '</td></tr>';
      // machine sub-total after the last run of this machine in this day + shift
      var nx = rows[i + 1];
      if (!nx || nx.date + '|' + nx.shift !== k || nx.machine !== r.machine) {
        var mg = rows.filter(function (x) { return x.date + '|' + x.shift === k && x.machine === r.machine; });
        var ops = []; mg.forEach(function (x) { if (x.operator && ops.indexOf(x.operator) < 0) ops.push(x.operator); });
        h += '<tr class="msub"><td></td><td colspan="' + (ncol - 1) + '">' + esc(r.machine || 'No machine') + ' · ' + esc(ops.join(', ')) + ' · ' + fmt(sumOf(mg, 'full_reams')) + ' reams · ' + fmt(sumOf(mg, 'sheets_counted')) + ' sheets</td></tr>';
      }
    });
    S.rendering = true;
    try { $('ebs-gridwrap').innerHTML = h + '</tbody></table>'; } finally { S.rendering = false; }
    renderFoot(); renderBar();
  }
  function rulAllBtn() {
    var b = $('ebs-rall'); if (!b) return;
    var np = S.rul.filter(rulPending).length;
    b.style.display = S.tab === 'ruling' && np && S.meta && S.meta.can_post ? '' : 'none';
    b.textContent = 'Approve all pending in range (' + np + ')';
  }

  /* approve confirm: same popup pattern as the draft review (ebs-dmodal), its own box so the two never clash */
  var R = { names: [], busy: false };
  function rModal() {
    var m = $('ebs-rmodal');
    if (m) return m;
    m = document.createElement('div');
    m.className = 'modal'; m.id = 'ebs-rmodal';
    m.innerHTML = '<div class="box" style="max-width:820px">' +
      '<div class="mh"><h2 id="ebs-rtitle">Approve ruling runs?</h2><div class="sub" id="ebs-rsub" style="margin:4px 0 0"></div></div>' +
      '<div class="mb" id="ebs-rbody"></div>' +
      '<div class="mf"><span class="sp" id="ebs-rnote"></span>' +
      '<button class="btn" id="ebs-rback">Back to the sheet</button>' +
      '<button class="btn pri" id="ebs-rgo">Approve</button></div></div>';
    ($('ebs-modal') ? $('ebs-modal').parentNode : document.body).appendChild(m);
    m.addEventListener('click', function (e) { if (e.target === m && !R.busy) closeRul(); });
    $('ebs-rback').addEventListener('click', function () { if (!R.busy) closeRul(); });
    $('ebs-rgo').addEventListener('click', approveRul);
    return m;
  }
  function rNote(text, kind) { var n = $('ebs-rnote'); n.innerHTML = text || ''; n.style.color = kind === 'bad' ? 'var(--red)' : ''; }
  function closeRul() { var m = $('ebs-rmodal'); if (m) m.classList.remove('show'); R.names = []; }
  function openRul(names) {
    var runs = S.rul.filter(function (r) { return names.indexOf(r.name) >= 0 && rulPending(r); });
    if (!runs.length) return;
    var m = rModal();
    R.names = runs.map(function (r) { return r.name; }); R.busy = false;
    var flagged = runs.filter(function (r) { return r.flags && r.flags.length; });
    runs = flagged.concat(runs.filter(function (r) { return !(r.flags && r.flags.length); })); // flagged first
    $('ebs-rtitle').textContent = 'Approve ' + runs.length + ' ruling run' + (runs.length === 1 ? '' : 's') + '?';
    $('ebs-rsub').textContent = 'Check them against the photo first. ' + fmt(sumOf(runs, 'full_reams')) + ' reams, ' + fmt(sumOf(runs, 'sheets_counted')) + ' sheets. Nothing moves stock.';
    var h = flagged.length ? '<div class="banner show warn">' + flagged.length + ' of these ' + (flagged.length === 1 ? 'has' : 'have') + ' flags, listed first. You can still approve them: it is your call per row.</div>' : '';
    h += '<table class="pv"><thead><tr><th>Date</th><th>Shift</th><th>Machine</th><th>Operator</th><th>Time</th><th style="text-align:right">Reams</th><th style="text-align:right">Sheets</th><th>Entry</th></tr></thead><tbody>';
    runs.forEach(function (r) {
      h += '<tr' + (r.flags && r.flags.length ? ' class="auto"' : '') + '><td>' + showDate(r.date) + '</td><td>' + esc((r.shift || '').replace(' Shift', '')) + '</td><td>' + esc(r.machine) + '</td><td>' + esc(r.operator) + '</td><td class="mono">' + esc(rulTime(r)) +
        '</td><td class="mono" style="text-align:right">' + fmt(r.full_reams) + '</td><td class="mono" style="text-align:right">' + fmt(r.sheets_counted) + '</td><td><a class="ent" target="_blank" href="/app/vcl-eb-ruling-run/' + encodeURIComponent(r.name) + '">' + esc(r.name) + '</a></td></tr>' +
        (r.flags && r.flags.length ? '<tr class="auto"><td></td><td colspan="7" style="font-size:12px;color:var(--amber);white-space:normal">' + esc(r.flags.join(' · ')) + '</td></tr>' : '');
    });
    $('ebs-rbody').innerHTML = h + '</tbody></table>';
    $('ebs-rgo').disabled = false; $('ebs-rgo').textContent = 'Approve ' + runs.length;
    rNote(TEST ? 'Practice mode: the approval is checked, then rolled back.' : 'Sets Approved, with your name and the time.');
    m.classList.add('show');
  }
  function approveRul() {
    if (R.busy || !R.names.length) return;
    var names = R.names.slice();
    R.busy = true; $('ebs-rgo').disabled = true; $('ebs-rgo').textContent = 'Approving...'; rNote('');
    var body = { names: JSON.stringify(names) }; if (TEST) body.test = 1;
    api('ruling_approve', body, 'POST').then(function (res) {
      R.busy = false; closeRul();
      var a = (res.approved || []).length, s = (res.skipped || []).length;
      var nt = res.notes || {}, took = Object.keys(nt).filter(function (k) { return /Took /.test(nt[k]); }).length, chk = Object.keys(nt).filter(function (k) { return /CHECK|DIFFERENCE/.test(nt[k]); }).length;
      banner('Approved ' + a + ' ruling run' + (a === 1 ? '' : 's') + '.' + (s ? ' ' + s + ' skipped (already approved).' : '') + (took ? ' Paper taken out of ' + took + ' reel' + (took === 1 ? '' : 's') + '.' : '') + (chk ? ' ' + chk + ' to check: see the run comments.' : ''), chk ? 'warn' : 'ok');
      refreshLog();
    }).catch(function (e) {
      R.busy = false;
      if (TEST && /TEST OK/.test(e.message)) { closeRul(); banner('Practice mode: ' + esc(e.message), 'info'); return; }
      $('ebs-rgo').disabled = false; $('ebs-rgo').textContent = 'Approve ' + names.length;
      rNote('Not approved: ' + esc(e.message), 'bad');
    });
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-rapprove]');
    if (b) { e.preventDefault(); openRul(b.getAttribute('data-rapprove').split(',')); return; }
    if (e.target.closest && e.target.closest('#ebs-rall')) { e.preventDefault(); openRul(S.rul.filter(rulPending).map(function (r) { return r.name; })); }
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && R.names.length && !R.busy) closeRul(); });

  /* ---------- install as a phone app (same approach as VCL Capture /capture) ---------- */
  function addHead() {
    var h = document.head;
    function add(tag, attrs) { var e = document.createElement(tag); for (var k in attrs) e.setAttribute(k, attrs[k]); h.appendChild(e); }
    add('link', { rel: 'manifest', href: '/files/production-logs.webmanifest.json?v=1796203764667' });
    add('link', { rel: 'apple-touch-icon', href: '/files/production-logs-icon-180.png' });
    add('meta', { name: 'apple-mobile-web-app-capable', content: 'yes' });
    add('meta', { name: 'mobile-web-app-capable', content: 'yes' });
    add('meta', { name: 'apple-mobile-web-app-title', content: 'Production Logs' });
    add('meta', { name: 'theme-color', content: '#1C1E2E' });
    if (!document.querySelector('meta[name=viewport]')) add('meta', { name: 'viewport', content: 'width=device-width, initial-scale=1, viewport-fit=cover' });
  }
  var deferred = null;
  function setupInstall() {
    if (window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone) return;
    var btn = $('ebs-install'), ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
    btn.style.display = 'inline-block';
    window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); deferred = e; });
    window.addEventListener('appinstalled', function () { btn.style.display = 'none'; });
    btn.onclick = function () {
      if (deferred) { deferred.prompt(); deferred.userChoice.then(function () { deferred = null; }); return; }
      $('ebs-app').style.display === 'block'
        ? banner(ios ? 'On iPhone: tap Share <b>&#x2191;</b>, then <b>Add to Home Screen</b>.' : 'Open the Chrome menu <b>&#8942;</b> and choose <b>Install app</b> (or <b>Add to Home screen</b>).', 'info')
        : alert(ios ? 'On iPhone: tap Share, then Add to Home Screen.' : 'Open the Chrome menu (three dots) and choose Install app or Add to Home screen.');
    };
  }
  /* Frappe caches pages for minutes (stale for hours), so an installed app can open an old copy.
     Compare this copy's build with the server's and reload to the fresh one if they differ. */
  var BUILD = '1796203764667';
  function selfUpdate() {
    if (BUILD.indexOf('BUILD') >= 0) return; // local preview
    fetch(location.pathname + '?nocache=' + Date.now(), { cache: 'no-store', credentials: 'same-origin' })
      .then(function (r) { return r.text(); })
      .then(function (t) {
        var m = t.match(/EBS_BUILD:(\d+)/);
        if (m && m[1] !== BUILD) { var q = new URLSearchParams(location.search); q.set('b', m[1]); location.replace(location.pathname + '?' + q.toString()); }
      }).catch(function () {});
  }

  function start() {
    try { addHead(); setupInstall(); selfUpdate(); } catch (e) {}
    fetch('/api/method/frappe.auth.get_logged_user', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      .then(function (r) { return r.ok ? r.json() : { message: 'Guest' }; })
      .then(function (j) {
        if (!j.message || j.message === 'Guest') { $('ebs-login').style.display = 'block'; return; }
        return api('meta', {}, 'GET').then(function (m) {
          S.meta = m;
          $('ebs-who').textContent = m.full_name;
          $('ebs-app').style.display = 'block'; $('ebs-bar').style.display = 'flex';
          load();
          try { S.tab = localStorage.getItem('ebs.tab') || 'folding'; S.shift = localStorage.getItem('ebs.shift') || 'Day'; } catch (e) {}
          if (!TABS[S.tab]) S.tab = 'folding';
          $('ebs-date').value = today(); $('ebs-date').max = today();
          Array.prototype.forEach.call($('ebs-shift').children, function (b) { b.classList.toggle('on', b.getAttribute('data-v') === S.shift); });
          wire();
          setRange(addDays(today(), -6), today());
        });
      }).catch(function (e) { $('ebs-app').style.display = 'block'; banner('Could not start: ' + esc(e.message), 'bad'); });
  }
  function wire() {
    $('ebs-tabs').addEventListener('click', function (e) { var b = e.target.closest('[data-tab]'); if (!b) return; S.tab = b.getAttribute('data-tab'); try { localStorage.setItem('ebs.tab', S.tab); } catch (x) {} datalists(); render(); });
    var g = $('ebs-gridwrap');
    g.addEventListener('input', onInput);
    g.addEventListener('focusout', onBlur);
    g.addEventListener('keydown', onKey);
    g.addEventListener('paste', onPaste);
    g.addEventListener('click', function (e) {
      if (e.target.getAttribute('data-del')) { var r = findRow(e.target.closest('tr')); S.pending[S.tab] = rowsOf(S.tab).filter(function (x) { return x !== r; }); save(); render(); }
    });
    g.addEventListener('change', function (e) { if (e.target.getAttribute('data-dup')) { var r = findRow(e.target.closest('tr')); r.allow_dup = e.target.checked ? 1 : 0; save(); } });
    $('ebs-shift').addEventListener('click', function (e) { var b = e.target.closest('button'); if (!b) return; S.shift = b.getAttribute('data-v'); try { localStorage.setItem('ebs.shift', S.shift); } catch (x) {} Array.prototype.forEach.call($('ebs-shift').children, function (x) { x.classList.toggle('on', x === b); }); render(); });
    $('ebs-date').addEventListener('change', function () { render(); });
    $('ebs-from').addEventListener('change', refreshLog);
    $('ebs-to').addEventListener('change', refreshLog);
    $('ebs-quick').addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return; var t = today(), qv = b.getAttribute('data-q');
      if (qv === 'today') setRange(t, t); else if (qv === 'yday') setRange(addDays(t, -1), addDays(t, -1)); else setRange(addDays(t, -6), t);
    });
    $('ebs-q').addEventListener('input', function (e) { S.filter = e.target.value.trim(); render(); });
    $('ebs-addrows').addEventListener('click', function () { for (var i = 0; i < 5; i++) rowsOf(S.tab).push({ id: uid() }); render(); });
    $('ebs-clear').addEventListener('click', function () {
      var b = $('ebs-clear');
      if (b.getAttribute('data-sure')) { S.pending[S.tab] = []; save(); b.removeAttribute('data-sure'); b.textContent = 'Clear unposted'; render(); return; }
      b.setAttribute('data-sure', '1'); b.textContent = 'Sure? Click again'; setTimeout(function () { b.removeAttribute('data-sure'); b.textContent = 'Clear unposted'; }, 4000);
    });
    $('ebs-check').addEventListener('click', function () { check(false); });
    $('ebs-post').addEventListener('click', function () { check(true); });
    $('ebs-mback').addEventListener('click', function () { $('ebs-modal').classList.remove('show'); });
    $('ebs-mgo').addEventListener('click', post);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();

/* EBS_BUILD:1796203764667 */
