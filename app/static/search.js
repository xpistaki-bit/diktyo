'use strict';
/* Hilfe-Suche (Lupe oben rechts, Tastatur: „/“ oder Strg+K): findet Reiter, Seiten, Integrationen und Abschnitte der
   Anleitung, zeigt den Weg dorthin in díktyo und verlinkt die Doku auf GitHub. Der Index (helpindex.json) wird aus
   docs/ANLEITUNG.de.md und README.md gebaut (tools/docs/build-help-index.py) und erst beim ersten Öffnen geladen. */

const searchIcon = '<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/></svg>';

// Seiten außerhalb eines Profils: [Ziel, Titel, Weg, Stichworte]
const HS_PAGES = [
  ['page:profile', 'Profile', [], 'standorte häuser netze profil anlegen löschen freigabe homes sites'],
  ['page:katalog', 'Katalog', [], 'gerätekatalog modelle hersteller csv regeln geräteregeln catalog models rules'],
  ['page:regeln', 'Geräteregeln', ['Katalog'], 'regeln erkennung automatisch typ zuordnen rules'],
  ['page:einstellungen', 'Einstellungen', [], 'benutzer konten registrierung update sicherung backup wiederherstellen oidc sso prometheus benachrichtigungen e-mail smtp ntfy webhook geoip aufbewahrung datenbank settings users notifications'],
  ['page:konto', 'Mein Konto', [], 'passwort zweiter faktor 2fa totp passkey sitzungen api-token token mcp claude design theme noc hud graphit sprache freigabe teilen account password sessions share'],
];
// zusätzliche Stichworte je Reiter (Titel und Weg kommen aus TABS)
const HS_TAB_KEYS = {
  uebersicht: 'dashboard kennzahlen internet speedtest geschwindigkeit braucht aufmerksamkeit overview',
  geraete: 'gerät liste ip mac hersteller typ etikett qr devices',
  topologie: 'netzplan baum hybrid ansicht a b durchsatz gruppen export drawio topology',
  verlauf: 'änderungen ereignisse auffälligkeiten online offline history events',
  posteingang: 'neue geräte entdeckt bestätigen ignorieren inbox',
  netzscan: 'scan nmap ping arp dienste ports discovery',
  ipam: 'subnetz vlan dhcp bereich adressen frei belegt subnet',
  vlanplan: 'vlan port tagged untagged switch plan',
  portfreigaben: 'portweiterleitung upnp internet erreichbar nat port forward',
  weltkarte: 'karte welt geoip länder vpn gegenstellen zugriffe animation world map',
  sicherheit: 'sicherheits-check punktzahl befunde quittieren ntopng warnungen alarme security',
  standorte: 'räume grundriss rack schrank locations floor plan',
  verkabelung: 'kabel patchpanel etiketten drucken cabling',
  aktionen: 'schalten neustart wol wake on lan quarantäne internetsperre poe actions',
  ausgabe: 'export pdf csv drucken bericht ansible output',
  integrationen: 'datenquellen router switch abfragen konfiguration sichern integrations',
};

