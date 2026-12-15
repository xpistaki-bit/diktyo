'use strict';
/* Topologie: Gesamtbaum und Detailansicht (Frontplatte mit Ports). Nutzt die Hilfen aus app.js, inventory.js, scan.js, integrations.js. */
/* Linienfarbe je Verbindungsart – aus dem aktiven Theme (style.css: --m-…), Strichmuster fest */
const MDASH = { lan: '', wlan: '7 6', mesh: '2 5', powerline: '10 3 2 3', virtual: '1 4', radio: '3 3', vpn: '12 4' };
let MSTYLE = {};
function mstyleNow() { MSTYLE = Object.fromEntries(Object.entries(MDASH).map(([k, d]) => [k, [cssv('--m-' + k, '#00E5FF'), d]])); return MSTYLE; }
const ICON = {  // 24×24, Linien
  router: 'M3 14h18v6H3zM7 14V9M17 14V9M6 17h.01M10 17h.01M5 6a6 6 0 0 1 4-3M19 6a6 6 0 0 0-4-3',
  modem: 'M3 14h18v6H3zM6 17h.01M10 17h.01M12 14V6',
  firewall: 'M3 5h18v14H3zM3 10h18M3 15h18M9 5v5M15 10v5M9 15v4',
  switch: 'M2 8h20v8H2zM5 12h1M8 12h1M11 12h1M14 12h1M17 12h1',
  ap: 'M12 13v8M8 21h8M8.5 9.5a5 5 0 0 1 7 0M5.5 6.5a9 9 0 0 1 13 0M12 13h.01',
  mesh: 'M9.5 5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0M2.5 18a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0M16.5 18a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0M10.8 7.2l-4.6 8.6M13.2 7.2l4.6 8.6M7.5 18h9',
  repeater: 'M7 21h10l-2-8H9zM12 13V9M8.5 7.5a5 5 0 0 1 7 0',
  powerline: 'M6 3h12v14H6zM10 17v4M14 17v4M10 8h4',
  server: 'M4 3h16v6H4zM4 11h16v6H4zM8 6h.01M8 14h.01M4 19h16',
  hypervisor: 'M3 4h18v12H3zM7 20h10M12 16v4M7 8h4v4H7zM13 8h4v4h-4z',
  vm: 'M4 4h16v12H4zM8 20h8M12 16v4M8 8l4 4 4-4',
  container: 'M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10',
  nas: 'M5 3h14v18H5zM5 9h14M5 15h14M9 6h.01M9 12h.01M9 18h.01',
  computer: 'M3 4h18v12H3zM8 20h8M12 16v4',
  laptop: 'M5 5h14v10H5zM2 19h20l-2-4H4z',
  phone: 'M7 2h10v20H7zM11 18h2',
  tablet: 'M5 2h14v20H5zM11 18h2',
  tv: 'M2 5h20v13H2zM8 21h8',
  speaker: 'M7 2h10v20H7zM9 15a3 3 0 1 0 6 0a3 3 0 1 0-6 0M12 7h.01',
  camera: 'M2 7h14v10H2zM16 10l6-3v10l-6-3',
  iot: 'M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4',
  printer: 'M6 9V3h12v6M6 18H3v-8h18v8h-3M6 14h12v7H6z',
  console: 'M6 9h12a4 4 0 0 1 0 8H6a4 4 0 0 1 0-8zM8 13h3M9.5 11.5v3M16 12h.01M18 14h.01',
  ups: 'M5 3h14v18H5zM13 7l-3 5h4l-3 5',
  printer3d: 'M4 3h16v4H4zM6 7v12h12V7M10 11h4l-1 4h-2zM4 21h16',
  vacuum: 'M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18zM12 8a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM12 3v3',
  doorbell: 'M7 2h10v20H7zM9.5 14a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0M10 6h4',
  hub: 'M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M5.6 18.4l2.8-2.8M15.6 8.4l2.8-2.8',
  esp: 'M6 6h12v12H6zM9 3v3M12 3v3M15 3v3M9 18v3M12 18v3M15 18v3M9 9h6v6H9z',
  plug: 'M6 3h12v18H6zM10 9v3M14 9v3M9 15h6',
  light: 'M9 18h6M10 21h4M12 3a6 6 0 0 1 4 10.5V16H8v-2.5A6 6 0 0 1 12 3z',
  thermostat: 'M12 3a2 2 0 0 1 2 2v9a4 4 0 1 1-4 0V5a2 2 0 0 1 2-2zM12 10v7',
  energy: 'M13 2L5 14h6l-1 8 8-12h-6z',
  wallbox: 'M7 3h10v18H7zM10 8h4M11 12l-1 3h3l-1 3',
  appliance: 'M5 3h14v18H5zM5 7h14M8 15a4 4 0 1 0 8 0a4 4 0 1 0-8 0M8 5h.01',
  sensor: 'M10 18.5a2 2 0 1 0 4 0a2 2 0 1 0-4 0M8.5 14.5a5 5 0 0 1 7 0M5.5 11.5a9 9 0 0 1 13 0',
  voip: 'M5 4h4l2 5-3 2a11 11 0 0 0 5 5l2-3 5 2v4a2 2 0 0 1-2 2A17 17 0 0 1 3 6a2 2 0 0 1 2-2z',
  wearable: 'M8 7h8v10H8zM9 7l1-4h4l1 4M9 17l1 4h4l1-4',
  vpn: 'M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5zM9 12l2 2 4-4',
  other: 'M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18zM12 16h.01M10 9a2 2 0 1 1 3 2c-1 .5-1 1-1 2',
  globe: 'M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zM2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20M4.5 6.5h15M4.5 17.5h15',
};
/* Vollbild: Topologie füllt den Bildschirm unter der Kopfzeile */
function fullscreenToggle(box, btn, onChange) {
  const set = on => {
    box.classList.toggle('full', on);
    box.style.top = on ? `${$('.bar').getBoundingClientRect().bottom}px` : '';
    btn.textContent = on ? t('Normalgröße') : t('Vollbild');
    btn.title = on ? t('Zurück zur Normalgröße (Esc)') : t('Topologie auf den ganzen Bildschirm vergrößern');
    document.body.classList.toggle('topo-fs', on);
    tabTopology.full = on;
    onChange && onChange();
  };
  btn.onclick = () => set(!box.classList.contains('full'));
  const esc = ev => { if (ev.key === 'Escape' && box.classList.contains('full') && !$('#dlg').open) set(false); };
  document.addEventListener('keydown', esc);
  const obs = new MutationObserver(() => { if (!document.body.contains(box)) { document.removeEventListener('keydown', esc); document.body.classList.remove('topo-fs'); obs.disconnect(); } });
  obs.observe(document.body, { childList: true, subtree: true });
  if (tabTopology.full) set(true);
}
const GROUP_ICON = { custom: 'M3 6h7l2 2h9v11H3z', location: 'M12 21s-7-6.5-7-11a7 7 0 0 1 14 0c0 4.5-7 11-7 11zM10 8a2 2 0 1 0 4 0a2 2 0 1 0-4 0',
  tag: 'M3 3h8l10 10-8 8L3 11zM7.5 7.5h.01', vlan: 'M2 8h20v8H2zM5 12h1M8 12h1M11 12h1M14 12h1M17 12h1' };
const GROUP_BY = [['medium', 'Verbindungsart (WLAN, VMs)'], ['custom', 'Eigene Gruppen'], ['location', 'Standort'], ['tag', 'Tag'], ['vlan', 'VLAN']];
const icon = (type, x, y, s = 22) => `<g transform="translate(${x},${y}) scale(${s / 24})"><path d="${ICON[type] || ICON.other}" class="ico"/></g>`;
const statusCls = o => o == null ? 'unk' : o ? 'on' : 'off';
const esc = s => h(s);  // h kommt aus app.js, das nach dieser Datei geladen wird

