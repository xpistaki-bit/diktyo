# díktyo – Anleitung

díktyo dokumentiert dein Heimnetz: Geräte mit IP, MAC, Standort und Notizen, IP-Adressverwaltung mit Subnetzen und VLANs,
eine grafische Topologie, Netzscan mit Geräteerkennung, Online-Überwachung und Integrationen für FRITZ!Box, Switches
(SNMP, z. B. Zyxel und Netgear), devolo Powerline, ASUS-Router mit AiMesh, Telekom Speedport, Vodafone Station, TP-Link Deco/Archer, MikroTik, OpenWrt, TP-Link Omada, Ubiquiti UniFi, Proxmox VE und Home Assistant. Diese Anleitung führt durch Installation und Einrichtung.

> **Neu hier?** Die bebilderte Kurzfassung [Erste Schritte](ERSTE-SCHRITTE.de.md) zeigt in 15 Minuten, wo du klickst:
> installieren, scannen, Router verbinden, fertig.
>
> **Erst mal schauen?** Das [Intro-Video](media/diktyo-intro-de.mp4) (80 Sekunden) führt von der Anmeldung durch alle Reiter.

## 1. Installation

### Proxmox (empfohlen)

Auf dem Proxmox-Host als root:

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/xpistaki-bit/diktyo/main/install/install-proxmox.sh)"
```

Das Skript legt einen unprivilegierten Debian-Container an, installiert díktyo und zeigt am Ende die Adresse, z. B.
`http://192.168.50.223:8090`. Mit Variablen lässt sich alles anpassen, etwa feste IP und VLAN-Schnittstellen:

```bash
CTID=130 IP=192.168.50.30/24 GW=192.168.50.1 VLANS="10:192.168.10.5/24,20:dhcp" \
  bash -c "$(curl -fsSL https://raw.githubusercontent.com/xpistaki-bit/diktyo/main/install/install-proxmox.sh)"
```

**Aktualisieren** (Daten bleiben erhalten, die Zeitzone des Hosts wird übernommen):

```bash
CTID=130 bash -c "$(curl -fsSL https://raw.githubusercontent.com/xpistaki-bit/diktyo/main/install/update-proxmox.sh)"
```

Im Container laufen zwei Dienste: `diktyo` (Weboberfläche) und `diktyo-worker` (Hintergrunddienst für Scans,
Integrationen, Überwachung und Konfigurations-Backups). Prüfen mit `systemctl status diktyo diktyo-worker`.

### Docker

```bash
git clone https://github.com/xpistaki-bit/diktyo.git && cd diktyo && docker compose up -d --build
```

Der Container nutzt das Host-Netzwerk (für den Netzscan), Port und Zeitzone stehen in `docker-compose.yml`.

## 2. Erste Schritte

1. **Konto anlegen:** Das erste Konto wird Administrator. Weitere Konten legst du unter *Einstellungen → Konten* an.
2. **Profil anlegen:** Ein Profil ist ein Netz bzw. Standort (z. B. „Home“). Profile teilst du mit anderen Konten
   (Lesen, Bearbeiten, Besitzer) über *Teilen* oben im Profil oder unter *Mein Konto → Profile und Freigaben*.
3. **Netz scannen:** Reiter *Netzscan* → Netz auswählen → *Jetzt scannen*. Der volle Scan dauert für ein /24-Netz etwa
   1–2 Minuten. Nicht vorhandene Netze werden im IPAM angelegt.
4. **Posteingang:** Gefundene Geräte erscheinen mit einer Vermutung („Amazon Echo (Alexa) · 78 %“) und den Gründen.
   *Übernehmen*, vorher *Bearbeiten* oder *Ignorieren* – auch mehrere auf einmal.
5. **Integrationen** einrichten (Abschnitt 4) – sie liefern Geräte mit MAC-Adressen, Verbindungen und Status.
6. **Topologie** ansehen: Reiter *Topologie*.

**Gut zu wissen:** Ein Scan sieht MAC-Adressen, mDNS und UPnP nur im eigenen Netz. Läuft díktyo hinter einem Router
(z. B. ASUS im Router-Modus hinter der FRITZ!Box), sieht der Scan das FRITZ!Box-Netz nur per Ping/TCP. Die Namen fragt
díktyo dann beim DNS des Subnetzes ab (Gateway bzw. DNS-Angabe im IPAM), die MAC-Adressen liefert die FRITZ!Box-Integration.

### Mein Konto und Einstellungen

- **Mein Konto** öffnet ein Klick auf deine **E-Mail-Adresse** oben rechts (auf dem Handy das Personen-Symbol): Passwort,
  zweiter Faktor, angemeldete Sitzungen, Verknüpfung mit dem OIDC-Anbieter und **Profile und Freigaben** – je Profil
  deine Rolle und, als Besitzer, Mitglieder einladen, Rollen ändern, entfernen (früher Reiter *Freigabe*).
- **Einstellungen** gliedert sich in **Profil-Einstellungen** (oben das Profil wählen: *Benachrichtigungen* und
  *Quarantäne für neue Geräte*, früher im Reiter *Integrationen*) und **System** (nur Administratoren: Updates, Konten,
  E-Mail-Versand, OIDC, Erkennung, KI-Recherche, Sicherung). Jede Kachel hat oben einen Kopf mit ihrem Namen. Bei den
  Benachrichtigungen stehen die Ereignisse (*Melden bei*) rechts neben den Kanälen; unter *System* stehen *Erkennung* und
  *KI-Recherche* gleich groß nebeneinander, die *Sicherung* darunter neben der OIDC-Anmeldung.
- **Passwortmanager:** Felder für Zugangsdaten von Geräten und Diensten (SMTP, OIDC, Backup-Passphrase, API-Schlüssel,
  Integrationen) sind für Bitwarden, 1Password und LastPass als „nicht speichern“ markiert. Zusätzlich bleibt ein Feld mit
  **gespeichertem** Geheimnis leer und zeigt nur „gespeichert – leer lassen, um es zu behalten“ – Bitwarden sieht so kein
  ausgefülltes Passwortfeld mehr und fragt auch beim Update-Knopf nicht mehr nach. Leer lassen behält das Gespeicherte,
  etwas eintippen ersetzt es, **löschen** neben dem Feld entfernt es beim Speichern.
- **Datenbank** (*Einstellungen → System*, ganz unten): Größe der SQLite-Datei, die größten Tabellen mit Zeilenzahl und
  die Aufbewahrung je Datenart (Messwerte 2–14 Tage einstellbar, Online/Offline-Wechsel 90 Tage, Änderungsverlauf ein
  Jahr, Auffälligkeiten 30 Tage, Prüfungen und DHCP-Beobachtung 90 Tage, Speedtests zwei Jahre). Alles mit Zeitreihen
  räumt sich selbst auf, die Datei wächst also nicht endlos – für ein Heim- oder Büronetz reicht SQLite gut aus.
  Gelöschter Platz bleibt in der Datei und wird wiederverwendet; **Platz freigeben** (erscheint ab 8 MB freiem Platz)
  verkleinert die Datei, die Datenbank ist dafür einige Sekunden gesperrt.
- **Profil teilen, einstellen, umbenennen, löschen:** auf der Seite **Profile** hat jede Profilkarte die Knöpfe *Teilen*
  (bzw. *Mitglieder*), *Einstellungen*, *Bearbeiten* (Name, Beschreibung) und *Löschen* (nur Besitzer). Im geöffneten
  Profil beginnt die Seite direkt mit den Reitern; der Profilname steht oben in der Kopfzeile.
- **Profilbild:** *Einstellungen → Profil-Einstellungen → Profilbild → Foto wählen* (Bearbeiten-Recht). Ein Foto vom Haus
  oder ein Logo erscheint groß auf der Profilkarte (Seite *Profile*). díktyo schneidet es
  quadratisch zu (Mitte) und verkleinert es schon im Browser auf 384 × 384 Pixel; erlaubt sind JPEG, PNG und WebP bis
  600 KB. Ohne Foto zeigt die Karte die Anfangsbuchstaben in einer Farbe, die sich aus dem Namen ergibt. Das Bild liegt in
  der Datenbank und ist damit in jeder Sicherung enthalten.
- **Darstellung (Theme):** ganz oben unter *Mein Konto*. Standard ist **NOC** (siehe unten). **HUD** ist das Original (Leuchtlinien, Raster,
  Eckwinkel). **Graphit** ist ruhiger: warmes Anthrazit, kein Leuchten, größere Rundungen, Überschriften in normaler
  Schrift und ein Akzent in Iris-Blau; IP-Adressen, Ports und VLAN-Nummern bleiben in Monospace. **NOC** hat dieselbe
  ruhige Form, aber ein tiefes Schiefer statt Schwarz und eine **strikte Bedeutungs-Trennung**: Grün, Amber und Rot
  stehen nur für Zustände (online/gesund, Aktion nötig wie Updates und neue Geräte, Ausfall/Fehler), Datenreihen wie
  Download, Upload und Port-Traffic sind Himmelblau und Violett – so konkurriert ein Diagramm nie mit einer echten
  Warnung. Gedacht für den großen Monitor, den man über den Tag überfliegt. Die Wahl gilt sofort,
  wird am Konto gespeichert und folgt dir auf andere Geräte. Topologie-Linien und Diagramme übernehmen die Farben des
  Themes; PDF-Ausgaben bleiben hell.

### Konto absichern: zweiter Faktor, Passkeys und Sitzungen

díktyo speichert Zugangsdaten für Router, Switches und Server und kann Ports abschalten – deshalb lohnt sich der
**zweite Faktor**: *Mein Konto* (Klick auf die E-Mail-Adresse oben) *→ Zweiter Faktor → Einrichten*, Passwort eingeben, QR-Code mit einer
Authenticator-App scannen (Aegis, 2FAS, Google Authenticator, Bitwarden …) und den Code bestätigen. Danach zeigt díktyo
einmalig **10 Wiederherstellungscodes** – sicher aufbewahren, jeder ersetzt einmal den Code aus der App.

- Anmeldung: erst Passwort, dann der 6-stellige Code (oder ein Wiederherstellungscode). Jeder Code gilt nur einmal,
  nach 5 falschen Codes beginnt die Anmeldung von vorn.
- *Angemeldete Sitzungen* listet alle Browser mit Adresse und letzter Aktivität; einzelne oder alle anderen lassen sich
  abmelden. Ein neues Passwort meldet alle anderen Sitzungen ab.
- **Passkeys:** *Mein Konto → Passkeys → Passkey hinzufügen*, Passwort eingeben, Namen vergeben (z. B. „Laptop“) und
  im Browser mit Fingerabdruck, Gesicht oder Geräte-PIN bestätigen (Windows Hello, Touch ID, Android, iPhone, Bitwarden,
  1Password, YubiKey …). Danach meldet *Mit Passkey anmelden* auf der Anmeldeseite ohne Passwort und ohne Code aus der
  App an – das Gerät hat dich ja schon geprüft. Mehrere Passkeys je Konto sind möglich; die Liste zeigt, wann jeder
  zuletzt benutzt wurde. *Löschen* sperrt einen Passkey sofort (etwa bei verlorenem Handy). Das Passwort bleibt als
  Ersatz bestehen.
  **Voraussetzung:** Browser erlauben Passkeys nur über **HTTPS mit einem Namen** (z. B. hinter dem Reverse-Proxy
  `https://diktyo.example.org`) oder auf `localhost` – nicht über `http://` und eine IP-Adresse. Ein Passkey gilt nur
  für die Adresse, unter der er angelegt wurde; wer díktyo unter einer neuen Adresse aufruft, legt ihn dort neu an.
- **Handy verloren:** Ein Administrator setzt den zweiten Faktor in der Kontenliste zurück (*2FA zurücksetzen*), oder
  auf dem Server: `diktyo reset-2fa deine@adresse.de` (Docker: `docker compose exec diktyo python -m app.cli reset-2fa …`).

### REST-API und API-Tokens

Skripte und andere Programme (Home Assistant, n8n, Node-RED, eigene Auswertungen) greifen über die **REST-API** auf
díktyo zu – mit einem **API-Token** statt Benutzer und Passwort.

- **Anlegen:** *Mein Konto → API-Tokens → + Token*. Name, **Rechte** (*nur lesen* oder *lesen und ändern*), **Gültigkeit**
  (30 Tage, 90 Tage, 1 Jahr, unbegrenzt) und optional **ein Profil** wählen. Das Token (`dk_…`) erscheint **nur einmal** –
  sofort kopieren. díktyo speichert nur einen Hash davon.
- **Benutzen:** Header `Authorization: Bearer dk_…` mitschicken. Ein Token hat **höchstens die Rechte deines Kontos**
  (Rollen je Profil gelten weiter); *nur lesen* erlaubt nur `GET`.
- **Nur im Browser**, nicht mit einem Token: Konto, Passwort, zweiter Faktor, Sitzungen, Benutzer, Einstellungen, Sicherung
  und Wiederherstellung, Updates, weitere Tokens – und innerhalb eines Profils: Profil löschen, Mitglieder, Prometheus-Token,
  Router-Konfigurationen herunterladen.
- Die Liste zeigt je Token Rechte, Profil, Ablauf und **zuletzt benutzt** (mit Adresse). *Löschen* sperrt das Token sofort;
  wird das Konto gelöscht, gelten auch seine Tokens nicht mehr.
- **Alle Endpunkte:** Swagger-Oberfläche unter `/api/docs` (Token über *Authorize* eintragen; die Seite lädt die
  Swagger-Dateien von cdn.jsdelivr.net), Beschreibung als OpenAPI unter `/openapi.json`.

Beispiele (Adresse und Profilnummer anpassen; die Nummer steht in der Adresszeile, `#/p/1`):

```bash
TOKEN=dk_…
curl -H "Authorization: Bearer $TOKEN" http://diktyo.local:8000/api/profiles
curl -H "Authorization: Bearer $TOKEN" http://diktyo.local:8000/api/profiles/1/devices
curl -H "Authorization: Bearer $TOKEN" http://diktyo.local:8000/api/profiles/1/stats
# mit „lesen und ändern“: Gerät anlegen
curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -d '{"name": "Drucker", "type": "printer", "ips": [{"address": "192.168.1.40"}]}' \
     http://diktyo.local:8000/api/profiles/1/devices
```

`/stats` liefert flache Kennzahlen eines Profils (Geräte, online, offline, Posteingang, Firmware-Updates, neue
Portfreigaben, Integrationen mit Fehlern, Verfügbarkeit) – gedacht für Startseiten wie **gethomepage**:

```yaml
- díktyo:
    widget:
      type: customapi
      url: http://diktyo.local:8000/api/profiles/1/stats
      headers:
        Authorization: Bearer dk_…
      mappings:
        - field: online
          label: Online
        - field: offline
          label: Offline
        - field: inbox
          label: Posteingang
```

und für einen **REST-Sensor in Home Assistant**:

```yaml
rest:
  - resource: http://diktyo.local:8000/api/profiles/1/stats
    headers:
      Authorization: Bearer dk_…
    scan_interval: 300
    sensor:
      - name: díktyo Geräte offline
        value_template: "{{ value_json.offline }}"
      - name: díktyo Posteingang
        value_template: "{{ value_json.inbox }}"
```

### KI-Assistenten (MCP-Server)

díktyo bringt einen **MCP-Server** mit (Model Context Protocol). Damit kann ein KI-Assistent – Claude Code, Claude
Desktop, LM Studio und andere MCP-fähige Programme – Fragen zum Netz direkt aus díktyo beantworten: „Welche Geräte sind
gerade offline?“, „Wer hat 192.168.1.40?“, „Was hängt an Port 7 vom Switch im Keller?“, „Welche Portfreigaben sind
riskant?“, „Was hat sich diese Woche geändert?“.

- **Adresse:** `http://<díktyo>/mcp` (Streamable HTTP). Anmeldung mit einem **API-Token** (siehe oben); *nur lesen* genügt,
  am besten auf ein Profil beschränkt.
- **Nur lesend:** Der Assistent kann nichts ändern und nichts schalten. Er sieht nur, was das Konto des Tokens sehen darf.
- **Werkzeuge:** Profile, Netzstatus (offline, Fehler, Updates, Posteingang, Leitung), Geräte suchen, Gerätedetails
  (Ports mit Gerät dahinter, Verbindungen, Firmware, Portfreigaben), IP/MAC/Hostname nachschlagen (mit Subnetz und ob die
  IP frei ist), Subnetze/VLANs, Änderungsverlauf, Portfreigaben (riskante Dienste markiert), Sicherheits-Check,
  Verfügbarkeitsbericht eines Monats.
- Die Antworten der Werkzeuge gehen an den Anbieter des Sprachmodells (z. B. Anthropic) – mit einem lokalen Modell
  (LM Studio, Ollama) bleibt alles im Heimnetz.

**Claude Code:**

```bash
claude mcp add --transport http diktyo http://diktyo.local:8000/mcp --header "Authorization: Bearer dk_…"
```

**Claude Desktop** (über die Brücke `mcp-remote`, braucht Node.js) in `claude_desktop_config.json`:

```json
{ "mcpServers": { "diktyo": { "command": "npx",
    "args": ["mcp-remote", "http://diktyo.local:8000/mcp", "--allow-http", "--header", "Authorization: Bearer dk_…"] } } }
```

**LM Studio** und andere Programme mit `mcp.json`:

```json
{ "mcpServers": { "diktyo": { "url": "http://diktyo.local:8000/mcp", "headers": { "Authorization": "Bearer dk_…" } } } }
```

Über HTTPS (Reverse-Proxy) entfällt `--allow-http`. Das Token liegt in diesen Dateien im Klartext – nur ein Token
*nur lesen* verwenden und es bei Bedarf unter *Mein Konto → API-Tokens* löschen.

**Reiterleiste:** Die Reiter eines Profils stehen in einer Zeile; ganz rechts stehen *Ausgabe* (dezent) und
**Integrationen** (hervorgehoben, mit Zahnrad) – dort richtest du die Datenquellen ein. *Topologie* fasst die
Ansichten A (Baum) und B (Hybrid) in einem Reiter zusammen.

**Hilfe und Suche:** Die **Lupe** oben rechts (oder die Taste `/` bzw. Strg+K) öffnet die Suche. Sie findet Reiter,
Seiten, Integrationen und Abschnitte dieser Anleitung und zeigt jeweils den **Weg in díktyo** (z. B. *Profil ›
Integrationen › + ntopng*). Ein Klick bzw. Enter führt direkt hin – bei einer Integration öffnet sich gleich ihr Dialog –,
*Anleitung ↗* öffnet den passenden Abschnitt auf GitHub. Pfeiltasten wählen, Esc schließt. Die Suche läuft im Browser
und fragt keinen Online-Dienst; auf Englisch durchsucht sie die README.

### Übersicht

Beim Öffnen eines Profils erscheint die **Übersicht** im HUD-Stil über die ganze Bildschirmbreite:

- **Kennzahlen oben:** Geräte online als **Statusleiste** (grün online, rot offline, grau ohne Status), Internet mit
  Download/Upload im Verhältnis zur Leitung, Verfügbarkeit der Infrastruktur (Ring), Firmware-Updates, Posteingang,
  Änderungen seit gestern. Ein Klick auf die Statusleiste oder „offline“ zeigt die **Offline-Geräte mit IP-Adresse und
  „zuletzt gesehen“**. Kacheln, die etwas zu tun bedeuten, sind farbig hinterlegt.
- **Einheiten:** Jedes Feld nutzt **eine Einheit** für alle seine Werte (z. B. alles in Mbit/s – auch die Leitung als
  „1.000 / 50 Mbit/s“, auch kleine Werte als „0,4 Mbit/s“). Gbit/s erst ab 10 Gbit/s.
- **WAN-Traffic** als Flächendiagramm mit **einer linearen Achse** (0, 25, 50, 75, 100 Mbit/s – passend zur Spitze im
  Zeitraum). Links je Richtung der **aktuelle Wert**, darunter **Ø** und **Spitze** im gewählten Zeitraum, dazu die
  Leitung. Fährt man über das Diagramm, stehen Download und Upload zu diesem Zeitpunkt da. Zeitraum 2 h bis 7 Tage.
- **Internet-Geschwindigkeit:** Download und Upload der letzten Messung als **Auslastungsbalken** im Verhältnis zur
  Leitung (z. B. „825 / 1.000 Mbit/s · 83 %“, gelb/rot, wenn deutlich darunter), darunter der Download der letzten
  Messungen als Verlaufslinie, Ping und Jitter mit Verlaufslinie und Bufferbloat als Note (A–F) mit Zuschlag in ms.
- **Braucht Aufmerksamkeit:** oben **Chips mit Zählern** (offline, neue Geräte, Firmware, Auffälligkeiten,
  Sicherheit, Fehler, Portfreigaben – ein Klick führt hin), darunter die ersten sechs Punkte, der Rest unter
  „weitere anzeigen“.
- **Aktivste Ports:** Switch einmal oben genannt, je Port das **Gerät dahinter** (aus den Verbindungen der Topologie)
  mit Balken und Werten ↓ zum Gerät / ↑ vom Gerät – alle Ports in derselben Einheit und auf derselben Skala.
- **Gerade aktiv:** Geräte mit Live-Raten aus den Integrationen als **Raster mit zwei Spalten** und Statuspunkt; die
  Quelle steht einmal im Titel, die Einheit rechts oben.
- **Antwortzeiten Infrastruktur:** je Gerät Mittelwert und Höchstwert der letzten 24 Stunden mit Verlaufslinie
  (gelb ab 15 ms, rot ab 50 ms oder offline).
- **Infrastruktur:** Karten mit Typ, Name, Verfügbarkeit (Ring, 24 h), 7-Tage-Wert und Antwortzeit; ein Klick öffnet
  das Gerät.
- Dazu DNS-Filter (Pi-hole/AdGuard), Top-Verbraucher (ASUS) und die letzten Änderungen.

**Übersicht anpassen** (Rolle *Bearbeiten* oder *Besitzer*): Mit *Anpassen* lassen sich die Felder ziehen oder mit
◀ ▶ verschieben, ihre Breite wählen (S, M, L, XL oder ganze Breite) und Felder aus- und wieder einblenden; *Fertig*
speichert, *Zurücksetzen* stellt den Standard wieder her. Mit **Diagramm anheften** (Stecknadel-Symbol) kommen eigene Diagramme dazu:
WAN einer Integration, ein bestimmter Switch-Port (mit dem Gerät dahinter), ASUS-Schnittstellen (LAN, WLAN-Bänder),
DNS-Anfragen, die Antwortzeit oder Leistung eines bestimmten Geräts – als Balken oder Linie, mit eigenem Titel. Den
Stecknadel-Knopf gibt es auch direkt an den Diagrammen der Integrationskarten (WAN, gewählter Port, DNS) und im Gerätedialog
(Antwortzeit, Leistung). Angeheftete Diagramme zeigen oben rechts den aktuellen Wert und folgen dem Zeitraum des
WAN-Diagramms. Das Layout gilt für das ganze Profil, also für alle, mit denen es geteilt ist.

**Wachliste:** Wichtige Systeme – etwa einen Proxmox-Quorum-Knoten – im Gerätedialog mit **👁 Beobachten** auf die
Wachliste setzen (optional mit Notiz, z. B. „Quorum-Knoten“). Das Feld *Wachliste* in der Übersicht zeigt dann je
System den Zustand: **rot** (pulsierend), solange es offline ist; **gelb**, wenn es seit dem letzten Quittieren
ausgefallen war oder seine IP-Adresse, MAC, seinen Namen oder Anschluss gewechselt hat – mit alt → neu und Zeitpunkt;
**grün**, wenn alles ruhig ist. Der Alarm bleibt stehen, bis jemand *Quittieren* (je System) oder *Alle quittieren*
drückt; ein System, das gerade offline ist, bleibt rot, bis es zurück ist. Eigene Änderungen in díktyo lösen keinen
Alarm aus, nur was Scan, Integrationen und Online-Überwachung feststellen. Mit dem Ereignis *Wachliste* unter
*Benachrichtigungen* kommt jeder Alarm zusätzlich per E-Mail/ntfy (Ausfälle beobachteter Systeme auch dann, wenn
„Gerät offline“ nicht gewählt oder auf Infrastruktur beschränkt ist).

Alle Beschriftungen der Diagramme bleiben unabhängig von der Breite lesbar. Die Seite aktualisiert sich alle 30
Sekunden. Auf *Integrationen* stehen die Karten nebeneinander: Integrationen mit Diagrammen oder Portlisten nehmen zwei
Spalten ein, einfache eine.

## 3. Geräte, IPAM, Standorte

- **Geräte:** Im Gerätedialog Katalogmodell wählen – damit entstehen die Ports (z. B. 24 × RJ45 + 4 × SFP+). Unter
  *Anschluss* legst du fest, woran das Gerät hängt: LAN an einen Port, WLAN bzw. Mesh an einen Access Point, virtuell
  an einen Host. Von Hand gesetzte Verbindungen überschreibt keine Integration.
