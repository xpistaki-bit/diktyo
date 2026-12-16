'use strict';
/* Sicherheits-Check: Punktzahl, Prüfungen, Befunde (quittierbar), Verlauf, PDF. díktyo ändert nichts an den Geräten. */

const SEC_SEV = { high: 'hoch', medium: 'mittel', low: 'niedrig' };

function secRing(score, size = 132) {
  const r = 26, c = 2 * Math.PI * r, f = Math.max(0, Math.min(1, score / 100));
  const cls = score >= 75 ? 'ok' : score >= 50 ? 'warn' : 'bad';
  return `<div class="ring sec-ring ${cls}" style="--s:${size}px"><svg viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="${r}" class="r-track"/>
      <circle cx="32" cy="32" r="${r}" class="r-val" stroke-dasharray="${(c * f).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 32 32)"/></svg>
    <span><b>${score}</b><i>/100</i></span></div>`;
}

/* Verlauf der Tagespunktzahl als schlichte Linie. Nur die Linie liegt im (gestreckten) SVG; Achsen und Punkte sind HTML,
   damit Schrift und Punkte bei jeder Breite unverzerrt bleiben. */
function secHistory(hist) {
  if (hist.length < 2) return `<p class="muted small">${t('Der Verlauf füllt sich mit jedem Tag – díktyo prüft stündlich und merkt sich die Punktzahl je Tag.')}</p>`;
  const n = hist.length, x = i => 100 * i / (n - 1), y = v => 100 - v;
  const pts = hist.map((p, i) => `${x(i).toFixed(2)},${y(p.score).toFixed(2)}`).join(' ');
  const day = d => fmtDate(d + 'T12:00:00').split(',')[0];
  return `<div class="hbc line sec-hist" style="--h:110px" role="img" aria-label="${h(t('Verlauf der Punktzahl'))}">
      <div class="hb-y" style="min-width:36px">${[100, 75, 50, 0].map(v => `<span style="top:${y(v)}%">${v}</span>`).join('')}</div>
      <div class="hb-plot"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        ${[0, 25, 50].map(g => `<line x1="0" x2="100" y1="${g}" y2="${g}" class="hb-grid" vector-effect="non-scaling-stroke"/>`).join('')}
        <line x1="0" x2="100" y1="100" y2="100" class="hb-zero" vector-effect="non-scaling-stroke"/><polyline points="${pts}" class="sec-line"/></svg>
        ${hist.map((p, i) => `<i class="sec-dot" style="left:${x(i).toFixed(2)}%;top:${y(p.score).toFixed(2)}%" title="${h(day(p.day))}: ${p.score}"></i>`).join('')}</div>
      <div></div><div class="hb-x"><span>${h(day(hist[0].day))}</span><span>${h(day(hist[n - 1].day))}</span></div>
    </div>`;
}