/* ---------------------------------------------------------------- Zoom und Verschieben */
function panZoom(svg, vp, state, fit) {
  const apply = () => vp.setAttribute('transform', `translate(${state.tx},${state.ty}) scale(${state.s})`);
  apply();
  let drag = null;
  svg.addEventListener('pointerdown', ev => {
    if (ev.target.closest('.tn,.tg,.port,.card')) return;
    drag = { x: ev.clientX, y: ev.clientY, tx: state.tx, ty: state.ty };
    svg.setPointerCapture(ev.pointerId); svg.classList.add('dragging');
  });
  svg.addEventListener('pointermove', ev => {
    if (!drag) return;
    const k = svg.viewBox.baseVal.width / svg.clientWidth;
    state.tx = drag.tx + (ev.clientX - drag.x) * k; state.ty = drag.ty + (ev.clientY - drag.y) * k; apply();
  });
  const end = () => { drag = null; svg.classList.remove('dragging'); };
  svg.addEventListener('pointerup', end); svg.addEventListener('pointercancel', end);
  svg.addEventListener('wheel', ev => {
    ev.preventDefault();
    const r = svg.getBoundingClientRect(), k = svg.viewBox.baseVal.width / r.width;
    const mx = (ev.clientX - r.left) * k, my = (ev.clientY - r.top) * k;
    const f = ev.deltaY < 0 ? 1.15 : 1 / 1.15, ns = Math.min(3, Math.max(0.15, state.s * f));
    state.tx = mx - (mx - state.tx) * ns / state.s; state.ty = my - (my - state.ty) * ns / state.s; state.s = ns; apply();
  }, { passive: false });
  return {
    zoom: f => { const W = svg.viewBox.baseVal.width / 2, H = svg.viewBox.baseVal.height / 2, ns = Math.min(3, Math.max(0.15, state.s * f));
      state.tx = W - (W - state.tx) * ns / state.s; state.ty = H - (H - state.ty) * ns / state.s; state.s = ns; apply(); },
    fit: () => { Object.assign(state, fit()); apply(); },
    center: (cx, cy) => { const W = svg.viewBox.baseVal.width / 2, H = svg.viewBox.baseVal.height / 2;
      state.s = Math.max(state.s, 0.8); state.tx = W - cx * state.s; state.ty = H - cy * state.s; apply(); },
  };
}