- **Link Aggregation (LACP):** Hängt ein Gerät mit mehreren Kabeln am selben Switch oder Router (z. B. der
  Haupt-ASUS mit zwei Leitungen am Switch), unter *Anschluss* zuerst Leitung 1 wie gewohnt eintragen (Port an der
  Gegenstelle und eigener Port), dann **Link Aggregation** ankreuzen, das Verfahren wählen (*LACP* = 802.3ad,
  dynamisch, oder *statisch*) und mit **+ Leitung** jede weitere Leitung mit ihren beiden Ports ergänzen (bis zu acht
  Leitungen, nur bei LAN). Alle Ports des Bündels gelten als belegt und tragen in der Portbelegung das Kennzeichen
  **LAG**; die Geräteliste zeigt z. B. „Port 1+2 · LAG 2×“. In der Topologie ist die Verbindung eine breite
  Doppellinie mit „LAG 2×1G“, „Durchsatz“ zählt alle Leitungen zusammen. Die Abschaltsperre unter *Aktionen* schützt
  jede Leitung des Bündels. Häkchen entfernen löst das Bündel auf.
  **Wichtig:** díktyo dokumentiert das Bündel nur, es stellt an den Geräten nichts um. Das Bündel erst an **beiden**
  Enden einrichten (beim ASUS unter *LAN → Switch Control → Bonding/Link aggregation*, am Switch eine LACP-Gruppe auf
  denselben Ports), dann die zweite Leitung stecken – zwei Kabel ohne Bündel bilden eine Schleife, die das Netz
  lahmlegen kann.
- **Nur Netzwerkanschlüsse am Gerät:** Der Katalog darf alle Anschlüsse eines Modells enthalten (USB, HDMI,
  Thunderbolt, MagSafe, Kartenleser, Audio …). Am Gerät – und damit im Gerätedialog, in der Topologie, im VLAN-Plan,
  bei der Verkabelung und im PDF – erscheinen nur Netzwerkanschlüsse (RJ45, SFP, Glasfaser, DSL, Koax), fortlaufend
  nummeriert. Bestehende Geräte wurden mit 0.30.1 einmalig umgestellt; Verbindungen und Kabelwege bleiben am
  richtigen Port.
- **Hersteller, Modell, Software:** Hersteller und Modell meinen die **Hardware** (z. B. HP · EliteDesk 800 G4), das Feld
  *Software / Betriebssystem* das, was darauf läuft (z. B. Proxmox VE 9.2). Proxmox füllt es selbst: der Host bekommt
  „Proxmox VE …“, VMs und Container ihr Gast-Betriebssystem (über den Gast-Agent bzw. die Konfiguration), als
  „Hardware“ Proxmox · QEMU-VM bzw. LXC-Container und – wenn leer – den Standort des Hosts. Ihre Verbindung ist
  „virtuell“ zum Host; den physischen Weg (Switch-Port usw.) hat der Host. Eigene Einträge überschreibt díktyo nicht.
- **Typ:** alphabetisch, u. a. Saugroboter, 3D-Drucker, Türklingel, Smart-Home-Hub (Zigbee, Matter, Thread),
  ESP-Gerät, Steckdose/Schalter, Licht, Thermostat, Energie, Wallbox, Haushaltsgerät, Sensor, Telefon/VoIP.
- **Erkannt als …** lässt sich mit *Vermutung verwerfen* ausblenden (z. B. HP-Rechner, der wegen der MAC als Drucker
  vermutet wird). Sie erscheint erst wieder, wenn der Scan etwas anderes erkennt.
- **Nur WLAN:** Hat das Katalogmodell keine Netzwerkbuchse, aber WLAN, steht die Verbindung auf WLAN – auch wenn ein
  Router das Gerät als „kabelgebunden“ meldet.
- **Woher die Namen kommen:** Beim ersten Fund vergibt díktyo einen Namen aus Hostname, mDNS oder Erkennung
  („Espressif .45“). Integrationen können ihn ersetzen: Home Assistant (Einstellung *Namen aus HA übernehmen*), Pi-hole/
  AdGuard (nur Platzhalternamen im Posteingang), neue Geräte aus FRITZ!Box, ASUS, Shelly usw. bekommen den Namen dort.
  **Ein Name, den du selbst änderst, ist geschützt** – keine Integration überschreibt ihn mehr. Die Shelly-Karte zeigt
  zusätzlich den Namen, der im Shelly selbst eingetragen ist („im Gerät: …“), falls er abweicht.
- **Regeln für neue Geräte** (Reiter *Posteingang*, unten): ordnen ein Gerät ein, sobald es zum ersten Mal auftaucht –
  beim Netzscan, über eine Router-Integration, die DHCP-Erkennung oder DHCP-Leases – und noch bevor die Quarantäne greift.
  *Regel anlegen …* oder schneller **„Regel daraus …“** an einem Gerät im Posteingang (übernimmt Hersteller und Art).
  - **Wenn** (alle gesetzten Felder müssen passen, „|“ bzw. Komma trennt Alternativen): Hersteller (aus der MAC) enthält,
    Name/Hostname enthält, MAC beginnt mit (z. B. `24:0A:C4`), IP im Netz (z. B. `192.168.20.0/24`), erkannt als
    (Geräteart), Betriebssystem aus der DHCP-Erkennung, zufällige oder feste MAC. Der Dialog zeigt sofort, welche Geräte im
    Posteingang die Bedingung treffen würden.
  - **Ignorierte Geräte** stehen im Posteingang in einer eigenen, zuklappbaren Kachel: *Zurück in den Posteingang* oder
    *Löschen*. Sie bleibt offen, solange du im Posteingang arbeitest, und ist beim nächsten Öffnen des Tabs wieder zu.
  - **Dann:** Art setzen, Standort, Tags ergänzen, Topologie-Gruppe, *gleich übernehmen* oder *ignorieren (ohne
    Meldung)*, Quarantäne *nie* (z. B. für Smart-Home-Geräte, die sofort ins Internet müssen) oder *immer* (auch bei
    zufälliger MAC, wenn diese sonst ausgenommen ist), auf die Wachliste setzen.
  - Die Regeln laufen von oben nach unten; die **erste passende gilt** (Reihenfolge mit ↑/↓). Übernommene Geräte kommen
    nicht in Quarantäne. *Auf Posteingang anwenden* ordnet Geräte ein, die schon vor der Regel im Posteingang standen.
  - Beispiel: Hersteller `Espressif|Shelly|Tuya` → Art IoT, Standort Keller, Gruppe IoT, Quarantäne nie;
    IP im Netz `192.168.179.0/24` (Gastnetz der FRITZ!Box) → ignorieren.
- **Passive DHCP-Erkennung** (Reiter *Netzscan*, unten): Der Hintergrunddienst liest DHCP-Anfragen im eigenen
  Netzsegment mit – nur lesend, es wird nichts gesendet und kein Port belegt (ein DHCP-Server auf demselben Rechner,
  z. B. Pi-hole, wird nicht gestört). Verbindet sich ein neues Gerät, steht es **sofort im Posteingang**, ohne Scan –
  zusammen mit der Quarantäne bekommt es so gleich keinen Internetzugang. Bei bekannten Geräten aktualisiert díktyo
  Hostname und „online“. Aus der Liste der erfragten DHCP-Optionen (Option 55) und der Herstellerkennung (Option 60)
  schätzt díktyo das **Betriebssystem** (Windows, macOS, iOS/iPadOS, Android, Linux, eingebettete Geräte wie ESP32);
  unbekannte Muster bleiben „unbekannt“, die Rohwerte stehen im Gerätedialog unter *DHCP-Anfrage*. Eigene
  Erkennungsregeln können das Feld *DHCP* nutzen (z. B. `prl=1,3,28,6`); ist Fingerbank eingeschaltet, schickt díktyo
  die DHCP-Werte für neue Geräte mit. Grenzen: Gesehen werden nur Rundsendungen im Segment von díktyo (Geräte in anderen
  VLANs nur, wenn díktyo dort eine Schnittstelle hat), Neuanmeldungen und Verlängerungen kommen je nach Router alle paar
  Stunden. Braucht das Recht `CAP_NET_RAW` für den Hintergrunddienst (richtet der Installer ein; fehlt es, steht das in
  der Tafel). Ausschalten: Häkchen *eingeschaltet* in der Tafel (Administratoren, gilt für alle Profile).
- **IPAM:** Subnetze mit Gateway, DHCP-Bereich und VLAN, Belegung und freie Adressen. Hinweise (z. B. doppelte IP,
  statische IP im DHCP-Bereich) lassen sich als gelesen markieren. IPAM zeigt den **produktiven Stand**: VLANs, die es
  nur im VLAN-Plan gibt, und ihre noch leeren Subnetze erscheinen erst, wenn der Plan abgeschlossen ist (ein Hinweis
  über der Tabelle nennt ihre Zahl). Ein Subnetz, in dem schon Geräte liegen, bleibt sichtbar – nur ohne das geplante VLAN.
- **Standorte:** Baum aus Haus › Etage › Raum. Home Assistant kann seine Bereiche als Standorte liefern. Ein Klick auf
  einen Standort öffnet seinen **Grundriss** bzw. – bei der Art *Rack* – die **Rack-Ansicht** (siehe unten).
- **Katalog:** ca. 80 gängige Geräte, eigene Einträge und CSV-Import; dort auch die *Erkennungsregeln* des Netzscans.
  **Aus Systeminfo:** Ausgabe von `dmidecode -t system` (gern zusammen mit `lspci` für die Netzwerkkarten), `hostnamectl`
  oder Windows `Get-CimInstance Win32_ComputerSystem | fl` einfügen – díktyo erkennt Hersteller, Modell, Typ und Ports,
  schlägt auf Wunsch eine Beschreibung bei Wikipedia nach (nur Hersteller und Modell werden gesendet) und öffnet den
  vorausgefüllten Eintrag zum Prüfen. Seriennummer und UUID werden nicht übernommen.
- **KI-Recherche (optional):** Mit einem Claude-API-Schlüssel (*Einstellungen → KI-Recherche*, Schlüssel aus
  platform.claude.com) recherchiert díktyo per Websuche Datenblätter und füllt Typ, Ports, WLAN und Eckdaten aus –
  im Katalogdialog über *Mit KI ergänzen* oder direkt bei *Aus Systeminfo*. Angezeigt werden Quellen, eine Einschätzung
  der Sicherheit und die ungefähren Kosten (meist 5–20 Cent mit Claude Opus 5.5; günstigere Modelle wählbar).
  Gesendet werden nur Hersteller, Modell und erkannte Eckdaten. Vor dem Speichern immer prüfen.

### Dienste prüfen (nmap)

Im Gerätedialog unter *Dienste (nmap)*: Tiefe wählen (Schnell 100 Ports, Standard 1000 Ports, alle 65535 Ports) und
*Dienste prüfen*. Der Hintergrunddienst zeigt den Fortschritt und listet danach offene Ports mit Dienst, Produkt und
Version, Titel von Webseiten (mit Link) und TLS-Zertifikate mit Ablaufdatum.

### Grundriss und Rack-Ansicht

**Grundriss:** Unter *Standorte* auf einen Standort (z. B. „Erdgeschoss“) klicken, dann *Bearbeiten*.
- *Grundriss-Bild hochladen*: ein Foto, Scan oder Export des Grundrisses als PNG, JPEG, WebP oder GIF (höchstens
  8 MB). Ohne Bild gibt es ein Raster mit wählbarem Seitenverhältnis.
- Rechts stehen Unterstandorte, Geräte und Patchfelder/Dosen, die noch nicht eingezeichnet sind – zuerst die dieses
  Standorts, darunter *Weitere Geräte*. Auf den Plan ziehen oder antippen und dann auf die Stelle tippen (geht auch
  am Handy). Unterstandorte werden als Rechteck eingezeichnet; die Größe ändert der Griff unten rechts. Geräte
  ohne Standort bekommen beim Platzieren diesen Standort.
- Verschieben durch Ziehen, entfernen mit dem roten ×. *Fertig* beendet das Bearbeiten.
- In der Ansicht zeigen die Punkte den Status (grün online, rot offline, grau nicht geprüft); ein Klick öffnet das
  Gerät, ein Rechteck den Unterstandort mit seinem eigenen Grundriss.

**Rack-Ansicht:** Einen Standort mit der Art *Rack / Netzwerkschrank* und der Zahl der Höheneinheiten (HE) anlegen,
z. B. „Rack 1“ unter „Technik“. Gezählt wird wie am Rack von unten (HE 1).
- *Bearbeiten*, dann Geräte oder Patchfelder aus der Liste ins Rack ziehen bzw. antippen und auf eine freie HE
  tippen. Die Höhe kommt aus dem Gerätetyp (Server, NAS, Hypervisor 2 HE, sonst 1 HE; Patchfelder über 24 Ports 2 HE).
- *+ Sonstiges* für USV, Blende, Kabelführung oder Ablage mit Bezeichnung und Höhe.
- **Halbe Breite** (z. B. Mini-PCs als Proxmox-Server, kleine Switches, Netzteile auf einer Ablage): im Dialog des
  Einbaus unter *Breite* „halbe Breite links“ oder „rechts“ wählen. Zwei halbe Einbauten passen nebeneinander in
  dieselbe HE; ist eine Hälfte frei, lässt sie sich direkt antippen bzw. ein Gerät darauf ziehen.
- Blöcke nach oben oder unten ziehen; ein Klick öffnet Höhe, Position und *Ausbauen*. Belegte HE werden abgelehnt.
- Ein eingebautes Gerät oder Patchfeld bekommt das Rack als Standort und steckt immer nur in einem Rack.
- Die kleinen Kästchen zeigen die Ports: grün verbunden (Geräte), orange belegt (Patchfelder, aus den Kabelwegen).

Im PDF (*Ausgabe*) gibt es dafür den Abschnitt *Grundrisse und Racks*; die Sicherung enthält Bilder, Platzierungen
und Rack-Belegung.

## 4. Integrationen

Reiter *Integrationen* → passenden Knopf wählen. Jeder Dialog zeigt oben die Schritte; *Verbindung testen* prüft die
Angaben, bevor gespeichert wird.

**Abfragen laufen parallel:** Der Hintergrunddienst fragt bis zu sechs Integrationen gleichzeitig ab. Eine langsame oder
nicht erreichbare Integration hält die anderen, die Online-Überwachung, Regeln und Quarantäne nicht mehr auf. Dieselbe
Integration wird nie zweimal gleichzeitig abgefragt – drückst du *Jetzt abfragen*, während der Hintergrunddienst sie
gerade abfragt, sagt díktyo das. Jede Karte zeigt, wie lange die letzte Abfrage **dauerte** (gelb ab 30 s), ob gerade
eine **läuft** (gelb ab der halben Grenze) und ob sie **hängt**: Läuft eine Abfrage länger als 3 Minuten (Zigbee2MQTT mit
Netzkarte 5 Minuten, bei längerem Intervall das Intervall), steht das als Störung an der Integration und in der Übersicht;
nach 15 Minuten kommt die Benachrichtigung *Integration gestört*. Endet die Abfrage doch noch, verschwindet der Hinweis.

### FRITZ!Box

- In der FRITZ!Box: *Heimnetz → Netzwerk → Netzwerkeinstellungen* → „Zugriff für Anwendungen zulassen“.
- Ohne Benutzer: Geräteliste mit MAC-Adressen und WAN-Traffic.
- Mit Benutzer (*System → FRITZ!Box-Benutzer*, Recht „FRITZ!Box Einstellungen“): zusätzlich Mesh-Topologie (welches
  Gerät an welchem LAN-Port bzw. WLAN hängt), WLAN-Daten und das Konfigurations-Backup.
- **Port-Belegung bleibt aktuell:** Hängt die FRITZ!Box selbst an einem Switch (z. B. an Port 21, erkannt per SNMP oder
  von Hand eingetragen), trägt díktyo ihren eigenen LAN-Port dazu ein – nur wenn das Feld noch leer ist. Die FRITZ!Box
  nennt den Switch selbst oft nicht, sondern meldet alle Geräte dahinter an demselben LAN-Port; daran erkennt díktyo den
  Port (die Geräte bleiben dabei am Switch). Das passiert bei der nächsten Abfrage der FRITZ!Box. Ein Gerät, das nur kurz an einem Port hing, belegt ihn nicht mehr dauerhaft:
  Meldet die FRITZ!Box dort ein anderes Gerät, übernimmt es den Port; meldet sieben Tage lang keine Quelle die
  Verbindung, wird der Port frei (das Gerät bleibt unter der FRITZ!Box, nur ohne Port). **Ignorierte** Geräte verlieren
  ihre automatisch erkannten Verbindungen. Von Hand gesetzte Verbindungen bleiben immer, wie sie sind. Das gilt genauso
  für Switches (SNMP), ASUS, UniFi, Omada & Co.
- **Leitungswerte:** Bei **DSL** liest díktyo über TR-064 Sync-Rate (aktuell und möglich), Störabstand, Dämpfung,
  CRC-/FEC-Fehler und Neusynchronisierungen – bei jeder Abfrage. Bei **Kabel** (DOCSIS) kennt TR-064 die Werte nicht;
  díktyo meldet sich dafür alle **15 Minuten** an der Weboberfläche an (Seite *Kabel-Informationen*), liest alle
  Kanäle (Pegel, MSE/MER, korrigierbare und nicht korrigierbare Fehler) und meldet sich wieder ab. Jede Anmeldung
  steht in der Ereignisliste der FRITZ!Box; wer das nicht möchte, stellt in der Integration „Leitungswerte bei Kabel“
  auf *nein*. Dieselbe Anmeldung liest auch die Portfreigaben (siehe *Portfreigaben und UPnP*). Nach einer abgelehnten Anmeldung wartet díktyo eine Stunde, damit die FRITZ!Box nicht sperrt.
  Die Karte zeigt die Werte, auf Wunsch alle Kanäle, den Störabstand der letzten 24 Stunden (anheftbar) und
  **Hinweise nach Richtwerten**: DSL-Störabstand unter 6 dB, viele neue CRC-Fehler, Neusynchronisierung; bei Kabel
  Downstream-Pegel außerhalb von −8 bis 15 dBmV, Upstream außerhalb von 35 bis 51 dBmV, MSE unter 32 dB (256QAM)
  bzw. MER unter 35 dB (DOCSIS 3.1), viele neue nicht korrigierbare Fehler. Die Hinweise stehen auch in der
  Übersicht unter *Braucht Aufmerksamkeit*, und es gibt die Benachrichtigung *Leitung verschlechtert*. Die Grenzen
  deines Netzbetreibers können abweichen – die Richtwerte sind ein Anhaltspunkt, keine Diagnose. Glasfaser-Boxen
  liefern über diese Wege keine Werte.

### Switch (SNMP), z. B. Zyxel XGS1935, Cisco, namenlose Switches

Unter *Integrationen* gibt es drei Einstiege, alle mit demselben SNMP-Treiber: **+ Switch (SNMP)** (Hersteller
automatisch), **+ Cisco Switch** (Profil Cisco, Anleitung für IOS und Cisco Business) und **+ Generischer Switch**
(nur Standard-MIBs, für Web-Smart- und Billig-Switches mit SNMP).

- Am Switch: *Management → Access Control → SNMP*. Empfohlen **v3** mit Benutzer, Sicherheitsstufe „priv“, SHA/AES,
  Gruppe „read-only“; alternativ v2c mit eigener Community.
- Unter *Service Access* SNMP erlauben; sind *Trusted Hosts* gesetzt, die Absenderadresse von díktyo eintragen. Steht
  díktyo hinter einem Router, ist das dessen WAN-Adresse.
- Mit *Save* dauerhaft speichern.
- **Konfigurations-Backup per SSH:** unter *SSH-Anmeldung* wählen:

  | Anmeldung | So geht's |
  |---|---|
  | Benutzer und Passwort | SSH-Benutzer und -Passwort des Switches eintragen |
  | Schlüssel von díktyo | díktyo zeigt seinen öffentlichen Schlüssel (RSA 4096) mit *Kopieren* bzw. *Als Datei*. Am Zyxel unter *Maintenance → SSH Authorized Keys* importieren (Firmware ab 4.90), danach *Save*. Benutzer meist `admin`. Der private Schlüssel bleibt verschlüsselt in díktyo. |
  | eigener privater Schlüssel | Inhalt der privaten Schlüsseldatei einfügen (RSA, ECDSA oder Ed25519; Zyxel kann kein Ed25519), ggf. Passphrase |

  *Abruf* „automatisch“ versucht zuerst den Einzelbefehl und wechselt sonst in eine interaktive Sitzung, die bei
  „-- More --“ weiterblättert. Ältere Switches, die RSA-Schlüssel nur mit `ssh-rsa` annehmen, bedient díktyo mit
  einem zweiten Versuch.
  Den Host-Schlüssel des Switches merkt sich díktyo bei der ersten Verbindung. Ändert er sich später, bricht díktyo
  **vor** der Anmeldung ab – Passwort oder Schlüssel werden dann nicht gesendet. Nach einem gewollten Wechsel
  (neue Firmware, Gerätetausch) die Integration einmal *Speichern* – dann lernt díktyo den Schlüssel neu.
- **Ports:** Manche Switches melden neben den Frontports logische Schnittstellen (Trunk, VLAN, CPU). díktyo
  übernimmt nur echte Ports und höchstens so viele, wie das Katalogmodell hat; die *Diagnose* nennt die
  ausgelassenen. Ports mit Link unter 1 Gbit/s sind **orange**, ab 2,5 Gbit/s **blau**.
- Antwortet der Switch gar nicht („Keine Antwort“), blockiert er die Anfragen – meist fehlt die Freigabe unter Service
  Access oder Trusted Hosts.
- **Cisco:** Catalyst (IOS/IOS-XE) im Konfigurationsmodus `snmp-server community diktyo RO` (v2c) bzw. eine
  SNMPv3-Gruppe mit Benutzer, dann `write memory`; Cisco Business/Small Business (CBS, SG) im Web-Menü unter *SNMP*.
  Weil Catalyst die MAC-Tabelle nur je VLAN liefert, fragt díktyo sie VLAN für VLAN ab (v2c „Community@VLAN“, v3
  Kontext „vlan-ID“ – dafür in der Gruppe zusätzlich
  `snmp-server group DIKTYO v3 priv context vlan- match prefix`). VLANs und Trunks kommen aus der Cisco-VTP-MIB (Zugangs-VLAN, native und erlaubte VLANs),
  Nachbarn auch per **CDP**, dazu Temperatur und CPU-Last. Backup per SSH mit `show running-config`.
- **Generischer Switch:** für managed Switches ohne eigenes Profil – Ports, Traffic, MAC-Tabelle, VLANs (Q-BRIDGE)
  und LLDP. Zählt díktyo zu viele Ports, am Gerät das passende Katalogmodell wählen. **Unmanaged Switches** haben
  keine Schnittstelle: als Gerät vom Typ Switch anlegen und von Hand verkabeln.
- **Hersteller-Profil:** „automatisch“ erkennt Netgear, Zyxel, TP-Link, Cisco, **HPE Aruba** (ProCurve/AOS-S, AOS-CX,
  Instant On), **D-Link** (DGS/DES) und **Ubiquiti EdgeSwitch** an der Kennung des Geräts (notfalls an der
  Systembeschreibung). Für alle liest díktyo zusätzlich Modell, Seriennummer, Firmware und Hardware-Revision (ENTITY-MIB)
  und, wo vorhanden, die CPU-Last; bei Netgear und EdgeSwitch außerdem Inventar und Temperatur, bei Cisco, Aruba AOS-CX
  und D-Link die Temperatur. Wo SNMP am jeweiligen Gerät eingeschaltet wird, zeigt die *Diagnose* als Hinweis. Die Firmware erscheint unter *Erreichbarkeit und Firmware*, Hersteller
  und Modell am Gerät (nur wenn dort noch leer).
- **Netgear:** SNMP im Web-Menü unter *System → SNMP* (M-Serie: *System → Management → SNMP*) einschalten, Community
  bzw. SNMPv3-Benutzer anlegen und díktyo als erlaubten Client eintragen. Für Aktionen (Port ab-/einschalten, PoE neu
  starten) braucht die Community Zugriff „Read-Write“. Die **Plus-Switches** (GS105E, GS108E, GS305E, GS308E …) haben
  kein SNMP – sie lassen sich nur von Hand dokumentieren.
- **Diagnose** im Dialog prüft Schritt für Schritt: Netzweg, Erreichbarkeit, ob der SNMP-Dienst überhaupt antwortet
  (ohne Zugangsdaten) und dann die Anmeldung. So ist klar, ob der Switch díktyo blockiert oder Benutzer/Passwort falsch sind.
- **díktyo in einem anderen Netz als der Switch** (z. B. díktyo hinter dem ASUS-Router, Switch im FRITZ!Box-Netz): Der
  Router dazwischen macht NAT, der Switch sieht als Absender also die **WAN-Adresse dieses Routers**, nicht díktyo. Genau
  diese Adresse muss am Switch als Trusted Host erlaubt sein. Die Diagnose nennt sie, wenn der Router in díktyo bekannt
  ist. Alternative: dem díktyo-Container eine zweite Netzwerkkarte im Netz des Switches geben (Proxmox: Netzwerkgerät
  an der Bridge dieses Netzes hinzufügen) – dann ist der Weg direkt.

