'use strict';
/* Topologie B: Hybrid-Ansicht von oben nach unten.
   Infrastruktur als Graph (Internet → Router → Switch/Access Points → Hosts), Endgeräte je Gerät und Verbindungsart als
   kompakte Gruppen-Karte: zugeklappt ein Zähler mit Statuspunkten, aufgeklappt ein Raster aus Mini-Kacheln (offline zuerst,
   rot umrandet). Werte an den Verbindungen als Pille auf der Linie. Klick auf Gerät oder Gruppe öffnet rechts eine
   durchsuchbare, sortierbare Liste. Farben und Linienmuster wie in der Topologie (Theme-Variablen, MSTYLE). */
const TB = { NW: 240, NH: 76, IW: 220, IH: 64, TW: 178, TH: 50, TG: 6, GX: 36, GY: 96, MAXT: 24 };
const TB_INFRA = new Set(['router', 'modem', 'firewall', 'switch', 'ap', 'mesh', 'repeater', 'powerline', 'hypervisor']);
const TB_CLUSTER = { wlan: '{n} WLAN-Geräte', virtual: '{n} VMs / Container', lan: '{n} LAN-Geräte', radio: '{n} Funkgeräte', vpn: '{n} VPN-Teilnehmer',
  powerline: '{n} Powerline-Geräte', mesh: '{n} Mesh-Geräte', loose: '{n} ohne Verbindung' };
const TB_CICON = { wlan: 'phone', virtual: 'vm', lan: 'computer', radio: 'sensor', vpn: 'vpn', powerline: 'powerline', mesh: 'mesh', loose: 'other' };

const tbIcon = (type, s = 20) => `<svg class="tb-ic" viewBox="0 0 24 24" width="${s}" height="${s}" aria-hidden="true"><path d="${ICON[type] || ICON.other}"/></svg>`;
const tbDot = o => `<i class="tb-dot ${statusCls(o)}"></i>`;
const tbRate = (d, u) => `↓${fmtBpsShort(d)} ↑${fmtBpsShort(u)}`;
// WLAN-Signal: 4 Balken, Stufe nach dBm (≥ −60 sehr gut, ≥ −67 gut, ≥ −75 mäßig, darunter schwach); nur online
const tbSigLvl = v => v >= -60 ? 4 : v >= -67 ? 3 : v >= -75 ? 2 : 1;
const tbSigName = v => t(['', 'schwach', 'mäßig', 'gut', 'sehr gut'][tbSigLvl(v)]);
const tbHasSig = n => n.signal != null && n.online !== 0;
const tbSig = (n, num = true) => {
  if (!tbHasSig(n)) return '';
  const l = tbSigLvl(n.signal);
  const bars = [1, 2, 3, 4].map(i => `<rect x="${(i - 1) * 4}" y="${12 - i * 3}" width="3" height="${i * 3}" rx=".6" class="${i <= l ? 'on' : ''}"/>`).join('');
  return `<span class="tb-sig q${l}" title="${h(`${t('WLAN-Signal')}: ${n.signal} dBm (${tbSigName(n.signal)})${n.signal_src ? ` · ${n.signal_src}` : ''}`)}"><svg width="15" height="12" viewBox="0 0 15 12" aria-hidden="true">${bars}</svg>${num ? `<span>${n.signal}</span>` : ''}</span>`;
};
const tbMatch = (n, q) => !!q && [n.name, n.ip, n.mac, n.hostname].some(v => (v || '').toLowerCase().includes(q));