/* ---------------------------------------------------------------- Gesamtbaum */
async function tabTopology(ctx) {
  mstyleNow();  // Linienfarben aus dem aktiven Theme
  if (ctx.sub) return topoDetail(ctx, +ctx.sub);
  await meta(ctx.pid);  // Typnamen für Geräte ohne IP (z. B. Funkgeräte, Koordinator)
  const P = `/api/profiles/${ctx.pid}`;
  const exp = tabTopology.expanded[ctx.pid] || (tabTopology.expanded[ctx.pid] = new Set());
  const traffic = () => { try { return localStorage.getItem('dk_topo_traffic') === '1'; } catch { return false; } };
  const fkey = `dk_topo_filter_${ctx.pid}`;
  let flt = '';
  try { flt = localStorage.getItem(fkey) || ''; } catch { }
  const setFilter = v => { try { v ? localStorage.setItem(fkey, v) : localStorage.removeItem(fkey); } catch { } delete tabTopology.view[ctx.pid]; ctx.reload(); };
  const data = await api('GET', `${P}/topology?expanded=${[...exp].join(',')}${traffic() ? '&traffic=1' : ''}${flt ? '&filter=' + encodeURIComponent(flt) : ''}`);
  if (flt && !data.filter) return setFilter('');  // gespeicherter Filter passt nicht mehr
  if (flt && !data.nodes.length) { toast(t('Kein Gerät passt zu diesem Filter')); return setFilter(''); }
  if (!data.nodes.length) {
    ctx.el.innerHTML = `<div class="panel empty-box">${t('Noch keine bestätigten Geräte. Übernimm Geräte aus dem Posteingang oder lege sie an; Verbindungen entstehen über „Anschluss“ im Gerätedialog oder automatisch über die Integrationen.')}</div>`;
    return;
  }
  const NW = data.node_w, NH = data.node_h, PAD = 40;
  const VW = Math.max(900, data.width + PAD * 2), VH = Math.max(420, data.height + PAD * 2);
  ctx.el.innerHTML = `<div class="topo-box" id="tbox"><div class="toolbar topo-tools">
      <button class="pri sm" id="qping">${t('Schnell-Ping')}</button>
      <button class="sm ${traffic() ? 'on' : ''}" id="tput" title="${t('Aktuellen Durchsatz an den Verbindungen anzeigen (Switch-Ports, Router, Controller, Proxmox; WLAN mit ASUS als Tagesmenge)')}">${t('Durchsatz')}</button>
      <label class="topo-gby" title="${t('Wonach Endgeräte unter ihrem Access Point/Switch zu Boxen zusammengefasst werden')}">${t('Gruppieren')}
        <select id="gby" ${ctx.canEdit ? '' : 'disabled'}>${GROUP_BY.map(([k, l]) => `<option value="${k}"${data.grouping.group_by === k ? ' selected' : ''}>${t(l)}</option>`).join('')}</select></label>
      <button class="sm" id="tgroups">${t('Gruppen …')}</button>
      <button class="sm" id="expall">${t('Alle Gruppen aufklappen')}</button><button class="sm" id="colall">${t('Alle zuklappen')}</button>
      <label class="topo-gby" title="${t('Nur einen Teil des Netzes zeigen; die Verbindung nach oben bleibt abgeblendet sichtbar')}">${t('Zeigen')}
        <select id="tflt">${topoFilterOptions(data.filters, flt)}</select></label>
      <input type="search" id="tsearch" class="topo-search" placeholder="${t('Gerät suchen …')}" title="${t('Name, IP, MAC oder Hostname; Enter springt zum nächsten Treffer')}" value="${h(tabTopology.q || '')}">
      ${ctx.canEdit && data.pinned && !data.filter ? `<button class="sm" id="relayout" title="${t('Alle von Hand verschobenen Geräte wieder automatisch anordnen')}">${t('Anordnung zurücksetzen')}</button>` : ''}
      <span class="grow"></span>

      <span class="legend topo-legend">${Object.entries(mstyleNow()).map(([k, [c, d]]) => `<span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="${c}" stroke-width="2" stroke-dasharray="${d}"/></svg>${t(MEDIUM_SHORT[k])}</span>`).join('')}</span>
      <button class="sm" id="zout" title="${t('Verkleinern')}">−</button><button class="sm" id="zfit">${t('Einpassen')}</button><button class="sm" id="zin" title="${t('Vergrößern')}">+</button>
      <span class="muted small" id="stamp"></span><button class="sm" id="npexp">${t('Exportieren')}</button><button class="sm" id="fs">${t('Vollbild')}</button></div>
    ${data.filter ? `<div class="topo-fbar small"><b>${h(topoFilterLabel(data.filters, data.filter))}</b> · ${t('{n} von {m} Geräten', { n: data.filter.matched, m: data.filter.total })}
      · <span class="muted">${t('abgeblendet: Verbindung nach oben; von Hand verschobene Positionen gelten nur ohne Filter')}</span> <button class="sm link" id="tfclear">${t('Filter aufheben')}</button></div>` : ''}
    <div class="topo-wrap"${ctx.canEdit && !data.filter ? ` data-tip="${t('Geräte lassen sich mit der Maus verschieben')}"` : ''}><svg id="topo" viewBox="0 0 ${VW} ${VH}" class="topo"><g id="vp"></g></svg><aside class="topo-side panel" id="side" hidden></aside></div></div>`;
  const svg = $('#topo', ctx.el), vp = $('#vp', ctx.el);
  const byId = Object.fromEntries(data.nodes.map(n => [n.id, n]));
  let hits = new Set(), hitPos = -1;
  const search = q => {
    q = (q || '').trim().toLowerCase(); tabTopology.q = q;
    hits = new Set(q ? data.nodes.filter(n => n.kind === 'device' ? [n.name, n.ip, n.mac, n.hostname].some(v => (v || '').toLowerCase().includes(q))
      : n.kind === 'group' && (n.search || '').includes(q)).map(n => n.id) : []);
  };
  search(tabTopology.q);
  const draw = () => {
    const edges = data.edges.map(e => {
      const a = byId[e.source], b = byId[e.target];
      if (!a || !b) return '';
      const x1 = a.x + NW + PAD, y1 = a.y + PAD, x2 = b.x + PAD, y2 = b.y + PAD, mx = (x1 + x2) / 2;
      if (e.medium === 'wan') {
        const cls = e.connected === 1 ? 'wan up' : e.connected === 0 ? 'wan down' : 'wan unk';
        const cx = (x1 + x2) / 2, cy = (y1 + y2) / 2;
        const lbl = e.rx_bps != null
          ? `<text x="${cx}" y="${cy - 9}" text-anchor="middle" class="wanlabel">↓ ${esc(fmtBps(e.rx_bps))}</text>
             <text x="${cx}" y="${cy + 19}" text-anchor="middle" class="wanlabel up">↑ ${esc(fmtBps(e.tx_bps))}</text>`
          : e.connected === 0 ? `<text x="${cx}" y="${cy - 9}" text-anchor="middle" class="wanlabel">${t('getrennt')}</text>` : '';
        return `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" class="${cls}"/>${lbl}${e.child_label ? `<text x="${x2 - 8}" y="${y2 - 5}" class="elabel" text-anchor="end">${esc(e.child_label)}</text>` : ''}`;
      }
      const [col, dash] = MSTYLE[e.medium] || MSTYLE.lan;
      const lagMark = e.lag ? (() => {  // Link Aggregation: breite Doppellinie und „LAG 2×1G“ in der Mitte
        const sp = e.lag_speeds || [], same = sp.length === e.lag && sp.every(x => x === sp[0]);
        const txt = `LAG ${same && sp[0] ? `${e.lag}×${sp[0]}` : `${e.lag}×`}`;
        return `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${col}" stroke-width="6" opacity=".55"/>
          <path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" style="stroke:var(--bg)" stroke-width="2"/>
          <text x="${(x1 + x2) / 2}" y="${(y1 + y2) / 2 - 7}" text-anchor="middle" class="elabel lag"><title>${esc(e.lag_mode === 'static' ? t('Link Aggregation (statisch)') : t('Link Aggregation (LACP)'))}</title>${esc(txt)}</text>`;
      })() : '';
      if (e.lag && !(e.down_bps != null || e.up_bps != null)) {
        return `${lagMark}${e.label ? `<text x="${x1 + 8}" y="${y1 - 5}" class="elabel">${esc(e.label)}</text>` : ''}${e.child_label ? `<text x="${x2 - 8}" y="${y2 - 5}" class="elabel" text-anchor="end">${esc(e.child_label)}</text>` : ''}`;
      }
      if (e.today_bytes) {  // WLAN: kein Live-Wert je Gerät – Verbrauch der letzten 24 Stunden (Traffic Analyzer)
        // Beschriftung kurz vor dem Zielgerät: dort hat jede Linie ihre eigene Zeile (in der Mitte überlagern sich Fächer)
        return `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${col}" stroke-width="1.6" stroke-dasharray="${dash}" opacity=".85"/>
          <text x="${x2 - 10}" y="${y2 + 16}" text-anchor="end" class="tplabel day"><title>${t('Datenmenge der letzten 24 Stunden (Traffic Analyzer)')}</title>Σ ${esc(fmtBytes(e.today_bytes))}</text>`;
      }
      if (e.down_bps != null || e.up_bps != null) {  // Durchsatz: Linienstärke nach Last, Werte an der Linie
        const tot = (e.down_bps || 0) + (e.up_bps || 0), wdt = tot > 0 ? Math.min(7, 1.6 + Math.log10(Math.max(1, tot / 1e5)) * 1.4) : 1.6;
        return `${lagMark}<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${col}" stroke-width="${e.lag ? Math.min(2.2, wdt).toFixed(1) : wdt.toFixed(1)}" stroke-dasharray="${dash}" opacity=".9" class="${tot > 1e6 ? 'tp-busy' : ''}"/>
          ${tot > 1000 ? `<text x="${x2 - 10}" y="${y2 + 16}" text-anchor="end" class="tplabel">${e.traffic_src ? `<title>${esc(t('Live-Rate aus {s}', { s: e.traffic_src }))}</title>` : ''}↓${esc(fmtBpsShort(e.down_bps))} ↑${esc(fmtBpsShort(e.up_bps))}</text>` : ''}
          ${e.label ? `<text x="${x1 + 8}" y="${y1 - 5}" class="elabel">${esc(e.label)}</text>` : ''}${e.child_label ? `<text x="${x2 - 8}" y="${y2 - 5}" class="elabel" text-anchor="end">${esc(e.child_label)}</text>` : ''}`;
      }
      return `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${col}" stroke-width="1.6" stroke-dasharray="${dash}" opacity=".85"/>
        ${e.label ? `<text x="${x1 + 8}" y="${y1 - 5}" class="elabel">${esc(e.label)}</text>` : ''}${e.child_label ? `<text x="${x2 - 8}" y="${y2 - 5}" class="elabel" text-anchor="end">${esc(e.child_label)}</text>` : ''}`;
    }).join('');
    const nodes = data.nodes.map(n => {
      const x = n.x + PAD, y = n.y + PAD - NH / 2;
      if (n.kind === 'internet') {
        const nm = n.isp ? n.isp.name : t('Internet');
        return `<g class="tn inet ${statusCls(n.online)}" data-id="internet" transform="translate(${x},${y})" style="cursor:pointer">
          <rect width="${NW}" height="${NH}" rx="24" class="tn-box"/>${n.isp ? ispBadgeSvg(n.isp, 12, 12, 24) : icon('globe', 12, 12, 24)}
          <text x="46" y="21" class="tn-name">${esc(nm.length > 22 ? nm.slice(0, 21) + '…' : nm)}</text>
          <text x="46" y="37" class="tn-sub">${esc(ispSub(n))}</text>
          <circle cx="${NW - 16}" cy="${NH / 2}" r="5" class="tn-dot"/>
          <title>${esc(ispTooltip(n))}</title></g>`;
      }
      if (n.kind === 'group') {
        const col = /^#[0-9a-f]{6}$/i.test(n.color || '') ? n.color : (MSTYLE[n.medium] || MSTYLE.lan)[0];
        const lbl = n.label ? `${n.label.length > 19 ? n.label.slice(0, 18) + '…' : n.label} (${n.count})` : t(n.medium === 'virtual' ? '{n} VMs / Container' : n.medium === 'radio' ? '{n} Funkgeräte' : n.medium === 'vpn' ? '{n} VPN-Teilnehmer' : '{n} WLAN-Geräte', { n: n.count });
        const ic = GROUP_ICON[n.group_kind] ? `<g transform="translate(12,13) scale(${22 / 24})"><path d="${GROUP_ICON[n.group_kind]}" class="ico" style="stroke:${col}"/></g>` : icon(n.medium === 'virtual' ? 'vm' : n.medium === 'radio' ? 'sensor' : 'phone', 12, 13);
        return `<g class="tg${hits.has(n.id) ? ' hit' : ''}" data-id="${n.id}" transform="translate(${x},${y})"><rect width="${NW}" height="${NH}" rx="8" class="tg-box" style="stroke:${col}"/>
          ${ic}<text x="44" y="21" class="tn-name">${esc(lbl)}</text>
          <text x="44" y="37" class="tn-sub">${t('{n} online', { n: n.online_count })} · ${t('aufklappen')}</text><text x="${NW - 18}" y="30" class="tg-plus">+</text>
          <title>${esc(n.names.join(', '))}</title></g>`;
      }
      const infra = n.ports_total > 0;
      return `<g class="tn ${statusCls(n.online)}${tabTopology.sel === n.device_id ? ' sel' : ''}${n.context ? ' ctx' : ''}${hits.has(n.id) ? ' hit' : ''}" data-id="${n.id}" data-dev="${n.device_id}" transform="translate(${x},${y})">
        <rect width="${NW}" height="${NH}" rx="8" class="tn-box"/>${icon(n.type, 12, 13)}
        <text x="44" y="21" class="tn-name">${esc(n.name.length > 24 ? n.name.slice(0, 23) + '…' : n.name)}</text>
        <text x="44" y="37" class="tn-sub">${esc(n.ip || (n.lqi != null ? `LQI ${n.lqi}` : typeName(n.type)))}${infra ? ` · ${n.ports_used}/${n.ports_total}` : ''}</text>
        <circle cx="${NW - 14}" cy="14" r="5" class="tn-dot"/>
        ${n.fw_update ? `<text x="${NW - 30}" y="18" class="tn-fw"><title>${t('Firmware-Update verfügbar')}</title>⬆</text>` : ''}
        ${(n.expanded_groups || []).length ? `<text x="${NW - 18}" y="40" class="tg-plus small" data-collapse="${n.device_id}">−</text>` : ''}</g>`;
    }).join('');
    const sep = data.loose_from ? `<text x="${PAD}" y="${data.loose_from + PAD - NH / 2 - 10}" class="tsep">${t('Ohne Verbindung')}</text>` : '';
    vp.innerHTML = edges + sep + nodes;
    $$('.tn.inet', vp).forEach(g => g.addEventListener('click', () => { if (!moved) ispDialog(ctx, data.nodes.find(n => n.kind === 'internet')); }));
    $$('.tn:not(.inet)', vp).forEach(g => g.addEventListener('click', ev => {
      if (moved) return;
      const c = ev.target.closest('[data-collapse]');
      if (c) { [...exp].filter(k => k.startsWith(`${c.dataset.collapse}:`)).forEach(k => exp.delete(k)); return ctx.reload(); }
      side(+g.dataset.dev);
    }));
    $$('.tn:not(.inet)', vp).forEach(g => g.addEventListener('dblclick', () => { const n = byId[g.dataset.id]; if (n.ports_total || n.children) location.hash = `#/p/${ctx.pid}/topologie/${n.device_id}`; }));
    $$('.tg', vp).forEach(g => g.addEventListener('click', () => { if (moved) return; const n = byId[g.dataset.id]; exp.add(`${n.parent}:${n.key}`); ctx.reload(); }));
  };
  // Knoten mit der Maus verschieben; die Position wird im Profil gespeichert (auch für das PDF)
  let nd = null, moved = false;
  if (ctx.canEdit && !data.filter) {
    svg.addEventListener('pointerdown', ev => {
      const g = ev.target.closest('.tn,.tg');
      if (!g || ev.button !== 0 || ev.target.closest('[data-collapse]')) return;
      const n = byId[g.dataset.id];
      nd = { n, x: ev.clientX, y: ev.clientY, nx: n.x, ny: n.y, on: false };
      moved = false;
    });
    svg.addEventListener('pointermove', ev => {
      if (!nd) return;
      const k = svg.viewBox.baseVal.width / svg.clientWidth / st.s, dx = (ev.clientX - nd.x) * k, dy = (ev.clientY - nd.y) * k;
      if (!nd.on && Math.hypot(ev.clientX - nd.x, ev.clientY - nd.y) < 5) return;
      if (!nd.on) { nd.on = true; svg.setPointerCapture(ev.pointerId); svg.classList.add('moving'); }
      nd.n.x = Math.round((nd.nx + dx) / 4) * 4; nd.n.y = Math.round((nd.ny + dy) / 4) * 4;
      draw();
    });
    const drop = async () => {
      if (!nd) return;
      const d = nd; nd = null; svg.classList.remove('moving');
      if (!d.on) return;
      moved = true; setTimeout(() => { moved = false; }, 50);  // folgenden Klick nicht als Auswahl werten
      d.n.pinned = true;
      try {
        await api('PUT', `${P}/topology/positions`, { positions: { [d.n.id]: [d.n.x, d.n.y] } });
        if (!$('#relayout', ctx.el)) ctx.reload();  // Knopf „Anordnung zurücksetzen“ einblenden
      } catch (e) { toast(e.message, true); }
    };
    svg.addEventListener('pointerup', drop); svg.addEventListener('pointercancel', drop);
  }
  draw();
  // Einpassen nach der tatsächlich belegten Fläche (auch wenn Geräte nach oben/links verschoben wurden)
  const fit = () => {
    const ns = data.nodes, x0 = Math.min(...ns.map(n => n.x)), y0 = Math.min(...ns.map(n => n.y - NH / 2));
    const w = Math.max(...ns.map(n => n.x + NW)) - x0 + PAD * 2, hh = Math.max(...ns.map(n => n.y + NH / 2)) - y0 + PAD * 2;
    const s = Math.min(1.2, Math.max(0.15, Math.min(VW / w, VH / hh)));
    return { s, tx: (VW - w * s) / 2 - x0 * s, ty: (VH - hh * s) / 2 - y0 * s };
  };
  const st = tabTopology.view[ctx.pid] || (tabTopology.view[ctx.pid] = fit());
  const pz = panZoom(svg, vp, st, fit);
  fullscreenToggle($('#tbox', ctx.el), $('#fs', ctx.el), () => setTimeout(() => pz.fit(), 50));
  const npx = $('#npexp', ctx.el);
  if (npx) npx.onclick = () => netplanDialog(ctx, data.filter ? { q: flt, label: topoFilterLabel(data.filters, data.filter) } : null);
  $('#zin', ctx.el).onclick = () => pz.zoom(1.25); $('#zout', ctx.el).onclick = () => pz.zoom(1 / 1.25); $('#zfit', ctx.el).onclick = () => pz.fit();
  $('#tput', ctx.el).onclick = () => { try { localStorage.setItem('dk_topo_traffic', traffic() ? '0' : '1'); } catch { } ctx.reload(); };
  $('#expall', ctx.el).onclick = () => { data.nodes.filter(n => n.kind === 'group').forEach(n => exp.add(`${n.parent}:${n.key}`)); ctx.reload(); };
  $('#gby', ctx.el).onchange = async ev => {
    try { await api('PUT', `${P}/topology/settings`, { group_by: ev.target.value }); exp.clear(); ctx.reload(); } catch (e) { toast(e.message, true); }
  };
  $('#tgroups', ctx.el).onclick = () => topoGroupsDialog(ctx);
  $('#tflt', ctx.el).onchange = ev => setFilter(ev.target.value);
  const fc = $('#tfclear', ctx.el); if (fc) fc.onclick = () => setFilter('');
  const sq = $('#tsearch', ctx.el);
  sq.oninput = () => { search(sq.value); hitPos = -1; draw(); };
  sq.onkeydown = ev => {
    if (ev.key !== 'Enter' || !hits.size) return;
    ev.preventDefault();
    const list = data.nodes.filter(n => hits.has(n.id)).sort((a, b) => a.y - b.y || a.x - b.x);
    hitPos = (hitPos + 1) % list.length;
    const n = list[hitPos];
    pz.center(n.x + PAD + NW / 2, n.y + PAD);
    if (n.kind === 'device') side(n.device_id);
  };
  $('#colall', ctx.el).onclick = () => { exp.clear(); ctx.reload(); };
  const rl = $('#relayout', ctx.el);
  if (rl) rl.onclick = async () => {
    if (!await confirmDlg(t('Anordnung zurücksetzen'), t('Alle von Hand verschobenen Geräte werden wieder automatisch angeordnet.'), t('Zurücksetzen'))) return;
    await api('DELETE', `${P}/topology/positions`); delete tabTopology.view[ctx.pid]; ctx.reload();
  };
  $('#stamp', ctx.el).textContent = t('Stand {d}', { d: new Date().toLocaleTimeString(LANG === 'en' ? 'en-GB' : 'de-DE') });

  async function side(did) {
    tabTopology.sel = did;
    $$('.tn', vp).forEach(g => g.classList.toggle('sel', +g.dataset.dev === did));
    const d = await api('GET', `${P}/devices/${did}`);
    const node = byId[`d${did}`];
    if (node && node.online !== d.online) { node.online = d.online; draw(); }  // neuerer Status: Topologie gleich mitziehen
    const el = $('#side', ctx.el);
    el.hidden = false;
    el.innerHTML = `<div class="row between"><b>${esc(d.name)}</b><button class="sm link" data-close>✕</button></div>
      <p class="muted small" style="margin:2px 0 8px">${esc(typeName(d.type))}${d.manufacturer || d.model ? ' · ' + esc(`${d.manufacturer} ${d.model}`.trim()) : ''}</p>
      <div class="kvt2">${[[t('Status'), `<span id="sidestat">${onlineDot(d)} ${d.online ? t('online') : d.online === 0 ? t('offline') : t('noch nicht geprüft')}</span>`],
        [t('IP'), d.ips.map(i => esc(i.address)).join('<br>')], [t('MAC'), esc(d.mac)], [t('Standort'), esc(d.location)],
        [t('Anschluss'), d.uplink ? `${esc(uplinkText(d.uplink))} <span class="badge">${t(MEDIUM_SHORT[d.uplink.medium])}</span>` : ''],
        [t('zuletzt gesehen'), d.last_seen ? esc(fmtDate(d.last_seen)) : '']].filter(r => r[1]).map(([k, v]) => `<div><span>${k}</span><span class="mono">${v}</span></div>`).join('')}</div>
      ${d.ident_full?.label ? `<p class="small muted">${t('Erkannt als')}: ${esc(identLabel(d.ident_full))}</p>` : ''}
      <div class="row" style="margin-top:10px">${ctx.canEdit ? `<button class="sm" data-edit>${t('Bearbeiten')}</button>` : `<button class="sm" data-edit>${t('Details')}</button>`}
        ${d.ports.length || d.connected.length ? `<a class="btn sm pri" href="#/p/${ctx.pid}/topologie/${d.id}">${t('Detailansicht')}</a>` : ''}
        <button class="sm" data-ping>${t('Ping')}</button>${d.smart?.ip ? webLink(d.smart.ip) : ''}</div>${fwStuck(d.firmware_info, d.smart?.ip)}<div id="sideact"></div>`;
    actionsBox(ctx, d.id, $('#sideact', el));
    $('[data-close]', el).onclick = () => { el.hidden = true; tabTopology.sel = null; $$('.tn', vp).forEach(g => g.classList.remove('sel')); };
    $('[data-edit]', el).onclick = () => deviceDialog(ctx, d.id);
    $('[data-ping]', el).onclick = () => quickPing(ctx, [d.id]).then(() => side(did));
  }
  $('#qping', ctx.el).onclick = async ev => { ev.target.disabled = true; await quickPing(ctx); ev.target.disabled = false; refresh(); };
  if (tabTopology.sel && data.nodes.some(n => n.device_id === tabTopology.sel)) side(tabTopology.sel);

  // Online-Status laufend aktualisieren, solange die Ansicht offen ist
  async function refresh() {
    if (!document.body.contains(svg)) return;
    try {
      const fresh = await api('GET', `${P}/topology?expanded=${[...exp].join(',')}${traffic() ? '&traffic=1' : ''}`);
      if (fresh.nodes.length !== data.nodes.length) return ctx.reload();
      if (nd) return;  // nicht während des Verschiebens neu zeichnen
      fresh.nodes.forEach(n => { if (byId[n.id]) Object.assign(byId[n.id], { online: n.online, online_count: n.online_count, rx_bps: n.rx_bps, tx_bps: n.tx_bps }); });
      fresh.edges.forEach(e => { const o = data.edges.find(x => x.source === e.source && x.target === e.target); if (o) Object.assign(o, e); });
      draw();
      const ss = $('#sidestat', ctx.el), sn = tabTopology.sel && byId[`d${tabTopology.sel}`];
      if (ss && sn) ss.innerHTML = `${onlineDot(sn)} ${sn.online ? t('online') : sn.online === 0 ? t('offline') : t('noch nicht geprüft')}`;
      $('#stamp', ctx.el).textContent = t('Stand {d}', { d: new Date().toLocaleTimeString(LANG === 'en' ? 'en-GB' : 'de-DE') });
    } catch { }
  }
  clearInterval(tabTopology.timer);
  tabTopology.timer = setInterval(() => { if (!document.body.contains(svg)) return clearInterval(tabTopology.timer); refresh(); }, 30000);
}
tabTopology.expanded = {}; tabTopology.view = {}; tabTopology.sel = null;

