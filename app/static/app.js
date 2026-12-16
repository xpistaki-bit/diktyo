'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const h = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
let LANG = (() => { try { return localStorage.getItem('dk_lang'); } catch { return null; } })() || ((navigator.language || 'de').startsWith('de') ? 'de' : 'en');
/* t('Deutscher Text {n}', {n: 3}) – Deutsch ist der Schlüssel, Englisch steht in i18n.js */
function t(s, v) {
  let o = LANG === 'en' ? (window.I18N_EN[s] ?? tm(s)) : s;
  if (v) for (const k in v) o = o.replaceAll('{' + k + '}', v[k]);
  return o;
}
/* Meldungen des Servers (Fehler, Aktionen, Diagnosen) ins Englische – Tabelle aus /api/i18n/messages, wie app/msg_en.py */
const MSG = { exact: {}, prefix: {}, patterns: [], regex: [] };
async function loadMessages() {
  try {
    const m = await (await fetch('/api/i18n/messages')).json();
    const esc = x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const rank = de => { const lit = de.split('{}').filter(x => x.trim()); return [-lit.length, -lit.join('').length]; };
    m.patterns.sort((a, b) => { const x = rank(a[0]), y = rank(b[0]); return x[0] - y[0] || x[1] - y[1]; });
    Object.assign(MSG, m, { patterns: m.patterns.map(([de, en]) => [new RegExp('^' + de.split('{}').map(esc).join('([\\s\\S]+?)') + '$'), en]),
      regex: m.regex.map(([p, r]) => [new RegExp(p), r]) });
  } catch { }
}
function tm(s, depth = 0) {
  if (typeof s !== 'string' || !s || depth > 4) return s;
  if (s in MSG.exact) return MSG.exact[s];
  for (const [rx, r] of MSG.regex) if (rx.test(s)) return s.replace(rx, r);
  for (const p in MSG.prefix) if (s.startsWith(p)) return MSG.prefix[p] + tm(s.slice(p.length), depth + 1);
  for (const [rx, en] of MSG.patterns) {
    const m = rx.exec(s);
    if (!m) continue;
    const g = m.slice(1).map(x => tm(x, depth + 1));
    let i = 0;
    let out = en.replace(/\{(\d*)\}/g, (_, n) => g[n === '' ? i++ : +n] ?? '');
    if (en.startsWith('{') && depth === 0) out = out.charAt(0).toUpperCase() + out.slice(1);
    return out;
  }
  return s;
}
/* gespeicherte Server-Texte (letzter Fehler, Diagnose, Scan …) in der gewählten Sprache */
const ts = s => LANG === 'en' ? tm(s) : s;
const app = $('#app');
let STATE = { version: '', repo: 'https://github.com/xpistaki-bit/diktyo', user: null, first_run: false, registration_open: false, mail_enabled: false, min_pw: 8 };
const ROLE = { owner: 'Besitzer', edit: 'Bearbeiten', view: 'Lesen' };
const fmtDate = s => s ? new Date(s).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { dateStyle: 'medium', timeStyle: 'short' }) : '–';

function toast(msg, err) {
  const d = $('#dlg'), de = d.open && $('.dlg-err', d);
  if (de && err) { de.textContent = msg; de.classList.add('on'); clearTimeout(toast.d); toast.d = setTimeout(() => de.classList.remove('on'), 8000); return; }
  const el = $('#toast'); el.textContent = msg; el.className = 'on' + (err ? ' err' : '');
  clearTimeout(toast.t); toast.t = setTimeout(() => el.className = '', err ? 5000 : 2400);
}
async function api(method, url, body) {
  const opt = { method, headers: { 'X-Lang': LANG, 'X-Requested-With': 'diktyo' } };
  if (body instanceof FormData) opt.body = body;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers['Content-Type'] = 'application/json'; }
  const r = await fetch(url, opt);
  const data = (r.headers.get('content-type') || '').includes('json') ? await r.json() : await r.text();
  if (!r.ok) {
    const e = new Error(data?.error || data?.detail || (t('Fehler') + ' ' + r.status)); e.status = r.status;
    if (r.status === 401 && !url.startsWith('/api/auth/')) { STATE.user = null; drawHeader(); route(); }
    throw e;
  }
  return data;
}
function dialog(title, html, { ok = t('Speichern'), onOk, onOpen, wide, danger } = {}) {
  return new Promise(res => {
    const d = $('#dlg'), f = $('#dlgform');
    d.classList.toggle('wide', !!wide);
    f.innerHTML = `<h3>${h(title)}</h3><div class="c">${html}</div><div class="dlg-err" role="alert"></div><div class="f"><button type="button" data-x>${ok ? t('Abbrechen') : t('Schließen')}</button>${ok ? `<button class="${danger ? 'danger' : 'pri'}" type="submit">${h(ok)}</button>` : ''}</div>`;
    const sc = document.querySelector('main'), y0 = sc ? sc.scrollTop : 0;
    // beim Schließen gibt der Browser den Fokus an den auslösenden Knopf zurück und scrollt dorthin – Position halten
    const close = v => { d.close(); if (sc) sc.scrollTop = y0; f.onsubmit = null; res(v); };
    $('[data-x]', f).onclick = () => close(null);
    d.oncancel = () => res(null);
    f.onsubmit = async ev => {
      ev.preventDefault();
      try { const v = onOk ? await onOk(f) : true; if (v !== false) close(v ?? true); } catch (e) { toast(e.message, true); }
    };
    d.showModal();
    onOpen && onOpen(f, close);
    const first = $('input:not([type=hidden]),select,textarea', f); first && first.focus();
  });
}
const confirmDlg = (title, text, ok) => dialog(title, `<p>${text}</p>`, { ok, danger: true });
const showSecret = (title, text, secret) => dialog(title, `<p>${h(text)}</p><div class="secret">${h(secret)}</div><p class="muted">${t('Das Passwort wird nur jetzt angezeigt.')}</p>`, { ok: null });
/* Gespeicherte Geheimnisse kommen vom Server nur als Platzhalter MASK. Stünde der im Passwortfeld, hielten
   Passwort-Manager (Bitwarden & Co.) die Seite für ein Login-/Passwort-ändern-Formular und böten beim nächsten Klick
   (z. B. „Aktualisieren“) das Speichern an – data-bwignore u. ä. hilft dort nicht zuverlässig. Daher bleibt jedes
   Passwortfeld mit MASK leer (Hinweis als Platzhalter, data-mask); fd() und secretVal() setzen MASK beim Lesen wieder ein,
   der Server behält dann das Gespeicherte. „löschen“ hebt das auf: leer = Geheimnis entfernen. */
const MASK = '••••••';
function unmaskSecrets(root) {
  root.querySelectorAll?.('input[type=password]').forEach(i => {
    if (i.value !== MASK && i.getAttribute('value') !== MASK) return;
    i.removeAttribute('value'); i.value = ''; i.dataset.mask = '1'; i.autocomplete = 'off';
    i.placeholder = t('gespeichert – leer lassen, um es zu behalten');
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'sm link unmask'; b.textContent = t('löschen'); b.title = t('Gespeichertes Geheimnis beim Speichern entfernen');
    b.onclick = () => { delete i.dataset.mask; i.placeholder = t('wird beim Speichern entfernt'); b.hidden = true; i.focus(); };
    i.after(b);
  });
}
new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 && (n.matches?.('input[type=password]') ? unmaskSecrets(n.parentNode) : unmaskSecrets(n)))))
  .observe(document.documentElement, { childList: true, subtree: true });
const secretVal = i => (i.dataset.mask && !i.value ? MASK : i.value);
const fd = f => {
  const o = Object.fromEntries(new FormData(f).entries());
  f.querySelectorAll?.('input[data-mask]').forEach(i => { if (i.name && !i.value) o[i.name] = MASK; });
  return o;
};
function crumbs(parts) { $('#crumbs').innerHTML = parts.map(([txt, href]) => href ? `<a href="${href}">${h(txt)}</a>` : h(txt)).join(' › '); }

