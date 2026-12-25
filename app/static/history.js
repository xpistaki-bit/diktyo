'use strict';
/* Änderungsverlauf: Kurzfassung, Filter, Zeitleiste nach Tagen; kompakter Verlauf im Gerätedialog. */
const HIST_FIELD = { name: 'Name', type: 'Typ', status: 'Status', model: 'Modell', location: 'Standort', ips: 'IP-Adresse', mac: 'MAC', uplink: 'Anschluss', vpn: 'VPN-Weg', ports: 'Offene Ports', firmware: 'Firmware' };
const HIST_SOURCE = { user: 'von Hand', scan: 'Netzscan', fritzbox: 'FRITZ!Box', snmp: 'Switch (SNMP)', asuswrt: 'ASUS', proxmox: 'Proxmox',
  homeassistant: 'Home Assistant', omada: 'Omada', unifi: 'UniFi', mikrotik: 'MikroTik', openwrt: 'OpenWrt', nmap: 'Dienste-Scan', monitor: 'Überwachung', tailscale_ssh: 'Tailscale', tailscale: 'Tailscale', headscale: 'Headscale', zerotier: 'ZeroTier', '': 'Abgleich' };
const HIST_KINDS = [['change', 'Änderungen'], ['status', 'Online/Offline'], ['action', 'Aktionen'], ['config', 'Konfiguration'], ['quarantine', 'Quarantäne']];
const STATUS_NAME = { confirmed: 'bestätigt', discovered: 'Posteingang', ignored: 'ignoriert' };

function histText(x) {
  const src = x.source != null && x.cat !== 'action' ? `<span class="muted"> · ${h(t(HIST_SOURCE[x.source] ?? x.source))}${x.user ? ' (' + h(x.user) + ')' : ''}</span>` : '';
  if (x.cat === 'change') {
    if (x.kind === 'created') return `<b>${t('Neu')}</b>${x.detail?.ip ? ` <span class="mono">${h(x.detail.ip)}</span>` : ''}${x.detail?.status === 'discovered' ? ` <span class="badge">${t('Posteingang')}</span>` : ''}${src}`;
    if (x.kind === 'deleted') return `<b class="offc">${t('Gelöscht')}</b>${x.detail?.ip ? ` <span class="mono">${h(x.detail.ip)}</span>` : ''}${src}`;
    if (x.field === 'ports' && x.detail) {
      const o = x.detail.opened || [], c = x.detail.closed || [];
      return `${t('Offene Ports')}: ${o.length ? `<span class="warnc">+ ${h(o.join(', '))}</span> ` : ''}${c.length ? `<span class="muted">− ${h(c.join(', '))}</span>` : ''}${src}`;
    }
    const v = s => x.field === 'status' ? t(STATUS_NAME[s] || s) : x.field === 'type' ? typeName(s) : s;
    return `${t(HIST_FIELD[x.field] || x.field)}: <span class="muted">${h(v(x.old))}</span> → <b>${h(v(x.new))}</b>${src}`;
  }
  if (x.cat === 'status') return x.kind === 'online' ? `<span class="okc">● ${t('wieder online')}</span>${src}` : `<span class="offc">● ${t('offline')}</span>${src}`;
  if (x.cat === 'action') return `${t('Aktion')}: <b>${h(t(x.new))}</b> <span class="${x.kind === 'done' ? 'muted' : 'errtxt'}">${h(ts(x.old || ''))}</span> <span class="muted">· ${h(x.user)}</span>`;
  if (x.cat === 'config') return `${t('Neuer Konfigurationsstand')} <span class="mono small">${h(x.new)}</span>`;
  if (x.cat === 'quarantine') return `${t('Quarantäne')}: ${x.kind === 'active' ? `<span class="warnc">${t('Internet gesperrt')}</span>` : x.kind === 'released' ? t('freigegeben') : `<span class="errtxt">${h(x.old || x.kind)}</span>`}`;
  return h(x.kind);
}

const HIST_ICON = { change: '✎', status: '●', action: '⚡', config: '⎘', quarantine: '⛔' };

