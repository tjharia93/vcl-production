/* Scanned Sheets — /production-v3/scanned Web Page script.
   Lists what the photo reader read from VCL Capture photos (VCL Capture Reading, status Pending) beside the photo.
   Approve: exercise-book lines post through production_logs (same checks as Production Logs), then are marked on capture_reader;
   ruling / floor / other lines are written by capture_reader approve. ?test=1 = practice mode (writes, then rolls back).
   Source: C:\Second_Brain\scratch\capture-reader\ ; deploy with deploy.mjs --page. */
(function () {
  var BUILD = '1797584117547';
  var TEST = /[?&]test=1/.test(location.search);
  var S = { zoom: {}, jobCards: [], caps: [], machines: [], departments: [], uoms: [], view: 'pending', stage: '', busy: false, photoIdx: {}, turn: {}, msgs: {}, saving: {}, dup: {}, since: '', auto: {} };
  var $ = function (id) { return document.getElementById(id); };
  // phone layout (18/12/2026, Tanuj): same width as the phone CSS in scanned-sheets.html
  var PHONE = window.matchMedia ? window.matchMedia('(max-width: 700px)') : { matches: false };
  var KIND = { eb_folding: 'Folding', eb_inserts: 'Inserts', eb_printing: 'Cover printing', eb_transfers: 'Cover move', eb_packing: 'Packing', ruling: 'Ruling run', floor: 'Floor job', other: 'Other note' };
  var EB_TAB = { eb_folding: 'folding', eb_inserts: 'inserts', eb_printing: 'printing', eb_transfers: 'transfers', eb_packing: 'packing' };
  // 08/12/2026 (Tanuj): stage tabs in flow order. Approving printing before folding, folding before inserts and inserts before packing
  // posts the stock each stage takes before the stage that uses it, so fewer lines need a flagged top-up.
  var STAGES = [['', 'All stages'], ['printing', 'Printing'], ['folding', 'Folding'], ['inserts', 'Inserts'], ['packing', 'Exercise book packing'], ['gs', 'GS packing'], ['other', 'Other']];
  var STAGE_OF = { eb_printing: 'printing', eb_transfers: 'printing', eb_folding: 'folding', eb_inserts: 'inserts', eb_packing: 'packing' };
  // every line on a General Stationery sheet is GS packing (no ERPNext posting for GS yet: those lines are recorded as read)
  function isGs(cap) { return !!cap && /^general stationery\b/i.test(String(cap.station || '')); }
  function stageOf(r) { return isGs((S.capMap || {})[r.capture]) ? 'gs' : (STAGE_OF[r.target] || 'other'); }
  // The areas of the VCL Capture app (/capture), for moving or retagging a sheet. Keep in step with that page.
  var AREAS = {
    'Carton': ['CORRUGATION', 'Printing', 'Slotting', 'Die Cutting', 'Creasing', 'Pasting', 'Gluing', 'Stitching', 'Bundling'],
    'Computer Paper': ['M1', 'M2', 'M3', 'M4', 'Roland', 'Collator'],
    'ETR': ['Slitter'], 'Label': ['Propheteer'], 'Offset': ['Kord', 'Miller', 'Solna'],
    'Mono Boxes': ['Board Prep & Printing', 'Coating', 'Die-cutting & Stripping', 'Window Patching', 'Folding & Gluing', 'Bundling & Packing'],
    'Ruling': ['R-01', 'R-02', 'R-03', 'R-04'],
    'Folding / Inserts / Packing': ['Folding', 'Inserts', 'Exercise Book Packing'],
    'Stock for Covers': [], 'General Stationery': ['GS Packing'], 'Stores - Inks': [], 'Finished Goods': [], 'Purchase Trading Items': [], 'Other': []
  };
  function stageRank(st) { for (var i = 1; i < STAGES.length; i++) if (STAGES[i][0] === st) return i; return STAGES.length; }
  function capRank(cap) { var m = STAGES.length; cap.readings.forEach(function (r) { m = Math.min(m, stageRank(stageOf(r))); }); return m; }
  // oldest production date first, then printing, folding, inserts, packing, other; then the shift and the order the sheets came in
  function flowSort(caps) {
    return caps.map(function (c, i) { return [c, i]; }).sort(function (a, b) {
      var da = String(a[0].date || ''), db = String(b[0].date || '');
      if (da !== db) return da < db ? -1 : 1;
      var ra = capRank(a[0]), rb = capRank(b[0]);
      if (ra !== rb) return ra - rb;
      var sa = a[0].shift === 'Night Shift' ? 1 : 0, sb = b[0].shift === 'Night Shift' ? 1 : 0;
      if (sa !== sb) return sa - sb;
      return a[1] - b[1];
    }).map(function (x) { return x[0]; });
  }
  var STATUS = ['Planned', 'Not Started', 'Running', 'Paused', 'Completed', 'Carried Forward'];
  var ICON = {
    pending: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
    doubt: '<svg viewBox="0 0 24 24"><path d="M12 3l9 16H3z"/><path d="M12 10v4M12 17h.01"/></svg>',
    done: '<svg viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>',
    unread: '<svg viewBox="0 0 24 24"><rect x="3" y="6" width="18" height="13" rx="2"/><circle cx="12" cy="12.5" r="3.2"/><path d="M8 6l1.5-2h5L16 6"/></svg>',
    all: '<svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h16"/></svg>'
  };

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function csrf() { return (window.frappe && frappe.csrf_token) || window.csrf_token || ''; }
  function dmy(d) { d = String(d || '').slice(0, 10); return d ? d.slice(8, 10) + '/' + d.slice(5, 7) + '/' + d.slice(0, 4) : ''; }
  function today() { var d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); }
  function addDays(ymd, n) { var d = new Date(ymd + 'T12:00:00'); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); }

  function api(method, action, extra) {
    var body = Object.assign({ action: action }, extra || {});
    Object.keys(body).forEach(function (k) { if (body[k] && typeof body[k] === 'object') body[k] = JSON.stringify(body[k]); });
    return fetch('/api/method/' + method, { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Frappe-CSRF-Token': csrf() }, body: JSON.stringify(body) })
      .then(function (r) {
        return r.text().then(function (t) {
          var j = {}; try { j = JSON.parse(t); } catch (e) { j = {}; }
          if (!r.ok) {
            var m = '';
            try { if (j._server_messages) m = JSON.parse(JSON.parse(j._server_messages)[0]).message; } catch (e) {}
            if (!m) m = j.exception || (r.status === 403 ? 'Not signed in, or no permission.' : 'HTTP ' + r.status);
            throw new Error(String(m).replace(/<[^>]+>/g, ''));
          }
          return j.message;
        });
      });
  }
  function banner(text, kind) { var b = $('scn-banner'); b.className = 'banner ' + (text ? (kind || 'i') : ''); b.textContent = text || ''; }

  /* ---------- field layouts ---------- */
  function fieldsFor(r) {
    var t = r.target, eb = ['size', 'pages', 'ruling', 'brand'];
    var f = [['@date', 'Date', 'date'], ['@shift', 'Shift', 'shift']];
    if (t === 'eb_folding' || t === 'eb_inserts') f = f.concat([['name', 'Name', 'wide']], eb.map(lab), [['qty', t === 'eb_folding' ? 'Folds' : 'Inserts', 'n']], t === 'eb_inserts' ? [['school', 'School book', 'yesno']] : []);
    else if (t === 'eb_printing') f = f.concat([['machine', 'Machine', 'covermc'], ['name', 'Operator']], eb.map(lab), [['qty', 'Sheets', 'n']]);
    else if (t === 'eb_transfers') f = f.concat([['from', 'From', 'from']], eb.map(lab), [['qty', 'Covers', 'n']]);
    else if (t === 'eb_packing') f = f.concat([['name', 'Packed by', 'wide']], eb.map(lab), [['qty', 'Cartons', 'n'], ['loose', 'Loose books', 'n'], ['school', 'School book', 'yesno']]);
    else if (t === 'ruling') f = f.concat([['machine', 'Machine', 'rulemc'], ['operator', 'Operator'], ['start_time', 'Start'], ['end_time', 'End'], ['material', 'Material'], ['reel', 'Reel no', 'reel'], ['output', 'Output'],
      ['ruling', 'Ruling'], ['gsm', 'GSM', 'n'], ['reel_width_mm', 'Reel width', 'n'], ['cut_size_mm', 'Cut size', 'n'], ['start_dia_mm', 'Start dia', 'n'], ['start_weight_kg', 'Start kg', 'n'],
      ['end_dia_mm', 'End dia', 'n'], ['end_weight_kg', 'End kg', 'n'], ['sheets_per_ream', 'Sheets/ream', 'n'], ['full_reams', 'Full reams', 'n'], ['balance_sheets', 'Balance sheets', 'n'],
      ['reel_finished', 'Reel finished', 'yesno'], ['other_job', 'Other job (only if NOT exercise books)', 'wide'], ['details', 'Details', 'full']]);
    else if (t === 'floor') f = f.concat([['machine', 'Machine', 'floormc'], ['department', 'Department', 'dept'], ['customer', 'Customer', 'wide'], ['job', 'Job', 'wide'], ['job_card', 'Job card', 'jc'],
      ['planned_qty', 'Ordered qty', 'n'], ['actual_qty', 'Done qty', 'n'], ['uom', 'Unit', 'uom'], ['status', 'Status', 'status'], ['start_time', 'Start'], ['end_time', 'End'], ['operator', 'Operator'],
      ['details', 'Details', 'full']],
      // a line that came off a ruling sheet keeps its paper details: they go into the production day's notes
      ['material', 'reel', 'gsm', 'reel_width_mm', 'full_reams', 'start_weight_kg'].some(function (k) { return String(r.data[k] || '') !== ''; }) ?
        [['material', 'Material'], ['reel', 'Reel no'], ['output', 'Output'], ['gsm', 'GSM', 'n'], ['reel_width_mm', 'Reel width', 'n'], ['cut_size_mm', 'Cut size', 'n'], ['start_dia_mm', 'Start dia', 'n'],
          ['start_weight_kg', 'Start kg', 'n'], ['end_dia_mm', 'End dia', 'n'], ['end_weight_kg', 'End kg', 'n'], ['sheets_per_ream', 'Sheets/ream', 'n'], ['full_reams', 'Full reams', 'n'], ['balance_sheets', 'Balance sheets', 'n']] : []);
    else f = f.concat([['text', 'Note', 'full']]);
    return f;
    function lab(k) { return [k, { size: 'Size', pages: 'Pages', ruling: 'Ruling', brand: 'NP / BP' }[k]]; }
  }
  function options(kind, r) {
    if (kind === 'shift') return ['Day Shift', 'Night Shift'];
    if (kind === 'covermc') return S.machines.filter(function (m) { return /covers/i.test(m.eb_stations || ''); }).map(function (m) { return m.name; });
    if (kind === 'rulemc') return ['R-01', 'R-02', 'R-03', 'R-04'];
    if (kind === 'floormc') return S.machines.map(function (m) { return m.name; });
    if (kind === 'dept') return S.departments;
    if (kind === 'uom') return S.uoms;
    if (kind === 'status') return STATUS;
    if (kind === 'from') return [['M', 'Mezzanine to floor'], ['F', 'Floor to Mezzanine']];
    if (kind === 'yesno') return [['', 'No'], ['1', 'Yes']];
    return null;
  }
  function jcLists() {
    var by = {};
    S.jobCards.forEach(function (c) { (by[c.department] = by[c.department] || []).push(c); });
    Array.prototype.slice.call(document.querySelectorAll('datalist[id^="scn-jc-"]')).forEach(function (d) { d.remove(); });
    Object.keys(by).forEach(function (d) {
      var el = document.createElement('datalist'); el.id = 'scn-jc-' + d.replace(/W/g, '');
      el.innerHTML = by[d].map(function (c) { return '<option value="' + esc(c.name) + '">' + esc(c.customer + ' · ' + c.job + (c.size ? ' · ' + c.size : '') + ' · ' + c.qty.toLocaleString() + ' · ' + c.job_status) + '</option>'; }).join('');
      document.body.appendChild(el);
    });
  }
  /* ---------- name lookup: people by kind of line, ERPNext customers ---------- */
  var LOOK = { ready: false, lists: {}, canon: {}, toks: {}, sug: {} };
  var LOOK_STOP = { and: 1, the: 1, co: 1, company: 1, k: 1, of: 1 };
  function nkey(x) { return String(x || '').toLowerCase().replace(/&/g, ' and ').replace(/[^a-z0-9/ ]+/g, ' ').replace(/\b(ltd|limited)\b/g, ' ').replace(/\s+/g, ' ').trim(); }
  function ntoks(x) { return nkey(x).split(/[ /]+/).filter(function (t) { return t.length > 1 && !LOOK_STOP[t]; }); }
  function lookKey(r, k) {
    if (k === 'name' && EB_TAB[r.target] && r.target !== 'eb_transfers') return r.target;
    if (k === 'operator' && (r.target === 'ruling' || r.target === 'floor')) return r.target;
    if (k === 'customer' && r.target === 'floor') return 'cust';
    return '';
  }
  function lookBuild(meta, lk) {
    var src = {};
    Object.keys(EB_TAB).forEach(function (t) { src[t] = ((meta && meta.names && meta.names[EB_TAB[t]]) || []).slice(); });
    Object.keys((lk && lk.people) || {}).forEach(function (t) { src[t] = (src[t] || []).concat(lk.people[t]); });
    src.cust = (lk && lk.customers) || [];
    var same = (lk && lk.same) || {};
    Object.keys(src).forEach(function (t) {
      var canon = {}, list = [];
      src[t].forEach(function (n) {
        n = String(n || '').trim(); var k = nkey(n);
        if (!k || /^not on sheet$/i.test(n)) return;
        if (k in canon) { if (t === 'cust' && canon[k] !== n) canon[k] = null; return; }   // two customers that differ only by Ltd / Limited: never guess
        canon[k] = n; list.push(n);
      });
      if (t !== 'cust') Object.keys(same).forEach(function (a) {   // one person written two ways: the short name becomes the full name
        var full = canon[nkey(same[a])]; if (!full) return;
        canon[nkey(a)] = full; list = list.filter(function (n) { return nkey(n) !== nkey(a); });
      });
      LOOK.lists[t] = list; LOOK.canon[t] = canon; LOOK.toks[t] = list.map(ntoks); LOOK.sug[t] = {};
      var el = document.getElementById('scn-lk-' + t);
      if (!el) { el = document.createElement('datalist'); el.id = 'scn-lk-' + t; document.body.appendChild(el); }
      el.innerHTML = list.map(function (n) { return '<option value="' + esc(n) + '"></option>'; }).join('');
    });
    LOOK.ready = true;
  }
  function lookCanon(t, v) { var c = LOOK.canon[t] || {}, k = nkey(v); return k && c[k] ? c[k] : ''; }
  function lookSuggest(t, v) {
    var memo = LOOK.sug[t] || (LOOK.sug[t] = {});
    if (v in memo) return memo[v];
    var vt = ntoks(v), best = 0, second = 0, pick = '';
    if (vt.length) (LOOK.toks[t] || []).forEach(function (ct, i) {
      if (!ct.length) return;
      var hit = 0;
      vt.forEach(function (a) { if (ct.some(function (b) { return a === b || (a.length >= 4 && b.length >= 4 && a.slice(0, 4) === b.slice(0, 4)); })) hit++; });
      var sc = hit / Math.max(vt.length, ct.length);
      if (sc > best) { second = best; best = sc; pick = LOOK.lists[t][i]; } else if (sc > second) second = sc;
    });
    return (memo[v] = best >= 0.6 && best > second ? pick : '');
  }
  function lookHint(r, k, t, v, dis) {
    if (!LOOK.ready || !v) return '';
    var c = lookCanon(t, v);
    if (c === v) return t === 'cust' ? '<span class="jc good">✓ ERPNext customer</span>' : '';
    var sug = c || lookSuggest(t, v);
    return '<span class="jc">' + (t === 'cust' ? 'Not an ERPNext customer name' : 'New name, not used before') +
      (sug ? ' · <button type="button" class="btn sm" data-a="usename" data-k="' + esc(k) + '" data-t="' + esc(sug) + '"' + dis + '>Use ' + esc(sug) + '</button>' : '') + '</span>';
  }
  /* waiting lines whose name is a known one written differently (capitals, spacing, Ltd / Limited) take the known spelling */
  function lookFix() {
    if (!LOOK.ready) return Promise.resolve(0);
    var todo = [];
    S.caps.forEach(function (cap) { cap.readings.forEach(function (r) {
      if (r.status !== 'Pending' || !r.data || r.data._hold || S.saving[r.name]) return;
      var changed = false;
      ['name', 'operator', 'customer'].forEach(function (k) {
        var t = lookKey(r, k), v = String(r.data[k] || '').trim(), c = t && v ? lookCanon(t, v) : '';
        if (c && c !== v) { r.data[k] = c; changed = true; }
      });
      if (changed) todo.push(r);
    }); });
    var ch = Promise.resolve();
    todo.slice(0, 300).forEach(function (r) { ch = ch.then(function () { return save(r).catch(function () {}); }); });
    return ch.then(function () { return todo.length; });
  }
  function lookLoad() {
    return Promise.all([api('production_logs', 'meta').catch(function () { return null; }), api('capture_reader', 'lookups').catch(function () { return null; })]).then(function (x) {
      lookBuild(x[0], x[1]);
      return lookFix();
    }).then(function () { if (!S.busy && !document.querySelector('#scn-list :focus')) draw(); }).catch(function () {});
  }

  function val(r, key) { return key === '@date' ? String(r.production_date || '').slice(0, 10) : key === '@shift' ? (r.shift || '') : (r.data[key] == null ? '' : String(r.data[key])); }

  /* ---------- render ---------- */
  function counts() {
    var c = { pending: 0, doubt: 0, done: 0, unread: 0, all: S.caps.length };
    S.caps.forEach(function (cap) {
      if (unread(cap)) c.unread++;
      cap.readings.forEach(function (r) {
        if (r.status === 'Pending') { c.pending++; if (r.confidence === 'Low' || r.doubts) c.doubt++; }
        else if (r.status === 'Approved') c.done++;
      });
    });
    return c;
  }
  function drawTabs() {
    var c = counts();
    var tabs = [['pending', 'To check', c.pending, 'lines waiting', c.pending > 0], ['doubt', 'Reader unsure', c.doubt, 'check these first', c.doubt > 0],
      ['done', 'Approved', c.done, 'lines in range', false], ['unread', 'Not read yet', c.unread, 'sheets waiting or failed', c.unread > 0], ['all', 'All sheets', c.all, 'in range', false]];
    $('scn-tabs').innerHTML = tabs.map(function (t) {
      return '<button type="button" class="tab' + (t[4] ? ' a' : '') + (S.view === t[0] ? ' on' : '') + '" aria-pressed="' + (S.view === t[0] ? 'true' : 'false') + '" data-v="' + t[0] + '"><span class="l">' + ICON[t[0]] + esc(t[1]) + '</span><span class="v">' + t[2] + '</span><span class="s">' + esc(t[3]) + '</span></button>';
    }).join('');
    Array.prototype.forEach.call($('scn-tabs').children, function (b) { b.onclick = function () { S.view = b.getAttribute('data-v'); draw(); }; });
    var sc = {};
    STAGES.forEach(function (t) { sc[t[0]] = 0; });
    S.caps.forEach(function (cap) { if (!areaOk(cap)) return; cap.readings.forEach(function (r) { if (!viewLine(r)) return; sc['']++; sc[stageOf(r)]++; }); });
    $('scn-stages').innerHTML = STAGES.map(function (t) {
      var on = S.stage === t[0];
      return '<button type="button" class="stg' + (on ? ' on' : '') + '" aria-pressed="' + (on ? 'true' : 'false') + '" data-s="' + t[0] + '">' + esc(t[1]) + ' <span class="n">' + sc[t[0]] + '</span></button>';
    }).join('');
    Array.prototype.forEach.call($('scn-stages').children, function (b) { b.onclick = function () { S.stage = b.getAttribute('data-s'); S.pageIdx = 0; S.pageKey = ''; draw(); }; });
    // 11/12/2026 (Tanuj): clear every already-posted / repeat line in the dates, area and stage shown, in one go
    var rep = [];
    if (S.view !== 'done') S.caps.forEach(function (cap) { if (areaOk(cap)) rep = rep.concat(repeatLines(cap, true)); });
    if (rep.length) {
      var sure = S.repConfirm === '*', wrap = document.createElement('span');
      wrap.style.cssText = 'display:inline-flex;gap:8px;margin-left:auto';
      wrap.innerHTML = '<button type="button" class="btn sm' + (sure ? ' pri' : '') + '"' + (S.busy ? ' disabled' : '') + ' title="Lines already posted, likely repeats of an earlier line, and ruling runs that match a saved run. Set aside, not deleted: reopen any under All sheets.">' +
        (sure ? 'Click again to set aside ' + rep.length : 'Set aside all ' + rep.length + ' already posted') + '</button>' + (sure ? '<button type="button" class="btn sm">Cancel</button>' : '');
      wrap.children[0].onclick = function () { if (S.repConfirm === '*') { S.repConfirm = ''; clearRepeats(rep); } else { S.repConfirm = '*'; draw(); } };
      if (wrap.children[1]) wrap.children[1].onclick = function () { S.repConfirm = ''; draw(); };
      $('scn-stages').appendChild(wrap);
    }
  }
  // Lines that do not need approving because the work is already in ERPNext: an exact posted match (S.dup), a likely repeat of an
  // earlier line, or a ruling run that matches a saved run (not marked "It is a different run"). Held lines are left alone.
  function repeatLines(cap, stageOnly) {
    return cap.readings.filter(function (r) {
      if (r.status !== 'Pending' || !r.data || r.data._hold) return false;
      if (stageOnly && S.stage && stageOf(r) !== S.stage) return false;
      return !!S.dup[r.name] || /^Likely repeat/.test(r.result || '') || !!(r.run_match && !r.run_match.kept);
    });
  }
  function repeatReason(r) {
    if (S.dup[r.name]) return 'Already posted as ' + S.dup[r.name];
    if (r.run_match && !r.run_match.kept) return 'Already saved as ruling run ' + r.run_match.run + ' (' + (r.run_match.why || 'same run') + ')';
    return 'Already captured: ' + String(r.result || '').replace(/^Likely repeat of /, '').split(':')[0] + ' (set aside as a repeat)';
  }
  function clearRepeats(rows) {
    if (!rows.length || S.busy) return;
    setBusy(true);
    banner('Setting aside ' + rows.length + ' line' + (rows.length === 1 ? '' : 's') + ' already posted…', 'i');
    var ch = Promise.resolve(), ok = 0, bad = 0;
    rows.forEach(function (r) {
      ch = ch.then(function () { return api('capture_reader', 'set_aside', { names: [r.name], reason: repeatReason(r) }).then(function () { ok++; }, function () { bad++; }); });
    });
    ch.then(function () {
      S.busy = false;
      return load(true).then(function () { banner(ok + ' line' + (ok === 1 ? '' : 's') + ' set aside as already posted.' + (bad ? ' ' + bad + ' could not be set aside.' : '') + ' Reopen any under All sheets.', bad ? 'e' : 'ok'); });
    });
  }
  function showLine(r) { return (!S.stage || stageOf(r) === S.stage) && viewLine(r); }
  function viewLine(r) {
    // an "Already posted" / "Already captured" duplicate is settled (07/12/2026): it shows under All sheets with Keep, not in the To check list
    if (S.view === 'pending') return r.status === 'Pending' || (r.status === 'Duplicate' && !/^Already (posted|captured)/.test(r.result || ''));
    if (S.view === 'doubt') return r.status === 'Pending' && (r.confidence === 'Low' || !!r.doubts);
    if (S.view === 'done') return r.status === 'Approved';
    return true;
  }
  function areaOk(cap) { var area = $('scn-area').value; return !area || String(cap.station || '').split(' · ')[0] === area; }
  function showCap(cap) {
    if (!areaOk(cap)) return false;
    if (S.view === 'unread') return unread(cap);
    if (S.view === 'all') return !S.stage || cap.readings.some(function (r) { return stageOf(r) === S.stage; });
    return cap.readings.some(showLine);
  }
  function old(cap) { return !cap.read_status && String(cap.creation || '').slice(0, 10) < S.since; }
  function unread(cap) { return !old(cap) && (!cap.read_status || cap.read_status === 'Reading' || cap.read_status === 'Failed'); }
  function readPill(cap) {
    var s = cap.read_status;
    if (old(cap)) return '<span class="pill mute">Sent before the reader started</span>';
    if (!s) return '<span class="pill mute">Waiting for the reader</span>';
    if (s === 'Reading') return '<span class="pill info">Being read now</span>';
    if (s === 'Failed') return '<span class="pill bad">Reading failed</span>';
    if (s === 'Nothing found') return '<span class="pill mute">Nothing found</span>';
    return '<span class="pill ok">Read ' + esc(dmy(cap.read_on)) + '</span>';
  }
  function statusPill(r) {
    if (r.status === 'Pending' && r.data && r.data._hold) return '<span class="pill bad">On hold</span>';
    if (r.status === 'Approved') return '<span class="pill ok">Approved</span>';
    if (r.status === 'Rejected') return '<span class="pill mute">Rejected</span>';
    if (r.status === 'Duplicate') return '<span class="pill mute">Duplicate</span>';
    return '<span class="pill warn">Pending</span>';
  }
  function confPill(r) { return r.confidence === 'High' ? '<span class="pill ok">Reader sure</span>' : r.confidence === 'Low' ? '<span class="pill bad">Reader unsure</span>' : '<span class="pill info">Reader fairly sure</span>'; }

  // Presentation groups only: field keys and posting payloads stay unchanged.
  function fieldGroup(r, key) {
    if (['@date', '@shift', 'machine', 'operator', 'start_time', 'end_time', 'department'].indexOf(key) >= 0) return 'Run details';
    if (r.target === 'ruling' || r.target === 'floor') {
      if (['material', 'reel', 'gsm', 'reel_width_mm', 'cut_size_mm'].indexOf(key) >= 0) return 'Paper & sizes';
      if (['start_dia_mm', 'start_weight_kg', 'end_dia_mm', 'end_weight_kg', 'reel_finished'].indexOf(key) >= 0) return 'Reel measurements';
      if (['output', 'ruling', 'sheets_per_ream', 'full_reams', 'balance_sheets', 'planned_qty', 'actual_qty', 'uom', 'status'].indexOf(key) >= 0) return 'Output';
      return 'Job & notes';
    }
    return 'Production details';
  }
  function groupedFields(r) {
    var groups = [], buckets = {};
    fieldsFor(r).forEach(function (f) { var g = fieldGroup(r, f[0]); if (!buckets[g]) { groups.push(g); buckets[g] = []; } buckets[g].push(f); });
    var out = [];
    groups.forEach(function (g) { buckets[g].forEach(function (f) { out.push({ field: f, group: g }); }); });
    return out;
  }
  function lineHtml(r) {
    var held = r.status === 'Pending' && !!(r.data && r.data._hold), open = r.status === 'Pending' && !held, dis = open && !S.busy ? '' : ' disabled';
    var h = '<div tabindex="-1" role="region" aria-label="' + esc(KIND[r.target] + ' ' + r.name) + '" class="line' + (S.activeLine === r.name ? ' cur' : '') + (open || held ? '' : ' done') + '" data-n="' + esc(r.name) + '" data-p="' + (r.photo_no || 1) + '">';
    h += '<div class="lhead">' + statusPill(r) + '<select aria-label="Line kind" data-k="@target"' + dis + '>' + Object.keys(KIND).map(function (k) { return '<option value="' + k + '"' + (k === r.target ? ' selected' : '') + '>' + KIND[k] + '</option>'; }).join('') + '</select>' +
      (open ? confPill(r) : '') + '<span class="written" title="As written on the sheet">' + esc(r.data.text || r.summary || '') + '</span></div>';
    if (r.photo && r.data._y) h += '<div class="strip" data-a="strip" data-strip="' + esc(r.name) + '" title="This line on the photo. Click to see more of the sheet around it."></div>';
    if (r.doubts && r.status !== 'Approved') h += '<div class="doubt"><b>Check against the photo:</b> ' + esc(r.doubts) + '</div>';
    // 08/12/2026: how the reader read the line (heading used, names matched, units). Information only: it never holds a line back.
    if (r.data && r.data._notes) h += '<div class="muted" style="font-size:12px;color:#6B7280;margin-top:2px">Read: ' + esc(r.data._notes) + '</div>';
    var grouped = groupedFields(r);
    h += '<div class="field-groups">' + grouped.map(function (entry, index) {
      var f = entry.field, first = index === 0 || grouped[index - 1].group !== entry.group;
      var last = index === grouped.length - 1 || grouped[index + 1].group !== entry.group;
      var v = val(r, f[0]), kind = f[2] || '', opts = options(kind, r), cls = 'fld' + (kind === 'wide' ? ' wide' : kind === 'full' ? ' full' : '');
      var inp;
      if (opts) {
        var has = false, o = opts.map(function (x) { var ov = Array.isArray(x) ? x[0] : x, ol = Array.isArray(x) ? x[1] : x; if (ov === v) has = true; return '<option value="' + esc(ov) + '"' + (ov === v ? ' selected' : '') + '>' + esc(ol) + '</option>'; }).join('');
        inp = '<select data-k="' + f[0] + '"' + dis + '>' + (has ? '' : '<option value="' + esc(v) + '" selected>' + esc(v || 'Choose…') + '</option>') + o + '</select>';
      } else if (kind === 'reel') {
        var ri = r.reel_info, same = ri && String(r.data.reel || '') === String(ri.asked == null ? r.data.reel || '' : ri.asked);
        inp = '<input data-k="' + f[0] + '" type="text" value="' + esc(v) + '"' + dis + ' placeholder="e.g. 936">' +
          (!v && ri && ri.carried_from ? '<span class="jc good">' + esc('✓ Carried over (BAL) from ' + ri.carried_from + ': ' + ri.reel + ' · ' + (ri.description || ri.item) + ' · ' + (Math.round(ri.left * 10) / 10).toLocaleString() + ' kg in stock') + '</span>' :
            !v && ri && ri.bal ? '<span class="jc bad">Carried over (BAL): approve the run before it on this machine first, or type the reel</span>' :
            !v ? '<span class="jc">No reel: paper is not taken out</span>' : !ri || !same ? '<span class="jc">Checking this reel…</span>' : ri.missing ? '<span class="jc bad">✗ Reel not found in ERPNext: check the number</span>' :
            ri.no_weight ? '<span class="jc bad">' + esc('Reel found, but ERPNext has no weight for it and it is not received into stock yet (' + (ri.status || 'no status') + '): ' + ri.reel + ' · ' + (ri.description || ri.item) + '. ' + (parseFloat(r.data.start_weight_kg) >= 20 ? 'Approving saves the start weight ' + r.data.start_weight_kg + ' kg as the weight of the reel. ' : 'Fill in Start kg and approving will save it as the weight of the reel. ') + 'No paper is taken out until the reel is received.') + '</span>' :
            '<span class="jc ' + (ri.left > 0 || ri.stores_issued > 0 ? 'good' : 'bad') + '">' + esc((ri.left > 0 || ri.stores_issued > 0 ? '✓ Reel found: ' : '✗ Reel found but it has no paper in stock: ') + ri.reel + ' · ' + (ri.description || ri.item) + ' · ' + (Math.round(ri.left * 10) / 10).toLocaleString() + ' kg in stock' +
              (ri.warehouse ? ' · ' + ri.warehouse.replace(' - VCL', '') : '') + (ri.stores_issued > 0 ? ' · stores issued ' + ri.stores_issued + ' kg: this run is a check' : '') + (ri.hold ? ' · ON HOLD' : '')) + '</span>');
      } else if (kind === 'jc') {
        var card = S.jobCards.filter(function (c) { return c.name === v; })[0];
        inp = '<input data-k="' + f[0] + '" type="text" list="scn-jc-' + esc(String(r.data.department || '').replace(/W/g, '')) + '" value="' + esc(v) + '"' + dis + ' placeholder="Type or pick">' +
          (card ? '<span class="jc">' + esc(card.customer + ' · ' + card.job + (card.size ? ' · ' + card.size : '') + ' · ' + card.qty.toLocaleString() + ' ordered · ' + card.job_status) + '</span>' : v && /^JC-/i.test(v) ? '<span class="jc bad">Not an open job card</span>' : '');
      } else {
        var lkk = lookKey(r, f[0]);
        inp = '<input data-k="' + f[0] + '" type="' + (kind === 'date' ? 'date' : 'text') + '"' + (kind === 'n' ? ' inputmode="decimal"' : '') + (lkk ? ' list="scn-lk-' + lkk + '" autocomplete="off"' : '') + ' value="' + esc(v) + '"' + dis + '>' +
          (lkk && open ? lookHint(r, f[0], lkk, v, dis) : '');
      }
      var id = 'scn-field-' + r.name + '-' + f[0].replace('@', '');
      inp = inp.replace(/^(<input|<select)/, '$1 id="' + esc(id) + '"');
      return (first ? '<fieldset class="field-group"><legend>' + esc(entry.group) + '</legend><div class="fields">' : '') +
        '<div class="' + cls + '"><label for="' + esc(id) + '">' + esc(f[1]) + '</label>' + inp + '</div>' + (last ? '</div></fieldset>' : '');
    }).join('') + '</div>';
    if (r.run_match && open) h += r.run_match.kept ? '<div class="res">You marked this as a different run from ' + esc(r.run_match.run) + ' (' + esc(r.run_match.why) + ').</div>' :
      '<div class="res e"><b>' + (r.run_match.exact ? 'Already saved as ' : 'Looks like ') + '<a href="/app/vcl-eb-ruling-run/' + esc(r.run_match.run) + '" target="_blank" rel="noopener">' + esc(r.run_match.run) + '</a></b> (' + esc(r.run_match.why) + '). Reject it unless it really is another run.' +
        (r.run_match.exact ? '' : ' <button class="btn sm" data-a="notdup"' + dis + '>It is a different run</button>') + '</div>';
    if (r.paper && open) h += paperHtml(r);
    
    var m = S.msgs[r.name];
    if (m) h += m.map(function (x) { return '<div class="res ' + x[0] + '">' + esc(x[1]) + '</div>'; }).join('');
    else if (r.result) h += '<div class="res">' + esc(r.result) + '</div>';
    if (held) h += holdHtml(r);
    else if (open && S.reviewing === r.name) h += reviewHtml(r);
    if (open && /^Likely repeat/.test(r.result || '')) h += '<div class="acts"><button class="btn sm" data-a="aside-repeat"' + dis + ' title="Same kind, date and figures as an earlier line">Set aside as repeat</button></div>';
    if (open) h += '<div class="acts"><button class="btn sm pri" data-a="approve"' + dis + '>Approve</button><button class="btn sm" data-a="review" title="Put this line on hold and write a message for the production group"' + dis + '>Review</button>' + (EB_TAB[r.target] ? '<button class="btn sm" data-a="check"' + dis + '>Check</button>' : '') +
      '<button class="btn sm" data-a="reject"' + dis + '>Reject</button><span class="saved" data-saved></span></div>';
    else if (r.status === 'Duplicate') h += '<div class="acts"><button class="btn sm" data-a="keep"' + (S.busy ? ' disabled' : '') + '>Keep, it is a real second line</button><button class="btn sm" data-a="reject"' + (S.busy ? ' disabled' : '') + '>Reject</button></div>';
    else if (r.status === 'Rejected') h += '<div class="acts"><button class="btn sm" data-a="reopen"' + (S.busy ? ' disabled' : '') + '>Reopen</button></div>';
    return h + '</div>';
  }
  function paperHtml(r) {
    var p = r.paper, ri = r.reel_info || {}, n = function (x) { return Number(x || 0).toLocaleString(); },
      k = function (x) { return (Math.round(x * 10) / 10).toLocaleString(undefined, { minimumFractionDigits: 1 }) + ' kg'; };
    var short = ri.reel ? 'reel ' + String(ri.reel).replace(/^.*-0*/, '') : 'the reel';
    var rows = [], warn = p.warn ? [p.warn] : [];
    var row = function (label, value, how, cls) { rows.push('<tr' + (cls ? ' class="' + cls + '"' : '') + '><td>' + esc(label) + '</td><td class="v">' + esc(value) + '</td><td class="h">' + esc(how || '') + '</td></tr>'); };
    if (p.sheets) row('Sheets made', n(p.sheets), n(p.reams) + ' reams × ' + n(p.spr) + (p.bal ? ' + ' + n(p.bal) + ' balance' : ''));
    else row('Sheets made', '0', 'no reams or balance written');
    if (p.sheet_kg) row('Weight of those sheets', k(p.sheet_kg), n(p.sheets) + ' × ' + p.width + ' mm × ' + p.cut_mm + ' mm × ' + p.gsm + ' gsm');
    else if (p.sheets) row('Weight of those sheets', '?', 'needs reel width, cut size and gsm');
    var hm = function (v) { var q = String(v || '').split(':'); return q.length > 1 && /^[0-9]+$/.test(q[0]) && /^[0-9]+$/.test(q[1]) ? parseInt(q[0], 10) * 60 + parseInt(q[1], 10) : null; };
    var t0 = hm(r.data.start_time), t1 = hm(r.data.end_time), mins = t0 == null || t1 == null || t0 === t1 ? 0 : (t1 < t0 ? t1 + 1440 : t1) - t0;
    if (mins && p.sheet_kg) row('Rate of this run', k(p.sheet_kg / (mins / 60)) + ' / hour', (Math.round(mins / 6) / 10) + ' hours from ' + r.data.start_time + ' to ' + r.data.end_time + ' · ' + (Math.round(p.sheets / (p.spr || 500) / (mins / 60) * 10) / 10) + ' reams / hour');
    else if (p.sheets) row('Rate of this run', '?', 'needs the start and end time' + (p.sheet_kg ? '' : ' and the sheet weight'));
    if (p.weighed) row('Weighed on the sheet', k(p.weighed), 'start ' + k(p.sw) + ' less end ' + k(p.ew));
    else if (p.sw) row('Weighed on the sheet', 'no end weight', 'start ' + k(p.sw) + (p.finished ? ', reel marked finished' : ', so the sheet weight is used'));
    if (ri.reel) row('In stock on ' + short, k(p.reel_left), ri.description || ri.item || '');
    var end = '';
    if (p.other) {
      row('Taken out of stock', 'nothing', 'other job (' + p.other + '), not exercise books: issue the paper on the reel card', 'tot');
    } else if (!ri.reel) {
      row('Taken out of stock', 'nothing', (p.take ? 'run used about ' + k(p.take) + ', but ' : '') + 'no reel number', 'tot');
    } else if (p.empty) {
      row('Taken out of stock', 'nothing', ri.no_weight || (ri.status && ri.status !== 'Stock received') ? short + ' is not received into stock in ERPNext yet (' + (ri.status || 'no status') + ')' : 'ERPNext holds no paper on ' + short + ' (already used up)', 'tot');
    } else if (p.check != null) {
      row('Taken out of stock', 'nothing', 'stores already issued ' + short + '; this run accounts for ' + k(p.check) + ' as a check', 'tot');
    } else if (!p.take) {
      row('Taken out of stock', 'nothing', 'no weights, and the sheets cannot be weighed', 'tot');
    } else {
      if (p.waste) row('Left on the reel', k(p.waste), 'under the ' + p.waste_limit + ' kg limit, so taken with this run as waste');
      row('Taken out when you approve', k(p.take), p.weighed ? 'the weighed figure' : p.finished ? 'everything left on the reel' : p.waste ? 'sheets + waste' : 'the sheet weight', 'tot');
      end = p.left_after > 0.05 ? k(p.left_after) + ' stays on ' + short + (p.left_after <= 2 * p.waste_limit ? '. That is close to the waste limit: if the reel is finished, tick Reel finished or approve the rest as waste afterwards.' : '.') : 'Reel used up.';
    }
    var w = p.west || {};
    if (p.other) { /* no exercise-book waste figure on another job */ }
    else if (w.basis) {
      var usedKg = p.sheet_kg + w.kg, pct = usedKg > 0 ? Math.round(w.kg / usedKg * 1000) / 10 : 0;
      rows.push('<tr class="wst"><td>Waste (estimate)</td><td class="v">' + esc(k(w.kg)) + '</td><td class="h">' + esc(k(usedKg) + ' used (' + w.basis + ') less ' + k(p.sheet_kg) + ' in the sheets = ' + pct + '%') + '</td></tr>');
      if (w.kg < -0.5) warn.push('The sheets weigh more than the paper used: check the count, the cut size or the weights.');
      else if (pct > 10) warn.push('Waste over 10%: check the weights and the count.');
    } else if (p.sheet_kg) rows.push('<tr class="wst"><td>Waste (estimate)</td><td class="v">?</td><td class="h">cannot tell: no end weight and the reel was not finished in this run</td></tr>');
    return '<div class="paper' + (warn.length ? ' bad' : '') + '"><div class="pt">Paper for this run</div><table>' + rows.join('') + '</table>' +
      (end ? '<div class="pe">' + esc(end) + '</div>' : '') + (warn.length ? '<div class="pw">' + esc(warn.join(' ')) + '</div>' : '') + '</div>';
  }
  function wasteHtml() {
    var W = S.waste;
    if (!W || !W.total || (!W.total.runs && !W.total.unknown)) return '';
    var k = function (x) { return (Math.round(x * 10) / 10).toLocaleString(undefined, { minimumFractionDigits: 1 }); };
    var line = function (g, cls) { var used = g.sheet_kg + g.waste_kg, pct = used > 0 ? Math.round(g.waste_kg / used * 1000) / 10 : 0;
      return '<tr' + (cls ? ' class="' + cls + '"' : '') + '><td>' + esc(g.name) + '</td><td class="v">' + g.runs + '</td><td class="v">' + k(g.sheet_kg) + '</td><td class="v">' + k(g.waste_kg) + '</td><td class="v' + (pct > 10 || pct < 0 ? ' red' : '') + '">' + pct + '%</td></tr>'; };
    var tbl = function (title, list) { return '<table><tr><th>' + title + '</th><th class="v">Runs</th><th class="v">Sheets kg</th><th class="v">Waste kg</th><th class="v">Waste %</th></tr>' + list.map(function (g) { return line(g); }).join('') +
      line({ name: 'All', runs: W.total.runs, sheet_kg: W.total.sheet_kg, waste_kg: W.total.waste_kg }, 'tot') + '</table>'; };
    return '<details class="cap wsum"' + (S.wasteOpen ? ' open' : '') + '><summary><span class="ttl">Ruling waste for these dates (estimate)</span><span class="meta">' +
      (W.total.runs ? k(W.total.waste_kg) + ' kg on ' + W.total.runs + ' approved runs' : 'no figure yet') + (W.total.unknown ? ' · ' + W.total.unknown + ' runs with no figure' : '') + '</span></summary>' +
      (W.total.runs ? '<div class="wtabs">' + tbl('Machine', W.machine) + tbl('Operator', W.operator) + '</div>' : '') +
      '<div class="meta wnote">Waste = paper used less the calculated weight of the sheets made (sheets × reel width × cut size × gsm). Not weighed, so read it as a guide. Runs with no reel, no end weight and a reel not finished have no figure.</div></details>';
  }
  function leftHtml() {
    var L = S.leftovers || [];
    if (!L.length || S.view === 'done') return '';
    return '<div class="cap"><div class="caphead"><span class="ttl">Paper left on reels: is it waste?</span><span class="meta">A ruling run left a little paper on these reels, more than the automatic waste limit. Approve it as waste only if the reel is finished.</span></div>' +
      L.map(function (x) {
        return '<div class="line"><div class="lhead"><span class="pill warn">' + esc(x.left) + ' kg left</span><span class="written">' + esc(x.reel + ' · ' + (x.description || '') + ' · last run on ' + (x.machine || '') + ' by ' + (x.person || '') + ' (' + (x.run_ref || '') + ', ' + (x.stock_entry || '') + ')') + '</span></div>' +
          '<div class="acts"><button class="btn sm pri" data-a="waste" data-reel="' + esc(x.reel) + '"' + (S.busy ? ' disabled' : '') + '>Approve ' + esc(x.left) + ' kg as waste</button><span class="saved">Leave it if the reel is still in use.</span></div></div>';
      }).join('') + '</div>';
  }
  // one photo on screen at a time (Tanuj 02/12/2026: the full list was too long). A "page" = one photo of one capture with its lines.
  function capPages(cap) {
    var lines = cap.readings.filter(showLine), n = cap.photos.length, groups = [], gi, out = [];
    for (gi = 0; gi < Math.max(n, 1); gi++) groups.push(0);
    lines.forEach(function (r) { var p = (parseInt(r.photo_no, 10) || 1) - 1; groups[p >= 0 && p < groups.length ? p : 0]++; });
    groups.forEach(function (g, i) { if (!g && (lines.length || i > 0) && S.view !== 'all') return; out.push({ cap: cap, i: i, key: cap.name + '|' + i, lines: g }); });
    return out;
  }
  function navHtml(pages, idx, foot) {
    if (pages.length < 2) return '';
    var opts = pages.map(function (p, k) {
      return '<option value="' + k + '"' + (k === idx ? ' selected' : '') + '>' + esc((k + 1) + '. ' + p.cap.station + ' · ' + dmy(p.cap.date) + ' · ' + p.cap.shift + (p.cap.photos.length > 1 ? ' · photo ' + (p.i + 1) : '') + ' · ' + p.lines + ' line' + (p.lines === 1 ? '' : 's')) + '</option>';
    }).join('');
    return '<div class="pnav' + (foot ? ' foot' : '') + '"><button class="btn" data-a="pg" data-d="-1"' + (idx <= 0 ? ' disabled' : '') + '>&#8249; Previous photo</button>' +
      '<span class="pn">Photo ' + (idx + 1) + ' of ' + pages.length + '</span><select data-pg="1" title="Jump to a photo">' + opts + '</select>' +
      '<button class="btn pri" data-a="pg" data-d="1"' + (idx >= pages.length - 1 ? ' disabled' : '') + '>Next photo &#8250;</button></div>';
  }
  // 07/12/2026: one tap for the clean lines of a photo; anything with a doubt, a low read, a duplicate or a failed check stays for line review
  function isClean(r) { return r.confidence !== 'Low' && !String(r.doubts || '').trim() && !S.dup[r.name] && !/^(Changed since approval|Likely repeat)/.test(r.result || '') && !(S.msgs[r.name] || []).some(function (m) { return m[0] === 'e'; }); }
  function cleanN(rows) { return rows.filter(isClean).length; }
  function splitStation(st) { var b = String(st || '').split(' · '); return [b[0] || '', b.slice(1).join(' · ')]; }
  function areaFields(pfx, f) {
    var subs = AREAS[f.area] || [], known = Object.keys(AREAS);
    if (f.area && known.indexOf(f.area) < 0) known = [f.area].concat(known);
    if (f.sub && subs.indexOf(f.sub) < 0) subs = [f.sub].concat(subs);
    return '<div class="sf"><label for="' + pfx + 'area">Area</label><select id="' + pfx + 'area" data-f="area">' + known.map(function (a) { return '<option' + (a === f.area ? ' selected' : '') + '>' + esc(a) + '</option>'; }).join('') + '</select></div>' +
      '<div class="sf"><label for="' + pfx + 'sub">Machine or step</label><select id="' + pfx + 'sub" data-f="sub"' + (subs.length ? '' : ' disabled') + '><option value="">Whole area</option>' + subs.map(function (a) { return '<option' + (a === f.sub ? ' selected' : '') + '>' + esc(a) + '</option>'; }).join('') + '</select></div>' +
      '<div class="sf"><label for="' + pfx + 'date">Sheet date</label><input type="date" id="' + pfx + 'date" data-f="date" value="' + esc(f.date) + '" max="' + today() + '"></div>' +
      '<div class="sf"><label for="' + pfx + 'shift">Shift</label><select id="' + pfx + 'shift" data-f="shift"><option' + (f.shift === 'Day Shift' ? ' selected' : '') + '>Day Shift</option><option' + (f.shift === 'Night Shift' ? ' selected' : '') + '>Night Shift</option></select></div>';
  }
  function formFor(cap) { var st = splitStation(cap.station); return { area: st[0], sub: st[1], date: String(cap.date || '').slice(0, 10), shift: cap.shift || 'Day Shift', to: '' }; }
  function canReread(cap) { return cap.read_status !== 'Reading' && !cap.readings.some(function (r) { return r.status !== 'Pending' && r.status !== 'Duplicate'; }); }
  function sheetPanel(cap) {
    var f = S.form, dis = S.busy ? ' disabled' : '';
    return '<div class="sheetbox" data-form="1"><div class="sbt">Sheet details: change the area, date or shift of the whole sheet. Lines to check that carry the old date and shift move with it.</div>' +
      '<div class="sfs">' + areaFields('scn-e-', f) + '</div><div class="sacts"><button class="btn sm pri" data-a="retag-save"' + dis + '>Save sheet details</button>' +
      (canReread(cap) && cap.photos.length ? '<button class="btn sm" data-a="reread"' + dis + ' title="Clears the lines still to check on this sheet and reads its photos again">Read again</button>' : '') +
      '<button class="btn sm" data-a="form-cancel"' + dis + '>Cancel</button></div></div>';
  }
  function movePanel(cap, i) {
    var f = S.form, dis = S.busy ? ' disabled' : '', n = cap.readings.filter(function (r) { var p = (parseInt(r.photo_no, 10) || 1) - 1; return p === i; }).length;
    var others = S.caps.filter(function (c) { return c.name !== cap.name; }).sort(function (a, b) { return String(b.date).localeCompare(String(a.date)); });
    return '<div class="sheetbox" data-form="1"><div class="sbt">Move photo ' + (i + 1) + (n ? ' and its ' + n + ' line' + (n === 1 ? '' : 's') : '') + ' to another sheet or a new one.' + (n ? '' : ' On a new sheet it is read again.') + '</div>' +
      '<div class="sfs"><div class="sf wide"><label for="scn-m-to">Move to</label><select id="scn-m-to" data-f="to"><option value="">A new sheet</option>' +
      others.map(function (c) { return '<option value="' + esc(c.name) + '"' + (f.to === c.name ? ' selected' : '') + '>' + esc(c.station + ' · ' + dmy(c.date) + ' · ' + c.shift + ' · ' + c.name) + '</option>'; }).join('') + '</select></div>' +
      (f.to ? '' : areaFields('scn-m-', f)) + '</div><div class="sacts"><button class="btn sm pri" data-a="move-go" data-pi="' + i + '"' + dis + '>Move photo</button><button class="btn sm" data-a="form-cancel"' + dis + '>Cancel</button></div></div>';
  }
  function formStation() { return S.form.area + (S.form.sub ? ' · ' + S.form.sub : ''); }
  // 11/12/2026 (Tanuj): one button for the whole sheet, every photo and every stage. Lines already posted are set aside, not
  // approved; near repeats ("Likely repeat", a ruling run that only looks like a saved one) and held lines stay for a person.
  function wholePlan(cap) {
    var pend = cap.readings.filter(function (r) { return r.status === 'Pending' && r.data && !r.data._hold; });
    var posted = pend.filter(function (r) { return S.dup[r.name]; });
    var check = pend.filter(function (r) { return !S.dup[r.name] && (/^(Changed since approval|Likely repeat)/.test(r.result || '') || (r.run_match && !r.run_match.kept)); });
    var go = pend.filter(function (r) { return posted.indexOf(r) < 0 && check.indexOf(r) < 0; }).map(function (r, i) { return [r, i]; }).sort(function (a, b) {
      var sa = stageRank(stageOf(a[0])), sb = stageRank(stageOf(b[0]));
      if (sa !== sb) return sa - sb; // printing, folding, inserts, packing: each stage's stock is posted before the stage that uses it
      return ((parseInt(a[0].photo_no, 10) || 1) - (parseInt(b[0].photo_no, 10) || 1)) || a[1] - b[1];
    }).map(function (x) { return x[0]; });
    var held = cap.readings.filter(function (r) { return r.status === 'Pending' && r.data && r.data._hold; }).length;
    return { go: go, posted: posted, check: check, held: held };
  }
  function sheetRepBtn(cap) {
    var n = repeatLines(cap, false).length;
    if (!n) return '';
    var sure = S.repConfirm === cap.name;
    return '<button class="btn sm" data-a="clear-repeats"' + (S.busy ? ' disabled' : '') + ' title="Every photo of this sheet: lines already posted, likely repeats and ruling runs matching a saved run. Reopen any under All sheets.">' +
      (sure ? 'Click again to set aside ' + n : 'Set aside ' + n + ' already posted') + '</button>' + (sure ? '<button class="btn sm" data-a="rep-cancel">Cancel</button>' : '');
  }
  function wholeBtn(cap) {
    var p = wholePlan(cap);
    if (!p.go.length && !p.posted.length) return '';
    var sure = S.wholeConfirm === cap.name, bits = [];
    if (p.posted.length) bits.push(p.posted.length + ' already posted will be set aside');
    if (p.check.length) bits.push(p.check.length + ' possible repeat' + (p.check.length === 1 ? '' : 's') + ' left for you');
    if (p.held) bits.push(p.held + ' on hold left as is');
    var label = sure ? 'Click again to approve ' + p.go.length + ' line' + (p.go.length === 1 ? '' : 's') + (p.posted.length ? ' and set aside ' + p.posted.length : '')
      : 'Approve whole sheet (' + p.go.length + ')';
    return '<button class="btn sm pri" data-a="approve-whole"' + (S.busy ? ' disabled' : '') + ' title="' + esc('Every photo of this sheet, all stages. ' + (bits.join('; ') || 'Nothing is left out.')) + '">' + esc(label) + '</button>' +
      (sure ? '<button class="btn sm" data-a="whole-cancel">Cancel</button>' : '');
  }
  // 18/12/2026 (Tanuj): reject every line still to check on the sheet (all photos, all stages), e.g. a sheet already posted
  function rejectWholeBtn(cap) {
    var n = cap.readings.filter(function (r) { return r.status === 'Pending'; }).length;
    if (!n) return '';
    var sure = S.rejConfirm === cap.name;
    return '<button class="btn sm" data-a="reject-whole"' + (S.busy ? ' disabled' : '') + ' title="Every photo of this sheet: rejects all ' + n + ' lines still to check, for a sheet that was already posted. Reopen any under All sheets.">' +
      (sure ? 'Tap again to reject ' + n + ' line' + (n === 1 ? '' : 's') : 'Reject whole sheet (' + n + ')') + '</button>' + (sure ? '<button class="btn sm" data-a="rej-cancel">Cancel</button>' : '');
  }
  function rejectWhole(cap) {
    S.rejConfirm = '';
    var names = cap.readings.filter(function (r) { return r.status === 'Pending'; }).map(function (r) { return r.name; });
    if (!names.length || S.busy) return;
    setBusy(true);
    api('capture_reader', 'reject', { names: names, reason: 'Whole sheet already posted' })
      .then(function () { S.busy = false; return load(true).then(function () { banner(names.length + ' line' + (names.length === 1 ? '' : 's') + ' on ' + cap.name + ' rejected as already posted. Reopen any under All sheets.', 'ok'); }); })
      .catch(function (err) { S.busy = false; load(true).then(function () { banner(err.message, 'e'); }); });
  }
  function approveWhole(cap) {
    var p = wholePlan(cap);
    S.wholeConfirm = '';
    if (S.busy) return;
    var ch = Promise.resolve(), asideN = 0;
    if (p.posted.length && TEST) banner('Practice: ' + p.posted.length + ' already posted line(s) would be set aside.', 'i');
    if (p.posted.length && !TEST) {
      setBusy(true);
      banner('Setting aside ' + p.posted.length + ' line' + (p.posted.length === 1 ? '' : 's') + ' already posted…', 'i');
      p.posted.forEach(function (x) { ch = ch.then(function () { return api('capture_reader', 'set_aside', { names: [x.name], reason: 'Already posted as ' + S.dup[x.name] + ' (whole sheet approve)' }).then(function () { asideN++; }); }); });
      ch = ch.then(function () { S.busy = false; }, function (err) { S.busy = false; throw err; });
    }
    ch.then(function () {
      if (p.go.length) return approve(p.go);
      return load(true).then(function () { banner(asideN + ' already posted line' + (asideN === 1 ? '' : 's') + ' set aside. Nothing else to approve on this sheet.', 'ok'); });
    }).catch(function (err) { S.busy = false; load(true).then(function () { banner('Stopped: ' + err.message, 'e'); }); });
  }
  // 18/12/2026 (Tanuj): the three approve buttons (clean lines, all on this photo, whole sheet) sit at the top AND the bottom of each sheet
  function approveBtns(cap, pend) {
    return (cleanN(pend) && cleanN(pend) < pend.length ? '<button class="btn sm pri" data-a="approve-all" data-names="' + esc(pend.filter(isClean).map(function (r) { return r.name; }).join(',')) + '"' + (S.busy ? ' disabled' : '') + ' title="Lines the reader is sure of, with no doubts, no duplicate and no failed check. The rest stay for line-by-line review.">Approve ' + cleanN(pend) + ' clean lines</button>' : '') + (pend.length > 1 ? '<button class="btn sm' + (cleanN(pend) < pend.length ? '' : ' pri') + '" data-a="approve-all" data-names="' + esc(pend.map(function (r) { return r.name; }).join(',')) + '"' + (S.busy ? ' disabled' : '') + '>Approve all ' + pend.length + ' on this photo</button>' : '') + wholeBtn(cap) + rejectWholeBtn(cap);
  }
  function capHtml(cap, only) {
    var onPhoto = function (r) { if (only == null) return true; var p = (parseInt(r.photo_no, 10) || 1) - 1; if (p < 0 || p >= Math.max(cap.photos.length, 1)) p = 0; return p === only; };
    var lines = cap.readings.filter(showLine), pend = cap.readings.filter(function (r) { return r.status === 'Pending' && !r.data._hold && onPhoto(r) && (!S.stage || stageOf(r) === S.stage); }), dups = pend.filter(function (r) { return S.dup[r.name]; });
    var h = '<div class="cap" data-c="' + esc(cap.name) + '"><div class="caphead"><span class="ttl">' + esc(cap.station) + '</span>' +
      '<span class="meta">' + esc(dmy(cap.date)) + ' · ' + esc(cap.shift) + ' · sent by ' + esc(cap.sent_by) + ' · <a class="mono" href="/app/daily-production-capture/' + esc(cap.name) + '" target="_blank" rel="noopener">' + esc(cap.name) + '</a></span>' +
      readPill(cap) + '<span class="sp"></span>' + '<button class="btn sm" data-a="edit-sheet"' + (S.busy ? ' disabled' : '') + ' aria-expanded="' + (S.editCap === cap.name ? 'true' : 'false') + '">Sheet details</button>' + sheetRepBtn(cap) + approveBtns(cap, pend) + '</div>';
    if (S.editCap === cap.name) h += sheetPanel(cap);
    if (cap.read_note) h += '<div class="res" style="padding:8px 16px 0;margin:0">' + esc(cap.read_note) + '</div>';
    // one block per photo: the photo, then the lines read from it, so the right page is always above its lines
    var n = cap.photos.length, groups = [], gi;
    for (gi = 0; gi < Math.max(n, 1); gi++) groups.push([]);
    lines.forEach(function (r) { var p = (parseInt(r.photo_no, 10) || 1) - 1; groups[p >= 0 && p < groups.length ? p : 0].push(r); });
    var shown = 0;
    groups.forEach(function (g, i) {
      if (!g.length && (lines.length || i > 0) && S.view !== 'all') return;
      if (only != null && i !== only) return;
      shown++;
      var cut = g.length > 0 && g.every(function (r) { return r.photo && r.data && r.data._y; });
      h += '<div class="capbody"><div class="photo' + (cut && !S.whole ? ' min' : '') + '">';
      if (n) {
        h += '<div class="pbar"><span class="n">Photo ' + (i + 1) + ' of ' + n + (g.length ? ' · ' + g.length + ' line' + (g.length === 1 ? '' : 's') + ' below' : '') + '</span>' +
          (cut ? '<button class="btn sm" data-a="whole" title="Each line below shows its own piece of the photo">' + (S.whole ? 'Hide whole sheet' : 'Show whole sheet') + '</button>' : '') +
          '<button class="btn sm" data-a="move-photo" data-pi="' + i + '"' + (S.busy ? ' disabled' : '') + ' title="Move this photo to another sheet or a new one">Move</button><button class="btn sm" data-a="turn" data-pi="' + i + '" title="Turn the photo">&#8635; Turn</button><a class="btn sm" style="display:inline-flex;align-items:center;text-decoration:none" href="' + esc(cap.photos[i]) + '" target="_blank" rel="noopener">Open</a></div>' +
          (S.movePhoto === cap.name + '|' + i ? movePanel(cap, i) : '') + '<div class="pv" data-a="zoom"><img alt="Photo of the sheet" data-src="' + esc(cap.photos[i]) + '" src="' + esc(cap.photos[i]) + '"></div><div class="pgrip" title="Drag to make the photo bigger or smaller. Double-click to reset."></div>';
      } else h += '<div class="empty">No photo.</div>';
      h += '</div><div class="lines">' + (g.length ? g.map(lineHtml).join('') : lines.length ? '<div class="empty">No lines from this photo in this view.</div>' : '<div class="empty">' + (cap.readings.length ? 'No lines in this view.' : cap.read_status === 'Failed' ? 'The reader could not read this sheet. It will not retry by itself.' : cap.read_status ? 'The reader found no lines for these dates on this sheet.' : old(cap) ? 'This sheet was sent before the reader started (' + dmy(S.since) + ') and was entered by hand.' : 'Not read yet. The reader checks for new sheets every few minutes.') + '</div>') + '</div></div>';
    });
    var foot = shown ? approveBtns(cap, pend) : '';
    if (foot) h += '<div class="capfoot">' + foot + '</div>';
    h += '</div>';
    return h;
  }
  function goPage(k) {
    if (!S.pages || !S.pages.length) return;
    k = Math.max(0, Math.min(k, S.pages.length - 1));
    S.pageIdx = k; S.pageKey = S.pages[k].key;
    draw();
    var top = document.querySelector('#scn-list .pnav') || $('scn-list');
    window.scrollTo(0, top.getBoundingClientRect().top + window.scrollY - 8);
  }
  function draw() {
    // keep the screen where it is: remember where the lines on screen sit, and put the first one that survives back there
    var y0 = window.scrollY, marks = Array.prototype.map.call(document.querySelectorAll('#scn-list .line, #scn-list .cap'), function (el) {
      return { sel: el.classList.contains('line') ? '.line[data-n="' + el.getAttribute('data-n') + '"]' : '.cap[data-c="' + el.getAttribute('data-c') + '"]', top: el.getBoundingClientRect().top, bottom: el.getBoundingClientRect().bottom };
    }).filter(function (m) { return m.bottom > 0; });
    var focus = document.activeElement && document.activeElement.closest && document.activeElement.closest('.line');
    if (focus) marks.unshift({ sel: '.line[data-n="' + focus.getAttribute('data-n') + '"]', top: focus.getBoundingClientRect().top });
    // keep each photo as it is (zoom, where it is scrolled to, the turned picture) instead of loading it again
    var kept = {};
    Array.prototype.forEach.call(document.querySelectorAll('#scn-list .pv'), function (pv) {
      var k = pv.getAttribute('data-k'); if (k) kept[k] = { el: pv, x: pv.scrollLeft, y: pv.scrollTop };
    });
    var keptStrips = {};
    Array.prototype.forEach.call(document.querySelectorAll('#scn-list .strip canvas'), function (c) { keptStrips[c.getAttribute('data-sk')] = c; });
    drawTabs();
    var caps = flowSort(S.caps.filter(showCap));
    var wd = document.querySelector('.wsum'); if (wd) S.wasteOpen = wd.open;
    var pages = [];
    caps.forEach(function (c) { pages = pages.concat(capPages(c)); });
    var idx = -1;
    pages.forEach(function (p, k) { if (p.key === S.pageKey) idx = k; });
    if (idx < 0) idx = Math.max(0, Math.min(S.pageIdx || 0, pages.length - 1));  // the photo is finished: the next one takes its place
    S.pages = pages; S.pageIdx = idx; S.pageKey = pages.length ? pages[idx].key : '';
    $('scn-list').innerHTML = leftHtml() + wasteHtml() + (pages.length ? navHtml(pages, idx) + capHtml(pages[idx].cap, pages[idx].i) + navHtml(pages, idx, 1) : '<div class="cap"><div class="empty">' + (S.view === 'pending' ? 'Nothing waiting to be checked for these dates.' : 'Nothing here for these dates.') + '</div></div>');
    Array.prototype.forEach.call(document.querySelectorAll('#scn-list .pv'), function (pv) {
      var img = pv.querySelector('img'), src = img.getAttribute('data-src'), k = src + '|' + turnOf(src), old = kept[k];
      if (old) { pv.parentNode.replaceChild(old.el, pv); old.el.scrollLeft = old.x; old.el.scrollTop = old.y; return; }
      pv.setAttribute('data-k', k);
      if (S.zoom[src]) pv.classList.add('zoom');
      applyTurn(img);
    });
    Array.prototype.forEach.call(document.querySelectorAll('#scn-list .strip'), function (el) { var r = find(el.getAttribute('data-strip')); if (r) drawStrip(el, r, keptStrips); });
    var put = false;
    for (var mi = 0; mi < marks.length && !put; mi++) {
      var el = document.querySelector('#scn-list ' + marks[mi].sel);
      if (el) { window.scrollBy(0, el.getBoundingClientRect().top - marks[mi].top); put = true; }
    }
    if (!put && marks.length) window.scrollTo(0, y0);
    phoneBar();
  }
  // The piece of the photo a line was read from. The reader keeps where each line sits ("top,bottom" out of 1000 on the upright photo).
  var IMG = {};
  function withImg(src, fn) {
    var e = IMG[src];
    if (!e) { e = IMG[src] = { im: new Image(), ok: false, wait: [] }; e.im.onload = function () { e.ok = true; e.wait.splice(0).forEach(function (f) { f(e.im); }); }; e.im.src = src; }
    if (e.ok) fn(e.im); else e.wait.push(fn);
  }
  function drawStrip(el, r, kept) {
    var y = String(r.data._y).split(','), a = parseInt(y[0], 10), b = parseInt(y[1], 10), deg = parseInt(r.data._turn, 10) || 0, more = S.more && S.more[r.name];
    if (!(b > a)) return;
    var key = [r.name, r.photo, r.data._y, deg, more ? 1 : 0].join('|');
    if (kept && kept[key]) { el.appendChild(kept[key]); return; }
    var pad = Math.max((b - a) * 0.5, 15) * (more ? 5 : 1), t = Math.max(0, a - pad) / 1000, u = Math.min(1000, b + pad) / 1000;
    withImg(r.photo, function (im) {
      if (!el.parentNode || el.firstChild) return;
      var q = deg % 180 !== 0, W = q ? im.naturalHeight : im.naturalWidth, H = q ? im.naturalWidth : im.naturalHeight, s = Math.min(1, 1800 / W);
      var c = document.createElement('canvas'); c.width = Math.round(W * s); c.height = Math.max(1, Math.round((u - t) * H * s));
      var x = c.getContext('2d'); x.scale(s, s); x.translate(W / 2, H / 2 - t * H); x.rotate(deg * Math.PI / 180); x.drawImage(im, -im.naturalWidth / 2, -im.naturalHeight / 2);
      c.setAttribute('data-sk', key);
      el.appendChild(c);
    });
  }
  /* ---------- review: hold a line and write the message for the production group ---------- */
  function kg1(x) { return (Math.round(x * 10) / 10).toLocaleString(undefined, { minimumFractionDigits: 1 }) + ' kg'; }
  function wasteOf(r) {
    var p = r.paper, w = p && p.west;
    if (!p || p.other || !w || !w.basis || !p.sheet_kg) return null;
    var used = p.sheet_kg + w.kg;
    return { kg: w.kg, used: used, sheet: p.sheet_kg, sheets: p.sheets, basis: w.basis, pct: used > 0 ? Math.round(w.kg / used * 1000) / 10 : 0 };
  }
  function whyChips(r) {
    var w = wasteOf(r), out = [];
    if (r.target === 'ruling') {
      out.push(['Waste too much', 'Waste is too much' + (w ? ': ' + kg1(w.kg) + ' (' + w.pct + '%) on this run' : '') + '. Please check the start and end weights and the count.']);
      out.push(['Weights', 'Please confirm the start and end weight of the reel.']);
      out.push(['Count', 'Please confirm the reams and the balance sheets.']);
      out.push(['Reel', 'Please confirm the reel number and the reel width.']);
    } else out.push(['Quantity', 'Please confirm the quantity made.']);
    out.push(['Times', 'Please confirm the start and end times.']);
    return out;
  }
  function holdMsg(r, why) {
    var d = r.data || {}, cap = capOf(r.capture) || {}, what, w = wasteOf(r), fig = '';
    if (w) fig = 'Sheets made: ' + Number(w.sheets || 0).toLocaleString() + ' = ' + kg1(w.sheet) + '\nPaper used: ' + kg1(w.used) + ' (' + w.basis + ')\nWaste: ' + kg1(w.kg) + ' = ' + w.pct + '%';
    if (r.target === 'ruling') what = [d.machine, d.operator, d.start_time ? d.start_time + (d.end_time ? ' to ' + d.end_time : '') : '', d.output, (d.full_reams || '0') + ' reams' + (d.balance_sheets ? ' + ' + d.balance_sheets : ''), d.reel ? 'reel ' + d.reel : ''].filter(Boolean).join(', ');
    else what = r.summary || '';
    return ['*Production check needed*', (cap.station || KIND[r.target]) + ', ' + dmy(r.production_date) + ', ' + (r.shift || ''), what,
      d.text ? 'Written on the sheet: ' + d.text : '', fig, '', '*Please confirm:* ' + why, '',
      'This entry is on hold and is not posted until it is confirmed. Ref ' + r.name + '.'].filter(function (x, i, a) { return x !== '' || (i > 0 && a[i - 1] !== ''); }).join('\n');
  }
  function reviewHtml(r) {
    var w = wasteOf(r), chips = whyChips(r);
    return '<div class="hold"><label for="scn-rev-' + esc(r.name) + '"><b>What needs checking?</b> This goes into the message for the production group.</label>' +
      '<textarea data-review id="scn-rev-' + esc(r.name) + '" rows="3" placeholder="e.g. Reel width is written 61. Is it 610 mm?">' + esc(r.doubts || (w && w.pct > 10 ? chips[0][1] : '')) + '</textarea>' +
      '<div class="acts"><span class="saved">Quick reasons:</span>' + chips.map(function (c) { return '<button class="btn sm" type="button" data-a="why" data-t="' + esc(c[1]) + '">' + esc(c[0]) + '</button>'; }).join('') + '</div>' +
      '<div class="acts"><button class="btn sm pri" data-a="hold"' + (S.busy ? ' disabled' : '') + '>Put on hold and write message</button><button class="btn sm" data-a="review-cancel">Cancel</button></div></div>';
  }
  function holdHtml(r) {
    var d = r.data, msg = holdMsg(r, d._hold), off = S.busy ? ' disabled' : '';
    return '<div class="hold on"><div><b>On hold for review</b> · ' + esc(String(d._hold_by || '').split('@')[0]) + ' · ' + esc(dmy(d._hold_on) + ' ' + String(d._hold_on || '').slice(11, 16)) + '. It cannot be approved until it is released.</div>' +
      '<textarea readonly rows="8" aria-label="Message for the production group">' + esc(msg) + '</textarea>' +
      '<div class="acts"><button class="btn sm pri" data-a="copy-msg">Copy message</button><a class="btn sm" style="display:inline-flex;align-items:center;text-decoration:none" target="_blank" rel="noopener" href="https://wa.me/?text=' + encodeURIComponent(msg) + '">Open in WhatsApp</a>' +
      '<button class="btn sm" data-a="release"' + off + '>Release (answer received)</button><button class="btn sm" data-a="reject"' + off + '>Reject</button></div></div>';
  }
  function turnOf(src) { return S.turn[src] != null ? S.turn[src] : (S.auto[src] || 0); }
  function applyTurn(img) {
    var src = img.getAttribute('data-src'), deg = turnOf(src);
    if (!deg) return;
    var im = new Image();
    im.onload = function () {
      var c = document.createElement('canvas'), q = deg % 180 !== 0;
      c.width = q ? im.naturalHeight : im.naturalWidth; c.height = q ? im.naturalWidth : im.naturalHeight;
      var x = c.getContext('2d'); x.translate(c.width / 2, c.height / 2); x.rotate(deg * Math.PI / 180); x.drawImage(im, -im.naturalWidth / 2, -im.naturalHeight / 2);
      if (img.parentNode) img.parentNode.replaceChild(c, img);
    };
    im.src = src;
  }

  /* ---------- data ---------- */
  function find(name) { var out = null; S.caps.forEach(function (c) { c.readings.forEach(function (r) { if (r.name === name) out = r; }); }); return out; }
  function capOf(name) { var out = null; S.caps.forEach(function (c) { if (c.name === name) out = c; }); return out; }
  // Lines that are exactly something already posted are set aside without anyone reviewing them (Tanuj 02/12/2026: reviewing them
  // again "is taking too much time"). Exact only: a ruling line that merely looks like a saved run still waits for a person.
  function autoAside() {
    if (TEST || S.busy || S.canPost === false) return Promise.resolve(0);
    S.asided = S.asided || {};
    var todo = [];
    S.caps.forEach(function (c) { c.readings.forEach(function (r) {
      if (r.status !== 'Pending' || r.data._hold || !S.dup[r.name] || S.asided[r.name]) return;
      if (r.target === 'ruling' && !(r.run_match && r.run_match.exact)) return;
      todo.push(r);
    }); });
    if (!todo.length) return Promise.resolve(0);
    setBusy(true);
    var ok = 0, ch = Promise.resolve();
    todo.forEach(function (r) {
      S.asided[r.name] = 1;
      ch = ch.then(function () { return api('capture_reader', 'set_aside', { names: [r.name], reason: 'Already posted as ' + S.dup[r.name] + ' (set aside automatically)' }).then(function () { ok++; }).catch(function () {}); });
    });
    return ch.then(function () {
      S.busy = false;
      S.asideTotal = (S.asideTotal || 0) + ok;
      return load(true).then(function () { if (ok) banner(S.asideTotal + ' line' + (S.asideTotal === 1 ? '' : 's') + ' already posted: set aside automatically. They are under All sheets if you want to reopen one.', 'ok'); return ok; });
    });
  }
  function load(keepMsg) {
    if (!keepMsg) banner('');
    return api('capture_reader', 'list', { from: $('scn-from').value, to: $('scn-to').value }).then(function (m) {
      S.caps = m.captures; S.capMap = {}; S.caps.forEach(function (c) { S.capMap[c.name] = c; }); S.since = m.reader_since || ''; S.machines = m.machines; S.departments = m.departments; S.uoms = m.uoms; S.jobCards = m.job_cards || []; S.leftovers = m.leftovers || []; S.waste = m.waste || null; S.canPost = m.can_post; jcLists();
      S.caps.forEach(function (c) { c.readings.forEach(function (r) { if (r.target !== 'ruling') return; if (r.run_match && !r.run_match.kept && r.status === 'Pending') S.dup[r.name] = r.run_match.run; else delete S.dup[r.name]; }); });
      $('scn-user').textContent = String(m.user || '').split('@')[0];
      var areas = {}, sel = $('scn-area'), cur = sel.value;
      S.caps.forEach(function (c) { areas[String(c.station || '').split(' · ')[0]] = 1; });
      sel.innerHTML = '<option value="">All areas</option>' + Object.keys(areas).sort().map(function (a) { return '<option' + (a === cur ? ' selected' : '') + '>' + esc(a) + '</option>'; }).join('');
      S.auto = {};
      lookFix();
      S.caps.forEach(function (c) { c.readings.forEach(function (r) { if (r.photo && r.data && r.data._turn) S.auto[r.photo] = parseInt(r.data._turn, 10) || 0; }); });
      draw();
      var eb = [];
      S.caps.forEach(function (c) { c.readings.forEach(function (r) { if (r.status === 'Pending' && EB_TAB[r.target] && !S.msgs[r.name]) eb.push(r); }); });
      if (eb.length && eb.length <= 400) return check(eb).then(function () { if (!S.busy && !document.querySelector('#scn-list :focus')) draw(); return autoAside(); }).catch(function () {});
      return autoAside();
    }).catch(function (e) {
      $('scn-list').innerHTML = '<div class="cap"><div class="empty">' + (/signed in|permission|403/i.test(e.message) ? 'Sign in with your ERPNext login to see the scanned sheets. <a href="/login?redirect-to=/production-v3/scanned">Sign in</a>' : esc(e.message)) + '</div></div>';
    });
  }
  function save(r) {
    var p = api('capture_reader', 'save', { name: r.name, data: r.data, target: r.target, date: String(r.production_date || '').slice(0, 10), shift: r.shift })
      .then(function (m) { r.summary = m.summary; });
    S.saving[r.name] = p;
    return p.then(function () { if (S.saving[r.name] === p) delete S.saving[r.name]; });
  }
  function ebRow(r) {
    var d = r.data;
    return { row_id: r.name, tab: EB_TAB[r.target], date: String(r.production_date).slice(0, 10), shift: r.shift, name: d.name || '', machine: d.machine || '', from: d.from || 'M',
      brand: d.brand || '', size: d.size || '', pages: d.pages || '', ruling: d.ruling || '', qty: d.qty || '', loose: d.loose || '', school: String(d.school || '') === '1' ? 1 : 0,
      note: 'Reading ' + r.name + ' read from photo ' + r.capture };
  }
  function setBusy(b) { S.busy = b; draw(); }
  function waitSaves(rows) { return Promise.all(rows.map(function (r) { return S.saving[r.name] || Promise.resolve(); })); }

  function check(rows) {
    return api('production_logs', 'plan', { rows: rows.map(ebRow) }).then(function (plan) {
      plan.results.forEach(function (x) {
        var m = [];
        (x.errors || []).forEach(function (e) { m.push(['e', e]); });
        (x.warnings || []).forEach(function (w) { m.push(['w', w]); });
        if (!m.length) m.push(['ok', 'Checks passed: ' + (x.docs || []).length + ' stock entr' + ((x.docs || []).length === 1 ? 'y' : 'ies') + ' would post.']);
        S.msgs[x.row_id] = m;
        if (x.dup) S.dup[x.row_id] = x.dup; else delete S.dup[x.row_id];
      });
      return plan;
    });
  }
  function approve(rows) {
    if (!rows.length || S.busy) return;
    rows.forEach(function (r) { delete S.msgs[r.name]; });
    setBusy(true);
    banner('Approving ' + rows.length + ' line' + (rows.length > 1 ? 's' : '') + '…', 'i');
    var eb = rows.filter(function (r) { return EB_TAB[r.target]; }), rest = rows.filter(function (r) { return !EB_TAB[r.target]; });
    var okN = 0, badN = 0, testNote = [];
    waitSaves(rows).then(function () {
      if (!eb.length) return;
      return api('production_logs', TEST ? 'test_post' : 'post', { rows: eb.map(ebRow), post_good_only: 1 }).then(function (res) {
        var marks = [];
        res.results.forEach(function (x) {
          if (x.ok && x.entries && x.entries.length) { marks.push({ name: x.row_id, entries: x.entries }); okN++; }
          else { badN++; S.msgs[x.row_id] = (x.errors || ['Not posted.']).map(function (e) { return ['e', e]; }); }
        });
        return marks.length ? api('capture_reader', 'mark', { marks: marks }) : null;
      }).catch(function (e) {
        if (TEST && /^TEST OK/.test(e.message)) { testNote.push(e.message); return; }
        if (/Nothing to post|Fix the rows/.test(e.message)) return check(eb).then(function () { badN += eb.length; });
        throw e;
      });
    }).then(function () {
      // one request per line, so one bad line does not hold back the others
      var chain = Promise.resolve();
      rest.forEach(function (r) {
        chain = chain.then(function () {
          return api('capture_reader', 'approve', { names: [r.name], test: TEST ? 1 : '' }).then(function () { okN++; }).catch(function (e) {
            if (TEST && /^TEST OK/.test(e.message)) { testNote.push(e.message); S.msgs[r.name] = [['ok', e.message]]; return; }
            badN++; S.msgs[r.name] = [['e', e.message]];
          });
        });
      });
      return chain;
    }).then(function () {
      S.busy = false;
      return load(true).then(function () {
        if (TEST) banner('Practice: ' + (testNote.join(' ') || 'nothing would post.') + (badN ? ' ' + badN + ' line(s) have problems, shown in red.' : ''), badN ? 'e' : 'ok');
        else banner(okN + ' line' + (okN === 1 ? '' : 's') + ' approved.' + (badN ? ' ' + badN + ' not approved: see the red notes on those lines.' : ''), badN ? 'e' : 'ok');
      });
    }).catch(function (e) { S.busy = false; load(true).then(function () { banner('Stopped: ' + e.message, 'e'); }); });
  }

  /* ---------- events ---------- */
  function onChange(e) {
    var el = e.target, k = el.getAttribute && el.getAttribute('data-k'), line = el.closest && el.closest('.line');
    if (!k || !line) return;
    var r = find(line.getAttribute('data-n'));
    if (!r) return;
    var v = el.value.trim();
    if (k === '@target') r.target = v; else if (k === '@date') r.production_date = v; else if (k === '@shift') r.shift = v; else r.data[k] = v;
    if (k === '@target' && v === 'ruling' && !String(r.data.other_job || '') && (r.data.customer || r.data.job || r.data.job_card)) {
      // floor job turned back into a ruling run: what was typed as customer / job / job card becomes the "other job"
      r.data.other_job = [r.data.customer, r.data.job, r.data.job_card].filter(function (x) { return String(x || '').trim(); }).join(' · ');
    }
    if (k === '@target' && v === 'floor' && (r.data.full_reams || r.data.balance_sheets) && !String(r.data.actual_qty || '')) {
      // ruling sheet line turned into a floor job: the sheets counted become the quantity done
      r.data.actual_qty = String((parseInt(r.data.full_reams, 10) || 0) * (parseInt(r.data.sheets_per_ream, 10) || 500) + (parseInt(r.data.balance_sheets, 10) || 0));
      r.data.uom = 'sheets';
    }
    if (k === 'machine' && r.target === 'floor') { S.machines.forEach(function (m) { if (m.name === v) r.data.department = m.department; }); }
    var lkT = k.charAt(0) !== '@' ? lookKey(r, k) : '', lkC = lkT && v ? lookCanon(lkT, v) : '';
    if (lkC && lkC !== v) { r.data[k] = lkC; el.value = lkC; }
    delete S.msgs[r.name];
    var tag = line.querySelector('[data-saved]');
    if (tag) tag.textContent = 'saving…';
    save(r).then(function () {
      if (r.target === 'ruling' && k !== '@target') {
        // show the reel and the paper sum for what was just typed, without a refresh
        return api('capture_reader', 'line_info', { name: r.name }).then(function (x) {
          r.reel_info = x.reel_info || null; r.paper = x.paper || null;
          var act = document.activeElement, ln = act && act.closest && act.closest('.line'), fk = ln && act.getAttribute('data-k'), fn = ln && ln.getAttribute('data-n');
          draw();
          if (fk && fn) { var back = document.querySelector('.line[data-n="' + fn + '"] [data-k="' + fk + '"]'); if (back) back.focus(); }
        });
      }
      if (k === '@target' || (k === 'machine' && r.target === 'floor') || lkT) { draw(); if (lkT && EB_TAB[r.target]) return check([r]).then(draw); }
      else { var t2 = document.querySelector('.line[data-n="' + r.name + '"] [data-saved]'); if (t2) t2.textContent = 'saved'; }
    }).catch(function (err) { banner('Could not save ' + r.name + ': ' + err.message, 'e'); });
  }
  function sheetAction(a, cap, i) {
    if (S.busy) return;
    var f = S.form, p;
    if ((a === 'retag-save' || (a === 'move-go' && !f.to)) && (!f.area || !f.date)) { banner('Pick the area and the date.', 'e'); return; }
    if (a === 'retag-save') p = api('capture_reader', 'retag', { capture: cap.name, station: formStation(), date: f.date, shift: f.shift }).then(function (x) {
      return x.changed ? cap.name + ' saved as ' + formStation() + ', ' + dmy(f.date) + ', ' + f.shift + (x.lines ? '. ' + x.lines + ' line' + (x.lines === 1 ? '' : 's') + ' moved to the new date.' : '.') : 'Nothing changed.';
    });
    else if (a === 'reread') p = api('capture_reader', 'reread', { capture: cap.name }).then(function () { return cap.name + ' will be read again within about 5 minutes. Its new lines show here.'; });
    else p = api('capture_reader', 'move_photo', f.to ? { capture: cap.name, photo_no: i + 1, to: f.to } : { capture: cap.name, photo_no: i + 1, station: formStation(), date: f.date, shift: f.shift }).then(function (x) {
      return 'Photo moved to ' + x.to + (x.lines ? ' with ' + x.lines + ' line' + (x.lines === 1 ? '' : 's') : '') + '.' + (x.read ? ' It will be read there within about 5 minutes.' : '') + (x.deleted ? ' ' + cap.name + ' had nothing left and was removed.' : '');
    });
    setBusy(true);
    p.then(function (msg) { S.editCap = ''; S.movePhoto = ''; S.busy = false; return load(true).then(function () { banner(msg, 'ok'); }); })
      .catch(function (err) { S.busy = false; draw(); banner(err.message, 'e'); });
  }
  function onForm(e) {
    var el = e.target, k = el && el.getAttribute && el.getAttribute('data-f');
    if (!k || !el.closest('[data-form]') || !S.form) return;
    S.form[k] = el.value;
    if (k === 'area') S.form.sub = '';
    if (k === 'area' || k === 'to') draw();
  }
  function onClick(e) {
    var b = e.target.closest && e.target.closest('[data-a]');
    if (!b) return;
    var a = b.getAttribute('data-a'), capEl = b.closest('.cap'), cap = capEl && capOf(capEl.getAttribute('data-c')), line = b.closest('.line'), r = line && find(line.getAttribute('data-n'));
    if (a === 'zoom') { var zs = (b.getAttribute('data-k') || '').split('|')[0]; S.zoom[zs] = b.classList.toggle('zoom'); return; }
    if (a === 'strip') { S.more = S.more || {}; var sn = b.getAttribute('data-strip'); S.more[sn] = !S.more[sn]; draw(); return; }
    if (a === 'whole') { S.whole = !S.whole; try { localStorage.setItem('scn-whole', S.whole ? '1' : ''); } catch (x) {} draw(); return; }
    if (a === 'copy-msg') {
      var mt = b.closest('.hold').querySelector('textarea'), done = function () { b.textContent = 'Copied'; setTimeout(function () { b.textContent = 'Copy message'; }, 1500); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(mt.value).then(done, function () { mt.select(); document.execCommand('copy'); done(); });
      else { mt.select(); document.execCommand('copy'); done(); }
      return;
    }
    if (a === 'pg') { goPage(S.pageIdx + parseInt(b.getAttribute('data-d'), 10)); return; }
    if (a === 'waste') {
      setBusy(true);
      api('capture_reader', 'reel_waste', { reel: b.getAttribute('data-reel'), test: TEST ? 1 : 0 }).then(function (res) { banner(res.message, 'ok'); }).catch(function (err) { banner((/TEST OK/.test(err.message) ? 'Practice: ' : '') + err.message, /TEST OK/.test(err.message) ? 'i' : 'e'); }).then(function () { S.busy = false; return load(true); });
      return;
    }
    if (!cap) return;
    if (a === 'edit-sheet') { S.movePhoto = ''; S.editCap = S.editCap === cap.name ? '' : cap.name; S.form = formFor(cap); draw(); return; }
    if (a === 'move-photo') { var mk = cap.name + '|' + b.getAttribute('data-pi'); S.editCap = ''; S.movePhoto = S.movePhoto === mk ? '' : mk; S.form = formFor(cap); draw(); return; }
    if (a === 'form-cancel') { S.editCap = ''; S.movePhoto = ''; draw(); return; }
    if (a === 'retag-save' || a === 'reread' || a === 'move-go') { sheetAction(a, cap, parseInt(b.getAttribute('data-pi'), 10) || 0); return; }
        if (a === 'turn') { var src = cap.photos[parseInt(b.getAttribute('data-pi'), 10) || 0]; S.turn[src] = (turnOf(src) + 90) % 360; try { localStorage.setItem('scn-turn', JSON.stringify(S.turn)); } catch (x) {} draw(); return; }
    if (a === 'clear-dups') {
      var dn = (b.getAttribute('data-names') || '').split(','), dd = cap.readings.filter(function (x) { return x.status === 'Pending' && S.dup[x.name] && dn.indexOf(x.name) >= 0; });
      setBusy(true);
      var ch = Promise.resolve();
      dd.forEach(function (x) { ch = ch.then(function () { return api('capture_reader', 'set_aside', { names: [x.name], reason: 'Already posted as ' + S.dup[x.name] }); }); });
      ch.catch(function (err) { banner(err.message, 'e'); }).then(function () { S.busy = false; return load(true); });
      return;
    }
    if (a === 'clear-repeats') { if (S.repConfirm === cap.name) { S.repConfirm = ''; clearRepeats(repeatLines(cap, false)); } else { S.repConfirm = cap.name; draw(); } return; }
    if (a === 'rep-cancel') { S.repConfirm = ''; draw(); return; }
    if (a === 'approve-whole') { if (S.wholeConfirm === cap.name) approveWhole(cap); else { S.wholeConfirm = cap.name; draw(); } return; }
    if (a === 'reject-whole') { if (S.rejConfirm === cap.name) rejectWhole(cap); else { S.rejConfirm = cap.name; draw(); } return; }
    if (a === 'rej-cancel') { S.rejConfirm = ''; draw(); return; }
    if (a === 'whole-cancel') { S.wholeConfirm = ''; draw(); return; }
    if (a === 'approve-all') { var want = (b.getAttribute('data-names') || '').split(','); approve(cap.readings.filter(function (x) { return x.status === 'Pending' && !x.data._hold && want.indexOf(x.name) >= 0; })); return; }
    if (!r || S.busy) return;
    if (a === 'approve') approve([r]);
    else if (a === 'aside-repeat') { setBusy(true); api('capture_reader', 'set_aside', { names: [r.name], reason: 'Already captured: ' + String(r.result || '').replace(/^Likely repeat of /, '').split(':')[0] + ' (confirmed as a repeat)' }).catch(function (err) { banner(err.message, 'e'); }).then(function () { S.busy = false; return load(true); }); }
    else if (a === 'review') { S.reviewing = S.reviewing === r.name ? '' : r.name; draw(); var ta = document.querySelector('.line[data-n="' + r.name + '"] textarea[data-review]'); if (ta) ta.focus(); }
    else if (a === 'review-cancel') { S.reviewing = ''; draw(); }
    else if (a === 'usename') {
      r.data[b.getAttribute('data-k')] = b.getAttribute('data-t'); delete S.msgs[r.name]; draw();
      save(r).then(function () { if (EB_TAB[r.target]) return check([r]).then(draw); }).catch(function (err) { banner('Could not save ' + r.name + ': ' + err.message, 'e'); });
    }
    else if (a === 'why') { var wb = line.querySelector('textarea[data-review]'), t = b.getAttribute('data-t'); if (wb && wb.value.indexOf(t) < 0) { wb.value = (wb.value.trim() ? wb.value.trim() + ' ' : '') + t; wb.focus(); } }
    else if (a === 'hold') {
      var box = line.querySelector('textarea[data-review]'), why = box ? box.value.trim() : '';
      if (!why) { banner('Write what needs checking first.', 'e'); return; }
      setBusy(true);
      waitSaves([r]).then(function () { return api('capture_reader', 'hold', { name: r.name, reason: why }); }).then(function () { S.reviewing = ''; S.busy = false; return load(true); })
        .then(function () { banner(r.name + ' is on hold. Copy the message on the line and send it to the production group.', 'ok'); }).catch(function (err) { S.busy = false; draw(); banner(err.message, 'e'); });
    }
    else if (a === 'release') { setBusy(true); api('capture_reader', 'release', { name: r.name }).catch(function (err) { banner(err.message, 'e'); }).then(function () { S.busy = false; return load(true); }); }
    else if (a === 'check') { setBusy(true); waitSaves([r]).then(function () { return check([r]); }).catch(function (err) { S.msgs[r.name] = [['e', err.message]]; }).then(function () { setBusy(false); }); }
    else if (a === 'reject') { setBusy(true); api('capture_reader', 'reject', { names: [r.name] }).catch(function (err) { banner(err.message, 'e'); }).then(function () { S.busy = false; return load(true); }); }
    else if (a === 'reopen') { setBusy(true); api('capture_reader', 'reopen', { name: r.name }).catch(function (err) { banner(err.message, 'e'); }).then(function () { S.busy = false; return load(true); }); }
    else if (a === 'notdup') { var nd = Object.assign({}, r.data, { not_dup: '1' }); setBusy(true); api('capture_reader', 'save', { name: r.name, data: nd, target: r.target, date: String(r.production_date).slice(0, 10), shift: r.shift }).catch(function (err) { banner(err.message, 'e'); }).then(function () { S.busy = false; return load(true); }); }
    else if (a === 'keep') { setBusy(true); api('capture_reader', 'save', { name: r.name, keep: 1 }).catch(function (err) { banner(err.message, 'e'); }).then(function () { S.busy = false; return load(true); }); }
  }
  function selectLine(line) {
    if (!line || !line.getAttribute('data-n')) return;
    S.activeLine = line.getAttribute('data-n');
    Array.prototype.forEach.call(document.querySelectorAll('#scn-list .line[data-n]'), function (el) { el.classList.toggle('cur', el === line); });
    phoneBar();
  }
  // bring a line into view just under the photo, which stays pinned at the top of the screen
  function goLine(line) {
    selectLine(line); line.focus({ preventScroll: true });
    var photo = document.querySelector('#scn-list .photo');
    var inset = photo ? photo.getBoundingClientRect().height : 0;
    window.scrollBy(0, line.getBoundingClientRect().top - inset - 12);
  }
  // lines on this photo that can still be approved, in the order shown
  function openLines() {
    return Array.prototype.filter.call(document.querySelectorAll('#scn-list .line[data-n]'), function (el) { return !!el.querySelector('[data-a="approve"]'); });
  }
  // the bar at the bottom of a phone screen: previous line, reject, approve, next line. Past the last line it goes to the next photo.
  function phoneBar() {
    var bar = $('scn-phonebar');
    if (!bar || !PHONE.matches) return;
    var lines = openLines(), cur = lines.filter(function (el) { return el.getAttribute('data-n') === S.activeLine; })[0];
    if (!cur && lines.length) {   // the selected line was approved or rejected: the one that took its place becomes the selected line
      cur = lines[Math.max(0, Math.min(S.lineIdx || 0, lines.length - 1))];
      S.activeLine = cur.getAttribute('data-n');
      Array.prototype.forEach.call(document.querySelectorAll('#scn-list .line[data-n]'), function (el) { el.classList.toggle('cur', el === cur); });
    }
    var i = cur ? lines.indexOf(cur) : -1, np = (S.pages || []).length, pg = np ? ' · photo ' + (S.pageIdx + 1) + ' of ' + np : '';
    if (i >= 0) S.lineIdx = i;
    var off = function (x) { return S.busy || x ? ' disabled' : ''; }, r = cur && find(cur.getAttribute('data-n'));
    var lastPhoto = !np || S.pageIdx >= np - 1, firstPhoto = !np || S.pageIdx <= 0;
    // the sheet's approve buttons (clean lines, all on this photo) repeated on the bar, so they are under the thumb too
    var bulk = Array.prototype.slice.call(document.querySelectorAll('#scn-list .caphead [data-a^="approve"], #scn-list .caphead [data-a="reject-whole"]'));
    bar.innerHTML = (bulk.length ? '<div class="bulk">' + bulk.map(function (x, k) { return '<button class="btn' + (x.classList.contains('pri') ? ' pri' : x.getAttribute('data-a') === 'reject-whole' ? ' no' : '') + '" type="button" data-pb="bulk" data-k="' + k + '"' + off(x.disabled) + '>' + esc(x.textContent.replace(/ lines?\b/, '').replace(/ on this photo$/, '')) + '</button>'; }).join('') + '</div>' : '') +
      '<div class="pos">' + (cur ? 'Line ' + (i + 1) + ' of ' + lines.length + (r ? ' · ' + esc(KIND[r.target] || '') : '') : 'No lines left to check on this photo') + pg + '</div>' +
      '<button class="btn" type="button" data-pb="prev" aria-label="Previous line"' + off(i <= 0 && firstPhoto) + '>&#8249;</button>' +
      '<button class="btn no" type="button" data-pb="reject"' + off(!cur) + '>Reject</button>' +
      (cur ? '<button class="btn ok" type="button" data-pb="approve"' + off(false) + '>Approve</button>' : '<button class="btn pri" type="button" data-pb="next"' + off(lastPhoto) + '>Next photo &#8250;</button>') +
      '<button class="btn" type="button" data-pb="next" aria-label="Next line"' + off((i < 0 || i >= lines.length - 1) && lastPhoto) + '>&#8250;</button>';
  }
  function onPhoneBar(e) {
    var b = e.target.closest && e.target.closest('[data-pb]');
    if (!b || b.disabled || S.busy) return;
    var a = b.getAttribute('data-pb'), lines = openLines(), cur = lines.filter(function (el) { return el.getAttribute('data-n') === S.activeLine; })[0], i = cur ? lines.indexOf(cur) : -1;
    if (a === 'bulk') { var bb = document.querySelectorAll('#scn-list .caphead [data-a^="approve"], #scn-list .caphead [data-a="reject-whole"]')[parseInt(b.getAttribute('data-k'), 10) || 0]; if (bb && !bb.disabled) bb.click(); return; }
    if (a === 'approve' || a === 'reject') { var btn = cur && cur.querySelector('[data-a="' + a + '"]'); if (btn && !btn.disabled) btn.click(); return; }
    var j = a === 'next' ? i + 1 : i - 1;
    if (i >= 0 && j >= 0 && j < lines.length) { goLine(lines[j]); return; }
    S.lineIdx = a === 'next' ? 0 : 1e9; S.activeLine = '';
    goPage(S.pageIdx + (a === 'next' ? 1 : -1));
  }
  function onFocus(e) { selectLine(e.target.closest && e.target.closest('.line[data-n]')); }
  function onKey(e) {
    if (!e.altKey || e.ctrlKey || e.metaKey || e.repeat || S.busy) return;
    // Leave input, select, text editing and browser shortcuts alone.
    if (e.target.closest && e.target.closest('input, select, textarea, [contenteditable="true"]')) return;
    var key = e.key.toLowerCase(), lines = Array.prototype.slice.call(document.querySelectorAll('#scn-list .line[data-n]'));
    var current = lines.filter(function (el) { return el.getAttribute('data-n') === S.activeLine; })[0];
    if (!e.shiftKey && (key === 'j' || key === 'k')) {
      if (!lines.length) return;
      var index = current ? lines.indexOf(current) + (key === 'j' ? 1 : -1) : 0;
      goLine(lines[Math.max(0, Math.min(index, lines.length - 1))]);
      e.preventDefault();
    } else if (!e.shiftKey && (key === 'arrowleft' || key === 'arrowright')) {
      goPage(S.pageIdx + (key === 'arrowright' ? 1 : -1)); e.preventDefault();
    } else if (e.shiftKey && current && (key === 'a' || key === 'r')) {
      var button = current.querySelector('[data-a="' + (key === 'a' ? 'approve' : 'reject') + '"]');
      if (button && !button.disabled) { e.preventDefault(); button.click(); }
    }
  }

  function selfUpdate() {
    fetch('/production-v3/scanned?nocache=' + Date.now(), { cache: 'no-store', credentials: 'same-origin' }).then(function (r) { return r.text(); })
      .then(function (t) { var m = t.match(/SCAN_BUILD:(\d+)/); if (m && m[1] !== BUILD && /^\d+$/.test(BUILD)) location.replace('/production-v3/scanned?b=' + m[1] + (TEST ? '&test=1' : '')); }).catch(function () {});
  }
  function start() {
    selfUpdate();
    var vp = document.querySelector('meta[name=viewport]');
    if (!vp) { vp = document.createElement('meta'); vp.name = 'viewport'; document.head.appendChild(vp); }
    vp.setAttribute('content', 'width=device-width, initial-scale=1');
    try { S.turn = JSON.parse(localStorage.getItem('scn-turn') || '{}') || {}; } catch (e) { S.turn = {}; }
    try { S.whole = localStorage.getItem('scn-whole') === '1'; } catch (e) { S.whole = false; }
    if (TEST) $('scn-test').style.display = 'block';
    $('scn-to').value = today(); $('scn-from').value = addDays(today(), -7);
    $('scn-from').onchange = $('scn-to').onchange = function () { load(); };
    $('scn-area').onchange = draw;
    $('scn-refresh').onclick = function () { load(); };
    document.addEventListener('change', function (e) { if (e.target && e.target.getAttribute && e.target.getAttribute('data-pg')) goPage(parseInt(e.target.value, 10)); });
    // photo panel height: drag the grip under a photo; applies to every photo and is remembered on this computer
    var setPv = function (px, save) {
      if (px) document.documentElement.style.setProperty('--pvh', Math.round(px) + 'px'); else document.documentElement.style.removeProperty('--pvh');
      if (save) { try { if (px) localStorage.setItem('scn-pvpx', String(Math.round(px))); else localStorage.removeItem('scn-pvpx'); } catch (e) { } }
    };
    try { var pv0 = parseInt(localStorage.getItem('scn-pvpx'), 10); if (pv0) setPv(Math.max(120, Math.min(window.innerHeight - 80, pv0))); } catch (e) { }
    var drag = null;
    document.addEventListener('pointerdown', function (e) {
      var g = e.target.closest && e.target.closest('.pgrip');
      if (!g) return;
      var pv = g.previousElementSibling;
      drag = { y: e.clientY, h: pv.getBoundingClientRect().height, now: 0 };
      document.body.classList.add('pv-drag');
      e.preventDefault();
    });
    document.addEventListener('pointermove', function (e) {
      if (!drag) return;
      drag.now = Math.max(120, Math.min(window.innerHeight - 80, drag.h + e.clientY - drag.y));
      setPv(drag.now);
    });
    var dragEnd = function () { if (!drag) return; if (drag.now) setPv(drag.now, true); drag = null; document.body.classList.remove('pv-drag'); };
    document.addEventListener('pointerup', dragEnd);
    document.addEventListener('pointercancel', dragEnd);
    document.addEventListener('dblclick', function (e) { if (e.target.closest && e.target.closest('.pgrip')) setPv(0, true); });
    var list = $('scn-list');
    list.addEventListener('change', onChange);
    list.addEventListener('change', onForm);
    list.addEventListener('click', function (e) { onFocus(e); onClick(e); });
    $('scn').addEventListener('keydown', onKey);
    list.addEventListener('focusin', onFocus);
    $('scn-phonebar').addEventListener('click', onPhoneBar);
    if (PHONE.addEventListener) PHONE.addEventListener('change', phoneBar);
    load().then(lookLoad);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();

/* SCAN_BUILD:1797584117547 */
