'use strict';
/* Profil-Reiter: Geräte, IPAM, Standorte, Ausgabe. Nutzt die Hilfen aus app.js (t, h, api, dialog, toast, …). */
const MEDIUM = { lan: 'LAN', wlan: 'WLAN', mesh: 'Mesh-Backhaul', powerline: 'Powerline', virtual: 'Virtuell (läuft auf)', radio: 'Funk (Zigbee, Z-Wave)', vpn: 'VPN-Tunnel' };
const MEDIUM_SHORT = { lan: 'LAN', wlan: 'WLAN', mesh: 'Mesh', powerline: 'Powerline', virtual: 'virtuell', radio: 'Funk', vpn: 'VPN' };
const PORT_KINDS = ['rj45', 'sfp', 'sfp+', 'sfp28', 'coax', 'dsl', 'fiber', 'usb'];
const IP_KIND = { static: 'statisch', dhcp: 'DHCP', reserved: 'reserviert' };
const SECTIONS = [['topology', 'Topologie-Grafik'], ['devices', 'Geräteliste'], ['ipplan', 'IP-Plan pro Subnetz'], ['vlans', 'VLANs (Übersicht, Ports, geplante Umstellung)'], ['ports', 'Portbelegung pro Switch'], ['cabling', 'Verkabelung (Patchfelder, Dosen, Kabelwege)'], ['plans', 'Grundrisse und Racks'],
  ['wlan', 'WLAN-Übersicht'], ['notes', 'Notizen']];
let META = null, META_LANG = null;
async function meta(pid) {
  if (!META || META_LANG !== LANG) { META = await api('GET', `/api/profiles/${pid}/meta`); META_LANG = LANG; }
  return META;
}
const typeName = k => (META?.types.find(x => x.key === k) || {}).name || k;
const ipNum = a => { const p = String(a || '').split('.'); return p.length === 4 ? p.reduce((n, x) => n * 256 + (+x || 0), 0) : 1e12 + String(a).length; };
const cmp = (a, b) => typeof a === 'number' && typeof b === 'number' ? a - b : String(a ?? '').localeCompare(String(b ?? ''), LANG, { numeric: true, sensitivity: 'base' });
const uplinkText = u => { if (!u) return ''; const ps = [u.port_name, ...(u.lag || []).map(m => m.port_name)].filter(Boolean);
  return `${u.device_name}${ps.length ? ' · ' + t('Port') + ' ' + ps.join('+') : ''}${u.lag?.length ? ` · LAG ${u.lag.length + 1}×` : ''}`; };