const ghIcon = '<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" fill="currentColor"><path d="M8 0a8 8 0 0 0-2.53 15.59c.4.07.55-.17.55-.38v-1.33c-2.23.48-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.06-.49.06-.49.8.06 1.23.83 1.23.83.72 1.22 1.87.87 2.33.66.07-.52.28-.87.5-1.07-1.78-.2-3.65-.89-3.65-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.28.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48v2.2c0 .21.15.46.55.38A8 8 0 0 0 8 0z"/></svg>';
const userIcon = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg>';
const homeIcon = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/></svg>';
function homeHref() {
  let last = null;
  try { last = localStorage.getItem('dk_last_profile'); } catch { }
  return last ? `#/p/${last}` : '#/';
}
function drawHeader() {
  document.documentElement.lang = LANG;
  const u = STATE.user, sect = location.hash.replace(/^#\/?/, '').split('/')[0];
  $('#nav').innerHTML = `<a class="gh" href="${h(STATE.repo)}" target="_blank" rel="noopener" title="${t('Projekt auf GitHub')}">${ghIcon}<span>${STATE.version ? 'v' + h(STATE.version) : 'GitHub'}</span></a>`
    + (u?.is_admin && STATE.update?.available ? `<a href="#/einstellungen" class="upd-badge" title="${h(t('Neue Version {v} verfügbar', { v: STATE.update.latest }))}">↑ ${t('Update')} v${h(STATE.update.latest)}</a>` : '')
    + (u ? `<a href="${homeHref()}" class="home" title="${t('Zum zuletzt geöffneten Profil')}">${homeIcon}<span>${t('Home')}</span></a><a href="#/" class="${sect === '' ? 'on' : ''}">${t('Profile')}</a><a href="#/katalog" class="${sect === 'katalog' ? 'on' : ''}">${t('Katalog')}</a><a href="#/einstellungen" class="${sect === 'einstellungen' ? 'on' : ''}">${t('Einstellungen')}</a><a href="#/konto" class="who ${sect === 'konto' ? 'on' : ''}" title="${h(t('Mein Konto'))} · ${h(u.email)}">${userIcon}<span>${h(u.email)}</span></a><button class="sm" data-logout>${t('Abmelden')}</button>` : '')
    + `<button type="button" class="hs-btn" data-hs title="${h(t('Hilfe und Suche'))} (/ ${t('oder')} Strg+K)" aria-label="${h(t('Hilfe und Suche'))}">${searchIcon}<span>${t('Suche')}</span></button>`
    + `<span class="lang" role="group" aria-label="Sprache / Language"><button data-l="de" class="${LANG === 'de' ? 'on' : ''}">DE</button><button data-l="en" class="${LANG === 'en' ? 'on' : ''}">EN</button></span>`;
  $$('#nav [data-l]').forEach(b => b.onclick = () => {
    LANG = b.dataset.l; try { localStorage.setItem('dk_lang', LANG); } catch { }
    if (STATE.user) api('PUT', '/api/auth/me', { lang: LANG }).catch(() => { });
    drawHeader(); route();
  });
  $('#nav [data-hs]').onclick = () => openSearch();
  const lo = $('#nav [data-logout]');
  if (lo) lo.onclick = async () => { await api('POST', '/api/auth/logout'); STATE.user = null; location.hash = '#/'; drawHeader(); route(); };
}

/* ---------------------------------------------------------------- Router */
async function route() {
  const p = location.hash.replace(/^#\/?/, '').split('/');
  STATE.fresh = true;  // frische Navigation: Direktlinks (z. B. vom QR-Etikett) dürfen den Gerätedialog öffnen
  drawHeader();
  try {
    if (p[0] === 'reset' && p[1]) return viewReset(p[1]);
    if (!STATE.user && p[0] === 'p' && p[1]) STATE.after = location.hash;  // nach der Anmeldung dorthin
    if (!STATE.user) { crumbs([]); return STATE.first_run ? (p[0] === 'wiederherstellen' ? viewRestore() : viewSetup()) : viewLogin(p[0] === 'registrieren' ? 'register' : p[0] === 'vergessen' ? 'forgot' : 'login'); }
    if (p[0] === 'p' && p[1]) await viewProfile(+p[1], p[2] || 'uebersicht', p[3]);
    else if (p[0] === 'katalog') await (p[1] === 'regeln' ? viewRules() : viewCatalog());
    else if (p[0] === 'einstellungen') await viewSettings(+p[1] || 0);
    else if (p[0] === 'konto') await viewAccount(+p[1] || 0);
    else await viewProfiles();
  } catch (e) {
    if (e.status === 401) return;
    app.innerHTML = `<div class="page"><h1>${t('Das hat nicht geklappt')}</h1><p class="sub">${h(e.message)}</p><a class="btn" href="#/">${t('Zur Übersicht')}</a></div>`;
  }
}
window.addEventListener('hashchange', route);

/* ---------------------------------------------------------------- Anmeldung */
function authFrame(title, sub, body) {
  app.innerHTML = `<div class="auth"><canvas class="auth-net" aria-hidden="true"></canvas><div class="panel">
    <div class="logo"><img src="/logo.svg" alt="" width="44" height="44"><div><b>díktyo</b><small>${t('Netzwerk-Dokumentation für dein Heimnetz')}</small></div></div>
    <h3>${h(title)}</h3>${sub ? `<p class="sub">${sub}</p>` : ''}${body}</div></div>`;
  try { netBg($('.auth-net', app)); } catch { }  // nur Schmuck: ohne Canvas bleibt das ruhige Hintergrundbild
}
const pwHint = () => t('Mindestens {n} Zeichen', { n: STATE.min_pw });

async function afterAuth(user) {
  STATE.user = user; STATE.first_run = false;
  if (user.lang && user.lang !== LANG) { LANG = user.lang; try { localStorage.setItem('dk_lang', LANG); } catch { } }
  themeApply(user.theme || THEME_DEFAULT);  // Darstellung folgt dem Konto
  try { const s = await (await fetch('/api/state')).json(); STATE.update = s.update; } catch { }  // z. B. Update-Hinweis für Admins
  const to = STATE.after || '#/'; STATE.after = null;
  if (location.hash === to) route(); else location.hash = to;
}

function viewSetup() {
  authFrame(t('Ersteinrichtung'), t('Lege das erste Konto an. Es wird Administrator und kann weitere Konten anlegen.'),
    `<form id="f"><label>${t('E-Mail-Adresse')}</label><input name="email" type="email" autocomplete="username" required>
     <label>${t('Passwort')}</label><input name="password" type="password" autocomplete="new-password" minlength="${STATE.min_pw}" required placeholder="${h(pwHint())}">
     <label>${t('Passwort wiederholen')}</label><input name="password2" type="password" autocomplete="new-password" required>
     <div class="actions"><span></span><button class="pri">${t('Konto anlegen')}</button></div></form>
     <p class="hint">${t('Umzug oder Neuinstallation?')} <a href="#/wiederherstellen">${t('Aus einer Sicherung wiederherstellen')}</a></p>`);
  $('#f').onsubmit = async ev => {
    ev.preventDefault(); const v = fd(ev.target);
    if (v.password !== v.password2) return toast(t('Die Passwörter stimmen nicht überein'), true);
    try { afterAuth((await api('POST', '/api/auth/register', { email: v.email, password: v.password })).user); } catch (e) { toast(e.message, true); }
  };
  $('input', app).focus();
}

function viewRestore() {
  authFrame(t('Aus Sicherung wiederherstellen'), t('Übernimmt Konten, Profile, Geräte und Einstellungen aus einer díktyo-Sicherung (ZIP). Danach meldest du dich mit deinem bisherigen Konto an.'),
    `<form id="f"><label>${t('Sicherungsdatei (ZIP)')}</label><input name="file" type="file" accept=".zip,application/zip" required>
     <label>${t('Backup-Passphrase (falls vergeben)')}</label><input name="passphrase" type="password" data-bwignore data-1p-ignore data-lpignore="true" autocomplete="off">
     <p class="hint">${t('Ohne Passphrase werden Konten und Daten übernommen, gespeicherte Zugangsdaten (z. B. SMTP-Passwort) aber nicht.')}</p>
     <div class="actions"><a href="#/">${t('Zurück')}</a><button class="pri">${t('Wiederherstellen')}</button></div></form>`);
  $('#f').onsubmit = async ev => {
    ev.preventDefault();
    const btn = $('button.pri', ev.target); btn.disabled = true;
    try {
      const r = await api('POST', '/api/restore', new FormData(ev.target));
      STATE.first_run = false;
      toast(t('Wiederhergestellt: {u} Konten, {p} Profile, {d} Geräte', { u: r.users, p: r.profiles, d: r.devices }));
      location.hash = '#/';
    } catch (e) { toast(e.message, true); btn.disabled = false; }
  };
}

/* Passkeys (WebAuthn): base64url <-> ArrayBuffer, Browser-Dialog aufrufen, Antwort für den Server aufbereiten */
const pkB = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - s.length % 4) % 4)), ch => ch.charCodeAt(0)).buffer;
const pkS = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const pkSupported = () => !!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext);
function pkError(e) {
  if (e?.name === 'NotAllowedError' || e?.name === 'AbortError') return t('Abgebrochen oder kein passender Passkey');
  if (e?.name === 'InvalidStateError') return t('Dieser Passkey ist schon angelegt');
  if (e?.name === 'SecurityError') return t('Passkeys gehen nur über HTTPS mit Namen (oder localhost), nicht über eine IP-Adresse');
  return e?.message || String(e);
}
async function pkCreate(pub) {
  const o = { ...pub, challenge: pkB(pub.challenge), user: { ...pub.user, id: pkB(pub.user.id) },
    excludeCredentials: (pub.excludeCredentials || []).map(c => ({ ...c, id: pkB(c.id) })) };
  const c = await navigator.credentials.create({ publicKey: o });
  return { id: c.id, rawId: pkS(c.rawId), type: c.type, response: { clientDataJSON: pkS(c.response.clientDataJSON),
    attestationObject: pkS(c.response.attestationObject), transports: c.response.getTransports?.() || [] } };
}
async function pkGet(pub) {
  const c = await navigator.credentials.get({ publicKey: { ...pub, challenge: pkB(pub.challenge), allowCredentials: [] } });
  return { id: c.id, rawId: pkS(c.rawId), type: c.type, response: { clientDataJSON: pkS(c.response.clientDataJSON),
    authenticatorData: pkS(c.response.authenticatorData), signature: pkS(c.response.signature),
    userHandle: c.response.userHandle ? pkS(c.response.userHandle) : null } };
}
async function passkeyLogin() {
  try {
    const o = await api('POST', '/api/auth/passkey/options', {});
    const credential = await pkGet(o.publicKey);
    afterAuth((await api('POST', '/api/auth/passkey/login', { ticket: o.ticket, credential })).user);
  } catch (e) { toast(pkError(e), true); }
}