### ASUS-Router mit AiMesh (z. B. ExpertWiFi EBM68)

- Adresse des Hauptrouters, meist HTTPS-Port 8443, Admin-Konto des Routers.
- ASUS erlaubt nur **eine Admin-Sitzung**. díktyo hält seine Sitzung offen; wirft dich die Weboberfläche trotzdem
  hinaus, das Abfrageintervall erhöhen. Umgekehrt verdrängt eine Anmeldung in der Weboberfläche oder der ASUS-App die
  Sitzung von díktyo – manche Firmwares antworten dann mit leeren Feldern statt mit einer Anmeldeseite. díktyo meldet
  sich in dem Fall neu an; bleibt die Antwort leer, steht ein Fehler auf der Karte („Router antwortet, aber ohne
  Inhalt“) statt still „0 Clients“ – sonst blieben WLAN-Geräte, die nicht auf Ping antworten (iPhone, MacBook im
  Ruhezustand), fälschlich offline.
- **Traffic Monitor:** Die Karte zeigt WAN, LAN und jedes WLAN-Band (aktuell und gesamt) und zeichnet den WAN-Verlauf
  auf. Er erscheint auch in der Übersicht und am Internet-Knoten der Topologie.
- **Traffic Analyzer:** Ist er am Router eingeschaltet (*Traffic Analyzer → Statistik*), holt díktyo höchstens alle
  15 Minuten die Datenmenge je Client der letzten 24 Stunden. Sie steht auf der Karte, als „Top-Verbraucher“ in der
  Übersicht, im Gerätedialog und mit „Durchsatz“ als „Σ …“ an den WLAN-Linien der Topologie. Eine **Live-Rate je
  WLAN-Client** gibt der Router nicht heraus; die Werte in der Client-Liste (z. B. 866 Mbit/s) sind die Verbindungsrate
  (Link-Speed), nicht der Datenverkehr.
- **Diagnose** (Knopf an der Karte) prüft Schritt für Schritt Anmeldung, Client-Liste, Traffic Monitor, Traffic Analyzer
  und Firmware-Status und zeigt, was die Firmware tatsächlich liefert.
- **Gastnetze:** Die Karte zeigt die eingerichteten Gastnetze je Band mit Status. Im Gerätedialog unter *Aktionen* lassen
  sie sich ein- und ausschalten (mit Zurückschalten und als Zeitplan, z. B. Gastnetz nur Fr–So). Das WLAN des Routers
  startet dafür kurz neu. Bei Firmware mit **Gastnetz Pro** (SDN, z. B. ExpertWiFi-Modelle mit mehreren Netzprofilen)
  verwaltet der Router Gastnetze anders – dort zeigt díktyo nur einen Hinweis und bietet das Schalten (noch) nicht an.
- **Link Aggregation:** Kennt die Firmware die Funktion, zeigt die Karte „Link Aggregation (LACP): an/aus“ (Einstellung
  *LAN → Switch Control*). Welche Leitungen gebündelt sind, trägst du im Gerätedialog unter *Anschluss* ein (siehe
  Abschnitt 3).
- **Neustart** des Hauptrouters unter *Aktionen* (Internet und WLAN sind etwa zwei Minuten weg).
- **Konfigurations-Backup:** Die Einstellungsdatei (`Settings_<Modell>.CFG`) ist verschlüsselt. díktyo entschlüsselt sie
  zum Vergleichen: *Änderungen* zeigt, welche Einstellungen sich geändert haben (sortiert als `name=wert`), *als Text*
  lädt die lesbare Fassung herunter. Passwörter und Schlüssel (Admin-Passwort, WLAN-Schlüssel, VPN-Schlüssel …) erscheinen
  dabei nur als `••••••` mit einer kurzen Prüfsumme – so sieht man, *dass* sich ein Schlüssel geändert hat, aber nicht
  welcher. Wiederherstellen geht weiter mit der Originaldatei (*Herunterladen*) in der Weboberfläche des Routers. Weil die
  Datei bei jedem Export andere Zufallsbytes enthält, vergleicht díktyo den entschlüsselten Inhalt – eine unveränderte
  Konfiguration wird nicht erneut abgelegt.

### Netgear-Router und Orbi

*Integrationen → + Netgear / Orbi* liest über die Schnittstelle, die auch die Netgear-App nutzt („SOAP“, früher Genie):

- **Router bzw. Orbi-Basis** mit Modell, Seriennummer, Firmware und **Update-Hinweis** (Netgear prüft selbst, ob es
  neue Firmware gibt), Betriebsart (Router oder Access Point).
- **Verbundene Geräte** mit Name, IP, MAC, Verbindung (LAN oder WLAN mit Band 2,4/5/6 GHz), **Signal** (erscheint in
  Topologie-Ansicht B), Netzname (Gastnetze werden erkannt) und ob das Gerät am Router gesperrt ist.
- **Orbi-Satelliten** als Mesh-Knoten mit Firmware und Backhaul (Funk oder LAN); Clients hängen in der Topologie am
  Satelliten, mit dem sie verbunden sind (sofern die Firmware den Zugangspunkt meldet).

Einrichten: Adresse des Routers bzw. der Orbi-Basis, Benutzer `admin`, das **Admin-Passwort** der Weboberfläche. Den
Port leer lassen – díktyo probiert 5000, 80 und 443 (HTTPS, neuere Nighthawk-Firmware). Die Integration liest nur.
**Switches:** managed Netgear-Switches (GS7xx, M4xxx) über *+ Switch (SNMP)* einbinden (Hersteller-Profil Netgear);
die Plus-Switches (GS1xxE/GS3xxEP) haben weder SNMP noch eine Schnittstelle und bleiben von Hand dokumentiert.
Ältere Router ohne erweiterte Geräteliste liefern nur Name, IP, MAC und LAN/WLAN.

### Telekom Speedport, Vodafone Station und TP-Link

Drei weitere Router werden wie Netgear übernommen: Router als Gerät, verbundene Geräte in den Posteingang bzw. an den
Router (LAN/WLAN mit Band), bei Mesh-Systemen die Knoten mit ihren Clients. Die Karte zeigt zusätzlich den
Internet-Status, die Leitung und – wenn vorhanden – die WAN-Adresse; die WAN-Kachel der Übersicht nutzt diese Werte.
Alle drei Integrationen lesen nur.

- **+ Telekom Speedport** (Smart 3, Smart 4, Smart 4 Plus): Adresse `speedport.ip` oder `192.168.2.1`. Ohne Passwort
  liest díktyo Modell, Firmware, DSL-Leitung, Online-Status und alle verbundenen Geräte. Das optionale
  **Gerätepasswort** (Rückseite) bringt die WAN-Adressen dazu. Lehnt der Speedport das Passwort ab oder sperrt er die
  Anmeldung, versucht díktyo es erst nach 30 Minuten wieder und zeigt den Grund auf der Karte. Speedport Pro / Pro Plus
  haben eine andere Oberfläche und werden noch nicht unterstützt.
- **+ Vodafone Station**: Adresse (meist `192.168.0.1`), Benutzer und Passwort der Weboberfläche. díktyo erkennt die
  Firmware (**Sercomm** oder **Technicolor**) selbst. Die Station erlaubt nur **eine** Anmeldung: Ist jemand in der
  Weboberfläche oder App angemeldet, überspringt díktyo die Abfrage mit einem Hinweis und wirft niemanden hinaus; nach
  jeder Abfrage meldet sich díktyo ab. Intervall nicht unter 5 Minuten wählen.
- **+ TP-Link Deco / Archer**: *Gerät* „Deco“ mit der Adresse des Haupt-Deco (meist `192.168.68.1`) und dem Passwort
  der Deco-App bzw. dem lokalen Admin-Passwort; die Deco-Einheiten erscheinen als Mesh-Knoten, Clients hängen am Deco,
  mit dem sie verbunden sind. *Gerät* „Archer“ mit Benutzer `admin` und Passwort der Weboberfläche; unterstützt sind
  Archer mit verschlüsselter Anmeldung (die meisten AX- und neueren AC-Modelle). Nach mehreren falschen Passwörtern
  sperrt TP-Link die Anmeldung einige Minuten.

### Ubiquiti EdgeRouter und Synology Router (SRM)

- **+ EdgeRouter** (EdgeOS 1.10 und 2.x, z. B. ER-X, ER-4, ER-12): Adresse, Benutzer und Passwort der Weboberfläche –
  am besten ein eigener Benutzer mit der Stufe *Operator* (*System → Users*). díktyo liest Modell, Hostname, die
  Schnittstellen mit Beschreibung und Adresse, die **DHCP-Leases** und festen Zuordnungen (als Clients in den
  Posteingang) und die verfügbare Firmware mit Update-Hinweis. Den Port-Status liefert EdgeOS über diesen Weg nicht;
  dafür den EdgeRouter zusätzlich per *+ Switch (SNMP)* einbinden. Nach jeder Abfrage meldet sich díktyo ab.
- **+ Synology Router** (SRM 1.2/1.3: RT2600ac, RT6600ax, WRX560; MR2200ac als Mesh-Punkt): Adresse (HTTPS Port 8001
  oder HTTP Port 8000) und ein Konto der Gruppe *administrators* ohne 2-Schritt-Bestätigung. díktyo liest Router und
  Mesh-Punkte (Modell, Firmware), alle Geräte mit LAN/WLAN, Band, Signal, Gastnetz und dem Mesh-Punkt, mit dem sie
  verbunden sind, sowie den Internet-Status – übernommen wie bei ASUS und Netgear.

### USV (NUT)

**+ USV (NUT)** liest unterbrechungsfreie Stromversorgungen über die *Network UPS Tools*. Die USV hängt per USB an
einem Rechner, auf dem der NUT-Server läuft (Port 3493) – das kann ein Raspberry Pi sein, Proxmox mit `nut-server`, das
Home-Assistant-Add-on „Network UPS Tools“ oder ein NAS:

- **Synology:** *Systemsteuerung → Hardware & Energie → USV* → „Netzwerk-USV-Server aktivieren“ und díktyos Adresse
  unter *Zugelassene DiskStation-Geräte* eintragen. Benutzer `monuser`, Passwort `secret` (Synologys feste Werte).
- **QNAP, TrueNAS, Unraid:** dort den NUT-Netzwerkserver einschalten und díktyos Adresse erlauben.
- **Eigener NUT-Server:** in `upsd.conf` `LISTEN 0.0.0.0 3493`; zum Lesen ist meist kein Benutzer nötig.

Den USV-Namen leer lassen, dann liest díktyo alle USVs des Servers. Je USV entsteht ein Gerät vom Typ *USV* mit
Zustand (am Netz, auf Akku, Akku schwach), Ladung, Restlaufzeit, Last, Leistung (mit Verlauf), Eingangsspannung,
Temperatur, Modell und Akku-Datum. **Stromausfall** (USV läuft auf Akku), **Akku schwach**, **Strom zurück** und
**Akku tauschen** kommen als Benachrichtigung der Art *USV*. díktyo schaltet nichts ab – das Herunterfahren bleibt
Aufgabe der NUT-Clients (upsmon).

### Drucker (SNMP)

*Integrationen → + Drucker* liest Netzwerkdrucker über die Drucker-Schnittstelle von SNMP (Printer-MIB) – Brother, HP,
Canon, Epson, Kyocera, Lexmark, Xerox, Ricoh und andere:

- **Adressen**: eine oder mehrere, mit Komma getrennt. **Community**: meist `public` (ab Werk eingeschaltet, nur lesen).
  Sonst SNMP in der Weboberfläche des Druckers einschalten (Brother *Netzwerk → Protokoll → SNMP*, HP *Netzwerk →
  Erweitert → SNMP* „SNMPv1/v2 nur lesen“, Canon *Einstellungen → Netzwerk → SNMP*, Epson *Netzwerk → Protokoll*).
- Je Drucker: Modell, Seriennummer, Zustand (bereit, druckt, Warnung, gestört), **Seitenzähler**, **Füllstände** von
  Toner bzw. Tinte, Trommel und Resttonerbehälter (dort als freier Platz) als farbige Balken sowie die aktuellen
  Meldungen des Druckers (z. B. „Toner Low“, Papierstau). Meldet der Drucker nur „noch etwas vorhanden“, steht dort
  *vorhanden* statt einer Prozentzahl.
- Drucker werden über MAC bzw. IP zugeordnet, sonst landen sie als Typ **Drucker** im Posteingang.
- Sinkt ein Verbrauchsmaterial auf **10 % oder darunter**, gibt es einmal die Benachrichtigung *Drucker: Toner/Tinte
  knapp* – erneut erst, wenn es gewechselt wurde und wieder absinkt.

### Kameras und Rekorder (ONVIF)

*Integrationen → + Kameras (ONVIF)* liest Überwachungskameras und Rekorder (NVR), die ONVIF sprechen – Reolink,
Hikvision, Dahua, Axis, Amcrest, Annke, TP-Link Tapo/VIGI und viele mehr:

- **Adressen**: eine oder mehrere, mit Komma getrennt. Läuft ONVIF nicht auf Port 80, den Port anhängen
  (`192.168.1.61:8000` – **Reolink 8000**, Tapo 2020, manche 8080).
- **ONVIF einschalten**: Reolink unter *Einstellungen → Netzwerk → Erweitert → Server-Einstellungen*, Hikvision unter
  *Konfiguration → Netzwerk → Erweitert → Integrationsprotokoll* (dort ONVIF aktivieren und einen **eigenen
  ONVIF-Benutzer** anlegen), Tapo in der App unter *Kameraeinstellungen → Erweitert → Kamerakonto*.
- **Benutzer und Passwort**: für alle eingetragenen Kameras dieselben; am besten ein Benutzer nur mit Leserechten.

díktyo liest je Kamera Hersteller, Modell, Seriennummer, Firmware (erscheint unter *Erreichbarkeit und Firmware*),
MAC-Adresse, Hostname und die Zahl der Videokanäle (bei Rekordern mehrere). Kameras werden über MAC bzw. IP einem
vorhandenen Gerät zugeordnet, sonst landen sie als Typ **Kamera** im Posteingang. Die Karte zeigt außerdem, ob die
**Uhr der Kamera** stimmt – weicht sie mehr als zwei Minuten ab, tragen Aufnahmen eine falsche Zeit (NTP an der Kamera
einschalten). Antwortet eine Adresse nicht, steht sie mit Grund unter der Tabelle; die übrigen werden trotzdem gelesen.
Die Integration liest nur, sie holt keine Bilder und keine Aufnahmen.

### WLAN-Kanäle und Nachbarnetze (FRITZ!Box, ASUS)

Im Reiter *Integrationen* erscheint unter den Karten die Tafel **WLAN-Kanäle**, sobald eine FRITZ!Box- oder
ASUS-Integration ihre Funknetze meldet:

- **Ampel je eigenem Funknetz:** großer Kanal, Band, Breite und in Klartext *frei*, *kaum belegt*, *belegt*, *stark
  belegt* oder *unbekannt* – mit Begründung („3 fremde Netze auf demselben Kanal, das stärkste mit −66 dBm“) und einem
  **Vorschlag**, wenn ein anderer Kanal deutlich freier ist. *Unbekannt* heißt: Es liegen keine Nachbarnetze vor, also
  kann díktyo nichts beurteilen – ein Kasten darüber sagt, wie du sie bekommst. 2,4 GHz:
  vorgeschlagen werden nur 1, 6, 11 und 13 (die einzigen ohne gegenseitige Überlappung); 5 GHz: je 80-MHz-Block der erste
  Kanal, Blöcke ohne DFS werden bevorzugt (DFS-Kanäle sind markiert, dort muss der Router bei Radar wechseln). Die
  Vorschläge für mehrere eigene Geräte werden aufeinander abgestimmt, damit sie sich nicht gegenseitig stören.
- **Spektrum je Band** wie in WLAN-Analyse-Apps: Jedes Funknetz ist ein Hügel, so breit wie der Kanal, den es belegt
  (2,4 GHz: 20 MHz überdecken fünf Kanalnummern; 5 GHz: 20/40/80 MHz), und so hoch, wie stark es beim Router ankommt
  (−40 dBm stark … −90 dBm schwach). Deine Funknetze sind farbig und beschriftet, Netze deiner anderen Geräte (z. B.
  Gast- und IoT-SSIDs des Mesh, von der FRITZ!Box gesehen) gestrichelt, Nachbarn grau – die sechs stärksten mit Namen.
  Wo dein Hügel sich mit hohen grauen Hügeln überdeckt, teilst du dir die Funkzeit. Auf dem Handy lässt sich das
  Diagramm seitlich wischen. Darunter die Liste der Nachbarnetze mit Signal und welcher Router sie gesehen hat.
- **Eigene Zusatz-Netze:** Gast- oder IoT-SSIDs desselben Access Points erkennt díktyo an der fast gleichen BSSID und
  zählt sie nicht als fremde Nachbarn.
- **Warnungen**: zwei eigene Geräte (z. B. FRITZ!Box und ASUS-Mesh) auf demselben Kanal (teilen sich die Sendezeit) oder
  – schlimmer – auf teilweise überlappenden Kanälen; ein 2,4-GHz-Kanal außerhalb 1/6/11/13; kräftige Nachbarnetze auf
  überlappenden 2,4-GHz-Kanälen; mehr als drei Nachbarnetze im selben 5-GHz-Block. Die roten Warnungen stehen auch in der
  **Übersicht**.

Woher die Daten kommen:

- **FRITZ!Box:** eigene Funknetze über TR-064; die Nachbarnetze liest díktyo höchstens alle 15 Minuten von der Seite
  *WLAN → Funkkanal* der Weboberfläche (dafür ist das Passwort der Integration nötig). Je FRITZ!OS steht die Liste an
  anderer Stelle; díktyo probiert die bekannten Stellen und merkt sich die richtige. Findet es keine, steht im Kasten
  oben der **Aufbau der Antworten** (nur Feldnamen und Listenlängen, keine Werte) – bitte melden, dann lässt sich die
  Stelle ergänzen.
- **ASUS:** Kanal, Breite und Band aus den Router-Einstellungen; steht der Kanal auf *Auto*, fragt díktyo alle 5 Minuten
  den tatsächlichen Kanal ab. Die **Nachbarsuche** ist am ASUS standardmäßig aus, weil ein Scan das WLAN kurz
  unterbrechen kann: in der Integration *Nachbarnetze suchen* auf „ja, alle 30 Minuten“ stellen.

Den Kanal stellst du am Router selbst um (FRITZ!Box: *WLAN → Funkkanal*, ASUS: *Drahtlos → Allgemein*). Steht er auf
*Auto*, wählt der Router selbst – die Tafel zeigt dann den aktuellen Stand.

### Proxmox VE

Auf einem Knoten (Shell als root) einen Nur-Lese-Token anlegen:

```bash
pveum role add DiktyoRead -privs "VM.Audit,VM.GuestAgent.Audit,Sys.Audit,Datastore.Audit,SDN.Audit"
pveum user add diktyo@pve
pveum acl modify / --users diktyo@pve --roles DiktyoRead
pveum user token add diktyo@pve diktyo --privsep 1
pveum acl modify / --tokens 'diktyo@pve!diktyo' --roles DiktyoRead
```

Das Token-Secret wird nur einmal angezeigt. Token-ID `diktyo@pve!diktyo`, Adresse eines Knotens (Port 8006) – im
Cluster reicht einer. IP-Adressen von VMs kommen über den QEMU Guest Agent.

### VMware ESXi / vCenter und XCP-ng

Beide werden wie Proxmox übernommen: Hosts als Gerät vom Typ Hypervisor, VMs mit MAC, IP, Portgruppe bzw. Netzwerk und
VLAN-Tag, „virtuell“ mit ihrem Host verbunden; die VLANs erscheinen im VLAN-Plan. Start/Stopp aus díktyo gibt es hier
nicht – die Integrationen lesen nur.

- **+ VMware ESXi**: Adresse des ESXi-Hosts oder des vCenter (HTTPS). Am besten einen eigenen Benutzer anlegen
  (ESXi Host Client: *Verwalten → Sicherheit und Benutzer → Benutzer*) und ihm am Host unter *Aktionen →
  Berechtigungen* die Rolle **Nur lesen** geben; bei vCenter die Rolle *Read-only* auf oberster Ebene. díktyo liest je
  Host Version, Hardware (Hersteller, Modell) und die Portgruppen mit VLAN-ID, je VM Name, Zustand, Gastbetriebssystem,
  Netzwerkkarten mit MAC und Portgruppe und die IP-Adressen. Die IPs kommen aus den **VMware Tools** (open-vm-tools);
  ohne sie bleiben MAC und Portgruppe. Vorlagen werden übersprungen.
- **+ XCP-ng** (auch Citrix Hypervisor/XenServer): Adresse des **Pool-Masters** – ist es ein Pool-Mitglied, fragt
  díktyo selbst beim Master nach –, Benutzer `root` oder ein Benutzer mit Rolle *read-only*. díktyo liest die Hosts des
  Pools und alle VMs (ohne Vorlagen, Snapshots und Dom0) mit MAC, Netzwerk, VLAN-Tag (aus der PIF des Netzwerks),
  IP-Adressen und Betriebssystem aus den Gast-Werkzeugen (*xe-guest-utilities*).

### Home Assistant

1. Adresse mit IP: `http://192.168.50.9:8123`.
2. Token: *Profil → Sicherheit → Langlebige Zugriffstoken* – für Namen und Bereiche.
3. MQTT-Broker: die **IP-Adresse von Home Assistant** (Port 1883), **nicht „core-mosquitto“** – diesen Namen kennt nur
   Home Assistant selbst. díktyo ersetzt ihn automatisch, schöner ist aber die IP.
4. MQTT-Benutzer aus dem Mosquitto-Add-on (am besten ein eigener für díktyo).

In HA erscheint danach unter *Einstellungen → Geräte & Dienste → MQTT* das Gerät „díktyo <Profil>“ mit Online-Sensoren,
Zählern, WAN-Traffic und der Ereignis-Entität. Für Handy-Benachrichtigungen die Blueprint importieren:
`https://raw.githubusercontent.com/xpistaki-bit/diktyo/main/docs/home-assistant/diktyo-benachrichtigung.yaml`.

### TP-Link Omada

1. Im Omada-Controller: *Einstellungen → Plattform-Integration → Open API → Neue App hinzufügen*, Modus **„Client“**,
   eine Rolle mit Lesezugriff (z. B. Viewer) und die gewünschten Sites.
2. In díktyo **Client-ID**, **Client-Secret** (wird nur einmal angezeigt) und **Omada-ID** (oben auf der Open-API-Seite)
   eintragen.
3. Adresse des Controllers – Software-Controller, OC200/OC300 oder Gateway mit eingebautem Controller –, Port meist
   8043 (OC200/OC300: 443). Site leer lassen, um alle Sites zu lesen.

díktyo übernimmt Gateways, Switches und Access Points mit Uplink-Port sowie die Clients mit Access Point bzw.
Switch-Port und baut daraus die Topologie.

### Ubiquiti UniFi

1. In UniFi Network (9.0 oder neuer): *Einstellungen → Control Plane → Integrationen* → **API-Schlüssel erstellen**.
   Nicht den Site-Manager-Schlüssel von unifi.ui.com verwenden – der gilt nur für die Cloud.
2. Adresse der Konsole (UDM, UCG, Cloud Key) bzw. des selbst gehosteten Controllers, Port 443 (selbst gehostet meist
   8443). díktyo erkennt den richtigen Pfad selbst.
3. Schlüssel einfügen. Er hat vollen Zugriff; díktyo liest damit nur.

díktyo übernimmt Gateway, Switches und Access Points mit Port-Status (Frontplatte in der Topologie), die verbundenen
Clients und den WAN-Traffic des Gateways (Internet-Leitung in der Topologie, Diagramm in der Integration).

**Hinweis:** Beide Integrationen sind nach der Dokumentation der Hersteller gebaut und gegen nachgebildete Controller
getestet, aber noch nicht an echter Hardware. Klappt etwas nicht, die Meldung der Integration als Issue melden.

### MikroTik (RouterOS 6 und 7)

Für hAP, hEX, RB2011, RB5009, CRS-Switches, cAP, Chateau usw. Standard ist die **RouterOS-API** (Dienst *api*,
Port 8728) – sie gibt es bei RouterOS 6 und 7. Im MikroTik-Terminal (WinBox → *New Terminal*):

```
/ip service set api disabled=no address=192.168.88.0/24
/user group add name=diktyo-read policy=read,api,!local,!telnet,!ssh,!ftp,!winbox,!web,!rest-api
/user add name=diktyo group=diktyo-read password=GEHEIM
```