/* ---------------------------------------------------------------- Gruppen verwalten */
async function topoGroupsDialog(ctx) {
  const P = `/api/profiles/${ctx.pid}`;
  const g = await api('GET', `${P}/topology/groups`), s = g.settings, ro = ctx.canEdit ? '' : 'disabled';
  const num = (k, l, hint) => `<label>${t(l)}<input type="number" name="${k}" min="0" max="500" value="${s[k]}" ${ro}><span class="hint">${t(hint)}</span></label>`;
  const res = await dialog(t('Gruppen in der Topologie'), `
    <p class="muted small">${t('Eigene Gruppen erscheinen als Box unter ihrem Access Point oder Switch, sobald oben „Gruppieren: Eigene Gruppen“ gewählt ist. Ein Gerät gehört zu höchstens einer Gruppe.')}</p>
    <div class="tgl">${g.groups.map(x => `<div class="tgl-row"><i class="tgl-sw" style="background:${/^#[0-9a-f]{6}$/i.test(x.color) ? x.color : 'var(--muted)'}"></i>
      <b>${h(x.name)}</b><span class="muted small">${t('{n} Geräte', { n: x.members.length })}</span><span class="grow"></span>
      ${ctx.canEdit ? `<button type="button" class="sm" data-ge="${x.id}">${t('Bearbeiten')}</button><button type="button" class="sm danger" data-gd="${x.id}">${t('Löschen')}</button>` : ''}</div>`).join('')
      || `<p class="muted small">${t('Noch keine eigenen Gruppen.')}</p>`}</div>
    ${ctx.canEdit ? `<button type="button" class="sm" data-gn>${t('+ Gruppe')}</button>` : ''}
    <h4>${t('Ab wann zusammenfassen')}</h4><div class="grid3">
    ${num('min_wlan', 'WLAN-Geräte', 'an einem Gerät; 0 = nie')}${num('min_virtual', 'VMs / Container', 'an einem Host; 0 = nie')}
    ${num('min_group', 'Gruppe, Standort, Tag, VLAN', 'Mitglieder unter einem Gerät; 0 = nie')}</div>`, {
    wide: true, ok: ctx.canEdit ? t('Speichern') : null,
    onOk: async f => { const v = fd(f); await api('PUT', `${P}/topology/settings`, { min_wlan: +v.min_wlan, min_virtual: +v.min_virtual, min_group: +v.min_group }); return 'saved'; },
    onOpen: (f, close) => {
      $$('[data-ge]', f).forEach(b => b.onclick = () => { close('edit'); topoGroupEdit(ctx, g.groups.find(x => x.id === +b.dataset.ge), g.groups); });
      const nb = $('[data-gn]', f); if (nb) nb.onclick = () => { close('edit'); topoGroupEdit(ctx, null, g.groups); };
      $$('[data-gd]', f).forEach(b => b.onclick = async () => {
        const x = g.groups.find(y => y.id === +b.dataset.gd);
        close('edit');
        if (await confirmDlg(t('Gruppe löschen'), h(t('Die Gruppe „{n}“ löschen? Die Geräte bleiben erhalten.', { n: x.name })), t('Löschen'))) {
          try { await api('DELETE', `${P}/topology/groups/${x.id}`); } catch (e) { toast(e.message, true); }
          if (location.hash.includes('/topologie')) ctx.reload();
        }
        topoGroupsDialog(ctx);
      });
    },
  });
  if (res === 'saved' && location.hash.includes('/topologie')) ctx.reload();
}