function viewLogin(mode) {
  if (mode === 'register' && STATE.registration_open) {
    authFrame(t('Konto anlegen'), '', `<form id="f"><label>${t('E-Mail-Adresse')}</label><input name="email" type="email" autocomplete="username" required>
      <label>${t('Passwort')}</label><input name="password" type="password" autocomplete="new-password" minlength="${STATE.min_pw}" required placeholder="${h(pwHint())}">
      <label>${t('Passwort wiederholen')}</label><input name="password2" type="password" autocomplete="new-password" required>
      <div class="actions"><a href="#/">${t('Zur Anmeldung')}</a><button class="pri">${t('Konto anlegen')}</button></div></form>`);
    $('#f').onsubmit = async ev => {
      ev.preventDefault(); const v = fd(ev.target);
      if (v.password !== v.password2) return toast(t('Die Passwörter stimmen nicht überein'), true);
      try { afterAuth((await api('POST', '/api/auth/register', { email: v.email, password: v.password })).user); } catch (e) { toast(e.message, true); }
    };
  } else if (mode === 'forgot') {
    authFrame(t('Passwort vergessen'), STATE.mail_enabled ? t('Gib deine E-Mail-Adresse ein. Du bekommst einen Link, mit dem du ein neues Passwort wählen kannst.') : '',
      STATE.mail_enabled
        ? `<form id="f"><label>${t('E-Mail-Adresse')}</label><input name="email" type="email" autocomplete="username" required>
           <div class="actions"><a href="#/">${t('Zur Anmeldung')}</a><button class="pri">${t('Link senden')}</button></div></form>`
        : `<p>${t('Der E-Mail-Versand ist nicht eingerichtet. Ein Administrator kann dir unter „Einstellungen → Benutzer“ ein neues Passwort geben, oder es wird auf dem Server gesetzt:')}</p>
           <div class="secret">diktyo reset-password ${h(t('deine@adresse.de'))}</div>
           <p class="hint">${t('Docker:')} <span class="mono">docker compose exec diktyo python -m app.cli reset-password …</span></p>
           <div class="actions"><a href="#/">${t('Zur Anmeldung')}</a></div>`);
    const f = $('#f');
    if (f) f.onsubmit = async ev => {
      ev.preventDefault();
      try { await api('POST', '/api/auth/forgot', fd(ev.target)); toast(t('Falls es ein Konto mit dieser Adresse gibt, ist der Link unterwegs.')); location.hash = '#/'; } catch (e) { toast(e.message, true); }
    };
  } else {
    authFrame(t('Anmelden'), '', `<form id="f"><label>${t('E-Mail-Adresse')}</label><input name="email" type="email" autocomplete="username" required>
      <label>${t('Passwort')}</label><input name="password" type="password" autocomplete="current-password" required>
      <div class="actions"><a href="#/vergessen">${t('Passwort vergessen?')}</a><button class="pri">${t('Anmelden')}</button></div></form>
      ${pkSupported() ? `<div class="sso"><span>${t('oder')}</span></div><button type="button" class="btn sso-btn" data-pklogin>
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="9" cy="8" r="4"/><path d="M2 21v-1a6 6 0 0 1 9.5-4.9"/><circle cx="18" cy="13" r="2.5"/><path d="M18 15.5V22l1.5-1.5L18 19"/></svg>
        ${t('Mit Passkey anmelden')}</button>` : ''}
      ${STATE.oidc?.enabled ? `<div class="sso"><span>${t('oder')}</span></div><a class="btn sso-btn" href="/api/auth/oidc/start?next=${encodeURIComponent(STATE.after || '')}">
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3M15 8l2 2"/></svg>
        ${t('Anmelden mit {n}', { n: h(STATE.oidc.label) })}</a>` : ''}
      ${STATE.registration_open ? `<p class="hint">${t('Noch kein Konto?')} <a href="#/registrieren">${t('Konto anlegen')}</a></p>` : ''}`);
    const pkb = $('[data-pklogin]'); if (pkb) pkb.onclick = passkeyLogin;
    $('#f').onsubmit = async ev => {
      ev.preventDefault();
      try {
        const r = await api('POST', '/api/auth/login', fd(ev.target));
        if (r.totp_required) return viewTotp(r.ticket);
        afterAuth(r.user);
      } catch (e) { toast(e.message, true); }
    };
  }
  const first = $('input', app); first && first.focus();
}

function viewReset(token) {
  crumbs([]);
  authFrame(t('Neues Passwort wählen'), '', `<form id="f"><label>${t('Neues Passwort')}</label><input name="password" type="password" autocomplete="new-password" minlength="${STATE.min_pw}" required placeholder="${h(pwHint())}">
    <label>${t('Passwort wiederholen')}</label><input name="password2" type="password" autocomplete="new-password" required>
    <div class="actions"><a href="#/">${t('Zur Anmeldung')}</a><button class="pri">${t('Speichern')}</button></div></form>`);
  $('#f').onsubmit = async ev => {
    ev.preventDefault(); const v = fd(ev.target);
    if (v.password !== v.password2) return toast(t('Die Passwörter stimmen nicht überein'), true);
    try {
      await api('POST', '/api/auth/reset', { token, password: v.password });
      STATE.user = null; toast(t('Passwort geändert. Bitte neu anmelden.')); location.hash = '#/';
    } catch (e) { toast(e.message, true); }
  };
  $('input', app).focus();
}

/* ---------------------------------------------------------------- Profile */
/* Profilbild: Foto oder Initialen (bis zwei Buchstaben) mit Farbe aus dem Namen */
function profileAvatar(p, cls = '') {
  if (p.photo) return `<img class="pav ${cls}" src="/api/profiles/${p.id}/photo?v=${encodeURIComponent(p.photo)}" alt="" loading="lazy">`;
  const ini = (p.name || '?').split(/[\s\-–_]+/).filter(Boolean).slice(0, 2).map(w => [...w][0]).join('').toUpperCase();
  let hsh = 0; for (const ch of p.name || '') hsh = (hsh * 31 + ch.charCodeAt(0)) >>> 0;
  return `<span class="pav ini ${cls}" style="--hue:${hsh % 360}" aria-hidden="true">${h(ini)}</span>`;
}
/* Bild wählen, quadratisch (Mitte) zuschneiden, auf 384 px verkleinern; WebP, sonst JPEG -> data:-URL */
function pickPhoto() {
  return new Promise((resolve, reject) => {
    const inp = Object.assign(document.createElement('input'), { type: 'file', accept: 'image/jpeg,image/png,image/webp,image/heic,image/*' });
    inp.onchange = () => {
      const file = inp.files[0]; if (!file) return resolve(null);
      const img = new Image(), url = URL.createObjectURL(file);
      img.onload = () => {
        const S = 384, side = Math.min(img.naturalWidth, img.naturalHeight);
        const cv = Object.assign(document.createElement('canvas'), { width: S, height: S });
        cv.getContext('2d').drawImage(img, (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 2, side, side, 0, 0, S, S);
        URL.revokeObjectURL(url);
        let data = cv.toDataURL('image/webp', 0.85);
        if (!data.startsWith('data:image/webp')) data = cv.toDataURL('image/jpeg', 0.85);
        resolve(data);
      };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error(t('Bild nicht lesbar'))); };
      img.src = url;
    };
    inp.click();
  });
}
async function photoPanel(el, pid, p) {
  if (!el) return;
  const canEdit = p.role !== 'view';
  el.innerHTML = `<div class="panel photo-panel"><h3>${t('Profilbild')}</h3>
    <div class="row" style="gap:16px;align-items:center">${profileAvatar(p, 'lg')}
      <div><p class="muted small" style="margin:0 0 8px">${t('Foto oder Logo für dieses Netz – erscheint auf der Profilseite und über den Reitern. Wird quadratisch zugeschnitten (Mitte).')}</p>
      ${canEdit ? `<div class="row" style="gap:6px"><button type="button" class="sm" data-ppick>${p.photo ? t('Anderes Foto wählen') : t('Foto wählen')}</button>
        ${p.photo ? `<button type="button" class="sm danger" data-pdelphoto>${t('Entfernen')}</button>` : ''}</div>` : ''}</div></div></div>`;
  const pick = $('[data-ppick]', el);
  if (pick) pick.onclick = async () => {
    try {
      const data = await pickPhoto(); if (!data) return;
      const r = await api('PUT', `/api/profiles/${pid}/photo`, { data });
      p.photo = r.photo; toast(t('Profilbild gespeichert')); photoPanel(el, pid, p);
    } catch (e) { toast(e.message, true); }
  };
  const del = $('[data-pdelphoto]', el);
  if (del) del.onclick = async () => {
    try { await api('DELETE', `/api/profiles/${pid}/photo`); p.photo = ''; toast(t('Profilbild entfernt')); photoPanel(el, pid, p); } catch (e) { toast(e.message, true); }
  };
}

