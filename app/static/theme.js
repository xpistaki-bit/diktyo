'use strict';
/* Darstellung (Theme): wird im <head> geladen, damit die Seite gleich in den richtigen Farben erscheint.
   Gespeichert lokal (sofort) und am Benutzerkonto (folgt auf andere Geräte). Farben: style.css, :root[data-theme=…]. */
const THEMES = [
  { id: 'noc', name: 'NOC', de: 'Ruhiger Leitstand: tiefes Schiefer statt Schwarz, Rot, Amber und Grün nur für Zustände, Datenreihen in Blau und Violett. Für den großen Monitor, den man den ganzen Tag überfliegt.',
    en: 'Calm operations centre: deep slate instead of black, red, amber and green only for states, data series in blue and violet. For the big screen you glance at all day.',
    sw: ['#0B0F17', '#121826', '#38BDF8', '#A78BFA', '#F59E0B'] },
  { id: 'hud', name: 'HUD', de: 'Das Original: Leuchtlinien, Raster, Eckwinkel – Kontrollraum-Optik.', en: 'The original: glowing lines, grid, corner brackets – control-room look.',
    sw: ['#050B1A', '#0A1A33', '#00E5FF', '#19F5C8', '#FFB020'] },
  { id: 'graphit', name: 'Graphit', de: 'Ruhig und gut lesbar: warmes Anthrazit, kein Leuchten, klare Flächen, Akzent in Iris-Blau. Für lange Abende im Netzwerkschrank.',
    en: 'Calm and readable: warm charcoal, no glow, clean surfaces, iris-blue accent. For long evenings at the network cabinet.',
    sw: ['#121316', '#1B1D22', '#8FA0FF', '#6ED3BE', '#E9B44C'] },
];
const THEME_DEFAULT = 'noc';  // Standard seit 0.72; HUD bleibt wählbar
function themeGet() { try { return localStorage.getItem('dk_theme') || THEME_DEFAULT; } catch { return THEME_DEFAULT; } }
function themeApply(id, store = true) {
  if (!THEMES.some(x => x.id === id)) id = THEME_DEFAULT;
  if (id === 'hud') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = id;
  if (store) try { localStorage.setItem('dk_theme', id); } catch { }
}
/* Farbe aus dem aktiven Theme (für SVG/Diagramme, die Farben als Attribut brauchen) */
function cssv(name, fallback = '') {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}
function chartColors() { return ['--c1', '--c2', '--c3', '--c4', '--c5', '--c6', '--c7', '--c8'].map(n => cssv(n)); }
themeApply(themeGet(), false);
