'use strict';
/* VLAN-Plan: welcher Port in welchem VLAN – Produktiv (Ist, bei Geräten mit Integration vom Gerät bzw. Controller gelesen) und Plan (Soll).
   Port-Ansicht je Gerät mit VLAN-Farben, Mehrfachauswahl zum Zuweisen, Umstellungsliste, Hinweise, VLAN-Matrix.
   díktyo schreibt nichts auf die Switches. */

async function tabVlans(ctx) {
  await meta(ctx.pid);
  const P = `/api/profiles/${ctx.pid}`;
  const ui = tabVlans.ui[ctx.pid] || (tabVlans.ui[ctx.pid] = { mode: 'prod', view: 'ports', sel: new Set() });
  let st = await api('GET', `${P}/vlanplan`);
  if (!st.plan) ui.mode = 'prod';

  const vmap = () => Object.fromEntries(st.vlans.map(v => [v.id, v]));
  const key = () => ui.mode === 'plan' ? 'plan' : 'prod';
  const editable = sw => ctx.canEdit && (ui.mode === 'plan' || !sw.snmp);
  const vlabel = v => `${v.vid}${v.name ? ' · ' + v.name : ''}`;
  const memb = (m, vm) => m ? `${m.u && vm[m.u] ? 'U ' + vm[m.u].vid : 'U –'}${m.t.length ? ' · T ' + m.t.map(x => vm[x]?.vid).join(',') : ''}` : '–';
  const differs = p => p.plan && (p.plan.u !== p.prod.u || p.plan.t.join() !== p.prod.t.join());
  const nChanges = () => st.diff.length + (st.guest_diff || []).length;
  const tagText = vid => vid ? `${t('Tag')} ${vid}` : t('ohne Tag');
  const tagsText = vs => (vs && vs.length ? vs : [null]).map(tagText).join(', ');
  const wtext = x => LANG === 'en' && x.text_en ? x.text_en : x.text;  // Hinweise kommen in beiden Sprachen

  const save = async (method, url, body, msg) => {
    try { st = await api(method, `${P}${url}`, body); if (msg) toast(msg); draw(); return st; } catch (e) { toast(e.message, true); return null; }
  };

  function portTile(sw, p, vm) {
    const m = p[key()] || { u: null, t: [] };
    const u = vm[m.u];
    const stripes = m.t.map(x => vm[x]).filter(Boolean).map(v => `<i style="background:${v.color}" title="tagged ${h(vlabel(v))}"></i>`).join('');
    const outl = (p.outlets || []).join(', ');
    const peer = p.peers.map(x => x.name).join(', ') || (outl ? '⌂ ' + outl : '');
    const tip = `${t('Port')} ${p.name}${p.peers.length ? ' → ' + p.peers.map(x => x.name + (x.via === 'cabling' ? ' (' + t('laut Verkabelung') + ')' : '')).join(', ') : ''}${outl ? `\n${t('Dose/Patchfeld')}: ${outl}` : ''}\n${t('Untagged')}: ${u ? vlabel(u) : '–'}\n${t('Tagged')}: ${m.t.map(x => vm[x] ? vlabel(vm[x]) : '').join(', ') || '–'}`
      + (ui.mode === 'plan' && differs(p) ? `\n${t('Produktiv')}: ${memb(p.prod, vm)}` : '');
    const pw = (st.warnings[ui.mode === 'plan' ? 'plan' : 'prod'] || []).filter(x => x.interface_id === p.id);
    return `<button type="button" class="vp-port ${ui.sel.has(p.id) ? 'sel' : ''} ${editable(sw) ? 'ed' : ''} ${ui.mode === 'plan' && differs(p) ? 'chg' : ''} ${m.t.length ? 'trunk' : ''}"
        data-vp="${p.id}" data-sw="${sw.id}" title="${h(tip + (pw.length ? '\n⚠ ' + pw.map(wtext).join('\n⚠ ') : ''))}" style="${u ? `--vc:${u.color}` : ''}">
      <span class="vp-no">${h(p.name)}${pw.length ? '<span class="vp-warn">⚠</span>' : ''}</span><span class="vp-u">${u ? u.vid : '–'}</span><span class="vp-t">${stripes}</span>
      <span class="vp-peer">${h(peer)}</span>${outl && p.peers.length ? `<span class="vp-outlet">⌂ ${h(outl)}</span>` : ''}</button>`;
  }

  function legend(vm) {
    const count = {};
    st.switches.forEach(s => s.ports.forEach(p => { const m = p[key()]; if (!m) return; if (m.u) (count[m.u] = count[m.u] || [0, 0])[0]++; m.t.forEach(x => (count[x] = count[x] || [0, 0])[1]++); }));
    return `<div class="vp-legend">${st.vlans.filter(v => ui.mode === 'plan' || !v.planned).map(v => `<button type="button" class="vp-chip ${v.planned ? 'planned' : ''}" data-vl="${v.id}" style="--vc:${v.color}">
        <i></i><b class="mono">${v.vid}</b><span>${h(v.name || '')}</span>
        <small class="muted">${v.planned ? `<em>${t('geplant')}</em> · ` : ''}${v.subnets.length ? h(v.subnets.join(', ')) : `<span class="vp-nosub">${t('kein Subnetz – zuordnen')}</span>`} · ${count[v.id] ? `${count[v.id][0]} U / ${count[v.id][1]} T` : t('ungenutzt')}</small></button>`).join('')}
      ${ctx.canEdit ? `<button type="button" class="sm" data-addvl>+ ${ui.mode === 'plan' ? t('VLAN (geplant)') : t('VLAN')}</button>` : ''}</div>
      <div class="vp-key muted small"><span><b class="mono">30</b> ${t('große Zahl = untagged (PVID)')}</span><span><i class="vp-kstripe"></i> ${t('Farbstreifen = tagged')}</span>
        <span>${t('nicht angezeigt = kein Mitglied (Forbidden)')}</span>${ui.mode === 'plan' ? `<span><b class="vp-kchg">✎</b> ${t('im Plan geändert')}</span>` : ''}
        <span><b class="vp-kwarn">⚠</b> ${t('Hinweis zum Port')}</span><span>⌂ ${t('Netzwerkdose/Patchfeld aus der Verkabelung')}</span>
        ${ctx.canEdit ? `<span>${t('Klick auf einen Port: bearbeiten · Strg/Shift-Klick: mehrere wählen')}</span>` : ''}</div>`;
  }

  function selBar(vm) {
    if (!ui.sel.size) return '';
    return `<div class="vp-selbar"><b>${ui.sel.size === 1 ? t('1 Port gewählt') : t('{n} Ports gewählt', { n: ui.sel.size })}</b>
      <span class="muted small">${t('Strg/Shift-Klick: weitere Ports wählen')}</span>
      <span class="grow"></span><button type="button" class="pri sm" data-apply>${t('VLANs bearbeiten …')}</button><button type="button" class="sm" data-clear>${t('Auswahl aufheben')}</button></div>`;
  }

  function guestList() {
    const gd = st.guest_diff || [];
    if (!gd.length) return '';
    return `<h4 style="margin:16px 0 6px">${t('VMs und Container – in Proxmox umstellen')}</h4>
      <p class="muted small">${t('Das VLAN-Tag stellst du in Proxmox an der Netzwerkkarte des Gasts um (Hardware → Netzwerkgerät → VLAN-Tag, bei LXC Netzwerk); für jedes weitere VLAN eine weitere Netzwerkkarte anlegen. Sobald die Proxmox-Integration die neuen Tags meldet, hakt sich der Eintrag von selbst ab.')}</p>
      <div class="table-wrap"><table class="compact"><thead><tr><th>${t('VM / Container')}</th><th>${t('Host')}</th><th>${t('Produktiv')}</th><th></th><th>${t('Plan')}</th><th></th></tr></thead><tbody>
      ${gd.map(g => `<tr><td>${h(g.name)} <span class="muted small">${g.kind === 'lxc' ? 'CT' : 'VM'} ${h(String(g.vmid || ''))}</span></td><td>${h(g.host)}</td>
        <td class="mono">${tagsText(g.prod_vids)}</td><td>→</td><td class="mono"><b>${tagsText(g.plan_vids)}</b></td>
        <td><span class="muted small">${t('wartet auf Proxmox')}</span>${ctx.canEdit ? ` <button type="button" class="sm link" data-greset="${g.device_id}" data-gvids="${h(JSON.stringify(g.prod_vids || [null]))}">${t('aus dem Plan nehmen')}</button>` : ''}</td></tr>`).join('')}
      </tbody></table></div>`;
  }

  function changeList(vm) {
    if (ui.mode !== 'plan') return '';
    if (!st.diff.length && !(st.guest_diff || []).length) return `<div class="panel"><div class="hud-h"><h3>${t('Umstellungsliste')}</h3></div><p class="muted">${t('Plan und produktiver Stand sind gleich – noch nichts umzustellen.')}</p></div>`;
    if (!st.diff.length) return `<div class="panel"><div class="hud-h"><h3>${t('Umstellungsliste')}</h3><span class="hint">${t('{n} VMs/Container', { n: st.guest_diff.length })}</span></div>${guestList()}</div>`;
    const snmp = new Set(st.switches.filter(s => s.snmp).map(s => s.id));
    const peers = Object.fromEntries(st.switches.flatMap(s => s.ports.map(p => [p.id, [p.peers.map(x => x.name).join(', '), (p.outlets || []).length ? '⌂ ' + p.outlets.join(', ') : ''].filter(Boolean).join(' · ')])));
    return `<div class="panel"><div class="hud-h"><h3>${t('Umstellungsliste')}</h3><span class="hint">${t('{n} Ports', { n: st.diff.length })}</span></div>
      <p class="muted small">${t('Das ist am Gerät umzustellen. Liest díktyo die VLANs per Integration (SNMP, MikroTik, OPNsense, UniFi, Omada), hakt sich ein Port von selbst ab, sobald das Gerät den neuen Stand meldet; sonst „umgesetzt“ klicken.')}</p>
      <div class="table-wrap"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>${t('Port')}</th><th>${t('angeschlossen')}</th><th>${t('Produktiv')}</th><th></th><th>${t('Plan')}</th><th></th></tr></thead><tbody>
      ${st.diff.map(d => `<tr><td>${h(d.device)}</td><td class="mono">${h(d.port)}</td><td>${h(peers[d.interface_id] || '')}</td>
        <td class="mono">${memb(d.prod, vm)}</td><td>→</td><td class="mono"><b>${memb(d.plan, vm)}</b></td>
        <td>${snmp.has(d.device_id) ? `<span class="muted small">${t('wartet auf das Gerät')}</span>` : ctx.canEdit ? `<button type="button" class="sm" data-adopt="${d.interface_id}">✓ ${t('umgesetzt')}</button>` : ''}</td></tr>`).join('')}
      </tbody></table></div>${guestList()}</div>`;
  }

  function warnings() {
    const w = st.warnings[ui.mode === 'plan' ? 'plan' : 'prod'];
    if (!w.length) return '';
    return `<div class="panel"><div class="hud-h"><h3>${t('Hinweise')}</h3><span class="hint">${w.length}</span></div>
      <ul class="ov-issues">${w.map(x => `<li class="${x.level === 'warn' ? 'warn' : 'info'}"><span class="ic">${x.level === 'warn' ? '⚠' : 'ℹ'}</span><span>${h(wtext(x))}</span></li>`).join('')}</ul></div>`;
  }

  function steps() {
    if (ui.mode !== 'plan' || !(st.steps || []).length) return '';
    const T = x => LANG === 'en' && x.title_en ? x.title_en : x.title;
    return `<div class="panel vp-steps"><div class="hud-h"><h3>${t('Reihenfolge der Umstellung')}</h3><span class="hint">${t('damit du dich nicht aussperrst')}</span></div>
      <p class="muted small">${t('Vorschlag aus dem Plan: zuerst alles anlegen, dann gefahrlose Änderungen, zuletzt die Verbindungen, über die du die Geräte verwaltest – vom entferntesten Gerät zu dir hin. Mit ⚠ markierte Ports liegen auf dem Weg zu díktyo bzw. zur Verwaltung eines Geräts.')}</p>
      <ol class="vp-steplist">${st.steps.map(sp => `<li><b>${h(T(sp))}</b><ul>${sp.items.map(it => it.text
        ? `<li>${h(wtext(it))}</li>`
        : `<li class="${it.risk ? 'risk' : ''}">${it.risk ? '<span class="warnc" title="' + h(t('Liegt auf dem Weg zu díktyo bzw. zur Verwaltung eines Geräts – zuletzt umstellen')) + '">⚠</span> ' : ''}<b>${h(it.device)}</b> · ${t('Port')} <span class="mono">${h(it.port)}</span>
            ${it.peers || it.outlets ? `<span class="muted">→ ${h([it.peers, it.outlets ? '⌂ ' + it.outlets : ''].filter(Boolean).join(' · '))}</span>` : ''} <span class="mono small vp-chg">${h(it.change)}</span></li>`).join('')}</ul></li>`).join('')}</ol></div>`;
  }

  /* Port-Dialog: je VLAN „kein Mitglied (Forbidden)“ | „Untagged“ | „Tagged“ – bei mehreren Ports mit
     unterschiedlichem Stand zusätzlich „unverändert“. Untagged (PVID) gibt es je Port nur einmal. */
  async function portDialog(ids) {
    const vm = vmap(), all = st.switches.flatMap(s => s.ports.map(p => ({ s, p })));
    const sel = all.filter(x => ids.includes(x.p.id));
    if (!sel.length) return;
    const mem = x => x.p[key()] || { u: null, t: [] };
    const state = (m, v) => m.u === v ? 'u' : m.t.includes(v) ? 't' : 'n';
    const vl = st.vlans.filter(v => ui.mode === 'plan' || !v.planned);
    const init = Object.fromEntries(vl.map(v => { const ss = new Set(sel.map(x => state(mem(x), v.id))); return [v.id, ss.size === 1 ? [...ss][0] : 'keep']; }));
    const multi = sel.length > 1, mixed = Object.values(init).includes('keep');
    const one = sel[0];
    const head = multi
      ? `<p class="muted small">${t('{n} Ports gewählt', { n: sel.length })}: ${h(sel.map(x => `${x.s.name} ${x.p.name}`).join(', ').slice(0, 300))}</p>`
      : `<p class="muted small">${h(one.s.name)} · ${t('Port')} <b>${h(one.p.name)}</b>${one.p.peers.length ? ' → ' + h(one.p.peers.map(x => x.name).join(', ')) : ''}${(one.p.outlets || []).length ? ' · ⌂ ' + h(one.p.outlets.join(', ')) : ''}
         ${ui.mode === 'plan' ? `<br>${t('Produktiv')}: <span class="mono">${memb(one.p.prod, vm)}</span>` : ''}</p>`;
    const opt = (v, val, lab) => `<label class="vp-seg-o ${val}"><input type="radio" name="v${v.id}" value="${val}" ${init[v.id] === val ? 'checked' : ''}><span>${lab}</span></label>`;
    const ok = await dialog(multi ? t('VLANs von {n} Ports', { n: sel.length }) : t('VLANs an Port {p}', { p: one.p.name }), `${head}
      <table class="compact vp-pd"><thead><tr><th>VLAN</th><th>${t('Mitgliedschaft')}</th></tr></thead><tbody>
      ${vl.map(v => `<tr><td><i class="vp-dot" style="--vc:${v.color}"></i> <b class="mono">${v.vid}</b> ${h(v.name || '')}${v.planned ? ' <span class="muted small">· ' + t('geplant') + '</span>' : ''}</td>
        <td><div class="vp-seg">${mixed && multi ? opt(v, 'keep', t('unverändert')) : ''}${opt(v, 'n', t('kein Mitglied'))}${opt(v, 'u', 'Untagged')}${opt(v, 't', 'Tagged')}</div></td></tr>`).join('')}
      </tbody></table>
      <p class="muted small">${t('Untagged = Zugangs-VLAN (PVID) – nur eines je Port; Geräte ohne VLAN-Unterstützung landen hier. Tagged = VLAN wird mit Tag weitergereicht (Trunk zu Switch, Router, Access Point, Hypervisor). Kein Mitglied entspricht bei Zyxel & Co. „Forbidden“ bzw. „Normal“ ohne GVRP.')}</p>`, {
      wide: true,
      onOpen: f => $$('input[value=u]', f).forEach(r => r.onchange = () => {  // nur ein Untagged je Port
        if (!r.checked) return;
        $$('input[value=u]:checked', f).filter(x => x !== r).forEach(x => { const n = $(`input[name="${x.name}"][value=n]`, f); if (n) n.checked = true; });
      }),
      onOk: f => {
        const val = id => ($(`input[name="v${id}"]:checked`, f) || {}).value || 'keep';
        const uRow = vl.find(v => val(v.id) === 'u');
        const curU = new Set(sel.map(x => mem(x).u).filter(Boolean));
        const untagged = uRow ? uRow.id : ([...curU].every(id => !vl.some(v => v.id === id) || ['n', 't'].includes(val(id))) && curU.size ? null : 'keep');
        const tagged = {};
        vl.forEach(v => { const s = val(v.id); if (s === 't') tagged[v.id] = true; else if (s === 'n') tagged[v.id] = false; });
        return api('PUT', `${P}/vlanplan/ports`, { mode: ui.mode, ports: sel.map(x => x.p.id), untagged, tagged });
      } });
    if (ok) { st = ok; ui.sel.clear(); toast(t('gespeichert')); draw(); }
  }

  function matrix(vm) {
    const vl = st.vlans.filter(v => ui.mode === 'plan' || !v.planned);
    const rows = st.switches.flatMap(s => s.ports.filter(p => { const m = p[key()]; return m && (m.u || m.t.length); }).map(p => [s, p]));
    if (!rows.length) return `<p class="muted">${t('Noch keine Ports mit VLAN.')}</p>`;
    return `<div class="table-wrap vp-matrix"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>${t('Port')}</th><th>${t('angeschlossen')}</th><th>${t('Dose/Patchfeld')}</th>
      ${vl.map(v => `<th class="vp-mh" style="--vc:${v.color}" title="${h(vlabel(v))}">${v.vid}<small>${h(v.name || '')}</small></th>`).join('')}</tr></thead><tbody>
      ${rows.map(([s, p]) => { const m = p[key()]; return `<tr class="${ui.mode === 'plan' && differs(p) ? 'chg' : ''}"><td>${h(s.name)}</td><td class="mono">${h(p.name)}</td><td>${h(p.peers.map(x => x.name).join(', '))}</td><td class="small">${h((p.outlets || []).join(', '))}</td>
        ${vl.map(v => `<td class="vp-mc" style="--vc:${v.color}">${m.u === v.id ? '<b class="u">U</b>' : m.t.includes(v.id) ? '<b class="t">T</b>' : ''}</td>`).join('')}</tr>`; }).join('')}
      </tbody></table></div><p class="muted small">${t('U = untagged (Zugangs-VLAN des Ports), T = tagged (Trunk, z. B. zu Switch, Access Point, Router oder Hypervisor).')}</p>`;
  }

  function swPanel(s, vm) {
    return `<div class="panel vp-sw"><div class="hud-h"><h3>${h(s.name)}<em>${h(typeName(s.type))}</em></h3>
      <span class="row">${s.snmp ? `<span class="badge" title="${h(t('Produktiver Stand kommt per Integration vom Gerät bzw. Controller und lässt sich hier nicht ändern.'))}">${s.source === 'SNMP' || !s.source ? t('vom Switch (SNMP)') : t('aus {s}', { s: h(s.source) })}</span>` : `<span class="badge">${t('von Hand')}</span>`}
      ${editable(s) && s.ports.length ? `<button type="button" class="sm" data-selall="${s.id}">${t('alle wählen')}</button>` : ''}</span></div>
      ${s.ports.length ? `<div class="vp-ports">${s.ports.map(p => portTile(s, p, vm)).join('')}</div>` : ''}
      ${s.guests?.length ? `<div class="vp-guests"><span class="vp-gh">${t('VMs und Container (Proxmox)')}</span>
        ${s.guests.map(g => {
          const plan = ui.mode === 'plan' && st.plan, vids = (plan ? g.plan_vids : g.vids) || [null], ids = (plan ? g.plan_vlan_ids : g.vlan_ids) || [];
          const v = vm[ids[0]], short = vs => (vs || [null]).map(x => x || '–').join('+');
          const names = vids.map(x => { if (!x) return t('ohne Tag'); const vv = st.vlans.find(y => y.vid === x); return vv ? (vv.name || x) : t('VLAN fehlt in díktyo'); }).join(', ');
          const tip = [g.bridge ? 'Bridge ' + g.bridge : '', g.nics > 1 ? t('{n} Netzwerkkarten', { n: g.nics }) : '', plan && g.changed ? `${t('Produktiv')}: ${tagsText(g.vids)}` : '', plan && ctx.canEdit ? t('Klick: geplante VLANs wählen') : ''].filter(Boolean).join('\n');
          return `<a href="#" class="vp-guest ${plan && g.changed ? 'chg' : ''}" data-gdev="${g.id}" style="${v ? `--vc:${v.color}` : ''}" title="${h(tip)}">
          <b class="mono">${plan && g.changed ? `<span class="vp-old">${short(g.vids)}→</span>` : ''}${short(vids)}</b><span>${h(g.name)}</span>
          <small>${vids.length === 1 && !vids[0] ? t('ohne Tag (VLAN des Host-Ports)') : h(names)}</small></a>`; }).join('')}</div>` : ''}</div>`;
  }

  function draw() {
    const vm = vmap();
    const planBar = ui.mode === 'plan' ? (st.plan
      ? `<div class="vp-planbar"><b>${t('PLAN-MODUS')}</b><span>${t('Änderungen betreffen nur den Plan – nicht das Netz.')}
          · ${st.diff.length ? t('{n} Ports weichen vom produktiven Stand ab', { n: st.diff.length }) : !(st.guest_diff || []).length ? t('keine Abweichung') : ''}${(st.guest_diff || []).length ? `${st.diff.length ? ' · ' : ''}${t('{n} VMs/Container mit neuem VLAN', { n: st.guest_diff.length })}` : ''}</span><span class="grow"></span>
          ${ctx.canEdit ? `<button type="button" class="sm" data-note>✎ ${t('Beschreibung')}</button><button type="button" class="sm" data-finish>${t('Plan abschließen')}</button><button type="button" class="sm danger" data-discard>${t('Plan verwerfen')}</button>` : ''}
          ${st.plan.note ? `<div class="vp-note">${h(st.plan.note)}</div>` : ''}</div>` : '') : '';
    const noPlan = ui.mode === 'plan' && !st.plan;
    const anyData = st.switches.some(s => s.ports.some(p => p.prod.u || p.prod.t.length));
    ctx.el.innerHTML = `<div class="vp-top">
        <div class="seg vp-mode"><button type="button" data-mode="prod" class="${ui.mode === 'prod' ? 'on' : ''}">● ${t('Produktiv')}</button>
          <button type="button" data-mode="plan" class="${ui.mode === 'plan' ? 'on plan' : ''}">✎ ${t('Plan')}${nChanges() ? ` <span class="count">${nChanges()}</span>` : ''}</button></div>
        <div class="seg"><button type="button" data-view="ports" class="${ui.view === 'ports' ? 'on' : ''}">${t('Ports')}</button><button type="button" data-view="matrix" class="${ui.view === 'matrix' ? 'on' : ''}">${t('Matrix')}</button></div>
        <span class="grow"></span><span class="muted small">${ui.mode === 'prod' ? t('Ist-Stand: bei Geräten mit Integration vom Gerät gelesen, sonst von Hand gepflegt.') : ''}</span>
        <button type="button" class="sm" data-prompt title="${h(t('Text zum Einfügen in eine KI (Claude, ChatGPT …), die den Plan prüft'))}">${t('Prompt für KI-Prüfung')}</button></div>
      ${planBar}
      ${noPlan ? `<div class="panel vp-start"><div class="hud-h"><h3>${t('VLAN-Umstellung planen')}</h3></div>
          <p>${t('Der Plan startet als Kopie des produktiven Stands. Darin legst du neue VLANs an und ordnest Ports neu zu, ohne dass sich am Netz etwas ändert. díktyo zeigt dann eine Umstellungsliste Port für Port und prüft den Plan (Adressen, Uplinks).')}</p>
          ${!anyData ? `<p class="warnc small">${t('Noch kein produktiver Stand erfasst. Bei Geräten mit Integration (SNMP-Switch, MikroTik, OPNsense, UniFi, Omada) liest díktyo ihn bei der nächsten Abfrage, sonst zuerst im Modus „Produktiv“ eintragen (z. B. alle Ports VLAN 1).')}</p>` : ''}
          ${ctx.canEdit ? `<label>${t('Worum geht es? (optional)')}</label><input id="vpnote" maxlength="300" placeholder="${h(t('z. B. IoT und Gäste trennen'))}"><p><button type="button" class="pri" data-start>${t('Plan starten')}</button></p>` : ''}</div>` : `
      ${legend(vm)}
      ${ui.view === 'matrix' ? matrix(vm) : `<div class="vp-switches">${st.switches.filter(s => s.infra).map(s => swPanel(s, vm)).join('') || `<p class="muted">${t('Noch keine Geräte mit Ports (Switch, Router).')}</p>`}</div>
        ${st.switches.some(s => !s.infra) ? `<details class="vp-more" ${ui.more ? 'open' : ''}><summary><b>${t('Endgeräte mit eigenem Netzwerkport ({n})', { n: st.switches.filter(s => !s.infra).length })}</b>
            <span class="muted small">${t('PC, Laptop … – ihr VLAN legt meist der Switch-Port fest. Ist ein Gerät eigentlich ein Server oder Hypervisor, den Typ im Gerätedialog ändern.')}</span></summary>
          <div class="vp-switches">${st.switches.filter(s => !s.infra).map(s => swPanel(s, vm)).join('')}</div></details>` : ''}`}
      ${warnings()}${steps()}${changeList(vm)}`}
      ${selBar(vm)}`;
    bind();
  }

  function bind() {
    const el = ctx.el;
    $$('[data-mode]', el).forEach(b => b.onclick = () => { ui.mode = b.dataset.mode; ui.sel.clear(); draw(); });
    $$('[data-view]', el).forEach(b => b.onclick = () => { ui.view = b.dataset.view; draw(); });
    $$('[data-gdev]', el).forEach(a => a.onclick = ev => {
      ev.preventDefault();
      if (ui.mode === 'plan' && st.plan && ctx.canEdit) guestPlan(+a.dataset.gdev); else deviceDialog(ctx, +a.dataset.gdev);
    });
    $$('[data-greset]', el).forEach(b => b.onclick = () => save('PUT', '/vlanplan/plan/guests', { guests: [+b.dataset.greset], vids: JSON.parse(b.dataset.gvids) }, t('aus dem Plan genommen')));
    const nb = $('[data-note]', el);
    if (nb) nb.onclick = async () => {
      const ok = await dialog(t('Beschreibung des Plans'), `<label>${t('Worum geht es?')}</label><textarea name="note" rows="6" maxlength="2000">${h(st.plan.note || '')}</textarea>
        <p class="muted small">${t('Steht oben in der Plan-Leiste und im Prompt für die KI-Prüfung.')}</p>`, { onOk: f => api('PUT', `${P}/vlanplan/plan`, { note: fd(f).note }) });
      if (ok) { st = ok; toast(t('gespeichert')); draw(); }
    };
    const pb = $('[data-prompt]', el);
    if (pb) pb.onclick = async () => {
      let r; try { r = await api('GET', `${P}/vlanplan/prompt?lang=${LANG === 'en' ? 'en' : 'de'}`); } catch (e) { return toast(e.message, true); }
      await dialog(t('Prompt für KI-Prüfung'), `<p class="muted small">${t('Kopieren und in eine KI deiner Wahl einfügen. Der Text enthält Gerätenamen und IP-Adressen deines Netzes – díktyo schickt ihn nirgendwohin.')}</p>
        <textarea class="mono small" rows="18" readonly style="width:100%">${h(r.prompt)}</textarea>
        <p><button type="button" class="sm" data-copy>${t('Kopieren')}</button></p>`, {
        ok: '', wide: true, onOpen: f => { $('[data-copy]', f).onclick = async () => {
          const ta = $('textarea', f); ta.select();
          try { await navigator.clipboard.writeText(ta.value); } catch { document.execCommand('copy'); }
          toast(t('kopiert')); }; } });
    };
    const more = $('.vp-more', el);
    if (more) more.ontoggle = () => { ui.more = more.open; };
    const sb = $('[data-start]', el);
    if (sb) sb.onclick = async () => { if (await save('POST', '/vlanplan/plan', { note: $('#vpnote', el).value }, t('Plan angelegt'))) { ui.mode = 'plan'; draw(); } };
    const fin = $('[data-finish]', el);
    if (fin) fin.onclick = async () => {
      const snmpOpen = st.diff.filter(d => st.switches.find(s => s.id === d.device_id)?.snmp).length, gOpen = (st.guest_diff || []).length;
      const txt = t('Plan abschließen: Bei von Hand gepflegten Geräten wird der Plan zum produktiven Stand, geplante VLANs werden normale VLANs.')
        + (snmpOpen ? ' ' + t('{n} Ports an Geräten mit Integration sind laut Gerät noch nicht umgestellt – sie fallen aus dem Plan heraus.', { n: snmpOpen }) : '')
        + (gOpen ? ' ' + t('{n} VMs/Container haben laut Proxmox noch das alte VLAN – ihr geplanter Wechsel fällt aus dem Plan heraus.', { n: gOpen }) : '');
      if (!await confirmDlg(t('Plan abschließen'), h(txt), t('Abschließen'))) return;
      if (await save('POST', '/vlanplan/plan/finish', null, t('Plan abgeschlossen'))) { ui.mode = 'prod'; draw(); }
    };
    const dis = $('[data-discard]', el);
    if (dis) dis.onclick = async () => {
      if (!await confirmDlg(t('Plan verwerfen'), t('Plan verwerfen? Alle geplanten Zuordnungen und nur geplanten VLANs werden gelöscht. Der produktive Stand bleibt.'), t('Verwerfen'))) return;
      if (await save('DELETE', '/vlanplan/plan', null, t('Plan verworfen'))) { ui.mode = 'prod'; draw(); }
    };
    $$('.vp-port.ed', el).forEach(b => b.onclick = ev => {
      const id = +b.dataset.vp;
      if (!ev.shiftKey && !ev.ctrlKey && !ev.metaKey && !ui.sel.size) { tabVlans.last = { id, sw: b.dataset.sw }; return portDialog([id]); }
      if (ev.shiftKey && tabVlans.last && tabVlans.last.sw === b.dataset.sw) {  // Bereich wählen
        const all = $$(`.vp-port.ed[data-sw="${b.dataset.sw}"]`, el).map(x => +x.dataset.vp);
        const [a, z] = [all.indexOf(tabVlans.last.id), all.indexOf(id)].sort((x, y) => x - y);
        all.slice(a, z + 1).forEach(x => ui.sel.add(x));
      } else ui.sel.has(id) ? ui.sel.delete(id) : ui.sel.add(id);
      tabVlans.last = { id, sw: b.dataset.sw };
      draw();
    });
    $$('[data-selall]', el).forEach(b => b.onclick = () => {
      const ids = st.switches.find(s => s.id === +b.dataset.selall).ports.map(p => p.id);
      const allSel = ids.every(x => ui.sel.has(x));
      ids.forEach(x => allSel ? ui.sel.delete(x) : ui.sel.add(x)); draw();
    });
    const ap = $('[data-apply]', el);
    if (ap) ap.onclick = () => portDialog([...ui.sel]);
    const cl = $('[data-clear]', el);
    if (cl) cl.onclick = () => { ui.sel.clear(); draw(); };
    $$('[data-adopt]', el).forEach(b => b.onclick = () => save('POST', `/vlanplan/plan/adopt/${b.dataset.adopt}`, null, t('übernommen')));
    $$('[data-vl]', el).forEach(b => b.onclick = () => ctx.canEdit && vlanEdit(st.vlans.find(v => v.id === +b.dataset.vl)));
    const av = $('[data-addvl]', el);
    if (av) av.onclick = () => vlanEdit({ planned: ui.mode === 'plan' });
  }

  async function guestPlan(gid) {
    const g = st.switches.flatMap(s => (s.guests || []).map(x => ({ ...x, host: s.name }))).find(x => x.id === gid);
    if (!g) return;
    const vl = st.vlans, cur = new Set(g.plan_vids || [null]);
    const ok = await dialog(t('Geplante VLANs: {n}', { n: g.name }), `
      <p class="muted small">${g.kind === 'lxc' ? 'CT' : 'VM'} ${h(String(g.vmid || ''))} · ${h(g.host)}${g.bridge ? ' · Bridge ' + h(g.bridge) : ''} · ${t('Produktiv')}: <b>${tagsText(g.vids)}</b></p>
      <label>${t('VLANs im Plan – je VLAN eine Netzwerkkarte')}</label>
      <div class="vp-subs"><label class="chk"><input type="checkbox" data-gv="" ${cur.has(null) ? 'checked' : ''}> ${t('ohne Tag (VLAN des Host-Ports)')}</label>
        ${vl.map(v => `<label class="chk"><input type="checkbox" data-gv="${v.vid}" ${cur.has(v.vid) ? 'checked' : ''}> <i class="vp-dot" style="--vc:${v.color}"></i> ${h(vlabel(v))}${v.planned ? ' <span class="muted small">· ' + t('geplant') + '</span>' : ''}</label>`).join('')}</div>
      <p class="muted small">${t('Mehrere VLANs, z. B. Home Assistant im Heimnetz und im IoT-Netz: in Proxmox je VLAN eine Netzwerkkarte mit dem passenden Tag. díktyo ändert nichts in Proxmox; der Plan prüft, ob der Switch-Port zum Host diese VLANs tagged führt.')}</p>
      <p class="small"><a href="#" data-gopen>${t('Gerät öffnen')}</a></p>`, {
      onOpen: (f, close) => { $('[data-gopen]', f).onclick = ev => { ev.preventDefault(); close(null); deviceDialog(ctx, gid); }; },
      onOk: f => {
        const vids = $$('[data-gv]', f).filter(x => x.checked).map(x => x.dataset.gv ? +x.dataset.gv : null);
        if (!vids.length) throw new Error(t('Mindestens ein VLAN wählen (oder „ohne Tag“)'));
        return api('PUT', `${P}/vlanplan/plan/guests`, { guests: [gid], vids });
      },
    });
    if (ok) { st = ok; toast(t('Plan geändert')); draw(); }
  }

  async function vlanEdit(v) {
    const isNew = !v.id;
    let subnets = [];
    try { subnets = (await api('GET', `${P}/subnets`)).subnets; } catch { }
    const vids = Object.fromEntries(st.vlans.map(x => [x.id, x.vid]));
    const ok = await dialog(isNew ? (v.planned ? t('Neues VLAN (geplant)') : t('Neues VLAN')) : `VLAN ${v.vid}`, `
      <div class="grid2"><div><label>${t('VLAN-ID')}</label><input name="vid" type="number" min="1" max="4094" required value="${h(v.vid || '')}"></div>
        <div><label>${t('Name')}</label><input name="name" maxlength="80" value="${h(v.name || '')}" placeholder="${h(t('z. B. IoT'))}"></div></div>
      <div class="grid2"><div><label>${t('Farbe')}</label><input name="color" type="color" value="${h(v.color || '#00E5FF')}"></div><div></div></div>
      <label>${t('Beschreibung')}</label><input name="description" maxlength="2000" value="${h(v.description || '')}">
      ${isNew && v.planned ? `<p class="muted small">${t('Das VLAN gibt es zunächst nur im Plan. Verwirfst du den Plan, fällt es weg.')}</p>` : ''}
      <label>${t('Subnetze dieses VLANs')}</label>
      ${subnets.length ? `<div class="vp-subs">${subnets.map(s => `<label class="chk"><input type="checkbox" data-sub="${s.id}" ${v.id && s.vlan_id === v.id ? 'checked' : ''}>
          <span class="mono">${h(s.cidr)}</span> ${h(s.name || '')}${s.vlan_id && s.vlan_id !== v.id && vids[s.vlan_id] ? ` <span class="muted small">(${t('jetzt VLAN {n}', { n: vids[s.vlan_id] })})</span>` : ''}</label>`).join('')}</div>`
        : `<p class="muted small">${t('Noch keine Subnetze – unter IPAM anlegen.')}</p>`}
      <p class="muted small">${t('Mit Subnetz prüft der Plan auch, ob die Adressen der Geräte zum neuen VLAN passen. Neue Subnetze legst du unter IPAM an.')}</p>
      ${isNew ? '' : `<p><button type="button" class="sm danger" data-vldel>${t('VLAN löschen')}</button></p>`}`, {
      onOpen: (f, close) => {
        const d = $('[data-vldel]', f);
        if (d) d.onclick = async () => {
          close(null);
          if (!await confirmDlg(t('VLAN löschen'), t('VLAN {n} löschen? Es verschwindet aus allen Port-Zuordnungen (produktiv und Plan).', { n: v.vid }), t('Löschen'))) return;
          try { await api('DELETE', `${P}/vlans/${v.id}`); st = await api('GET', `${P}/vlanplan`); draw(); } catch (e) { toast(e.message, true); }
        };
      },
      onOk: async f => {
        const body = fd(f); if (isNew) body.planned = !!v.planned;
        if (subnets.length) body.subnets = $$('[data-sub]', f).filter(x => x.checked).map(x => +x.dataset.sub);
        await (isNew ? api('POST', `${P}/vlans`, body) : api('PUT', `${P}/vlans/${v.id}`, body));
        return true;
      },
    });
    if (ok) { st = await api('GET', `${P}/vlanplan`); draw(); }
  }

  draw();
}
tabVlans.ui = {};
window.INV.vlanplan = tabVlans;