/* Baum aus der Topologie-API: Infrastruktur bleibt Knoten, alle übrigen Kinder werden je Verbindungsart zu einer Gruppe */
function tbModel(data, open) {
  const byId = Object.fromEntries(data.nodes.map(n => [n.id, n]));
  const kids = {}, inc = {};
  data.edges.forEach(e => { if (!byId[e.source] || !byId[e.target]) return; (kids[e.source] ||= []).push(e); inc[e.target] = e; });
  const isBack = n => n.kind === 'internet' || (kids[n.id] || []).some(e => byId[e.target].kind !== 'group') || TB_INFRA.has(n.type);
  const cluster = (id, medium, items, parent) => {
    items.sort((a, b) => (a.n.online === 0 ? 0 : 1) - (b.n.online === 0 ? 0 : 1) || a.n.name.localeCompare(b.n.name));
    const isOpen = id in open ? open[id] : items.length <= 6;
    const cols = items.length <= 1 ? 1 : items.length <= 6 ? 2 : 3;
    const tiles = Math.min(items.length, TB.MAXT) + (items.length > TB.MAXT ? 1 : 0), rows = Math.ceil(tiles / cols);
    return { id, kind: 'cluster', medium, items, open: isOpen, cols, parent, kids: [],
      w: isOpen ? 20 + cols * TB.TW + (cols - 1) * TB.TG : TB.NW, h: isOpen ? 48 + rows * TB.TH + (rows - 1) * TB.TG + 10 : TB.NH };
  };
  const build = (n, parent) => {
    const t = { id: n.id, kind: n.kind === 'internet' ? 'inet' : 'dev', n, parent, edge: inc[n.id] || null, kids: [],
      w: n.kind === 'internet' ? TB.IW : TB.NW, h: n.kind === 'internet' ? TB.IH : TB.NH };
    const leaves = {};
    for (const e of kids[n.id] || []) {
      const c = byId[e.target];
      if (c.kind === 'group') continue;  // mit expanded=* gibt es keine zugeklappten Gruppen
      if (isBack(c)) t.kids.push(build(c, t)); else (leaves[e.medium] ||= []).push({ n: c, e });
    }
    Object.entries(leaves).forEach(([m, items]) => t.kids.push(cluster(`c${n.id}:${m}`, m, items, t)));
    return t;
  };
  const roots = [], loose = [];
  data.nodes.forEach(n => {
    if (inc[n.id] || n.kind === 'group') return;
    if (isBack(n)) roots.push(build(n, null)); else loose.push({ n, e: null });
  });
  roots.sort((a, b) => (a.kind === 'inet' ? 0 : 1) - (b.kind === 'inet' ? 0 : 1));
  if (loose.length) roots.push(cluster('cloose', 'loose', loose, null));
  return roots;
}

/* Ebenen von oben nach unten; jedes Kind bekommt so viel Breite, wie sein Teilbaum braucht */
function tbLayout(roots) {
  const rowH = [];
  const measure = (t, d) => {
    t.d = d; rowH[d] = Math.max(rowH[d] || 0, t.h);
    t.cw = t.kids.reduce((s, k) => s + measure(k, d + 1), 0) + TB.GX * Math.max(0, t.kids.length - 1);
    return (t.sw = Math.max(t.w, t.cw));
  };
  roots.forEach(r => measure(r, 0));
  const ys = []; let y = 0;
  rowH.forEach((hh, d) => { ys[d] = y; y += hh + TB.GY; });
  const place = (t, x0) => {
    t.x = x0 + (t.sw - t.w) / 2; t.y = ys[t.d];
    let x = x0 + (t.sw - t.cw) / 2;
    t.kids.forEach(k => { place(k, x); x += k.sw + TB.GX; });
  };
  let x = 0;
  roots.forEach(r => { place(r, x); x += r.sw + TB.GX * 2; });
  return { W: Math.max(1, x - TB.GX * 2), H: Math.max(1, y - TB.GY) };
}

const tbAll = roots => { const out = []; const walk = t => { out.push(t); t.kids.forEach(walk); }; roots.forEach(walk); return out; };

function tbEdgeText(k) {
  if (k.kind === 'cluster') {
    const rs = k.items.map(x => x.e).filter(Boolean);
    if (rs.some(e => e.down_bps != null || e.up_bps != null)) return tbRate(rs.reduce((s, e) => s + (e.down_bps || 0), 0), rs.reduce((s, e) => s + (e.up_bps || 0), 0));
    const day = rs.reduce((s, e) => s + (e.today_bytes || 0), 0);
    return day ? `Σ ${fmtBytes(day)} / 24 h` : '';
  }
  const e = k.edge;
  if (!e) return '';
  if (e.medium === 'wan') return e.rx_bps != null ? tbRate(e.rx_bps, e.tx_bps) : e.connected === 0 ? t('getrennt') : '';
  const port = e.lag ? (() => { const sp = e.lag_speeds || []; return `LAG ${sp.length === e.lag && sp.every(x => x === sp[0]) && sp[0] ? `${e.lag}×${sp[0]}` : `${e.lag}×`}`; })() : e.label;
  return [/^\d+$/.test(port || '') ? `Port ${port}` : port, e.down_bps != null || e.up_bps != null ? tbRate(e.down_bps, e.up_bps) : ''].filter(Boolean).join(' · ');
}