const hsNorm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ß/g, 'ss');
const hsPid = () => {
  const m = location.hash.match(/^#\/p\/(\d+)/);
  let n = m ? parseInt(m[1], 10) : NaN;
  if (!Number.isFinite(n)) { try { n = parseInt(localStorage.getItem('dk_last_profile'), 10); } catch { } }
  return Number.isFinite(n) ? n : 0;
};

async function hsIndex() {
  if (!hsIndex.data) hsIndex.data = await fetch('/helpindex.json').then(r => r.json()).catch(() => ({ sections: [], drivers: [], files: {} }));
  return hsIndex.data;
}

/* Ziel -> { href, path } (Weg als Liste von Stationen) */
function hsTarget(route, drivers) {
  const pid = hsPid(), tabName = k => t((TABS.find(x => x[0] === k) || [k, k])[1]);
  const [kind, key] = String(route || '').split(':');
  if (kind === 'tab') return pid ? { href: `#/p/${pid}/${key}`, path: [t('Profil'), tabName(key)] } : { href: '#/', path: [t('Profile'), t('Profil öffnen'), tabName(key)] };
  if (kind === 'add') {
    const d = drivers.find(x => x.key === key);
    const path = [t('Profil'), tabName('integrationen'), '+ ' + t(d ? d.name : key)];
    return pid ? { href: `#/p/${pid}/integrationen`, path, add: key } : { href: '#/', path: [t('Profile'), t('Profil öffnen'), ...path.slice(1)] };
  }
  if (kind === 'page') {
    const p = { profile: ['#/', [t('Profile')]], katalog: ['#/katalog', [t('Katalog')]], regeln: ['#/katalog/regeln', [t('Katalog'), t('Geräteregeln')]],
      einstellungen: ['#/einstellungen', [t('Einstellungen')]], konto: ['#/konto', [t('Mein Konto')]] }[key];
    if (p) return { href: p[0], path: p[1] };
  }
  return null;
}

/* Treffer bewerten: alle Suchwörter müssen vorkommen; Titel zählt mehr als Stichworte und Text */
function hsScore(words, title, keys, text) {
  const T = hsNorm(title), K = hsNorm(keys), X = hsNorm(text);
  let sc = 0;
  for (const w of words) {
    const s = (T.startsWith(w) ? 30 : T.includes(w) ? 18 : 0) + (K.includes(w) ? 8 : 0) + (X.includes(w) ? Math.min(6, X.split(w).length - 1) : 0);
    if (!s) return 0;
    sc += s;
  }
  return sc;
}

function hsSnippet(text, words) {
  const N = hsNorm(text);
  let i = Math.min(...words.map(w => N.indexOf(w)).filter(x => x >= 0));
  if (!Number.isFinite(i)) i = 0;
  const a = Math.max(0, i - 60), raw = (a ? '…' : '') + text.slice(a, a + 220) + (text.length > a + 220 ? '…' : '');
  let out = h(raw);
  for (const w of words.filter(w => w.length > 1)) {  // Fundstellen markieren (ohne Akzente verglichen)
    const re = new RegExp(w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').split('').map(c => c + '[\\u0300-\\u036f]?').join(''), 'gi');
    out = out.normalize('NFD').replace(re, m => `<mark>${m}</mark>`).normalize('NFC');
  }
  return out;
}

async function hsSearch(q) {
  const ix = await hsIndex(), words = hsNorm(q).split(/\s+/).filter(Boolean);
  if (!words.length) return { places: [], docs: [] };
  const places = [];
  for (const [k, n] of TABS) {
    const sc = hsScore(words, t(n) + ' ' + n, HS_TAB_KEYS[k] || '', '');
    if (sc) places.push({ sc: sc + 5, title: t(n), ...hsTarget('tab:' + k, ix.drivers), kind: t('Reiter') });
  }
  for (const [r, n, , keys] of HS_PAGES) {
    const sc = hsScore(words, t(n) + ' ' + n, keys, '');
    if (sc) places.push({ sc: sc + 4, title: t(n), ...hsTarget(r, ix.drivers), kind: t('Seite') });
  }
  for (const d of ix.drivers) {
    const sc = hsScore(words, t(d.name) + ' ' + d.name + ' ' + d.key, 'integration ' + t('Integration'), '');
    const doc = LANG === 'en' ? d.en || d.de : d.de || d.en, file = ix.files[LANG === 'en' && d.en ? 'en' : 'de'];
    if (sc) places.push({ sc: sc + 6, title: '+ ' + t(d.name), ...hsTarget('add:' + d.key, ix.drivers), kind: t('Integration'), doc: doc && `${STATE.repo}/blob/main/${file}#${doc}` });
  }
  const mine = ix.sections.filter(s => s.doc === (LANG === 'en' ? 'en' : 'de'));
  const docs = mine.map(s => ({ s, sc: hsScore(words, s.title + ' ' + s.parent, '', s.text) })).filter(x => x.sc)
    .sort((a, b) => b.sc - a.sc).slice(0, 8)
    .map(({ s, sc }) => ({ sc, title: s.title, parent: s.parent, snippet: hsSnippet(s.text, words), doc: `${STATE.repo}/blob/main/${ix.files[s.doc]}#${s.anchor}`, ...(hsTarget(s.route, ix.drivers) || {}) }));
  places.sort((a, b) => b.sc - a.sc);
  return { places: places.slice(0, 8), docs };
}

function hsPath(p) {
  return p && p.length ? `<span class="hs-path">${p.map(x => `<span>${h(x)}</span>`).join('<i aria-hidden="true">›</i>')}</span>` : '';
}

function openSearch(initial = '') {
  if ($('#hs')) { $('#hs input').focus(); return; }
  const back = document.createElement('div');
  back.id = 'hs';
  back.className = 'hs-back';
  back.innerHTML = `<div class="hs-box" role="dialog" aria-modal="true" aria-label="${h(t('Hilfe und Suche'))}">
      <div class="hs-in">${searchIcon}<input type="text" placeholder="${h(t('Suchen: z. B. ntopng, VLAN, Backup, zweiter Faktor …'))}" aria-label="${h(t('Suchbegriff'))}" autocomplete="off" spellcheck="false">
        <kbd>Esc</kbd></div>
      <div class="hs-res" role="listbox"></div></div>`;
  document.body.appendChild(back);
  const inp = $('input', back), res = $('.hs-res', back);
  const close = () => { back.remove(); document.removeEventListener('keydown', key, true); };
  const go = a => {
    if (!a) return;
    if (a.dataset.add) { try { sessionStorage.setItem('dk_add', a.dataset.add); } catch { } }
    close();
    if (a.target === '_blank') return;
    if (location.hash === a.getAttribute('href')) route(); else location.hash = a.getAttribute('href');
  };
  let sel = -1;
  const items = () => $$('.hs-item', res);
  const mark = n => { const it = items(); sel = Math.max(-1, Math.min(it.length - 1, n)); it.forEach((x, i) => x.classList.toggle('on', i === sel)); if (it[sel]) it[sel].scrollIntoView({ block: 'nearest' }); };
  const empty = () => `<div class="hs-empty"><p>${t('Suche in díktyo und in der Anleitung – nach Reitern, Integrationen, Einstellungen und Themen.')}</p>
      <div class="hs-chips">${['ntopng', 'VLAN', 'Backup', t('zweiter Faktor'), 'MCP', t('Weltkarte'), 'Prometheus', t('Etiketten')].map(x => `<button type="button" class="sm" data-q="${h(x)}">${h(x)}</button>`).join('')}</div>
      <p class="muted small"><a href="${h(STATE.repo)}/blob/main/${LANG === 'en' ? 'README.md' : 'docs/ANLEITUNG.de.md'}" target="_blank" rel="noopener">${t('Ganze Anleitung auf GitHub')} ↗</a></p></div>`;
  let seq = 0;
  const run = async () => {
    const q = inp.value.trim(), my = ++seq;
    if (!q) { res.innerHTML = empty(); bindChips(); sel = -1; return; }
    const r = await hsSearch(q);
    if (my !== seq) return;
    const place = x => `<div class="hs-item" role="option"><a class="hs-main" href="${h(x.href || '#/')}" ${x.add ? `data-add="${h(x.add)}"` : ''}>
        <span class="hs-t"><b>${h(x.title)}</b><em>${h(x.kind)}</em></span>${hsPath(x.path)}</a>
        ${x.doc ? `<a class="hs-doc" href="${h(x.doc)}" target="_blank" rel="noopener" title="${h(t('Abschnitt in der Anleitung auf GitHub'))}">${t('Anleitung')} ↗</a>` : ''}</div>`;
    const doc = x => `<div class="hs-item" role="option">${x.href ? `<a class="hs-main" href="${h(x.href)}" ${x.add ? `data-add="${h(x.add)}"` : ''}>` : `<a class="hs-main" href="${h(x.doc)}" target="_blank" rel="noopener">`}
        <span class="hs-t"><b>${h(x.title)}</b>${x.parent ? `<em>${h(x.parent)}</em>` : ''}</span>${x.href ? hsPath(x.path) : ''}<span class="hs-snip">${x.snippet}</span></a>
        <a class="hs-doc" href="${h(x.doc)}" target="_blank" rel="noopener" title="${h(t('Abschnitt in der Anleitung auf GitHub'))}">${t('Anleitung')} ↗</a></div>`;
    res.innerHTML = (r.places.length ? `<h4>${t('In díktyo')}</h4>${r.places.map(place).join('')}` : '')
      + (r.docs.length ? `<h4>${t('In der Anleitung')}</h4>${r.docs.map(doc).join('')}` : '')
      || `<div class="hs-empty"><p>${t('Nichts gefunden für „{q}“.', { q: h(q) })}</p><p class="muted small"><a href="${h(STATE.repo)}/blob/main/${LANG === 'en' ? 'README.md' : 'docs/ANLEITUNG.de.md'}" target="_blank" rel="noopener">${t('Ganze Anleitung auf GitHub')} ↗</a></p></div>`;
    $$('a.hs-main, a.hs-doc', res).forEach(a => a.onclick = ev => { if (a.target === '_blank') { close(); return; } ev.preventDefault(); go(a); });
    mark(r.places.length || r.docs.length ? 0 : -1);
  };
  const bindChips = () => $$('[data-q]', res).forEach(b => b.onclick = () => { inp.value = b.dataset.q; run(); inp.focus(); });
  const key = ev => {
    if (ev.key === 'Escape') { ev.preventDefault(); close(); }
    else if (ev.key === 'ArrowDown') { ev.preventDefault(); mark(sel + 1); }
    else if (ev.key === 'ArrowUp') { ev.preventDefault(); mark(sel - 1); }
    else if (ev.key === 'Enter' && ev.target === inp && items()[sel]) {
      ev.preventDefault();
      const a = $('a.hs-main', items()[sel]);
      if (a.target === '_blank') { window.open(a.href, '_blank', 'noopener'); close(); } else go(a);
    }
  };
  document.addEventListener('keydown', key, true);
  back.addEventListener('mousedown', ev => { if (ev.target === back) close(); });
  let tm;
  inp.oninput = () => { clearTimeout(tm); tm = setTimeout(run, 80); };
  inp.value = initial;
  run();
  inp.focus();
  setTimeout(() => { if (document.body.contains(inp)) inp.focus(); }, 60);  // der Klick auf die Lupe nimmt sonst den Fokus mit
}

// Tastatur: „/“ (außerhalb von Eingabefeldern) oder Strg+K / Cmd+K
document.addEventListener('keydown', ev => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName) || ev.target.isContentEditable;
  if (((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'k') || (ev.key === '/' && !typing && !ev.ctrlKey && !ev.metaKey && !ev.altKey)) {
    if (document.querySelector('dialog[open]')) return;
    ev.preventDefault();
    openSearch();
  }
});