async function viewProfiles() {
  crumbs([]);
  const { profiles } = await api('GET', '/api/profiles');
  app.innerHTML = `<div class="page"><h1>${t('Profile')}</h1>
    <p class="sub">${t('Ein Profil ist ein Netz bzw. Standort, zum Beispiel Zuhause, Eltern oder Ferienhaus. Profile lassen sich mit anderen Konten teilen.')}</p>
    <div class="cards pcards">${profiles.map(p => `<div class="card pcard2" data-id="${p.id}" role="link" tabindex="0">
        <div class="pc-head">${profileAvatar(p)}<div class="pc-txt"><b>${h(p.name)}</b>${p.description ? `<p>${h(p.description)}</p>` : ''}</div></div>
        <span class="row"><span class="badge ${p.role}">${t(ROLE[p.role])}</span>${!p.member ? `<span class="badge admin">${t('Admin-Zugriff')}</span>` : ''}
        <small>${p.members === 2 ? t('geteilt mit 1 Konto') : p.members > 2 ? t('geteilt mit {n} Konten', { n: p.members - 1 }) : t('nicht geteilt')}</small></span>
        <span class="row card-acts"><a class="btn sm" href="#/konto/${p.id}" data-stop>${t(p.role === 'owner' ? 'Teilen' : 'Mitglieder')}</a>
          <a class="btn sm" href="#/einstellungen/${p.id}" data-stop>${t('Einstellungen')}</a>
          ${p.role !== 'view' ? `<button type="button" class="sm" data-pedit data-stop>${t('Bearbeiten')}</button>` : ''}
          ${p.role === 'owner' ? `<button type="button" class="sm danger" data-pdel data-stop>${t('Löschen')}</button>` : ''}</span>
      </div>`).join('')}
      <button class="card new" data-new>${t('+ Neues Profil')}</button></div></div>`;
  $$('[data-id]', app).forEach(b => {
    b.onclick = e => { if (!e.target.closest('[data-stop]')) location.hash = `#/p/${b.dataset.id}`; };
    b.onkeydown = e => { if (e.key === 'Enter' && e.target === b) location.hash = `#/p/${b.dataset.id}`; };
  });
  const byId = id => profiles.find(x => x.id === +id);
  $$('[data-pedit]', app).forEach(b => b.onclick = async () => {  // Profil bearbeiten/löschen (früher in der Leiste über den Tabs)
    const p = byId(b.closest('[data-id]').dataset.id);
    if (await profileDialog(t('Profil bearbeiten'), p, t('Speichern'), v => api('PUT', `/api/profiles/${p.id}`, v))) viewProfiles();
  });
  $$('[data-pdel]', app).forEach(b => b.onclick = async () => {
    const p = byId(b.closest('[data-id]').dataset.id);
    if (!await confirmDlg(t('Profil löschen'), t('Profil „{n}“ mit allen Daten endgültig löschen?', { n: h(p.name) }), t('Löschen'))) return;
    try { await api('DELETE', `/api/profiles/${p.id}`); toast(t('Profil gelöscht')); viewProfiles(); } catch (e) { toast(e.message, true); }
  });
  $('[data-new]', app).onclick = async () => {
    const r = await profileDialog(t('Neues Profil'), {}, t('Anlegen'), v => api('POST', '/api/profiles', v));
    if (r) location.hash = `#/p/${r.profile.id}`;
  };
}

function profileDialog(title, p, ok, save) {
  return dialog(title, `<label>${t('Name')}</label><input name="name" required maxlength="120" value="${h(p.name || '')}" placeholder="${t('z. B. Zuhause')}">
    <label>${t('Beschreibung (optional)')}</label><textarea name="description" rows="3" maxlength="2000" placeholder="${t('z. B. Adresse, Anschluss, Besonderheiten')}">${h(p.description || '')}</textarea>`,
    { ok, onOk: f => save(fd(f)) });
}

// Topologie A und B sind ein Reiter mit Umschalter; Ausgabe und Integrationen stehen rechts (Integrationen hervorgehoben)
const TABS = [['uebersicht', 'Übersicht'], ['geraete', 'Geräte'], ['topologie', 'Topologie'], ['verlauf', 'Verlauf'], ['posteingang', 'Posteingang'], ['netzscan', 'Netzscan'], ['ipam', 'IPAM'], ['vlanplan', 'VLAN-Plan'], ['portfreigaben', 'Portfreigaben'], ['weltkarte', 'Weltkarte'], ['sicherheit', 'Sicherheit'], ['standorte', 'Standorte'], ['verkabelung', 'Verkabelung'], ['aktionen', 'Aktionen'], ['ausgabe', 'Ausgabe'], ['integrationen', 'Integrationen']];
const TAB_CLS = { ausgabe: 'tab-right', integrationen: 'tab-int' };
async function viewProfile(pid, tab, sub, keep = null) {
  if (tab === 'freigabe') { location.replace(`#/konto/${pid}`); return; }  // Freigabe liegt jetzt unter „Mein Konto“
  if (tab === 'topologie-b') { try { localStorage.setItem('dk_topo_view', 'b'); } catch { } location.replace(`#/p/${pid}/topologie`); return; }  // alter Link
  if (!TABS.some(x => x[0] === tab)) tab = 'uebersicht';
  let r;
  try { r = await api('GET', `/api/profiles/${pid}`); } catch (e) {
    if (e.status === 404) { try { localStorage.removeItem('dk_last_profile'); } catch { } }
    throw e;
  }
  try { localStorage.setItem('dk_last_profile', String(pid)); } catch { }
  drawHeader();
  const p = r.profile, isOwner = p.role === 'owner', canEdit = p.role !== 'view';
  crumbs([[t('Profile'), '#/'], [p.name]]);
  app.innerHTML = `<div class="page full">
    <nav class="tabs" aria-label="${h(p.name)}">${TABS.map(([k, n]) => `<a href="#/p/${pid}/${k}" class="${k === tab ? 'on' : ''} ${TAB_CLS[k] || ''}">${k === 'integrationen' ? '<span class="tab-ic" aria-hidden="true">⚙</span>' : ''}${t(n)}${k === 'posteingang' && r.inbox ? ` <span class="count">${r.inbox}</span>` : ''}</a>`).join('')}</nav>
    <div id="tab"></div></div>`;
  // Neu laden (nach dem Speichern, automatische Aktualisierung) ohne Sprung nach oben: Höhe halten, bis Diagramme da sind
  const scroller = () => document.querySelector('main') || document.scrollingElement;  // gescrollt wird <main>, nicht das Fenster
  const reload = () => viewProfile(pid, tab, sub, { y: scroller().scrollTop, h: ($('#tab') || {}).offsetHeight || 0 });
  const ctx = { pid, p, members: r.members, canEdit, isOwner, sub, el: $('#tab'), reload, reloaded: !!keep };
  if (keep) { ctx.el.style.minHeight = keep.h + 'px'; scroller().scrollTop = keep.y; }
  if (Object.hasOwn(window.INV, tab) && TABS.some(x => x[0] === tab)) await window.INV[tab](ctx);
  if (keep) {
    scroller().scrollTop = keep.y;
    setTimeout(() => { if (document.body.contains(ctx.el)) ctx.el.style.minHeight = ''; }, 2500);
  }
}

function renderSharing(ctx) {
  const { pid, p, isOwner } = ctx;  // ctx = { pid, p, members, isOwner, el, reload }
  const owners = ctx.members.filter(m => m.role === 'owner').length;
  ctx.el.innerHTML = `
    <div class="table-wrap"><table><thead><tr><th>${t('E-Mail-Adresse')}</th><th>${t('Rolle')}</th><th></th></tr></thead><tbody>
      ${ctx.members.map(m => `<tr data-uid="${m.user_id}"><td>${h(m.email)}${m.user_id === STATE.user.id ? ` <span class="muted">(${t('du')})</span>` : ''}</td>
        <td>${isOwner ? `<select data-role style="max-width:160px">${Object.keys(ROLE).map(k => `<option value="${k}" ${k === m.role ? 'selected' : ''}>${t(ROLE[k])}</option>`).join('')}</select>` : `<span class="badge ${m.role}">${t(ROLE[m.role])}</span>`}</td>
        <td class="act">${isOwner && m.user_id !== STATE.user.id ? `<button class="sm danger" data-rm>${t('Entfernen')}</button>` : ''}${m.user_id === STATE.user.id && p.member && !(m.role === 'owner' && owners === 1) ? `<button class="sm" data-leave>${t('Verlassen')}</button>` : ''}</td></tr>`).join('')}
    </tbody></table></div>
    ${isOwner ? `<form class="row" id="share" style="margin-top:12px"><input name="email" type="email" required placeholder="${t('E-Mail-Adresse eines vorhandenen Kontos')}" style="flex:1;min-width:220px">
      <select name="role" style="width:auto">${['view', 'edit', 'owner'].map(k => `<option value="${k}">${t(ROLE[k])}</option>`).join('')}</select>
      <button class="pri">${t('Teilen')}</button></form>` : ''}
    <p class="muted">${t('Lesen: nur ansehen. Bearbeiten: Geräte und Netz ändern. Besitzer: zusätzlich teilen und löschen.')}</p>`;
  $$('[data-role]', ctx.el).forEach(s => s.onchange = async () => {
    try { await api('PUT', `/api/profiles/${pid}/members/${s.closest('tr').dataset.uid}`, { role: s.value }); toast(t('gespeichert')); } catch (e) { toast(e.message, true); }
    ctx.reload();
  });
  $$('[data-rm]', ctx.el).forEach(b => b.onclick = async () => {
    try { await api('DELETE', `/api/profiles/${pid}/members/${b.closest('tr').dataset.uid}`); ctx.reload(); } catch (e) { toast(e.message, true); }
  });
  const lv = $('[data-leave]', ctx.el);
  if (lv) lv.onclick = async () => {
    if (!await confirmDlg(t('Profil verlassen'), t('Du verlierst den Zugriff auf „{n}“, bis dich ein Besitzer wieder einlädt.', { n: h(p.name) }), t('Verlassen'))) return;
    try { await api('DELETE', `/api/profiles/${pid}/members/${STATE.user.id}`); location.hash = '#/konto'; } catch (e) { toast(e.message, true); }
  };
  const sh = $('#share', ctx.el);
  if (sh) sh.onsubmit = async ev => {
    ev.preventDefault();
    try { await api('POST', `/api/profiles/${pid}/members`, fd(ev.target)); toast(t('Profil geteilt')); ctx.reload(); } catch (e) { toast(e.message, true); }
  };
}