function tbHtml(roots, size, q) {
  const all = tbAll(roots);
  let paths = '', pills = '';
  all.forEach(p => p.kids.forEach((k, i) => {
    const n = p.kids.length, spread = Math.min(22, p.w * .7 / Math.max(1, n));
    const x1 = p.x + p.w / 2 + (i - (n - 1) / 2) * spread, y1 = p.y + p.h, x2 = k.x + k.w / 2, y2 = k.y, dy = (y2 - y1) / 2;
    const d = `M${x1.toFixed(1)},${y1} C${x1.toFixed(1)},${y1 + dy} ${x2.toFixed(1)},${y2 - dy} ${x2.toFixed(1)},${y2}`;
    const medium = k.kind === 'cluster' ? k.medium : k.edge?.medium || 'lan';
    if (medium === 'wan') {
      const e = k.edge;
      paths += `<path d="${d}" class="wan ${e.connected === 1 ? 'up' : e.connected === 0 ? 'down' : 'unk'}"/>`;
    } else {
      const [col, dash] = MSTYLE[medium] || MSTYLE.lan;
      const wd = k.edge?.lag ? 4 : 1.8;
      paths += `<path d="${d}" fill="none" stroke="${col}" stroke-width="${wd}" stroke-dasharray="${dash}" opacity=".9"/>`;
    }
    const txt = tbEdgeText(k);
    if (txt) {  // Pille bei 60 % der Linie: dort haben Geschwister-Linien schon ihren eigenen Platz
      const s = .6, u = 1 - s, bx = u ** 3 * x1 + 3 * u * u * s * x1 + 3 * u * s * s * x2 + s ** 3 * x2, by = u ** 3 * y1 + 3 * u * u * s * (y1 + dy) + 3 * u * s * s * (y2 - dy) + s ** 3 * y2;
      pills += `<span class="tb-pill${medium === 'wan' ? ' wan' : ''}" style="left:${bx.toFixed(1)}px;top:${by.toFixed(1)}px">${h(txt)}</span>`;
    }
  }));
  const box = (t, inner, cls, attrs) => `<div class="${cls}" ${attrs} style="left:${t.x}px;top:${t.y}px;width:${t.w}px;height:${t.h}px">${inner}</div>`;
  const nodes = all.map(t => {
    if (t.kind === 'inet') {
      const n = t.n;
      return box(t, `${n.isp ? ispBadgeHtml(n.isp, 26) : tbIcon('globe', 24)}<div class="tb-txt"><b>${h(n.isp ? n.isp.name : t_('Internet'))}</b><small>${h(ispSub(n))}</small></div>${tbDot(n.online)}`,
        `tb-node inet ${statusCls(n.online)}`, `data-inet title="${h(ispTooltip(n))}"`);
    }
    if (t.kind === 'dev') {
      const n = t.n, ports = n.ports_total ? `<span class="tb-ports">${n.ports_used}/${n.ports_total}</span>` : tbSig(n);
      return box(t, `${tbIcon(n.type, 24)}<div class="tb-txt"><b>${h(n.name)}</b><small>${h(n.model || typeName(n.type))}</small>
          <small class="mono">${h(n.ip || '')}</small></div>${tbDot(n.online)}${ports}${n.fw_update ? `<span class="tb-fw" title="${h(t_('Firmware-Update verfügbar'))}">⬆</span>` : ''}`,
        `tb-node ${statusCls(n.online)}${tbMatch(n, q) ? ' hit' : ''}${tabTopoB.cur?.sel?.id === t.id ? ' sel' : ''}`, `data-node="${h(t.id)}" data-dev="${n.device_id}"`);
    }
    const on = t.items.filter(x => x.n.online === 1).length, off = t.items.filter(x => x.n.online === 0).length;
    const head = `<div class="tb-chead" data-list="${h(t.id)}">${tbIcon(TB_CICON[t.medium] || 'other', 18)}<b>${h(t_(TB_CLUSTER[t.medium] || '{n} Geräte', { n: t.items.length }))}</b>
        <span class="tb-ccount">${off ? `<span class="off">${t_('{n} offline', { n: off })}</span>` : `<span class="on">${t_('{n} online', { n: on })}</span>`}</span>
        <button type="button" class="tb-tog" data-toggle="${h(t.id)}" title="${h(t.open ? t_('Zuklappen') : t_('Aufklappen'))}">${t.open ? '−' : '+'}</button></div>`;
    if (!t.open) {
      const dots = t.items.slice(0, 40).map(x => tbDot(x.n.online)).join('');
      return box(t, `${head}<div class="tb-dots">${dots}${t.items.length > 40 ? `<small>+${t.items.length - 40}</small>` : ''}</div>`,
        `tb-clu closed${t.items.some(x => tbMatch(x.n, q)) ? ' hit' : ''}${off ? ' has-off' : ''}`, `data-clu="${h(t.id)}"`);
    }
    const tiles = t.items.slice(0, TB.MAXT).map(({ n, e }) => {
      const meta = e && (e.down_bps != null || e.up_bps != null) ? tbRate(e.down_bps, e.up_bps) : e?.today_bytes ? `Σ ${fmtBytes(e.today_bytes)}` : n.lqi != null ? `LQI ${n.lqi}` : e?.label || '';
      return `<div class="tb-tile ${statusCls(n.online)}${tbMatch(n, q) ? ' hit' : ''}${tbHasSig(n) ? ' has-sig' : ''}" data-tdev="${n.device_id}" title="${h([n.name, n.ip, n.mac].filter(Boolean).join(' · '))}">
        ${tbIcon(n.type, 18)}<div class="tb-txt"><b>${tbDot(n.online)}${h(n.name)}</b><small class="mono">${h(n.ip || typeName(n.type))}</small></div>${meta ? `<span class="tb-meta">${h(meta)}</span>` : ''}${tbSig(n)}</div>`;
    }).join('') + (t.items.length > TB.MAXT ? `<button type="button" class="tb-more" data-list="${h(t.id)}">${t_('+{n} weitere – Liste', { n: t.items.length - TB.MAXT })}</button>` : '');
    return box(t, `${head}<div class="tb-grid" style="grid-template-columns:repeat(${t.cols},${TB.TW}px)">${tiles}</div>`,
      `tb-clu${off ? ' has-off' : ''}`, `data-clu="${h(t.id)}"`);
  }).join('');
  return `<svg class="tb-edges" width="${size.W}" height="${size.H}" viewBox="0 0 ${size.W} ${size.H}" aria-hidden="true">${paths}</svg>${pills}${nodes}`;
}
const t_ = (s, v) => t(s, v);  // `t` ist in tbHtml auch der Name der Baumknoten