async function topoGroupEdit(ctx, grp, all) {
  const P = `/api/profiles/${ctx.pid}`;
  const { devices } = await api('GET', `${P}/devices`);
  const mine = new Set(grp ? grp.members : []), other = {};
  all.forEach(x => { if (!grp || x.id !== grp.id) x.members.forEach(d => { other[d] = x.name; }); });
  const list = devices.filter(d => d.status === 'confirmed').sort((a, b) => (mine.has(b.id) - mine.has(a.id)));
  const PAL = ['#00E5FF', '#19F5C8', '#FFB020', '#FF5C8A', '#9B7BFF', '#2D7BFF', '#7FD35A', '#FF8A3D'];
  const res = await dialog(grp ? t('Gruppe bearbeiten') : t('Neue Gruppe'), `
    <div class="grid2"><label>${t('Name')}<input name="name" required maxlength="60" value="${h(grp?.name || '')}" placeholder="${t('z. B. IoT, Kameras, Kinderzimmer')}"></label>
      <label>${t('Farbe')}<input type="color" name="color" value="${h(grp?.color || PAL[all.length % PAL.length])}"></label></div>
    <label for="tgq">${t('Geräte')} · <span id="tgcnt"></span></label><input type="search" id="tgq" placeholder="${t('Suchen …')}">
    <div class="tg-pick">${list.map(d => `<label class="chk tg-dev" data-q="${h(`${d.name} ${(d.ips[0] || {}).address || ''} ${typeName(d.type)} ${d.location}`.toLowerCase())}">
      <input type="checkbox" value="${d.id}"${mine.has(d.id) ? ' checked' : ''}><span>${h(d.name)}</span>
      <span class="muted small mono">${h((d.ips[0] || {}).address || '')}</span>${other[d.id] ? `<span class="badge" title="${t('Wechselt beim Speichern in diese Gruppe')}">${h(other[d.id])}</span>` : ''}</label>`).join('')}</div>`, {
    wide: true,
    onOpen: f => {
      const cnt = () => { $('#tgcnt', f).textContent = t('{n} ausgewählt', { n: $$('.tg-pick input:checked', f).length }); };
      cnt(); f.addEventListener('change', cnt);
      $('#tgq', f).oninput = ev => { const q = ev.target.value.trim().toLowerCase(); $$('.tg-dev', f).forEach(el => { el.hidden = q && !el.dataset.q.includes(q); }); };
    },
    onOk: async f => {
      const body = { name: $('[name=name]', f).value, color: $('[name=color]', f).value, members: $$('.tg-pick input:checked', f).map(x => +x.value) };
      await (grp ? api('PUT', `${P}/topology/groups/${grp.id}`, body) : api('POST', `${P}/topology/groups`, body));
      return 'saved';
    },
  });
  if (res === 'saved' && location.hash.includes('/topologie')) ctx.reload();
  topoGroupsDialog(ctx);
}

