'use strict';
/* Verkabelung: Patchfelder und Netzwerkdosen mit Belegung, Kabelwege (Switch-Port – Patchfeld – Dose – Gerät) mit
   Kabelnummern und Abgleich mit den erkannten Verbindungen. Dazu der Abschnitt im Gerätedialog. */

const CHECK = {
  ok: ['ok', '✓', 'passt zum Netz'],
  mismatch: ['warn', '⚠', 'laut Netz hängt dort etwas anderes'],
  unknown: ['', '–', 'nicht prüfbar (Switch-Port und Gerät angeben, Verbindung muss bekannt sein)'],
};

function runChain(r) {
  const seg = (txt, cls = '') => `<span class="cw-node ${cls}">${txt}</span>`;
  const cab = n => `<span class="cw-cab">${n ? `<b class="mono">${h(n)}</b>` : ''}</span>`;
  // Stationen 0 Switch, 1 Patchfeld, 2 Dose, 3 Gerät; Kabel i liegt zwischen Station i und i+1
  const st = [[r.switch, () => seg(`${h(r.switch)} · ${t('Port')} ${h(r.port_name)}`, 'n-sw')], [r.panel, () => seg(`${h(r.panel)} · ${h(r.panel_port)}`, 'n-pp')],
    [r.outlet, () => seg(`${h(r.outlet)} · ${h(r.outlet_port)}`, 'n-os')], [r.device, () => seg(h(r.device), 'n-dv')]];
  const cables = [r.cable_a, r.cable_b, r.cable_c];
  const idx = st.map((x, i) => x[0] ? i : -1).filter(i => i >= 0);
  return `<span class="cw">${idx.map((i, k) => st[i][1]() + (k < idx.length - 1 ? cab(cables.slice(i, idx[k + 1]).filter(Boolean).join(' / ')) : '')).join('')}</span>`;
}

// Ports in Reihen: rows 0 automatisch (ab 13 Ports zwei Reihen), 1 alle nebeneinander, 2 zwei Reihen
function portRows(n, rows, box) {
  const per = rows === 1 ? n : (rows === 2 || n > 12) ? Math.ceil(n / 2) : n;
  const out = [];
  for (let s = 1; s <= n; s += per) out.push(`<div class="pp-row ${rows === 1 ? 'one' : ''}">${Array.from({ length: Math.min(per, n - s + 1) }, (_, i) => box(s + i)).join('')}</div>`);
  return `<div class="pp-ports">${out.join('')}</div>`;
}

function panelPorts(p, onEditCls, selRun = null) {
  const box = no => {
    const u = p.used[String(no)];
    return `<button type="button" class="pp-port ${u ? 'used ' + (CHECK[u.check]?.[0] || '') : ''} ${u && u.run === selRun ? 'sel' : ''} ${onEditCls}" data-pp="${p.id}" data-port="${no}" data-end="p${p.id}:${no}"
      title="${h(u ? `${no}: ${u.label || t('belegt')}` : `${no}: ${t('frei')}`)}">${no}</button>`;
  };
  return portRows(p.ports, p.kind === 'panel' ? p.rows || 0 : 0, box);
}

// Ansicht im Reiter Verkabelung je Profil: ausgeblendete Switches, Patchfelder, Dosen, Kabel
const CB_VIEW = 'dk_cabview';
function cbView(pid) { try { return JSON.parse(localStorage.getItem(CB_VIEW) || '{}')[pid] || {}; } catch { return {}; } }
function cbViewSave(pid, v) { try { const all = JSON.parse(localStorage.getItem(CB_VIEW) || '{}'); all[pid] = v; localStorage.setItem(CB_VIEW, JSON.stringify(all)); } catch { } }