Bei `address=` das Netz bzw. die Adresse von díktyo eintragen (IP → Services → api → *Available From*). Für
**Aktionen** (Port, PoE, WLAN, Neustart, Wake-on-LAN) die Gruppe mit `policy=read,write,reboot,test,api` anlegen.

In díktyo unter *Zugang* wählen:

| Zugang | Dienst am MikroTik | Port | RouterOS |
|---|---|---|---|
| RouterOS-API (Standard) | api | 8728 | 6 und 7 |
| RouterOS-API mit TLS | api-ssl (braucht ein Zertifikat) | 8729 | 6 und 7 |
| REST über HTTPS | www-ssl (braucht ein Zertifikat), Recht *rest-api* | 443 | ab 7.1 |
| REST über HTTP | www, Recht *rest-api* | 80 | ab 7.9 |
| SNMP (v2c oder v3) | snmp, nur lesen | 161 | 6 und 7 |

**SNMP** liefert dieselbe Übersicht (Ports mit Tempo, Traffic und PoE, wer an welchem Port bzw. WLAN hängt, Nachbarn,
WAN über die Standardroute, Modell, RouterOS-Version, RouterBOOT-Update) – nur lesend: keine Schaltaktionen und keine
DHCP-Namen (die Clients kommen aus der ARP-Tabelle, Namen liefert der Netzscan). Am MikroTik:

```
/snmp set enabled=yes
/snmp community add name=diktyo addresses=192.168.88.0/24 read-access=yes write-access=no
```

Für SNMPv3 die Community zusätzlich mit `security=private authentication-protocol=SHA1 authentication-password=…
encryption-protocol=AES encryption-password=…` anlegen; in díktyo ist der Community-Name dann der SNMP-Benutzer.

Das Feld *Port* bleibt leer, wenn der Dienst auf dem Standard-Port läuft. Meldet díktyo „Am Port antwortet kein
HTTPS-Dienst“, ist REST gewählt, am Port läuft aber die API (oder umgekehrt). Integrationen, die vor 0.33.1 mit REST
angelegt wurden, bleiben bei REST; steht dort Port 8728 bzw. 8729, nutzt díktyo automatisch die API.

díktyo liest Modell und Version, Ports (Link, Tempo, Traffic, PoE), Clients aus DHCP und ARP, welches Gerät an welchem
Port bzw. WLAN hängt (Bridge-Hosts, WLAN-Registrierungen mit Signal), Nachbarn per MNDP/LLDP und den WAN-Traffic
(Interface-Liste „WAN“). Ein **Konfigurations-Backup** macht díktyo bei MikroTik nicht – RouterOS hat dafür eigene
Backups (*System → Backup*, auch in die MikroTik-Cloud).

**Internetsperre über den MikroTik** (Aktion je Gerät und Quarantäne, braucht die Aktionsrechte write und api bzw.
rest-api): díktyo trägt die IP des Geräts in eine **Adressliste** ein (Standard `diktyo-blocked`, in der Integration
änderbar) und nimmt sie beim Freigeben wieder heraus. Gesperrt wird erst durch eine Filterregel, die diese Liste
verwirft. Die Regel einmal im Terminal anlegen:

```
/ip firewall filter add chain=forward action=drop src-address-list=diktyo-blocked out-interface-list=WAN comment="díktyo: Internetsperre" place-before=0
```

Oder in der Integration bei *Block-Regel für die Internetsperre* „díktyo legt sie bei der ersten Sperre an“ wählen –
dann legt díktyo genau diese Regel ganz oben in der Forward-Kette an (ohne Interface-Liste „WAN“ sperrt sie alle
weitergeleiteten Verbindungen des Geräts, also auch in andere Netze). Fehlt die Regel und ist „selbst anlegen“ gewählt,
bricht die Sperre mit dem passenden Befehl ab, statt nur scheinbar zu sperren. Verbindungen, die RouterOS per FastTrack
beschleunigt, können nach dem Sperren noch kurz weiterlaufen. Angeboten wird die Sperre für Geräte in den Netzen des
MikroTik (außer WAN); liegt ein Netz auch im Bereich der FRITZ!Box (MikroTik als Access Point), sperrt die FRITZ!Box.

**Hinweis:** gegen nachgebildete Schnittstellen getestet (REST und RouterOS-API über einen echten Socket), noch nicht an
echter Hardware – Rückmeldungen willkommen.

### OpenWrt (ubus/rpcd)

díktyo spricht OpenWrt über dieselbe Schnittstelle wie LuCI (ubus per JSON-RPC unter `/ubus`).

- Voraussetzung: **LuCI** ist installiert (bringt uhttpd mit ubus, rpcd, luci-rpc und iwinfo mit). Ohne LuCI die
  Pakete `uhttpd-mod-ubus rpcd-mod-luci rpcd-mod-iwinfo` installieren (`apk add …` ab 25.x, sonst `opkg install …`).
- *+ OpenWrt*, Adresse des Routers, Benutzer und Passwort. *Verbindung* „automatisch“ versucht HTTPS (selbst
  signiertes Zertifikat ist in Ordnung) und dann HTTP.
- **Benutzer:** am einfachsten `root` mit dem Router-Passwort. Besser ein eigener Benutzer mit nur den nötigen Rechten –
  auf dem Router (per SSH):

  ```sh
  cat > /usr/share/rpcd/acl.d/diktyo.json <<'EOF'
  { "diktyo": { "description": "díktyo",
      "read":  { "ubus": { "system": ["board", "info"], "network.device": ["status"], "network.interface": ["dump"],
                           "network.wireless": ["status"], "luci-rpc": ["getDHCPLeases", "getHostHints"],
                           "iwinfo": ["assoclist"], "uci": ["get"], "luci.upnp": ["get_status"] },
                 "uci": ["network", "wireless", "firewall"], "cgi-io": ["backup"] },
      "write": { "ubus": { "uci": ["set", "commit"], "network": ["reload"], "system": ["reboot"] },
                 "uci": ["wireless"] } } }
  EOF
  uci add rpcd login
  uci set rpcd.@login[-1].username='diktyo'
  uci set rpcd.@login[-1].password="$(uhttpd -m 'ein-langes-passwort')"
  uci add_list rpcd.@login[-1].read='diktyo'
  uci add_list rpcd.@login[-1].write='diktyo'
  uci commit rpcd && service rpcd restart
  ```

  Ohne den Block `write` (und ohne `add_list … write`) liest díktyo nur; die Aktionen melden dann „keine Berechtigung“.
- díktyo liest Modell, OpenWrt-Version und Laufzeit, die **Ports** (lan1 …, wan bzw. eth0 … bei Geräten ohne DSA) mit
  Link, Tempo und Traffic, den **WAN**-Traffic, die **Clients** (aktive DHCP-Leases, WLAN-Geräte mit Band und Signal,
  Namen aus den Host-Hinweisen), die **WLANs** und die **VLANs** der Bridge (DSA, *Netzwerk → Schnittstellen → Geräte →
  br-lan → Bridge-VLAN-Filterung*) für den VLAN-Plan.
- Der Router erscheint als Router (mit WAN), sonst als Access Point (nur WLAN). WLAN-Geräte hängen per WLAN am Router.
  Welcher LAN-Port zu welchem Gerät führt, verrät OpenWrt nicht – das klären ein Switch per SNMP oder du von Hand.
- **Aktionen:** WLAN ein/aus (setzt `disabled` in `/etc/config/wireless`, mit Zurückschalten) und Neustart.
- **Konfigurations-Backup** wie *System → Sichern/Flashen → Sicherung herunterladen* in LuCI (`.tar.gz`, lässt sich
  dort wieder einspielen). Achtung: Die Datei enthält auch Passwörter (WLAN-Schlüssel, `/etc/shadow`); díktyo legt sie
  verschlüsselt ab.

### OPNsense

1. *System → Zugang → Benutzer*: eigenen Benutzer anlegen und unter *Effektive Berechtigungen* erlauben: *Status:
   Interfaces*, *Diagnostics: ARP Table*, *Services: DHCP: Kea(v4)* (bzw. Dnsmasq/ISC), *System: Firmware*.
2. Beim Benutzer unter *API-Schlüssel* „+“ – die heruntergeladene Datei enthält **key** und **secret**.
3. Optional **Internetsperre**: *Firewall → Aliase* → Alias vom Typ „Host(s)“ (z. B. `diktyo_block`) und eine LAN-Regel
   „Block, Quelle = Alias“ ganz oben; den Alias-Namen in der Integration eintragen (Recht *Firewall: Alias: Edit*).
4. Konfigurations-Backup lädt die `config.xml` (Recht *Diagnostics: Configuration History* bzw. *Backup & Restore*).

díktyo liest Schnittstellen (Status, Adressen, Traffic), Clients aus DHCP-Leases und ARP, WAN-Status und -Traffic
(Internet-Leitung in der Topologie) und den Firmware-Stand.

### pfSense

*Integrationen → + pfSense* liest über das REST-API-Paket **pfSense-pkg-RESTAPI** (pfrest, API v2) – pfSense selbst hat
bisher keine offizielle REST-API. díktyo liest nur:

- Version, Hostname, Plattform (z. B. Netgate 4200), CPU, Laufzeit;
- **Schnittstellen** mit Status, Adresse und Traffic (Diagramm je Schnittstelle, WAN-Rate in Übersicht und Topologie);
- **Gateways** mit Status, Latenz und Verlust (ein ausgefallenes Gateway, z. B. LTE-Rückfall, ist rot);
- **Clients** aus DHCP-Leases und ARP-Tabelle (neue landen im Posteingang) und die **Portfreigaben** (Reiter
  *Portfreigaben*, neue werden gemeldet).

Einrichten:

1. Paket installieren (nicht im Paketmanager, sondern unter *Diagnose → Befehl* bzw. auf der Konsole):
   `pkg-static add https://github.com/pfrest/pfSense-pkg-RESTAPI/releases/latest/download/pfSense-<Version>-pkg-RESTAPI.pkg`
   – den Dateinamen passend zur pfSense-Version von der Release-Seite nehmen.
2. *System → REST API → Keys* → Schlüssel erzeugen und in díktyo als *API-Schlüssel* eintragen (Benutzer leer lassen).
   Alternativ Benutzer und Passwort eines eigenen Benutzers mit Leserechten für System, Status, ARP-Tabelle und NAT.
3. Port 443 (HTTPS der Weboberfläche).

Hinweis: Das Paket ist ein Community-Projekt im Wartungsmodus und wird nach pfSense 26.10 nicht mehr gepflegt; Netgate
hat eine eigene REST-API angekündigt. Internetsperre und Quarantäne gehen über pfSense (noch) nicht – dafür OPNsense,
MikroTik oder die FRITZ!Box nutzen.

### Pi-hole / AdGuard Home

- *+ Pi-hole / AdGuard*, Art wählen, Adresse und Port wie im Browser.
- **Pi-hole (ab v6):** unter *Einstellungen → Web-Oberfläche/API* ein **App-Passwort** erzeugen und als Passwort
  eintragen. díktyo hält eine Sitzung offen und nutzt sie weiter (Pi-hole begrenzt gleichzeitige Sitzungen). Pi-hole v5
  geht mit dem API-Token, liefert aber nur Zusammenfassung und Top-Clients.
- **AdGuard Home:** Benutzer und Passwort der Weboberfläche. Die Blockierten je Gerät stammen aus den letzten 1000
  blockierten Einträgen des Abfrage-Protokolls (AdGuard führt dazu keine eigene Statistik).
- **Hostnamen:** Geräte ohne Hostnamen bekommen den aus Pi-hole/AdGuard (rDNS, DHCP). Geräte im Posteingang mit
  Platzhalternamen („Espressif .45“) werden umbenannt; selbst vergebene Namen bleiben.
- **Je Gerät:** Anfragen und Blockierte (24 h) im Gerätedialog und auf der Karte; die Übersicht zeigt Anfragen und
  Blockierte je Minute als Diagramm und die meistblockierten Geräte.
- **Aktion** am Pi-hole-Gerät: *Werbeblocker ausschalten* – mit *Zurückschalten nach* z. B. nur für 15 Minuten.
- Gespeichert werden nur Zahlen je Gerät und die meistblockierten Domains insgesamt, keine besuchten Domains einzelner
  Geräte.
- **DHCP-Leases:** Ist Pi-hole (v6) bzw. AdGuard Home auch der DHCP-Server, übernimmt díktyo die Leases: neue Geräte
  landen im Posteingang, IP und Hostname bekannter Geräte bleiben aktuell. Abschaltbar in der Integration
  (*DHCP-Leases übernehmen → nein – nur Namen*). Pi-hole v5 liefert keine Leases über die API – dafür die Integration
  *DHCP-Leases* per SSH nutzen.

### ntopng (Verkehr je Gerät, Alarme)

*+ ntopng*: Adresse und Port (Standard 3000) der ntopng-Weboberfläche, dazu ein **API-Token** (ntopng ab Version 5:
*Einstellungen (Zahnrad) → Manage Users* → beim Benutzer *Bearbeiten* → Reiter *Auth. Token* → *Generate Token*;
Benutzer leer lassen) oder Benutzer und Passwort eines Kontos mit Leserechten. Schnittstelle leer =
alle. Nur lesend.

- díktyo liest die aktiven Hosts mit Datenmenge, Flows und **Alarmen** und rechnet aus den Byte-Zählern zweier Abfragen
  die **Live-Rate je Richtung** aus. Sie erscheint wie die Raten der Router-Integrationen im **Durchsatz der Topologie**, im
  Gerätedialog und unter *Gerade aktiv* in der Übersicht – auch für Geräte, deren Router keine Raten je Gerät liefert
  (z. B. FRITZ!Box).
- **ntopng 7** läuft nach der Installation nur per **HTTPS auf Port 3001** (selbst signiertes Zertifikat): Port 3001 und
  HTTPS „ja“ eintragen. díktyo öffnet für jede Abfrage eine eigene Verbindung, weil ntopng 7 Verbindungen nach jeder
  Antwort schließt.
- Zugeordnet wird über die MAC-Adresse (ntopng sieht sie nur im eigenen Netzsegment), sonst über die IP. Gezählt werden
  nur Hosts im eigenen Netz; ntopng legt keine Geräte an.
- Die Karte zeigt die **Top-Talker** (Datenmenge seit dem Start von ntopng, aktuelle Rate, Flows, Alarme). Geräte mit
  aktiven Alarmen stehen in der Übersicht unter *Braucht Aufmerksamkeit*.
- **Warnungen:** Alle 5 Minuten liest díktyo die **Warnungen der letzten 24 Stunden** (Flow- und Host-Alarme, z. B.
  „Auffälliger DNS-Verkehr“, „Selbst signiertes TLS-Zertifikat“, „Verbindung zu einer gesperrten Adresse“) mit Stufe,
  Quelle, Ziel samt Land und Anwendung. Die Karte zeigt die Zahl je Stufe und die neuesten 15; im Reiter **Sicherheit**
  stehen sie je Art zusammengefasst mit den betroffenen Geräten (siehe *Sicherheits-Check*). Bekannte Arten sind auf
  Deutsch übersetzt, der ntopng-Name steht klein daneben.
- **Kennzahlen:** Flows mit Warnung bzw. Fehler, auffällige Hosts (lokal/extern) und die **Anwendungen mit der größten
  Datenmenge** seit dem Start von ntopng (z. B. YouTube, Netflix, Cloudflare).
- **Laufende Verbindungen:** ntopng speichert die Warnung einer Verbindung meist erst, wenn sie endet. díktyo liest
  deshalb zusätzlich die aktiven Flows mit Warnung (wie *Live Flows* in ntopng, z. B. „TLS Susp. Extension“,
  „Known Proto on Non Std Port“); sie sind mit *aktiv* markiert, Nebenwarnungen desselben Flows stehen darunter.
  Hinweise geringer Bedeutung („Low Goodput Ratio“, „Minor Issues“ …) stehen unter *Sicherheit* eingeklappt.
- **Router mit NAT:** Spiegelt der Switch den Port **zwischen Router und Mesh-Router** (z. B. FRITZ!Box ↔ ASUS), sieht
  ntopng alle Verbindungen nur mit der Adresse des Mesh-Routers – díktyo zeigt dann dieses Gerät mit dem Hinweis *NAT*.
  Welches Gerät dahinter die Verbindung aufbaut, sieht ntopng erst, wenn der gespiegelte Port die Seite zum Heimnetz
  (LAN) zeigt.
- Haben zwei Geräte in díktyo dieselbe IP (z. B. ein alter, unbestätigter Eintrag aus dem Netzscan), gewinnt das
  bestätigte, zuletzt gesehene Gerät.
- Nach dem Anlegen erscheinen Daten (Weltkarte, Warnungen) mit der ersten Abfrage; *Jetzt abfragen* holt sie sofort –
  auch die Warnungen, die sonst nur alle 5 Minuten neu gelesen werden.

### VPN-Netze (Tailscale, Headscale, ZeroTier)

*+ VPN-Netz*, Quelle wählen. díktyo liest die **Teilnehmer** mit VPN-Adressen, System, Version, ob sie online sind, ob sie
**direkt oder über ein Relay** verbunden sind und wann ihr **Schlüssel abläuft**. Nur lesend.

- **Tailscale (API):** Admin-Konsole → *Settings → Keys* → *API access token*; Tailnet „-“ lassen, Adresse leer.
- **Headscale (API):** Adresse des Servers und einen API-Schlüssel (`headscale apikeys create`).
- **tailscale status per SSH:** führt `tailscale status --json` auf einem Rechner aus (z. B. dem Proxmox-Host; Passwort,
  Schlüssel von díktyo oder eigener Schlüssel). Nur so sieht díktyo, ob ein Teilnehmer **direkt** oder über ein
  **DERP-Relay** verbunden ist – aus Sicht dieses Rechners. Geht für Tailscale und Headscale.
- **ZeroTier:** auf my.zerotier.com unter *Account → API Access Tokens* ein Token, dazu die Netz-ID. Für „direkt oder
  Relay“ optional die lokale API eines ZeroTier-Knotens: Adresse, Port 9993 und Token aus `authtoken.secret` (der Knoten
  muss Zugriffe von díktyo mit `allowManagementFrom` erlauben).
- **Zuordnung:** Teilnehmer, die díktyo schon kennt (gleicher Hostname), bekommen nur ihre VPN-Adresse dazu; ihre
  Verbindung und ihr Online-Status bleiben, wie das Heimnetz sie zeigt. Unbekannte Teilnehmer (z. B. Handys unterwegs,
  ein Rechner im Ferienhaus) erscheinen als eigene Geräte am Gerät **„<Dienst>-Netz“** (Typ VPN-Netz), das am Router
  hängt; neue Verbindungsart **VPN** (orange gestrichelt). VPN-Adressen stehen in Listen hinter den Adressen im Heimnetz.
- **Schlüssel:** Läuft der Schlüssel eines Teilnehmers in 14 Tagen ab (oder ist abgelaufen), steht das in der Übersicht;
  einmal je Ablaufdatum kommt die Benachrichtigung *VPN: Schlüssel eines Teilnehmers läuft ab*.
- **Standort-Verbindungen:** Für einen zweiten Standort (z. B. das Ferienhaus mit eigenem Subnetz-Router) beim
  Bearbeiten unter *Standort-Verbindungen überwachen* den Teilnehmer eintragen – Hostname oder VPN-Adresse, mit „=“ ein
  Name, mehrere mit Komma: `ferienhaus-pi=Ferienhaus, buero-gw=Büro`. díktyo zeigt dann
  - in der **Übersicht** das Feld *VPN-Standorte*: verbunden **direkt** oder **über Relay** (welches), seit wann, die
    **Laufzeit** durch den Tunnel mit Verlauf der letzten 24 Stunden und die **Datenmenge**,
  - auf der Karte der Integration dieselbe Tabelle und im **Gerätedialog** des Teilnehmers die Diagramme *Laufzeit durch
    den Tunnel* und *Datenmenge durch den Tunnel* (beide lassen sich an die Übersicht heften),
  - im **Verlauf** jeden Wegwechsel („VPN-Weg: direkt (203.0.113.5) → Relay fra“) – für Standorte, Subnetz-Router und
    Exit-Nodes; Handys unterwegs bleiben außen vor, sonst würde der Verlauf überlaufen,
  - die Benachrichtigung *VPN-Standort*, wenn ein Standort **5 Minuten getrennt** oder **30 Minuten nur über ein Relay**
    verbunden ist, und eine Entwarnung, sobald es wieder besser ist („wieder verbunden (direkt, 18 ms)“).

  Laufzeit und „direkt/Relay“ misst díktyo nur bei der Quelle **tailscale status per SSH**: Bei jeder Abfrage laufen auf
  dem SSH-Rechner zusätzlich drei `tailscale ping` je Standort (ohne auf eine direkte Verbindung zu warten; abschaltbar
  unter *Laufzeit zu den Standorten messen*). Die Datenmenge kommt aus den Byte-Zählern von `tailscale status`. Für
  aussagekräftige Kurven das Abfrageintervall auf 1 Minute stellen. Mit der Tailscale-API zeigt díktyo nur online/offline.
  An Tailscale ändert díktyo nichts.
- **Zugang ins Heimnetz:** Die Karte zeigt die **Subnetz-Router** mit ihren Netzen (z. B. „Subnetz-Router für
  192.168.178.0/24“) und **Exit-Nodes**. Angebotene, aber in der Admin-Konsole noch nicht freigegebene Routen stehen
  orange da („wartet auf Freigabe“). Ist ein Subnetz-Router offline, ist der Zugang ins Netz unterbrochen – dafür kommt
  die normale Benachrichtigung *Gerät offline*. Gibt es keinen Subnetz-Router, sagt die Karte das: Dann sind über das VPN
  nur die Teilnehmer selbst erreichbar.

#### Zweiter Standort über Tailscale (z. B. Ferienwohnung mit TP-Link Deco)

Geräte, die nur in einer App erscheinen (z. B. Deco im Ferienhaus), liest díktyo direkt über ihr lokales Netz. Dafür
braucht díktyo einen Weg dorthin – Tailscale liefert ihn:

1. Am entfernten Standort einen kleinen, dauerhaft laufenden Rechner ins Netz der Decos hängen (Raspberry Pi, alter
   Mini-PC, ein NAS mit Tailscale-Paket). Darauf Tailscale installieren und als Subnetz-Router starten:
   `sudo tailscale up --advertise-routes=192.168.68.0/22` (das Netz der Decos; in der Deco-App unter
   *Mehr → Erweitert → DHCP-Server* nachsehen). IP-Weiterleitung einschalten, wie Tailscale es beim ersten Start anzeigt.
2. In der Tailscale-Admin-Konsole beim Rechner unter *Edit route settings* die Route freigeben.
3. Auf dem Rechner bzw. Container, in dem díktyo läuft, Tailscale mit `sudo tailscale up --accept-routes` starten. Ein
   LXC unter Proxmox braucht dafür `/dev/net/tun` (in der Container-Konfiguration freigeben).
4. **Beide Netze müssen verschiedene Adressbereiche haben.** Nutzt die Ferienwohnung denselben Bereich wie zu Hause,
   in der Deco-App die LAN-Adresse ändern (*Mehr → Erweitert → LAN-IP*), z. B. auf 192.168.70.1.
5. In díktyo ein eigenes **Profil** für die Ferienwohnung anlegen und dort *+ TP-Link Deco / Archer* mit der Adresse des
   Haupt-Deco (z. B. 192.168.68.1) und dem Passwort der Deco-App einrichten. díktyo liest dann alle Decos, Clients und den
   Internet-Status wie zu Hause.

Der Zugriff auf díktyo selbst von unterwegs geht genauso: Ist Tailscale auf dem díktyo-Rechner installiert, ist díktyo
unter dessen Tailscale-Adresse (100.x.y.z) bzw. dem MagicDNS-Namen erreichbar, ohne Portfreigabe am Router.

### Zigbee2MQTT / Z-Wave JS / Matter (Funknetze)

*+ Zigbee / Z-Wave / Matter (Thread)*: díktyo liest über den MQTT-Broker (z. B. Mosquitto in Home Assistant – dann die IP von Home
Assistant und Port 1883) die Funkgeräte und legt sie als Geräte **ohne IP-Adresse** an (erkannt an der IEEE-Adresse bzw.
der Knotennummer). Nur lesend.

- **Zigbee2MQTT:** MQTT-Benutzer eintragen; das Basisthema leer lassen, wenn es „zigbee2mqtt“ heißt. díktyo liest
  `bridge/devices` (Hersteller, Modell, Rolle Koordinator/Router/Endgerät, Stromversorgung) und – wenn in Zigbee2MQTT
  *Verfügbarkeit* eingeschaltet ist – ob ein Gerät erreichbar ist. Die **Netzkarte** (Einstellung, Standard alle 6 Stunden)
  zeigt, an welchem Router ein Gerät hängt, und die **Verbindungsqualität (LQI)**; sie belastet das Funknetz kurz und dauert
  bis zu einer Minute. Ohne Netzkarte hängen alle Geräte direkt am Koordinator.