/* ---------------------------------------------------------------- Einstellungen */
async function viewSettings(pidWant = 0) {
  crumbs([[t('Einstellungen')]]);
  const u = STATE.user;
  const [ul, st, pl] = await Promise.all([u.is_admin ? api('GET', '/api/users') : null, u.is_admin ? api('GET', '/api/settings') : null, api('GET', '/api/profiles')]);
  const smtp = st?.smtp || {};
  const profiles = pl.profiles || [];
  let last = 0; try { last = +localStorage.getItem('dk_last_profile') || 0; } catch { }
  const pid = [pidWant, last].find(x => x && profiles.some(p => p.id === x)) || (profiles[0] || {}).id || 0;
  const pname = (profiles.find(p => p.id === pid) || {}).name || '';
  const smtpHtml = u.is_admin ? `<form class="panel" id="smtp"><h3>${t('E-Mail-Versand')}</h3><p class="muted" style="margin-top:0">${t('Für Benachrichtigungen per E-Mail und „Passwort vergessen“. Ohne E-Mail-Versand setzt ein Administrator Passwörter in der Benutzerliste oder auf dem Server.')}</p>
      <div class="grid2">
        <div><label>${t('SMTP-Server')}</label><input name="host" value="${h(smtp.host || '')}" placeholder="smtp.example.com"></div>
        <div><label>${t('Port')}</label><input name="port" inputmode="numeric" value="${h(smtp.port || '587')}"></div>
        <div><label>${t('Verschlüsselung')}</label><select name="security">${[['starttls', 'STARTTLS'], ['ssl', 'SSL/TLS'], ['none', t('keine')]].map(([k, n]) => `<option value="${k}" ${(smtp.security || 'starttls') === k ? 'selected' : ''}>${n}</option>`).join('')}</select></div>
        <div><label>${t('Benutzername')}</label><input name="user" autocomplete="off" value="${h(smtp.user || '')}"></div>
        <div><label>${t('Passwort')}</label><input name="password" type="password" data-bwignore data-1p-ignore data-lpignore="true" autocomplete="new-password" value="${h(smtp.password || '')}"></div>
        <div><label>${t('Absender')}</label><input name="sender" value="${h(smtp.sender || '')}" placeholder="diktyo@example.com"></div>
      </div>
      <label>${t('Adresse der Weboberfläche (für Links in E-Mails, optional)')}</label><input name="app_url" value="${h(smtp.app_url || '')}" placeholder="http://192.168.178.50:8090">
      <div class="row" style="margin-top:14px"><button class="pri">${t('Speichern')}</button><button type="button" data-test ${smtp.host ? '' : 'disabled'}>${t('Testmail an mich senden')}</button></div>
    </form>` : '';
  app.innerHTML = `<div class="page settings full"><h1>${t('Einstellungen')}</h1><p class="sub">${t('Persönliches (Passwort, zweiter Faktor, Sitzungen, Freigaben) steht unter')} <a href="#/konto">${t('Mein Konto')}</a>.</p>
    ${u.is_admin ? `<div id="updbox"></div>` : ''}
    <div class="row between set-group"><h2>${t('Profil-Einstellungen')}</h2>
      ${profiles.length ? `<label class="row" style="margin:0;gap:8px">${t('Profil')} <select id="setprof" style="width:auto">${profiles.map(p => `<option value="${p.id}" ${p.id === pid ? 'selected' : ''}>${h(p.name)}</option>`).join('')}</select></label>` : ''}</div>
    <div class="set-grid set-wide set-prof">
      ${profiles.length || u.is_admin ? `<div class="set-combo-wrap ${u.is_admin && profiles.length ? 'two' : ''}"><div class="panel set-combo"><h3>${u.is_admin ? t('Benachrichtigungen und E-Mail-Versand') : t('Benachrichtigungen')}</h3>
        <div class="set-combo-in">
          ${profiles.length ? `<div class="set-half"><div class="set-scope">${t('Profil')}: <b>${h(pname)}</b></div><div id="notifybox"></div></div>` : ''}
          ${u.is_admin ? `<div class="set-half"><div class="set-scope">${t('System – für alle Profile')}</div>${smtpHtml}</div>` : ''}
        </div></div></div>` : ''}
      ${profiles.length ? `<div id="quarbox"></div><div id="photobox"></div>` : ''}
    </div>
    ${profiles.length ? '' : `<p class="muted">${t('Noch kein Profil.')}</p>`}
    ${u.is_admin ? `
    <h2 class="set-group">${t('System')}</h2>
    <div class="set-grid set-wide">
    <div class="set-span"><div class="panel"><h3>${t('Konten')}</h3>
    <div class="table-wrap"><table><thead><tr><th>${t('E-Mail-Adresse')}</th><th>${t('Rolle')}</th><th>${t('Profile')}</th><th>${t('Letzte Anmeldung')}</th><th></th></tr></thead><tbody>
      ${ul.users.map(x => `<tr data-uid="${x.id}"><td>${h(x.email)}${x.id === u.id ? ` <span class="muted">(${t('du')})</span>` : ''}</td>
        <td>${x.is_admin ? `<span class="badge admin">${t('Administrator')}</span>` : `<span class="badge">${t('Benutzer')}</span>`}${x.totp ? ` <span class="badge ok" title="${h(t('Zweiter Faktor eingeschaltet'))}">2FA</span>` : ''}</td>
        <td class="mono">${x.profiles}</td><td class="mono">${fmtDate(x.last_login)}</td>
        <td class="act">${x.id !== u.id ? `<button class="sm" data-admin="${x.is_admin ? 0 : 1}">${x.is_admin ? t('Admin entziehen') : t('Zum Admin machen')}</button><button class="sm" data-newpw>${t('Neues Passwort')}</button>${x.totp ? `<button class="sm" data-reset2fa>${t('2FA zurücksetzen')}</button>` : ''}<button class="sm danger" data-deluser>${t('Löschen')}</button>` : ''}</td></tr>`).join('')}
    </tbody></table></div>
    <div class="row" style="margin-top:12px"><button class="pri" data-adduser>${t('+ Konto anlegen')}</button>
      <label class="chk" style="margin:0"><input type="checkbox" id="regopen" ${st.registration_open ? 'checked' : ''}> ${t('Selbstregistrierung erlauben')}</label></div></div></div>

    </div>
    <div class="sys-grid">
      <div id="oidcbox"></div>
      <div id="detection"></div>
      <div id="aibox"></div>
      <div id="backup"></div>
      <div id="dbbox"></div>
    </div>` : ''}
  </div>`;

  const sp = $('#setprof', app);
  if (sp) sp.onchange = () => { location.hash = `#/einstellungen/${sp.value}`; };
  if (pid) profileSettings(pid, profiles.find(p => p.id === pid));
  if (u.is_admin) { oidcSettings($('#oidcbox', app)); updatePanel($('#updbox', app)); }
  if (!u.is_admin) return;
  const reload = () => viewSettings();
  const uidOf = el => +el.closest('tr').dataset.uid;
  const emailOf = el => el.closest('tr').firstElementChild.firstChild.textContent;
  $$('[data-admin]', app).forEach(b => b.onclick = async () => { try { await api('PUT', `/api/users/${uidOf(b)}`, { is_admin: b.dataset.admin === '1' }); reload(); } catch (e) { toast(e.message, true); } });
  $$('[data-newpw]', app).forEach(b => b.onclick = async () => {
    if (!await confirmDlg(t('Neues Passwort'), t('Für {e} wird ein neues Passwort erzeugt. Alle Sitzungen dieses Kontos werden abgemeldet.', { e: h(emailOf(b)) }), t('Erzeugen'))) return;
    try { const r = await api('PUT', `/api/users/${uidOf(b)}`, { new_password: true }); await showSecret(t('Neues Passwort'), emailOf(b), r.password); } catch (e) { toast(e.message, true); }
  });
  $$('[data-reset2fa]', app).forEach(b => b.onclick = async () => {
    if (!await confirmDlg(t('2FA zurücksetzen'), t('Den zweiten Faktor von {e} ausschalten (z. B. Handy verloren)? Alle Sitzungen dieses Kontos werden abgemeldet; danach meldet es sich nur mit Passwort an und kann den zweiten Faktor neu einrichten.', { e: h(emailOf(b)) }), t('Zurücksetzen'))) return;
    try { await api('PUT', `/api/users/${uidOf(b)}`, { reset_2fa: true }); toast(t('gespeichert')); reload(); } catch (e) { toast(e.message, true); }
  });
  $$('[data-deluser]', app).forEach(b => b.onclick = async () => {
    if (!await confirmDlg(t('Konto löschen'), t('{e} endgültig löschen? Profile, deren einziger Besitzer dieses Konto ist, gehen an dich über.', { e: h(emailOf(b)) }), t('Löschen'))) return;
    try { await api('DELETE', `/api/users/${uidOf(b)}`); reload(); } catch (e) { toast(e.message, true); }
  });
  $('[data-adduser]', app).onclick = async () => {
    const r = await dialog(t('Konto anlegen'), `<label>${t('E-Mail-Adresse')}</label><input name="email" type="email" required>
      <label>${t('Passwort (leer lassen für ein zufälliges)')}</label><input name="password" type="password" autocomplete="new-password">
      <label class="chk"><input type="checkbox" name="is_admin"> ${t('Administrator')}</label>`,
      { ok: t('Anlegen'), onOk: f => { const v = fd(f); return api('POST', '/api/users', { email: v.email, password: v.password || undefined, is_admin: !!v.is_admin }); } });
    if (!r) return;
    if (r.password) await showSecret(t('Konto angelegt'), r.user.email, r.password); else toast(t('Konto angelegt'));
    reload();
  };
  $('#regopen').onchange = async ev => {
    try { await api('PUT', '/api/settings', { registration_open: ev.target.checked }); STATE.registration_open = ev.target.checked; toast(t('gespeichert')); } catch (e) { toast(e.message, true); }
  };
  $('#smtp').onsubmit = async ev => {
    ev.preventDefault();
    try { await api('PUT', '/api/settings', { smtp: fd(ev.target) }); toast(t('gespeichert')); STATE.mail_enabled = !!fd(ev.target).host; reload(); } catch (e) { toast(e.message, true); }
  };
  $('[data-test]', app).onclick = async () => {
    try { const r = await api('POST', '/api/settings/smtp/test'); toast(t('Testmail an {e} gesendet', { e: r.to })); } catch (e) { toast(e.message, true); }
  };
  await renderDetection($('#detection'));
  $('#detection').classList.add('set-tile');
  await renderAI($('#aibox'));
  await renderBackup($('#backup'));
  dbPanel($('#dbbox'));
}