async function quickPing(ctx, ids) {
  try {
    const r = await api('POST', `/api/profiles/${ctx.pid}/ping`, ids ? { device_ids: ids } : {});
    toast(r.ping_unavailable ? t('Ping ist für die Weboberfläche nicht erlaubt – Status nur über offene Ports geprüft, nichts auf offline gesetzt. Abhilfe: díktyo aktualisieren (Update-Skript).')
      : t('Ping: {n} von {m} online', { n: r.online, m: r.checked }), !!r.ping_unavailable);
    return r;
  } catch (e) { toast(e.message, true); }
}

/* ---------------------------------------------------------------- Detailansicht mit Frontplatte */
async function topoDetail(ctx, did) {
  const P = `/api/profiles/${ctx.pid}`;
  const d = await api('GET', `${P}/devices/${did}`);
  const ports = d.ports, rj = ports.filter(p => !p.kind.startsWith('sfp')), sfp = ports.filter(p => p.kind.startsWith('sfp'));
  const twoRows = rj.length > 8, cols = twoRows ? Math.ceil(rj.length / 2) : rj.length;
  const PW = 36, PH = 30, PG = 8, LEFT = 190, SG = sfp.length ? 30 : 0;
  const sfpCols = twoRows ? Math.ceil(sfp.length / 2) : sfp.length;
  const chassisW = Math.max(420, LEFT + cols * (PW + PG) + SG + sfpCols * (PW + 8 + PG) + 30);
  const chassisH = twoRows ? 2 * PH + 3 * PG + 26 : PH + 2 * PG + 34;
  const CARD_W = 128, CARD_H = 44, LEVEL = 54, LEVELS = 4;
  // Wie viele Kartenebenen oben und unten gebraucht werden (bestimmt die Höhe der Zeichnung)
  const colOf = (p, i, list, off = 0) => (twoRows ? Math.floor(i / 2) : i) + off;
  const topOf = i => twoRows ? i % 2 === 0 : i % 2 === 0;
  const need = { top: -1, bot: -1 };
  [[rj, 0], [sfp, cols]].forEach(([list, off]) => list.forEach((p, i) => {
    if (!p.peer) return;
    const lvl = colOf(p, i, list, off) % LEVELS;
    if (topOf(i)) need.top = Math.max(need.top, lvl); else need.bot = Math.max(need.bot, lvl);
  }));
  const topH = need.top < 0 ? 20 : 40 + (need.top + 1) * LEVEL;
  const cx0 = 40, cy0 = 20 + topH;
  // Positionen der Ports
  const pos = {};
  // row = obere/untere Portreihe am Gerät, top = Seite der Karte; bei einer Reihe stehen alle Beschriftungen oben
  rj.forEach((p, i) => {
    const col = twoRows ? Math.floor(i / 2) : i, upper = !twoRows || i % 2 === 0;
    pos[p.id] = { x: cx0 + LEFT + col * (PW + PG), y: cy0 + 14 + (upper ? 0 : PH + PG), upper, top: topOf(i), col };
  });
  sfp.forEach((p, i) => {
    const col = twoRows ? Math.floor(i / 2) : i, upper = !twoRows || i % 2 === 0;
    pos[p.id] = { x: cx0 + LEFT + cols * (PW + PG) + SG + col * (PW + 8 + PG), y: cy0 + 14 + (upper ? 0 : PH + PG), upper, top: topOf(i), col: cols + col, sfp: true };
  });
  const botH = need.bot < 0 ? 30 : 40 + (need.bot + 1) * LEVEL;
  const VW = Math.max(760, chassisW + 80), VH = cy0 + chassisH + botH;
  // Karten der angeschlossenen Geräte: oben für die obere Portreihe, unten für die untere, gestaffelt in drei Ebenen
  const cards = [];
  ports.forEach(p => {
    if (!p.peer) return;
    const ps = pos[p.id], lvl = ps.col % LEVELS, w = ps.sfp ? PW + 8 : PW;
    const x = Math.min(VW - CARD_W - 10, Math.max(10, ps.x + w / 2 - CARD_W / 2));
    const y = ps.top ? cy0 - 40 - lvl * LEVEL - CARD_H : cy0 + chassisH + 40 + lvl * LEVEL;
    cards.push({ p, x, y, px: ps.x + w / 2, py: ps.top ? (ps.upper ? ps.y : ps.y - PG) : (ps.upper ? ps.y + PH + PG : ps.y + PH) });
  });
  const live = ports.some(p => p.live);
  const portCls = p => (p.peer ? 'conn' : p.live ? (p.live.oper === 'up' ? 'up' : 'down') : 'free') + (p.live?.oper === 'up' ? ' ' + speedCls(p.live.speed) : '');
  const speeds = new Set(ports.filter(p => p.live?.oper === 'up').map(p => speedCls(p.live.speed)));
  const wired = d.connected.filter(k => k.medium === 'lan' && !k.port_name), wl = d.connected.filter(k => k.medium === 'wlan' || k.medium === 'mesh'),
    vm = d.connected.filter(k => k.medium === 'virtual');
  const svgBody = `
    ${cards.map(c => `<path d="M${c.px},${c.py} L${c.px},${c.y < c.py ? c.y + CARD_H + 8 : c.y - 8} L${c.x + CARD_W / 2},${c.y < c.py ? c.y + CARD_H : c.y}" class="cline ${c.p.peer.direction === 'up' ? 'up' : ''}"/>`).join('')}
    <g class="chassis"><rect x="${cx0}" y="${cy0}" width="${chassisW}" height="${chassisH}" rx="6"/>
      <text x="${cx0 + 16}" y="${cy0 + 26}" class="ch-name">${esc(d.name.length > 20 ? d.name.slice(0, 19) + '…' : d.name)}</text>
      <text x="${cx0 + 16}" y="${cy0 + 44}" class="ch-sub">${esc(`${d.manufacturer} ${d.model}`.trim().slice(0, 26))}</text>
      <text x="${cx0 + 16}" y="${cy0 + 60}" class="ch-sub">${esc((d.ips[0] || {}).address || '')}</text>
      <circle cx="${cx0 + chassisW - 16}" cy="${cy0 + 14}" r="4" class="tn-dot ${statusCls(d.online)}"/></g>
    ${ports.map(p => { const ps = pos[p.id], w = ps.sfp ? PW + 8 : PW; return `<g class="port ${portCls(p)}${p.poe ? ' poe' : ''}" data-port="${p.id}" transform="translate(${ps.x},${ps.y})">
      <rect width="${w}" height="${PH}" rx="3"/>${ps.sfp ? '' : `<rect x="${w / 2 - 7}" y="${ps.upper ? PH - 7 : 0}" width="14" height="7" class="notch"/>`}
      <text x="${w / 2}" y="${ps.upper ? -5 : PH + 13}" text-anchor="middle" class="pnum">${esc(p.name)}</text>${p.poe ? `<text x="${w - 4}" y="11" text-anchor="end" class="poe-mark">⚡</text>` : ''}
      <title>${esc(p.name)}${p.peer ? ' → ' + esc(p.peer.device_name) : ''}</title></g>`; }).join('')}
    ${cards.map(c => { const pe = c.p.peer; return `<g class="pcard ${statusCls(null)}" data-dev="${pe.device_id}" data-port="${c.p.id}" transform="translate(${c.x},${c.y})">
      <rect width="${CARD_W}" height="${CARD_H}" rx="6" class="${pe.direction === 'up' ? 'card-up' : ''}"/>${icon(pe.type || 'other', 8, 11, 20)}
      <text x="34" y="18" class="tn-name sm">${esc(pe.device_name.length > 14 ? pe.device_name.slice(0, 13) + '…' : pe.device_name)}</text>
      <text x="34" y="33" class="tn-sub sm">${pe.direction === 'up' ? '↑ ' + t('Uplink') : esc(pe.ip || '')}</text></g>`; }).join('')}`;
  ctx.el.innerHTML = `<div class="topo-box" id="tbox"><div class="toolbar"><a class="btn sm" href="#/p/${ctx.pid}/topologie">← ${t('Gesamtansicht')}</a><b>${esc(d.name)}</b>
      <span class="muted small">${ports.length ? t('{n} Ports, {m} belegt', { n: ports.length, m: ports.filter(p => p.peer).length }) : ''}${live ? ' · ' + t('Status per SNMP') : ''}</span>
      <span class="grow"></span><button class="pri sm" id="pingall">${t('Schnell-Ping')}</button><button class="sm" id="fs">${t('Vollbild')}</button>
      <span class="legend topo-legend"><span><i class="lg conn"></i>${t('belegt')}</span>${live ? `<span><i class="lg up"></i>${t('Link, Gerät unbekannt')}</span><span><i class="lg down"></i>${t('kein Link')}</span>` : `<span><i class="lg free"></i>${t('frei')}</span>`}
      ${speeds.has('sp-slow') ? `<span><i class="lg sp-slow"></i>${t('10/100 Mbit/s')}</span>` : ''}${speeds.has('sp-fast') ? `<span><i class="lg sp-fast"></i>${t('ab 2,5 Gbit/s')}</span>` : ''}</span></div>
    <div class="topo-wrap detail">${ports.length ? `<svg viewBox="0 0 ${VW} ${VH}" class="topo face">${svgBody}</svg>` : `<div class="panel empty-box">${t('Dieses Gerät hat keine Ports. Ports kommen aus dem Katalogmodell oder lassen sich im Gerätedialog anlegen.')}</div>`}
      <aside class="topo-side panel" id="side">${d.uplink && !d.uplink.local_port_id ? `<p class="small"><b>${t('Uplink')}:</b> ${esc(uplinkText(d.uplink))}</p>` : ''}
        ${[[t('WLAN / Mesh'), wl], [t('Virtuell'), vm], [t('LAN ohne Port'), wired]].filter(([, l]) => l.length).map(([n, l]) => `<details open><summary>${n} (${l.length})</summary>
          <ul class="clist">${l.map(k => `<li data-dev="${k.id}"><span class="dot ${statusCls(null)}"></span>${esc(k.name)} <span class="mono muted small">${esc(k.ip)}</span></li>`).join('')}</ul></details>`).join('')
        || `<p class="muted small">${t('Klicke auf einen Port oder ein Gerät.')}</p>`}<div id="pinfo"></div></aside></div></div>`;
  fullscreenToggle($('#tbox', ctx.el), $('#fs', ctx.el));
  // Online-Status der Karten aus der Geräteliste
  const { devices } = await api('GET', `${P}/devices`);
  const on = Object.fromEntries(devices.map(x => [x.id, x.online]));
  $$('[data-dev]', ctx.el).forEach(el => {
    const o = on[+el.dataset.dev];
    el.classList.remove('unk'); el.classList.add(statusCls(o));
    const dot = $('.dot', el); if (dot) dot.className = `dot ${o == null ? '' : o ? 'on' : 'off'}`;
  });
  const info = pid_ => {
    const p = ports.find(x => x.id === pid_);
    $$('.port', ctx.el).forEach(g => g.classList.toggle('sel', +g.dataset.port === pid_));
    const pe = p.peer, lv = p.live;
    $('#pinfo', ctx.el).innerHTML = `<h4>${t('Port')} ${esc(p.name)}</h4><div class="kvt2">
      ${[[t('Art'), `${esc(p.kind.toUpperCase())} ${esc(p.speed)}${p.poe ? ' · PoE' : ''}`],
        lv ? [t('Link'), lv.admin === 'down' ? `<span class="offc">${t('abgeschaltet')}</span>` : lv.oper === 'up' ? `<span class="${speedCls(lv.speed) ? 'sp-txt-' + speedCls(lv.speed).slice(3) : 'okc'}">${fmtLink(lv.speed)}</span>` : `<span class="offc">${t('kein Link')}</span>`] : null,
        lv && lv.in_bps != null ? ['↓ / ↑', `${fmtBps(lv.in_bps)} / ${fmtBps(lv.out_bps)}`] : null,
        lv && lv.macs ? [t('gelernt'), t('{n} MAC-Adressen', { n: lv.macs })] : null,
        lv && lv.lldp ? ['LLDP', `${esc(lv.lldp.name)}${lv.lldp.port ? ' · ' + esc(lv.lldp.port) : ''}`] : null,
        [t('Verbunden mit'), pe ? `<b>${esc(pe.device_name)}</b>${pe.direction === 'up' ? ` <span class="badge">${t('Uplink')}</span>` : ''}` : '–'],
        pe ? [t('IP'), esc(pe.ip)] : null, pe ? [t('MAC'), esc(pe.mac)] : null].filter(Boolean).map(([k, v]) => `<div><span>${k}</span><span class="mono">${v}</span></div>`).join('')}</div>
      ${pe ? `<div class="row" style="margin-top:8px"><button class="sm" data-open="${pe.device_id}">${t('Gerät öffnen')}</button>
        <a class="btn sm" href="#/p/${ctx.pid}/topologie/${pe.device_id}">${t('Detailansicht')}</a></div>` : ''}<div id="portact"></div>`;
    const ob = $('[data-open]', ctx.el); if (ob) ob.onclick = () => deviceDialog(ctx, +ob.dataset.open);
    if (lv) actionsBox(ctx, did, $('#portact', ctx.el), p.port_no);
  };
  $$('.port', ctx.el).forEach(g => g.addEventListener('click', () => info(+g.dataset.port)));
  $$('.pcard', ctx.el).forEach(g => g.addEventListener('click', () => info(+g.dataset.port)));
  $$('.pcard', ctx.el).forEach(g => g.addEventListener('dblclick', () => { location.hash = `#/p/${ctx.pid}/topologie/${g.dataset.dev}`; }));
  $$('.clist li', ctx.el).forEach(li => li.onclick = () => deviceDialog(ctx, +li.dataset.dev));
  $('#pingall', ctx.el).onclick = async ev => {
    ev.target.disabled = true;
    await quickPing(ctx, [did, ...ports.filter(p => p.peer).map(p => p.peer.device_id), ...d.connected.map(k => k.id)]);
    ctx.reload();
  };
}