- **Z-Wave JS UI:** in Z-Wave JS UI unter *Einstellungen → MQTT* das Gateway einschalten; Präfix (Standard „zwave“) als
  Basisthema und den Gateway-Namen (Standard „zwave-js-ui“) eintragen. Status je Knoten (lebendig, schlafend, tot).
- **Matter / Thread:** Funknetz *Matter / Thread (Matter-Server)* wählen und die Adresse des Matter-Servers eintragen – in
  Home Assistant ist das das Add-on *Matter Server*, also die IP von Home Assistant – mit **Port 5580** (stellt sich bei der Wahl von selbst ein; kein Benutzer,
  kein Passwort; der Port muss im Netz erreichbar sein, beim Add-on unter *Netzwerk* freigeben). díktyo fragt den
  Matter-Server per WebSocket nach allen Knoten (`get_nodes`) und liest nur:
  - **Thread-Geräte** werden Funkgeräte wie bei Zigbee: Router (Steckdosen, Lampen mit Dauerstrom) hängen am Knoten
    **Thread-Netz** (mit Netzname und Kanal), Endgeräte (z. B. Fenster- und Wettersensoren) an ihrem Thread-Router. Am Gerät
    steht das **Signal in dBm** (Balken in der Topologie-Ansicht B: grün ab −67, gelb bis −75, rot darunter); die Karte der Integration
    listet das Signal je Gerät, schwächstes zuerst, mit der Thread-Rolle (Leader, Router, Endgerät, schlafend).
  - **Matter über WLAN oder LAN** ordnet díktyo per MAC bzw. IP vorhandenen Geräten zu (Hersteller, Modell, Firmware am
    Gerät); unbekannte kommen in den Posteingang. Ihre Verbindung kommt weiter vom Router, nicht vom Thread-Netz.
  - **Geräte hinter einer Matter-Bridge** (z. B. ein Türschloss hinter einem SwitchBot Hub) legt díktyo als eigene Geräte an
    und hängt sie per Funk an das Gerät der Bridge; die Bridge selbst wird *Smart-Home-Hub*. Geräte wie Tasmota, die sich
    nur selbst als Bridge melden, zählen nicht doppelt.
  - Den Gerätetyp (Lampe, Steckdose, Sensor, Thermostat) nimmt díktyo aus dem Matter-Gerätetyp, den Namen aus der
    Matter-Bezeichnung oder aus Hersteller und Produkt. Namen aus Home Assistant übernimmt die Home-Assistant-Integration
    nur für Geräte mit MAC – Thread-Geräte benennst du bei Bedarf in díktyo um.
  - Thread-Border-Router, die selbst keine Matter-Geräte sind (z. B. ein Apple TV oder der Funk-Stick an Home Assistant),
    sieht der Matter-Server nicht; ihre Router hängen dann direkt am Thread-Netz.
- **Topologie:** neue Verbindungsart **Funk** (violett gepunktet). Der Koordinator hängt am Rechner mit dem MQTT-Broker,
  Router und Endgeräte an ihrem Elternknoten; ab 4 Geräten an einem Knoten fasst díktyo sie zur Box „Funkgeräte“ zusammen.
  Statt der IP steht die LQI am Gerät.
- **Karte:** Zahl der Geräte und Router, nicht erreichbare Geräte und die Verbindungsqualität, schwächste zuerst (LQI unter
  50 schwach, unter 100 mäßig).
- Funkgeräte kommen standardmäßig gleich in die Geräteliste (einstellbar: Posteingang); beim ersten Abruf ohne Meldung,
  danach meldet ein neues Funkgerät *Neues Gerät*. Offline-Meldungen und Regeln (z. B. „Wassersensor offline → …“) gelten
  wie für andere Geräte.

### NAS (Synology, QNAP, TrueNAS, Unraid)

*+ NAS*, System wählen, Adresse eintragen. díktyo liest nur – Modell, Version, Laufzeit, CPU/RAM, **Volumes bzw. Pools**
mit Zustand und Belegung, **Laufwerke** mit Temperatur und Zustand (bei Synology auch SMART), Dienste bzw. Container und
die Warnungen des NAS.

- **Synology DSM:** eigenen Benutzer „diktyo“ anlegen, Mitglied der Gruppe *administrators* (sonst gibt DSM keine
  Speicherdaten heraus), **ohne** Zwei-Faktor-Anmeldung; unter *Anwendungen* alles verweigern. Port 5001 (HTTPS) bzw. 5000.
  díktyo meldet sich nach jeder Abfrage wieder ab. Ein DSM-Update erscheint als Firmware-Hinweis.
- **QNAP (QTS, QuTS hero):** eigenen Benutzer „diktyo“ in der Gruppe *administrators* anlegen, **ohne**
  Zwei-Schritt-Bestätigung; Freigabe- und Anwendungsrechte verweigern. Port 443 (HTTPS) bzw. 8080. díktyo nutzt dieselbe
  Web-Schnittstelle wie die QNAP-App (Systeminfo, Volumes, Laufwerke mit SMART-Zustand und Temperatur, Firmware-Prüfung)
  und meldet sich nach jeder Abfrage wieder ab. Eine neue QTS-Version erscheint als Firmware-Hinweis.
- **TrueNAS (SCALE/CORE):** rechts oben Benutzer → *API Keys* → Schlüssel erzeugen und als Passwort eintragen.
  *Schnittstelle: automatisch* nutzt ab TrueNAS 25.04 die neue **JSON-RPC-Schnittstelle** (WebSocket) und fällt bei
  älteren Versionen auf REST zurück; die Karte zeigt, welche verwendet wurde. **HTTPS eingeschaltet lassen:** TrueNAS
  widerruft einen API-Schlüssel, der unverschlüsselt gesendet wird – díktyo schickt ihn deshalb per JSON-RPC nur über
  HTTPS. Gemeldet werden auch die kritischen und Warn-Meldungen von TrueNAS selbst (ohne die quittierten).
- **Unraid (ab 7.2):** Einstellungen → Management Access → API-Schlüssel (Rolle *viewer* genügt) als Passwort eintragen.
  Ältere Versionen brauchen das Plugin „Unraid Connect“.
- **Probleme** – Volume/Pool nicht in Ordnung, Laufwerk mit Fehler, Laufwerk ab 55 °C, Volume ab 90 % belegt, Warnungen
  des NAS – stehen auf der Karte und in der Übersicht unter *Braucht Aufmerksamkeit*. Neue Probleme kommen einmal als
  Benachrichtigung *NAS: Volume, Laufwerk oder Warnung* (beim ersten Abruf gilt der Bestand als bekannt).
- Prometheus: `diktyo_nas_volume_used_ratio`, `diktyo_nas_volume_healthy`, `diktyo_nas_problems`.

### DHCP-Leases (dnsmasq, ISC, Kea)

Liest die vergebenen Adressen direkt beim DHCP-Server – für Netze, in denen díktyo selbst nicht hängt (dort sieht die
passive DHCP-Erkennung nichts), oder wenn der DHCP-Server keine eigene Integration hat.

- *+ DHCP-Leases*, Quelle wählen:
  - **Lease-Datei per SSH:** Benutzer, der die Datei lesen darf; Passwort, Schlüssel von díktyo oder eigener
    Schlüssel. Ohne Pfad probiert díktyo die üblichen Orte: `/tmp/dhcp.leases` (OpenWrt), `/etc/pihole/dhcp.leases`
    (Pi-hole v5), `/var/lib/misc/dnsmasq.leases` (dnsmasq), `/var/lib/dhcp/dhcpd.leases` (ISC dhcpd),
    `/var/dhcpd/var/db/dhcpd.leases` (pfSense/OPNsense mit ISC), `/var/lib/kea/kea-leases4.csv` bzw.
    `/var/db/kea/kea-leases4.csv` (Kea). Gelesen wird nur (`cat`), der Host-Schlüssel wird beim ersten Mal gemerkt.
  - **Kea Control Agent:** REST-Schnittstelle des Kea-Servers (Standard-Port 8000), Befehl `lease4-get-all`;
    Benutzer/Passwort nur, wenn im Control Agent Basic-Auth eingerichtet ist.
  - **Lease-Datei per HTTP:** falls ein Webserver die Datei ausliefert.
- Das Format (dnsmasq, ISC dhcpd, Kea-CSV) erkennt díktyo selbst. Gezählt werden nur gültige Leases (nicht abgelaufen,
  nicht frei); bei ISC und Kea gilt je Adresse der neueste Eintrag.
- **Wirkung:** unbekannte Geräte erscheinen im Posteingang (Benachrichtigung *Neues Gerät*, Quarantäne greift), bekannte
  bekommen ihre aktuelle IP (nur wenn die Adresse nicht von Hand eingetragen ist) und den Hostnamen, falls er fehlt. Im
  Gerätedialog steht unter *Erkennung* „DHCP-Lease laut …“ mit Ablaufzeit. Speichert ISC die Herstellerkennung
  (Option 60), fließt sie in die Betriebssystem-Schätzung ein.
- Ein Lease sagt **nichts über die Erreichbarkeit**: Der Online-Status bleibt Sache von Ping, Scan und
  Router-Integrationen.

### Shelly / Tasmota (direkt, ohne Cloud)

- *+ Shelly / Tasmota*, unter *Adressen* „auto“ lassen: díktyo fragt alle Geräte ab, die der Netzscan als Shelly oder
  Tasmota erkannt hat, und probiert ESP-Module von Espressif (tragen oft Tasmota). Weitere IPs mit Komma ergänzen,
  z. B. `auto, 192.168.50.40`. Was nicht antwortet, wird einige Stunden übersprungen.
- Unterstützt: Shelly Gen1, Gen2/3/4 (z. B. Pro 3EM, 1PM Mini Gen3, Plus-Serie) und Tasmota. Ist am Gerät eine
  Anmeldung eingeschaltet, Passwort eintragen (Shelly Gen2+: Benutzer `admin`).
- Die Karte zeigt jedes Gerät mit Ausgängen (an/aus), Leistung, Energie, WLAN-Signal und Firmware (mit Update-Hinweis);
  im Gerätedialog stehen Leistung, Energie, Spannung und der Leistungsverlauf als Diagramm.
- *Aktionen* im Gerätedialog: Ausgang ein/aus (mit automatischem Zurückschalten) und *Firmware aktualisieren*, wenn
  das Gerät ein Update meldet. Vorsicht bei Steckdosen, an denen Server oder Netzwerktechnik hängen.
- Das Update lädt der Shelly selbst vom Hersteller. díktyo prüft danach, ob die neue Version ankommt; nach 20 Minuten
  ohne neue Version erscheint ein Hinweis (meist kommt das Gerät nicht ins Internet). *Weboberfläche öffnen* (im
  Gerätedialog, in der Topologie und als ↗ auf der Karte) führt direkt zum Gerät.

### devolo Powerline

- Unterstützt sind Adapter, die die **devolo Home Network App** verwaltet (Magic-Serie und neuere dLAN-Modelle).
  Ältere Adapter, die nur das dLAN Cockpit kennen, haben diese Schnittstelle nicht.
- *+ devolo Powerline*, die IP-Adresse **eines** Adapters eintragen – am besten den am Router. Die übrigen Adapter des
  Powerline-Netzes findet díktyo selbst. Ein in der App gesetztes **Gerätepasswort** eintragen, sonst leer lassen.
- díktyo sollte im selben Netz wie die Adapter liegen: sie melden ihre Schnittstelle per mDNS (Port 5353), das leiten
  Router meist nicht weiter.
- Die Karte zeigt alle Adapter mit Modell, IP und Firmware (Update-Hinweis, einmal am Tag geprüft), wie viele Geräte an
  ihrer LAN-Buchse bzw. im WLAN hängen und die **Datenraten zwischen den Adaptern** (beide Richtungen, als Messwerte
  gespeichert).
- Die Adapter werden als Typ *Powerline* angelegt und mit der Verbindungsart **Powerline** verbunden; der Adapter am
  Router ist die Wurzel und hängt am Router. Geräte an den anderen Adaptern hängen an „ihrem“ Adapter, WLAN-Geräte per
  WLAN. Von Hand gesetzte Verbindungen bleiben unangetastet.
- díktyo liest nur; Pairing, LED, WLAN-Einstellungen und Firmware-Update bleiben in der devolo-App.

### Docker

Den Docker-Socket nie direkt freigeben, sondern auf dem Docker-Host einen **Socket-Proxy** starten, der nur das Nötige
erlaubt – die `docker-compose.yml` dafür steht im Einrichtungsdialog (lesen: `CONTAINERS`, `INFO`, `VERSION`,
`NETWORKS`; für Aktionen zusätzlich `POST`, `ALLOW_START`, `ALLOW_STOP`, `ALLOW_RESTARTS`). Port 2375 nur im Heimnetz
erreichbar lassen. Container erscheinen als virtuelle Geräte am Docker-Host (Image als Modell, laufend = online);
Starten, Stoppen und Neustarten über *Aktionen*. díktyo stoppt weder sich selbst noch den Socket-Proxy.

**Hinweis:** OPNsense, OpenWrt, Docker, devolo, ONVIF-Kameras, EdgeRouter, Synology Router, ESXi, XCP-ng, Speedport, Vodafone Station, TP-Link und die Netgear-Zusatzwerte sind nach der Dokumentation gebaut und gegen
nachgebildete Geräte getestet, noch nicht an echter Hardware.

### Portfreigaben und UPnP

Der Reiter **Portfreigaben** zeigt, was der Router aus dem Internet an Geräte im Heimnetz weiterleitet – Freigaben, die
du eingerichtet hast, und solche, die Geräte per **UPnP** selbst angelegt haben (Spielkonsolen, Torrent-Programme,
Kameras …). díktyo liest nur, am Router ändert sich nichts.

| Quelle | Was | Hinweis |
|---|---|---|
| FRITZ!Box | Freigaben je Gerät, von Geräten per UPnP/PCP geöffnete Ports und Exposed Host aus der **Weboberfläche** (*Internet → Freigaben*), dazu die TR-064-Tabelle | nur mit Benutzer und Passwort. Seit FRITZ!OS 7 stehen die Freigaben je Gerät nicht mehr in der TR-064-Tabelle (die ist dann meist leer); díktyo meldet sich dafür alle **15 Minuten** an der Weboberfläche an – bei Kabel in derselben Anmeldung wie für die Leitungswerte. Abschaltbar in der Integration („Portfreigaben aus der Weboberfläche“). TR-064-Tabelle alle 5 Minuten. IPv6- und MyFRITZ!-Freigaben fehlen. |
| ASUS | Portweiterleitungen (*WAN → Virtueller Server*) und die UPnP-Liste | UPnP-Liste alle 5 Minuten, nur wenn UPnP eingeschaltet ist |
| OpenWrt | Portweiterleitungen (*Firewall → Port Forwards*, DNAT) und UPnP (luci-app-upnp) | die ACL braucht Lesezugriff auf `firewall` und `luci.upnp` (Beispiel oben) |
| MikroTik | `/ip firewall nat`-Regeln mit `action=dst-nat`; von UPnP angelegte sind dynamisch | RouterOS-API oder REST, nicht über SNMP |
| OPNsense | Destination NAT | erst ab OPNsense 25.7 (vorher gibt es dafür keine API) |
| UniFi | Portweiterleitungen der Network-App (klassische API) | antwortet die Konsole nicht, versucht díktyo es am nächsten Tag wieder |

- Die Tabelle nennt Protokoll, externen Port, das **Gerät hinter der Ziel-IP** (Klick öffnet es), internen Port,
  Beschreibung, Quelle und erlaubte Absender, falls eingeschränkt. Abgeschaltete Freigaben sind grau, bei UPnP steht
  die Restlaufzeit dabei.
- **Riskante Dienste** auf dem externen Port (SSH, Telnet, RDP, SMB, VNC, Datenbanken, Proxmox, Home Assistant …)
  sind rot markiert – nicht zwingend falsch, aber eine Prüfung wert.
- **Neue Freigaben** – auch wenn eine bestehende plötzlich auf ein anderes Gerät oder einen anderen Port zeigt –
  stehen oben, sind markiert und erscheinen unter *Braucht Aufmerksamkeit*, bis du sie mit *bekannt* bestätigst.
  Dazu gibt es die Benachrichtigung *Neue Portfreigabe*. Beim ersten Abruf gilt alles Vorhandene als bekannt.
- Je Freigabe eine **Notiz** („Nextcloud – bewusst offen“); *CSV speichern* exportiert die Liste mit Notizen.
- Im **Gerätedialog** steht oben „Aus dem Internet erreichbar“, wenn Freigaben auf das Gerät zeigen.
- Kann eine Quelle ihre Liste nicht lesen (fehlendes Benutzerrecht, Box ohne diese TR-064-Abfrage), steht der Grund oben im
  Reiter. Nach dem Ändern der Rechte dauert es bis zu 5 Minuten, bis díktyo es erneut versucht.

### Weltkarte (VPN, Gegenstellen, Zugriffe auf díktyo)

Der Reiter **Weltkarte** zeigt, wo die Verbindungen deines Netzes liegen – als Punktkarte mit leuchtenden Punkten und
ruhig animierten Bögen von deinem Standort aus. Damit Lüfter und Grafikkarte nicht hochdrehen, bewegen sich nur die 20 Orte
mit den meisten Einträgen; die Punktkarte steht als eigene Ebene still, und die Animation hält an, solange die Karte nicht
zu sehen ist (anderer Browser-Tab, weggescrollt). Der Schalter **Animation** in der Legende schaltet sie ganz ab (wird im
Browser gemerkt); bei „Bewegung reduzieren“ im Betriebssystem ist sie immer aus.

- **VPN-Teilnehmer** (türkis) aus der VPN-Integration (Tailscale, Headscale, ZeroTier). Der Ort kommt aus der öffentlichen
  Adresse des Geräts (Tailscale-API: `clientConnectivity.endpoints`, per SSH: die direkte Verbindung). Ist keine bekannt,
  steht der Punkt ungefähr beim genutzten Tailscale-Relay (z. B. Frankfurt) und hat einen gestrichelten Rand.
- **Gegenstellen im Internet** (violett): mit welchen Servern deine Geräte reden, z. B. Alexa mit Amazon-Rechenzentren
  oder der Fernseher mit Netflix – mit Gerätename („von Echo Küche“), Zahl der Verbindungen, Ziel-Ports und (MikroTik,
  ntopng) Datenmenge. Verbindungen, die **aus dem Internet herein** kommen (über eine Portfreigabe), sind markiert, ihr
  Bogen läuft zu dir. Quellen:
  - **MikroTik** oder **OPNsense**: in der Integration *Verbindungen für die Weltkarte lesen* auf „ja“ stellen. díktyo
    liest dann höchstens alle 5 Minuten die Verbindungstabelle (MikroTik: *IP → Firewall → Connections*, Benutzergruppe
    mit Recht *read*, Connection-Tracking eingeschaltet; OPNsense: Recht *Diagnostics: Show States*). Ist sie nicht
    lesbar, bleibt die letzte Liste stehen und der Grund steht unter der Karte.
  - **ntopng**, wenn es den Internetverkehr sieht.

  FRITZ!Box, ASUS und andere Heimrouter geben ihre Verbindungstabelle nicht heraus.
- **Zugriffe auf díktyo** (orange, nur für Administratoren): wer díktyo über MCP, API-Token, Browser oder die Anmeldung
  anspricht, zusammengefasst je Absender-Adresse und Programm (keine Pfade, keine Inhalte, 30 Tage). Fehlgeschlagene
  Anmeldungen und abgewiesene Token sind **rot**. Die Zählung lässt sich unten im Reiter ausschalten bzw. leeren.

Ein Klick auf einen Punkt oder ein Land zeigt die Einträge mit Netzbetreiber (z. B. „Anthropic, PBC“, „Amazon.com“),
Ort und Zugriffen. Den **eigenen Standort** nimmt díktyo aus der Internet-Adresse der FRITZ!Box – bei DS-Lite (häufig bei Kabel, keine
eigene IPv4) aus ihrer IPv6-Adresse; ohne FRITZ!Box wählst du das Land unter der Karte.

**Woher die Orte kommen:** aus einer **GeoIP-Datei** auf deinem Server – díktyo fragt dafür keinen Online-Dienst. Es
nutzt die neueste Datei aus `data/geoip/`, `/usr/share/GeoIP/` oder `/var/lib/GeoIP/` (Format `.mmdb`, z. B. MaxMind
GeoLite2 oder DB-IP Lite). Fehlt sie, lädt ein Administrator sie im Reiter mit einem Klick von DB-IP (Länder ca. 8 MB,
Netzbetreiber ca. 10 MB, Lizenz CC BY 4.0; einmal im Monat neu laden hält sie aktuell). Ohne Datei bleiben nur
ungefähre Orte (Tailscale-Relay, Länderkürzel von ntopng oder Cloudflare).

**Claude, Alexa & Co.:** Claude Code oder Claude Desktop auf deinem Rechner sprechen díktyo aus deinem eigenen Netz an –
das zählt als „eigenes Netz“, nicht als USA. Aus den USA kommen Anfragen nur, wenn ein Dienst im Internet díktyo direkt
aufruft (z. B. ein Connector in claude.ai über einen Tunnel). Alexa und andere Geräte bauen Verbindungen *nach außen*
auf; die erscheinen als Gegenstellen, sobald MikroTik/OPNsense die Verbindungstabelle liefern oder ntopng den
Internetverkehr sieht. Steht díktyo hinter einem Reverse-Proxy
oder Cloudflare-Tunnel, wertet es `X-Forwarded-For`, `X-Real-IP` bzw. `CF-Connecting-IP` aus – aber nur, wenn der Proxy
selbst im eigenen Netz steht.

### Sicherheits-Check

Der Reiter **Sicherheit** bewertet das Netz mit einer **Punktzahl von 0 bis 100** – aus dem, was díktyo ohnehin weiß
(Netzscan, Dienste-Scan, Integrationen, Portfreigaben). díktyo ändert dabei nichts an den Geräten.

| Prüfung | Was zählt als Befund | Stufe |
|---|---|---|
| Aus dem Internet erreichbar | Portfreigabe auf SSH, Telnet, RDP, SMB, VNC, Datenbanken, Proxmox, Home Assistant …; UPnP-Freigaben | hoch; UPnP niedrig |
| Riskante Dienste im Heimnetz | offene Ports aus Netzscan bzw. Dienste-Scan: Telnet, Docker-API ohne TLS (hoch), FTP, Redis, MongoDB u. Ä. (mittel), SMB auf IoT-Geräten, Druckern und unbekannten Geräten (mittel), RDP/VNC (niedrig) | hoch bis niedrig |
| Firmware | ein Gerät meldet über seine Integration ein Firmware-Update | mittel |
| Netztrennung | IoT-Geräte (Steckdosen, Lampen, Sensoren, Lautsprecher, TV …) im selben Netz wie PCs, NAS und Server – mit Kameras oder Türklingeln hoch | mittel/hoch |
| Gastnetz | ASUS: Gastnetz mit „Zugriff auf Intranet“ (der FRITZ!Box-Gastzugang ist immer getrennt) | hoch |
| Unbekannte Geräte | bestätigte Geräte ohne Gerätetyp; Geräte, die seit über 7 Tagen unbearbeitet im Posteingang stehen | niedrig |
| Zugänge zu díktyo | Mitglieder mit Schreibrechten ohne zweiten Faktor (niedrig); offene Selbstregistrierung (mittel) | niedrig/mittel |

- **Punktzahl:** Jeder offene Befund kostet Punkte (hoch 15, mittel 7, niedrig 3), je Prüfung höchstens 30. Ab 90 *sehr gut*,
  ab 75 *gut*, ab 50 *mittel*, darunter *schwach*.
- **Netztrennung:** díktyo erkennt ein IoT-, Kamera- oder Gastnetz am **Namen des Subnetzes oder VLANs** im IPAM (z. B. „IoT“,
  „Smart Home“, „Kameras“, „Gast“). Geräte in einem solchen Netz zählen nicht; ohne angelegtes Subnetz gilt das /24 der IP.
- **Nicht prüfbar:** Fehlen die Daten (kein Netzscan, keine Integration mit Firmware-Ständen oder Portfreigaben), steht die
  Prüfung als *nicht prüfbar* mit Grund da und kostet keine Punkte.
- **Quittieren:** Was bewusst so ist (z. B. „SSH nur mit Schlüssel“), mit *Bewusst so – quittieren* und einer Notiz
  bestätigen. Quittierte Befunde zählen nicht mehr und stehen unter *Quittiert*; *wieder einblenden* nimmt das zurück.
  Quittieren braucht die Rolle *Bearbeiten*.
- **Verlauf:** Der Hintergrunddienst prüft **stündlich** und speichert die Punktzahl je Tag – unabhängig von der Aufbewahrung
  der Messwerte. Neue Befunde der Stufe hoch oder mittel lösen die Benachrichtigung *Sicherheits-Check* aus (einmal je Befund,
  beim ersten Lauf nicht). Wichtige Befunde erscheinen auch in der Übersicht unter *Braucht Aufmerksamkeit*.