async function renderDetection(el) {
  const r = await api('GET', '/api/settings/detection');
  el.innerHTML = `<form class="panel stack" id="det"><h3>${t('Erkennung')}</h3>
    <div class="grid2">
      <div><label>${t('Fingerbank-API-Schlüssel (optional)')}</label><input name="fingerbank_key" type="password" data-bwignore data-1p-ignore data-lpignore="true" autocomplete="off" value="${h(r.fingerbank_key)}">
        <small class="muted">${t('Kostenlos auf fingerbank.org. Wird nur genutzt, wenn er in einem Profil unter Netzscan eingeschaltet ist; dann gehen MAC-Adresse und Hostname an fingerbank.org.')}</small></div>
      <div><label>${t('Herstellerliste (IEEE)')}</label><p style="margin:4px 0">${r.oui.entries ? t('{n} Einträge, Stand {d}', { n: r.oui.entries.toLocaleString(), d: h(r.oui.updated) }) : t('noch nicht geladen')}</p>
        <button type="button" class="sm" id="ouiup">${t('Jetzt aktualisieren')}</button>
        <small class="muted block">${t('Wird zur Laufzeit von der IEEE geladen und alle 30 Tage erneuert.')}</small></div>
      <div><label>${t('Messwerte aufbewahren')}</label><select id="mdays">${[1, 2, 3, 7, 14].map(v => `<option value="${v}" ${v === r.metrics_days ? 'selected' : ''}>${t('{n} Tage', { n: v })}</option>`).join('')}</select>
        <small class="muted block">${t('WAN- und Port-Traffic. Standard 2 Tage, höchstens 14.')}</small></div>
    </div>
    <p class="muted small" style="margin:0">${t('Hintergrunddienst')}: ${r.worker.running ? `<span class="okc">${t('läuft')}</span>` : `<span class="offc">${t('läuft nicht')}</span>`} · nmap: ${r.worker.nmap ? t('ja') : t('nein')} · ${t('Betriebssystem-Erkennung')}: ${r.worker.raw ? t('ja') : t('nein')}</p>
    <div class="row"><button class="pri">${t('Speichern')}</button></div></form>`;
  $('#mdays', el).onchange = async ev => { try { await api('PUT', '/api/settings/metrics', { days: +ev.target.value }); toast(t('gespeichert')); } catch (e) { toast(e.message, true); } };
  $('#det', el).onsubmit = async ev => { ev.preventDefault(); try { await api('PUT', '/api/settings/detection', fd(ev.target)); toast(t('gespeichert')); renderDetection(el); } catch (e) { toast(e.message, true); } };
  $('#ouiup', el).onclick = async ev => {
    ev.target.disabled = true;
    try { const x = await api('POST', '/api/settings/oui/update'); toast(t('{n} Einträge geladen', { n: x.entries.toLocaleString() })); renderDetection(el); }
    catch (e) { toast(e.message, true); ev.target.disabled = false; }
  };
}

/* KI (Claude API) für die Katalog-Recherche */
async function renderAI(el) {
  const r = await api('GET', '/api/settings/ai');
  el.innerHTML = `<form class="panel stack" id="aif"><h3>${t('KI-Recherche (Claude API)')}</h3>
    <p class="muted small" style="margin:0">${t('Optional. Im Katalog recherchiert Claude mit der Websuche Datenblätter (Ports, WLAN, Eckdaten) und schlägt einen Eintrag mit Quellen vor. Gesendet werden nur Hersteller, Modell und erkannte Eckdaten – nie Seriennummern, IP-Adressen oder Daten aus deinem Netz. Die Kosten trägt dein Anthropic-Konto (meist wenige Cent je Recherche).')}</p>
    <div class="grid2">
      <div><label>${t('API-Schlüssel')}</label><input name="key" type="password" data-bwignore data-1p-ignore data-lpignore="true" autocomplete="off" value="${h(r.key)}" placeholder="sk-ant-…">
        <small class="muted">${t('Aus der Claude Console (platform.claude.com → API Keys). Wird verschlüsselt gespeichert.')}</small></div>
      <div><label>${t('Modell')}</label><select name="model">${r.models.map(m => `<option value="${m.id}" ${m.id === r.model ? 'selected' : ''}>${h(m.name)} – $${m.price_in}/$${m.price_out} ${t('je 1 Mio. Token')}</option>`).join('')}</select>
        <small class="muted">${t('Standard: Claude Opus 5.5 (beste Recherche). Dazu kommen 1 Cent je Websuche (höchstens 5 je Recherche).')}</small></div>
    </div>
    <div class="row"><button class="pri">${t('Speichern')}</button><button type="button" class="sm" data-aitest>${t('Schlüssel testen')}</button><span class="small" id="aires"></span></div></form>`;
  $('#aif', el).onsubmit = async ev => { ev.preventDefault(); try { await api('PUT', '/api/settings/ai', fd(ev.target)); toast(t('gespeichert')); renderAI(el); } catch (e) { toast(e.message, true); } };
  $('[data-aitest]', el).onclick = async ev => {
    ev.target.disabled = true; const out = $('#aires', el); out.className = 'small muted'; out.textContent = t('prüfe …');
    try { const x = await api('POST', '/api/settings/ai/test', fd($('#aif', el))); out.className = 'small okc'; out.textContent = '✓ ' + t('Schlüssel ok ({m})', { m: x.model }); }
    catch (e) { out.className = 'small errtxt'; out.textContent = '✗ ' + e.message; }
    ev.target.disabled = false;
  };
}