/* Sortierbare Tabelle: cols = [{k, label, val(row), html(row), cls}] */
function sortTable(el, cols, rows, { onRow, empty, key = 'tbl', initial } = {}) {
  let st = sortTable.state[key] || initial || { k: cols[0].k, dir: 1 };
  const draw = () => {
    const c = cols.find(x => x.k === st.k) || cols[0];
    const list = [...rows].sort((a, b) => cmp(c.val ? c.val(a) : a[c.k], c.val ? c.val(b) : b[c.k]) * st.dir);
    el.innerHTML = `<div class="table-wrap"><table class="sortable"><thead><tr>${cols.map(x => `<th data-k="${x.k}" class="${x.cls || ''}${x.k === st.k ? ' on' : ''}">${h(x.label)}${x.k === st.k ? (st.dir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('')}</tr></thead>
      <tbody>${list.length ? list.map((r, i) => `<tr data-i="${rows.indexOf(r)}" class="${onRow ? 'click' : ''}">${cols.map(x => `<td class="${x.cls || ''}">${x.html ? x.html(r) : h(r[x.k])}</td>`).join('')}</tr>`).join('')
        : `<tr><td colspan="${cols.length}" class="empty">${empty || t('Keine Einträge.')}</td></tr>`}</tbody></table></div>`;
    $$('th[data-k]', el).forEach(th => th.onclick = () => { st = { k: th.dataset.k, dir: st.k === th.dataset.k ? -st.dir : 1 }; sortTable.state[key] = st; draw(); });
    if (onRow) $$('tbody tr[data-i]', el).forEach(tr => tr.onclick = ev => { if (!ev.target.closest('button,a,input,select')) onRow(rows[+tr.dataset.i]); });
  };
  draw();
}
sortTable.state = {};

/* ---------------------------------------------------------------- Port-Gruppen */
/* Netzwerkanschluss? USB, HDMI, Thunderbolt, MagSafe, Kartenleser … bleiben im Katalog, am Gerät zählen sie nicht (wie catalog.is_network) */
const NON_NET = /usb|hdmi|thunderbolt|magsafe|lightning|\bsd(xc|hc)?\b|micro-?sd|karten|\bcard|audio|klinke|kopfh|headphone|3[.,]5\s?mm|display\s?port|\bdp\b|mini-?dp|\bvga\b|\bdvi\b|netzteil|\blade|charg|dc[- ]?in|stromanschl|seriell|serial|rs-?232|konsole|console|toslink|s\/?pdif|cinch|\brca\b/i;
const netGroups = groups => (groups || []).filter(g => (g.kind || 'rj45').toLowerCase() !== 'usb' && !NON_NET.test(g.label || ''));
function portEditorHtml(groups, disabled) {
  const row = g => `<tr class="pg"><td><input type="number" min="1" max="128" data-f="count" value="${h(g.count || '')}" ${disabled}></td>
    <td><select data-f="kind" ${disabled}>${PORT_KINDS.map(k => `<option value="${k}" ${k === (g.kind || 'rj45') ? 'selected' : ''}>${k.toUpperCase()}</option>`).join('')}</select></td>
    <td><input data-f="speed" value="${h(g.speed || '')}" placeholder="1G" ${disabled}></td>
    <td><input data-f="label" value="${h(g.label || '')}" placeholder="${t('z. B. LAN')}" ${disabled}></td>
    <td class="c"><input type="checkbox" data-f="poe" ${g.poe ? 'checked' : ''} ${disabled}></td>
    <td>${disabled ? '' : `<button type="button" class="sm" data-rmpg title="${t('Entfernen')}">×</button>`}</td></tr>`;
  return `<table class="pgt"><thead><tr><th>${t('Anzahl')}</th><th>${t('Art')}</th><th>${t('Tempo')}</th><th>${t('Bezeichnung')}</th><th>PoE</th><th></th></tr></thead>
    <tbody>${(groups || []).map(row).join('')}</tbody></table>
    ${disabled ? '' : `<button type="button" class="sm" data-addpg>${t('+ Port-Gruppe')}</button>`}
    <template data-pgtpl>${row({ count: 1, kind: 'rj45', speed: '1G' })}</template>`;
}
function bindPortEditor(root, onChange) {
  const tb = $('.pgt tbody', root);
  const bind = () => $$('[data-rmpg]', root).forEach(b => b.onclick = () => { b.closest('tr').remove(); onChange && onChange(); });
  const add = $('[data-addpg]', root);
  if (add) add.onclick = () => { tb.insertAdjacentHTML('beforeend', $('[data-pgtpl]', root).innerHTML); bind(); onChange && onChange(); };
  root.addEventListener('input', ev => { if (ev.target.closest('.pgt')) onChange && onChange(); });
  bind();
}
const readPorts = root => $$('.pgt tbody tr', root).map(tr => ({
  count: +$('[data-f=count]', tr).value || 0, kind: $('[data-f=kind]', tr).value, speed: $('[data-f=speed]', tr).value.trim(),
  label: $('[data-f=label]', tr).value.trim(), poe: $('[data-f=poe]', tr).checked,
})).filter(g => g.count > 0);
const portCount = groups => (groups || []).reduce((n, g) => n + (+g.count || 0), 0);

/* ---------------------------------------------------------------- Geräte */
async function tabDevices(ctx) {
  await meta(ctx.pid);
  const [{ devices: all }, { locations }] = await Promise.all([api('GET', `/api/profiles/${ctx.pid}/devices`), api('GET', `/api/profiles/${ctx.pid}/locations`)]);
  const devices = all.filter(d => d.status === 'confirmed');
  const inboxN = all.filter(d => d.status === 'discovered').length;
  const f = tabDevices.filter[ctx.pid] || (tabDevices.filter[ctx.pid] = { q: '', type: '', loc: '' });
  ctx.el.innerHTML = `<div class="toolbar">
      <input type="search" id="q" placeholder="${t('Suchen: Name, IP, MAC, Notiz …')}" value="${h(f.q)}">
      <select id="ft"><option value="">${t('Alle Typen')}</option>${META.types.filter(x => devices.some(d => d.type === x.key)).map(x => `<option value="${x.key}" ${f.type === x.key ? 'selected' : ''}>${h(x.name)}</option>`).join('')}</select>
      <select id="fl"><option value="">${t('Alle Standorte')}</option>${locations.map(l => `<option value="${l.id}" ${String(f.loc) === String(l.id) ? 'selected' : ''}>${h(l.path)}</option>`).join('')}</select>
      <span class="grow"></span><span class="muted" id="cnt"></span>
      ${ctx.canEdit ? `<button class="pri" id="add">${t('+ Gerät')}</button>` : ''}</div><div id="list"></div>`;
  const cols = [
    { k: 'online', label: '', cls: 'dotcol', val: d => d.online == null ? 2 : d.online ? 0 : 1, html: onlineDot },
    { k: 'name', label: t('Name'), val: d => devName(d), html: d => `<b>${h(devName(d))}</b>${d.hostname && d.hostname.toLowerCase() !== d.name.toLowerCase() ? `<small class="muted block mono">${h(d.hostname)}</small>` : ''}` },
    { k: 'type', label: t('Typ'), val: d => typeName(d.type), html: d => h(typeName(d.type)) },
    { k: 'model', label: t('Hersteller / Modell'), val: d => `${d.manufacturer} ${d.model}`, html: d => h(`${d.manufacturer} ${d.model}`.trim()) },
    { k: 'ip', label: t('IP'), cls: 'mono', val: d => d.ips.length ? ipNum(d.ips[0].address) : 1e13, html: d => d.ips.map(i => h(i.address)).join('<br>') },
    { k: 'mac', label: t('MAC'), cls: 'mono' },
    { k: 'location', label: t('Standort') },
    { k: 'uplink', label: t('Anschluss'), val: d => uplinkText(d.uplink), html: d => d.uplink ? `${h(uplinkText(d.uplink))} <span class="badge">${t(MEDIUM_SHORT[d.uplink.medium])}</span>` : '' },
    { k: 'ports', label: t('Ports'), cls: 'mono', val: d => d.ports_total ? d.ports_used / d.ports_total : -1, html: d => d.ports_total ? `${d.ports_used}/${d.ports_total}` : (d.children ? `<span title="${t('verbundene Geräte')}">↳ ${d.children}</span>` : '') },
  ];
  const draw = () => {
    const q = f.q.trim().toLowerCase();
    const rows = devices.filter(d => (!f.type || d.type === f.type) && (!f.loc || String(d.location_id) === String(f.loc))
      && (!q || [d.name, d.hostname, d.mac, d.manufacturer, d.model, typeName(d.type), d.notes, d.location, ...d.tags, ...d.ips.map(i => i.address)].join(' ').toLowerCase().includes(q)));
    $('#cnt').textContent = rows.length === devices.length ? t('{n} Geräte', { n: devices.length }) : t('{n} von {m} Geräten', { n: rows.length, m: devices.length });
    sortTable($('#list'), cols, rows, {
      key: 'dev', initial: { k: 'name', dir: 1 }, onRow: d => deviceDialog(ctx, d.id),
      empty: devices.length ? t('Kein Gerät passt zum Filter.') : inboxN
        ? t('Noch keine bestätigten Geräte. Im Posteingang warten {n} gefundene Geräte.', { n: inboxN }) + ` <a href="#/p/${ctx.pid}/posteingang">${t('Zum Posteingang')}</a>`
        : t('Noch keine Geräte. Lass das Netz scannen oder lege das erste Gerät von Hand an.') + ` <a href="#/p/${ctx.pid}/netzscan">${t('Netz scannen')}</a>`,
    });
  };
  $('#q').oninput = e => { f.q = e.target.value; draw(); };
  $('#ft').onchange = e => { f.type = e.target.value; draw(); };
  $('#fl').onchange = e => { f.loc = e.target.value; draw(); };
  const add = $('#add');
  if (add) add.onclick = () => deviceDialog(ctx, null);
  draw();
  if (ctx.sub && STATE.fresh && /^\d+$/.test(ctx.sub)) {
    STATE.fresh = false;
    if (all.some(d => d.id === +ctx.sub)) deviceDialog(ctx, +ctx.sub); else toast(t('Gerät nicht gefunden'), true);
  }
}
tabDevices.filter = {};

async function deviceDialog(ctx, did) {
  const P = `/api/profiles/${ctx.pid}`;
  await meta(ctx.pid);  // Gerätetypen und Auswahllisten (nicht jeder Reiter lädt sie vorher)
  const [{ devices }, { locations }, { models }, d] = await Promise.all([
    api('GET', `${P}/devices`), api('GET', `${P}/locations`), api('GET', '/api/catalog'), did ? api('GET', `${P}/devices/${did}`) : Promise.resolve(null)]);
  const dis = ctx.canEdit ? '' : 'disabled';
  const v = d || { name: '', type: 'other', ips: [{ address: '', kind: 'static' }], uplink: null, port_groups: [], tags: [] };
  const up = v.uplink || {};
  const others = devices.filter(x => x.id !== did && x.status === 'confirmed').sort((a, b) => cmp(a.name, b.name));
  const byMan = {};
  models.forEach(m => (byMan[m.manufacturer] = byMan[m.manufacturer] || []).push(m));
  const ipRow = ip => `<div class="iprow"><input data-ip value="${h(ip.address)}" placeholder="192.168.178.10" ${dis}>
      <select data-ipk ${dis}>${Object.keys(IP_KIND).map(k => `<option value="${k}" ${k === (ip.kind || 'static') ? 'selected' : ''}>${t(IP_KIND[k])}</option>`).join('')}</select>
      ${dis ? '' : `<button type="button" class="sm" data-rmip title="${t('Entfernen')}">×</button>`}</div>`;
  const html = `
    ${did && ctx.canEdit ? `<div class="dlg-actions"><button type="button" class="sm danger" data-del>${t('Gerät löschen')}</button></div>` : ''}
    ${d && (d.ident_full || d.seen || d.dhcp || d.lease) ? identBox(d, ctx.canEdit) : ''}
    ${d?.forwards?.length ? `<div class="hint-box small pf-dev"><b>${t('Aus dem Internet erreichbar')}</b> · <a href="#/p/${ctx.pid}/portfreigaben" data-pfgo>${t('Portfreigaben')}</a>
      <ul>${d.forwards.map(x => `<li class="${x.enabled ? '' : 'muted'}"><span class="mono">${h(x.proto)} ${h(x.ext || t('alle'))}${x.port && x.port !== x.ext ? ' → ' + h(x.port) : ''}</span>
        ${x.kind === 'upnp' ? ' · UPnP' : ''}${x.desc ? ' · ' + h(x.desc) : ''} · ${h(x.source)}${x.new ? ` <span class="badge warn">${t('neu')}</span>` : ''}${x.enabled ? '' : ` <span class="badge">${t('aus')}</span>`}
        ${riskyOf(x.ext).map(r => ` <span class="badge risk">⚠ ${h(t(r))}</span>`).join('')}${x.note ? `<div class="muted">${h(x.note)}</div>` : ''}</li>`).join('')}</ul></div>` : ''}
    <div class="grid2">
      <div><label>${t('Name')}</label><input name="name" required maxlength="120" value="${h(v.name)}" ${dis}></div>
      <div><label>${t('Typ')}</label><select name="type" ${dis}>${META.types.map(x => `<option value="${x.key}" ${x.key === v.type ? 'selected' : ''}>${h(x.name)}</option>`).join('')}</select></div>
      <div class="span2"><label>${t('Katalogmodell')}</label><select name="model_id" ${dis}><option value="">${t('– kein Katalogmodell –')}</option>
        ${Object.keys(byMan).sort(cmp).map(man => `<optgroup label="${h(man)}">${byMan[man].map(m => `<option value="${m.id}" ${m.id === v.model_id ? 'selected' : ''}>${h(m.model)}${m.port_summary ? ' · ' + h(m.port_summary) : ''}</option>`).join('')}</optgroup>`).join('')}</select></div>
      <div><label>${t('Hersteller')}</label><input name="manufacturer" maxlength="80" value="${h(v.manufacturer || '')}" ${dis}></div>
      <div><label>${t('Modell')}</label><input name="model" maxlength="120" value="${h(v.model || '')}" ${dis}></div>
      <div class="span2"><label>${t('Software / Betriebssystem')}</label><input name="software" maxlength="120" value="${h(v.software || '')}" placeholder="${h(t('z. B. Proxmox VE 9, Windows 11, Debian 13, FRITZ!OS 8 – Hersteller und Modell meinen die Hardware'))}" ${dis}></div>
      <div><label>${t('Standort')}</label><select name="location_id" ${dis}><option value="">–</option>${locations.map(l => `<option value="${l.id}" ${l.id === v.location_id ? 'selected' : ''}>${h(l.path)}</option>`).join('')}</select></div>
      <div><label>${t('Hostname')}</label><input name="hostname" maxlength="120" value="${h(v.hostname || '')}" ${dis}></div>
    </div>
    <h4>${t('Netzwerk')}</h4>
    <div class="grid2">
      <div><label>${t('MAC-Adresse')}</label><input name="mac" class="mono" value="${h(v.mac || '')}" placeholder="AA:BB:CC:DD:EE:FF" ${dis}></div>
      <div><label>${t('IP-Adressen')}</label><div id="ips">${(v.ips.length ? v.ips : [{ address: '', kind: 'static' }]).map(ipRow).join('')}</div>
        ${dis ? '' : `<button type="button" class="sm" id="addip">${t('+ IP-Adresse')}</button>`}</div>
    </div>
    <h4>${t('Anschluss')}</h4>
    <div class="grid2">
      <div><label>${t('Verbindung')}</label><select name="medium" ${dis}><option value="">${t('– nicht verbunden –')}</option>${Object.keys(MEDIUM).map(k => `<option value="${k}" ${k === up.medium ? 'selected' : ''}>${t(MEDIUM[k])}</option>`).join('')}</select></div>
      <div><label id="uplbl">${t('Verbunden mit')}</label><select name="up_device" ${dis}><option value="">–</option>${others.map(o => `<option value="${o.id}" ${o.id === up.device_id ? 'selected' : ''}>${h(o.name)} (${h(typeName(o.type))})</option>`).join('')}</select></div>
      <div class="lanonly"><label>${t('Port an der Gegenstelle')}</label><select name="up_port" ${dis}><option value="">${t('– kein bestimmter Port –')}</option></select></div>
      <div class="lanonly"><label>${t('Eigener Port (bei Switches/Routern)')}</label><select name="local_port" ${dis}><option value="">${t('– Netzwerkschnittstelle des Geräts –')}</option>
        ${(v.ports || []).map(p => `<option value="${p.id}" ${p.id === up.local_port_id ? 'selected' : ''} ${p.peer && p.peer.direction === 'down' ? 'disabled' : ''}>${h(p.name)}${p.peer && p.peer.direction === 'down' ? ' – ' + t('belegt: {n}', { n: h(p.peer.device_name) }) : ''}</option>`).join('')}</select>
        ${!did ? `<small class="muted">${t('Eigene Ports lassen sich nach dem ersten Speichern wählen.')}</small>` : ''}</div>
      <div class="lanonly span2" id="lagbox"></div>
    </div>
    <h4>${t('Ports')} <small class="muted" id="pcount"></small></h4>
    <div id="pe">${portEditorHtml(netGroups(v.port_groups), dis)}</div>
    <p class="muted small">${t('Die Ports kommen aus dem Katalogmodell und lassen sich hier für dieses Gerät anpassen. Werden es weniger, entfallen die Verbindungen an den wegfallenden Ports.')}</p>
    <h4>${t('Notizen')}</h4>
    <textarea name="notes" rows="3" maxlength="5000" ${dis}>${h(v.notes || '')}</textarea>
    <label>${t('Tags (durch Komma getrennt)')}</label><input name="tags" value="${h((v.tags || []).join(', '))}" ${dis}>
    ${d && d.ports.length ? portTable(d) : ''}
    ${d && d.configs?.length ? configTable(d) : ''}
    ${d && d.smart ? '<div id="smartbox"></div>' : ''}
    ${d && d.dns ? `<h4>${t('DNS')} <small class="muted">· ${h(d.dns.source)}</small></h4><p class="small">${t('{q} Anfragen, davon {b} blockiert', { q: fmtInt(d.dns.queries), b: fmtInt(d.dns.blocked) })}${d.dns.pct != null ? ` (${d.dns.pct.toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE')} %)` : ''}
      ${d.dns.name ? ` · ${t('Name im DNS')}: <span class="mono">${h(d.dns.name)}</span>` : ''} <span class="muted">· ${h(t(d.dns.window || '24 h'))}</span></p>` : ''}
    ${d && d.ips?.length ? `<div id="svcbox">${servicesBox(d, ctx.canEdit)}</div><div id="iperfbox"></div>` : ''}
    ${d && ctx.isOwner ? '<div id="actbox"></div>' : ''}
    ${d && d.status === 'confirmed' ? `<div class="row between qr-row"><span class="muted small">${t('Aufkleber mit QR-Code, der dieses Gerät in díktyo öffnet.')}</span><button type="button" class="sm" data-qrlabel>${QR_ICON} ${t('QR-Etikett')}</button></div><div id="watchbox"></div>` : ''}
    ${d ? '<div id="cablebox"></div>' : ''}
    ${d ? '<div id="healthbox"></div>' : ''}
    ${d && d.status === 'confirmed' ? '<div id="checkbox"></div>' : ''}
    ${d && d.connected.length ? `<h4>${t('Verbundene Geräte')} (${d.connected.length})</h4><div class="table-wrap"><table class="compact"><thead><tr><th>${t('Name')}</th><th>${t('Verbindung')}</th><th>${t('IP')}</th><th>${t('MAC')}</th></tr></thead><tbody>
      ${d.connected.map(k => `<tr><td>${h(k.name)}</td><td>${t(MEDIUM_SHORT[k.medium])}${k.port_name ? ' · ' + t('Port') + ' ' + h(k.port_name) : ''}</td><td class="mono">${h(k.ip)}</td><td class="mono">${h(k.mac)}</td></tr>`).join('')}
      </tbody></table></div>` : ''}`;

  const discovered = d && d.status === 'discovered';
  const res = await dialog(did ? v.name : t('Neues Gerät'), html, {
    wide: true, ok: ctx.canEdit ? (discovered ? t('Übernehmen') : t('Speichern')) : null,
    onOpen: (f, close) => {
      const sel = n => $(`[name=${n}]`, f);
      const pc = () => { const n = portCount(readPorts($('#pe', f))); $('#pcount', f).textContent = n ? `(${n})` : ''; };
      bindPortEditor($('#pe', f), pc); pc();
      $$('[data-dl]', f).forEach(a => { a.href = `${P}/configs/${a.dataset.dl}/download`; a.setAttribute('download', ''); });
      $$('[data-dltxt]', f).forEach(a => { a.href = `${P}/configs/${a.dataset.dltxt}/download?text=1`; a.setAttribute('download', ''); });
      $$('[data-diff]', f).forEach(b => b.onclick = () => showDiff(ctx.pid, b.dataset.diff, b.dataset.prev));
      if (d && $('#svcbox', f)) bindServices(ctx, d, $('#svcbox', f));
      const di = $('[data-dismiss-ident]', f);
      if (di) di.onclick = async () => {
        try { await api('POST', `${P}/devices/${d.id}/ident/dismiss`, {}); di.closest('.row.between').nextElementSibling?.remove(); di.closest('.row.between').remove(); toast(t('Vermutung ausgeblendet')); }
        catch (e) { toast(e.message, true); }
      };
      if (d && $('#iperfbox', f)) iperfBox(ctx, d, $('#iperfbox', f));
      if (d && $('#smartbox', f)) smartBox(ctx, d, $('#smartbox', f));
      if (d && $('#actbox', f)) actionsBox(ctx, d.id, $('#actbox', f));
      if (d && $('#watchbox', f)) watchBox(ctx, d.id, $('#watchbox', f));
      if (d && $('#cablebox', f)) cableBox(ctx, d.id, $('#cablebox', f));
      const ql = $('[data-qrlabel]', f);
      if (ql) ql.onclick = () => openLabels(ctx.pid, [d.id], labelPrefs());
      if (d && $('#healthbox', f)) deviceHealth(ctx, d.id, $('#healthbox', f));
      if (d && $('#checkbox', f)) deviceChecks(ctx, d.id, $('#checkbox', f));
      const bindIps = () => $$('[data-rmip]', f).forEach(b => b.onclick = () => b.closest('.iprow').remove());
      bindIps();
      const addip = $('#addip', f);
      if (addip) addip.onclick = () => { $('#ips', f).insertAdjacentHTML('beforeend', ipRow({ address: '', kind: 'static' })); bindIps(); $('#ips .iprow:last-child input', f).focus(); };
      // Modell ohne Netzwerkbuchse, aber mit WLAN: „LAN ohne Port“ ist dann sicher WLAN
      const wifiOnly = m => m && !(m.ports || []).some(g => +g.count > 0) && !!m.wifi;
      const toWlan = () => {
        const m = models.find(x => String(x.id) === sel('model_id').value);
        if (wifiOnly(m) && sel('medium').value === 'lan' && !sel('up_port').value) { sel('medium').value = 'wlan'; sel('medium').dispatchEvent(new Event('change')); }
      };
      sel('model_id').onchange = () => {
        const m = models.find(x => String(x.id) === sel('model_id').value);
        if (!m) return;
        sel('manufacturer').value = m.manufacturer; sel('model').value = m.model; sel('type').value = m.type;
        $('#pe', f).innerHTML = portEditorHtml(netGroups(m.ports), dis); bindPortEditor($('#pe', f), pc); pc();
        if (!sel('name').value.trim()) sel('name').value = m.model;
        toWlan();
      };
      setTimeout(toWlan, 0);
      let tports = [], lagFirst = true;
      const lagRows = () => $$('.lagrow', f).map(r => ({ port_id: +$('[data-lagp]', r).value || null, local_port_id: +$('[data-lagl]', r).value || null }));
      const lagHtml = (rows, mode, on) => {
        const ropt = sel_ => `<option value="">${t('– Port wählen –')}</option>` + tports.map(p => {
          const busy = p.peer && p.peer.device_id !== did;
          return `<option value="${p.id}" ${p.id === sel_ ? 'selected' : ''} ${busy ? 'disabled' : ''}>${h(p.name)} (${h(p.kind.toUpperCase())} ${h(p.speed)})${busy ? ' – ' + t('belegt: {n}', { n: h(p.peer.device_name) }) : ''}</option>`; }).join('');
        const lopt = sel_ => `<option value="">${t('– Netzwerkschnittstelle des Geräts –')}</option>` + (v.ports || []).map(p => {
          const busy = p.peer && p.peer.direction === 'down';
          return `<option value="${p.id}" ${p.id === sel_ ? 'selected' : ''} ${busy ? 'disabled' : ''}>${h(p.name)}${busy ? ' – ' + t('belegt: {n}', { n: h(p.peer.device_name) }) : ''}</option>`; }).join('');
        return `<label class="chk"><input type="checkbox" id="lagon" ${on ? 'checked' : ''} ${dis}> ${t('Link Aggregation – mehrere Leitungen zu einer Verbindung bündeln')}</label>
          <div id="lagbody" style="${on ? '' : 'display:none'}">
            <div class="row" style="gap:8px;margin:6px 0"><label class="small" style="margin:0">${t('Verfahren')}</label>
              <select id="lagmode" style="width:auto" ${dis}><option value="lacp" ${mode !== 'static' ? 'selected' : ''}>${t('LACP (802.3ad, dynamisch)')}</option><option value="static" ${mode === 'static' ? 'selected' : ''}>${t('statisch')}</option></select></div>
            <p class="muted small" style="margin:2px 0 6px">${t('Leitung 1 sind die Ports oben. Hier die weiteren Leitungen eintragen:')}</p>
            ${rows.map((m, i) => `<div class="grid2 lagrow" style="align-items:end"><div><label>${t('Leitung {n}: Port an der Gegenstelle', { n: i + 2 })}</label><select data-lagp ${dis}>${ropt(m.port_id)}</select></div>
              <div class="row" style="gap:6px"><div class="grow"><label>${t('Eigener Port')}</label><select data-lagl ${dis}>${lopt(m.local_port_id)}</select></div>
              ${dis ? '' : `<button type="button" class="sm" data-lagrm="${i}" title="${t('Entfernen')}">×</button>`}</div></div>`).join('')}
            ${dis ? '' : `<button type="button" class="sm" id="lagadd">${t('+ Leitung')}</button>`}
            <p class="muted small">${t('Wichtig: Das Bündel erst an beiden Enden einrichten (Router und Switch, gleiche Ports, gleiches Verfahren), dann die zweite Leitung stecken – sonst entsteht eine Schleife, die das Netz lahmlegen kann. díktyo dokumentiert das Bündel, es stellt an den Geräten nichts um.')}</p></div>`;
      };
      const renderLag = (rows, mode, on) => {
        const box = $('#lagbox', f);
        box.innerHTML = lagHtml(rows, mode, on);
        $('#lagon', box)?.addEventListener('change', e => renderLag(lagRows().length ? lagRows() : [{}], $('#lagmode', box).value, e.target.checked));
        $('#lagadd', box)?.addEventListener('click', () => renderLag([...lagRows(), {}], $('#lagmode', box).value, true));
        $$('[data-lagrm]', box).forEach(b => b.onclick = () => { const r = lagRows(); r.splice(+b.dataset.lagrm, 1); renderLag(r, $('#lagmode', box).value, r.length > 0); });
      };
      renderLag((up.lag || []).length ? up.lag : [{}], up.lag_mode, (up.lag || []).length > 0);
      const loadPorts = async () => {
        const target = sel('up_device').value, ps = sel('up_port');
        ps.innerHTML = `<option value="">${t('– kein bestimmter Port –')}</option>`;
        if (!target) { tports = []; return; }
        const { ports } = await api('GET', `${P}/devices/${target}/ports`);
        tports = ports;
        const keep = $('#lagon', f) ? { rows: lagRows(), mode: $('#lagmode', f).value, on: $('#lagon', f).checked } : null;
        if (keep) renderLag(lagFirst && +target === up.device_id && (up.lag || []).length ? up.lag : +target === up.device_id || !keep.on ? keep.rows : [{}], keep.mode, keep.on);
        lagFirst = false;  // beim ersten Laden die gespeicherten Leitungen nehmen (vorher gab es noch keine Port-Liste)
        ps.innerHTML += ports.map(p => {
          const mine = p.peer && p.peer.device_id === did, busy = p.peer && !mine;
          return `<option value="${p.id}" ${p.id === up.port_id ? 'selected' : ''} ${busy ? 'disabled' : ''}>${h(p.name)} (${h(p.kind.toUpperCase())} ${h(p.speed)})${busy ? ' – ' + t('belegt: {n}', { n: h(p.peer.device_name) }) : ''}</option>`;
        }).join('');
      };
      const medium = () => {
        const m = sel('medium').value;
        $$('.lanonly', f).forEach(x => x.style.display = m === 'lan' ? '' : 'none');
        sel('up_device').disabled = !!dis || !m;
        $('#uplbl', f).textContent = m === 'virtual' ? t('Läuft auf (Host)') : m === 'wlan' || m === 'mesh' ? t('Verbunden mit (Access Point / Mesh-Knoten)') : t('Verbunden mit');
      };
      sel('medium').onchange = medium; sel('up_device').onchange = loadPorts;
      medium(); loadPorts();
      const del = $('[data-del]', f);
      if (del) del.onclick = async () => {
        close(null);
        if (!await confirmDlg(t('Gerät löschen'), t('„{n}“ mit allen Ports und Verbindungen löschen?', { n: h(v.name) }), t('Löschen'))) return;
        try { await api('DELETE', `${P}/devices/${did}`); toast(t('Gerät gelöscht')); ctx.reload(); } catch (e) { toast(e.message, true); }
      };
    },
    onOk: f => {
      const x = fd(f);
      const body = {
        name: x.name, type: x.type, model_id: x.model_id ? +x.model_id : null, manufacturer: x.manufacturer, model: x.model,
        location_id: x.location_id ? +x.location_id : null, hostname: x.hostname, mac: x.mac, notes: x.notes, tags: x.tags, software: x.software,
        ips: $$('.iprow', f).map(r => ({ address: $('[data-ip]', r).value.trim(), kind: $('[data-ipk]', r).value })).filter(i => i.address),
        ports: readPorts($('#pe', f)),
        uplink: x.medium && x.up_device ? { medium: x.medium, device_id: +x.up_device, port_id: x.medium === 'lan' && x.up_port ? +x.up_port : null,
          local_port_id: x.medium === 'lan' && x.local_port ? +x.local_port : null } : null,
      };
      if (body.uplink && x.medium === 'lan' && $('#lagon', f)) {  // Link Aggregation: immer mitschicken (leer = Bündel auflösen)
        const on = $('#lagon', f).checked;
        body.uplink.lag = { mode: $('#lagmode', f).value, members: on ? lagRows().filter(m => m.port_id || m.local_port_id) : [] };
      }
      if (discovered) body.status = 'confirmed';
      return did ? api('PUT', `${P}/devices/${did}`, body) : api('POST', `${P}/devices`, body);
    },
  });
  if (res) { toast(t('gespeichert')); ctx.reload(); }
}

/* Dienste-Scan (nmap) auf Knopfdruck */
function servicesBox(d, canEdit, job) {
  const s = d.services_scan, rows = Object.entries(s?.hosts || {}).flatMap(([ip, x]) => x.ports.map(p => ({ ip, ...p })));
  const multi = Object.keys(s?.hosts || {}).length > 1;
  const osName = Object.values(s?.hosts || {}).map(x => x.os).find(Boolean);
  const certInfo = c => c ? `<div class="muted small">${t('Zertifikat')}: ${h(c.subject || '?')}${c.issuer ? ' · ' + h(c.issuer) : ''}${c.not_after ? ` · ${t('gültig bis')} ${h(c.not_after.slice(0, 10))}` : ''}</div>` : '';
  return `<h4>${t('Dienste (nmap)')}${s ? ` <span class="muted small">· ${t('Stand {d}', { d: h(fmtDate(s.ts)) })} · ${h(t(DEPTH_NAME[s.depth] || s.depth))}</span>` : ''}</h4>
    ${s ? (rows.length ? `<div class="table-wrap"><table class="compact"><thead><tr>${multi ? `<th>${t('IP')}</th>` : ''}<th>${t('Port')}</th><th>${t('Dienst')}</th><th>${t('Produkt / Version')}</th></tr></thead><tbody>
      ${rows.map(p => `<tr>${multi ? `<td class="mono small">${h(p.ip)}</td>` : ''}<td class="mono">${p.port}/${h(p.proto)}</td>
        <td>${p.web ? `<a href="${p.web}://${h(p.ip)}:${p.port}/" target="_blank" rel="noopener">${h(p.name || p.web)}</a>` : h(p.name)}${p.tls ? ' <span class="badge">TLS</span>' : ''}</td>
        <td class="small">${h([p.product, p.version, p.extra && `(${p.extra})`].filter(Boolean).join(' '))}${p.title ? `<div class="muted small">„${h(p.title)}“</div>` : ''}${certInfo(p.cert)}</td></tr>`).join('')}
      </tbody></table></div>` : `<p class="muted small">${t('Keine offenen TCP-Ports gefunden.')}</p>`)
      + (osName ? `<p class="muted small">${t('Betriebssystem (Vermutung)')}: ${h(osName)}</p>` : '') : `<p class="muted small">${t('Noch nicht geprüft. Der Scan zeigt offene Ports mit Dienst und Version, Titel von Webseiten und TLS-Zertifikate.')}</p>`}
    ${canEdit ? `<div class="row svc-run">${job ? `<span class="muted small" data-svcst>${t('Scan läuft …')}</span><progress max="100" value="${job.progress || 0}"></progress>`
      : `<select data-depth>${Object.entries(DEPTH_NAME).map(([k, v]) => `<option value="${k}" ${k === (s?.depth || 'standard') ? 'selected' : ''}>${t(v)}</option>`).join('')}</select>
         <button type="button" class="sm" data-svcscan>${t('Dienste prüfen')}</button>`}</div>` : ''}`;
}
const DEPTH_NAME = { quick: 'Schnell (100 Ports)', standard: 'Standard (1000 Ports)', full: 'Alle 65535 Ports (langsam)' };

function bindServices(ctx, d, box) {
  const P = `/api/profiles/${ctx.pid}`;
  const poll = async jid => {
    while (document.body.contains(box)) {
      let j;
      try { j = await api('GET', `/api/jobs/${jid}`); } catch { return; }
      if (j.status === 'done' || j.status === 'error') {
        if (j.status === 'error') toast(j.message, true);
        const fresh = await api('GET', `${P}/devices/${d.id}`);
        Object.assign(d, { services_scan: fresh.services_scan });
        box.innerHTML = servicesBox(d, ctx.canEdit); wire(); return;
      }
      box.innerHTML = servicesBox(d, ctx.canEdit, j);
      const st = $('[data-svcst]', box);
      if (st) st.textContent = j.status === 'queued' ? t('Wartet auf den Hintergrunddienst …') : `${t(j.message || 'Scan läuft …')} · ${j.progress}%`;
      await new Promise(r => setTimeout(r, 2000));
    }
  };
  const wire = () => {
    const b = $('[data-svcscan]', box);
    if (b) b.onclick = async () => {
      b.disabled = true;
      try {
        const r = await api('POST', `${P}/devices/${d.id}/services-scan`, { depth: $('[data-depth]', box).value });
        if (r.nmap === false) toast(t('nmap ist im Hintergrunddienst nicht installiert.'), true);
        poll(r.job.id);
      } catch (e) { toast(e.message, true); b.disabled = false; }
    };
  };
  wire();
  if (d.services_job) poll(d.services_job);
}

function configTable(d) {
  return `<h4>${t('Konfigurations-Backups')} (${d.configs.length})</h4><div class="table-wrap"><table class="compact"><tbody>
    ${d.configs.map(x => `<tr data-cfg="${x.id}"><td class="mono small">${h(fmtDate(x.created))}</td><td class="mono small">${h(x.filename)}</td>
      <td class="mono small">${Math.max(1, Math.round(x.size / 1024))} KB</td>
      <td class="act"><a class="btn sm" href="/api/profiles/${d.profile_id || ''}" data-dl="${x.id}">${t('Herunterladen')}</a>
        ${x.readable && !x.is_text ? `<a class="btn sm" href="#" data-dltxt="${x.id}" title="${h(t('Entschlüsselt als Text, Passwörter und Schlüssel maskiert'))}">${t('als Text')}</a>` : ''}
        ${x.prev_id ? `<button type="button" class="sm" data-diff="${x.id}" data-prev="${x.prev_id}">${t('Änderungen')}</button>` : ''}</td></tr>`).join('')}
  </tbody></table></div>
  <p class="muted small">${t('Gesichert werden die Konfigurationen der Geräte, die über eine Integration angebunden sind (FRITZ!Box, ASUS, Switch per SSH). Die Dateien liegen verschlüsselt in díktyo; „Änderungen“ vergleicht Text-Konfigurationen mit dem vorherigen Stand.')}</p>`;
}

async function showDiff(pid, id, prev) {
  try {
    const r = await api('GET', `/api/profiles/${pid}/configs/${id}/diff?other=${prev}`);
    await dialog(t('Änderungen'), `<p class="muted small">${h(r.old)} → ${h(r.new)} · ${t('{n} Zeilen geändert', { n: r.changed })}</p>
      <pre class="diff">${r.lines.map(l => `<span class="${l.startsWith('+') && !l.startsWith('+++') ? 'add' : l.startsWith('-') && !l.startsWith('---') ? 'del' : l.startsWith('@@') ? 'hunk' : ''}">${h(l)}</span>`).join('\n') || t('Keine Unterschiede.')}</pre>`, { ok: null, wide: true });
  } catch (e) { toast(e.message, true); }
}

function portTable(d) {
  const live = d.ports.some(p => p.live);
  return `<h4>${t('Portbelegung')}${live ? ` <small class="muted">· ${t('Status per SNMP')}</small>` : ''}</h4><div class="table-wrap"><table class="compact"><thead><tr>${live ? '<th></th>' : ''}<th>${t('Port')}</th><th>${t('Art')}</th><th>${t('Verbunden mit')}</th><th>${t('IP')}</th><th>${t('MAC')}</th>
    ${live ? `<th>${t('Link')}</th><th>↓ / ↑</th><th>${t('gelernt')}</th>` : ''}</tr></thead><tbody>
    ${d.ports.map(p => `<tr>${live ? `<td>${p.live ? `<span class="dot ${p.live.oper === 'up' ? 'on' : 'off'}"></span>` : ''}</td>` : ''}<td>${h(p.name)}</td><td class="mono">${h(p.kind.toUpperCase())} ${h(p.speed)}${p.poe ? ' PoE' : ''}</td>
      <td>${p.peer ? `${h(p.peer.device_name)}${p.peer.direction === 'up' ? ` <span class="badge">${t('Uplink')}</span>` : ''}${p.peer.lag ? ` <span class="badge" title="${h(t('Teil einer Link Aggregation (mehrere Leitungen gebündelt)'))}">LAG</span>` : ''}` : p.live?.lldp ? `<span class="muted">LLDP: ${h(p.live.lldp.name)}</span>` : '<span class="muted">–</span>'}</td>
      <td class="mono">${h(p.peer?.ip || '')}</td><td class="mono">${h(p.peer?.mac || '')}</td>
      ${live ? `<td class="mono small">${p.live && p.live.oper === 'up' ? (p.live.speed >= 1000 ? p.live.speed / 1000 + 'G' : p.live.speed + 'M') : ''}</td>
        <td class="mono small">${p.live && p.live.in_bps != null ? fmtBps(p.live.in_bps) + ' / ' + fmtBps(p.live.out_bps) : ''}</td>
        <td class="mono small" title="${t('MAC-Adressen, die der Switch an diesem Port gelernt hat')}">${p.live?.macs || ''}</td>` : ''}</tr>`).join('')}
  </tbody></table></div>`;
}

function identBox(d, canEdit = false) {
  const i = d.ident_full, s = d.seen || {};
  const rows = [
    [t('Hersteller (MAC)'), s.vendor], [t('DNS-Name'), s.hostname], [t('NetBIOS'), s.netbios], [t('mDNS'), (s.mdns_names || []).join(', ')],
    [t('mDNS-Dienste'), (s.mdns_services || []).join(', ')], [t('UPnP'), [s.ssdp_name, s.ssdp_model].filter(Boolean).join(' · ')],
    [t('Weboberfläche'), [s.http_title, s.http_server].filter(Boolean).join(' · ')], [t('Offene Ports'), (s.ports || []).join(', ')],
    [t('Dienste'), Object.entries(s.services || {}).map(([p, v]) => `${p}: ${v}`).join(' · ')], [t('Betriebssystem'), s.os],
  ].filter(r => r[1]);
  return `<div class="identbox">
    ${i && identLabel(i) ? `<div class="row between"><div class="row"><b>${t('Erkannt als')}: ${h(identLabel(i))}</b> ${confBar(i.confidence || 0)}</div>
      ${canEdit ? `<button type="button" class="sm link" data-dismiss-ident title="${h(t('Diese Vermutung ausblenden – sie erscheint erst wieder, wenn der Scan etwas anderes erkennt.'))}">${t('Vermutung verwerfen')}</button>` : ''}</div>
      <div class="reasons">${reasonsHtml(i)}</div>` : ''}
    <div class="row small muted" style="margin-top:6px">${onlineDot(d)} ${d.online ? t('online') : d.online === 0 ? t('offline') : t('noch nicht geprüft')}${d.last_seen ? ' · ' + t('zuletzt gesehen') + ' ' + h(fmtDate(d.last_seen)) : ''}
      ${d.events && d.events.length > 1 ? ' · ' + t('Wechsel') + ': ' + d.events.slice(0, 5).map(e => `<span class="${e.online ? 'okc' : 'offc'}">${e.online ? '▲' : '▼'} ${h(fmtDate(e.ts))}</span>`).join(' ') : ''}</div>
    ${d.lease ? `<p class="small muted" style="margin:6px 0 0">${t('DHCP-Lease laut {s}', { s: h(d.lease.source) })}: <span class="mono">${h(d.lease.ip)}</span>${d.lease.hostname ? ' · ' + h(d.lease.hostname) : ''} · ${d.lease.expires ? t('läuft ab {d}', { d: h(fmtDate(new Date(d.lease.expires * 1000).toISOString())) }) : t('unbegrenzt')}</p>` : ''}
    ${d.dhcp ? `<details><summary>${t('DHCP-Anfrage (passiv mitgelesen)')}${d.dhcp.os ? ': ' + h(t(d.dhcp.os)) : ''}</summary><table class="compact kvt">
      ${[[t('Betriebssystem (Schätzung)'), d.dhcp.os ? `${t(d.dhcp.os)} (${d.dhcp.confidence} %)` : t('unbekannt')], [t('Herstellerkennung (Option 60)'), d.dhcp.vendor],
        [t('Hostname (Option 12)'), d.dhcp.hostname], [t('Erfragte Optionen (Option 55)'), d.dhcp.prl], [t('Zuletzt'), d.dhcp.last ? fmtDate(d.dhcp.last) + ' · ' + d.dhcp.msg.toUpperCase() : '']]
        .filter(r => r[1]).map(([k, v]) => `<tr><th>${h(k)}</th><td class="mono small">${h(v)}</td></tr>`).join('')}</table></details>` : ''}
    ${rows.length ? `<details><summary>${t('Beobachtet beim letzten Scan')}</summary><table class="compact kvt">${rows.map(([k, v]) => `<tr><th>${h(k)}</th><td>${h(v)}</td></tr>`).join('')}</table></details>` : ''}
  </div>`;
}

/* ---------------------------------------------------------------- IPAM */
function conflictText(c) {
  const devs = c.devices ? c.devices.map(h).join(', ') : '';
  switch (c.code) {
    case 'dup_ip': return t('IP {ip} ist mehrfach vergeben: {d}', { ip: h(c.ip), d: devs });
    case 'dup_mac': return t('MAC {mac} ist mehrfach eingetragen: {d}', { mac: h(c.mac), d: devs });
    case 'live_ip': return t('IP-Konflikt im Netz: {ip} wird gerade von mehreren Geräten benutzt – {d}', { ip: h(c.ip), d: c.parties.map(p => `${h(p.device || t('unbekanntes Gerät'))} (${h(p.mac)})`).join(' ↔ ') });
    case 'live_mac': return t('MAC {mac} ({d}) ist gerade mit mehreren IPs im selben Netz aktiv: {ips} – geklonte VM oder Gerät?', { mac: h(c.mac), d: h(c.device || t('unbekanntes Gerät')), ips: h(c.ips.join(', ')) });
    case 'in_dhcp': return t('{d}: statische IP {ip} liegt im DHCP-Bereich von {s}', { d: h(c.device), ip: h(c.ip), s: h(c.subnet) });
    case 'outside': return t('{d}: IP {ip} liegt in keinem eingetragenen Subnetz', { d: h(c.device), ip: h(c.ip) });
    case 'overlap': return t('Subnetze überschneiden sich: {a} und {b}', { a: h(c.a), b: h(c.b) });
    default: return h(c.code);
  }
}

async function tabIpam(ctx) {
  const P = `/api/profiles/${ctx.pid}`;
  const [{ subnets: allSubnets, conflicts }, { vlans: allVlans }] = await Promise.all([api('GET', `${P}/subnets`), api('GET', `${P}/vlans`)]);
  // Geplantes gehört in den VLAN-Plan: geplante VLANs und ihre (noch leeren) Subnetze erscheinen erst, wenn der Plan umgesetzt ist.
  // Belegte Subnetze gibt es wirklich – sie bleiben, nur ohne die geplante VLAN-Zuordnung.
  const vlans = allVlans.filter(v => !v.planned);
  const subnets = allSubnets.filter(s => !(s.vlan_planned && !s.used)).map(s => s.vlan_planned ? { ...s, vid: null, vlan_name: '' } : s);
  const hiddenV = allVlans.length - vlans.length, hiddenS = allSubnets.length - subnets.length;
  const open = conflicts.filter(c => !c.acked), acked = conflicts.filter(c => c.acked);
  const showAcked = tabIpam.showAcked;
  const item = c => `<li class="${c.level}${c.acked ? ' acked' : ''}" data-key="${h(c.key)}"><span>${conflictText(c)}</span>${ctx.canEdit ? `<button type="button" class="link sm" data-ack="${c.acked ? 0 : 1}" title="${c.acked ? t('wieder einblenden') : t('als gelesen markieren')}">${c.acked ? t('einblenden') : '✓ ' + t('gelesen')}</button>` : ''}</li>`;
  ctx.el.innerHTML = `
    ${open.length || acked.length ? `<div class="panel conflicts ${open.length ? '' : 'quiet'}"><div class="row between"><b>${t('Hinweise')} (${open.length})</b>
        <span class="row">${ctx.canEdit && open.length > 1 ? `<button type="button" class="sm" data-ackall>${t('alle als gelesen markieren')}</button>` : ''}
        ${acked.length ? `<button type="button" class="link sm" data-showacked>${showAcked ? t('gelesene ausblenden') : t('{n} gelesene anzeigen', { n: acked.length })}</button>` : ''}</span></div>
      ${open.length ? `<ul>${open.map(item).join('')}</ul>` : `<p class="muted small" style="margin:6px 0 0">${t('Keine offenen Hinweise.')}</p>`}
      ${showAcked && acked.length ? `<ul class="ackedlist">${acked.map(item).join('')}</ul>` : ''}</div>` : ''}
    <div class="row between"><h2>${t('Subnetze')}</h2>${ctx.canEdit ? `<button class="pri sm" id="addsn">${t('+ Subnetz')}</button>` : ''}</div>
    ${hiddenV || hiddenS ? `<p class="muted small" style="margin:0 0 8px">${t('Geplant und hier noch nicht angezeigt: {v} VLANs, {s} Subnetze – sie stehen im <a href="#/p/{pid}/vlanplan">VLAN-Plan</a> und erscheinen hier, sobald der Plan abgeschlossen ist.', { v: hiddenV, s: hiddenS, pid: ctx.pid })}</p>` : ''}
    <div id="sn"></div>
    <div class="row between"><h2>${t('VLANs')}</h2>${ctx.canEdit ? `<button class="pri sm" id="addvl">${t('+ VLAN')}</button>` : ''}</div><div id="vl"></div>`;
  sortTable($('#sn'), [
    { k: 'cidr', label: t('Netz'), cls: 'mono', val: s => ipNum(s.cidr.split('/')[0]) },
    { k: 'name', label: t('Name') },
    { k: 'vid', label: t('VLAN'), val: s => s.vid || 0, html: s => s.vid ? `${s.vid}${s.vlan_name ? ' · ' + h(s.vlan_name) : ''}` : '' },
    { k: 'gateway', label: t('Gateway'), cls: 'mono' },
    { k: 'dhcp', label: t('DHCP-Bereich'), cls: 'mono', val: s => ipNum(s.dhcp_start), html: s => s.dhcp_start ? `${h(s.dhcp_start)} – ${h(s.dhcp_end.split('.').pop())}` : '' },
    { k: 'used', label: t('Belegung'), val: s => s.used / s.size, html: s => `<div class="usage"><div class="meter"><i style="width:${Math.min(100, s.used / s.size * 100).toFixed(1)}%"></i></div><span class="mono">${s.used}/${s.size}</span></div>` },
  ], subnets, { key: 'sn', onRow: s => subnetDialog(ctx, s.id), empty: t('Noch kein Subnetz. Für dein Heimnetz zum Beispiel 192.168.178.0/24 mit Gateway 192.168.178.1.') });
  sortTable($('#vl'), [
    { k: 'vid', label: t('VLAN-ID'), cls: 'mono' }, { k: 'name', label: t('Name') },
    { k: 'subnets', label: t('Subnetze'), cls: 'mono', val: v => v.subnets.join(' '), html: v => v.subnets.map(h).join(', ') },
    { k: 'description', label: t('Beschreibung') },
  ], vlans, { key: 'vl', onRow: ctx.canEdit ? v => vlanDialog(ctx, v, vlans) : null, empty: t('Noch keine VLANs.') });
  const ack = async (keys, on) => { try { await api('POST', `${P}/hints/ack`, { keys, ack: on }); ctx.reload(); } catch (e) { toast(e.message, true); } };
  $$('[data-ack]', ctx.el).forEach(b => b.onclick = () => ack([b.closest('li').dataset.key], b.dataset.ack === '1'));
  const aa = $('[data-ackall]', ctx.el); if (aa) aa.onclick = () => ack(open.map(c => c.key), true);
  const sa = $('[data-showacked]', ctx.el); if (sa) sa.onclick = () => { tabIpam.showAcked = !tabIpam.showAcked; ctx.reload(); };
  const as = $('#addsn'); if (as) as.onclick = () => subnetForm(ctx, null, vlans);
  tabIpam.allVlans = allVlans;
  const av = $('#addvl'); if (av) av.onclick = () => vlanDialog(ctx, null, vlans);
}

async function subnetForm(ctx, s, vlans) {
  s = s || {};
  const keep = s.vlan_id && !vlans.some(v => v.id === s.vlan_id) ? (tabIpam.allVlans || []).find(v => v.id === s.vlan_id) : null;
  if (keep) vlans = [...vlans, { ...keep, name: `${keep.name} (${t('geplant')})` }];
  const r = await dialog(s.id ? t('Subnetz bearbeiten') : t('Neues Subnetz'), `<div class="grid2">
      <div><label>${t('Netz (CIDR)')}</label><input name="cidr" class="mono" required value="${h(s.cidr || '')}" placeholder="192.168.178.0/24"></div>
      <div><label>${t('Name')}</label><input name="name" value="${h(s.name || '')}" placeholder="${t('z. B. Heimnetz')}"></div>
      <div><label>${t('Gateway')}</label><input name="gateway" class="mono" value="${h(s.gateway || '')}" placeholder="192.168.178.1"></div>
      <div><label>${t('DNS (optional)')}</label><input name="dns" class="mono" value="${h(s.dns || '')}"></div>
      <div><label>${t('DHCP von')}</label><input name="dhcp_start" class="mono" value="${h(s.dhcp_start || '')}" placeholder="192.168.178.20"></div>
      <div><label>${t('DHCP bis')}</label><input name="dhcp_end" class="mono" value="${h(s.dhcp_end || '')}" placeholder="192.168.178.200"></div>
      <div><label>${t('VLAN')}</label><select name="vlan_id"><option value="">–</option>${vlans.map(v => `<option value="${v.id}" ${v.id === s.vlan_id ? 'selected' : ''}>${v.vid} ${h(v.name)}</option>`).join('')}</select></div>
    </div><label>${t('Beschreibung')}</label><textarea name="description" rows="2">${h(s.description || '')}</textarea>`,
    { onOk: f => { const v = fd(f); v.vlan_id = v.vlan_id ? +v.vlan_id : null; return s.id ? api('PUT', `/api/profiles/${ctx.pid}/subnets/${s.id}`, v) : api('POST', `/api/profiles/${ctx.pid}/subnets`, v); } });
  if (r) { toast(t('gespeichert')); ctx.reload(); }
}

async function subnetDialog(ctx, sid) {
  const P = `/api/profiles/${ctx.pid}`;
  const [det, { vlans: allV }] = await Promise.all([api('GET', `${P}/subnets/${sid}`), api('GET', `${P}/vlans`)]);
  const vlans = allV.filter(v => !v.planned);
  const s = det.subnet;
  const vPlanned = allV.some(v => v.planned && v.id === s.vlan_id);
  const free = det.free;
  const html = `
    ${ctx.canEdit ? `<div class="dlg-actions"><button type="button" class="sm" data-edit>${t('Bearbeiten')}</button><button type="button" class="sm danger" data-del>${t('Löschen')}</button></div>` : ''}
    <div class="kv"><span>${t('Gateway')}: <b class="mono">${h(s.gateway || '–')}</b></span><span>${t('DHCP-Bereich')}: <b class="mono">${s.dhcp_start ? h(s.dhcp_start + ' – ' + s.dhcp_end) : '–'}</b></span>
      <span>${t('VLAN')}: <b>${s.vid && !vPlanned ? s.vid + ' ' + h(s.vlan_name) : '–'}</b></span><span>${t('Belegt')}: <b class="mono">${s.used} / ${s.size}</b></span>${s.dns ? `<span>DNS: <b class="mono">${h(s.dns)}</b></span>` : ''}</div>
    ${s.description ? `<p class="muted">${h(s.description)}</p>` : ''}
    <h4>${t('Vergebene Adressen')}</h4>
    <div class="table-wrap"><table class="compact"><thead><tr><th>${t('IP')}</th><th>${t('Gerät')}</th><th>${t('MAC')}</th><th>${t('Art')}</th></tr></thead><tbody>
      ${det.addresses.length ? det.addresses.map(a => `<tr><td class="mono">${h(a.address)}</td><td>${h(a.device_name)}${a.gateway ? ` <span class="badge owner">${t('Gateway')}</span>` : ''}</td><td class="mono">${h(a.mac)}</td>
        <td>${t(IP_KIND[a.kind] || a.kind)}${a.in_dhcp && a.kind === 'static' ? ` <span class="badge warn">${t('im DHCP-Bereich')}</span>` : ''}</td></tr>`).join('') : `<tr><td colspan="4" class="empty">${t('Keine Einträge.')}</td></tr>`}
    </tbody></table></div>
    ${free ? `<h4>${t('Freie Adressen')}</h4><div class="free">${free.map(r => `<span class="${r.dhcp ? 'dhcp' : ''}" title="${r.dhcp ? t('im DHCP-Bereich') : t('frei für statische Adressen')}">${h(r.start)}${r.count > 1 ? ' – ' + h(r.end) : ''} <small>(${r.count})</small></span>`).join('')}</div>
      <p class="muted small"><span class="legend-free"></span> ${t('frei für statische Adressen')} &nbsp; <span class="legend-free dhcp"></span> ${t('frei im DHCP-Bereich')}</p>` : ''}`;
  await dialog(`${s.cidr}${s.name ? ' · ' + s.name : ''}`, html, {
    ok: null, wide: true,
    onOpen: (f, close) => {
      const e = $('[data-edit]', f); if (e) e.onclick = () => { close(null); subnetForm(ctx, s, vlans); };
      const d = $('[data-del]', f); if (d) d.onclick = async () => {
        close(null);
        if (!await confirmDlg(t('Subnetz löschen'), t('Subnetz {n} löschen? Die IP-Adressen der Geräte bleiben erhalten.', { n: h(s.cidr) }), t('Löschen'))) return;
        await api('DELETE', `${P}/subnets/${sid}`); ctx.reload();
      };
    },
  });
}

async function vlanDialog(ctx, v, vlans) {
  v = v || {};
  const r = await dialog(v.id ? t('VLAN bearbeiten') : t('Neues VLAN'), `
    ${v.id ? `<div class="dlg-actions"><button type="button" class="sm danger" data-del>${t('Löschen')}</button></div>` : ''}
    <div class="grid2"><div><label>${t('VLAN-ID')}</label><input name="vid" type="number" min="1" max="4094" required value="${h(v.vid || '')}"></div>
    <div><label>${t('Name')}</label><input name="name" value="${h(v.name || '')}" placeholder="${t('z. B. IoT')}"></div></div>
    <label>${t('Beschreibung')}</label><textarea name="description" rows="2">${h(v.description || '')}</textarea>`, {
    onOpen: (f, close) => {
      const d = $('[data-del]', f); if (d) d.onclick = async () => {
        close(null);
        if (!await confirmDlg(t('VLAN löschen'), t('VLAN {n} löschen? Zugeordnete Subnetze bleiben ohne VLAN erhalten.', { n: v.vid }), t('Löschen'))) return;
        await api('DELETE', `/api/profiles/${ctx.pid}/vlans/${v.id}`); ctx.reload();
      };
    },
    onOk: f => v.id ? api('PUT', `/api/profiles/${ctx.pid}/vlans/${v.id}`, fd(f)) : api('POST', `/api/profiles/${ctx.pid}/vlans`, fd(f)),
  });
  if (r) { toast(t('gespeichert')); ctx.reload(); }
}

/* ---------------------------------------------------------------- Standorte */
async function tabLocations(ctx) {
  if (ctx.sub && /^\d+$/.test(ctx.sub)) return locView(ctx, +ctx.sub);
  const P = `/api/profiles/${ctx.pid}`;
  const { locations } = await api('GET', `${P}/locations`);
  const depth = l => (l.path.match(/ › /g) || []).length;
  ctx.el.innerHTML = `<div class="row between"><p class="muted" style="margin:0">${t('Standorte bilden einen Baum, zum Beispiel Haus › Erdgeschoss › Büro.')}</p>
      ${ctx.canEdit ? `<button class="pri sm" id="addloc">${t('+ Standort')}</button>` : ''}</div>
    <div class="table-wrap" style="margin-top:12px"><table><thead><tr><th>${t('Standort')}</th><th>${t('Art')}</th><th>${t('Geräte')}</th><th></th></tr></thead><tbody>
    ${locations.length ? locations.map(l => `<tr data-id="${l.id}"><td><span style="padding-left:${depth(l) * 22}px">${depth(l) ? '<span class="muted">└ </span>' : ''}<a href="#/p/${ctx.pid}/standorte/${l.id}">${h(l.name)}</a></span></td>
      <td>${l.kind === 'rack' ? `${t('Rack')} <span class="muted small">${t('{u} / {n} HE', { u: l.rack_used, n: l.rack_units })}</span>` : `<span class="muted">${t('Bereich')}</span>`}</td><td class="mono">${l.devices}</td>
      <td class="act"><a class="btn sm" href="#/p/${ctx.pid}/standorte/${l.id}">${l.kind === 'rack' ? t('Rack-Ansicht') : l.has_plan ? t('Grundriss') : t('+ Grundriss')}</a>${ctx.canEdit ? `<button class="sm" data-sub>${t('+ Unterstandort')}</button><button class="sm" data-edit>${t('Bearbeiten')}</button><button class="sm danger" data-del>${t('Löschen')}</button>` : ''}</td></tr>`).join('')
      : `<tr><td colspan="4" class="empty">${t('Noch keine Standorte.')}</td></tr>`}</tbody></table></div>`;
  const form = async (l, parent) => {
    const r = await dialog(l ? t('Standort bearbeiten') : t('Neuer Standort'), `<label>${t('Name')}</label><input name="name" required maxlength="80" value="${h(l?.name || '')}" placeholder="${t('z. B. Keller')}">
      <label>${t('Liegt in')}</label><select name="parent_id"><option value="">${t('– oberste Ebene –')}</option>${locations.filter(x => !l || (x.id !== l.id && !x.path.startsWith(l.path + ' › '))).map(x => `<option value="${x.id}" ${x.id === (l ? l.parent_id : parent) ? 'selected' : ''}>${h(x.path)}</option>`).join('')}</select>
      <div class="grid2"><div><label>${t('Art')}</label><select name="kind"><option value="area">${t('Bereich (Haus, Etage, Raum) – mit Grundriss')}</option><option value="rack" ${l?.kind === 'rack' ? 'selected' : ''}>${t('Rack / Netzwerkschrank')}</option></select></div>
        <div data-units><label>${t('Höheneinheiten (HE)')}</label><input name="rack_units" type="number" min="1" max="60" value="${l?.rack_units || 12}"></div></div>`,
      {
        onOpen: f => { const k = $('[name=kind]', f), u = $('[data-units]', f), sync = () => { u.hidden = k.value !== 'rack'; }; k.onchange = sync; sync(); },
        onOk: f => { const v = fd(f); v.parent_id = v.parent_id ? +v.parent_id : null; v.rack_units = +v.rack_units || 0; return l ? api('PUT', `${P}/locations/${l.id}`, v) : api('POST', `${P}/locations`, v); },
      });
    if (r) ctx.reload();
  };
  const byId = id => locations.find(x => x.id === +id);
  const al = $('#addloc'); if (al) al.onclick = () => form(null, null);
  $$('[data-sub]', ctx.el).forEach(b => b.onclick = () => form(null, +b.closest('tr').dataset.id));
  $$('[data-edit]', ctx.el).forEach(b => b.onclick = () => form(byId(b.closest('tr').dataset.id)));
  $$('[data-del]', ctx.el).forEach(b => b.onclick = async () => {
    const l = byId(b.closest('tr').dataset.id);
    if (!await confirmDlg(t('Standort löschen'), t('„{n}“ löschen? Geräte und Unterstandorte rücken eine Ebene nach oben.', { n: h(l.name) }), t('Löschen'))) return;
    await api('DELETE', `${P}/locations/${l.id}`); ctx.reload();
  });
}

/* ---------------------------------------------------------------- Ausgabe */
function tabOutput(ctx) {
  const P = `/api/profiles/${ctx.pid}`;
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem('dk_pdf_sections') || 'null'); } catch { }
  const on = k => !saved || saved.includes(k);
  ctx.el.innerHTML = `<div class="grid-out">
    <div class="panel"><h3>${t('Drucken / PDF')}</h3><p class="muted">${t('Wähle aus, was ins PDF soll. Das PDF ist hell gesetzt und für A4 gedacht.')}</p>
      ${SECTIONS.map(([k, n]) => `<label class="chk"><input type="checkbox" data-sec="${k}" ${on(k) ? 'checked' : ''}> ${t(n)}</label>`).join('')}
      <div class="row" style="margin-top:14px"><button class="pri" id="pdf">${t('PDF erstellen')}</button></div></div>
    <div class="panel"><h3>${t('Tabellen (CSV)')}</h3><p class="muted">${t('Für Excel, LibreOffice oder Numbers. Trennzeichen ist das Semikolon.')}</p>
      <div class="row"><a class="btn" href="${P}/export/devices.csv?lang=${LANG}">${t('Geräteliste')}</a><a class="btn" href="${P}/export/ips.csv?lang=${LANG}">${t('IP-Adressen')}</a></div></div>
    <div class="panel" id="netplan"></div>
    <div class="panel lab-panel" id="labels"></div>
    <div class="panel lab-panel" id="cablelabels"></div></div>`;
  netplanPanel(ctx, $('#netplan', ctx.el));
  labelsPanel(ctx, $('#labels', ctx.el)).catch(e => { $('#labels', ctx.el).innerHTML = `<p class="errtxt">${h(e.message)}</p>`; });
  cableLabelsPanel(ctx, $('#cablelabels', ctx.el)).catch(e => { $('#cablelabels', ctx.el).innerHTML = `<p class="errtxt">${h(e.message)}</p>`; });
  $('#pdf').onclick = () => {
    const secs = $$('[data-sec]', ctx.el).filter(x => x.checked).map(x => x.dataset.sec);
    if (!secs.length) return toast(t('Bitte mindestens einen Abschnitt wählen'), true);
    try { localStorage.setItem('dk_pdf_sections', JSON.stringify(secs)); } catch { }
    window.open(`${P}/export/report.pdf?sections=${secs.join(',')}&lang=${LANG}`, '_blank');
  };
}

/* ---------- Netzplan: SVG, PNG, draw.io, Poster-PDF ---------- */
function netplanPrefs() {
  let s = {};
  try { s = JSON.parse(localStorage.getItem('dk_netplan') || '{}') || {}; } catch { }
  return { paper: s.paper || 'a1', tiles: !!s.tiles, expand: !!s.expand };
}
function netplanUrl(pid, fmt, o) {
  const q = new URLSearchParams({ lang: LANG, expand: o.expand ? '1' : '0' });
  if (o.filter) q.set('filter', o.filter);
  if (fmt === 'pdf') { q.set('paper', o.paper); q.set('tiles', o.tiles ? '1' : '0'); }
  return `/api/profiles/${pid}/export/netplan.${fmt}?${q}`;
}
function netplanForm(o, flt) {
  return `${flt ? `<label class="chk"><input type="checkbox" data-np="filter" value="${h(flt.q)}" checked> ${t('nur der gefilterte Ausschnitt ({f})', { f: h(flt.label) })}</label>` : ''}<label class="chk"><input type="checkbox" data-np="expand" ${o.expand ? 'checked' : ''}> ${t('Gruppen aufklappen (jedes WLAN-Gerät und jede VM einzeln)')}</label>
    <div class="grid2"><div><label>${t('Papierformat (Poster-PDF)')}</label><select data-np="paper">${[['a4', 'A4'], ['a3', 'A3'], ['a2', 'A2'], ['a1', 'A1'], ['a0', 'A0']]
      .map(([k, n]) => `<option value="${k}" ${o.paper === k ? 'selected' : ''}>${n}</option>`).join('')}</select></div>
      <div style="align-self:end"><label class="chk"><input type="checkbox" data-np="tiles" ${o.tiles ? 'checked' : ''}> ${t('auf A4-Blätter kacheln')}</label></div></div>
    <p class="muted small">${t('Hoch- oder Querformat wählt díktyo nach der Form des Netzplans. Gekachelt: zum Drucken zu Hause, die Blätter überlappen 1 cm und tragen Zeile/Spalte.')}</p>
    <div class="row np-btns"><button type="button" class="pri" data-npfmt="pdf">${t('Poster-PDF')}</button><button type="button" data-npfmt="svg">SVG</button>
      <button type="button" data-npfmt="png">PNG</button><button type="button" data-npfmt="drawio">draw.io</button></div>
    <p class="muted small">${t('Die Anordnung entspricht der Topologie – auch von Hand verschobene Geräte. In draw.io stehen IP, MAC, Typ, Modell und Standort als Eigenschaften an jedem Gerät (Rechtsklick → Daten bearbeiten).')}</p>`;
}
function bindNetplan(pid, el) {
  const read = () => ({ expand: $('[data-np=expand]', el).checked, tiles: $('[data-np=tiles]', el).checked, paper: $('[data-np=paper]', el).value,
    filter: $('[data-np=filter]', el)?.checked ? $('[data-np=filter]', el).value : '' });
  $$('[data-npfmt]', el).forEach(b => b.onclick = () => {
    const o = read();
    try { localStorage.setItem('dk_netplan', JSON.stringify({ ...o, filter: undefined })); } catch { }
    const url = netplanUrl(pid, b.dataset.npfmt, o);
    if (b.dataset.npfmt === 'pdf') window.open(url, '_blank');
    else { const a = document.createElement('a'); a.href = url; a.download = ''; document.body.append(a); a.click(); a.remove(); }
  });
}
function netplanPanel(ctx, el) {
  el.innerHTML = `<h3>${t('Netzplan')}</h3><p class="muted">${t('Die Topologie als Poster-PDF (A4 bis A0), Bild (SVG, PNG) oder zum Weiterbearbeiten in draw.io.')}</p>${netplanForm(netplanPrefs())}`;
  bindNetplan(ctx.pid, el);
}
async function netplanDialog(ctx, flt) {
  await dialog(t('Netzplan exportieren'), netplanForm(netplanPrefs(), flt), { ok: null, onOpen: f => bindNetplan(ctx.pid, f) });
}

/* ---------- QR-Etiketten ---------- */
const QR_ICON = '<svg class="qr-ic" viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/></svg>';
function labelPrefs() {
  let s = {};
  try { s = JSON.parse(localStorage.getItem('dk_labels') || '{}') || {}; } catch { }
  return { fmt: s.fmt || 'a4-70x37', fields: s.fields || ['ip', 'mac', 'loc'], outline: !!s.outline, base: s.base || '', skip: 0 };
}
function openLabels(pid, ids, o) {
  const q = new URLSearchParams({ ids: ids.join(','), fmt: o.fmt, fields: o.fields.join(','), skip: String(o.skip || 0), outline: o.outline ? '1' : '0', lang: LANG });
  if (o.base) q.set('base', o.base);
  window.open(`/api/profiles/${pid}/export/labels.pdf?${q}`, '_blank');
}
async function labelsPanel(ctx, el) {
  const P = `/api/profiles/${ctx.pid}`;
  const [info, { devices: all }] = await Promise.all([api('GET', `${P}/export/labels?lang=${LANG}`), api('GET', `${P}/devices`)]);
  const devs = all.filter(d => d.status === 'confirmed');
  const o = labelPrefs();
  if (!o.base) o.base = info.base || location.origin;
  const sel = labelsPanel.sel[ctx.pid] || (labelsPanel.sel[ctx.pid] = new Set());
  const INFRA_T = ['router', 'modem', 'firewall', 'switch', 'ap', 'mesh', 'repeater', 'powerline', 'server', 'hypervisor', 'nas'];
  let q = '';
  el.innerHTML = `<h3>${QR_ICON} ${t('QR-Etiketten')}</h3>
    <p class="muted">${t('Aufkleber für die Geräte: Der QR-Code öffnet mit dem Handy direkt den Gerätedialog in díktyo (nach der Anmeldung). Das Handy muss die Adresse erreichen können, also im Heimnetz oder per VPN.')}</p>
    <div class="lab-grid">
      <div><label>${t('Format')}</label><select id="lfmt">${info.formats.map(f => `<option value="${f.key}" data-sheet="${f.sheet}" ${f.key === o.fmt ? 'selected' : ''}>${h(f.name)}</option>`).join('')}</select>
        <label>${t('Adresse der Weboberfläche im QR-Code')}</label><input id="lbase" value="${h(o.base)}" placeholder="http://192.168.178.50:8090">
        <p class="muted small">${info.configured ? t('Vorgabe aus Einstellungen → E-Mail-Versand („Adresse der Weboberfläche“).') : t('Vorgabe ist die gerade aufgerufene Adresse. Fest einstellen lässt sie sich unter Einstellungen → E-Mail-Versand („Adresse der Weboberfläche“).')}</p>
        <div class="row lab-opts">
          <label class="chk"><input type="checkbox" data-lf="ip" ${o.fields.includes('ip') ? 'checked' : ''}> ${t('IP-Adresse')}</label>
          <label class="chk"><input type="checkbox" data-lf="mac" ${o.fields.includes('mac') ? 'checked' : ''}> MAC</label>
          <label class="chk"><input type="checkbox" data-lf="loc" ${o.fields.includes('loc') ? 'checked' : ''}> ${t('Standort und Typ')}</label>
          <label class="chk"><input type="checkbox" id="lout" ${o.outline ? 'checked' : ''}> ${t('Schnittlinien (für normales Papier)')}</label></div>
        <div id="lskipw"><label>${t('Erstes freies Etikett auf dem Bogen')}</label><input id="lskip" type="number" min="1" value="1" style="max-width:120px">
          <p class="muted small">${t('Für angebrochene Bögen: Die Etiketten davor bleiben frei (zeilenweise von links oben gezählt).')}</p></div></div>
      <div><div class="toolbar lab-tb"><input type="search" id="lq" placeholder="${h(t('Geräte suchen …'))}"><button type="button" class="sm" data-lall>${t('Alle')}</button>
          <button type="button" class="sm" data-linfra>${t('Infrastruktur')}</button><button type="button" class="sm" data-lnone>${t('Keine')}</button></div>
        <div class="lab-list" id="llist"></div></div></div>
    <div class="row" style="margin-top:14px"><button class="pri" id="lgo"></button><span class="muted small" id="lhint"></span></div>`;
  const shown = () => devs.filter(d => !q || [d.name, d.location, typeName(d.type), ...d.ips.map(i => i.address)].join(' ').toLowerCase().includes(q));
  const sheet = () => +$('#lfmt', el).selectedOptions[0].dataset.sheet;
  const count = () => {
    const n = sel.size, s = sheet();
    $('#lgo', el).textContent = n === 1 ? t('1 Etikett erstellen') : t('{n} Etiketten erstellen', { n });
    $('#lgo', el).disabled = !n;
    const skip = Math.max(0, (+$('#lskip', el).value || 1) - 1);
    $('#lhint', el).textContent = n && s > 1 ? t('{p} Bogen/Bögen', { p: Math.ceil((n + skip) / s) }) : '';
  };
  const list = () => {
    $('#llist', el).innerHTML = shown().map(d => `<label class="chk lab-dev"><input type="checkbox" data-ld="${d.id}" ${sel.has(d.id) ? 'checked' : ''}>
      <b>${h(d.name)}</b><span class="mono small muted">${h(d.ips[0]?.address || '')}</span><span class="small muted">${h(d.location || typeName(d.type))}</span></label>`).join('')
      || `<p class="muted">${t('Kein Gerät passt.')}</p>`;
    $$('[data-ld]', el).forEach(cb => cb.onchange = () => { cb.checked ? sel.add(+cb.dataset.ld) : sel.delete(+cb.dataset.ld); count(); });
    count();
  };
  const skipVis = () => { const s = sheet(); $('#lskipw', el).hidden = s <= 1; $('#lskip', el).max = s; count(); };
  $('#lq', el).oninput = e => { q = e.target.value.trim().toLowerCase(); list(); };
  $('[data-lall]', el).onclick = () => { shown().forEach(d => sel.add(d.id)); list(); };
  $('[data-lnone]', el).onclick = () => { sel.clear(); list(); };
  $('[data-linfra]', el).onclick = () => { devs.filter(d => INFRA_T.includes(d.type)).forEach(d => sel.add(d.id)); list(); };
  $('#lfmt', el).onchange = skipVis;
  $('#lskip', el).oninput = count;
  $('#lgo', el).onclick = () => {
    const base = $('#lbase', el).value.trim();
    if (!/^https?:\/\//.test(base)) return toast(t('Adresse der Weboberfläche bitte mit http:// oder https:// angeben'), true);
    const v = { fmt: $('#lfmt', el).value, fields: $$('[data-lf]', el).filter(x => x.checked).map(x => x.dataset.lf), outline: $('#lout', el).checked, base };
    try { localStorage.setItem('dk_labels', JSON.stringify(v)); } catch { }
    const order = devs.filter(d => sel.has(d.id)).map(d => d.id);
    openLabels(ctx.pid, order, { ...v, skip: sheet() > 1 ? Math.max(0, (+$('#lskip', el).value || 1) - 1) : 0 });
  };
  list(); skipVis();
}
labelsPanel.sel = {};

window.INV = { geraete: tabDevices, ipam: tabIpam, standorte: tabLocations, ausgabe: tabOutput };