window.INV.topologie = tabTopology;

/* ---------------------------------------------------------------- Filter der Topologie */
const TOPO_FILTER_GROUPS = [['location', 'Standort'], ['vlan', 'VLAN'], ['group', 'Eigene Gruppe'], ['tag', 'Tag']];
function topoFilterOptions(f, cur) {
  const opt = (v, l) => `<option value="${h(v)}"${v === cur ? ' selected' : ''}>${h(l)}</option>`;
  return opt('', t('Alles')) + opt('infra:', t('Nur Infrastruktur')) + opt('offline:', t('Nur offline (mit Weg dorthin)'))
    + TOPO_FILTER_GROUPS.filter(([k]) => (f[k] || []).length).map(([k, l]) => `<optgroup label="${t(l)}">${f[k].map(x => opt(`${k}:${x.value}`, x.label)).join('')}</optgroup>`).join('');
}
function topoFilterLabel(f, cur) {
  if (cur.kind === 'infra') return t('Nur Infrastruktur');
  if (cur.kind === 'offline') return t('Nur offline (mit Weg dorthin)');
  const g = TOPO_FILTER_GROUPS.find(([k]) => k === cur.kind);
  const x = (f[cur.kind] || []).find(y => y.value === cur.value);
  return `${t(g ? g[1] : cur.kind)}: ${x ? x.label : cur.value}`;
}