/* Sicherung: Ziele wie bei PanelAtlas (Ordner/NAS, WebDAV, rclone), tägliche Sicherung, Passphrase für Zugangsdaten */
const TARGET = { local: 'Ordner / NAS', webdav: 'WebDAV (z. B. Nextcloud)', rclone: 'rclone (Google Drive, OneDrive, S3 …)' };
async function renderBackup(el) {
  const { settings: s, last } = await api('GET', '/api/backup');
  const row = tg => (tg = { ...tg, type: Object.hasOwn(TARGET, tg.type) ? tg.type : 'local' }, `<div class="target panel" data-type="${h(tg.type)}">
      <div class="row between"><b>${t(TARGET[tg.type])}</b><button type="button" class="sm danger" data-rmt>${t('Entfernen')}</button></div>
      ${tg.type === 'local' ? `<label>${t('Pfad im Container')}</label><input data-f="path" value="${h(tg.path || '')}" placeholder="/mnt/sicherung">`
      : tg.type === 'webdav' ? `<label>${t('Adresse')}</label><input data-f="url" value="${h(tg.url || '')}" placeholder="https://cloud.example.com/remote.php/dav/files/NAME/diktyo">
        <div class="grid2"><div><label>${t('Benutzername')}</label><input data-f="user" value="${h(tg.user || '')}"></div><div><label>${t('Passwort')}</label><input data-f="password" type="password" data-bwignore data-1p-ignore data-lpignore="true" autocomplete="new-password" value="${h(tg.password || '')}"></div></div>`
      : `<label>${t('rclone-Ziel')}</label><input data-f="remote" value="${h(tg.remote || '')}" placeholder="gdrive:diktyo">
        <small class="muted">${t('Form „Name:Ordner“, z. B. gdrive:diktyo. Der Name ist eine in rclone eingerichtete Verbindung.')} <span data-remotes></span></small>
        <div class="row" style="margin-top:6px"><button type="button" class="sm" data-gdrive>${t('Google Drive verbinden')}</button></div>`}</div>`);
  el.innerHTML = `<form class="panel stack" id="bk"><h3>${t('Sicherung')}</h3>
    <p class="muted" style="margin:0">${t('Jede Sicherung ist eine ZIP-Datei mit allen Konten, Profilen, Geräten und Einstellungen sowie einem PDF und CSV je Profil.')}</p>
    <div id="targets" class="stack">${s.targets.map(row).join('') || `<p class="muted" id="notargets">${t('Noch kein Sicherungsziel.')}</p>`}</div>
    <div class="row"><select id="newt" style="width:auto">${Object.keys(TARGET).map(k => `<option value="${k}">${t(TARGET[k])}</option>`).join('')}</select><button type="button" class="sm" id="addt">${t('+ Ziel hinzufügen')}</button></div>
    <div class="grid2">
      <div><label>${t('Automatisch sichern')}</label><select name="auto_hours">${[[0, 'aus'], [12, 'alle 12 Stunden'], [24, 'täglich'], [168, 'wöchentlich']].map(([v, n]) => `<option value="${v}" ${+s.auto_hours === v ? 'selected' : ''}>${t(n)}</option>`).join('')}</select>
        <small class="muted">${t('Nur wenn sich seit der letzten Sicherung etwas geändert hat.')}</small></div>
      <div><label>${t('Backup-Passphrase')}</label><input name="passphrase" type="password" data-bwignore data-1p-ignore data-lpignore="true" autocomplete="new-password" value="${h(s.passphrase)}" placeholder="${t('mindestens 8 Zeichen')}">
        <small class="muted">${t('Verschlüsselt gespeicherte Zugangsdaten in der Sicherung. Ohne Passphrase bleiben sie draußen. Gut aufheben: ohne sie lassen sich die Zugangsdaten nicht wiederherstellen.')}</small></div>
    </div>
    <div class="row"><button class="pri">${t('Speichern')}</button><button type="button" id="runbk">${t('Jetzt sichern')}</button>
      <a class="btn" href="/api/backup/download">${t('Sicherung herunterladen')}</a><button type="button" id="impbk">${t('Profile aus Sicherung importieren')}</button>
      <input type="file" id="impfile" accept=".zip,application/zip" hidden></div>
    ${last ? `<div class="last"><b>${t('Letzte Sicherung')}:</b> ${fmtDate(last.time)} · ${(last.size / 1024).toFixed(0)} KB
      <ul>${last.results.map(r => `<li class="${r.ok ? 'ok' : 'err'}">${r.ok ? '✓' : '✗'} ${h(r.target)} – ${h(ts(r.detail))}</li>`).join('')}</ul></div>` : ''}
  </form>`;
  const bindRm = () => {
    $$('[data-rmt]', el).forEach(b => b.onclick = () => b.closest('.target').remove());
    $$('[data-gdrive]', el).forEach(b => b.onclick = () => gdriveDialog(b.closest('.target')));
    rcloneInfo();
  };
  async function rcloneInfo() {
    if (!$('[data-remotes]', el)) return;
    try {
      const r = await api('GET', '/api/backup/rclone');
      $$('[data-remotes]', el).forEach(s => s.textContent = r.remotes == null ? t('rclone ist nicht installiert.')
        : r.remotes.length ? t('Eingerichtet: {n}', { n: r.remotes.map(x => `${x.name} (${x.type})`).join(', ') }) : t('Noch keine Verbindung eingerichtet.'));
    } catch { }
  }
  async function gdriveDialog(target) {
    const res = await dialog(t('Google Drive verbinden'), `<ol class="steps">
        <li>${t('Auf deinem PC (mit Browser) rclone installieren: <b>rclone.org/downloads</b> – unter Windows reicht die entpackte rclone.exe.')}</li>
        <li>${t('Dort in der Eingabeaufforderung bzw. im Terminal ausführen:')}<pre>rclone authorize "drive"</pre></li>
        <li>${t('Im Browser mit dem Google-Konto anmelden, in dem die Sicherungen landen sollen, und zustimmen.')}</li>
        <li>${t('rclone zeigt danach eine Zeile <b>{"access_token": …}</b> – die komplette Zeile kopieren und hier einfügen.')}</li></ol>
      <div class="grid2"><div><label>${t('Name der Verbindung')}</label><input name="name" value="gdrive" maxlength="32"></div></div>
      <label>${t('Token aus rclone authorize')}</label><textarea name="token" rows="4" class="mono" placeholder='{"access_token":"ya29…","token_type":"Bearer","refresh_token":"1//…","expiry":"…"}'></textarea>
      <p class="muted small">${t('díktyo erhält nur Zugriff auf Dateien, die es selbst in Google Drive anlegt (nicht auf deine übrigen Dateien). Das Token liegt in der rclone-Konfiguration im Datenverzeichnis von díktyo.')}</p>`,
      { ok: t('Verbinden'), wide: true, onOk: f => api('POST', '/api/backup/rclone/drive', fd(f)) });
    if (!res) return;
    const inp = $('[data-f=remote]', target);
    if (inp && (!inp.value || !inp.value.startsWith(res.name + ':'))) inp.value = res.remote;
    toast(t('Google Drive verbunden – Ziel {r}. Jetzt speichern.', { r: res.remote }));
    rcloneInfo();
  }
  bindRm();
  $('#addt', el).onclick = () => { const n = $('#notargets', el); if (n) n.remove(); const pick = $('#newt', el).value, type = Object.keys(TARGET).find(k => k === pick) || 'local';  // nur Typen aus der festen Liste
    $('#targets', el).insertAdjacentHTML('beforeend', row({ type })); bindRm(); };
  const collect = () => ({
    targets: $$('.target', el).map(d => Object.fromEntries([['type', d.dataset.type], ...$$('[data-f]', d).map(i => [i.dataset.f, secretVal(i).trim()])])),
    auto_hours: +$('[name=auto_hours]', el).value, passphrase: $('[name=passphrase]', el).value,
  });
  $('#bk', el).onsubmit = async ev => {
    ev.preventDefault();
    try { await api('PUT', '/api/backup', collect()); toast(t('gespeichert')); renderBackup(el); } catch (e) { toast(e.message, true); }
  };
  $('#runbk', el).onclick = async ev => {
    ev.target.disabled = true;
    try { await api('PUT', '/api/backup', collect()); const r = await api('POST', '/api/backup/run'); toast(r.results.every(x => x.ok) ? t('Sicherung erstellt') : t('Sicherung mit Fehlern, siehe unten'), !r.results.every(x => x.ok)); renderBackup(el); }
    catch (e) { toast(e.message, true); ev.target.disabled = false; }
  };
  $('#impbk', el).onclick = () => $('#impfile', el).click();
  $('#impfile', el).onchange = async ev => {
    const file = ev.target.files[0]; if (!file) return;
    const fdata = new FormData(); fdata.append('file', file);
    try { const r = await api('POST', '/api/backup/import', fdata); toast(t('{p} Profile mit {d} Geräten importiert', { p: r.profiles, d: r.devices })); } catch (e) { toast(e.message, true); }
    ev.target.value = '';
  };
}

/* ---------------------------------------------------------------- Start */
(async () => {
  await Promise.all([(async () => { try { STATE = { ...STATE, ...await (await fetch('/api/state')).json() }; } catch { } })(), loadMessages()]);
  if (STATE.user?.lang && STATE.user.lang !== LANG) { LANG = STATE.user.lang; try { localStorage.setItem('dk_lang', LANG); } catch { } }
  if (STATE.user) themeApply(STATE.user.theme || THEME_DEFAULT);
  const oidcErr = new URLSearchParams(location.search).get('oidc_error');
  if (oidcErr) history.replaceState(null, '', '/' + location.hash);
  await route();
  if (oidcErr) toast(t('Anmeldung über {n} fehlgeschlagen: {e}', { n: STATE.oidc?.label || 'OIDC', e: oidcErr }), true);
})();