async function tabSecurity(ctx) {
  await meta(ctx.pid);  // Gerätetypen für den Gerätedialog
  const P = `/api/profiles/${ctx.pid}/security`;
  let r = await api('GET', P);
  const na = await api('GET', `/api/profiles/${ctx.pid}/ntopng/alerts`).catch(() => null);  // Warnungen aus ntopng (falls eingerichtet)
  const L = o => o ? (LANG === 'en' ? o.en : o.de) : '';
  const devs = f => f.devices.length ? `<div class="sec-devs">${f.devices.slice(0, 12).map(d => `<a href="#" data-dev="${d.id}">${h(d.name)}</a>`).join('')}${f.devices.length > 12 ? `<span class="muted">+${f.devices.length - 12}</span>` : ''}</div>` : '';

  // Warnungen aus ntopng: je Art zusammengefasst, mit den betroffenen Geräten und Gegenstellen (zählen nicht zur Punktzahl)
  function ntopPanel() {
    if (!na || !na.sources.length) return '';
    const errs = na.sources.filter(s => s.error);
    const nat = [...new Set(na.groups.flatMap(g => g.nat || []))];
    const row = g => `<tr><td>${ntopSev(g.sev)}</td><td>${ntopName(g.name)}${g.descr ? `<div class="muted small">${h(g.descr)}</div>` : ''}${g.apps.length ? `<div class="muted small">${h(g.apps.join(', '))}</div>` : ''}</td>
          <td class="num mono">${g.count}${g.live ? `<div class="muted small" title="${h(t('Verbindungen, die gerade laufen'))}">${t('{n} aktiv', { n: g.live })}</div>` : ''}</td>
          <td>${g.devices.map(d => `<a href="#" data-dev="${d.id}">${h(d.name)}</a>${(g.nat || []).includes(d.name) ? ` <span class="badge" title="${h(t('Router mit NAT: ntopng sieht nur seine Adresse, nicht die Geräte dahinter'))}">NAT</span>` : ''}`).join(', ')}${g.hosts.length ? `${g.devices.length ? ', ' : ''}<span class="muted small mono">${h(g.hosts.join(', '))}</span>` : ''}${!g.devices.length && !g.hosts.length ? '–' : ''}</td>
          <td class="small">${g.remotes.map(x => `<span title="${h(x.org || '')}">${x.cc ? wmFlag(x.cc) + ' ' : ''}${h(x.name)}</span>`).join(', ') || '–'}${g.remotes_total > g.remotes.length ? ` <span class="muted">+${g.remotes_total - g.remotes.length}</span>` : ''}</td>
          <td class="mono small">${h(fmtDate(new Date(g.last * 1000).toISOString()))}</td></tr>`;
    const head = `<thead><tr><th>${t('Stufe')}</th><th>${t('Art')}</th><th class="num">${t('Anzahl')}</th><th>${t('Geräte')}</th><th>${t('Gegenstellen')}</th><th>${t('zuletzt')}</th></tr></thead>`;
    const main = na.groups.filter(g => g.sev >= 4), minor = na.groups.filter(g => g.sev < 4);
    return `<div class="panel" style="margin-top:16px"><div class="hud-h"><h3>${t('Warnungen aus ntopng (letzte 24 Stunden)')}</h3>${na.total ? `<span class="hint">${na.total}</span>` : ''}</div>
      <p class="muted small" style="margin-top:0">${t('ntopng prüft den mitgeschnittenen Verkehr und meldet Auffälliges. Diese Warnungen zählen nicht zur Punktzahl – viele sind harmlos (z. B. lange DNS-Namen von Smart-TVs oder Alexa). Einstellen, was ntopng meldet, lässt sich in ntopng unter „Checks“.')}
        ${na.live ? t('Dazu kommen Warnungen gerade laufender Verbindungen ({n}); ntopng speichert sie erst, wenn die Verbindung endet.', { n: na.live }) : ''}</p>
      ${nat.length ? `<p class="warnc small">${t('{d} ist ein Router mit NAT: ntopng sieht hier nur dessen Adresse, nicht welches Gerät dahinter die Verbindung aufbaut. Einzelne Geräte erkennt ntopng erst, wenn der gespiegelte Port die Seite zum Heimnetz (LAN) zeigt.', { d: nat.join(', ') })}</p>` : ''}
      ${errs.map(s => `<p class="warnc small">${h(s.name)}: ${h(tm(s.error))}</p>`).join('')}
      ${main.length ? `<div class="table-wrap"><table class="compact ntop-al">${head}<tbody>${main.map(row).join('')}</tbody></table></div>`
        : `<div class="allok"><b>✓</b>${t(minor.length ? 'Keine Warnungen oder Fehler – nur Hinweise.' : 'Keine Warnungen in den letzten 24 Stunden.')}</div>`}
      ${minor.length ? `<details style="margin-top:10px"><summary class="small">${t('Hinweise (geringe Bedeutung)')} · ${minor.reduce((n, g) => n + g.count, 0)}</summary>
        <div class="table-wrap"><table class="compact ntop-al">${head}<tbody>${minor.map(row).join('')}</tbody></table></div></details>` : ''}</div>`;
  }

  function draw() {
    const k = r.counts;
    const checks = r.checks.map(x => `<div class="sec-chk ${x.status}" title="${h(L(x.reason) || '')}">
        <b>${x.status === 'ok' ? '✓' : x.status === 'skipped' ? '–' : '!'}</b><span>${h(L(x.name))}</span>
        <em>${x.status === 'ok' ? t('in Ordnung') : x.status === 'skipped' ? t('nicht prüfbar') : `${x.findings} · −${x.deduction}`}</em>
        ${x.status === 'skipped' ? `<small>${h(L(x.reason))}</small>` : ''}</div>`).join('');
    const finding = f => `<div class="sec-f ${f.sev}" data-key="${h(f.key)}">
        <div class="sec-f-h"><span class="badge ${f.sev === 'high' ? 'risk' : f.sev === 'medium' ? 'warn' : ''}">${t(SEC_SEV[f.sev])}</span><b>${h(L(f.title))}</b></div>
        <p class="small">${h(L(f.text))}</p>${devs(f)}
        ${ctx.canEdit ? `<div class="row"><button type="button" class="sm" data-ack>${t('Bewusst so – quittieren')}</button></div>` : ''}</div>`;
    ctx.el.innerHTML = `<div class="sec-grid">
      <div class="panel sec-score"><div class="hud-h"><h3>${t('Sicherheits-Check')}</h3>
          <a class="btn sm" href="${P}.pdf?lang=${LANG}">${t('PDF')}</a></div>
        <div class="sec-top">${secRing(r.score)}
          <div><div class="sec-grade">${h(L(r.grade))}</div>
            <div class="kv small"><span>${t('hoch')}: <b>${k.high}</b></span><span>${t('mittel')}: <b>${k.medium}</b></span><span>${t('niedrig')}: <b>${k.low}</b></span>
              <span>${t('quittiert')}: <b>${r.accepted.length}</b></span></div>
            <p class="muted small">${t('Geprüft wird, was díktyo ohnehin über dein Netz weiß – aus Netzscan, Integrationen und Portfreigaben. Jeder offene Befund kostet Punkte (hoch 15, mittel 7, niedrig 3, je Prüfung höchstens 30). Was bewusst so ist, quittierst du – dann zählt es nicht mehr. díktyo ändert nichts an den Geräten.')}</p></div></div>
        <h4>${t('Verlauf')}</h4>${secHistory(r.history || [])}</div>
      <div class="panel"><div class="hud-h"><h3>${t('Prüfungen')}</h3></div><div class="sec-chks">${checks}</div></div>
    </div>
    <div class="panel" style="margin-top:16px"><div class="hud-h"><h3>${t('Befunde')}</h3>${r.findings.length ? `<span class="hint">${r.findings.length}</span>` : ''}</div>
      ${r.findings.length ? `<div class="sec-list">${r.findings.map(finding).join('')}</div>` : `<div class="allok"><b>✓</b>${t('Keine offenen Befunde.')}</div>`}
      ${r.accepted.length ? `<details class="sec-acc"><summary>${t('Quittiert (bewusst so)')} · ${r.accepted.length}</summary>
        <div class="table-wrap"><table class="compact"><tbody>${r.accepted.map(f => `<tr data-key="${h(f.key)}"><td><span class="badge">${t(SEC_SEV[f.sev])}</span></td>
          <td>${h(L(f.title))}${f.ack.note ? `<div class="muted small">${h(f.ack.note)}</div>` : ''}</td><td class="mono small">${h(fmtDate(new Date(f.ack.ts * 1000).toISOString()))}</td>
          <td class="act">${ctx.canEdit ? `<button type="button" class="sm" data-unack>${t('wieder einblenden')}</button>` : ''}</td></tr>`).join('')}</tbody></table></div></details>` : ''}
    </div>${ntopPanel()}`;
    $$('[data-dev]', ctx.el).forEach(a => a.onclick = ev => { ev.preventDefault(); deviceDialog(ctx, +a.dataset.dev); });
    $$('[data-ack]', ctx.el).forEach(b => b.onclick = async () => {
      const key = b.closest('[data-key]').dataset.key, f = r.findings.find(x => x.key === key);
      const res = await dialog(t('Befund quittieren'), `<p><b>${h(L(f.title))}</b></p>
        <p class="muted small">${t('Quittierte Befunde zählen nicht mehr zur Punktzahl und erscheinen unter „Quittiert“. Sie lassen sich jederzeit wieder einblenden.')}</p>
        <label>${t('Notiz (warum ist das so in Ordnung?)')}</label><input name="note" maxlength="300" placeholder="${h(t('z. B. „Nur per VPN erreichbar“'))}">`, {
        ok: t('Quittieren'), onOk: fm => api('POST', `${P}/ack`, { key, note: fd(fm).note }),
      });
      if (res) { r = res; draw(); }
    });
    $$('[data-unack]', ctx.el).forEach(b => b.onclick = async () => {
      try { r = await api('POST', `${P}/unack`, { key: b.closest('[data-key]').dataset.key }); draw(); } catch (e) { toast(e.message, true); }
    });
  }
  draw();
}
window.INV.sicherheit = tabSecurity;