- **PDF:** *PDF* erstellt einen Bericht mit Punktzahl, Verlauf, Prüfungen, Befunden und den quittierten Punkten samt Notiz.
- Die Punktzahl steht auch in `/api/profiles/<id>/stats` (`security_score`) und im MCP-Werkzeug `security_check`.
- **Warnungen aus ntopng:** Ist eine ntopng-Integration eingerichtet, zeigt der Reiter darunter die Warnungen der letzten
  24 Stunden **je Art zusammengefasst**: Stufe, Anzahl, betroffene Geräte (Klick öffnet den Gerätedialog; Adressen ohne
  Gerät in díktyo stehen grau daneben), Gegenstellen mit Land und wann zuletzt. Sie zählen **nicht** zur Punktzahl – viele
  sind harmlos (lange DNS-Namen von Smart-TVs oder Alexa). Was ntopng meldet, stellst du in ntopng unter *Checks* ein.
  Auch das MCP-Werkzeug `security_check` liefert sie (`traffic_alerts`); per API: `/api/profiles/<id>/ntopng/alerts`.

## 5. Überwachung und Ereignisse

- *Integrationen → Online-Überwachung:* alle bestätigten Geräte werden alle 30 s, 1 min oder 5 min gepingt. Antwortet
  ein Gerät nicht, prüft díktyo einen bekannten offenen Port (sonst 80) und pingt noch einmal mit mehr Geduld. Ein
  Gerät, das online war, gilt erst nach **zwei Runden ohne Antwort** als offline – WLAN-Geräte im Stromsparmodus
  (z. B. Shellys) verschlucken gern einen einzelnen Ping. Hat eine andere Quelle (FRITZ!Box, Router, SNMP, Scan) das
  Gerät kürzlich gesehen (mindestens 10 Minuten, bei längerem Abfrageintervall 2,5 Intervalle), bleibt es online, auch
  wenn der Ping nicht durchkommt (z. B. Switch hinter NAT oder mit ICMP-Filter). Der *Schnell-Ping* prüft Geräte, die
  online waren und in der Lastspitze nicht antworten, danach einzeln mit mehr Geduld nach.
- **Verbindungen aus mehreren Integrationen:** Die genauere Angabe gewinnt – „läuft auf Host“ (Proxmox, Docker) oder ein
  bestimmter Switch-Port vor „WLAN am Access Point“ vor „irgendwo im LAN des Routers“. Erst wenn die genauere Quelle
  eine Verbindung 30 Minuten lang nicht mehr bestätigt, darf eine ungenauere sie ändern. Von Hand gesetzte Verbindungen
  haben immer Vorrang.
- Statuswechsel und neue Geräte erscheinen unter *Letzte Ereignisse* und gehen – falls eingerichtet – an Home Assistant.
- Messwerte (WAN- und Port-Traffic) werden 2 Tage aufbewahrt, einstellbar bis 14 (*Einstellungen → Erkennung*).

### Erreichbarkeit und Firmware

- Die Online-Überwachung misst bei jedem Ping auch die **Antwortzeit**. Im Gerätedialog unter *Erreichbarkeit &
  Firmware*: Verfügbarkeit über 24 Stunden, 7 und 30 Tage mit Zahl der Ausfälle und dem längsten Ausfall, mittlere
  Antwortzeit und ein Diagramm (2 h bis 7 Tage). Gezählt wird nur der Zeitraum, in dem díktyo das Gerät überwacht.
- **Firmware-Hinweise** liefern die Integrationen: FRITZ!Box (die Box prüft selbst, díktyo liest das Ergebnis), ASUS,
  MikroTik (RouterOS und RouterBOOT, Prüfung höchstens alle 12 Stunden), UniFi und Omada je Gerät, Proxmox als Zahl der
  ausstehenden Paket-Updates. Geräte mit Update sind in der Topologie mit ⬆ markiert; neue Updates können per Home
  Assistant gemeldet werden; ein Versionswechsel steht im Verlauf.
- *Integrationen → Erreichbarkeit & Firmware* zeigt alles auf einen Blick – Geräte mit Problemen zuerst.

#### Verfügbarkeitsbericht (PDF)

Oben rechts in *Integrationen → Erreichbarkeit & Firmware* den Monat wählen und **Bericht (PDF)** klicken. Der Bericht
enthält für die Infrastruktur (Router, Modem, Firewall, Switches, Access Points, Mesh, Repeater, Powerline, Hypervisor,
Server, NAS) und die Geräte auf der **Wachliste**:

- Zusammenfassung: mittlere Verfügbarkeit der Infrastruktur, Zahl der Ausfälle, Ausfallzeit, längster Ausfall, Gerät mit
  der niedrigsten Verfügbarkeit,
- Ausfallzeit je Tag als Balkendiagramm,
- je Gerät Verfügbarkeit, Ausfälle, Ausfallzeit, längster Ausfall, mittlere und höchste Antwortzeit,
- die Liste der Ausfälle mit Beginn, Ende und Dauer (bei sehr vielen die 80 längsten),
- die Internet-Speedtests des Monats (Mittel, Minimum, Maximum und Verlauf).

Der laufende Monat steht als „bisher“ zur Wahl. Die Online/Offline-Wechsel bewahrt díktyo 90 Tage auf, deshalb gibt es
Berichte für die letzten Monate. Die Antwortzeiten fasst díktyo stündlich zu Tageswerten zusammen; die gibt es ab
Version 0.50 (für frühere Tage steht im Bericht „–“).

**Per E-Mail:** Unter *Benachrichtigungen* bei *E-Mail* das Häkchen **Verfügbarkeitsbericht (PDF) am Monatsersten
mitschicken** setzen – dann kommt am Monatsersten der Bericht des Vormonats als PDF-Anhang an die eingetragenen
Empfänger. Der erste Bericht betrifft den Monat, in dem das Häkchen gesetzt wurde. Voraussetzung ist der eingerichtete
E-Mail-Versand.

### Dienst-Prüfungen (HTTP, HTTPS, TCP)

Der Ping sagt nur, dass ein Gerät antwortet – nicht, ob die Weboberfläche des NAS, Home Assistant oder der SSH-Dienst
läuft. Dafür gibt es im Gerätedialog den Abschnitt **Dienst-Prüfungen**:

- *Prüfung anlegen …* oder einer der Vorschläge (aus den beim Scan gesehenen offenen Ports, z. B. „+ HTTPS 443“).
- **HTTP/HTTPS:** Port, Pfad, *erwarteter Status* (Standard 200–399; z. B. „200-399,401“, wenn die Seite eine Anmeldung
  verlangt) und optional ein **Suchwort**, das in der Antwort vorkommen muss. Bei HTTPS liest díktyo immer das
  **Ablaufdatum des Zertifikats**; „Zertifikat streng prüfen“ verlangt zusätzlich eine gültige Kette (bei selbst
  signierten Zertifikaten, wie sie NAS und Router meist haben, aus lassen).
- **TCP-Port:** nur, ob der Port eine Verbindung annimmt (SSH, Datenbank, MQTT …).
- Geprüft wird die aktuelle IP des Geräts; für Zertifikate mit Namen kann stattdessen ein **Hostname** eingetragen
  werden. Intervall 30 s bis 15 min.
- Als **gestört** gilt eine Prüfung nach zwei Fehlschlägen hintereinander. Benachrichtigungen: *Dienst-Prüfung gestört*
  (nicht zusätzlich, wenn das ganze Gerät offline ist), *wieder in Ordnung* und *TLS-Zertifikat läuft bald ab* (14 Tage
  vorher, einmal je Zertifikat).
- Alle Prüfungen des Profils stehen unter *Integrationen → Dienst-Prüfungen* (gestörte zuerst), gestörte und bald
  ablaufende Zertifikate auch in der Übersicht unter *Braucht Aufmerksamkeit*. Prometheus: `diktyo_check_up`,
  `diktyo_check_response_milliseconds`, `diktyo_cert_expiry_days`. Die Prüfungen sind Teil der Sicherung.

### Anmeldung über OIDC (Authentik, Keycloak, Logto …)

Unter *Einstellungen → Anmeldung über OIDC (SSO)* (nur Administratoren) lässt sich ein eigener Identity Provider
anbinden. Auf der Anmeldeseite erscheint dann **Anmelden mit …**; die Anmeldung mit Passwort bleibt daneben möglich.

1. Beim Anbieter eine Anwendung/einen Client anlegen und die angezeigte **Redirect-URI** eintragen
   (`…/api/auth/oidc/callback`). Läuft díktyo hinter einem Reverse-Proxy oder mit HTTPS, zuerst unter
   *E-Mail-Versand* die **Adresse der Weboberfläche** eintragen – daraus entsteht die Redirect-URI.
   - **Authentik:** Anwendung mit Provider „OAuth2/OpenID“ (vertraulich). Issuer:
     `https://<host>/application/o/<slug>/`. Gruppen kommen im Claim `groups`.
   - **Keycloak:** Client „OpenID Connect“, *Client authentication* an, *Standard flow*. Issuer:
     `https://<host>/realms/<realm>`. Für Gruppen einen Mapper „Group Membership“ (Claim `groups`, ohne vollen Pfad).
   - **Logto:** Anwendung „Traditional Web“. Issuer: `https://<host>/oidc`. Für Rollen den Scope `roles` ergänzen und
     als Gruppen-Claim `roles` eintragen.
2. In díktyo **Aussteller (Issuer-URL)**, **Client-ID** und **Client-Secret** eintragen, *Verbindung testen*,
   *Eingeschaltet* ankreuzen und speichern. Am besten in einem privaten Fenster *Anmelden mit …* ausprobieren.
3. **Konten:** Beim ersten Anmelden wird ein bestehendes díktyo-Konto mit gleicher E-Mail-Adresse verknüpft – nur wenn
   der Anbieter die Adresse als bestätigt meldet (sonst ließe sich mit einer fremden, unbestätigten Adresse ein Konto
   übernehmen). Weicht die Adresse ab, verknüpft man unter *Mein Konto* mit **Mit … verknüpfen**.
   *Konten automatisch anlegen* gibt jedem, der sich beim Anbieter anmelden darf, ein díktyo-Konto (ohne Profile, bis
   jemand sie teilt). Optional: nur Mitglieder einer Gruppe zulassen, und Mitglieder einer Admin-Gruppe werden
   Administratoren (díktyo entzieht die Rolle nie automatisch).

Den zweiten Faktor übernimmt bei dieser Anmeldung der Anbieter – der Code aus der Authenticator-App von díktyo wird
dann nicht abgefragt. *Abmelden* meldet nur bei díktyo ab, nicht beim Anbieter. Geprüft werden PKCE, state, nonce
und die Signatur des ID-Tokens (RS…, PS…, ES… – Logto nutzt ES384 – und HS… mit dem Client-Secret).

### Prometheus und Grafana

*Integrationen → Prometheus / Grafana* stellt die Messwerte des Profils für **Prometheus** bereit; **Grafana** zeigt
sie mit einem fertigen Dashboard an.

1. **Token erzeugen** (nur Besitzer des Profils). Es wird nur einmal angezeigt und gilt nur für dieses Profil und nur
   zum Lesen der Messwerte; díktyo speichert lediglich einen Hash. *Neues Token* macht das alte ungültig,
   *Ausschalten* löscht es.
2. Den angezeigten **Eintrag für prometheus.yml** kopieren (Adresse, Pfad und Token sind schon eingesetzt) und in die
   `scrape_configs` deiner Prometheus-Konfiguration übernehmen, Prometheus neu laden. Prometheus muss díktyo unter der
   angezeigten Adresse erreichen können (bei Docker/LXC die Adresse im Heimnetz, nicht `localhost`).
3. **Grafana-Dashboard herunterladen** und in Grafana unter *Dashboards → Neu → Importieren* hochladen, dabei die
   Prometheus-Datenquelle wählen.

Im Kasten steht, wann Prometheus zuletzt abgefragt hat. Bereitgestellt werden (Präfix `diktyo_`): Geräte gesamt/online/
offline und je Gerät erreichbar (`device_up`), Antwortzeit, Verfügbarkeit 24 h (Infrastruktur), Leistung, Firmware-
Updates, WAN-Traffic, Traffic je Switch-Port (mit angeschlossenem Gerät) und Schnittstelle, DNS-Anfragen/Blockierte,
letzter Speedtest, Zustand der Integrationen, Wachliste, offene VLAN-Umstellungen, Posteingang. díktyo liefert jeweils
den aktuellen Stand – den Verlauf speichert Prometheus.

### Benachrichtigungen (E-Mail, ntfy, Webhook)

*Einstellungen → Profil-Einstellungen → Benachrichtigungen* meldet Ereignisse des Profils per **E-Mail** (über den E-Mail-Versand unter
*Einstellungen*), **ntfy** (Push aufs Handy) und/oder **Webhook** – unabhängig von Home Assistant.

1. ntfy: die App installieren (Android/iOS) und ein **Thema** abonnieren, z. B. `diktyo-k7x2q9` – bei ntfy.sh kann jeder
   ein Thema lesen, der den Namen kennt, also einen schwer erratbaren Namen wählen oder einen eigenen ntfy-Server
   nutzen (dann Server-Adresse und ggf. Zugangstoken eintragen).
2. In díktyo ntfy, E-Mail und/oder Webhook einschalten (Empfänger leer = Besitzer des Profils), die gewünschten Ereignisse
   ankreuzen, *Testnachricht senden*, *Speichern*.

**Webhook:** díktyo schickt jede (gebündelte) Meldung als JSON per `POST` an die eingetragene Adresse – z. B. an Home
Assistant (Automation mit Auslöser *Webhook*, Adresse `http://<home-assistant>:8123/api/webhook/<id>`), n8n oder Node-RED:

```json
{"source": "diktyo", "version": "0.49.0", "profile": {"id": 1, "name": "Zuhause"},
 "title": "díktyo · Zuhause: IP-Konflikt: 192.168.1.40 – Drucker (…) ↔ Laptop (…)", "text": "…", "priority": 5,
 "events": [{"id": 812, "ts": "2026-11-30T20:14:03+01:00", "kind": "ip_conflict", "device_id": 7,
             "message": "IP-Konflikt: 192.168.1.40 – Drucker (…) ↔ Laptop (…)", "data": {"ip": "192.168.1.40", "who": "…", "live": true}}]}
```

Die Kopfzeile `X-Diktyo-Event` nennt die Ereignisarten. Mit einem **Geheimnis** trägt jede Nachricht zusätzlich
`X-Diktyo-Signature: sha256=<HMAC-SHA256 des Inhalts>` (wie bei GitHub) – so kann der Empfänger prüfen, dass sie von díktyo
kommt. Die Testnachricht hat `"test": true` und keine Ereignisse.

| Ereignis | Wann |
|---|---|
| Gerät offline / wieder online | nach der Online-Überwachung (zwei Runden ohne Antwort); wahlweise nur Infrastruktur |
| Neues Gerät, Quarantäne | wenn der Scan oder eine Integration ein unbekanntes Gerät findet |
| Firmware-Update | wenn eine Integration ein Update meldet |
| Zurückschalten / Zeitplan fehlgeschlagen | bei Schaltaktionen |
| VPN: Schlüssel eines Teilnehmers läuft ab | Tailscale/Headscale: der Schlüssel eines Geräts läuft in höchstens 14 Tagen ab |
| VPN-Standort | eine überwachte Standort-Verbindung ist 5 Minuten getrennt oder 30 Minuten nur über ein Relay verbunden – und wieder, wenn sie sich erholt |
| NAS: Volume, Laufwerk oder Warnung | ein neues Problem eines NAS (Synology, QNAP, TrueNAS, Unraid): Volume beschädigt oder fast voll, Laufwerk mit Fehler oder heiß, Warnung des NAS |
| Drucker: Toner/Tinte knapp | ein Verbrauchsmaterial eines Druckers (Integration *Drucker*) ist auf 10 % oder darunter gesunken |
| USV: Stromausfall, Akku schwach, Strom zurück | die USV (Integration *USV (NUT)*) läuft auf Akku, der Akku ist schwach, oder der Strom ist zurück |
| Regel ausgelöst | eine Regel hat eine Aktion ausgeführt (mit Ergebnis), z. B. PoE neu gestartet, weil die Kamera offline war |
| Internet langsam | Speedtest unter der Hälfte der Leitung (laut FRITZ!Box) |
| Konfigurations-Backup fehlgeschlagen | beim automatischen Backup |
| Integration gestört | wenn eine Integration seit 15 Minuten nicht mehr antwortet (einmal, bis sie wieder klappt) |
| Leitung verschlechtert | ein neuer Hinweis zu den DSL-/Kabelwerten der FRITZ!Box (einmal je Hinweisart, bis er verschwunden ist) |
| Neue Portfreigabe | ein Router meldet eine neue Portfreigabe oder UPnP-Weiterleitung (siehe *Portfreigaben und UPnP*) |
| Sicherheits-Check | ein neuer Befund der Stufe hoch oder mittel (siehe *Sicherheits-Check*) |
| Wachliste | ein beobachtetes System fällt aus oder wechselt IP, MAC, Name oder Anschluss (siehe *Übersicht*) |
| Dienst-Prüfung gestört / wieder in Ordnung | eine HTTP-/HTTPS-/TCP-Prüfung schlägt zweimal hintereinander fehl bzw. klappt wieder (siehe *Dienst-Prüfungen*) |
| Verbindungsqualität verschlechtert | drei Messrunden hintereinander viel Paketverlust oder deutlich höhere Antwortzeit zu einem festen Ziel (siehe *Verbindungsqualität*) |
| TLS-Zertifikat läuft bald ab | das Zertifikat einer HTTPS-Prüfung läuft in höchstens 14 Tagen ab |
| IP-Konflikt / Doppelte MAC-Adresse | zwei Geräte benutzen gerade dieselbe IP, eine MAC ist gleichzeitig mit mehreren IPs aktiv, oder eine IP/MAC ist bei zwei Geräten eingetragen (siehe *Doppelte IP- und MAC-Adressen*) |

Mehrere Ereignisse werden höchstens einmal pro Minute zu einer Nachricht gebündelt. Beim Einschalten zählen nur neue
Ereignisse, nicht die bisherigen.

### Doppelte IP- und MAC-Adressen

díktyo merkt sich bei jedem Netzscan und jeder Abfrage einer Router-Integration (FRITZ!Box, ASUS, UniFi, Omada, OpenWrt …),
welche IP gerade zu welcher MAC-Adresse gehört, und schlägt Alarm:

- **IP-Konflikt im Netz:** Zwei Geräte (verschiedene MACs) benutzen **gleichzeitig** dieselbe IP – typisch bei einer
  statisch eingestellten Adresse, die der DHCP-Server auch vergibt. Ein normaler DHCP-Wechsel (das alte Gerät ist weg, ein
  neues bekommt die Adresse) ist kein Konflikt. MACs von Repeatern, Mesh-Knoten, Access Points und Powerline-Adaptern
  zählen nicht, weil sie oft stellvertretend für Geräte dahinter antworten.
- **Doppelte MAC im Netz:** Eine MAC ist gleichzeitig mit mehreren IPs im selben Netz aktiv – z. B. eine geklonte VM. Bei
  Routern, Servern, Hypervisoren und NAS wird das nicht gemeldet (die haben oft absichtlich mehrere Adressen).
- **Doppelt eingetragen:** Zwei Geräte in díktyo haben dieselbe IP oder MAC.

Konflikte stehen im Reiter **IPAM** unter *Hinweise* und in der Übersicht unter *Braucht Aufmerksamkeit*; dazu kommen die
Benachrichtigungen *IP-Konflikt* bzw. *Doppelte MAC-Adresse* (einmal je Konflikt; erneut erst, wenn er einen Tag lang weg
war). Was bewusst so ist, im IPAM mit *gelesen* quittieren. „Gleichzeitig“ heißt: beide Zuordnungen in den letzten
15 Minuten gesehen, mit überlappenden Zeiträumen; die Beobachtungen werden nach zwei Tagen gelöscht.

### Geschwindigkeit messen

- **Internet:** *Jetzt messen* in der Übersicht (oder *Integrationen → Speedtest*) misst Ping, Jitter, Download und
  Upload des díktyo-Rechners gegen `speed.cloudflare.com`: mehrere parallele Verbindungen für einige Sekunden je
  Richtung, höchstens 600 MB herunter und 150 MB hoch je Messung. Unter *Automatisch messen* lässt sich alle 3, 6, 12
  oder 24 Stunden messen (voreingestellt: aus). Der Verlauf bleibt zwei Jahre, die Übersicht zeigt ihn als Diagramm
  und meldet unter *Braucht Aufmerksamkeit*, wenn der Download unter die Hälfte der Leitung fällt, die die FRITZ!Box
  meldet. Gemessen wird díktyos Weg ins Internet – steht díktyo hinter einem weiteren Router (z. B. ASUS hinter der
  FRITZ!Box), zählt dessen Anbindung mit.
- **Bufferbloat:** Während Download und Upload misst díktyo laufend die Antwortzeit über eine eigene Verbindung. Steigt
  sie unter Last stark an, puffert ein Gerät auf dem Weg (meist der Router) zu viel – Videotelefonate und Spiele ruckeln,
  sobald jemand etwas herunterlädt. Angezeigt werden die Antwortzeit unter Last (Download/Upload) und eine Note nach dem
  stärksten Anstieg: A+ (< 5 ms), A (< 30 ms), B (< 60 ms), C (< 200 ms), D (< 400 ms), sonst F. Abhilfe schafft meist
  SQM/Smart Queue (z. B. OpenWrt „SQM QoS“, OPNsense „Shaper“, UniFi „Smart Queues“).
- **iperf3 zu einem Gerät:** im Gerätedialog *Durchsatz messen (iperf3)*. Auf dem Gerät muss ein iperf3-Server laufen
  (`iperf3 -s`, Port 5201; z. B. NAS, Proxmox-Host, Linux-Rechner). díktyo misst in beide Richtungen und führt den
  Verlauf je Gerät. Der Installer bringt den iperf3-Client mit (ab 0.19; er läuft nicht als Server).

### Verbindungsqualität (Latenz, Paketverlust, Traceroute)

*Integrationen → Verbindungsqualität* misst dauerhaft vom díktyo-Rechner aus **Antwortzeit, Jitter und Paketverlust** zu
festen Zielen – je Runde 10 Pings im Abstand von 0,2 s, alle 60 Sekunden (einstellbar: 30 s bis 5 min).

- **Ziele:** Vorgabe sind der Router (aus den Integrationen bzw. das Gateway des díktyo-Rechners), `1.1.1.1` (Cloudflare)
  und der DNS-Server des díktyo-Rechners. *Ziele …* ändert die Liste (eine Zeile je Ziel: `Name = IP oder Hostname`,
  höchstens 8) oder schaltet die Dauermessung aus. So lässt sich auseinanderhalten, ob es im Heimnetz (Router), an der
  Leitung (1.1.1.1) oder beim DNS hakt.
- Die Tafel zeigt den letzten Wert, Mittel, 95-%-Wert und Höchstwert der Antwortzeit sowie den mittleren Verlust, dazu
  Diagramme über 6 h bis 7 Tage (so lange, wie Messwerte aufbewahrt werden).
- **Meldung:** Drei Runden hintereinander mit mindestens 10 % Verlust oder einer Antwortzeit über dem Dreifachen des
  üblichen Werts (mindestens 50 ms) – dann einmal die Benachrichtigung *Verbindungsqualität verschlechtert* und ein
  Eintrag unter *Braucht Aufmerksamkeit*; nach drei guten Runden ist das Ziel wieder meldebereit.
- **Traceroute:** je Ziel per Knopf oder zu einer beliebigen Adresse über das Eingabefeld. díktyo nutzt `tracepath`
  (installiert der Installer ab 0.54 mit), sonst `traceroute`, sonst Pings mit steigender TTL (dann sind die Zeiten
  Näherungen). Bekannte Geräte des Profils werden an ihrer Station mit Namen angezeigt.
- Prometheus: `diktyo_netq_rtt_milliseconds`, `diktyo_netq_jitter_milliseconds`, `diktyo_netq_loss_ratio`.

## 6. Topologie

- **Internetanbieter:** Ein Klick auf den Internet-Knoten (ganz links bzw. oben) öffnet *Internetanschluss*: Land wählen,
  dann den Anbieter (über 130 Anbieter aus 25 europäischen Ländern, dazu Starlink und *Anderer Anbieter* mit eigenem
  Namen), Anschlussart, die **gebuchte Bandbreite** (Download/Upload laut Vertrag), Tarif und Vertragsende. Der Knoten
  zeigt dann den Anbieter und z. B. „1.000/200 Mbit/s“; der Tooltip vergleicht die Leitung (laut Router) mit dem Vertrag
  in Prozent. Logos der Anbieter liefert díktyo nicht mit (Markenrecht) – stattdessen ein Kürzel in der Markenfarbe. Wer
  das echte Logo möchte, lädt es mit *Eigenes Logo hochladen …* hoch (PNG, JPEG, WebP oder SVG, bis 150 KB); es bleibt in
  der eigenen Datenbank. Die Angaben gelten je Profil – für einen zweiten Standort also im Profil dort.