/* ---------- Internetanschluss: Anbieter (Katalog nach Ländern), Vertrag, eigenes Logo ---------- */
const ISP_TECH = { dsl: 'DSL / VDSL', cable: 'Kabel', fiber: 'Glasfaser', mobile: 'Mobilfunk (LTE/5G)', satellite: 'Satellit', other: 'Sonstiges' };
const ispColor = c => /^#[0-9a-f]{6}$/i.test(c || '') ? c : '#6B7280';
const ispInk = c => { const n = parseInt(ispColor(c).slice(1), 16), l = (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)); return l > 160 ? '#111' : '#fff'; };
const ispMbit = v => v == null ? '' : `${(+v).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE')}`;
const ispBooked = i => i && (i.down_mbit != null || i.up_mbit != null) ? `${ispMbit(i.down_mbit) || '–'}/${ispMbit(i.up_mbit) || '–'} Mbit/s` : '';
// Logo bzw. farbiges Kürzel als HTML (Topologie B, Dialog)
function ispBadgeHtml(i, size = 28) {
  if (i?.logo) return `<img class="isp-logo" src="${h(i.logo)}" alt="${h(i.name)}" style="width:${size}px;height:${size}px">`;
  const s = (i?.short || '?').slice(0, 4);
  return `<span class="isp-badge" style="width:${size}px;height:${size}px;background:${ispColor(i?.color)};color:${ispInk(i?.color)};font-size:${Math.round(size * (s.length > 2 ? .3 : .42))}px">${h(s)}</span>`;
}
// dasselbe als SVG (Topologie A)
function ispBadgeSvg(i, x, y, size = 24) {
  if (i?.logo) return `<image href="${h(i.logo)}" x="${x}" y="${y}" width="${size}" height="${size}" preserveAspectRatio="xMidYMid meet"/>`;
  const s = (i?.short || '?').slice(0, 4);
  return `<rect x="${x}" y="${y}" width="${size}" height="${size}" rx="${size / 4}" fill="${ispColor(i?.color)}"/>
    <text x="${x + size / 2}" y="${y + size / 2 + size * .15}" text-anchor="middle" font-weight="700" font-size="${size * (s.length > 2 ? .3 : .42)}" fill="${ispInk(i?.color)}">${h(s)}</text>`;
}
function ispTooltip(n) {
  const i = n.isp, L = [];
  if (i) {
    L.push(`${i.name}${i.tariff ? ` – ${i.tariff}` : ''}`);
    if (i.tech) L.push(t(ISP_TECH[i.tech] || i.tech));
    if (ispBooked(i)) L.push(t('Gebucht: {v}', { v: ispBooked(i) }));
  }
  if (n.max_down) {
    const pct = i?.down_mbit ? ` (${Math.round(n.max_down / 1e4 / i.down_mbit)} %)` : '';
    L.push(t('Leitung: {v}', { v: `${fmtBps(n.max_down)}${n.max_up ? ` / ${fmtBps(n.max_up)}` : ''}${pct}` }));
  }
  L.push(n.source ? t('Quelle: {n}', { n: n.source }) : t('Kein WAN-Status – FRITZ!Box-Integration einrichten'));
  return L.join('\n');
}
function ispSub(n) {
  const st = n.online === 1 ? t('verbunden') : n.online === 0 ? t('getrennt') : t('Status unbekannt');
  const b = ispBooked(n.isp);
  // gebuchte Bandbreite statt „verbunden“ – den Status zeigt schon der Punkt
  return b ? `${b}${n.online === 0 ? ` · ${st}` : ''}` : `${st}${n.max_down ? ` · ${fmtBps(n.max_down)}` : ''}`;
}

async function ispDialog(ctx, node) {
  const [cat, cur] = await Promise.all([api('GET', '/api/isp/catalog'), api('GET', `/api/profiles/${ctx.pid}/internet`)]);
  const i = cur.internet || {}, ro = ctx.canEdit ? '' : 'disabled';
  let logo = i.logo || '';
  const cname = c => LANG === 'en' ? c.name_en : c.name_de;
  const country0 = i.country || (cat.countries.find(c => c.providers.some(p => p.id === i.provider)) || {}).code || (LANG === 'en' ? 'GB' : 'DE');
  const provOpts = cc => {
    const c = cat.countries.find(x => x.code === cc) || cat.countries[0], eu = cat.countries.find(x => x.code === 'EU');
    return [...c.providers, ...(cc === 'EU' ? [] : eu.providers)].map(p => `<option value="${p.id}" data-color="${p.color}" ${p.id === i.provider ? 'selected' : ''}>${h(t(p.name))}</option>`).join('');
  };
  const line = node?.max_down ? `<p class="muted small">${t('Laut Router synchronisiert die Leitung mit {d} ↓ / {u} ↑.', { d: fmtBps(node.max_down), u: node.max_up ? fmtBps(node.max_up) : '–' })}</p>` : '';
  const res = await dialog(t('Internetanschluss'), `
    <p class="muted small">${t('Anbieter und gebuchte Bandbreite erscheinen am Internet-Knoten der Topologie. Logos von Anbietern liefert díktyo nicht mit (Markenrecht) – stattdessen ein farbiges Kürzel; ein eigenes Logo kannst du unten hochladen, es bleibt in deiner Datenbank.')}</p>
    <div class="row isp-prev" style="gap:12px;align-items:center;margin:6px 0 12px"><span data-prev></span><b data-pname></b></div>
    <div class="grid2">
      <label>${t('Land')}<select name="country" ${ro}>${cat.countries.map(c => `<option value="${c.code}" ${c.code === country0 ? 'selected' : ''}>${h(cname(c))}</option>`).join('')}</select></label>
      <label>${t('Anbieter')}<select name="provider" ${ro}><option value="">${t('– keiner –')}</option>${provOpts(country0)}</select></label>
      <label>${t('Name (optional, z. B. Stadtwerke)')}<input name="name" maxlength="60" value="${h(i.provider === 'other' || (i.name && !cat.countries.some(c => c.providers.some(p => p.name === i.name))) ? i.name || '' : '')}" ${ro}></label>
      <label>${t('Anschlussart')}<select name="tech" ${ro}><option value="">–</option>${cat.tech.map(k => `<option value="${k}" ${k === i.tech ? 'selected' : ''}>${t(ISP_TECH[k])}</option>`).join('')}</select></label>
      <label>${t('Download (Mbit/s, laut Vertrag)')}<input name="down_mbit" inputmode="decimal" value="${i.down_mbit ?? ''}" placeholder="${t('z. B. 250')}" ${ro}></label>
      <label>${t('Upload (Mbit/s, laut Vertrag)')}<input name="up_mbit" inputmode="decimal" value="${i.up_mbit ?? ''}" placeholder="${t('z. B. 40')}" ${ro}></label>
      <label>${t('Tarif (optional)')}<input name="tariff" maxlength="80" value="${h(i.tariff || '')}" ${ro}></label>
      <label>${t('Vertragsende (optional)')}<input type="date" name="contract_end" value="${h(i.contract_end || '')}" ${ro}></label>
    </div>${line}
    ${ctx.canEdit ? `<div class="row" style="gap:8px;margin-top:8px"><button type="button" class="sm" data-pick>${t('Eigenes Logo hochladen …')}</button><input type="file" data-logo accept="image/png,image/jpeg,image/webp,image/svg+xml" hidden>
      <button type="button" class="sm" data-nologo style="display:${logo ? '' : 'none'}">${t('Logo entfernen')}</button><span class="muted small">${t('PNG, JPEG, WebP oder SVG, höchstens 150 KB')}</span></div>` : ''}`, {
    wide: true, ok: ctx.canEdit ? t('Speichern') : null,
    onOk: async f => { const v = fd(f); await api('PUT', `/api/profiles/${ctx.pid}/internet`, { ...v, logo }); return 'saved'; },
    onOpen: f => {
      const sel = n => $(`[name=${n}]`, f);
      const prev = () => {
        const o = sel('provider').selectedOptions[0], name = sel('name').value.trim() || (o && o.value ? o.textContent : '');
        const p = cat.countries.flatMap(c => c.providers).find(x => x.id === sel('provider').value);
        $('[data-prev]', f).innerHTML = name ? ispBadgeHtml({ logo, name, short: p && p.id !== 'other' ? p.short : name.slice(0, 2), color: p?.color }, 36) : '';
        $('[data-pname]', f).textContent = name;
      };
      sel('country').addEventListener('change', () => { sel('provider').innerHTML = `<option value="">${t('– keiner –')}</option>${provOpts(sel('country').value)}`; prev(); });
      sel('provider').addEventListener('change', prev); sel('name').addEventListener('input', prev);
      const up = $('[data-logo]', f), nl = $('[data-nologo]', f);
      const pk = $('[data-pick]', f); if (pk) pk.onclick = () => up.click();
      if (up) up.onchange = () => {
        const file = up.files[0]; if (!file) return;
        if (file.size > 150000) { toast(t('Logo ist zu groß (höchstens 150 KB)'), true); return; }
        const r = new FileReader(); r.onload = () => { logo = r.result; nl.style.display = ''; prev(); }; r.readAsDataURL(file);
      };
      if (nl) nl.onclick = () => { logo = ''; nl.style.display = 'none'; prev(); };
      prev();
    },
  });
  if (res === 'saved' && ctx.reload) ctx.reload();
}
