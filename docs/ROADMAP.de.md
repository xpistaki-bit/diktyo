# díktyo – Plan, Erweiterungen und Verbesserungen

Stand: Version 0.96.1 (Dezember 2026). Ideen aus NetworkOptimizer, NetAlertX, homelable, reconYa, netronome,
ZeroTier und ntop sind in Abschnitt 4 eingeordnet (nur Ideen, kein übernommener Code). Die ausführliche Bedienung steht in [ANLEITUNG.de.md](ANLEITUNG.de.md),
der technische Aufbau in [architecture.md](architecture.md).

## 1. Erledigt

| Bereich | Inhalt | Version |
|---|---|---|
| Grundlage (M0) | Installer für Proxmox-LXC (inkl. VLAN-Schnittstellen) und Docker, Konten, Profile mit Freigabe, DE/EN, HUD-Design | 0.1 |
| Bestand (M1) | Geräte, IPAM mit Subnetzen/VLANs/DHCP-Bereich, Standorte, Gerätekatalog (93 Modelle) mit CSV, Tabelle, PDF, Backup wie PanelAtlas | 0.2 |
| Netzscan (M2) | Hintergrunddienst, Ping/TCP, ARP, mDNS, SSDP, NetBIOS, DNS, nmap, Erkennung mit Begründung, Posteingang, Zeitplan, OUI, Fingerbank | 0.3 |
| Integrationen (M3) | FRITZ!Box (TR-064, Mesh), Switch per SNMP v2c/v3 (Ports, Traffic, MAC-Tabelle, LLDP) | 0.4 |
| Topologie (M4) | Gesamtbaum, Frontplatte mit klickbaren Ports, aufklappbare WLAN-/VM-Gruppen, Schnell-Ping, PDF | 0.5 |
| Live-Status (M5) | Online-Überwachung, Messwerte (2–14 Tage), ASUS AiMesh, Proxmox, Home Assistant (Namen/Bereiche, MQTT, Blueprint) | 0.6 |
| Konfig-Backups (M6) | FRITZ!Box, ASUS, Switch per SSH; Versionen, Vergleich (Diff), verschlüsselt, im díktyo-Backup | 0.7 |
| Topologie+ | Vollbild, Internet-Knoten mit WAN-Status und Live-Traffic, Geräte frei verschiebbar | 0.7.1 / 0.9 |
| Controller | TP-Link Omada (Open API), Ubiquiti UniFi (Integration API) | 0.8 |
| Werkzeuge | nmap-Dienste-Scan je Gerät, SNMP-Diagnose, FRITZ!Box-2FA (Taste, Telefon, Authenticator-App, Schlüssel für Zeitplan) | 0.9 |
| Katalog | Eintrag aus Systeminfo (dmidecode, lspci …) mit Wikipedia; KI-Recherche über die Claude API (Websuche, Quellen, Kosten) | 0.9.1 / 0.10 |
| Schalten | WLAN, Internetsperre, Wake-on-LAN, Switch-Port, PoE, VMs; Vorschau, Sicherung vorher, automatisches Zurückschalten, Aussperr-Schutz, Protokoll | 0.11 |
| Sicherung | Google Drive geführt verbinden (rclone, nur eigene Dateien) | 0.11.1 |
| MikroTik | RouterOS 7 über REST: Ports, Clients, WLAN, Nachbarn, WAN, `/export`-Backup, Aktionen | 0.12 |
| Automatisierung | Zeitpläne für Aktionen (Zeitfenster, nur an Übergängen), Quarantäne für neue Geräte | 0.13 |
| Verlauf | Änderungsverlauf je Gerät und Profil mit Quelle, Zeitleiste, Kurzfassung „seit gestern“, CSV | 0.14 |
| Erreichbarkeit | Antwortzeit je Gerät, Verfügbarkeit 24 h/7/30 Tage mit Ausfällen; Firmware-Hinweise aus sechs Integrationen | 0.15 |
| Integrationen | OPNsense (REST-API: Schnittstellen, Clients, WAN, Firmware, Backup, Internetsperre per Alias), Docker (Container als virtuelle Geräte, Starten/Stoppen) | 0.16 |
| Übersicht | Übersichtsseite (Kennzahlen, „Braucht Aufmerksamkeit“, WAN-/Antwortzeit-/Port-Diagramme, Infrastruktur, Änderungen); Durchsatz in der Topologie | 0.17 |
| ASUS-Traffic | Traffic Monitor (WAN/LAN/WLAN-Bänder, WAN-Verlauf), Traffic Analyzer je Client (24 h) in Karte, Übersicht, Gerätedialog und Topologie; ASUS-Diagnose | 0.17.1 |
| Traffic je Gerät | Live-Raten je Client aus Omada, UniFi, MikroTik, OPNsense und Proxmox in Topologie (auch Gruppen), Gerätedialog und Übersicht („Gerade aktiv“); bebilderte Einstiegsanleitung (DE/EN) | 0.18 |
| Switch | nur echte Frontports (logische Schnittstellen, Bridge-Tabelle, Katalog), Port-Farben nach Geschwindigkeit, SSH-Backup mit Schlüssel und wählbarem Abruf; Online-Überwachung tolerant gegen einzelne verlorene Pings | 0.18.1 |
| Stabilität | Verbindungen: genauere Quelle hat Vorrang; Online-Status: andere Quellen schlagen einen gescheiterten Ping; Scroll-Position bleibt beim Speichern und Neuladen | 0.18.2 |
| Geschwindigkeit | Internet-Speedtest (Cloudflare) von Hand oder nach Zeitplan mit Verlauf und Hinweis bei langsamer Leitung; iperf3 zwischen díktyo und einem Gerät | 0.19 |
| Sicherheit | Anmeldung mit zweitem Faktor (TOTP, QR lokal erzeugt, Wiederherstellungscodes, Einmal-Codes, Versuchsgrenze), Sitzungsverwaltung, Zurücksetzen durch Admin/CLI | 0.20 |
| Benachrichtigungen | E-Mail und ntfy je Profil, Ereignisse wählbar, gebündelt; neue Ereignisse: Internet langsam, Backup fehlgeschlagen, Integration gestört | 0.21 |
| Aktionen und Shelly | UniFi: Gerät neu starten, PoE-Port neu starten; Omada: Gerät neu starten, PoE ein/aus/neu starten; Shelly/Tasmota direkt: Leistung, Energie, Ausgänge schalten, Firmware | 0.22 |
| DNS-Filter | Pi-hole (v6, v5) und AdGuard Home: Hostnamen, Anfragen/Blockierte je Gerät, Statistik und Diagramm in der Übersicht, Werbeblocker schalten | 0.23 |
| Geräte | Typen erweitert (Saugroboter, 3D-Drucker, Türklingel, Hub, ESP …), Software/Betriebssystem-Feld, Proxmox-Gäste übernehmen Software/Standort vom Host, Vermutung verwerfen, WLAN bei Geräten ohne Buchse, KI-Katalog ohne erfundene Ports | 0.24 |
| Katalog und Topologie | Katalog nur mit Netzwerkanschlüssen, Suche im Katalog, Topologie in die Breite | 0.24.1 |
| Übersicht neu | HUD-Stil über die volle Breite: Kennzahl-Kacheln mit Segmentbalken/Ring, WAN als Balkendiagramm, Speedtest als Tachos, Ports mit dem Gerät dahinter, Antwortzeiten mit Verlaufslinie, Infrastruktur als Karten; Integrationen im Raster | 0.25 |
| Übersicht anpassbar | Felder ziehen/verschieben, Breite, aus-/einblenden, eigene Diagramme anheften (WAN, Switch-Port, ASUS-Schnittstelle, DNS, Antwortzeit/Leistung je Gerät) – auch per Pin an Integrationskarten und im Gerätedialog; Layout je Profil | 0.26 |
| Wachliste | Systeme im Gerätedialog beobachten; Feld in der Übersicht meldet Ausfall und Wechsel von IP, MAC, Name oder Anschluss (alt → neu) bis zum Quittieren; eigene Änderungen zählen nicht; Benachrichtigung per E-Mail/ntfy | 0.27 |
| Aussehen | Kacheln mit hellerem Kopfband und größerer Überschrift, Neon-Pin, eigener Anmelde-Hintergrund (Glasfaser vor HUD-Ringen) | 0.27.1 |
| QR-Etiketten | Aufkleber mit QR-Code zum Gerätedialog (Direktlink, auch über die Anmeldung hinweg), Name/IP/MAC/Standort; A4-Bögen (Avery 3474, L7163, 3657) und Etikettendrucker (Brother 62 × 29, Dymo 54 × 25); einzeln aus dem Gerätedialog | 0.28 |
| Verkabelung | Patchfelder und Netzwerkdosen mit Port-Belegung, Kabelwege Switch-Port → Patchfeld → Dose → Gerät mit Kabelnummern, Abgleich mit der erkannten Verbindung (✓/⚠), im Gerätedialog, im PDF und in der Sicherung | 0.29 |
| VLAN-Plan | Ports je Switch grafisch mit VLAN-Farben (untagged/tagged) und als Matrix; produktiver Stand per SNMP vom Switch (Q-BRIDGE-MIB, nur lesend) oder von Hand; Plan-Modus mit geplanten VLANs, Mehrfachauswahl, Umstellungsliste, Prüfungen (Adresse/Subnetz, Uplinks), automatisch abgehakt bei SNMP; im PDF | 0.30 |
| Nur Netzwerkports | USB, HDMI, Thunderbolt, MagSafe, Kartenleser … bleiben im Katalog, werden am Gerät aber keine Ports mehr; einmalige Umnummerierung bestehender Geräte | 0.30.1 |
| VLAN-Plan | Endgeräte eingeklappt unter den Netzwerkgeräten, Subnetze im VLAN-Dialog zuordnen, Hinweis „kein Subnetz – zuordnen“ | 0.30.2 |
| Prometheus/Grafana | Endpunkt je Profil mit Bearer-Token (nur Besitzer, nur Hash gespeichert), fertiger prometheus.yml-Eintrag, Grafana-Dashboard zum Import | 0.31 |
| Anmeldung über OIDC | Authentik, Keycloak, Logto u. a.: Authorization Code mit PKCE, state (an den Browser gebunden), nonce, Signaturprüfung (RS/PS/ES/HS), Verknüpfen über bestätigte E-Mail oder in den eigenen Einstellungen, optional automatisch anlegen, Gruppe nötig, Admin über Gruppe | 0.32 |
| VLAN-Plan und Topologie | VMs/Container (Proxmox) mit ihrem VLAN-Tag beim Host, Prüfung des Host-Ports (tagged); Topologie hängt am Internet-Gateway, auch wenn die Erkennung den Router als Gerät am Switch eingetragen hat; Suchfeld-✕ als Kästchen direkt am Feld | 0.32.1 |
| Update per Knopf, MikroTik per SNMP | Neue Version auf GitHub erkennen (mit Änderungen, Hinweis in der Kopfzeile) und per Knopf installieren: Anfrage-Datei → systemd-Pfad-Einheit → festes Update-Skript als root (Datenbank sichern, laden, setup.sh), Fortschritt und Protokoll in der Oberfläche; Docker mit Anleitung. MikroTik zusätzlich per SNMP v2c/v3 (nur lesen, MIKROTIK-MIB für Board, Version, RouterBOOT, PoE, WLAN, Nachbarn) | 0.34 |
| Code-Scanning (CodeQL) | SSH-Host-Schlüssel wird vor der Anmeldung geprüft (Passwort geht nicht mehr an ein Gerät mit geändertem Schlüssel), Ausdrücke ohne exponentielles Rückverfolgen (E-Mail, Systeminfo), API-SSL ab TLS 1.2, Konfigurations-Backup-Dateien nur innerhalb des Datenordners, unerwartete Fehler nur noch allgemein in der Oberfläche (Details im Protokoll), Kommandozeile zeigt nur selbst erzeugte Passwörter | 0.34.1 |
| Kabel-Etiketten | Kabelnummern aus den Kabelwegen als Aufkleber: Nummer groß, darunter beide Enden (bzw. je Kabelende ein Etikett mit der Gegenstelle), Farbstreifen nach Art (Patch-, Verlege-, Anschlusskabel); A4-Bögen (Avery 3666/L7651, 3657, 3474), Etikettendrucker (Brother 62 × 29, Dymo 54 × 25) und Schriftband 12 mm; in *Ausgabe* und im Reiter *Verkabelung* | 0.35 |
| Grundriss/Raumplan und Rack-Ansicht | Je Standort ein Grundriss (Bild als PNG/JPEG/WebP/GIF oder Raster) mit Geräten, Patchfeldern/Dosen und Unterstandorten als Rechteck, Online-Status, Klick öffnet Gerät bzw. Raum; Standort-Art *Rack* mit Höheneinheiten: Vorderansicht mit Geräten, Patchfeldern und Sonstigem (USV, Blende …), Port-Belegung, Ziehen zum Ein-/Umbauen; PDF-Abschnitt *Grundrisse und Racks*, in der Sicherung enthalten | 0.36 |
| Gruppen in der Topologie | Eigene Gruppen („IoT“, „Kameras“, „Kinderzimmer“) mit Name, Farbe und Mitgliedern erscheinen als Box unter ihrem Access Point/Switch; wahlweise nach Standort, Tag oder VLAN (Port-VLAN, Proxmox-Tag oder Subnetz der IP) gruppieren; Schwellwerte für WLAN, VMs und Gruppen einstellbar (0 = nie); Gruppen-Boxen verschiebbar, im PDF, Netzplan-Export und in der Sicherung | 0.37 |
| Netgear und devolo | SNMP-Hersteller-Profile (automatisch über die Gerätekennung: Netgear, Zyxel, TP-Link, generisch): Modell, Seriennummer, Firmware und Hardware-Revision aus der ENTITY-MIB, bei Netgear Inventar und Temperatur, CPU-Last, Firmware im Firmware-Überblick, Freischalt-/Schreibrechte-Hinweise je Hersteller; devolo Powerline (Geräte-API der Home Network App: mDNS, Protobuf): alle Adapter mit Firmware und Update-Hinweis, Datenraten zwischen den Adaptern, Geräte an den LAN-Buchsen und WLAN-Geräte; neue Verbindungsart „Powerline“ in Topologie, PDF und Netzplan | 0.38 |
| Code-Scanning, zweite Runde | Sicherung meldet nur noch feste, verständliche Fehlertexte (Wortlaut im Protokoll); Kommandozeile fragt Passwörter verdeckt ab und gibt nie eines aus; Systeminfo-Parser ohne polynomielles Regex | 0.38.1 |
| VLANs aus MikroTik, OPNsense, UniFi und Omada | Produktiver VLAN-Stand je Port jetzt auch aus MikroTik (Bridge-VLAN-Tabelle, PVID, VLAN-Schnittstellen), OPNsense (VLAN-Geräte), UniFi (Port-Profile und Port-Einstellungen über die klassische API) und Omada (Netze je Switch); Kennzeichen nennt die Quelle, SNMP hat Vorrang, Umstellungsliste hakt sich auch dort von selbst ab | 0.39 |
| OpenWrt (ubus/rpcd) | Integration über die JSON-RPC-Schnittstelle von LuCI (root oder eigener rpcd-Benutzer mit ACL): Modell, Version, Ports mit Link/Tempo/Traffic, WAN-Traffic, Clients aus DHCP-Leases und WLAN-Zuordnungen (Band, Signal), WLANs, Bridge-VLANs (DSA) für den VLAN-Plan, Konfigurations-Backup wie in LuCI (deterministisch neu gepackt, damit „unverändert“ erkannt wird); Aktionen WLAN ein/aus und Neustart; WAN in der Übersicht | 0.40 |
| Aufgeräumte Navigation | Klick auf die E-Mail oben öffnet *Mein Konto* (Passwort, zweiter Faktor, Sitzungen, OIDC, Profile und Freigaben – ersetzt den Reiter *Freigabe*); *Einstellungen* mit *Profil-Einstellungen* (Benachrichtigungen und Quarantäne, vorher unter Integrationen) und *System*, jede Kachel mit gleichem Kopf; neuer Reiter *Aktionen* mit Zeitplänen und letzten Aktionen; Verlauf speichern (CSV mit Filter) und löschen (Besitzer, nach Art und Alter) | 0.41 |
| ASUS: Aktionen und lesbarer Konfig-Vergleich | Gastnetze (klassisch, wlX.Y) ein/aus mit Zurückschalten und Zeitplan, Neustart über applyapp.cgi; bei „Gastnetz Pro“ (SDN) nur Anzeige; Einstellungsdatei (CFG, HDR1/HDR2) entschlüsselt: Änderungen als sortierte `name=wert`-Zeilen, Download als Text, Passwörter/Schlüssel maskiert mit Prüfsumme, „unverändert“ trotz Zufallsbytes erkannt | 0.42 |
| VLAN-Plan: VMs und Container | Im Plan-Modus geplantes VLAN-Tag je VM/Container (Klick auf den Gast), Anzeige „alt → neu“, eigener Abschnitt in der Umstellungsliste („in Proxmox umstellen“), erledigt sich, sobald Proxmox das neue Tag meldet; Prüfung des Host-Ports mit den geplanten Tags; Abschließen/Verwerfen und PDF berücksichtigen die Gäste | 0.43 |
| Leitungswerte der FRITZ!Box | DSL über TR-064 (Sync-Rate, möglich, Störabstand, Dämpfung, CRC/FEC, Neusynchronisierungen), Kabel/DOCSIS über die Weboberfläche alle 15 Minuten (alle Kanäle mit Pegel, MSE/MER, Fehlern; Abmeldung danach, eine Stunde Pause nach abgelehnter Anmeldung); Hinweise nach Richtwerten auf der Karte und unter *Braucht Aufmerksamkeit*, Benachrichtigung „Leitung verschlechtert“, Störabstand im Verlauf (anheftbar, Einheit dB), Prometheus-Metriken | 0.44 |
| Portfreigaben und UPnP | Eigener Reiter: Freigaben und UPnP-Weiterleitungen aus FRITZ!Box (TR-064, alle 5 min), ASUS (Virtueller Server + UPnP-Liste), OpenWrt (DNAT + luci-app-upnp), MikroTik (dst-nat), OPNsense (Destination NAT ab 25.7) und UniFi; Gerät hinter der Ziel-IP, riskante Dienste markiert, Notiz, CSV; neue bzw. umgebogene Freigaben markiert bis zum Bestätigen, in der Übersicht und als Benachrichtigung; Abschnitt im Gerätedialog | 0.45 |
| Nachbesserungen | Reiterleiste bricht in eine zweite Zeile um statt seitlich zu scrollen; Integrationskacheln rücken nach oben auf (keine Lücken mehr); FRITZ!Box-Portfreigaben robuster (Standardverbindung zuerst, Lesen ohne Eintragsanzahl) und mit sichtbarem Grund, wenn die Liste fehlt (fehlendes Recht „FRITZ!Box Einstellungen“, Box ohne Abfrage); UPnP-Fehler 401 („Aktion fehlt“) gilt nicht mehr als abgelehnte Anmeldung | 0.45.1 |
| FRITZ!Box-Portfreigaben aus der Weboberfläche | Seit FRITZ!OS 7 liegen die Freigaben je Gerät nicht mehr in der TR-064-Tabelle: díktyo liest die Seite *portoverview* (eingerichtete Freigaben, UPnP/PCP-Ports, Exposed Host) alle 15 Minuten, mit einer gemeinsamen Anmeldung für Kabelwerte und Portfreigaben; abschaltbar; zusammengeführt mit der TR-064-Tabelle | 0.45.2 |
| REST-API mit Tokens | Persönliche API-Tokens (*Mein Konto → API-Tokens*): nur lesen oder lesen und ändern, optional ein Profil, Ablauf, „zuletzt benutzt“; nie mehr Rechte als das Konto; Konto-, Admin- und Sicherungsbereiche nur im Browser; Swagger-Oberfläche `/api/docs`, OpenAPI `/openapi.json`; Kennzahlen je Profil `/api/profiles/{id}/stats` für gethomepage und Home Assistant | 0.46 |
| Einstellungsseite neu geordnet | Volle Breite, Updates ganz oben, Benachrichtigungen (Profil) und E-Mail-Versand (System) in einer Kachel nebeneinander, Systemkacheln in Spalten | 0.46.1 |
| MCP-Server für KI-Assistenten | `/mcp` (Streamable HTTP, zustandslos), Anmeldung mit API-Token, nur lesend; Werkzeuge: Profile, Netzstatus, Geräte suchen, Gerätedetails, IP/MAC/Hostname nachschlagen, Subnetze, Änderungsverlauf, Portfreigaben; Anleitung für Claude Code, Claude Desktop und LM Studio | 0.47 |
| Sicherheits-Check mit Punktzahl | Reiter *Sicherheit*: Punktzahl 0–100 aus sieben Prüfungen (aus dem Internet erreichbare Dienste und UPnP, riskante Dienste im Heimnetz, Firmware-Updates, IoT/Kameras nicht getrennt, Gastnetz mit Heimnetz-Zugriff (ASUS), unbekannte Geräte, Konten ohne 2FA/offene Registrierung); „nicht prüfbar“ ohne Abzug; Befunde quittierbar mit Notiz; stündliche Prüfung, Tagespunktzahl im Verlauf, Benachrichtigung bei neuen Befunden, Übersicht, PDF, `/stats`, MCP-Werkzeug | 0.48 |
| Doppelte IP-/MAC-Adressen und Webhook | Live-Erkennung aus Netzscan und Router-Listen (ip_claims): eine IP gleichzeitig bei mehreren MACs, eine MAC gleichzeitig mit mehreren IPs; DHCP-Wechsel und Repeater/Access Points ausgenommen; dazu doppelte Einträge der Dokumentation; im IPAM, in der Übersicht und als Benachrichtigung. Neuer Benachrichtigungsweg Webhook (JSON per POST, optional HMAC-SHA256-Signatur) | 0.49 |
| Verfügbarkeitsbericht als PDF | Je Monat für Infrastruktur und Wachliste: Verfügbarkeit, Ausfälle mit Beginn/Ende/Dauer, Ausfallzeit je Tag, mittlere und höchste Antwortzeit (neue Tageswerte `rtt_daily`, weil die Rohwerte nur Tage bleiben), Internet-Speedtests; Monatsauswahl unter *Erreichbarkeit & Firmware*, Versand am Monatsersten als E-Mail-Anhang, MCP-Werkzeug | 0.50 |
| Quarantäne und Internetsperre über OPNsense/MikroTik | Quarantäne sperrt über die Integration, in deren Netz das Gerät liegt (FRITZ!Box, OPNsense mit Alias, MikroTik; bei Überschneidung FRITZ!Box), IP-Wechsel und Freigabe über dieselbe Integration; MikroTik-Internetsperre über Adressliste mit Block-Regel (selbst angelegt oder von díktyo ganz oben in der Forward-Kette), ohne Regel bricht die Sperre ab | 0.51 |
| Topologie: Filter und Suche | *Zeigen*: nur Infrastruktur, nur offline, Standort (mit Unter-Standorten), VLAN, eigene Gruppe oder Tag – Treffer plus abgeblendeter Weg nach oben, eigene Anordnung; Netzplan-Export wahlweise nur für den Ausschnitt. Suche nach Name/IP/MAC/Hostname mit Markierung (auch in Gruppen) und Sprung zum Treffer | 0.52 |
| Dienst-Prüfungen (HTTP/HTTPS/TCP) | Je Gerät: HTTP/HTTPS mit erwartetem Status und Suchwort, TCP-Port; Antwortzeit, Verfügbarkeit, gestört nach zwei Fehlschlägen; TLS-Ablauf (Warnung 14 Tage vorher), strenge Zertifikatsprüfung wählbar; Benachrichtigungen, Übersicht, Prometheus, Sicherung | 0.53 |
| Verbindungsqualität und Bufferbloat | Dauermessung von Antwortzeit, Jitter und Paketverlust zu festen Zielen (Router, 1.1.1.1, DNS; änderbar), Meldung bei Verschlechterung, Diagramme, Traceroute auf Knopfdruck (tracepath/traceroute/Ping-TTL, bekannte Geräte benannt); Speedtest misst die Antwortzeit unter Last und bewertet Bufferbloat (A+ bis F) | 0.54 |
| Passive DHCP-Erkennung | Hintergrunddienst liest DHCP-Anfragen im eigenen Segment mit (Raw-Socket mit BPF-Filter, nur lesend): neue Geräte sofort im Posteingang, bekannte mit Hostname und online; Betriebssystem-Schätzung aus Option 55/60, Rohwerte am Gerät, Regeln mit Feld *DHCP*, Fingerbank mit DHCP-Werten; Tafel im Reiter *Netzscan* | 0.55 |
| DHCP-Leases einlesen | Neue Integration *DHCP-Leases*: Lease-Datei per SSH (dnsmasq/OpenWrt, Pi-hole v5, ISC dhcpd inkl. pfSense/OPNsense, Kea-CSV; übliche Pfade automatisch), Kea Control Agent (REST) oder HTTP; Format automatisch; neue Geräte in den Posteingang, IP/Hostname bekannter Geräte aktuell, Online-Status unberührt. Pi-hole v6/AdGuard übernehmen ihre Leases ebenso. Behoben: Integrationsabfragen haben bei bekannten Geräten die Scan-Beobachtungen (Ports, mDNS, UPnP) überschrieben | 0.56 |
| Regeln | „Wenn Gerät offline bzw. Dienst-Prüfung gestört seit N min, dann Aktion“ (Neustart, PoE, Switch-Port und Steckdose mit automatischem Wiedereinschalten nach 1 min, VM/Container, Aufwecken); einmal je Ausfall, Pause, Tageslimit, nicht bei offline-Uplink oder Massenausfall, Aussperr-Schutz; Protokoll, Benachrichtigung, Liste im Reiter Aktionen und im Gerätedialog, Sicherung | 0.57 |
| Regeln für neue Geräte | Im Posteingang: Bedingungen Hersteller, Name, MAC-Präfix, Netz, erkannte Art, Betriebssystem (DHCP), zufällige MAC → Art, Standort, Tags, Topologie-Gruppe, übernehmen/ignorieren (ohne Meldung), Quarantäne nie/immer, Wachliste; greift beim ersten Auftauchen vor der Quarantäne, erste passende Regel gilt, Vorschau, nachträglich auf den Posteingang anwendbar, „Regel daraus …“ am Gerät, Sicherung | 0.58 |
| NAS-Integration | Synology DSM (Web-API), TrueNAS (REST mit API-Schlüssel), Unraid 7.2+ (GraphQL): Modell, Version, Auslastung, Volumes/Pools mit Zustand und Belegung, Laufwerke mit Temperatur/Zustand, Dienste/Container, Warnungen des NAS; Probleme auf Karte und Übersicht, einmal gemeldet; DSM-Update als Firmware-Hinweis; Prometheus | 0.59 |
| Zigbee2MQTT / Z-Wave JS | Funkgeräte über MQTT (bridge/devices, Verfügbarkeit, LQI; Netzkarte alle 6 h mit Elternrouter; Z-Wave JS UI getNodes) als Geräte ohne IP; neue Verbindungsart „Funk“ in Topologie, Export und Gerätedialog, Gruppe „Funkgeräte“, LQI am Knoten; Online-Status, Meldung neuer Funkgeräte | 0.60 |
| VPN-Netze | Tailscale (API), Headscale (API), tailscale status per SSH (direkt/DERP-Relay), ZeroTier (Central-API, optional lokale API für direkt/Relay): Teilnehmer mit VPN-Adressen, System, Version, online, Schlüsselablauf; bekannte Rechner bekommen die VPN-Adresse, unbekannte werden Geräte am „VPN-Netz“ (neuer Typ, Verbindungsart VPN); Ablauf in der Übersicht und als Meldung | 0.61 |
| ntopng | Aktive Hosts (REST v2, API-Token oder Passwort) mit Datenmenge, Flows, Alarmen; Live-Rate je Richtung aus den Byte-Zählern fließt in Topologie-Durchsatz, Gerätedialog und „Gerade aktiv“; Top-Talker auf der Karte, Geräte mit Alarmen in der Übersicht | 0.62 |
| Integrationen parallel abfragen | Hintergrunddienst fragt bis zu sechs Integrationen gleichzeitig ab (auch Konfigurations-Backups); Belegung in der Datenbank verhindert doppelte Abfragen (auch „Jetzt abfragen“); Dauer der letzten Abfrage, laufende Abfrage und Hänger (ab 3 min, Zigbee 5 min) auf der Karte, Hänger als Störung mit Meldung nach 15 min | 0.63 |
| WLAN-Kanäle und Nachbarnetze | FRITZ!Box (TR-064 + Seite „Funkkanal“ alle 15 min) und ASUS (nvram-Kanal, bei „Auto“ tatsächlicher Kanal; Nachbarsuche optional alle 30 min): Tafel „WLAN-Kanäle“ mit Belegung je Kanal, Nachbarliste, Warnungen (eigene Geräte gleich/überlappend, 2,4-GHz-Kanal außerhalb 1/6/11/13, kräftige überlappende Nachbarn, volle 5-GHz-Blöcke) und abgestimmtem Kanalvorschlag (DFS markiert, 165–177 ausgeschlossen); rote Warnungen in der Übersicht | 0.64 |
| Auffälligkeiten | lernt je Messreihe Mittelwert und Streuung je Tages- und Wochenstunde (Datenraten logarithmisch, rückwirkend aus gespeicherten Messwerten), prüft alle 15 min die letzte halbe Stunde (zwei Treffer hintereinander, nur nach oben, Mindestabstand); Anwesenheitsprofil je Gerät aus dem Online-Verlauf (ungewohnte Zeit, ungewohnt abwesend); neue offene Ports; anderer DHCP-Fingerabdruck zu bekannter MAC; „ist normal“ lernt mit, „nicht mehr melden“ schließt aus, Empfindlichkeit; Tafel im Verlauf, Übersicht, Benachrichtigung „Auffälligkeit“; Datenrate je Gerät wird dafür als Messreihe gespeichert | 0.65 |
| Link Aggregation | Anschluss mit mehreren Leitungen (LACP/802.3ad oder statisch, bis 8, nur LAN) je mit Port an beiden Enden; Ports belegt und als „LAG“ markiert; Topologie mit Doppellinie „LAG 2×1G“ und Summe des Durchsatzes (auch bei umgedrehter Richtung am Gateway); Abschaltsperre schützt jede Leitung; Sicherung, Export; ASUS-Karte zeigt, ob Link Aggregation an ist (nvram `lacp_enabled`) | 0.66 |
| Veraltete Port-Belegung | Port einer automatisch erkannten Verbindung wird frei, wenn dort ein anderes Gerät gemeldet wird (nach 30 min ohne Bestätigung) oder 7 Tage keine Quelle sie meldet; ignorierte Geräte verlieren erkannte Verbindungen; FRITZ!Box trägt ihren LAN-Port zum übergeordneten Switch nach | 0.66.1 |
| Aufgeräumte Oberfläche | Leiste über den Profil-Tabs entfernt (Teilen, Einstellungen, Bearbeiten, Löschen jetzt auf der Profilkarte); „Ignorierte Geräte“ als zuklappbare Kachel, bleibt beim Arbeiten offen; Einstellungen neu geordnet (Updates so breit wie Quarantäne, „Melden bei“ neben den Kanälen, Erkennung und KI-Recherche gleich groß, Sicherung neben OIDC) | 0.67 |
| FRITZ!Box-Port zum Switch | erkennt den eigenen LAN-Port der FRITZ!Box zum übergeordneten Switch auch, wenn sie nur die Geräte dahinter an diesem Port meldet (Mehrheit der Geräte hinter dem Switch); diese Geräte werden nicht mehr an die FRITZ!Box umgehängt | 0.67.1 |
| VLAN-Plan: Logik und Prüfung | Dosen/Patchfelder aus der Verkabelung an den Ports; VMs/Container in mehreren VLANs (alle Netzwerkkarten aus Proxmox); Reihenfolge der Umstellung gegen Aussperren mit Warnung bei verlorenem Verwaltungs-VLAN; Prompt zum Prüfen durch eine KI (ohne KI-Aufruf); Plan-Beschreibung bearbeitbar; Hinweise zweisprachig | 0.68.0 |
| VLAN-Plan: Port-Dialog | Klick auf einen Port öffnet einen Dialog mit „kein Mitglied (Forbidden) / Untagged / Tagged“ je VLAN (Tags lassen sich wieder entfernen), Strg/Umschalt-Klick für mehrere Ports; Legende; ✎ für geänderte und ⚠ für Ports mit Hinweis | 0.68.1 |
| Themes | Darstellung je Benutzer unter *Mein Konto*: **HUD** (Original) und **Graphit** (ruhiges Anthrazit, kein Leuchten, Akzent Iris-Blau); Farben als CSS-Variablen, Topologie und Diagramme folgen dem Theme | 0.69.0 |
| Verlauf löschen verständlich, Datenbank-Übersicht | der letzte Online/Offline-Stand je Gerät bleibt nach dem Löschen unsichtbar (nicht mehr als scheinbar nicht gelöschter Eintrag); Dialog nennt vorher und nachher, was bleibt; 90-Tage-Aufräumung mit richtigem Zeitformat und ohne den letzten Stand zu verlieren; *System → Datenbank* mit Größe, Tabellen, Aufbewahrung und „Platz freigeben“ | 0.69.1 |
| Übersicht klarer (alle Themes) | eine Einheit je Feld; WAN als Flächendiagramm mit linearer Achse und Aktuell/Ø/Spitze; Speedtest als Auslastungsbalken zur Leitung mit Ping-/Jitter-Verlauf und Bufferbloat-Note statt Tachos; Geräte online als Statusleiste mit Offline-Liste (IP, zuletzt gesehen); Chips mit Zählern bei „Braucht Aufmerksamkeit“; „Gerade aktiv“ als Raster; größere Beschriftungen | 0.70.0 |
| Passwortmanager nicht mehr ausgelöst | nach einem Update aus der Oberfläche bot Bitwarden an, Zugangsdaten zu speichern (Neuladen mit gefüllten Geheimnisfeldern); Felder vor dem Neuladen geleert, Geheimnisse für Geräte und Dienste (SMTP, OIDC, Backup-Passphrase, API-Schlüssel, ntfy/Webhook, Telegram, Integrationen) für Bitwarden, 1Password und LastPass als „nicht speichern“ markiert | 0.70.1 |
| Theme „NOC“ | tiefes Schiefer (#0B0F17, Karten #121826, Rand #1E293B), Grün/Amber/Rot nur für Zustände, Datenreihen Himmelblau/Violett, Posteingang und neue Geräte in Amber; teilt sich die flache Form mit Graphit | 0.71.0 |
| NOC ist Standard | neue Konten, Anmeldeseite und Konten ohne eigene Wahl zeigen NOC; HUD wird jetzt ausdrücklich gespeichert und bleibt wählbar | 0.72.0 |
| Topologie B | zweiter Reiter: Infrastruktur als Graph von oben nach unten, Endgeräte je Gerät und Verbindungsart als Gruppen-Karte (Zähler oder Raster aus Mini-Kacheln, offline zuerst und rot), Werte als Pille auf der Linie, Liste rechts mit Filter und Sortierung, Suche klappt Gruppen auf | 0.73.0 |
| WLAN-Signal in Topologie B | Signalstärke je WLAN-Gerät aus ASUS, OpenWrt, MikroTik und Omada: Balken und dBm auf der Kachel (grün/gelb/rot), sortierbare Spalte in der Liste, Zeile in der Geräteleiste; nur frische Werte, nicht bei Offline-Geräten | 0.73.1 |
| Matter / Thread | Funknetz-Integration liest den Matter-Server (Home-Assistant-Add-on, WebSocket Port 5580): Thread-Geräte als Funkgeräte am Thread-Netz bzw. an ihrem Thread-Router (RLOC16), Signal in dBm (Topologie B, Karte schwächstes zuerst), Rolle; Matter über WLAN/LAN per MAC/IP vorhandenen Geräten zugeordnet; Gerätetyp aus dem Matter-Gerätetyp | 0.74.0 |
| Bitwarden beim Update, Symbole | Passwortfelder mit gespeichertem Geheimnis bleiben leer (Platzhalter, „löschen“), damit Passwort-Manager keine ausgefüllten Felder sehen; Mesh-Symbol (EBM68 u. a.) neu gezeichnet, Kreise in Lautsprecher, Klingel, Hub, Gerät, Sensor und Standort-Gruppe korrigiert | 0.74.1 |
| Profilbild | Foto oder Logo je Profil (Profil-Einstellungen), größere Profilkarten mit Bild bzw. Initialen, kleines Bild neben dem Profilnamen; im Browser quadratisch zugeschnitten und verkleinert, nur JPEG/PNG/WebP | 0.75.0 |
| Passkeys | Anmelden ohne Passwort mit Fingerabdruck, Gesicht oder Geräte-PIN (WebAuthn): Passkeys in *Mein Konto* anlegen, benennen, löschen; Knopf *Mit Passkey anmelden*; ersetzt Passwort und zweiten Faktor; ohne Zusatzbibliothek (ES256, EdDSA, RS256) | 0.76.0 |
| Netgear-Router und Orbi | Eigene Integration über die SOAP-Schnittstelle der Netgear-App: Modell, Firmware mit Update-Hinweis, verbundene Geräte mit Band, Signal, SSID, Zugangspunkt und Sperre, Orbi-Satelliten als Mesh-Knoten; Port automatisch (5000/80/443); nur lesend | 0.77.0 |
| QNAP und TrueNAS JSON-RPC | NAS-Integration: QNAP QTS/QuTS hero über die Web-API (Systeminfo, Volumes, Laufwerke mit SMART und Temperatur, Firmware-Hinweis); TrueNAS ab 25.04 über JSON-RPC (WebSocket), automatisch mit REST als Rückfall, Schlüssel nur über HTTPS | 0.78.0 |
| pfSense | Neue Integration über das REST-API-Paket (pfrest v2): Schnittstellen mit Traffic, Gateways mit Status/Latenz/Verlust, Clients aus DHCP-Leases und ARP, Portfreigaben; API-Schlüssel oder Benutzer/Passwort; nur lesend | 0.79.0 |
| IPAM ohne Planung, ASUS-Leerantworten, Kopfzeile | IPAM zeigt nur den produktiven Stand (geplante VLANs und leere Plan-Subnetze erst nach „Plan abschließen“, Verwerfen löscht leere Plan-Subnetze mit); ASUS: leere Antwort einer verdrängten Sitzung führt zu neuer Anmeldung bzw. sichtbarem Fehler statt „0 Clients“ (WLAN-Geräte blieben sonst offline), Firmware „__“ behoben; Profilname und -bild über den Reitern entfernt | 0.80.0 |
| TLS mindestens 1.2 | WebSocket-Client (Matter, TrueNAS) und E-Mail-Versand (SMTP) lehnen TLS 1.0/1.1 ab (CodeQL py/insecure-protocol) | 0.80.1 |
| Cisco, generischer Switch, Rack halb, Verkabelungs-Schaubild | SNMP-Profil Cisco (MAC-Tabelle je VLAN, VTP-VLANs/Trunks, CDP, Temperatur/CPU, SNMPv3-Kontext), Einstiege „+ Cisco Switch“ und „+ Generischer Switch“; Rack-Einbauten in halber Breite; Verkabelung mit Switch oben, eingesteckten Kabeln, Ebenen ein-/ausblendbar, Auswahl mit Fluss-Animation; Patchfeld-Ports in einer oder zwei Reihen; Dosen gleich groß | 0.81.0 |
| Telekom Speedport, Vodafone Station, TP-Link Deco/Archer | Drei neue Router-Integrationen (nur lesend): Speedport Smart 3/4 (Status und Geräteliste ohne Passwort, AES-CCM; mit Gerätepasswort WAN-Adressen, Pause nach Sperre), Vodafone Station mit Sercomm- oder Technicolor-Firmware (automatische Erkennung, wirft keine laufende Sitzung hinaus, meldet sich nach jeder Abfrage ab), TP-Link Deco (Mesh-Knoten) und Archer (verschlüsselte LuCI-Anmeldung). Clients, Mesh-Knoten, Firmware und WAN laufen über dieselbe Übernahme wie ASUS/Netgear; WAN-Kachel, Netzqualität und Portfreigaben-Liste kennen die neuen Router. Hersteller des Routers wird gesetzt, auch wenn das Modell nicht im Katalog steht. |
| SNMP-Profile HPE Aruba, D-Link, Ubiquiti | Neue Hersteller-Profile für den SNMP-Switch: HPE Aruba (ProCurve/AOS-S, AOS-CX, Instant On – Enterprise 11, 14823, 47196; CPU bzw. Temperatur), D-Link (DGS/DES; CPU und Temperatur) und Ubiquiti EdgeSwitch (FASTPATH: Inventar und Temperatur). Erkennung auch über die Systembeschreibung; Hinweise zum Einschalten von SNMP und zu Schreibrechten je Hersteller (deutsch und englisch). |
| Kameras und Rekorder (ONVIF) | Neue Integration „+ Kameras (ONVIF)“ für Reolink, Hikvision, Dahua, Axis, Tapo und andere: mehrere Adressen je Integration (mit Port, Reolink 8000), WS-UsernameToken-Anmeldung in der Uhrzeit der Kamera, Hersteller, Modell, Seriennummer, Firmware, MAC, Hostname und Zahl der Videokanäle (NVR). Kameras werden per MAC/IP zugeordnet oder als Typ Kamera in den Posteingang gelegt; eine falsch gehende Kamera-Uhr wird angezeigt. Nur lesend, keine Bilder. Treibername im Kartenkopf übersetzt. |
| Drucker (SNMP, Printer-MIB) | Neue Integration „+ Drucker“: mehrere Adressen, Modell, Seriennummer, MAC, Zustand, Seitenzähler, Füllstände von Toner/Tinte/Trommel (Resttonerbehälter als freier Platz) mit Farbbalken und aktuelle Druckermeldungen. Drucker werden zugeordnet oder als Typ Drucker in den Posteingang gelegt. Neues Ereignis „Drucker: Toner/Tinte knapp“ (≤ 10 %, einmal je Absinken); Ereignis „USV“ für die NUT-Integration vorbereitet. |
| Ubiquiti EdgeRouter, Synology Router (SRM) | Zwei weitere Router (nur lesend): EdgeRouter über die Web-API von EdgeOS 1.10/2.x (Modell, Hostname, Schnittstellen mit Beschreibung/Adresse, DHCP-Leases und feste Zuordnungen als Clients, Firmware mit Update-Hinweis; Abmeldung nach jeder Abfrage) über den MikroTik/OPNsense-Weg; Synology Router RT2600ac/RT6600ax/WRX560 mit Mesh-Punkten, Clients mit Band, Signal, Gastnetz und Mesh-Punkt, Internet-Status über den ASUS/Netgear-Weg. Beide kennen WAN-Kachel, Netzqualität und Portfreigaben-Namen. |
| VMware ESXi / vCenter, XCP-ng | Zwei weitere Hypervisoren (nur lesend), übernommen wie Proxmox: ESXi bzw. vCenter über die vSphere-API (Hosts mit Version, Hardware und Portgruppen-VLANs; VMs mit MAC, Portgruppe, VLAN, IP über die VMware Tools und Gastbetriebssystem) und XCP-ng/XenServer über XAPI (Pool-Hosts, VMs mit MAC, Netzwerk, VLAN-Tag, IP und Betriebssystem aus den Gast-Werkzeugen; Pool-Mitglied leitet auf den Master um). VMs hängen „virtuell“ am Host und erscheinen im VLAN-Plan. |
| USV über NUT | Network UPS Tools (upsd, TCP 3493) als Integration: alle USVs eines NUT-Servers (Raspberry Pi, Proxmox, Home-Assistant-Add-on, Synology/QNAP/TrueNAS/Unraid) mit Zustand, Ladung, Restlaufzeit, Last, Leistung, Spannung, Temperatur, Modell und Akku-Datum; je USV ein Gerät vom Typ USV mit Leistungsverlauf. Stromausfall (auf Akku), Akku schwach, Strom zurück und „Akku tauschen“ kommen als Benachrichtigung „USV“. Nur lesend. |
| Fehlende Buttons nachgetragen | Fünf Integrationen ließen sich nicht anlegen, weil der Button fehlte: *+ Zigbee / Z-Wave / Matter (Thread)*, *+ NAS*, *+ DHCP-Leases*, *+ VPN-Netz*, *+ ntopng*. Ein Test stellt jetzt sicher, dass jede Integration einen Button hat. Bei Funknetzen springt der Port mit der Wahl „Matter / Thread“ auf 5580. |
| Internetanbieter, Tailscale-Zugang | Internet-Knoten der Topologie (A und B) zeigt den **Anbieter**: Katalog mit über 130 Anbietern in 25 europäischen Ländern (Name, Kürzel, Markenfarbe; Starlink und „Anderer Anbieter“ länderübergreifend), dazu Anschlussart, **gebuchte Bandbreite**, Tarif und Vertragsende; Klick auf den Knoten öffnet den Dialog. Markenlogos liefert díktyo nicht mit – ein eigenes Logo lässt sich hochladen (PNG/JPEG/WebP/SVG, geprüft, bleibt in der eigenen Datenbank). Tooltip vergleicht Leitung und Vertrag in Prozent. **Tailscale**: Subnetz-Router mit ihren Routen, Exit-Nodes und noch nicht freigegebene Routen auf der Karte; Hinweis, wenn kein Subnetz-Router das Heimnetz erreichbar macht. |
| WLAN-Kanäle verständlicher | Tafel *WLAN-Kanäle* neu: je eigenem Funknetz eine **Ampel** in Klartext (frei, kaum belegt, belegt, stark belegt, unbekannt) mit Begründung und Vorschlag; **Spektrum** je Band wie in WLAN-Analyse-Apps (jedes Netz als Hügel über seiner Kanalbreite, Höhe = Signal; eigene farbig, eigene andere Geräte gestrichelt, Nachbarn grau). Gast-/IoT-SSIDs derselben Hardware zählen als eigen (BSSID). Ohne Nachbardaten heißt es „unbekannt“ statt „passt“, mit Hinweis, wie man sie bekommt (ASUS-Nachbarsuche einschalten). FRITZ!Box: Nachbarliste wird an mehreren Stellen der Weboberfläche gesucht, die gefundene gemerkt; fehlt sie, zeigt der Hinweis den Aufbau der Antworten (ohne Werte). |
| Weltkarte, animierte Anmeldung | Neuer Reiter **Weltkarte**: VPN-Teilnehmer (Tailscale/Headscale/ZeroTier, Ort aus der öffentlichen Adresse, sonst ungefähr über das Relay), Gegenstellen aus ntopng (wohin Geräte wie Alexa verbinden) und – nur für Administratoren – Zugriffe auf díktyo selbst (MCP, API-Token, Browser, Anmeldungen, Fehlversuche rot) als Punktkarte mit animierten Bögen vom eigenen Standort; Länderliste und Detailtabelle mit Netzbetreiber (z. B. „Anthropic, PBC“). GeoIP aus lokaler MMDB-Datei (eigener Leser, ohne Abhängigkeit): vorhandene Systemdatei, eigene Datei in `data/geoip` oder DB-IP Lite auf Knopfdruck (CC BY 4.0). Zugriffszählung je Absender/Programm ohne Pfade, 30 Tage, abschaltbar; hinter Proxy/Tunnel aus X-Forwarded-For/CF-Connecting-IP (nur von Proxys im eigenen Netz). Anmeldeseite mit animiertem Netz-Hintergrund (eigener Canvas-Code, ruht bei „Bewegung reduzieren“). |
| Verbindungstabelle als Quelle | MikroTik (`/ip firewall connection`) und OPNsense (Firewall-States) liefern auf Wunsch die Gegenstellen im Internet für die Weltkarte – Option *Verbindungen für die Weltkarte lesen*, höchstens alle 5 Minuten. Je Gegenstelle Datenmenge (MikroTik), Verbindungen, Ziel-Ports und beteiligte Geräte mit Namen („von Echo Küche“); Verbindungen aus dem Internet herein (Portfreigaben) sind markiert. Ist die Tabelle nicht lesbar, bleibt die letzte Liste stehen und der Grund steht auf der Karte. |
| Verkabelung drucken | Knopf *Drucken*: Schaubild wie dargestellt, hell, A4 quer, auf eine Seite eingepasst (Kabel bleiben deckungsgleich), Kabelwege-Liste auf Seite 2. Port-Kästchen bei Switch, Router, Patchfeld und Dose einheitlich groß; Karten zeigen den Gerätetyp (z. B. Mesh-Router statt immer „Switch“), Überschrift „Switches und Router“. |
| ntopng 7 | Abfrage brach mit „Broken pipe“ ab: ntopng 7 schließt HTTPS-Verbindungen nach jeder Antwort. Jetzt eigene Verbindung je Anfrage (kein Keep-Alive). Hilfetext nennt den echten Weg zum Token (*Manage Users → Bearbeiten → Auth. Token*) und HTTPS-Port 3001. |
| Weltkarte: Gegenstellen gespeichert | Die Gegenstellen aus ntopng und der MikroTik/OPNsense-Verbindungstabelle gingen beim Speichern des Abfrageergebnisses verloren – die Karte blieb leer. Jetzt bleiben sie erhalten (Test über den echten Abfrageweg). Eigener Standort bei DS-Lite über die IPv6-Adresse der FRITZ!Box. Abstand unter „Zugriffe auf díktyo“. |
| ntopng-Warnungen, Reiter, Weltkarte sparsam | ntopng: Warnungen der letzten 24 h (Flow/Host) alle 5 Minuten, je Art zusammengefasst mit Geräten unter Sicherheit und im MCP `security_check`, Kennzahlen (Flows mit Warnung/Fehler, auffällige Hosts) und Top-Anwendungen auf der Karte; Topologie A/B in einem Reiter mit Umschalter; Ausgabe und Integrationen (hervorgehoben) rechts; Weltkarte: langsamere Animation nur für die 20 größten Orte, stille Punktkarten-Ebene, Pause außerhalb der Sicht, Schalter *Animation* | 0.93.0 |
| Hilfe-Suche, ntopng Live-Warnungen | Lupe oben rechts (auch `/`, Strg+K): Reiter, Seiten, Integrationen und Abschnitte der Anleitung mit Weg in díktyo und Link auf GitHub, Enter öffnet direkt den Integrationsdialog; Index aus Anleitung/README im Browser. ntopng: Warnungen aktiver Flows (wie „Live Flows“), Hinweise eingeklappt, Router mit NAT markiert; doppelte IPs: bestätigtes Gerät gewinnt (auch Weltkarte). CodeQL: Adresszeilen-Wert nicht mehr in HTML | 0.94.0 |
| ntopng-Warnungen sofort | *Jetzt abfragen* und das erste Abfragen nach einem Update lesen die ntopng-Warnungen sofort statt erst nach bis zu 5 Minuten | 0.94.1 |
| Matter-Bridges | Geräte hinter einer Matter-Bridge (z. B. Türschloss hinter einem SwitchBot Hub) werden eigene Geräte am Gerät der Bridge (Verbindungsart Funk), die Bridge wird Smart-Home-Hub; Tasmota-Endpunkte (gleiche MAC) zählen nicht doppelt; Matter-Bezeichnungen aus Null-Bytes werden ignoriert; Karte zeigt „Hinter Bridges“. Getestet mit Matter-Server 9.3 (matter.js) | 0.95.0 |
| Intro-Video | 80-Sekunden-Rundgang von der Anmeldung durch alle Reiter mit Schriftzügen und Zooms, auf Deutsch und Englisch (`docs/media`), GIF-Ausschnitt in der README; aufgenommen an einer anonymisierten Kopie eines echten Heimnetzes | 0.95.1 |
| VPN-Standorte | Tailscale: Standort-Verbindungen (z. B. Ferienhaus) überwachen – direkt oder Relay, Laufzeit per `tailscale ping`, Datenmenge je Teilnehmer, Wegwechsel im Verlauf, Feld *VPN-Standorte* in der Übersicht, Diagramme im Gerätedialog, Benachrichtigung *VPN-Standort* (5 min getrennt, 30 min nur Relay, Entwarnung) | 0.96.0 |
| pypdf 7 | Abhängigkeit pypdf auf ≥ 7.2 angehoben (Dependabot-Hinweis GHSA-vxwm-8m4v-3m2w: hoher Speicherverbrauch durch präparierte CMap-Einträge). díktyo liest nur selbst erzeugte PDFs, war also praktisch nicht angreifbar; Bericht, Poster, Etiketten und Verfügbarkeitsbericht geprüft | 0.96.1 |
| MikroTik und Sprache | MikroTik über die RouterOS-API (Port 8728/8729, RouterOS 6 und 7) als Standard, REST weiter wählbar, kein SSH-Backup mehr (RouterOS hat eigene Backups); alle Server-Meldungen, Aktionen, Diagnosen und gespeicherten Fehler auf Englisch, wenn Englisch gewählt ist (auch in Benachrichtigungen), Test gegen fehlende Übersetzungen; automatisch erzeugte Gerätenamen auf Englisch | 0.33.1 |
| Netzplan-Export | Topologie als SVG, PNG (doppelte Auflösung), draw.io (Geräte mit IP/MAC/Typ/Modell/Standort als Eigenschaften) und Poster-PDF A4–A0 mit Schriftfeld, wahlweise auf A4 gekachelt mit Überlappung und Blattnummern; Gruppen aufklappbar; in Topologie und Ausgabe | 0.33 |

## 2. Noch offen aus dem ursprünglichen Plan

| # | Inhalt | Anmerkung |
|---|---|---|
| ~~P2.4~~ | ~~Weitere Integrationen: Netgear (Smart Switches/Router), devolo (Powerline)~~ | erledigt: Docker (0.16), Netgear (SNMP-Profil) und devolo (0.38) |
| ~~P2.8~~ | ~~Passive DHCP-Erkennung (Fingerprinting aus DHCP-Anfragen)~~ | erledigt in 0.55 (Lauscher im eigenen Segment) und 0.56 (DHCP-Leases aus dnsmasq, ISC, Kea, Pi-hole/AdGuard – Idee aus NetAlertX) |
| ~~Phase 3~~ | ~~REST-API mit Tokens~~ (0.46), ~~Änderungsverlauf zwischen Scans~~ (0.14), ~~Kabel- und Patchpanel-Dokumentation~~ (0.29), ~~Prometheus-Endpunkt~~ (0.31) | erledigt |

## 3. An echter Hardware noch zu testen

| Integration / Funktion | Stand | Wer |
|---|---|---|
| UniFi (inkl. Live-Raten je Client über stat/sta, Aktionen Neustart/PoE) | nach offizieller API gebaut, gegen nachgebildeten Controller getestet | Tester |
| MikroTik (RouterOS-API, SNMP v2c/v3 und REST, inkl. Live-Raten: WLAN-Registrierungen, Kid Control) | API-Protokoll gegen nachgebildeten Server über echten Socket getestet (inkl. Anmeldung vor 6.43); Rückmeldung des Testers: REST-Zugang scheiterte (Port spricht kein HTTPS) – mit 0.33.1 API als Standard | Tester |
| Omada (inkl. Live-Raten je Client, Aktionen PoE/Neustart) | nach Open-API-Doku gebaut, gegen nachgebildeten Controller getestet | offen |
| Shelly / Tasmota | gegen nachgebildete Geräte (Gen1, Gen2/3, Tasmota) getestet | Nutzer |
| Pi-hole / AdGuard Home | gegen nachgebildete APIs (Pi-hole v6/v5, AdGuard) getestet | Nutzer |
| Netgear (SNMP-Profil: Inventar-, Temperatur-OIDs) | gegen simulierten SNMP-Agenten getestet; die Netgear-OIDs stammen aus der FASTPATH-MIB, an echten Switches ungeprüft | Nutzer mit Netgear |
| Netgear-Router / Orbi (SOAP) | gegen nachgebildete SOAP-Antworten nach der Beschreibung der Netgear-App-Schnittstelle getestet (GetAttachDevice2, alte Liste, Satelliten); Feldnamen der Satelliten-Antwort je Firmware tolerant gelesen, an echten Routern ungeprüft | Nutzer mit Netgear/Orbi |
| devolo Powerline | Protokoll nach der devolo-Geräte-API (mDNS, Protobuf, Digest) gegen nachgebildete Antworten getestet, noch nicht an echten Adaptern | Nutzer mit devolo |
| VLANs aus UniFi/Omada/OPNsense/MikroTik | nach API-Beschreibungen gegen nachgebildete Antworten getestet; UniFi-Port-VLANs kommen aus der klassischen API (ob der API-Schlüssel dort reicht, ist ungeprüft), Omada-Endpunkt networks-detail aus der Open-API-Spezifikation | Tester mit UniFi/Omada/MikroTik |
| OpenWrt | gegen nachgebildete ubus-Antworten (OpenWrt 24.10, DSA) getestet, noch nicht an einem echten Router; ACL-Beispiel ungeprüft | Nutzer mit OpenWrt |
| ASUS: Gastnetz/Neustart, CFG-Entschlüsselung | Schaltbefehle wie die ASUS-App bzw. bekannte Bibliotheken, gegen nachgebildeten Router getestet (bewusst nicht am echten EBM68); CFG-Format nach dem nvram-Code der Firmware, mit selbst erzeugten Dateien getestet; Gastnetz Pro (SDN) noch nicht schaltbar | Nutzer (EBM68) |
| OPNsense (inkl. Top Talkers), Docker | gegen nachgebildete APIs getestet | Tester |
| Proxmox: Live-Raten je VM, VLAN-Tags der Gäste im VLAN-Plan | gegen nachgebildete API getestet | Nutzer (Proxmox vorhanden) |
| iperf3 zu einem Gerät | gegen nachgebildete iperf3-Ausgabe getestet | Nutzer |
| Portfreigaben: FRITZ!Box (TR-064 GetGenericPortMappingEntry; Weboberfläche data.lua *portoverview* – Feldnamen der eingerichteten Freigaben noch unbestätigt), ASUS (vts_rulelist, get_upnp_array), OpenWrt (uci firewall, luci.upnp), MikroTik (ip/firewall/nat), OPNsense (firewall/d_nat, ab 25.7), UniFi (rest/portforward) | gegen nachgebildete Antworten getestet; ASUS-UPnP-Liste und OPNsense-Feldnamen nach Firmware/Version unterschiedlich, tolerant ausgewertet | Nutzer/Tester |
| Sicherheits-Check: ASUS-Gastnetz „Zugriff auf Intranet“ (nvram wlX.Y_lanaccess) | gegen nachgebildete Antworten getestet; Name der Einstellung je nach Firmware zu bestätigen | Nutzer/Tester |
| Passive DHCP-Erkennung | Pakete und BPF-Filter gegen nachgebildete Rahmen getestet (Filter identisch mit `tcpdump -dd`); Fingerprint-Tabelle mit verbreiteten Mustern, Trefferquote im echten Netz offen; Rechte im LXC/Docker | Nutzer |
| DHCP-Leases (SSH, Kea, HTTP; Pi-hole v6/AdGuard-Leases) | Formate gegen Beispieldateien getestet, SSH und Kea nachgebildet; Pfade und Rechte auf echten Servern (OpenWrt, pfSense/OPNsense, Kea) offen | Nutzer/Tester |
| Regeln (Gerät offline / Dienst gestört → Aktion) | Auslösung, Bremsen und Zurückschalten gegen nachgebildete Switch-Aktionen getestet; im echten Netz offen, ob die Wartezeit von 3 min zu den Ausfällen passt | Nutzer |
| NAS (Synology, TrueNAS, Unraid) | nach den Schnittstellen-Beschreibungen gegen nachgebildete Antworten getestet; Unraid-GraphQL-Felder je Version tolerant ausgewertet | Nutzer/Tester mit NAS |
| NAS: QNAP (QTS-Web-API) und TrueNAS JSON-RPC | gegen nachgebildete Antworten nach den Schnittstellen-Beschreibungen getestet (QNAP-Feldnamen wie in der QNAP-App/qnapstats, Volumen-Status tolerant); an echten Geräten ungeprüft | Nutzer mit QNAP / TrueNAS 25.04+ |
| pfSense (pfrest v2) | gegen nachgebildete Antworten nach der pfrest-Dokumentation getestet; an einer echten pfSense ungeprüft | Nutzer mit pfSense |
| Zigbee2MQTT / Z-Wave JS UI | Nachrichtenformate nach Doku gegen nachgebildete MQTT-Sitzung getestet; Netzkarten-Auswertung (relationship/LQI) und Z-Wave-Gateway-API am echten System offen | Nutzer (Mosquitto in HA vorhanden) |
| VPN-Netze (Tailscale, Headscale, ZeroTier) | nach den API-Beschreibungen gegen nachgebildete Antworten getestet; Feldnamen je Version (Headscale node/machine) tolerant | Nutzer/Tester |
| ntopng | REST-API v2 nach Doku gegen nachgebildete Antworten getestet; Feldnamen (bytes, num_alerts, is_localhost) je Version tolerant | Nutzer/Tester |
| WLAN-Nachbarnetze (FRITZ!Box-Seite „Funkkanal“, ASUS apscan.asp) | Feldnamen und Listenformat je FRITZ!OS/ASUS-Firmware tolerant gesucht, gegen nachgebildete Antworten getestet; bei unbekanntem Format Hinweis mit Feldnamen an der Tafel | Nutzer (6591 Cable, EBM68) |
| Auffälligkeiten | gegen nachgebildete Messreihen und Online-Verläufe getestet; ob Schwellen und Lernzeiten im echten Netz zu wenigen/vielen Meldungen führen, zeigt erst der Betrieb über einige Wochen | Nutzer |
| Internetsperre und Quarantäne über MikroTik (Adressliste, Block-Regel anlegen) und Quarantäne über OPNsense | gegen nachgebildete RouterOS-REST-Antworten getestet; RouterOS-API-Weg (Befehle add/remove) und `place-before` mit echter Regel-ID noch nicht am Gerät | Tester mit MikroTik/OPNsense |
| FRITZ!Box-Leitungswerte (Kabel: docInfo der Weboberfläche, DSL: WANDSLInterfaceConfig) | Feldnamen nach bekannten Auswertungen der FRITZ!OS-Seiten, gegen nachgebildete Antworten getestet; Richtwerte sind übliche Empfehlungen, nicht die des Netzbetreibers | Nutzer (6591 Cable) |
| Switch-Aktionen (SNMP-SET) | gegen Test-Agent getestet; Zyxel mit Schreibrechten offen | Tester |
| Proxmox-Aktionen | gebaut, Token mit `VM.PowerMgmt` offen | Tester |
| Anmeldung über OIDC mit echtem Authentik, Keycloak, Logto | gegen nachgebildeten Anbieter getestet (ES384, RS256, HS256), Browser-Ablauf mit lokalem Test-Anbieter | Nutzer |
| Prometheus abfragen, Grafana-Dashboard importieren | Format geprüft, ohne echtes Prometheus/Grafana | Nutzer |
| draw.io-Datei öffnen (app.diagrams.net / Desktop) | gültiges mxGraph-XML, ohne draw.io geprüft | Nutzer |
| Update per Knopf im Proxmox-LXC | App-Seite und Skriptregeln getestet; Update-Skript und systemd-Einheiten noch nicht in einem echten Container gelaufen | Nutzer |
| QR-Etiketten drucken und scannen | Codes maschinell gelesen (OpenCV), Druck auf echten Bögen offen | Nutzer |

Am echten Gerät bestätigt: FRITZ!Box (inkl. 2FA, Backup, Schaltaktionen), ASUS EBM68 (Traffic Monitor/Analyzer),
Zyxel XGS1935 (SNMP v3, Port-Filter, SSH-Backup mit díktyo-Schlüssel, **VLANs per Q-BRIDGE-MIB im VLAN-Plan**),
Proxmox (Gäste), Internet-Speedtest, Verkabelung mit Patchfeld und Dosen.

Rückmeldung aus dem Test (MikroTik): Nutzer verwenden meist SNMP oder die RouterOS-API, selten HTTP/REST; Backups macht RouterOS selbst. Offene Punkte aus den Tests: Bei UniFi ist die Einheit der WAN-Rate (Bit/Byte) nicht dokumentiert; bei MikroTik
heißen WLAN-Felder je Paket (wifi, wifiwave2, wireless) leicht unterschiedlich.

## 4. Mögliche Erweiterungen (Add-ons)

Einschätzung: Nutzen ★–★★★, Aufwand S/M/L.

### Integrationen

| Idee | Nutzen | Aufwand |
|---|---|---|
| ~~pfSense über das Community-Paket pfrest~~ (0.79); offen: Umstieg auf Netgates offizielle REST-API, sobald es sie gibt (pfrest endet nach pfSense 26.10), Internetsperre über pfSense | ★★ | M |
| ~~QNAP (eigene Schnittstelle)~~, ~~TrueNAS über JSON-RPC~~ (0.78) | ★ | S |
| Erledigt: ~~OPNsense~~ (0.16), ~~Docker~~ (0.16), ~~Shelly/Tasmota~~ (0.22), ~~Aktionen UniFi/Omada~~ (0.22), ~~Pi-hole/AdGuard~~ (0.23), ~~Netgear (SNMP-Profile), devolo Powerline~~ (0.38), ~~VLANs aus MikroTik/OPNsense/UniFi/Omada~~ (0.39), ~~OpenWrt~~ (0.40), ~~ASUS: Aktionen und lesbarer Konfig-Vergleich~~ (0.42), ~~NAS: Synology, TrueNAS, Unraid~~ (0.59), ~~Zigbee2MQTT / Z-Wave JS über MQTT mit LQI~~ (0.60), ~~Tailscale, Headscale, ZeroTier~~ (0.61), ~~ntopng als Datenquelle~~ (0.62) | | |

### Wünsche aus dem Test

| Idee | Nutzen | Aufwand |
|---|---|---|
| Erledigt: ~~Gruppen in der Topologie~~ (0.37), ~~Durchsatz je Gerät in der Topologie~~ (0.17/0.18), ~~Übersichtsseite~~ (0.17), ~~Übersicht anpassbar~~ (0.26), ~~Wachliste / Alarm~~ (0.27), ~~Topologie-Filter und Suche~~ (0.52) | | |

### Monitoring

| Idee | Nutzen | Aufwand |
|---|---|---|
| iperf zwischen zwei beliebigen Geräten (per SSH auf einem der beiden), díktyo als iperf3-Gegenstelle für Handy-Apps | ★ | S |
| Weitere Benachrichtigungswege: Telegram, Gotify, Apprise (ein Anschluss für über 80 Dienste) – zurückgestellt; über den Webhook (0.49) lassen sich solche Dienste schon anbinden | ★ | S |
| WLAN-Kanäle und Nachbarnetze bei UniFi (FRITZ!Box und ASUS erledigt, 0.64) | ★ | S |
| Erledigt: ~~Leitungswerte der FRITZ!Box (DSL/Kabel)~~ (0.44), ~~Latenz/Verfügbarkeit~~ (0.15), ~~Firmware-Hinweise~~ (0.15), ~~Speedtest/iperf~~ (0.19), ~~E-Mail/ntfy~~ (0.21), ~~Webhook~~ (0.49), ~~Verfügbarkeitsbericht als PDF~~ (0.50), ~~Prüfung per HTTP/HTTPS/TCP mit TLS-Ablauf~~ (0.53), ~~Latenz und Paketverlust als Dauermessung, Traceroute, Bufferbloat~~ (0.54), ~~WLAN-Kanäle und Nachbarnetze (FRITZ!Box, ASUS)~~ (0.64), ~~Erkennung von Auffälligkeiten~~ (0.65) | | |

### Sicherheit

| Idee | Nutzen | Aufwand |
|---|---|---|
| IPv6-Geräte passiv erkennen (Neighbor-Tabelle) | ★★ | S |
| ~~Passkeys (WebAuthn)~~ (0.76); offen: „2FA für alle Pflicht“ | ★★ | S |
| Abmelden auch beim OIDC-Anbieter (RP-initiated logout) | ★ | S |
| Audit-Log-Ansicht in der Oberfläche | ★ | S |
| Erledigt: ~~Sicherheits-Check mit Punktzahl~~ (0.48, meldet auch neue riskante offene Dienste), ~~Portfreigaben- und UPnP-Übersicht~~ (0.45), ~~Quarantäne für neue Geräte~~ (0.13), ~~Quarantäne/Internetsperre über OPNsense und MikroTik~~ (0.51), ~~Vergleich offener Ports~~ (0.14), ~~2FA und Sitzungen~~ (0.20), ~~OIDC~~ (0.32), ~~Alarm bei doppelten IP-/MAC-Adressen~~ (0.49), ~~Passive DHCP-Erkennung und DHCP-Leases~~ (0.55/0.56), ~~Regeln für neue Geräte („Hersteller X → Gruppe IoT, Standort Keller“)~~ (0.58) | | |

### Dokumentation

| Idee | Nutzen | Aufwand |
|---|---|---|
| Markdown-Doku je Gerät mit Versionen, Vorlage aus den Scan-Daten, Links wie `[[gerät]]`, dazu Runbooks | ★★ | M |
| Kiosk-/Wandansicht: Topologie oder Übersicht nur lesend über einen geheimen Link | ★ | S |
| Erledigt: ~~Änderungsverlauf~~ (0.14), ~~QR-Etiketten~~ (0.28), ~~Kabel und Patchpanels~~ (0.29), ~~Kabel-Etiketten~~ (0.35), ~~Grundriss/Raumplan und Rack-Ansicht~~ (0.36), ~~VLAN-Plan~~ (0.30), ~~Export nach draw.io / SVG / PNG, Netzplan als Poster-PDF~~ (0.33) | | |

### Automatisierung

| Idee | Nutzen | Aufwand |
|---|---|---|
| Aktionen als Schalter/Taster in Home Assistant (MQTT) | ★★ | S |
| Erledigt: ~~Zeitpläne für Aktionen~~ (0.13), ~~Regeln („Kamera offline → PoE neu starten“, „AP antwortet nicht → Port neu starten“)~~ (0.57) | | |

### KI

| Idee | Nutzen | Aufwand |
|---|---|---|
| Fragen ans eigene Netz („Welche Geräte waren gestern Nacht offline?“) | ★★ | M |
| Vorschläge für Namen und Zuordnung im Posteingang | ★★ | S |
| Konfig-Änderungen in Klartext erklären („WLAN-Kanal von 36 auf 44, neue Portfreigabe für das NAS“) | ★★ | S |

### Plattform

| Idee | Nutzen | Aufwand |
|---|---|---|
| Handy-Ansicht / installierbare Web-App (PWA) | ★★ | M |
| Import aus NetBox | ★ | M |
| Erledigt: ~~Prometheus/Grafana~~ (0.31), ~~Anmeldung über OIDC~~ (0.32), ~~REST-API mit Tokens~~ (0.46), ~~MCP-Server für KI-Assistenten~~ (0.47), ~~Webhooks (ausgehend, je Ereignis)~~ (0.49) | | |

## 5. Verbesserungen an Bestehendem

- **Topologie:** weniger Linienkreuzungen, Minikarte für große Netze. (Export als Bild/PDF/draw.io erledigt in 0.33, Filter
  und Suche in 0.52.)
- **Netzscan:** IPv6, schnellere Läufe für große Netze. (Geräte in anderen VLANs kommen inzwischen über Router-Integrationen
  und DHCP-Leases (0.56) in den Bestand.)
- **Sicherung:** Aufbewahrung am Ziel (alte Sicherungen in Google Drive automatisch löschen), einzelne Profile
  wiederherstellen, komplette ZIP-Verschlüsselung.
- ~~**Abfragen:** Integrationen parallel abfragen; Rückmeldung, wenn eine Integration länger hängt.~~ (0.63)
- **Qualität:** CI auf GitHub mit den Tests, fertiges Docker-Image (GHCR), Änderungsprotokoll je Version; doppelte
  Übersetzungsschlüssel in `i18n.js` aufräumen; die Oberflächentests (Playwright) ins Repository übernehmen; ein Test prüft schon alle Oberflächen-Skripte zusammen (0.56).
- **Härtung:** Content-Security-Policy, Ratenbegrenzung auch außerhalb der Anmeldung.

## 6. Vorschlag für die nächsten Schritte

1. ~~**Verfügbarkeitsbericht als PDF**~~ (0.50).
2. ~~**Quarantäne und Internetsperre auch über OPNsense/MikroTik**~~ (0.51).
3. ~~**Topologie: Gruppen**~~ (0.37), ~~Filter und Suche~~ (0.52).
4. ~~**REST-API mit Tokens**~~ (0.46), ~~ausgehende Webhooks~~ (0.49).
5. Rückmeldungen der Tester (UniFi, MikroTik, OPNsense, Docker) und echte Tests von OIDC, Prometheus/Grafana und
   draw.io einarbeiten; weitere Integrationen nach Bedarf (NAS-Systeme). OpenWrt erledigt (0.40).