function histList(items, withDevice = true) {
  if (!items.length) return `<p class="muted">${t('Im gewählten Zeitraum keine Einträge.')}</p>`;
  const days = new Map();
  for (const x of items) {
    const d = new Date(x.ts), key = d.toLocaleDateString(LANG === 'en' ? 'en-GB' : 'de-DE', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' });
    if (!days.has(key)) days.set(key, []);
    days.get(key).push(x);
  }
  return [...days].map(([day, xs]) => `<div class="hist-day"><h4>${h(day)}</h4><ul class="hist">${xs.map(x => `<li class="hc-${x.cat} hk-${x.kind}">
      <span class="ht mono small">${new Date(x.ts).toLocaleTimeString(LANG === 'en' ? 'en-GB' : 'de-DE', { hour: '2-digit', minute: '2-digit' })}</span>
      <span class="hi" title="${h(t(HIST_KINDS.find(k => k[0] === x.cat)?.[1] || ''))}">${HIST_ICON[x.cat] || '·'}</span>
      <span class="hb">${withDevice ? (x.device_id ? `<a href="#" data-hdev="${x.device_id}"><b>${h(x.device || '')}</b></a> · ` : x.device ? `<b>${h(x.device)}</b> · ` : '') : ''}${histText(x)}</span></li>`).join('')}</ul></div>`).join('');
}

async function tabHistory(ctx) {
  await meta(ctx.pid);  // Auswahllisten für den Gerätedialog
  const P = `/api/profiles/${ctx.pid}`, f = tabHistory.f;
  ctx.el.innerHTML = `<div id="anombox"></div><div id="hsum"></div>
    <div class="toolbar"><select id="hdays" style="width:auto">${[[1, 'letzte 24 Stunden'], [7, 'letzte 7 Tage'], [30, 'letzte 30 Tage'], [90, 'letzte 90 Tage'], [365, 'letztes Jahr']].map(([v, n]) => `<option value="${v}" ${v === f.days ? 'selected' : ''}>${t(n)}</option>`).join('')}</select>
      <span class="chips">${HIST_KINDS.map(([k, n]) => `<label class="chk"><input type="checkbox" data-hk="${k}" ${f.kinds.includes(k) ? 'checked' : ''}> ${t(n)}</label>`).join('')}</span>
      <input type="search" id="hq" placeholder="${t('Gerät, IP, Wert …')}" value="${h(f.q)}" style="max-width:220px">
      <span class="grow"></span><a class="btn sm" id="hcsv" href="#" title="${h(t('Gefilterte Einträge als CSV-Datei (Excel, LibreOffice)'))}">${t('Verlauf speichern')}</a>
      ${ctx.isOwner ? `<button type="button" class="sm danger" id="hclear">${t('Verlauf löschen')}</button>` : ''}</div>
    <div id="hlist" class="panel"><p class="muted">${t('lade …')}</p></div>`;
  anomPanel(ctx, $('#anombox', ctx.el));
  const load = async () => {
    const r = await api('GET', `${P}/history?days=${f.days}&kinds=${f.kinds.join(',')}&q=${encodeURIComponent(f.q)}`);
    const s = r.summary;
    if (s) {
      const card = (n, label, cls = '') => `<div class="hs ${n ? cls : 'zero'}"><b>${n}</b><span>${t(label)}</span></div>`;
      $('#hsum', ctx.el).innerHTML = `<div class="hsum"><span class="muted small">${t('Seit gestern')}:</span>${card(s.created, 'neu', 'info')}${card(s.deleted, 'gelöscht')}
        ${card(s.changed, 'Geräte geändert')}${card(s.ip, 'IP-Wechsel')}${card(s.moved, 'Anschluss gewechselt')}${card(s.offline, 'mal offline', 'warn')}
        ${card(s.configs, 'Konfig-Stände')}${card(s.ports, 'Port-Änderungen', 'warn')}</div>`;
    }
    $('#hlist', ctx.el).innerHTML = histList(r.items);
    $$('[data-hdev]', ctx.el).forEach(a => a.onclick = ev => { ev.preventDefault(); deviceDialog(ctx, +a.dataset.hdev); });
    $('#hcsv', ctx.el).href = `${P}/history.csv?days=${f.days}&kinds=${f.kinds.join(',')}&q=${encodeURIComponent(f.q)}`;
  };
  const clr = $('#hclear', ctx.el);
  if (clr) clr.onclick = async () => {
    const KIND = [['change', 'Änderungen'], ['status', 'Online/Offline'], ['action', 'Aktionen'], ['quarantine', 'Quarantäne']];
    const r = await dialog(t('Verlauf löschen'), `
      <p class="muted small">${t('Gelöscht wird nur der Verlauf dieses Profils, nicht die Geräte.')}</p>
      <p class="small"><b>${t('Was bewusst bleibt:')}</b></p><ul class="small muted hkeep">
        <li>${t('der letzte Online/Offline-Stand je Gerät – unsichtbar, nur als Ausgangspunkt für die Verfügbarkeit')}</li>
        <li>${t('Konfigurationsstände (Router-/Switch-Sicherungen) – löschen im Gerätedialog')}</li>
        <li>${t('Aktionen, die noch automatisch zurückgeschaltet werden, und Geräte in aktiver Quarantäne')}</li>
        <li>${t('Auffälligkeiten oben – die bestätigst oder verwirfst du dort')}</li></ul>
      <label>${t('Was')}</label><div class="chips">${KIND.map(([k, n]) => `<label class="chk"><input type="checkbox" name="k_${k}" checked> ${t(n)}</label>`).join('')}</div>
      <label>${t('Welche Einträge')}</label><select name="older">${[[0, 'alle'], [30, 'älter als 30 Tage'], [90, 'älter als 90 Tage'], [365, 'älter als ein Jahr']].map(([v, n]) => `<option value="${v}">${t(n)}</option>`).join('')}</select>
      <p class="warnc small">${t('Online/Offline-Einträge sind die Grundlage für die Verfügbarkeit (Erreichbarkeit & Firmware) – ohne sie beginnt die Messung neu. Vorher am besten „Verlauf speichern“.')}</p>`, {
      ok: t('Löschen'), danger: true,
      onOk: f => {
        const kinds = KIND.map(([k]) => k).filter(k => f.querySelector(`[name=k_${k}]`).checked);
        if (!kinds.length) throw new Error(t('Nichts zum Löschen gewählt'));
        return api('DELETE', `${P}/history?kinds=${kinds.join(',')}&older_than_days=${+fd(f).older}`);
      },
    });
    if (r) {
      const k = r.kept || {}, rest = [
        k.configs && t('{n} Konfigurationsstände (im Gerätedialog löschen)', { n: k.configs }),
        k.actions && t('{n} Aktionen mit offenem Zurückschalten', { n: k.actions }),
        k.quarantine && t('{n} Geräte in aktiver Quarantäne', { n: k.quarantine }),
        k.anomalies && t('{n} offene Auffälligkeiten (oben)', { n: k.anomalies })].filter(Boolean);
      await dialog(t('Verlauf gelöscht'), `<p>${t('{n} Einträge gelöscht', { n: r.total })}.</p>
        ${k.baseline ? `<p class="muted small">${t('Der letzte Online/Offline-Stand von {n} Geräten bleibt unsichtbar gespeichert – ohne ihn wüsste díktyo nicht, seit wann ein Gerät online ist.', { n: k.baseline })}</p>` : ''}
        ${rest.length ? `<p class="small"><b>${t('Weiterhin im Verlauf sichtbar:')}</b></p><ul class="small">${rest.map(x => `<li>${h(x)}</li>`).join('')}</ul>` : ''}
        <p class="muted small">${t('Neue Ereignisse (Online/Offline, Änderungen) erscheinen ab jetzt wieder.')}</p>`, { ok: '' });
      load();
    }
  };
  $('#hdays', ctx.el).onchange = e => { f.days = +e.target.value; load(); };
  $$('[data-hk]', ctx.el).forEach(cb => cb.onchange = () => { f.kinds = $$('[data-hk]', ctx.el).filter(x => x.checked).map(x => x.dataset.hk); load(); });
  let tmr; $('#hq', ctx.el).oninput = e => { clearTimeout(tmr); tmr = setTimeout(() => { f.q = e.target.value.trim(); load(); }, 300); };
  await load();
}
tabHistory.f = { days: 7, kinds: ['change', 'status', 'action', 'config', 'quarantine'], q: '' };
window.INV.verlauf = tabHistory;

/* Gerätedialog: letzte 30 Tage */
async function deviceHistory(ctx, did, el) {
  try {
    const r = await api('GET', `/api/profiles/${ctx.pid}/history?device_id=${did}&days=30`);
    if (!r.items.length) { el.innerHTML = ''; return; }
    el.innerHTML = `<h4>${t('Verlauf (30 Tage)')}</h4><div class="hist-dev">${histList(r.items.slice(0, 40), false)}</div>
      <p class="small"><a href="#/p/${ctx.pid}/verlauf">${t('Gesamter Verlauf')} →</a></p>`;
  } catch { el.innerHTML = ''; }
}

/* ---------------------------------------------------------------- Auffälligkeiten */
const ANOM_KIND = { metric: '◬', presence_on: '☾', presence_off: '◌', ports_new: '⇥', identity: '⚇' };
async function anomPanel(ctx, el, data) {
  const P = `/api/profiles/${ctx.pid}/anomalies`;
  let r = data;
  if (!r) { try { r = await api('GET', P); } catch { el.innerHTML = ''; return; } }
  const s = r.settings, L = r.learning, txt = x => h(LANG === 'en' ? x.text_en : x.text_de);
  const open = r.items.filter(x => x.status === 'open'), done = r.items.filter(x => x.status !== 'open');
  const when = x => fmtDate(new Date(x.first_ts * 1000).toISOString());
  const state = x => x.status === 'normal' ? t('als normal markiert') : x.closed_ts ? t('vorbei') : '';
  const row = (x, act) => `<li class="${act ? 'warn' : 'muted'}"><span class="ic">${ANOM_KIND[x.kind] || '◬'}</span>
      <span class="grow">${txt(x)} <span class="muted small">· ${h(when(x))}${state(x) ? ' · ' + state(x) : ''}</span></span>
      ${act && ctx.canEdit ? `<span class="row" style="gap:6px"><button class="sm" data-anorm="${x.id}">${t('ist normal')}</button>
        <button class="sm" data-aexcl="${x.id}" title="${h(t('Diese Messreihe bzw. dieses Gerät nicht mehr prüfen'))}">${t('nicht mehr melden')}</button></span>` : ''}</li>`;
  const learnTxt = L.series || L.devices
    ? t('Gelernt: {a} von {b} Messreihen, {c} von {d} Geräten', { a: L.series_ready, b: L.series, c: L.devices_ready, d: L.devices }) : '';
  el.innerHTML = `<div class="panel anom" style="margin-bottom:14px"><div class="row between"><h3 style="margin:0">${t('Auffälligkeiten')}</h3>
      <span class="row" style="gap:10px">${s.enabled ? `<span class="muted small">${learnTxt}</span>` : ''}
      ${ctx.canEdit ? `<select id="asens" style="width:auto" title="${h(t('Empfindlichkeit'))}" ${s.enabled ? '' : 'disabled'}>${[['low', 'Empfindlichkeit niedrig'], ['medium', 'Empfindlichkeit mittel'], ['high', 'Empfindlichkeit hoch']].map(([k, n]) => `<option value="${k}" ${s.sensitivity === k ? 'selected' : ''}>${t(n)}</option>`).join('')}</select>
        <label class="chk"><input type="checkbox" id="aen" ${s.enabled ? 'checked' : ''}> ${t('aktiv')}</label>` : ''}</span></div>
    ${!s.enabled ? `<p class="muted small">${t('Ausgeschaltet – díktyo lernt und prüft nichts.')}</p>`
      : open.length ? `<ul class="ov-issues">${open.map(x => row(x, true)).join('')}</ul>`
      : `<p class="okc small" style="margin:6px 0">${L.series_ready || L.devices_ready ? t('Nichts Ungewöhnliches.') : t('díktyo lernt noch, was in deinem Netz normal ist (einige Tage). Bis dahin meldet es nichts.')}</p>`}
    ${s.enabled && done.length ? `<details><summary class="small">${t('Frühere (14 Tage)')} (${done.length})</summary><ul class="ov-issues">${done.slice(0, 60).map(x => row(x, false)).join('')}</ul></details>` : ''}
    ${r.excluded.length ? `<details><summary class="small">${t('Nicht geprüft')} (${r.excluded.length})</summary><p class="small">${r.excluded.map(x => `<span class="chip">${h(LANG === 'en' ? x.label_en : x.label_de)}${ctx.canEdit ? ` <a href="#" data-aincl="${h(x.key)}" title="${h(t('wieder prüfen'))}">✕</a>` : ''}</span>`).join(' ')}</p></details>` : ''}
    <p class="muted small">${t('díktyo lernt je Messreihe, was zu welcher Stunde normal ist, und je Gerät, wann es üblicherweise online ist. Gemeldet werden deutliche Ausschläge nach oben (zweimal hintereinander), Geräte zu ungewohnter Zeit, neue offene Ports und ein anderer DHCP-Fingerabdruck zu einer bekannten MAC. „Ist normal“ lernt den Wert mit.')}</p></div>`;
  const save = async body => anomPanel(ctx, el, await api('PUT', `${P}/settings`, body));
  $('#aen', el)?.addEventListener('change', e => save({ enabled: e.target.checked }));
  $('#asens', el)?.addEventListener('change', e => save({ sensitivity: e.target.value }));
  el.querySelectorAll('[data-anorm]').forEach(b => b.onclick = async () => anomPanel(ctx, el, await api('POST', `${P}/${b.dataset.anorm}/normal`)));
  el.querySelectorAll('[data-aexcl]').forEach(b => b.onclick = async () => anomPanel(ctx, el, await api('POST', `${P}/${b.dataset.aexcl}/exclude`)));
  el.querySelectorAll('[data-aincl]').forEach(a => a.onclick = e => { e.preventDefault(); save({ exclude: s.exclude.filter(k => k !== a.dataset.aincl) }); });
}