/* Rechte Leiste: Gerät mit seinen direkten Anschlüssen oder eine Gruppe als durchsuchbare, sortierbare Tabelle */
function tbRows(node) {
  if (node.kind === 'cluster') return node.items.map(x => ({ n: x.n, e: x.e }));
  return node.kids.flatMap(k => k.kind === 'cluster' ? k.items.map(x => ({ n: x.n, e: x.e })) : k.kind === 'dev' ? [{ n: k.n, e: k.edge }] : []);
}
const TB_SORT = {
  st: r => r.n.online === 0 ? 0 : r.n.online == null ? 1 : 2,
  name: r => r.n.name.toLowerCase(),
  ip: r => (r.n.ip || '').split('.').map(x => x.padStart(3, '0')).join('.'),
  con: r => `${r.e?.medium || ''} ${r.e?.label || ''}`,
  tp: r => -((r.e?.down_bps || 0) + (r.e?.up_bps || 0) + (r.e?.today_bytes || 0)),
  seen: r => r.n.last_seen || '',
  sig: r => tbHasSig(r.n) ? -r.n.signal : 999,  // stärkstes Signal zuerst, ohne Wert ans Ende
};
function tbDrawerTable(node, view) {
  const rows = tbRows(node);
  const q = (view.q || '').toLowerCase();
  const list = rows.filter(r => !q || tbMatch(r.n, q)).sort((a, b) => {
    const f = TB_SORT[view.sort] || TB_SORT.st, x = f(a), y = f(b);
    return (x < y ? -1 : x > y ? 1 : 0) * (view.dir || 1) || TB_SORT.st(a) - TB_SORT.st(b) || a.n.name.localeCompare(b.n.name);
  });
  const anyTp = rows.some(r => r.e && (r.e.down_bps != null || r.e.up_bps != null || r.e.today_bytes));
  const anySig = rows.some(r => tbHasSig(r.n));
  const th = (k, l) => `<th data-sort="${k}" class="${view.sort === k ? 'on' : ''}">${l}${view.sort === k ? (view.dir === -1 ? ' ▾' : ' ▴') : ''}</th>`;
  return `<table class="tb-table"><thead><tr>${th('st', t('Status'))}${th('name', t('Name'))}${th('ip', t('IP'))}${th('con', t('Verbindung'))}${anySig ? th('sig', t('Signal')) : ''}${anyTp ? th('tp', t('Durchsatz')) : ''}${th('seen', t('zuletzt gesehen'))}</tr></thead>
    <tbody>${list.map(({ n, e }) => `<tr class="${statusCls(n.online)}" data-rdev="${n.device_id}"><td>${tbDot(n.online)}</td><td><b>${h(n.name)}</b><small>${h(typeName(n.type))}</small></td>
      <td class="mono">${h(n.ip || '–')}</td><td>${e ? `${h(t(MEDIUM_SHORT[e.medium] || e.medium || ''))}${e.label ? ` · ${h(e.label)}` : ''}` : n.lqi != null ? `LQI ${n.lqi}` : '–'}</td>
      ${anySig ? `<td class="mono nowrap">${tbHasSig(n) ? `${tbSig(n, false)} ${n.signal} dBm` : '–'}</td>` : ''}
      ${anyTp ? `<td class="mono">${e && (e.down_bps != null || e.up_bps != null) ? h(tbRate(e.down_bps, e.up_bps)) : e?.today_bytes ? `Σ ${h(fmtBytes(e.today_bytes))}` : '–'}</td>` : ''}
      <td>${n.online === 0 && n.last_seen ? h(ago(n.last_seen)) : n.online === 1 ? `<span class="muted">${t('jetzt')}</span>` : '–'}</td></tr>`).join('')}</tbody></table>
    ${list.length ? '' : `<p class="muted small">${t('Kein Treffer.')}</p>`}`;
}
function tbDrawerHtml(ctx, node, view) {
  const rows = tbRows(node);
  let head;
  if (node.kind === 'cluster') {
    const par = node.parent?.n?.name;
    head = `<div class="tb-dh">${tbIcon(TB_CICON[node.medium] || 'other', 22)}<div><b>${h(t(TB_CLUSTER[node.medium] || '{n} Geräte', { n: node.items.length }))}</b>
      <small>${par ? h(t('an {n}', { n: par })) : ''}</small></div><button type="button" class="sm link" data-dclose>✕</button></div>`;
  } else {
    const n = node.n;
    head = `<div class="tb-dh">${tbIcon(n.type, 22)}<div><b>${h(n.name)}</b><small>${h(n.model || typeName(n.type))}</small></div><button type="button" class="sm link" data-dclose>✕</button></div>
      <div class="kvt2">${[[t('Status'), `${tbDot(n.online)} ${n.online ? t('online') : n.online === 0 ? t('offline') : t('noch nicht geprüft')}`], [t('IP'), h(n.ip)], [t('MAC'), h(n.mac)],
        [t('WLAN-Signal'), tbHasSig(n) ? `${tbSig(n, false)} ${n.signal} dBm · ${h(tbSigName(n.signal))}` : ''],
        [t('Ports'), n.ports_total ? `${n.ports_used}/${n.ports_total}` : ''], [t('Standort'), h(n.location)],
        [t('zuletzt gesehen'), n.online === 0 && n.last_seen ? h(ago(n.last_seen)) : '']].filter(r => r[1]).map(([k, v]) => `<div><span>${k}</span><span class="mono">${v}</span></div>`).join('')}</div>
      <div class="row" style="margin:10px 0"><button type="button" class="sm" data-ddev="${n.device_id}">${ctx.canEdit ? t('Bearbeiten') : t('Details')}</button>
        ${n.ports_total || node.kids.length ? `<a class="btn sm" href="#/p/${ctx.pid}/topologie/${n.device_id}">${t('Detailansicht')}</a>` : ''}
        <button type="button" class="sm" data-dping="${n.device_id}">${t('Ping')}</button></div>`;
  }
  return `${head}${rows.length ? `<input type="search" class="tb-dq" placeholder="${h(t('Name, IP oder MAC filtern …'))}" value="${h(view.q || '')}">
    <div class="tb-dtab">${tbDrawerTable(node, view)}</div>` : `<p class="muted small">${t('Keine direkt angeschlossenen Endgeräte.')}</p>`}`;
}