async function tabCabling(ctx) {
  await meta(ctx.pid);  // Gerätetypen (Switch, Router, Mesh …) für die Beschriftung
  const P = `/api/profiles/${ctx.pid}`;
  let o = await api('GET', `${P}/cabling`);
  const { locations } = await api('GET', `${P}/locations`);
  let q = '', sel = null, ro = null;
  const vp = cbView(ctx.pid);
  vp.offSw = vp.offSw || [];

  /* Kabel als SVG über den Karten: Stecker im Port, Kurve zur nächsten Station; die Auswahl leuchtet mit Fluss-Animation */
  const wires = () => {
    const b = $('#cbb', ctx.el), svg = $('#cbw', ctx.el);
    if (!b || !svg) return;
    const R = b.getBoundingClientRect();
    const k = b.offsetWidth ? R.width / b.offsetWidth : 1;  // Zoom (Druck): Bildschirm-Koordinaten in eigene CSS-Pixel umrechnen
    const W = R.width / k, Hh = R.height / k;
    svg.setAttribute('width', W); svg.setAttribute('height', Hh); svg.setAttribute('viewBox', `0 0 ${W} ${Hh}`);
    if (vp.noCables) { svg.innerHTML = ''; return; }
    const pt = key => {
      const el = b.querySelector(`[data-end="${key}"]`);
      if (!el) return null;
      const r = el.getBoundingClientRect(), box = el.closest('.pp-ports').getBoundingClientRect();
      if (r.right < box.left || r.left > box.right) return null;  // aus der Portleiste gescrollt
      return { x: (r.left - R.left + r.width / 2) / k, top: (r.top - R.top) / k, bot: (r.bottom - R.top) / k };
    };
    const runs = [...o.runs].sort((x, y) => (x.id === sel) - (y.id === sel));  // Auswahl zuletzt = obenauf
    let paths = '', plugs = '';
    for (const r of runs) {
      const ends = [r.switch_id && r.switch_port ? [`s${r.switch_id}:${r.switch_port}`, 'sw'] : null,
        r.panel_id && r.panel_port ? [`p${r.panel_id}:${r.panel_port}`, 'pp'] : null,
        r.outlet_id && r.outlet_port ? [`p${r.outlet_id}:${r.outlet_port}`, 'os'] : null].filter(Boolean);
      for (let i = 0; i + 1 < ends.length; i++) {
        let a = pt(ends[i][0]), z = pt(ends[i + 1][0]);
        if (!a || !z) continue;  // eine Seite ausgeblendet
        if (z.top < a.top) [a, z] = [z, a];
        const kind = ends[i][1] === 'sw' && ends[i + 1][1] === 'pp' ? 'patch' : 'inst';
        const st = sel ? (r.id === sel ? 'sel' : 'dim') : '';
        const y1 = a.bot + 2, y2 = z.top - 2, dy = Math.max(26, (y2 - y1) / 2);
        const d = `M${a.x.toFixed(1)},${y1.toFixed(1)} C${a.x.toFixed(1)},${(y1 + dy).toFixed(1)} ${z.x.toFixed(1)},${(y2 - dy).toFixed(1)} ${z.x.toFixed(1)},${y2.toFixed(1)}`;
        paths += `<path class="w ${kind} ${st}" d="${d}"/>${r.id === sel ? `<path class="w flow" d="${d}"/>` : ''}`;
        // Stecker: Gehäuse im Port, Knickschutz zum Kabel hin
        const plug = (x, y, up) => `<g class="plug ${kind} ${st}"><rect x="${(x - 5).toFixed(1)}" y="${(up ? y - 6 : y - 2).toFixed(1)}" width="10" height="8" rx="1.5"/>`
          + `<rect class="boot" x="${(x - 2.5).toFixed(1)}" y="${(up ? y + 2 : y - 6).toFixed(1)}" width="5" height="4" rx="1"/></g>`;
        plugs += plug(a.x, a.bot - 1, true) + plug(z.x, z.top + 1, false);
      }
    }
    svg.innerHTML = paths + plugs;
  };

  /* Drucken so wie dargestellt: Seite vorher auf Druckbreite (A4 quer) bringen, Kabel dafür neu zeichnen, danach zurück */
  const printCabling = () => {
    const head = document.createElement('div');
    head.className = 'cab-print-head';
    head.innerHTML = `<b>${h(ctx.p.name)} · ${t('Verkabelung')}</b><span>${new Date().toLocaleDateString(LANG === 'en' ? 'en-GB' : 'de-DE')}</span>`;
    ctx.el.prepend(head);
    document.body.classList.add('cab-print');
    wires();
    // Schaubild auf eine Seite verkleinern (A4 quer, ca. 700 px hoch) – Kabel bleiben dabei mit den Ports deckungsgleich
    const b = $('#cbb', ctx.el), hgt = b ? b.offsetHeight : 0, fit = 690 - head.offsetHeight;
    if (b && hgt > fit) { ctx.el.style.zoom = String(fit / hgt); wires(); }
    const done = () => {
      document.body.classList.remove('cab-print'); head.remove(); window.removeEventListener('afterprint', done);
      ctx.el.style.zoom = '';
      requestAnimationFrame(wires);
    };
    window.addEventListener('afterprint', done);
    requestAnimationFrame(() => { wires(); window.print(); });
  };

  const select = (id, scroll) => {
    sel = sel === id ? null : id;
    draw();
    if (sel && scroll) { const el = $('.pp-port.sel', ctx.el); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
  };

  const draw = () => {
    const panels = o.panels.filter(p => p.kind === 'panel'), outlets = o.panels.filter(p => p.kind === 'outlet');
    const swRun = {};
    o.runs.forEach(r => { if (r.switch_id && r.switch_port) swRun[`${r.switch_id}:${r.switch_port}`] = r; });
    const switches = o.switches.filter(s => o.runs.some(r => r.switch_id === s.id));
    const swShown = switches.filter(s => !vp.offSw.includes(s.id));
    const card = p => `<div class="panel pp-card ${p.rows === 1 ? 'wide' : ''}"><div class="hud-h"><h3>${h(p.name)}${p.location ? `<em>${h(p.location)}</em>` : ''}</h3>
        <span class="row"><span class="hint">${Object.keys(p.used).length} / ${p.ports}</span>${ctx.canEdit ? `<button type="button" class="sm" data-ppedit="${p.id}">${t('Bearbeiten')}</button>` : ''}</span></div>
        ${panelPorts(p, ctx.canEdit ? 'ed' : '', sel)}${p.note ? `<p class="muted small">${h(p.note)}</p>` : ''}</div>`;
    // Dosen als Kacheln gleicher Größe: lange Namen werden gekürzt (voll im Tooltip)
    const ocard = p => `<div class="panel pp-card os-card" title="${h(p.name)}${p.location ? ' · ' + h(p.location) : ''}${p.note ? '\n' + h(p.note) : ''}">
        <div class="os-h"><b>${h(p.name)}</b>${ctx.canEdit ? `<button type="button" class="sm" data-ppedit="${p.id}" title="${h(t('Bearbeiten'))}" aria-label="${h(t('Bearbeiten'))}">✎</button>` : ''}</div>
        <em class="os-loc">${h(p.location || '–')}</em>${panelPorts(p, ctx.canEdit ? 'ed' : '', sel)}<span class="hint">${Object.keys(p.used).length} / ${p.ports}</span></div>`;
    const swCard = s => {
      const used = s.ports.filter(p => swRun[`${s.id}:${p.no}`]).length;
      const box = i => {
        const p = s.ports[i - 1], r = swRun[`${s.id}:${p.no}`];
        return `<button type="button" class="pp-port sw ${r ? 'used ' + (CHECK[r.check]?.[0] || '') : ''} ${r && r.id === sel ? 'sel' : ''} ${ctx.canEdit || r ? 'ed' : ''}" data-sw="${s.id}" data-port="${p.no}" data-end="s${s.id}:${p.no}"
          title="${h(`${p.name}${r ? ': ' + (r.device || r.outlet || r.panel || t('belegt')) : p.peers.length ? ' → ' + p.peers.join(', ') : ': ' + t('frei')}`)}">${p.no}</button>`;
      };
      return `<div class="panel pp-card sw-card ${s.ports.length > 24 ? 'wide' : ''}"><div class="hud-h"><h3>${h(s.name)}<em>${h(typeName(s.type || 'switch'))}</em></h3><span class="hint">${used} / ${s.ports.length}</span></div>
        ${portRows(s.ports.length, 0, box)}</div>`;
    };
    const ql = q.toLowerCase();
    const runs = o.runs.filter(r => !ql || [r.switch, r.port_name, r.panel, r.outlet, r.device, r.cable_a, r.cable_b, r.cable_c, r.note].join(' ').toLowerCase().includes(ql));
    const ck = r => { const [cls, ic, txt] = CHECK[r.check]; return `<span class="ck ${cls}" title="${h(t(txt))}${r.check === 'mismatch' ? ': ' + h(r.peers.map(x => x.name).join(', ')) : ''}">${ic}${r.check === 'mismatch' ? ' ' + h(r.peers.map(x => x.name).join(', ')) : ''}</span>`; };
    const chip = (attr, on, label) => `<label class="chk cb-chip ${on ? 'on' : ''}"><input type="checkbox" ${attr} ${on ? 'checked' : ''}> ${label}</label>`;
    const sr = o.runs.find(r => r.id === sel);
    const any = o.panels.length || switches.length;
    ctx.el.innerHTML = `<div class="toolbar"><input type="search" id="cq" placeholder="${h(t('Suchen: Port, Patchfeld, Dose, Kabelnummer, Gerät …'))}" value="${h(q)}">
        <span class="grow"></span>${o.panels.length || o.runs.length ? `<button type="button" data-cabprint>${t('Drucken')}</button>` : ''}${o.runs.some(r => r.cable_a || r.cable_b || r.cable_c) ? `<button type="button" data-cablabels>${t('Kabel-Etiketten')}</button>` : ''}${ctx.canEdit ? `<button type="button" data-addpanel="panel">+ ${t('Patchfeld')}</button><button type="button" data-addpanel="outlet">+ ${t('Dose')}</button>
        <button type="button" class="pri" data-addrun>+ ${t('Kabelweg')}</button>` : ''}</div>
      ${!o.panels.length && !o.runs.length ? `<div class="panel"><div class="hud-h"><h3>${t('Verkabelung dokumentieren')}</h3></div>
        <p>${t('Hier hältst du fest, welcher Switch-Port über welches Patchfeld und welche Netzwerkdose zu welchem Gerät führt – mit den Nummern auf den Kabeln.')}</p>
        <ol class="muted"><li>${t('Patchfelder und Dosen anlegen (Name, Standort, Anzahl Ports).')}</li><li>${t('Kabelwege eintragen: Switch-Port → Patchkabel → Patchfeld-Port → Verlegekabel → Dose → Anschlusskabel → Gerät. Jeder Teil ist optional.')}</li>
        <li>${t('díktyo vergleicht jeden Kabelweg mit der erkannten Verbindung am Switch-Port und markiert Abweichungen.')}</li></ol></div>` : ''}
      ${any ? `<div class="cb-show"><span class="muted small">${t('Anzeigen')}:</span>
          ${switches.map(s => chip(`data-vsw="${s.id}"`, !vp.offSw.includes(s.id), h(s.name))).join('')}
          ${panels.length ? chip('data-vlay="noPanels"', !vp.noPanels, t('Patchfelder')) : ''}${outlets.length ? chip('data-vlay="noOutlets"', !vp.noOutlets, t('Netzwerkdosen')) : ''}
          <span class="cb-sep"></span>${chip('data-vlay="noCables"', !vp.noCables, t('Kabel'))}
          <span class="cb-legend small muted"><i class="lg patch"></i>${t('Patchkabel')} <i class="lg inst"></i>${t('Verlegekabel')}</span></div>
        <p class="muted small cb-tip">${t('Klick auf einen belegten Port oder einen Kabelweg in der Liste hebt die Verbindung hervor.')}</p>` : ''}
      ${sr ? `<div class="cb-selbar"><span class="cb-dot"></span>${runChain(sr)}<span class="grow"></span>${ctx.canEdit ? `<button type="button" class="sm" data-seledit>${t('Bearbeiten')}</button>` : ''}<button type="button" class="sm" data-selx title="${h(t('Auswahl aufheben'))}">×</button></div>` : ''}
      <div class="cb-board ${sel ? 'has-sel' : ''}" id="cbb"><svg class="cb-wires" id="cbw" aria-hidden="true"></svg>
        ${swShown.length ? `<h2>${swShown.every(s => (s.type || 'switch') === 'switch') ? t('Switches') : t('Switches und Router')}</h2><div class="pp-grid sw">${swShown.map(swCard).join('')}</div>` : ''}
        ${panels.length && !vp.noPanels ? `<h2>${t('Patchfelder')}</h2><div class="pp-grid">${panels.map(card).join('')}</div>` : ''}
        ${outlets.length && !vp.noOutlets ? `<h2>${t('Netzwerkdosen')}</h2><div class="pp-grid os">${outlets.map(ocard).join('')}</div>` : ''}</div>
      ${o.runs.length ? `<h2>${t('Kabelwege')} <small class="muted">(${o.runs.length})</small></h2><div id="runs"></div>` : ''}`;
    if ($('#runs', ctx.el)) sortTable($('#runs', ctx.el), [
      { k: 'path', label: t('Weg'), val: r => `${r.switch} ${String(r.switch_port || 0).padStart(4, '0')} ${r.panel} ${String(r.panel_port || 0).padStart(4, '0')}`, html: r => `${r.id === sel ? '<i class="cb-selmark"></i>' : ''}${runChain(r)}` },
      { k: 'check', label: t('Abgleich'), val: r => ({ mismatch: 0, unknown: 1, ok: 2 })[r.check], html: ck },
      { k: 'note', label: t('Notiz'), html: r => `<span class="small muted">${h(r.note)}</span>${ctx.canEdit ? ` <button type="button" class="sm" data-runedit="${r.id}">${t('Bearbeiten')}</button>` : ''}` },
    ], runs, { key: 'cab', initial: { k: 'path', dir: 1 }, onRow: r => select(r.id, true), empty: t('Kein Kabelweg passt zur Suche.') });
    $$('[data-runedit]', ctx.el).forEach(b => b.onclick = () => runDialog(o.runs.find(r => r.id === +b.dataset.runedit)));
    const cq = $('#cq', ctx.el);
    cq.oninput = e => { q = e.target.value; const pos = e.target.selectionStart; draw(); const n = $('#cq', ctx.el); n.focus(); n.setSelectionRange(pos, pos); };
    $$('[data-addpanel]', ctx.el).forEach(b => b.onclick = () => panelDialog({ kind: b.dataset.addpanel }));
    $$('[data-ppedit]', ctx.el).forEach(b => b.onclick = () => panelDialog(o.panels.find(p => p.id === +b.dataset.ppedit)));
    const cpr = $('[data-cabprint]', ctx.el);
    if (cpr) cpr.onclick = () => printCabling();
    const cbl = $('[data-cablabels]', ctx.el);
    if (cbl) cbl.onclick = () => cableLabelsDialog(ctx);
    const ar = $('[data-addrun]', ctx.el);
    if (ar) ar.onclick = () => runDialog({});
    $$('[data-vsw]', ctx.el).forEach(cb => cb.onchange = () => {
      const id = +cb.dataset.vsw;
      vp.offSw = cb.checked ? vp.offSw.filter(x => x !== id) : [...vp.offSw, id];
      cbViewSave(ctx.pid, vp); draw();
    });
    $$('[data-vlay]', ctx.el).forEach(cb => cb.onchange = () => { vp[cb.dataset.vlay] = !cb.checked; cbViewSave(ctx.pid, vp); draw(); });
    const se = $('[data-seledit]', ctx.el); if (se) se.onclick = () => runDialog(sr);
    const sx = $('[data-selx]', ctx.el); if (sx) sx.onclick = () => select(sel);
    // Port anklicken: belegt -> Verbindung hervorheben, frei -> neuer Kabelweg ab diesem Port
    $$('#cbb .pp-port', ctx.el).forEach(b => b.onclick = () => {
      if (b.dataset.sw) {
        const r = swRun[`${b.dataset.sw}:${b.dataset.port}`];
        if (r) return select(r.id);
        if (ctx.canEdit) runDialog({ switch_id: +b.dataset.sw, switch_port: +b.dataset.port });
        return;
      }
      const p = o.panels.find(x => x.id === +b.dataset.pp), u = p.used[b.dataset.port];
      if (u) return select(u.run);
      if (!ctx.canEdit) return;
      runDialog(p.kind === 'panel' ? { panel_id: p.id, panel_port: +b.dataset.port } : { outlet_id: p.id, outlet_port: +b.dataset.port });
    });
    // Kabel neu zeichnen, sobald die Karten stehen bzw. sich Größe oder Bildlauf der Portleisten ändern
    if (ro) ro.disconnect();
    const board = $('#cbb', ctx.el);
    if (board) {
      ro = new ResizeObserver(() => wires());
      ro.observe(board);
      $$('.pp-ports', board).forEach(x => x.addEventListener('scroll', wires, { passive: true }));
      requestAnimationFrame(wires);
    }
  };

  const send = async (method, url, body, msg) => {
    try { o = await api(method, `${P}${url}`, body); if (msg) toast(msg); draw(); return true; } catch (e) { toast(e.message, true); return false; }
  };

  async function panelDialog(p) {
    const isNew = !p.id, outlet = p.kind === 'outlet';
    const title = isNew ? (outlet ? t('Neue Dose') : t('Neues Patchfeld')) : h(p.name);
    const res = await dialog(title, `<label>${t('Name')}</label><input name="name" required maxlength="80" value="${h(p.name || '')}" placeholder="${h(outlet ? t('z. B. Dose Wohnzimmer 2') : t('z. B. PP1 Keller'))}">
      <div class="grid2"><div><label>${t('Ports')}</label><input name="ports" type="number" min="1" max="96" value="${p.ports || (outlet ? 2 : 24)}"></div>
        <div><label>${t('Standort')}</label><select name="location_id"><option value="">–</option>${locations.map(l => `<option value="${l.id}" ${l.id === p.location_id ? 'selected' : ''}>${h(l.path)}</option>`).join('')}</select></div></div>
      ${outlet ? '' : `<label>${t('Anordnung der Ports')}</label><select name="rows">${[[0, 'automatisch (ab 13 Ports zwei Reihen)'], [1, 'alle nebeneinander (eine Reihe)'], [2, 'zwei Reihen']].map(([k, l]) => `<option value="${k}" ${(p.rows || 0) === k ? 'selected' : ''}>${t(l)}</option>`).join('')}</select>`}
      <label>${t('Notiz')}</label><input name="note" maxlength="500" value="${h(p.note || '')}">
      ${isNew ? '' : `<p style="margin-top:14px"><button type="button" class="sm danger" data-ppdel>${outlet ? t('Dose löschen') : t('Patchfeld löschen')}</button></p>`}`,
    {
      onOpen: (f, close) => {
        const del = $('[data-ppdel]', f);
        if (del) del.onclick = async () => {
          close(null);
          if (await confirmDlg(t('Löschen'), t('„{n}“ löschen? Kabelwege bleiben erhalten, nur ohne diesen Teil.', { n: h(p.name) }), t('Löschen')))
            send('DELETE', `/cabling/panels/${p.id}`, null, t('gelöscht'));
        };
      },
      onOk: async f => { const v = fd(f); v.kind = p.kind; return await send(isNew ? 'POST' : 'PUT', isNew ? '/cabling/panels' : `/cabling/panels/${p.id}`, v, t('gespeichert')) ? true : false; },
    });
    return res;
  }

  async function runDialog(r) {
    const isNew = !r.id;
    const pans = kind => o.panels.filter(p => p.kind === kind);
    const opt = (list, cur, lab = x => x.name) => `<option value="">–</option>` + list.map(x => `<option value="${x.id}" ${x.id === cur ? 'selected' : ''}>${h(lab(x))}</option>`).join('');
    const html = `<p class="muted small">${t('Jeder Teil ist optional – z. B. Switch direkt auf eine Dose oder Patchfeld direkt auf ein Gerät im Rack.')}</p>
      <div class="cw-form">
        <div class="cw-st"><span class="cw-ic sw">⇄</span><div class="grid2"><div><label>${t('Switch / Router')}</label><select name="switch_id">${opt(o.switches, r.switch_id)}</select></div>
          <div><label>${t('Port')}</label><select name="switch_port"></select></div></div></div>
        <div class="cw-cb"><label>${t('Patchkabel-Nr.')}</label><input name="cable_a" maxlength="60" value="${h(r.cable_a || '')}" placeholder="${h(t('z. B. P-05'))}"></div>
        <div class="cw-st"><span class="cw-ic pp">▦</span><div class="grid2"><div><label>${t('Patchfeld')}</label><select name="panel_id">${opt(pans('panel'), r.panel_id)}</select></div>
          <div><label>${t('Port')}</label><select name="panel_port"></select></div></div></div>
        <div class="cw-cb"><label>${t('Verlegekabel-Nr.')}</label><input name="cable_b" maxlength="60" value="${h(r.cable_b || '')}" placeholder="${h(t('z. B. K-012'))}"></div>
        <div class="cw-st"><span class="cw-ic os">◫</span><div class="grid2"><div><label>${t('Dose')}</label><select name="outlet_id">${opt(pans('outlet'), r.outlet_id)}</select></div>
          <div><label>${t('Anschluss')}</label><select name="outlet_port"></select></div></div></div>
        <div class="cw-cb"><label>${t('Anschlusskabel-Nr.')}</label><input name="cable_c" maxlength="60" value="${h(r.cable_c || '')}"></div>
        <div class="cw-st"><span class="cw-ic dv">▣</span><div><label>${t('Gerät')}</label><select name="device_id">${opt(o.devices, r.device_id)}</select></div></div><p class="muted small cw-peer" id="cwpeer"></p>
      </div>
      <label>${t('Notiz')}</label><input name="note" maxlength="500" value="${h(r.note || '')}">
      ${isNew ? '' : `<p style="margin-top:14px"><button type="button" class="sm danger" data-rundel>${t('Kabelweg löschen')}</button></p>`}`;
    return dialog(isNew ? t('Neuer Kabelweg') : t('Kabelweg bearbeiten'), html, {
      wide: true,
      onOpen: (f, close) => {
        const s = n => $(`[name=${n}]`, f);
        const usedBy = (kind, id) => new Set(o.runs.filter(x => x.id !== r.id && x[kind + '_id'] === id).map(x => x[kind + '_port']));
        const fillSw = () => {
          const sw = o.switches.find(x => x.id === +s('switch_id').value), used = usedBy('switch', +s('switch_id').value);
          s('switch_port').innerHTML = sw ? `<option value="">–</option>` + sw.ports.map(p => `<option value="${p.no}" ${p.no === r.switch_port ? 'selected' : ''} ${used.has(p.no) ? 'disabled' : ''}>${h(p.name)}${p.peers.length ? ' → ' + h(p.peers.join(', ')) : ''}${used.has(p.no) ? ' · ' + t('schon eingetragen') : ''}</option>`).join('') : '';
          s('switch_port').disabled = !sw;
          peer();
        };
        const fillPan = (kind, sel, portSel, cur) => {
          const p = o.panels.find(x => x.id === +s(sel).value), used = usedBy(kind, +s(sel).value);
          s(portSel).innerHTML = p ? `<option value="">–</option>` + Array.from({ length: p.ports }, (_, i) => i + 1).map(n => `<option value="${n}" ${n === cur ? 'selected' : ''} ${used.has(n) ? 'disabled' : ''}>${n}${used.has(n) ? ' · ' + t('belegt') : ''}</option>`).join('') : '';
          s(portSel).disabled = !p;
        };
        const peer = () => {
          const sw = o.switches.find(x => x.id === +s('switch_id').value), p = sw?.ports.find(x => x.no === +s('switch_port').value);
          $('#cwpeer', f).textContent = p?.peers.length ? t('Laut Netz an diesem Port: {n}', { n: p.peers.join(', ') }) : '';
          if (p?.peers.length === 1 && !s('device_id').value) {  // Gerät vom Switch-Port vorschlagen
            const d = o.devices.find(x => x.name === p.peers[0]);
            if (d) s('device_id').value = d.id;
          }
        };
        s('switch_id').onchange = () => { r.switch_port = null; fillSw(); };
        s('switch_port').onchange = peer;
        s('panel_id').onchange = () => fillPan('panel', 'panel_id', 'panel_port', null);
        s('outlet_id').onchange = () => fillPan('outlet', 'outlet_id', 'outlet_port', null);
        fillSw(); fillPan('panel', 'panel_id', 'panel_port', r.panel_port); fillPan('outlet', 'outlet_id', 'outlet_port', r.outlet_port);
        const del = $('[data-rundel]', f);
        if (del) del.onclick = async () => { close(null); if (await confirmDlg(t('Kabelweg löschen'), t('Diesen Kabelweg löschen?'), t('Löschen'))) send('DELETE', `/cabling/runs/${r.id}`, null, t('gelöscht')); };
      },
      onOk: async f => await send(isNew ? 'POST' : 'PUT', isNew ? '/cabling/runs' : `/cabling/runs/${r.id}`, fd(f), t('gespeichert')) ? true : false,
    });
  }

  draw();
}
window.INV.verkabelung = tabCabling;

/* im Gerätedialog: Kabelwege des Geräts (als Endgerät oder als Switch) */
async function cableBox(ctx, did, el) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/devices/${did}/cabling`); } catch { return; }
  if (!r.runs.length) { el.innerHTML = ''; return; }
  const runs = [...r.runs].sort((a, b) => (a.switch_port || 0) - (b.switch_port || 0));
  el.innerHTML = `<h4>${t('Verkabelung')} <a class="small" href="#/p/${ctx.pid}/verkabelung">${t('alle Kabelwege')} →</a></h4>
    <div class="cw-list">${runs.slice(0, 48).map(x => `<div class="cw-line">${runChain(x)}${x.check !== 'unknown' ? `<span class="ck ${CHECK[x.check][0]}" title="${h(t(CHECK[x.check][2]))}">${CHECK[x.check][1]}</span>` : ''}</div>`).join('')}</div>`;
}

/* ---------- Kabel-Etiketten: Kabelnummern als Aufkleber (Ausgabe und Dialog im Reiter Verkabelung) ---------- */
function cableLabelPrefs() {
  let s = {};
  try { s = JSON.parse(localStorage.getItem('dk_cablelabels') || '{}') || {}; } catch { }
  return { fmt: s.fmt || 'a4-38x21', both: s.both !== false, outline: !!s.outline };
}
async function cableLabelsPanel(ctx, el, { inDialog = false } = {}) {
  const P = `/api/profiles/${ctx.pid}`;
  const info = await api('GET', `${P}/export/cable-labels?lang=${LANG}`);
  const o = cableLabelPrefs();
  const sel = cableLabelsPanel.sel[ctx.pid] || (cableLabelsPanel.sel[ctx.pid] = new Set(info.cables.map(x => x.key)));
  for (const k of [...sel]) if (!info.cables.some(x => x.key === k)) sel.delete(k);
  let q = '';
  const head = inDialog ? '' : `<h3>${t('Kabel-Etiketten')}</h3>`;
  if (!info.cables.length) {
    el.innerHTML = `${head}<p class="muted">${t('Noch keine Kabelnummern. Trage sie im Reiter Verkabelung bei den Kabelwegen ein (Patchkabel, Verlegekabel, Anschlusskabel).')}</p>`;
    return;
  }
  el.innerHTML = `${head}<p class="muted">${t('Aufkleber mit der Kabelnummer und den beiden Enden des Kabels – aus den Kabelwegen im Reiter Verkabelung. Der Farbstreifen zeigt die Art: Patchkabel türkis, Verlegekabel orange, Anschlusskabel grau.')}</p>
    <div class="lab-grid">
      <div><label>${t('Format')}</label><select id="clfmt">${info.formats.map(f => `<option value="${f.key}" data-sheet="${f.sheet}" ${f.key === o.fmt ? 'selected' : ''}>${h(f.name)}</option>`).join('')}</select>
        <div class="row lab-opts">
          <label class="chk"><input type="checkbox" id="clboth" ${o.both ? 'checked' : ''}> ${t('je Kabelende ein Etikett (nennt die Gegenstelle)')}</label>
          <label class="chk"><input type="checkbox" id="clout" ${o.outline ? 'checked' : ''}> ${t('Schnittlinien (für normales Papier)')}</label></div>
        <div id="clskipw"><label>${t('Erstes freies Etikett auf dem Bogen')}</label><input id="clskip" type="number" min="1" value="1" style="max-width:120px">
          <p class="muted small">${t('Für angebrochene Bögen: Die Etiketten davor bleiben frei (zeilenweise von links oben gezählt).')}</p></div></div>
      <div><div class="toolbar lab-tb"><input type="search" id="clq" placeholder="${h(t('Kabel suchen …'))}"><button type="button" class="sm" data-clall>${t('Alle')}</button>
          <button type="button" class="sm" data-clnone>${t('Keine')}</button></div>
        <div class="lab-list" id="cllist"></div></div></div>
    <div class="row" style="margin-top:14px"><button class="pri" id="clgo"></button><span class="muted small" id="clhint"></span></div>`;
  const shown = () => info.cables.filter(c => !q || [c.number, c.kind, c.a, c.b].join(' ').toLowerCase().includes(q));
  const sheet = () => +$('#clfmt', el).selectedOptions[0].dataset.sheet;
  const count = () => {
    const n = sel.size * ($('#clboth', el).checked ? 2 : 1), s = sheet();
    $('#clgo', el).textContent = n === 1 ? t('1 Etikett erstellen') : t('{n} Etiketten erstellen', { n });
    $('#clgo', el).disabled = !n;
    const skip = Math.max(0, (+$('#clskip', el).value || 1) - 1);
    $('#clhint', el).textContent = n && s > 1 ? t('{p} Bogen/Bögen', { p: Math.ceil((n + skip) / s) }) : '';
  };
  const list = () => {
    $('#cllist', el).innerHTML = shown().map(c => `<label class="chk lab-dev"><input type="checkbox" data-cl="${h(c.key)}" ${sel.has(c.key) ? 'checked' : ''}>
      <b class="mono">${h(c.number)}</b><span class="small muted">${h(c.kind)}</span><span class="small">${h(c.a || '–')} ⇄ ${h(c.b || '–')}</span></label>`).join('')
      || `<p class="muted">${t('Kein Kabel passt.')}</p>`;
    $$('[data-cl]', el).forEach(cb => cb.onchange = () => { cb.checked ? sel.add(cb.dataset.cl) : sel.delete(cb.dataset.cl); count(); });
    count();
  };
  const skipVis = () => { const s = sheet(); $('#clskipw', el).hidden = s <= 1; $('#clskip', el).max = s; count(); };
  $('#clq', el).oninput = e => { q = e.target.value.trim().toLowerCase(); list(); };
  $('[data-clall]', el).onclick = () => { shown().forEach(c => sel.add(c.key)); list(); };
  $('[data-clnone]', el).onclick = () => { sel.clear(); list(); };
  $('#clfmt', el).onchange = skipVis;
  $('#clboth', el).onchange = count;
  $('#clskip', el).oninput = count;
  $('#clgo', el).onclick = () => {
    const v = { fmt: $('#clfmt', el).value, both: $('#clboth', el).checked, outline: $('#clout', el).checked };
    try { localStorage.setItem('dk_cablelabels', JSON.stringify(v)); } catch { }
    const keys = info.cables.filter(c => sel.has(c.key)).map(c => c.key);
    const qs = new URLSearchParams({ keys: keys.join(','), fmt: v.fmt, both: v.both ? '1' : '0', outline: v.outline ? '1' : '0', lang: LANG,
      skip: String(sheet() > 1 ? Math.max(0, (+$('#clskip', el).value || 1) - 1) : 0) });
    window.open(`${P}/export/cable-labels.pdf?${qs}`, '_blank');
  };
  list(); skipVis();
}
cableLabelsPanel.sel = {};
async function cableLabelsDialog(ctx) {
  await dialog(t('Kabel-Etiketten'), `<div id="cldlg"></div>`, {
    wide: true, ok: null,
    onOpen: f => cableLabelsPanel(ctx, $('#cldlg', f), { inDialog: true }).catch(e => { $('#cldlg', f).innerHTML = `<p class="errtxt">${h(e.message)}</p>`; }),
  });
}