- Gesamtbaum von links nach rechts mit Port-Namen an den Linien; WLAN-Geräte und VMs sind zu aufklappbaren Gruppen
  zusammengefasst.
- **Gruppieren** (Auswahl in der Werkzeugleiste) legt fest, welche Boxen unter einem Access Point oder Switch entstehen:
  - *Verbindungsart* – wie bisher WLAN-Geräte und VMs/Container;
  - *Eigene Gruppen* – z. B. „IoT“, „Kameras“, „Kinderzimmer“. Anlegen unter *Gruppen …* → *+ Gruppe*: Name, Farbe und
    Geräte ankreuzen (mit Suche). Ein Gerät gehört zu höchstens einer Gruppe; wählt man es in einer anderen Gruppe an,
    wechselt es beim Speichern dorthin;
  - *Standort*, *Tag* (der erste Tag des Geräts) oder *VLAN* – das VLAN kommt vom Switch-Port, an dem das Gerät hängt,
    bei VMs aus dem Proxmox-Tag, sonst aus dem Subnetz seiner IP-Adresse (IPAM). Die Box hat die Farbe des VLANs.

  Geräte ohne passende Angabe landen wie bisher in den WLAN- bzw. VM-Boxen. Unter *Gruppen …* stehen auch die
  Schwellwerte: ab wie vielen WLAN-Geräten, VMs oder Gruppenmitgliedern zusammengefasst wird (0 = nie). Die Einstellung
  gilt für das ganze Profil, auch für PDF und Netzplan-Export. Ein Klick auf eine Box klappt sie auf, das − am Gerät
  wieder zu.
- Doppelklick auf einen Switch oder Router öffnet die **Frontplatte** mit allen Ports. Klick auf einen Port zeigt das
  angeschlossene Gerät mit IP und MAC (mit SNMP auch Link, Traffic und LLDP).
- *Schnell-Ping* prüft alle Geräte sofort.
- Hängen an einem Gerät mehr als 8 Endgeräte (aufgeklappt), stehen sie in mehreren Spalten nebeneinander – die
  Topologie wird breiter statt sehr hoch. An der Internet-Leitung steht der Eingang des Routers (z. B. „Kabel“, „DSL“).
- **Durchsatz** (Knopf in der Werkzeugleiste) zeigt an jeder Verbindung den aktuellen Traffic ↓/↑ aus Sicht des
  angeschlossenen Geräts; die Linie wird mit der Last dicker, der Wert steht kurz vor dem Gerät. Die Einstellung merkt
  sich der Browser. Woher die Werte kommen:

  | Verbindung | Quelle |
  |---|---|
  | Kabel | Ports von Switch (SNMP), MikroTik, OPNsense, OpenWrt, UniFi-/Omada-Switches |
  | je Gerät (auch WLAN) | Live-Rate aus Omada, UniFi, MikroTik (WLAN-Registrierungen, Kid Control), OPNsense (Top Talkers) |
  | VMs und Container | Proxmox (Netzwerkzähler je Gast) |
  | WLAN mit ASUS | Datenmenge der letzten 24 Stunden (Σ) aus dem Traffic Analyzer – ASUS liefert keine Live-Rate je Gerät |

  Zusammengefasste Gruppen zeigen die Summe ihrer Mitglieder, die Maus über dem Wert nennt die Quelle. FRITZ!Box und
  Docker geben keinen Traffic je Gerät heraus. Den aktuellen Wert zeigt auch der Gerätedialog, die Übersicht listet
  unter **Gerade aktiv**, wer gerade Daten schiebt.
- **Internet:** Links steht die Weltkugel, verbunden mit dem Router. Mit FRITZ!Box-Integration zeigt sie, ob die
  Internetverbindung steht (grün animiert bzw. rot), und an der Leitung den aktuellen Traffic ↓/↑ – alle 30 s aktuell.
- **Verschieben:** Geräte und Gruppen lassen sich mit der Maus an eine beliebige Stelle ziehen (in alle Richtungen). díktyo merkt sich die
  Position im Profil (gilt für alle, die das Profil sehen, und für das PDF). *Anordnung zurücksetzen* stellt die
  automatische Anordnung wieder her.
- *Vollbild* vergrößert die Topologie auf den ganzen Bildschirm unter der Kopfzeile; *Normalgröße* oder Esc schaltet zurück.
- **Zeigen** (Filter) blendet nur einen Teil des Netzes ein: *Nur Infrastruktur* (Router, Switches, Access Points,
  Mesh, Server, NAS, Proxmox …), *Nur offline*, einen **Standort** (mit seinen Unter-Standorten), ein **VLAN** (wie beim
  Gruppieren: VLAN des Switch-Ports, VLAN-Tag der VM oder Subnetz der IP), eine **eigene Gruppe** oder einen **Tag**.
  Zur Auswahl stehen nur Werte, die bei Geräten vorkommen. Damit der Baum zusammenhängt, bleibt der Weg nach oben
  (z. B. Access Point, Switch, Router) abgeblendet sichtbar. Mit Filter ordnet díktyo neu an – von Hand verschobene
  Positionen gelten nur ohne Filter, und solange ein Filter aktiv ist, lässt sich nichts verschieben. Der Filter bleibt
  im Browser gespeichert (je Profil); *Filter aufheben* zeigt wieder alles. *Exportieren* bietet dann an, nur den
  gefilterten Ausschnitt als Netzplan auszugeben.
- **Gerät suchen:** Name, IP, MAC oder Hostname eintippen – Treffer werden gelb umrandet, auch Gruppen-Boxen, in denen
  ein passendes Gerät steckt. *Enter* springt zum nächsten Treffer und öffnet ihn in der Seitenleiste.

### Verlauf

Der Reiter **Verlauf** zeigt, was sich wann geändert hat – und wodurch:

- **Geräte:** neu, gelöscht, Name, Typ, Status (Posteingang/bestätigt/ignoriert), Modell, Standort, IP-Adresse, MAC und
  Anschluss (z. B. „XGS1935 · Port 3 → Port 5“). Bei jeder Zeile steht die Quelle: von Hand (mit Konto), Netzscan,
  FRITZ!Box, Switch, MikroTik, Dienste-Scan …
- **Dazu:** online/offline, Schaltaktionen, neue Konfigurationsstände, Quarantäne und neu geöffnete oder geschlossene
  Ports aus dem Dienste-Scan.
- Oben die **Kurzfassung seit gestern** (neu, gelöscht, geändert, IP-Wechsel, Anschlusswechsel, Ausfälle,
  Konfigurationsstände, Port-Änderungen); darunter Zeitraum, Art und Suche.
- **Verlauf speichern** lädt die gerade gefilterten Einträge (Zeitraum, Art, Suche) als CSV-Datei herunter (Excel,
  LibreOffice).
- **Verlauf löschen** (nur Besitzer): wählen, was (Änderungen, Online/Offline, Aktionen, Quarantäne) und welche Einträge
  (alle oder älter als 30/90 Tage/ein Jahr). Der Dialog nennt vorher, was bewusst bleibt, und danach, was noch im
  Verlauf steht:
  - der **letzte Online/Offline-Stand je Gerät** bleibt gespeichert, aber **unsichtbar** – ohne ihn wüsste díktyo nicht,
    seit wann ein Gerät online ist (Verfügbarkeit). Bis 0.69.0 stand er sichtbar im Verlauf, deshalb sah es so aus, als
    würde „alle“ nichts löschen;
  - **Konfigurationsstände** (löschen im Gerätedialog), Aktionen mit noch offenem Zurückschalten, Geräte in aktiver
    Quarantäne und die **Auffälligkeiten** oben (dort bestätigen oder verwerfen).

  Neue Ereignisse erscheinen danach sofort wieder. Achtung: Online/Offline-Einträge sind die Grundlage der
  Verfügbarkeit – vorher am besten speichern. Das Löschen steht im Protokoll.
- Im **Gerätedialog** steht der Verlauf der letzten 30 Tage.
- Wechselt ein Handy nur zwischen WLAN- bzw. Mesh-Zugangspunkten (Roaming), wird das nicht eingetragen.
- Der Verlauf wird ein Jahr aufbewahrt und ist Teil der díktyo-Sicherung.

### Auffälligkeiten

Ganz oben im Reiter **Verlauf** steht die Tafel **Auffälligkeiten**. díktyo lernt dafür, was in deinem Netz normal ist,
und meldet deutliche Abweichungen – ohne KI-Dienst, alles läuft lokal:

- **Ungewöhnliche Messwerte:** Für jede Messreihe (Internet ↓/↑, Switch-Ports, DNS-Anfragen, Latenz und Paketverlust zu
  den festen Zielen, Antwortzeiten der Dienst-Prüfungen, Leistung von Steckdosen, Datenrate je Gerät aus den
  Integrationen) merkt sich díktyo, was zu welcher Stunde üblich ist – je Tagesstunde und, nach etwa drei Wochen, je
  Wochenstunde (Dienstag 3 Uhr ist anders als Samstag 20 Uhr). Alle 15 Minuten vergleicht es die letzte halbe Stunde damit.
  Gemeldet wird nur ein **deutlicher Ausschlag nach oben, zweimal hintereinander**, und nur, wenn auch der Abstand zählt
  (z. B. mindestens 2 Mbit/s oder 20 ms mehr). Beispiel: „FRITZ!Box: Internet ↑ Upload: 48 Mbit/s – üblich um diese
  Zeit 1,6 Mbit/s (bis 7,4 Mbit/s)“. Die Ping-Latenz einzelner Geräte und Füllstände von Laufwerken prüft díktyo nicht
  (schwanken zu stark bzw. ändern sich nur langsam).
- **Gerät zu ungewohnter Zeit:** díktyo lernt aus dem Online/Offline-Verlauf, zu welchen Stunden ein Gerät üblicherweise
  da ist (rückwirkend bis 28 Tage). Ist es zu einer Stunde online, zu der es sonst (fast) nie da ist, kommt eine Meldung –
  ebenso, wenn ein Gerät, das zu dieser Zeit sonst immer da ist, seit über einer Stunde fehlt.
- **Neue offene Ports** auf einem bekannten Gerät (aus dem Dienste-Scan).
- **Anderer DHCP-Fingerabdruck** zu einer bekannten MAC-Adresse (nur mit eingeschalteter passiver DHCP-Erkennung): Meldet
  sich unter der MAC des Laptops plötzlich ein Gerät mit anderem Betriebssystem, kann jemand die MAC übernommen haben.

**Lernphase:** Die ersten Tage meldet díktyo nichts. Messwerte lernt es rückwirkend aus den gespeicherten Werten
(Aufbewahrung der Messwerte, Standard 2 Tage), danach laufend; nach etwa 4–5 Tagen wird verglichen. Oben rechts steht,
wie viele Messreihen und Geräte schon genug gelernt sind. Stunden, in denen eine Auffälligkeit offen war, lernt díktyo
nicht mit – ein dauerhafter Upload wird so nicht von selbst „normal“.

**Bedienung:** *ist normal* lernt den Wert mit (bzw. zählt das Gerät zu dieser Stunde als üblich) und schweigt sechs
Stunden zu dieser Messreihe. *nicht mehr melden* nimmt die Messreihe bzw. das Gerät ganz aus; unter *Nicht geprüft*
lässt es sich wieder aufnehmen. Die **Empfindlichkeit** (niedrig/mittel/hoch) bestimmt, wie weit ein Wert danebenliegen
muss; mit *aktiv* schaltest du alles ab. Offene Auffälligkeiten stehen auch in der **Übersicht**; als Benachrichtigung
gibt es die Art *Auffälligkeit* (E-Mail, ntfy, Webhook, Home Assistant). díktyo ändert dabei nichts im Netz. Was
díktyo nicht sieht, kann es nicht melden: Wohin ein Gerät Verbindungen aufbaut, weiß es nur mit ntopng – eine
Frühwarnung, kein Einbruchserkennungssystem.

### Ansicht B (Hybrid-Ansicht)

Im Reiter **Topologie** schaltet oben *Ansicht* zwischen **A · Baum** (von links nach rechts, wie oben beschrieben) und
**B · Hybrid** um; die Wahl merkt sich der Browser. Alte Links auf `…/topologie-b` öffnen die Ansicht B. Ansicht B zeigt
dasselbe Netz anders, von oben nach unten:

- **Infrastruktur als Graph:** Internet → Router → Switch und Access Points → Hosts (Proxmox usw.). Diese Knoten
  bleiben immer groß und lesbar, mit Name, Modell, IP-Adresse, belegten Ports und Statuspunkt; offline rot umrandet.
- **Endgeräte als Gruppen-Karte:** Was an einem Gerät hängt und selbst keine Infrastruktur ist, steht je Verbindungsart
  in einer Karte („4 WLAN-Geräte“, „3 VMs / Container“, „3 LAN-Geräte“) – mit **einer** Linie statt einer Linie je
  Gerät. Kleine Gruppen (bis 6) sind aufgeklappt als Raster aus Mini-Kacheln (Statuspunkt, Name, IP, Port oder
  Durchsatz), größere zugeklappt mit Zähler und Statuspunkten. **Offline-Geräte stehen zuerst und sind rot umrandet.**
  „+“/„−“ klappt eine Gruppe auf und zu, oben gibt es „Alle Gruppen aufklappen“ und „Alle zuklappen“.
- **Werte an den Linien** stehen in einer kleinen Pille auf der Linie: Port („Port 5“, „LAN 1“, „LAG 2×1G“) und mit
  *Durchsatz* die aktuelle Rate; bei Gruppen die Summe. Linienfarben und -muster sind dieselben wie in der Topologie
  (LAN durchgezogen, WLAN gestrichelt, Mesh gepunktet …) und folgen dem Theme.
- **WLAN-Signal:** Liefert eine Integration die Signalstärke der WLAN-Geräte (ASUS, OpenWrt, MikroTik, TP-Link Omada),
  zeigt jede Kachel unten rechts vier Balken und den Wert in dBm: grün ab −67 dBm (gut bis sehr gut), gelb bis −75 dBm
  (mäßig), rot darunter (schwach). Die Liste rechts hat dann eine sortierbare Spalte *Signal* (stärkstes zuerst), die
  Leiste eines Geräts eine Zeile *WLAN-Signal*. Werte gelten nur, solange die Integration in den letzten 15 Minuten
  abgefragt wurde; bei Offline-Geräten wird kein Signal gezeigt. FRITZ!Box und UniFi liefern derzeit keinen Wert.
- **Liste rechts:** Ein Klick auf ein Gerät oder eine Gruppe öffnet rechts eine Leiste. Bei einem Gerät stehen dort
  Status, IP, MAC und Ports mit *Bearbeiten*, *Detailansicht* und *Ping*, darunter alle direkt angeschlossenen Geräte.
  Die Tabelle lässt sich filtern (Name, IP, MAC) und per Klick auf die Spaltenköpfe sortieren (Status, Name, IP,
  Verbindung, Durchsatz, zuletzt gesehen); Offline steht zuerst. Ein Klick auf eine Zeile oder Kachel öffnet das Gerät.
- **Suche oben:** hebt Treffer hervor; **Enter** klappt die Gruppe mit dem nächsten Treffer auf und rückt ihn in die
  Mitte. Ziehen verschiebt die Fläche, das Mausrad zoomt; *Einpassen* richtet sich nach der Breite und bleibt lesbar.

Die klassische **Topologie** mit verschiebbaren Knoten, eigenen Gruppen, Filtern und Export bleibt unverändert.

## 7. Konfigurations-Backups der Geräte

- FRITZ!Box (mit Benutzer), ASUS-Router, OPNsense, OpenWrt und Switches per SSH sichern ihre Konfiguration wöchentlich oder täglich
  (Einstellung in der Integration) oder per *Konfiguration sichern*.
- Unveränderte Konfigurationen werden nicht doppelt abgelegt; pro Gerät bleiben die letzten 30 Stände.
- Die Dateien liegen verschlüsselt in díktyo. Im Gerätedialog unter *Konfigurations-Backups*: herunterladen und bei
  Text-Konfigurationen (FRITZ!Box, Switch, OPNsense) und der entschlüsselten ASUS-Einstellungsdatei die **Änderungen** zum
  vorherigen Stand ansehen (ASUS zusätzlich *als Text*, Passwörter maskiert).
- Die FRITZ!Box-Datei ist mit dem „Passwort für die Konfigurationsdatei“ (sonst dem Anmeldepasswort) geschützt – du
  brauchst es zum Wiederherstellen in der FRITZ!Box.
- **Bestätigung (zweiter Faktor):** Neuere FRITZ!OS-Versionen verlangen für den Export eine Bestätigung. díktyo zeigt
  dann einen Dialog: eine Taste an der FRITZ!Box drücken, am Telefon den angezeigten Code (z. B. `*11234`) wählen
  oder – wenn in der FRITZ!Box eingerichtet – den **Code aus der Authenticator-App** eingeben; danach läuft die
  Sicherung von selbst weiter. (Der App-Code geht nur über die Weboberfläche der FRITZ!Box; díktyo meldet sich dafür
  kurz mit demselben Benutzer an und wieder ab.)
- **Automatisch trotz Bestätigung:** Trägst du in der FRITZ!Box-Integration den **Authenticator-Schlüssel** ein (den
  Base32-Text, den die FRITZ!Box beim Einrichten der App unter „Schlüssel manuell eingeben“ zeigt), erzeugt díktyo den
  Code selbst und sichert auch nach Zeitplan. Abwägung: díktyo kann den zweiten Faktor dann allein erfüllen; der
  Schlüssel liegt verschlüsselt in díktyo und kommt nur mit Backup-Passphrase in die Sicherung. Beim automatischen Zeitplan geht das nicht – dann erscheint ein Hinweis
  und die Sicherung wird per *Konfiguration sichern* von Hand ausgelöst. (Die Bestätigung lässt sich in der FRITZ!Box
  unter *System → FRITZ!Box-Benutzer → Anmeldung im Heimnetz* abschalten; das schwächt aber den Schutz.)

## 8. Schalten (Aktionen)

Besitzer eines Profils können über die Integrationen schalten – im Gerätedialog unter *Aktionen*, in der
Topologie-Seitenleiste und in der Frontplatte beim angeklickten Port:

| Wo | Aktion | Voraussetzung |
|---|---|---|
| FRITZ!Box | WLAN (auch Gastnetz) ein/aus, Neustart | Benutzer mit Recht „FRITZ!Box Einstellungen“ |
| Gerät im FRITZ!Box-Netz | Internetzugang sperren/freigeben, Aufwecken (Wake-on-LAN) | wie oben |
| Gerät an einem Switch-Port | Port ab-/einschalten, PoE neu starten | SNMP mit **Schreibrechten** (Zyxel: Benutzer in einer Gruppe mit Schreibrechten, z. B. „admin“, bzw. Community mit read-write) |
| VM / LXC | starten, herunterfahren, neu starten | Proxmox-Token mit `VM.PowerMgmt` (siehe unten) |
| MikroTik | Port ab-/einschalten, PoE neu starten, WLAN ein/aus, Wake-on-LAN, Neustart; Internetzugang je Gerät in seinen Netzen (über die Adressliste) | Benutzergruppe mit write, reboot, test (und api bzw. rest-api); für die Internetsperre eine Block-Regel (siehe Kapitel 4, MikroTik) |
| OPNsense | Internetzugang je Gerät (über den Alias), Neustart | Alias + Block-Regel, Recht *Firewall: Alias: Edit* |
| OpenWrt | WLAN ein/aus (mit Zurückschalten), Neustart | Benutzer root oder rpcd-Benutzer mit dem `write`-Teil der ACL (siehe Kapitel 4) |
| ASUS | Gastnetz ein/aus (mit Zurückschalten, nicht bei „Gastnetz Pro“/SDN), Neustart | Admin-Konto des Routers (wie für das Lesen) |
| Docker | Container starten, stoppen, neu starten | Socket-Proxy mit POST und ALLOW_* |
| UniFi | verwaltetes Gerät (Gateway, Switch, AP) neu starten; PoE an einem Switch-Port neu starten | API-Schlüssel mit Schreibrecht |
| Omada | verwaltetes Gerät neu starten; PoE an einem Switch-Port ein/aus (mit Zurückschalten) und neu starten | Open-API-App mit Schreibrecht (Rolle Administrator) |
| Shelly / Tasmota | Ausgang ein/aus (mit Zurückschalten), Firmware aktualisieren | ggf. Passwort der Geräte in der Integration |
| Pi-hole / AdGuard Home | Werbeblocker bzw. Schutz aus/ein (mit Zurückschalten) | App-Passwort bzw. Admin-Zugang |

- Vor jeder Aktion kommt eine **Vorschau mit Bestätigung**. Bei WLAN, Internetsperre und Switch-Port lässt sich
  **automatisch zurückschalten** (nach 15 min, 1 h, 2 h oder morgen um 6:00) – praktisch etwa für eine Internetpause.
- Vor Änderungen sichert díktyo die **Konfiguration**, wenn die letzte Sicherung älter als eine Stunde ist.
- **Schutz vor dem Aussperren:** Den Switch-Port, über den díktyo bzw. der Router den Switch erreicht, schaltet díktyo
  nicht ab; Router, Switches und Access Points werden nicht vom Internet gesperrt; die VM, in der díktyo läuft, wird
  nicht heruntergefahren.
- Verlangt die FRITZ!Box eine **Bestätigung** (zweiter Faktor), erscheint der bekannte Dialog (Taste oder Telefon-Code).
  Gelingt das automatische Zurückschalten deshalb nicht, meldet díktyo das unter *Letzte Aktionen* und – falls
  eingerichtet – per Home Assistant.
- Alle Aktionen stehen im Reiter **Aktionen** unter *Letzte Aktionen*; geplantes Zurückschalten lässt sich dort abbrechen.
- Am **Switch** selbst: im Gerätedialog unter *Aktionen* den Port wählen (oder in der Frontplatte auf den Port klicken).
- Am **Proxmox-Host**: Liste seiner VMs und Container zum Starten bzw. Herunterfahren.

**Zeitpläne:** Im Aktionsdialog „Zeitplan anlegen“ wählen – Wochentage und Uhrzeit. Bei Internetsperre, WLAN und
Switch-Port gilt ein Zeitfenster (z. B. Mo–Fr 22:00–06:30 Internet gesperrt): zu Beginn schaltet díktyo, am Ende
zurück. Geschaltet wird nur an diesen Zeitpunkten – gibst du zwischendurch von Hand frei, bleibt das bis zum nächsten
Übergang so. Andere Aktionen (Neustart, PoE, Wake-on-LAN, VM) laufen einmal zur gewählten Uhrzeit. Vor jedem Lauf
prüft díktyo den Aussperr-Schutz erneut; die Internetsperre nutzt immer die aktuelle IP des Geräts. Übersicht,
Pausieren und Löschen im Reiter **Aktionen** unter *Zeitpläne* und im Gerätedialog.

**Regeln (automatisch reagieren):** Im Aktionsdialog „Regel anlegen“ wählen. Eine Regel führt die Aktion aus, wenn *dieses
Gerät offline ist* oder eine seiner *Dienst-Prüfungen gestört ist* – und zwar erst, wenn das seit der eingestellten Zeit so
ist (Standard 3 Minuten). Beispiele:

- Kamera offline → *PoE an Port 5 neu starten* (Switch per SNMP, UniFi, Omada, MikroTik).
- Access Point antwortet nicht → *Switch-Port abschalten* – wird nach **1 Minute automatisch wieder eingeschaltet**, also ein
  Port-Neustart. Ebenso schaltet *Ausgang ausschalten* einer Shelly-/Tasmota-Steckdose nach 1 Minute wieder ein (Router
  oder Modem hängt → Strom aus und an).
- Weboberfläche des NAS gestört (HTTPS-Prüfung) → VM bzw. Container neu starten.

Geeignet sind Neustart, PoE, Switch-Port, Steckdose, VM/Container und Aufwecken – keine Internetsperre, WLAN oder
Firmware-Updates. **Bremsen:** je Ausfall nur einmal (erneut erst nach Erholung), danach eine Pause (Standard 30 Minuten)
und höchstens so viele Läufe am Tag wie eingestellt (Standard 3). Nicht ausgelöst wird, wenn das übergeordnete Gerät
(z. B. der Switch) ebenfalls offline ist, wenn gerade mehr als die Hälfte der überwachten Geräte offline ist (dann liegt
es eher am Netz oder an díktyo selbst) oder wenn die Aktion inzwischen gesperrt ist (Aussperr-Schutz wie bei Zeitplänen).
Jede Auslösung steht im Aktionsprotokoll und kommt als Benachrichtigung *Regel ausgelöst*; Übersprungenes steht mit Grund
an der Regel. Liste, Pausieren und Löschen im Reiter **Aktionen** unter *Regeln* und im Gerätedialog. Regeln anlegen dürfen
nur Besitzer des Profils; sie sind Teil der Sicherung.