async function tabTopoB(ctx) {
  mstyleNow();
  await meta(ctx.pid);
  const P = `/api/profiles/${ctx.pid}`;
  const S = tabTopoB.st[ctx.pid] ||= { open: {}, view: null, sel: null, q: '', dv: { q: '', sort: 'st', dir: 1 } };
  tabTopoB.cur = S;
  const traffic = () => { try { return localStorage.getItem('dk_topo_traffic') === '1'; } catch { return false; } };
  const load = () => api('GET', `${P}/topology?expanded=*${traffic() ? '&traffic=1' : ''}`);
  let data = await load();
  if (!data.nodes.length) {
    ctx.el.innerHTML = `<div class="panel empty-box">${t('Noch keine bestätigten Geräte. Übernimm Geräte aus dem Posteingang oder lege sie an; Verbindungen entstehen über „Anschluss“ im Gerätedialog oder automatisch über die Integrationen.')}</div>`;
    return;
  }
  ctx.el.innerHTML = `<div class="topo-box tb-box" id="tbbox"><div class="toolbar topo-tools">
      <button class="pri sm" id="tbping">${t('Schnell-Ping')}</button>
      <button class="sm ${traffic() ? 'on' : ''}" id="tbtput" title="${t('Aktuellen Durchsatz an den Verbindungen anzeigen (Switch-Ports, Router, Controller, Proxmox; WLAN mit ASUS als Tagesmenge)')}">${t('Durchsatz')}</button>
      <button class="sm" id="tbexp">${t('Alle Gruppen aufklappen')}</button><button class="sm" id="tbcol">${t('Alle zuklappen')}</button>
      <input type="search" id="tbq" class="topo-search" placeholder="${t('Gerät suchen …')}" title="${t('Name, IP, MAC oder Hostname; Enter springt zum nächsten Treffer')}" value="${h(S.q)}">
      <span class="grow"></span>
      <span class="legend topo-legend">${Object.entries(MSTYLE).map(([k, [c, d]]) => `<span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="${c}" stroke-width="2" stroke-dasharray="${d}"/></svg>${t(MEDIUM_SHORT[k])}</span>`).join('')}
        <span>${tbDot(1)}${t('online')}</span><span>${tbDot(0)}${t('offline')}</span></span>
      <button class="sm" id="tbzout" title="${t('Verkleinern')}">−</button><button class="sm" id="tbfit">${t('Einpassen')}</button><button class="sm" id="tbzin" title="${t('Vergrößern')}">+</button>
      <span class="muted small" id="tbstamp"></span><button class="sm" id="tbfs">${t('Vollbild')}</button></div>
    <div class="tb-wrap" id="tbw"><div class="tb-stage" id="tbs"></div><aside class="tb-drawer" id="tbd" hidden></aside></div></div>`;
  const wrap = $('#tbw', ctx.el), stage = $('#tbs', ctx.el), drawer = $('#tbd', ctx.el);
  let roots = [], size = { W: 1, H: 1 }, all = [];
  const apply = () => { const v = S.view; stage.style.transform = `translate(${v.tx}px,${v.ty}px) scale(${v.s})`; };
  const fit = () => {
    const W = wrap.clientWidth - (drawer.hidden ? 0 : drawer.offsetWidth), H = wrap.clientHeight;
    const fw = (W - 40) / size.W, fh = (H - 40) / size.H;
    // lesbar bleiben: mindestens 60 % (schmal) bzw. 80 % (Höhe); was übersteht, erreicht man durch Ziehen
    const s = Math.min(1, Math.max(fw, .6), Math.max(fh, .8));
    const r0 = roots[0], tx = size.W * s <= W ? (W - size.W * s) / 2 : W / 2 - (r0.x + r0.w / 2) * s;
    S.view = { s, tx, ty: Math.max(20, (H - size.H * s) / 2) }; apply();
  };
  const zoomAt = (f, cx, cy) => {
    const v = S.view, ns = Math.min(2.5, Math.max(.15, v.s * f));
    v.tx = cx - (cx - v.tx) * ns / v.s; v.ty = cy - (cy - v.ty) * ns / v.s; v.s = ns; apply();
  };
  const find = id => all.find(x => x.id === id);
  const openDrawer = () => {
    const node = S.sel && find(S.sel.id);
    if (!node) { drawer.hidden = true; S.sel = null; return; }
    drawer.hidden = false;
    drawer.innerHTML = tbDrawerHtml(ctx, node, S.dv);
    $('[data-dclose]', drawer).onclick = () => { S.sel = null; drawer.hidden = true; render(); };
    const tab = $('.tb-dtab', drawer);
    const bindTable = () => {
      $$('[data-sort]', tab).forEach(th => th.onclick = () => { S.dv.dir = S.dv.sort === th.dataset.sort ? -S.dv.dir : 1; S.dv.sort = th.dataset.sort; tab.innerHTML = tbDrawerTable(node, S.dv); bindTable(); });
      $$('[data-rdev]', tab).forEach(tr => tr.onclick = () => deviceDialog(ctx, +tr.dataset.rdev));
    };
    if (tab) bindTable();
    const dq = $('.tb-dq', drawer);
    if (dq) dq.oninput = () => { S.dv.q = dq.value; tab.innerHTML = tbDrawerTable(node, S.dv); bindTable(); };
    const dd = $('[data-ddev]', drawer); if (dd) dd.onclick = () => deviceDialog(ctx, +dd.dataset.ddev);
    const dp = $('[data-dping]', drawer); if (dp) dp.onclick = async () => { dp.disabled = true; await quickPing(ctx, [+dp.dataset.dping]); refresh(); };
  };
  const select = id => { if (S.sel?.id !== id) S.dv = { q: '', sort: 'st', dir: 1 }; S.sel = { id }; render(); };
  let moved = false;
  const render = () => {
    roots = tbModel(data, S.open); size = tbLayout(roots); all = tbAll(roots);
    stage.style.width = `${size.W}px`; stage.style.height = `${size.H}px`;
    stage.innerHTML = tbHtml(roots, size, (S.q || '').toLowerCase());
    $$('.tb-node[data-inet]', stage).forEach(el => el.onclick = () => { if (!moved) ispDialog(ctx, roots.map(r => r.n).find(n => n?.kind === 'internet')); });
    $$('.tb-node[data-dev]', stage).forEach(el => {
      el.onclick = () => { if (!moved) select(el.dataset.node); };
      el.ondblclick = () => { const n = find(el.dataset.node); if (n && (n.n.ports_total || n.kids.length)) location.hash = `#/p/${ctx.pid}/topologie/${n.n.device_id}`; };
    });
    $$('[data-toggle]', stage).forEach(b => b.onclick = ev => { ev.stopPropagation(); const c = find(b.dataset.toggle); S.open[c.id] = !c.open; render(); });
    $$('.tb-clu', stage).forEach(el => el.onclick = ev => { if (!moved && !ev.target.closest('[data-toggle],[data-tdev]')) select(el.dataset.clu); });
    $$('[data-tdev]', stage).forEach(el => el.onclick = ev => { ev.stopPropagation(); if (!moved) deviceDialog(ctx, +el.dataset.tdev); });
    $$('button[data-list]', stage).forEach(b => b.onclick = ev => { ev.stopPropagation(); if (!moved) select(b.dataset.list); });
    if (S.sel) openDrawer(); else drawer.hidden = true;
    if (!S.view) fit(); else apply();
    $('#tbstamp', ctx.el).textContent = t('Stand {d}', { d: new Date().toLocaleTimeString(LANG === 'en' ? 'en-GB' : 'de-DE') });
  };
  // Verschieben und Zoomen der Fläche
  let drag = null;
  wrap.addEventListener('pointerdown', ev => {
    if (ev.button !== 0 || ev.target.closest('.tb-drawer,button,input,a')) return;
    drag = { x: ev.clientX, y: ev.clientY, tx: S.view.tx, ty: S.view.ty, on: false };
  });
  wrap.addEventListener('pointermove', ev => {
    if (!drag) return;
    if (!drag.on && Math.hypot(ev.clientX - drag.x, ev.clientY - drag.y) < 5) return;
    if (!drag.on) { drag.on = true; wrap.setPointerCapture(ev.pointerId); wrap.classList.add('dragging'); }
    S.view.tx = drag.tx + ev.clientX - drag.x; S.view.ty = drag.ty + ev.clientY - drag.y; apply();
  });
  const end = () => { if (drag?.on) { moved = true; setTimeout(() => { moved = false; }, 50); } drag = null; wrap.classList.remove('dragging'); };
  wrap.addEventListener('pointerup', end); wrap.addEventListener('pointercancel', end);
  wrap.addEventListener('wheel', ev => {
    if (ev.target.closest('.tb-drawer')) return;
    ev.preventDefault();
    const r = wrap.getBoundingClientRect();
    zoomAt(ev.deltaY < 0 ? 1.12 : 1 / 1.12, ev.clientX - r.left, ev.clientY - r.top);
  }, { passive: false });
  const mid = () => [wrap.clientWidth / 2, wrap.clientHeight / 2];
  $('#tbzin', ctx.el).onclick = () => zoomAt(1.2, ...mid());
  $('#tbzout', ctx.el).onclick = () => zoomAt(1 / 1.2, ...mid());
  $('#tbfit', ctx.el).onclick = fit;
  $('#tbexp', ctx.el).onclick = () => { all.filter(x => x.kind === 'cluster').forEach(x => { S.open[x.id] = true; }); render(); fit(); };
  $('#tbcol', ctx.el).onclick = () => { all.filter(x => x.kind === 'cluster').forEach(x => { S.open[x.id] = false; }); render(); fit(); };
  $('#tbtput', ctx.el).onclick = () => { try { localStorage.setItem('dk_topo_traffic', traffic() ? '0' : '1'); } catch { } ctx.reload(); };
  $('#tbping', ctx.el).onclick = async ev => { ev.target.disabled = true; await quickPing(ctx); ev.target.disabled = false; refresh(); };
  // Suche: Treffer hervorheben; Enter klappt die Gruppe mit dem nächsten Treffer auf und rückt ihn in die Mitte
  let hitPos = -1;
  const sq = $('#tbq', ctx.el);
  sq.oninput = () => { S.q = sq.value; hitPos = -1; render(); };
  sq.onkeydown = ev => {
    if (ev.key !== 'Enter' || !S.q.trim()) return;
    ev.preventDefault();
    const q = S.q.trim().toLowerCase();
    const targets = all.flatMap(x => x.kind === 'dev' && tbMatch(x.n, q) ? [[x, null]] : x.kind === 'cluster' ? x.items.filter(i => tbMatch(i.n, q)).map(i => [x, i.n.device_id]) : []);
    if (!targets.length) return toast(t('Kein Treffer.'));
    hitPos = (hitPos + 1) % targets.length;
    const [node, did] = targets[hitPos];
    if (node.kind === 'cluster' && !node.open) { S.open[node.id] = true; render(); }
    const el = did ? $(`[data-tdev="${did}"]`, stage) : $(`[data-node="${node.id}"]`, stage);
    if (!el) return;
    const r = el.getBoundingClientRect(), wr = wrap.getBoundingClientRect();
    S.view.tx += wr.left + wrap.clientWidth / 2 - (r.left + r.width / 2); S.view.ty += wr.top + wrap.clientHeight / 2 - (r.top + r.height / 2); apply();
    el.classList.add('flash'); setTimeout(() => el.classList.remove('flash'), 1200);
  };
  fullscreenToggle($('#tbbox', ctx.el), $('#tbfs', ctx.el), () => setTimeout(fit, 50));
  render();
  async function refresh() {
    if (!document.body.contains(stage)) return;
    try { data = await load(); if (!drag) render(); } catch { }
  }
  clearInterval(tabTopoB.timer);
  tabTopoB.timer = setInterval(() => { if (!document.body.contains(stage)) return clearInterval(tabTopoB.timer); if (!$('#dlg').open) refresh(); }, 30000);
}
tabTopoB.st = {};