/* Jedes Suchfeld bekommt ein ✕ zum Leeren (Firefox zeigt keins von selbst); löst „input“ aus, damit die Liste neu filtert */
(function clearableSearch() {
  const enhance = root => root.querySelectorAll?.('input[type=search]:not([data-clear])').forEach(inp => {
    inp.dataset.clear = '1';
    const wrap = document.createElement('span');
    wrap.className = 'searchbox';
    inp.replaceWith(wrap);
    wrap.append(inp);
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'search-x'; b.textContent = '✕'; b.title = t('Suche leeren'); b.tabIndex = -1;
    const vis = () => { b.hidden = !inp.value; };
    b.onclick = () => { inp.value = ''; inp.dispatchEvent(new Event('input', { bubbles: true })); inp.dispatchEvent(new Event('change', { bubbles: true })); vis(); inp.focus(); };
    inp.addEventListener('input', vis);
    wrap.append(b); vis();
  });
  new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 && (n.matches?.('input[type=search]') ? enhance(n.parentNode) : enhance(n)))))
    .observe(document.body, { childList: true, subtree: true });
  enhance(document);
})();


/* Einstellungen je Profil: Benachrichtigungen und Quarantäne (früher im Reiter Integrationen) */
async function profileSettings(pid, p) {
  const ctx = { pid, p, canEdit: p.role !== 'view', isOwner: p.role === 'owner', el: app, reload: () => viewSettings(pid) };
  await Promise.allSettled([notifySettings(ctx, $('#notifybox', app)), quarantinePanel(ctx, $('#quarbox', app)), photoPanel($('#photobox', app), pid, p)]);
}

/* ---------------------------------------------------------------- Mein Konto */
/* Datenbank (Admin): Größe, größte Tabellen, Aufbewahrung, Platz freigeben */
async function dbPanel(el) {
  if (!el) return;
  let r; try { r = await api('GET', '/api/system/db'); } catch (e) { el.innerHTML = ''; return; }
  const total = r.files.db + r.files['-wal'], free = r.free_bytes;
  const max = Math.max(...r.tables.map(x => x.bytes), 1);
  el.innerHTML = `<div class="panel dbp"><h3>${t('Datenbank')}</h3>
    <div class="dbp-top"><div><b class="mono">${fmtBytes(total)}</b><span class="muted small">${t('belegt (SQLite-Datei inkl. Schreibprotokoll)')}</span></div>
      <div><b class="mono">${fmtBytes(free)}</b><span class="muted small">${t('frei in der Datei (wird wiederverwendet)')}</span></div>
      <span class="grow"></span>${free > 8 * 1048576 ? `<button type="button" class="sm" data-vacuum title="${h(t('Gibt den freien Platz ans Dateisystem zurück. Die Datenbank ist dafür einige Sekunden gesperrt.'))}">${t('Platz freigeben')}</button>` : ''}</div>
    <div class="dbp-cols"><div><h4>${t('Größte Tabellen')}</h4><table class="compact"><tbody>
      ${r.tables.map(x => `<tr><td>${h(x.label)}</td><td class="dbp-bar"><i style="width:${Math.max(2, Math.round(x.bytes / max * 100))}%"></i></td>
        <td class="mono num">${fmtBytes(x.bytes)}</td><td class="mono num muted">${x.rows == null ? '' : fmtInt(x.rows)}</td></tr>`).join('')}</tbody></table></div>
      <div><h4>${t('Aufbewahrung (räumt sich selbst auf)')}</h4><table class="compact"><tbody>
      ${r.retention.map(x => `<tr><td>${h(x.label)}</td><td class="mono num">${x.days === 365 ? t('1 Jahr') : x.days >= 365 ? t('{n} Jahre', { n: +(x.days / 365).toFixed(1) }) : t('{n} Tage', { n: x.days })}</td>
        <td class="muted small">${x.setting ? t('einstellbar unter Erkennung') : ''}</td></tr>`).join('')}</tbody></table>
      <p class="muted small">${t('SQLite reicht für ein Heim- oder Büronetz gut aus: Die Datenmenge wächst nicht endlos, weil alles mit Zeitreihen nach der Frist gelöscht wird. Gelöschter Platz bleibt in der Datei und wird wiederverwendet – „Platz freigeben“ verkleinert die Datei.')}</p></div></div></div>`;
  const vb = $('[data-vacuum]', el);
  if (vb) vb.onclick = async () => {
    if (!await confirmDlg(t('Platz freigeben'), t('Die Datenbank wird neu geschrieben und ist dafür einige Sekunden gesperrt. Fortfahren?'), t('Freigeben'))) return;
    vb.disabled = true;
    try { const x = await api('POST', '/api/system/db/vacuum'); toast(t('Datei: {a} → {b}', { a: fmtBytes(x.before), b: fmtBytes(x.after) })); } catch (e) { toast(e.message, true); }
    dbPanel(el);
  };
}

async function viewAccount(pidWant = 0) {
  crumbs([[t('Mein Konto')]]);
  const u = STATE.user;
  const profiles = (await api('GET', '/api/profiles')).profiles || [];
  const pid = profiles.some(p => p.id === pidWant) ? pidWant : 0;
  app.innerHTML = `<div class="page settings"><h1>${t('Mein Konto')}</h1><p class="sub">${h(u.email)}${u.is_admin ? ` · <span class="badge admin">${t('Administrator')}</span>` : ''}</p>
    <div class="panel" id="themes"><h3>${t('Darstellung')}</h3>
      <div class="theme-grid">${THEMES.map(th => `<button type="button" class="theme-card ${themeGet() === th.id ? 'on' : ''}" data-theme-id="${th.id}" aria-pressed="${themeGet() === th.id}">
        <span class="theme-prev" style="--p0:${th.sw[0]};--p1:${th.sw[1]};--p2:${th.sw[2]};--p3:${th.sw[3]};--p4:${th.sw[4]}"><i></i><i></i><i></i><b></b><b></b></span>
        <span class="theme-txt"><b>${h(th.name)}</b><small>${h(LANG === 'en' ? th.en : th.de)}</small></span></button>`).join('')}</div>
      <p class="muted small">${t('Gilt für dein Konto auf allen Geräten. PDF-Ausgaben bleiben hell.')}</p></div>
    <form class="panel" id="pw"><h3>${t('Passwort')}</h3><div class="grid2">
      <div><label>${t('Aktuelles Passwort')}</label><input name="current" type="password" autocomplete="current-password" required></div>
      <div><label>${t('Neues Passwort')}</label><input name="password" type="password" autocomplete="new-password" minlength="${STATE.min_pw}" required placeholder="${h(pwHint())}"></div>
      <div><label>${t('Passwort wiederholen')}</label><input name="password2" type="password" autocomplete="new-password" required></div>
    </div><div class="row" style="margin-top:14px"><button class="pri">${t('Passwort ändern')}</button><span class="muted">${t('Andere Sitzungen werden dabei abgemeldet.')}</span></div></form>
    <div id="acctsec" class="set-tile"></div>
    <div id="acctoidc"></div>
    <div id="accttok" class="set-tile" style="margin-top:14px"></div>
    <div class="panel set-tile" id="shares"><h3>${t('Profile und Freigaben')}</h3>
      ${profiles.length ? `<div class="table-wrap"><table class="compact"><thead><tr><th>${t('Profil')}</th><th>${t('Deine Rolle')}</th><th></th></tr></thead><tbody>
        ${profiles.map(p => `<tr class="${p.id === pid ? 'sel' : ''}"><td><a href="#/p/${p.id}">${h(p.name)}</a></td><td><span class="badge ${p.role}">${t(ROLE[p.role])}</span></td>
          <td class="act"><a class="btn sm" href="#/konto/${p.id}">${t(p.role === 'owner' ? 'Teilen' : 'Mitglieder')}</a></td></tr>`).join('')}</tbody></table></div>`
      : `<p class="muted">${t('Noch kein Profil.')}</p>`}
      <div id="sharebox"></div></div>
  </div>`;
  $$('[data-theme-id]', app).forEach(b => b.onclick = async () => {
    themeApply(b.dataset.themeId);
    $$('[data-theme-id]', app).forEach(x => { x.classList.toggle('on', x === b); x.setAttribute('aria-pressed', x === b); });
    try { const r = await api('PUT', '/api/auth/me', { theme: b.dataset.themeId }); STATE.user = r.user; toast(t('Darstellung gespeichert')); } catch (e) { toast(e.message, true); }
  });
  accountSecurity($('#acctsec', app));
  oidcAccount($('#acctoidc', app));
  apiTokens($('#accttok', app), profiles);
  $('#pw').onsubmit = async ev => {
    ev.preventDefault(); const v = fd(ev.target);
    if (v.password !== v.password2) return toast(t('Die Passwörter stimmen nicht überein'), true);
    try { await api('POST', '/api/auth/password', { current: v.current, password: v.password }); ev.target.reset(); toast(t('Passwort geändert')); } catch (e) { toast(e.message, true); }
  };
  if (pid) {
    const r = await api('GET', `/api/profiles/${pid}`);
    const box = $('#sharebox', app);
    box.innerHTML = `<h4 style="margin:18px 0 8px">${t('Mitglieder von „{n}“', { n: h(r.profile.name) })}</h4><div></div>`;
    renderSharing({ pid, p: r.profile, members: r.members, isOwner: r.profile.role === 'owner', el: box.lastElementChild, reload: () => viewAccount(pid) });
    $('#shares', app).scrollIntoView({ block: 'start' });
  }
}