**Quarantäne für neue Geräte:** (Ausnahmen und „immer“ lassen sich mit *Regeln für neue Geräte* im Posteingang festlegen.) *Einstellungen → Profil-Einstellungen → Quarantäne für neue Geräte* einschalten. Sie braucht
eine Integration, die den Internetzugang sperren kann: **FRITZ!Box** mit Benutzer, **OPNsense** mit Alias und Block-Regel
oder **MikroTik** über RouterOS-API/REST mit Block-Regel (siehe Kapitel 4). Jedes Gerät, das danach neu im Posteingang
landet, bekommt keinen Internetzugang; das Heimnetz bleibt erreichbar. Gesperrt wird über die Integration, in deren Netz
das Gerät liegt – bei Überschneidung über die FRITZ!Box; in der Liste steht, worüber. **Übernehmen** im Posteingang gibt
es automatisch frei, *Freigeben* geht auch ohne Übernehmen. Ausgenommen: Infrastruktur, díktyo selbst, Geräte in Netzen,
die keine der Integrationen sperren kann (z. B. Gastnetz der FRITZ!Box); optional auch Geräte mit zufälliger MAC-Adresse. Wechselt ein Gerät in Quarantäne die IP, zieht díktyo die Sperre nach.
Home Assistant kann bei jeder neuen Quarantäne benachrichtigen (Blueprint, Ereignis „Neues Gerät in Quarantäne“).

Proxmox-Rechte für VMs schalten (einmal auf einem Knoten):

```bash
pveum role add DiktyoPower -privs VM.PowerMgmt
pveum acl modify / --tokens 'diktyo@pve!diktyo' --roles DiktyoPower
```

### Update aus der Oberfläche

Unter *Einstellungen → Updates* (nur Administratoren) zeigt díktyo die installierte und die neueste Version auf
GitHub samt Änderungen; ist eine neue da, erscheint oben in der Kopfzeile **↑ Update**. Der Hintergrunddienst prüft
höchstens alle 12 Stunden (*Nach Updates suchen* prüft sofort).

**Jetzt aktualisieren** (Installation per Proxmox-Skript bzw. `setup.sh`): díktyo legt nur eine Anfrage ab; ein
eigener systemd-Dienst (`diktyo-update.path` → `diktyo-update.service`) sichert dann als root die Datenbank (die letzten
drei Sicherungen bleiben als `/var/lib/diktyo/before-update-*.db`), lädt den Stand von GitHub und führt `setup.sh`
aus – wie `update-proxmox.sh`. Die Oberfläche zeigt Fortschritt und Protokoll (`/var/log/diktyo-update.log`) und lädt
sich neu, sobald die neue Version läuft. Die Web-App selbst führt dabei nichts als root aus; die Quelle (Repository,
Zweig) steht in `/opt/diktyo/update.conf` und lässt sich nur auf dem Container ändern.

Bestehende Installationen bekommen den Update-Dienst mit dem **nächsten Update wie bisher** (`update-proxmox.sh` auf
dem Proxmox-Host) – danach geht es per Knopf. Bei **Docker** zeigt díktyo die Befehle zum Neubauen
(`git pull` und `docker compose up -d --build`); VLAN-Schnittstellen am Container ändert weiterhin `update-proxmox.sh`.

## 9. Ausgabe und Sicherung

### VLAN-Plan (welcher Port in welchem VLAN)

Der Reiter **VLAN-Plan** zeigt je Switch/Router (auch Access Points, Server, Hypervisor, NAS) die Ports als Kacheln: die große Zahl ist das **untagged** VLAN
(Zugangs-VLAN, Farbe des VLANs), farbige Streifen unten sind **tagged** VLANs (Trunk), darunter steht das
angeschlossene Gerät. Die Ansicht **Matrix** zeigt dasselbe als Tabelle Port × VLAN (U/T). Endgeräte mit eigenem Netzwerkport (PC, Laptop …)
stehen eingeklappt darunter – ist ein Gerät eigentlich ein Server oder Hypervisor, im Gerätedialog den Typ ändern.
Ein Klick auf ein VLAN öffnet den VLAN-Dialog; dort ordnest du ihm die **Subnetze** aus IPAM zu (z. B. VLAN 1 = dein
bisheriges Heimnetz). Erst dann prüft der Plan, ob die Adressen der Geräte zum neuen VLAN passen.

**VMs und Container (Proxmox):** Das VLAN einer VM bzw. eines Containers stellst du in Proxmox an der Netzwerkkarte ein
(*Hardware → Netzwerkgerät → VLAN-Tag*, bei LXC *Netzwerk → VLAN-Tag*). díktyo liest den Tag über die Proxmox-Integration
und zeigt die Gäste im VLAN-Plan unter ihrem Host – mit VLAN-Nummer und -Farbe, „ohne Tag“ heißt: im VLAN des Host-Ports.
Der Plan prüft, ob der Switch-Port zum Host alle VLANs seiner Gäste **tagged** führt, und meldet VLANs, die Gäste nutzen,
die es in díktyo aber noch nicht gibt. Damit das klappt, muss die Linux-Bridge in Proxmox *VLAN aware* sein.

**VLAN-Wechsel von VMs und Containern planen:** Im Modus *Plan* auf einen Gast klicken und das künftige VLAN wählen
(auch ein nur geplantes VLAN oder „ohne Tag“). Der Gast zeigt dann den Wechsel (z. B. „ohne → 30“) und ist markiert;
die **Umstellungsliste** führt ihn unter *VMs und Container – in Proxmox umstellen*. Der Plan prüft mit den geplanten
Tags, ob der Switch-Port zum Host die VLANs tagged führt. díktyo ändert nichts in Proxmox: Du stellst das Tag dort um,
und sobald die Proxmox-Integration das neue Tag meldet, verschwindet der Eintrag von selbst. *Aus dem Plan nehmen* setzt
den Gast auf den Ist-Stand zurück. Beim *Plan abschließen* fallen noch nicht umgestellte Gäste aus dem Plan heraus (der
Hinweis nennt ihre Zahl); die PDF-Ausgabe enthält sie in der Umstellungsliste.

**Mehrere VLANs je VM/Container:** Im Gast-Dialog lassen sich mehrere VLANs ankreuzen (z. B. Home Assistant „ohne Tag“
im Heimnetz und dazu VLAN 30 für IoT). In Proxmox heißt das: je VLAN eine eigene Netzwerkkarte (net0, net1 …) mit dem
passenden Tag. díktyo liest alle Netzwerkkarten eines Gasts; die Kachel zeigt z. B. „–+30“.

**Dosen aus der Verkabelung:** Ist im Reiter *Verkabelung* ein Kabelweg vom Switch-Port zu einer Netzwerkdose (oder
einem Patchfeld) eingetragen, steht die Dose an der Port-Kachel („⌂ Dose Büro · 2“), in der Matrix, der
Umstellungsliste und im Prompt. Ist am Kabelweg ein Gerät eingetragen, das im Netz noch nicht verbunden ist, zählt es
trotzdem als angeschlossen (Hinweis „laut Verkabelung“).

**Beschreibung des Plans:** Über **✎ Beschreibung** in der Plan-Leiste änderst du jederzeit den Text, worum es im Plan
geht (bis 2000 Zeichen) – auch wenn der Plan per API/MCP angelegt wurde. Du musst den Plan dafür **nicht** abschließen:
Im Plan-Modus sind alle Ports per Klick änderbar (Port-Dialog), *Plan abschließen* übernimmt erst am Ende alles
in den Ist-Stand.

**Reihenfolge der Umstellung (nicht aussperren):** Im Plan-Modus schlägt díktyo eine Reihenfolge vor:
1. *Vorbereiten* – Konfigurationen sichern, Notzugang offen halten, neue VLANs zuerst überall anlegen (Router mit Netz,
   DHCP und Firewall-Regeln, Switches, Access Points) – noch ohne einen Port umzustellen;
2. Verbindungen zwischen Netzwerkgeräten, die nur neue VLANs **tagged dazubekommen** (gefahrlos);
3. Ports zu Endgeräten und Dosen;
4. VMs und Container in Proxmox;
5. Verbindungen zwischen Netzwerkgeräten mit **neuem untagged VLAN oder entfernten VLANs** – vom entferntesten Gerät zu
   dir hin. Ports auf dem Weg zu díktyo oder zur Verwaltung eines Geräts sind mit ⚠ markiert und stehen zuletzt;
6. Aufräumen – VLANs, die nicht mehr genutzt werden.

Zusätzlich warnt der Plan, wenn ein Switch, Router oder Access Point nach der Umstellung über seine Verbindung nicht
mehr erreichbar wäre (das VLAN seiner Verwaltungsadresse fehlt im Plan auf seinem Uplink).

**Prompt für KI-Prüfung:** Der Knopf rechts oben erzeugt einen Text (in der eingestellten Sprache) mit allen VLANs,
Netzen, Ports (Ist → Plan), Dosen, VMs/Containern, Hinweisen und der Reihenfolge, dazu die Bitte, den Plan auf
Aussperr-Risiken, fehlende Trunks, Adressen und Firewall-Regeln zu prüfen. Kopieren und in eine KI deiner Wahl
einfügen. díktyo ruft dafür keine KI auf; der Text enthält aber Gerätenamen und IP-Adressen deines Netzes.

Die **Hinweise** erzeugt díktyo selbst aus dem Plan – sie erscheinen in der eingestellten Sprache (Deutsch/Englisch).

**Produktiv** ist der Ist-Stand. Bei Geräten mit passender Integration liest díktyo ihn bei jeder Abfrage (nur
lesend) – dort lässt er sich nicht von Hand ändern. Das Kennzeichen am Gerät nennt die Quelle:

| Quelle | Kennzeichen | Was gelesen wird |
|---|---|---|
| Switch (SNMP) | *vom Switch (SNMP)* | Q-BRIDGE-MIB: untagged/tagged je Port, VLAN-Namen |
| MikroTik (RouterOS-API/REST) | *aus MikroTik* | Bridge-VLAN-Tabelle (nur Bridges mit *vlan-filtering*), PVID der Bridge-Ports, VLAN-Schnittstellen direkt auf einem Port; Namen der VLAN-Schnittstellen. Mit SNMP-Zugang keine VLANs |
| OPNsense | *aus OPNsense* | VLAN-Geräte (*Schnittstellen → Geräte → VLAN*): auf der Eltern-Schnittstelle tagged, die zugewiesene VLAN-Schnittstelle untagged; Recht „Interfaces: VLAN settings“ nötig |
| OpenWrt | *aus OpenWrt* | Bridge-VLAN-Filterung (DSA): `bridge-vlan`-Einträge der Netzwerkkonfiguration, Kennzeichen `t` = tagged, sonst untagged (`*` = PVID); Name aus der Schnittstelle auf `br-lan.<VLAN>` |
| UniFi | *aus UniFi* | je Switch-Port Native-Netz und getaggte Netze aus Port-Profil und Port-Einstellung („Alle erlauben“, „Alle blockieren“, eigene Auswahl); dafür nutzt díktyo die klassische Network-API mit demselben API-Schlüssel – lässt die Konsole das nicht zu, fehlen nur die VLANs |
| Omada | *aus Omada* | Netze je Switch mit Native-, Tagged- und Untagged-Ports (Open API, *networks-detail*) |

Meldet ein Switch seine VLANs selbst per SNMP, hat das Vorrang vor einem Controller. Bei anderen Geräten trägst du den
Ist-Stand selbst ein. VLANs, die ein Gerät meldet, legt díktyo automatisch an (Beschreibung „vom Switch gelesen“ bzw.
„aus … gelesen“); einem vorhandenen VLAN ohne Namen gibt díktyo den Namen vom Gerät.

**Plan** ist für die Umstellung:
1. *Plan* → **Plan starten** (optional mit Stichwort, z. B. „IoT und Gäste trennen“). Der Plan beginnt als Kopie des
   produktiven Stands; der gelb gestreifte Balken zeigt, dass du im Plan arbeitest – am Netz ändert sich nichts.
2. Neue VLANs mit **+ VLAN (geplant)** anlegen (ID, Name, Farbe). Subnetz und Gateway dazu unter *IPAM*, dann prüft
   der Plan auch die Adressen. Geplante VLANs und ihre leeren Subnetze zeigt IPAM erst nach *Plan abschließen*;
   *Plan verwerfen* löscht sie wieder.
3. Einen Port **anklicken** – es öffnet sich der Port-Dialog: je VLAN **kein Mitglied** (entspricht bei Zyxel & Co.
   *Forbidden*), **Untagged** (Zugangs-VLAN/PVID, nur eines je Port) oder **Tagged** (Trunk). Für mehrere Ports auf
   einmal mit **Strg-Klick** einzelne bzw. **Umschalt-Klick** einen Bereich wählen (*alle wählen* für ein ganzes Gerät),
   dann unten *VLANs bearbeiten …*; VLANs mit unterschiedlichem Stand stehen dort auf *unverändert*.
4. Geänderte Ports tragen ein orangefarbenes **✎**, Ports mit einem Hinweis ein gelbes **⚠**; **⌂** vor einem Namen ist
   die Netzwerkdose bzw. das Patchfeld aus der Verkabelung. Die Legende steht unter den VLANs. Die **Umstellungsliste** nennt Port für Port, was am Switch umzustellen ist
   (produktiv → Plan). **Hinweise** warnen z. B., wenn die statische Adresse eines Geräts nicht ins Subnetz seines
   neuen VLANs passt oder ein Uplink zu einem anderen Switch ein dort genutztes VLAN nicht weiterführt.
5. Umstellen am Switch. Bei SNMP-Switches verschwindet ein Port von selbst aus der Liste, sobald der Switch den neuen
   Stand meldet; bei von Hand gepflegten Geräten **✓ umgesetzt** klicken.
6. **Plan abschließen** übernimmt den Rest bei von Hand gepflegten Geräten und macht geplante VLANs zu normalen.
   **Plan verwerfen** löscht den Plan und die nur geplanten VLANs; der produktive Stand bleibt.

díktyo schreibt nichts auf die Switches. Tipp: zuerst die Uplinks (Trunks) mit den neuen VLANs tagged versehen, dann
die Zugangs-Ports umstellen – und den Port, über den du den Switch verwaltest, zuletzt. Im PDF (*Ausgabe*, Abschnitt
*VLANs*) stehen die VLANs je Port und die geplante Umstellung.

### Verkabelung (Kabel und Patchpanels)

Der Reiter **Verkabelung** hält fest, welcher Switch-Port über welches Patchfeld und welche Netzwerkdose zu welchem
Gerät führt – mit den Nummern auf den Kabeln.

1. **+ Patchfeld** bzw. **+ Dose** anlegen: Name (z. B. „PP1 Keller“, „Dose Wohnzimmer 2“), Anzahl Ports, Standort.
   Patchfelder und Dosen sind keine Geräte – sie erscheinen nicht in der Geräteliste, Topologie oder Überwachung.
2. **Kabelweg** eintragen – über **+ Kabelweg** oder einen Klick auf einen freien Port im Patchfeld bzw. in der Dose:
   Switch-Port → *Patchkabel-Nr.* → Patchfeld-Port → *Verlegekabel-Nr.* → Dose → *Anschlusskabel-Nr.* → Gerät. Jeder
   Teil ist optional (z. B. Switch direkt auf eine Dose oder Patchfeld direkt auf ein Gerät im Rack). Bei der
   Port-Auswahl steht, was laut Netz am Port hängt; hängt dort genau ein Gerät, wird es vorgeschlagen. Jeder Port kann
   nur in einem Kabelweg vorkommen.
3. **Abgleich:** Sind Switch-Port und Gerät eingetragen, vergleicht díktyo mit der erkannten Verbindung (Integrationen,
   Scan oder von Hand): **✓** passt, **⚠** laut Netz hängt dort etwas anderes (das Gerät wird genannt), **–** nicht
   prüfbar. Belegte Ports im Patchfeld sind grün (passt), gelb (Abweichung) oder cyan (nicht prüfbar).

**Schaubild:** Oben stehen die **Switches und Router** mit Kabelwegen, darunter Patchfelder und Dosen. Ein Gerät
erscheint dort, sobald ein Kabelweg an einem seiner Ports beginnt (Feld *Switch / Router* im Kabelweg) – z. B. ein
Mesh-Router, dessen LAN-Port direkt auf ein Patchfeld geht; neben dem Namen steht sein Gerätetyp. Geräte mit Ports,
aber ohne Kabelweg, stehen nicht im Schaubild. Alle Port-Kästchen sind gleich groß. Die Kabel sind als Linien
mit Steckern in den Ports eingezeichnet – Patchkabel türkis, Verlegekabel orange. Unter *Anzeigen* lässt sich jeder
Switch, die Patchfelder, die Dosen und die Kabel einzeln aus- und einblenden (z. B. nur Patchfeld ↔ Dose ohne Switch);
die Auswahl merkt sich der Browser je Profil. Ein Klick auf einen belegten Port oder auf einen Kabelweg in der Liste
hebt die Verbindung pink hervor, mit laufendem Fluss im Kabel; die Leiste oben nennt den ganzen Weg und öffnet ihn zum
Bearbeiten. Bei Patchfeldern legt *Bearbeiten → Anordnung der Ports* fest, ob die Ports **alle nebeneinander** (eine
Reihe, wie bei den meisten Patchfeldern), in zwei Reihen oder automatisch (ab 13 Ports zwei Reihen) stehen. Dosen
sind gleich große Kacheln; lange Namen werden gekürzt und stehen vollständig im Tooltip.

**Drucken:** Der Knopf *Drucken* gibt das Schaubild so aus, wie es dargestellt ist – hell, A4 quer, mit Profilname
und Datum; ist es höher als eine Seite, wird es auf eine Seite verkleinert. Ausgeblendete Switches, Patchfelder oder
Kabel bleiben auch im Druck weg, eine Auswahl wird nicht hervorgehoben. Die Liste der Kabelwege folgt auf der nächsten
Seite. Über den Druckdialog des Browsers lässt es sich auch als PDF speichern.

Im **Gerätedialog** stehen die Kabelwege des Geräts (beim Switch alle seine Ports). Im PDF (*Ausgabe*) gibt es den
Abschnitt *Verkabelung* mit allen Kabelwegen und Patchfeldern. Die Sicherung enthält alles.

**Kabel-Etiketten:** Sobald Kabelnummern eingetragen sind, erscheint oben der Knopf *Kabel-Etiketten* (dasselbe gibt es
unter *Ausgabe*). Jedes Kabel mit Nummer wird ein Aufkleber: die Nummer groß, darunter die beiden Enden – z. B.
„Switch · Port 5“ und „PP1 Keller · 12“. Ein Kabel reicht dabei bis zur nächsten eingetragenen Station; fehlt das
Patchfeld, geht das Patchkabel also vom Switch direkt zur Dose. Mit *je Kabelende ein Etikett* entstehen zwei
Aufkleber je Kabel: Oben steht das Ende, an das der Aufkleber kommt, mit dem Pfeil die Gegenstelle. Der Farbstreifen
links zeigt die Art: Patchkabel türkis, Verlegekabel orange, Anschlusskabel grau. Formate: A4-Bögen 38 × 21,2 mm
(65 Stück, z. B. Avery Zweckform 3666 / L7651), 48,5 × 25,4 mm (40) und 70 × 37 mm (24), Etikettendrucker 62 × 29 mm
und 54 × 25 mm sowie Schriftband 12 mm (Brother P-touch, 60 mm je Etikett). Lange Nummern werden kleiner gesetzt,
nie gekürzt. *Erstes freies Etikett* und *Schnittlinien* wie bei den QR-Etiketten.

- *Ausgabe:* PDF (Topologie-Grafik, Geräteliste, IP-Plan, VLANs, Portbelegung, WLAN-Übersicht, Notizen – wählbar) und CSV.
- **Netzplan** (*Ausgabe → Netzplan* oder *Topologie → Exportieren*): die Topologie – so angeordnet wie in der
  Oberfläche, auch mit von Hand verschobenen Geräten – als **Poster-PDF**, **SVG**, **PNG** oder **draw.io**-Datei.
  Das Poster-PDF gibt es in A4 bis A0 mit Schriftfeld (Profil, Stand, Anzahl Geräte) und Legende; Hoch- oder
  Querformat wählt díktyo nach der Form des Netzplans. *Auf A4-Blätter kacheln* verteilt das Poster zum Drucken zu
  Hause auf A4-Seiten mit 1 cm Überlappung, Klebemarken und Blattnummer (Zeile/Spalte). *Gruppen aufklappen* zeigt
  jedes WLAN-Gerät und jede VM einzeln. In draw.io (app.diagrams.net oder Desktop) stehen IP, MAC, Typ, Modell und
  Standort als Eigenschaften an jedem Gerät (*Rechtsklick → Daten bearbeiten*); die Linien sind nach Art gestrichelt
  bzw. gepunktet. Beim PDF in Originalgröße drucken (100 %).
- **QR-Etiketten** (*Ausgabe → QR-Etiketten*): Aufkleber für die Geräte. Der QR-Code öffnet mit dem Handy direkt den
  Gerätedialog in díktyo – ist man nicht angemeldet, geht es nach der Anmeldung dorthin. Neben dem Code stehen Name und
  wahlweise IP-Adresse, MAC sowie Standort und Typ. Formate: A4-Bögen 70 × 37 mm (24 Stück, z. B. Avery Zweckform
  3474), 99,1 × 38,1 mm (14, Avery L7163), 48,5 × 25,4 mm (40, Avery Zweckform 3657) sowie Etikettendrucker 62 × 29 mm
  (Brother DK-11209) und 54 × 25 mm (Dymo 11352) mit einer Seite je Etikett. Geräte per Suche oder mit *Alle* /
  *Infrastruktur* / *Keine* wählen; bei angebrochenen Bögen das *erste freie Etikett* angeben, die Plätze davor bleiben
  leer. *Schnittlinien* helfen beim Drucken auf normales Papier. Wichtig ist die **Adresse der Weboberfläche im
  QR-Code**: Sie muss vom Handy aus erreichbar sein (Heimnetz oder VPN); fest einstellen lässt sie sich unter
  *Einstellungen → E-Mail-Versand*. Für ein einzelnes Gerät gibt es im Gerätedialog den Knopf *QR-Etikett* (mit dem
  zuletzt gewählten Format). Drucken in Originalgröße (100 %, nicht „an Seite anpassen“).
- *Einstellungen → Sicherung:* Ziele Ordner/NAS, WebDAV oder rclone, automatisch alle 12 h, täglich oder wöchentlich.
- **Google Drive (rclone):** Ziel „rclone“ hinzufügen → *Google Drive verbinden*. Auf deinem PC mit Browser
  `rclone authorize "drive"` ausführen (rclone von rclone.org; unter Windows reicht die rclone.exe), mit dem
  gewünschten Google-Konto anmelden, die ausgegebene Zeile `{"access_token": …}` in den Dialog kopieren. díktyo legt
  die Verbindung an (Zugriff nur auf selbst angelegte Dateien) und trägt als Ziel z. B. `gdrive:diktyo` ein –
  `gdrive` ist der Name der Verbindung, `diktyo` der Ordner in Google Drive. Danach speichern und *Jetzt sichern*.
  Mit einer **Backup-Passphrase** kommen Zugangsdaten und die neuesten Gerätekonfigurationen verschlüsselt mit in die
  Sicherung – Passphrase gut aufheben.
- **Wiederherstellen:** In einer neuen, leeren Installation bietet die Ersteinrichtung „Aus einer Sicherung
  wiederherstellen“ an.

## 10. Wenn etwas nicht klappt

| Problem | Lösung |
|---|---|
| „Der Hintergrunddienst meldet sich nicht“ | Im Container: `systemctl status diktyo-worker`, Protokoll: `journalctl -u diktyo-worker -n 50` |
| Netzscan findet im Netz hinter dem Router keine MAC-Adressen | Normal; FRITZ!Box-Integration einrichten |
| Switch: „Keine Antwort“ | SNMP unter Service Access erlauben, Trusted Hosts prüfen, mit *Save* speichern |
| MQTT: „Name or service not known“ | IP-Adresse von Home Assistant statt „core-mosquitto“ eintragen |
| ASUS meldet dich ständig ab | Abfrageintervall der ASUS-Integration erhöhen |
| Uhrzeit falsch | Update ausführen (übernimmt die Zeitzone des Proxmox-Hosts) |
| Passwort vergessen | Im Container: `diktyo reset-password deine@adresse.de` – fragt das neue Passwort verdeckt ab (Docker: `docker compose exec diktyo python -m app.cli reset-password …`) |
| Schnell-Ping meldet „Ping ist für die Weboberfläche nicht erlaubt“ bzw. Geräte gehen dabei kurz offline | díktyo mit dem Update-Skript aktualisieren (ab 0.21.2 darf die Weboberfläche pingen) |
| Authenticator-App weg, keine Wiederherstellungscodes | Admin: *Einstellungen → Konten → 2FA zurücksetzen*; oder im Container `diktyo reset-2fa deine@adresse.de` |