/* Reiter „Topologie“: Ansicht A (Baum) oder B (Hybrid, von oben nach unten) – die Wahl merkt sich der Browser */
async function tabTopoSwitch(ctx) {
  if (ctx.sub) return tabTopology(ctx);  // Detailansicht eines Geräts
  let v = 'a';
  try { v = localStorage.getItem('dk_topo_view') === 'b' ? 'b' : 'a'; } catch { }
  ctx.el.innerHTML = `<div class="topo-views"><span class="muted small">${t('Ansicht')}:</span><div class="seg" role="group" aria-label="${h(t('Ansicht'))}">
      <button type="button" data-tv="a" class="${v === 'a' ? 'on' : ''}" aria-pressed="${v === 'a'}">A · ${t('Baum')}</button>
      <button type="button" data-tv="b" class="${v === 'b' ? 'on' : ''}" aria-pressed="${v === 'b'}">B · ${t('Hybrid')}</button></div></div><div id="topo-view"></div>`;
  $$('[data-tv]', ctx.el).forEach(b => b.onclick = () => {
    if (b.dataset.tv === v) return;
    try { localStorage.setItem('dk_topo_view', b.dataset.tv); } catch { }
    ctx.reload();
  });
  const inner = { ...ctx, el: $('#topo-view', ctx.el) };
  return v === 'b' ? tabTopoB(inner) : tabTopology(inner);
}
window.INV.topologie = tabTopoSwitch;
