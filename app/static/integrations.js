'use strict';
/* Integrationen (FRITZ!Box, SNMP-Switch), Ping-Überwachung, Diagramme. Nutzt die Hilfen aus app.js, inventory.js, scan.js. */
const DRIVER_HELP = {
  fritzbox: 'díktyo liest nur – an der FRITZ!Box wird nichts geändert.',
  snmp: 'díktyo liest nur: Port-Status, Traffic, gelernte MAC-Adressen und LLDP-Nachbarn.',
};
Object.assign(DRIVER_HELP, {
  nut: 'díktyo liest vom NUT-Server alle USVs mit Zustand (am Netz, auf Akku, Akku schwach), Ladung, Restlaufzeit, Last, Leistung, Spannung und Modell. Stromausfall, schwacher Akku und „Strom zurück“ kommen als Benachrichtigung. Nur lesend – díktyo schaltet nichts ab.',
  esxi: 'Liest Hosts (Version, Hardware, Portgruppen mit VLAN) und VMs mit MAC, Portgruppe, VLAN und IP (über die VMware Tools). Funktioniert mit einem einzelnen ESXi und mit vCenter. Nur lesend.',
  xcpng: 'Liest Hosts des Pools und VMs mit MAC, Netzwerk, VLAN-Tag und IP (über die Gast-Werkzeuge). Nur lesend.',
  edgeos: 'díktyo liest Modell, Hostname, Schnittstellen, DHCP-Leases und feste Zuordnungen sowie verfügbare Firmware. Nur lesend; nach der Abfrage meldet sich díktyo ab.',
  srm: 'díktyo liest Router und Mesh-Punkte (Modell, Firmware), alle Geräte mit LAN/WLAN, Band, Signal, Gastnetz und Mesh-Punkt sowie den Internet-Status. Nur lesend.',
  printer: 'díktyo liest per SNMP Modell, Seriennummer, Zustand, Seitenzähler, Füllstände von Toner/Tinte (auch Trommel und Resttonerbehälter) und aktuelle Meldungen des Druckers. Ist ein Verbrauchsmaterial bei 10 % oder darunter, meldet díktyo das einmal.',
  onvif: 'díktyo liest über ONVIF Hersteller, Modell, Seriennummer, Firmware, MAC-Adresse, Zahl der Videokanäle und ob die Uhr der Kamera stimmt. Nur lesend – keine Bilder, keine Aufnahmen.',
  speedport: 'díktyo liest Modell, Firmware, DSL-Leitung, Online-Status und die verbundenen Geräte (LAN/WLAN, Band, Signal) – dafür braucht der Speedport kein Passwort. Mit Gerätepasswort kommen die WAN-Adressen dazu. Nur lesend.',
  vodafone: 'díktyo liest Modell, Firmware, Seriennummer, Internet-Status und die verbundenen Geräte (LAN, WLAN, Gast-WLAN). Nur lesend; nach der Abfrage meldet sich díktyo wieder ab.',
  tplink: 'díktyo liest Modell, Firmware, Mesh-Knoten (Deco), WAN-Adresse und die verbundenen Geräte mit LAN/WLAN, Band und Gastnetz. Nur lesend; nach der Abfrage meldet sich díktyo wieder ab.',
  netgear: 'díktyo liest über die SOAP-Schnittstelle der Netgear-App Modell, Firmware mit Update-Hinweis, die verbundenen Geräte mit WLAN-Band, Signal und Zugangspunkt sowie bei Orbi die Satelliten. Nur lesend.',
  asuswrt: 'díktyo liest Clients mit Mesh-Knoten und WLAN-Band, die AiMesh-Knoten und die Gastnetze; schalten (Gastnetz, Neustart) nur über „Aktionen“ mit Bestätigung.',
  proxmox: 'Liest Knoten, VMs und LXCs mit MAC, Bridge, VLAN-Tag und IP (über den QEMU Guest Agent bzw. die LXC-Schnittstellen) und hängt sie virtuell an ihren Host.',
  homeassistant: 'Namen und Bereiche kommen per MAC-Adresse aus HA; Status und Ereignisse gehen per MQTT an HA. Für Benachrichtigungen die Blueprint aus docs/home-assistant importieren.',
});
// Schritt-für-Schritt-Hinweise oben im Dialog
const DRIVER_STEPS = {
  dnsfilter: [
    '<b>Pi-hole (ab v6):</b> unter <b>Einstellungen → Web-Oberfläche/API</b> ein <b>App-Passwort</b> erzeugen und hier als Passwort eintragen (das normale Web-Passwort geht auch). Pi-hole v5 nimmt das API-Token.',
    '<b>AdGuard Home:</b> Benutzer und Passwort der Weboberfläche eintragen.',
    'Adresse und Port wie im Browser (Pi-hole meist Port 80, AdGuard Home oft 80 oder 3000).',
    'díktyo übernimmt Hostnamen (nur wo noch keiner steht) und zeigt Anfragen und Blockierte je Gerät. Gespeichert werden nur Zahlen, keine besuchten Domains einzelner Geräte.',
  ],
  shelly: [
    'Unter <b>Adressen</b> „auto“ lassen: díktyo nimmt alle Geräte, die der Netzscan als Shelly oder Tasmota erkannt hat (und ESP-Module von Espressif). Weitere IPs mit Komma ergänzen.',
    'Shelly: Die lokale HTTP-Schnittstelle ist ab Werk an. Ist am Shelly „Authentifizierung“ eingeschaltet, hier das Passwort eintragen (Gen2+: Benutzer <b>admin</b>).',
    'Tasmota: läuft ohne Einstellung; ist ein Web-Passwort gesetzt, Benutzer <b>admin</b> und das Passwort eintragen.',
    'díktyo liest Leistung, Energie, Ausgänge und Firmware. Schalten und Firmware-Update gibt es im Gerätedialog unter „Aktionen“.',
  ],
  fritzbox: [
    'Adresse der FRITZ!Box eintragen, meist <b>192.168.178.1</b>.',
    'In der FRITZ!Box unter <b>Heimnetz → Netzwerk → Netzwerkeinstellungen</b> „Zugriff für Anwendungen zulassen“ einschalten.',
    'Verlangt die FRITZ!Box für das Backup eine Bestätigung (zweiter Faktor), kann díktyo mit dem <b>Authenticator-Schlüssel</b> auch automatisch sichern. Den Schlüssel zeigt die FRITZ!Box beim Einrichten der App (<b>System → FRITZ!Box-Benutzer → Anmeldung im Heimnetz</b>, „Schlüssel manuell eingeben“). Achtung: Damit kann díktyo den zweiten Faktor allein erfüllen.',
    'Ohne Benutzer liest díktyo nur Geräteliste und WAN-Traffic. Für Mesh-Topologie, WLAN und Konfigurations-Backup unter <b>System → FRITZ!Box-Benutzer</b> einen Benutzer mit dem Recht <b>„FRITZ!Box Einstellungen“</b> anlegen und hier eintragen.',
    '„Verbindung testen“ zeigt Modell, FRITZ!OS und ob die Anmeldung reicht.',
  ],
  snmp: [
    '<b>Hersteller-Profil</b> „automatisch“ lassen: díktyo erkennt Netgear, Zyxel, TP-Link und Cisco an der Kennung des Geräts und liest zusätzlich Modell, Seriennummer, Firmware (ENTITY-MIB) sowie bei Netgear Temperatur. Netgear: SNMP unter <b>System → SNMP</b> einschalten; die Plus-Switches (GS105E, GS108E, GS305E, GS308E) haben kein SNMP.',
    'Am Switch SNMP einschalten, beim Zyxel unter <b>Management → Access Control → SNMP</b>: <b>v3</b> mit Benutzer (Sicherheitsstufe „priv“, SHA/AES, Gruppe „read-only“) oder <b>v2c</b> mit eigener Community.',
    'Unter <b>Service Access</b> muss SNMP erlaubt sein. Sind <b>Trusted Hosts</b> gesetzt, die Absenderadresse von díktyo erlauben – steht díktyo hinter einem Router, ist das dessen <b>WAN-Adresse</b>.',
    'Einstellungen am Switch mit <b>Save</b> dauerhaft speichern, dann hier Adresse, Version und Zugangsdaten eintragen.',
    'Für Konfigurations-Backups SSH einrichten (díktyo liest „show running-config“): mit <b>Benutzer und Passwort</b> oder ohne Passwort mit <b>Schlüssel</b> – „Schlüssel von díktyo“ zeigt einen öffentlichen Schlüssel, den du am Switch hinterlegst (Zyxel: <b>Maintenance → SSH Authorized Keys</b> → Import, dann Save).',
  ],
  nut: [
    'Adresse des Rechners eintragen, an dem die USV per USB hängt und auf dem der <b>NUT-Server</b> (upsd, Port 3493) läuft – z. B. Raspberry Pi, Proxmox, Home-Assistant-Add-on oder NAS.',
    '<b>Synology</b>: Systemsteuerung → Hardware & Energie → USV → „Netzwerk-USV-Server aktivieren“ und díktyos Adresse unter „Zugelassene DiskStation-Geräte“ eintragen; Benutzer <b>monuser</b>, Passwort <b>secret</b>. <b>QNAP</b>/<b>TrueNAS</b>/<b>Unraid</b>: dort den NUT-Netzwerkserver einschalten und díktyos Adresse erlauben.',
    'Eigener NUT-Server: in <code>upsd.conf</code> <code>LISTEN 0.0.0.0 3493</code> setzen. Zum Lesen braucht NUT meist keinen Benutzer; sonst einen Benutzer aus <code>upsd.users</code> eintragen.',
    'Den USV-Namen leer lassen, dann liest díktyo alle USVs des Servers.',
  ],
  esxi: [
    'Adresse des ESXi-Hosts oder des vCenter eintragen (HTTPS).',
    'Am besten einen eigenen Benutzer anlegen: im ESXi Host Client unter Verwalten → Sicherheit und Benutzer → Benutzer, dann am Host (Aktionen → Berechtigungen) die Rolle <b>Nur lesen</b> geben. Bei vCenter die Rolle „Read-only“ auf oberster Ebene.',
    'IP-Adressen der VMs kommen aus den <b>VMware Tools</b> (bzw. open-vm-tools); ohne sie kennt díktyo nur MAC und Portgruppe.',
  ],
  xcpng: [
    'Adresse des <b>Pool-Masters</b> eintragen (ist es ein Pool-Mitglied, fragt díktyo selbst beim Master nach).',
    'Benutzer <b>root</b> oder ein Benutzer mit der Rolle „read-only“ und dessen Passwort.',
    'IP-Adressen und Betriebssystem der VMs kommen aus den Gast-Werkzeugen (<b>xe-guest-utilities</b> bzw. XenServer VM Tools).',
  ],
  edgeos: [
    'Adresse des EdgeRouter eintragen (die Weboberfläche läuft über HTTPS).',
    'Benutzer und Passwort der Weboberfläche – am besten ein eigener Benutzer mit der Stufe <b>Operator</b> (System → Users), der nur lesen darf.',
    'Unterstützt sind EdgeOS 1.10 und 2.x (ER-X, ER-4, ER-6P, ER-12 …). Clients sind die DHCP-Leases und festen Zuordnungen des Routers.',
  ],
  srm: [
    'Adresse des Synology Routers (oder <b>router.synology.com</b>) eintragen; HTTPS nutzt Port 8001, HTTP Port 8000.',
    'Ein Konto der Gruppe <b>administrators</b> eintragen. Ist die 2-Schritt-Bestätigung eingeschaltet, dafür ein eigenes Konto ohne 2-Schritt-Bestätigung anlegen.',
    'Mesh-Punkte (MR2200ac, WRX560 …) erscheinen als Mesh-Knoten; Geräte hängen am Mesh-Punkt, mit dem sie verbunden sind.',
  ],
  printer: [
    'Adressen der Drucker eintragen, mehrere mit Komma getrennt.',
    'SNMP ist bei den meisten Netzwerkdruckern ab Werk eingeschaltet (Community <b>public</b>, nur lesen). Sonst in der Weboberfläche des Druckers einschalten: Brother unter Netzwerk → Protokoll → SNMP, HP unter Netzwerk → Erweitert → SNMP („SNMPv1/v2 nur lesen“), Canon unter Einstellungen → Netzwerk → SNMP, Epson unter Netzwerk → Protokoll.',
    'Hat der Drucker eine eigene Community, diese eintragen. Druckt der Drucker gerade nicht und schläft tief, antwortet er manchmal erst nach dem Aufwachen – díktyo versucht es bei der nächsten Abfrage wieder.',
  ],
  onvif: [
    'Adressen der Kameras bzw. des Rekorders eintragen, mehrere mit Komma getrennt. Port anhängen, wenn ONVIF nicht auf 80 läuft: <b>Reolink 8000</b>, Tapo 2020, manche 8080.',
    '<b>ONVIF an der Kamera einschalten</b>: Reolink unter Einstellungen → Netzwerk → Erweitert → Server-Einstellungen (ONVIF), Hikvision unter Konfiguration → Netzwerk → Erweitert → Integrationsprotokoll (ONVIF aktivieren und dort einen <b>eigenen ONVIF-Benutzer</b> anlegen), Tapo in der App unter Kameraeinstellungen → Erweitert → Kamerakonto.',
    'Benutzer und Passwort eintragen (für mehrere Kameras dieselben). Am besten einen Benutzer nur mit Leserechten („Benutzer“/„Operator“).',
    'Die Kamera-Uhr sollte stimmen (NTP): ONVIF lehnt Anmeldungen mit stark abweichender Zeit ab; díktyo gleicht die Zeit aus und zeigt eine Abweichung an.',
  ],
  speedport: [
    'Adresse eintragen: <b>speedport.ip</b> oder <b>192.168.2.1</b>. Unterstützt sind Speedport <b>Smart 3, Smart 4 und Smart 4 Plus</b> (und ältere Modelle mit gleicher Weboberfläche).',
    'Ohne Passwort liest díktyo bereits Modell, Firmware, DSL-Leitung und alle verbundenen Geräte.',
    'Optional das <b>Gerätepasswort</b> (Rückseite des Speedport) für die WAN-Adressen. Nach mehreren Fehlversuchen sperrt der Speedport die Anmeldung – díktyo pausiert dann 30 Minuten.',
    'Speedport Pro / Pro Plus haben eine andere Weboberfläche und werden noch nicht unterstützt.',
  ],
  vodafone: [
    'Adresse der Station eintragen, meist <b>192.168.0.1</b>. díktyo erkennt die Firmware (<b>Sercomm</b> oder <b>Technicolor</b>) selbst.',
    'Benutzer <b>admin</b> (Technicolor) bzw. den Benutzer der Weboberfläche und das <b>Passwort der Weboberfläche</b> eintragen.',
    'Die Station erlaubt nur <b>eine Anmeldung</b>: Ist jemand in der Weboberfläche angemeldet, überspringt díktyo die Abfrage und wirft niemanden hinaus. Abfrageintervall nicht unter 5 Minuten wählen.',
  ],
  tplink: [
    '<b>Deco</b>: Adresse des Haupt-Deco (meist <b>192.168.68.1</b>) und das <b>Passwort der Deco-App</b> (bei lokalem Konto das Admin-Passwort). Der Benutzer ist immer „admin“.',
    '<b>Archer</b>: Adresse des Routers (meist <b>192.168.0.1</b> bzw. tplinkwifi.net), Benutzer <b>admin</b> und das Passwort der Weboberfläche. Unterstützt sind Archer mit verschlüsselter Anmeldung (die meisten AX- und neueren AC-Modelle).',
    'TP-Link erlaubt nur eine Anmeldung zur Zeit; díktyo meldet sich nach jeder Abfrage ab.',
  ],
  snmp_cisco: [
    '<b>Catalyst (IOS/IOS-XE)</b>: im Konfigurationsmodus <pre>snmp-server community diktyo RO\nend\nwrite memory</pre> Für <b>SNMPv3</b>: <pre>snmp-server group DIKTYO v3 priv\nsnmp-server group DIKTYO v3 priv context vlan- match prefix\nsnmp-server user diktyo DIKTYO v3 auth sha … priv aes 128 …</pre> (die Zeile mit <b>context vlan-</b> erlaubt die MAC-Tabelle je VLAN)',
    '<b>Cisco Business / Small Business</b> (CBS250/350, SG300/350): im Web-Menü <b>Security → TCP/UDP Services</b> SNMP einschalten, dann unter <b>SNMP → Communities</b> (v2c) bzw. <b>SNMP → Users</b> (v3) einen Zugang mit Leserecht anlegen.',
    'díktyo liest Ports, Traffic, MAC-Tabelle (bei Catalyst je VLAN), VLANs (auch Trunks aus der VTP-MIB), LLDP- bzw. <b>CDP</b>-Nachbarn, Temperatur und CPU.',
    'Konfigurations-Backup per SSH mit <b>show running-config</b> (Benutzer mit privilege 15 oder „enable“-freiem Zugang).',
  ],
  snmp_generic: [
    'Für <b>namenlose managed Switches</b> (Web-Smart, „Easy Smart“, Billig-Switches mit SNMP): SNMP im Web-Menü einschalten (oft unter <b>System → SNMP</b>) und eine Community mit Leserecht anlegen.',
    'díktyo nutzt nur Standard-MIBs: Ports, Traffic, MAC-Tabelle (BRIDGE/Q-BRIDGE), VLANs (Q-BRIDGE) und LLDP – das können fast alle managed Switches.',
    'Zählt díktyo zu viele Ports (Uplinks, LAG, CPU-Port), im Gerät das passende <b>Katalogmodell</b> wählen – dann übernimmt díktyo nur so viele Ports, wie das Modell hat.',
    '<b>Unmanaged Switches</b> (ohne Weboberfläche) haben keine Schnittstelle: als Gerät vom Typ Switch anlegen und Ports von Hand verkabeln – der Port eines Geräts ergibt sich dann aus der Verkabelung.',
  ],
  netgear: [
    'Adresse des Routers bzw. der <b>Orbi-Basis</b> eintragen, z. B. <b>192.168.1.1</b>.',
    'Port leer lassen: díktyo probiert <b>5000</b>, <b>80</b> und <b>443</b> (HTTPS). Bei Nighthawk-Modellen mit neuer Firmware ist es oft 443.',
    'Benutzer <b>admin</b> und das <b>Admin-Passwort</b> der Weboberfläche eintragen (nicht das WLAN-Passwort).',
    'Unterstützt sind Router und Orbi-Systeme mit Netgear-App/Genie-Schnittstelle. <b>Switches</b> (managed) über SNMP einbinden; Plus-Switches haben keine Schnittstelle.',
  ],
  asuswrt: [
    'Adresse des Hauptrouters eintragen (bei AiMesh der Knoten mit dem Internetanschluss), z. B. <b>192.168.50.1</b>.',
    'Port und Protokoll wie in der Weboberfläche: meist <b>HTTPS, Port 8443</b> (sonst HTTP, Port 80).',
    'Benutzer und Passwort des <b>Admin-Kontos</b> des Routers eintragen.',
    'ASUS erlaubt nur <b>eine Admin-Sitzung</b>: Meldet dich die Weboberfläche ab, das Abfrageintervall erhöhen (Standard 5 min).',
  ],
  proxmox: [
    'Auf einem Proxmox-Knoten (Shell als root) einen Nur-Lese-Zugang anlegen:<pre>pveum role add DiktyoRead -privs "VM.Audit,VM.GuestAgent.Audit,Sys.Audit,Datastore.Audit,SDN.Audit"\npveum user add diktyo@pve\npveum acl modify / --users diktyo@pve --roles DiktyoRead\npveum user token add diktyo@pve diktyo --privsep 1\npveum acl modify / --tokens \'diktyo@pve!diktyo\' --roles DiktyoRead</pre>',
    'Das <b>Token-Secret</b> wird nur einmal angezeigt – kopieren und hier einfügen. Token-ID: <b>diktyo@pve!diktyo</b>.',
    'Als Adresse die IP eines Knotens eintragen, z. B. <b>192.168.50.12</b> (Port 8006). Im Cluster reicht ein Knoten.',
    'IP-Adressen von VMs kommen über den <b>QEMU Guest Agent</b> (in der VM installieren und in den VM-Optionen aktivieren).',
  ],
  homeassistant: [
    'Adresse von Home Assistant mit IP-Adresse und Port eintragen, z. B. <b>http://192.168.50.9:8123</b>.',
    'Für Namen und Bereiche: in HA unter <b>Profil → Sicherheit → Langlebige Zugriffstoken</b> ein Token erstellen und einfügen.',
    'Als MQTT-Broker die <b>IP-Adresse von Home Assistant</b> eintragen (z. B. 192.168.50.9, Port 1883) – <b>nicht „core-mosquitto“</b>: diesen Namen kennt nur Home Assistant selbst.',
    'MQTT-Benutzer und -Passwort aus dem Mosquitto-Add-on (am besten ein eigener Benutzer für díktyo), dann „Verbindung testen“.',
  ],
};
Object.assign(DRIVER_HELP, {
  omada: 'díktyo liest nur: Gateways, Switches und Access Points mit Uplink-Port sowie die Clients mit AP bzw. Switch-Port.',
  unifi: 'díktyo liest nur: Gateway, Switches und Access Points mit Port-Status, die Clients mit AP bzw. Switch und den WAN-Traffic des Gateways.',
});
Object.assign(DRIVER_STEPS, {
  omada: [
    'Im Omada-Controller unter <b>Einstellungen → Plattform-Integration → Open API</b> auf <b>Neue App hinzufügen</b> klicken, Modus <b>„Client“</b>, Rolle mit Lesezugriff (z. B. Viewer) und die Sites wählen.',
    '<b>Client-ID</b> und <b>Client-Secret</b> der App sowie die <b>Omada-ID</b> (oben auf derselben Seite) hier eintragen. Das Secret wird nur einmal angezeigt.',
    'Als Adresse die IP des Controllers (Software-Controller, OC200/OC300 oder Gateway mit Controller), Port meist <b>8043</b> (OC200/OC300: <b>443</b>).',
    'Optional eine Site eintragen, sonst liest díktyo alle Sites. „Verbindung testen“ zeigt Sites, Geräte und Clients.',
  ],
  unifi: [
    'In UniFi Network unter <b>Einstellungen → Control Plane → Integrationen</b> einen <b>API-Schlüssel</b> erstellen (UniFi Network 9.0 oder neuer). Nicht den Site-Manager-Schlüssel von unifi.ui.com verwenden.',
    'Als Adresse die IP der Konsole (UDM, UCG, Cloud Key) bzw. des selbst gehosteten Controllers eintragen, Port <b>443</b> (selbst gehostet meist <b>8443</b>).',
    'Den Schlüssel einfügen; er wird nur einmal angezeigt und hat vollen Zugriff – díktyo nutzt ihn nur lesend.',
    'Optional eine Site eintragen, sonst liest díktyo alle Sites. Der WAN-Traffic des Gateways erscheint in der Topologie an der Internet-Leitung.',
  ],
});
DRIVER_HELP.opnsense = 'díktyo liest Schnittstellen, ARP, DHCP-Leases, WAN und Firmware; schalten nur über „Aktionen“ mit Bestätigung.';
DRIVER_STEPS.opnsense = [
  'In OPNsense unter <b>System → Zugang → Benutzer</b> einen eigenen Benutzer anlegen (z. B. „diktyo“) und ihm unter <b>Effektive Berechtigungen</b> diese Seiten erlauben: <i>Status: Interfaces</i>, <i>Diagnostics: ARP Table</i>, <i>Services: DHCP: Kea(v4)</i> bzw. <i>Dnsmasq</i>/<i>ISC</i>, <i>System: Firmware</i>, <i>Lobby: Dashboard</i>.',
  'Beim Benutzer unter <b>API-Schlüssel</b> auf „+“ klicken – OPNsense lädt eine Datei mit <b>key</b> und <b>secret</b> herunter; beides hier eintragen.',
  'Optional <b>Internetsperre</b>: unter <b>Firewall → Aliase</b> einen Alias vom Typ „Host(s)“ anlegen (z. B. <span class="mono">diktyo_block</span>), dazu eine LAN-Regel „Block, Quelle = Alias, Ziel = any“ ganz oben. Den Alias-Namen hier eintragen; der Benutzer braucht dann zusätzlich <i>Firewall: Alias: Edit</i>.',
  'Konfigurations-Backup lädt die config.xml – dafür das Recht <i>Diagnostics: Configuration History</i> bzw. <i>Backup &amp; Restore</i>.',
];
DRIVER_HELP.pfsense = "díktyo liest über das REST-API-Paket Schnittstellen mit Traffic, Gateways mit Latenz und Verlust, DHCP-Leases, ARP und Portfreigaben. Nur lesend.";
DRIVER_STEPS.pfsense = [
  "In pfSense unter <b>System → Paketmanager → Verfügbare Pakete</b> gibt es das REST-API-Paket nicht – es wird auf der Konsole bzw. unter <b>Diagnose → Befehl</b> installiert: <pre>pkg-static add https://github.com/pfrest/pfSense-pkg-RESTAPI/releases/latest/download/pfSense-2.8.1-pkg-RESTAPI.pkg</pre> (Dateiname passend zur pfSense-Version wählen, siehe Release-Seite).",
  "Unter <b>System → REST API → Keys</b> einen <b>API-Schlüssel</b> erzeugen und hier als „API-Schlüssel“ eintragen (Benutzer leer lassen). Alternativ Benutzer und Passwort eines eigenen pfSense-Benutzers.",
  "Der Benutzer braucht Lese-Rechte für <i>REST API: System, Status, Diagnostics: ARP Table, Firewall: NAT Port Forward</i> (bzw. die Gruppe <i>admins</i>).",
  "Das Paket ist ein Community-Projekt im Wartungsmodus und endet nach pfSense 26.10; Netgate plant eine eigene REST-API.",
];
DRIVER_HELP.docker = 'Container erscheinen als virtuelle Geräte am Docker-Host; Starten/Stoppen über „Aktionen“.';
DRIVER_STEPS.docker = [
  'Den Docker-Socket <b>nicht</b> direkt freigeben, sondern einen Socket-Proxy auf dem Docker-Host starten, der nur das Nötige erlaubt (docker-compose.yml):<pre>services:\n  socket-proxy:\n    image: tecnativa/docker-socket-proxy\n    restart: unless-stopped\n    environment:\n      CONTAINERS: 1\n      INFO: 1\n      VERSION: 1\n      NETWORKS: 1\n    volumes:\n      - /var/run/docker.sock:/var/run/docker.sock:ro\n    ports:\n      - "2375:2375"</pre>',
  'Für <b>Aktionen</b> (Container starten/stoppen) zusätzlich <span class="mono">POST: 1</span>, <span class="mono">ALLOW_START: 1</span>, <span class="mono">ALLOW_STOP: 1</span>, <span class="mono">ALLOW_RESTARTS: 1</span>.',
  'Port 2375 nur im Heimnetz erreichbar lassen (nicht im Router freigeben). Hier die IP des Docker-Hosts und Port 2375 eintragen.',
  'Viele Container? „nur Container mit eigener IP im Heimnetz“ legt nur die an, die per macvlan/ipvlan oder Host-Netz direkt im Netz hängen.',
];
DRIVER_HELP.devolo = "díktyo liest nur: alle Adapter des Powerline-Netzes, Datenraten zwischen ihnen, Geräte an ihren LAN-Buchsen, WLAN-Geräte und Firmware-Updates.";
DRIVER_STEPS.devolo = [
  "Unterstützt sind devolo-Adapter, die die <b>devolo Home Network App</b> verwaltet (Magic-Serie und neuere dLAN-Modelle). Ältere Adapter, die nur das dLAN Cockpit kennen, lassen sich nicht abfragen.",
  "Die IP-Adresse <b>eines</b> Adapters eintragen – am besten den, der am Router hängt. Die übrigen Adapter des Powerline-Netzes findet díktyo selbst.",
  "Hat der Adapter in der App ein <b>Gerätepasswort</b>, dieses eintragen; sonst leer lassen.",
  "díktyo und der Adapter sollten im selben Netz liegen: die Adapter melden sich per mDNS (Port 5353), Router leiten das meist nicht weiter.",
  "Die Adapter erscheinen als Typ <b>Powerline</b> und werden in der Topologie mit der Verbindungsart „Powerline“ verbunden; der Adapter am Router ist die Wurzel.",
];
DRIVER_HELP.openwrt = "díktyo liest Ports, Clients (DHCP, WLAN), WLANs, WAN und VLANs; schalten (WLAN, Neustart) nur über „Aktionen“ mit Bestätigung.";
DRIVER_STEPS.openwrt = [
  "Auf dem Router muss <b>LuCI</b> laufen (bringt uhttpd mit ubus-Schnittstelle, rpcd und luci-rpc mit). Ohne LuCI: <span class=\"mono\">apk add</span> bzw. <span class=\"mono\">opkg install uhttpd-mod-ubus rpcd-mod-luci rpcd-mod-iwinfo</span>.",
  "Am einfachsten mit Benutzer <b>root</b> und dem Router-Passwort. Besser: eigener Benutzer mit nur den nötigen Rechten – die Befehle dafür stehen in der Anleitung (Kapitel 4, OpenWrt).",
  "<b>Verbindung</b> „automatisch“ versucht HTTPS (selbst signiert ist in Ordnung) und dann HTTP.",
  "Welcher LAN-Port zu welchem Gerät führt, verrät OpenWrt nicht – das ergänzen ein Switch per SNMP oder die Topologie von Hand. WLAN-Geräte werden dem Router zugeordnet.",
  "Das Konfigurations-Backup entspricht „Sicherung herunterladen“ in LuCI und lässt sich dort wieder einspielen.",
];
DRIVER_HELP.ntopng = 'díktyo liest nur: aktive Hosts mit Datenmenge, Durchsatz, Flows und Alarmen. Der Verkehr je Gerät erscheint in Topologie, Gerätedialog und „Gerade aktiv“.';
DRIVER_STEPS.ntopng = [
  'In ntopng (ab Version 5) unter <i>Einstellungen → Manage Users</i> beim Benutzer auf Bearbeiten, Reiter <i>Auth. Token</i> → <i>Generate Token</i>; das Token als Passwort eintragen (Benutzer leer lassen) – oder Benutzer und Passwort eines Kontos mit Leserechten. ntopng 7 läuft standardmäßig nur per HTTPS auf Port 3001.',
  'Schnittstelle leer lassen, um alle zu lesen, oder die Nummer (ifid) eintragen. Gezählt werden nur Hosts im eigenen Netz; die Zuordnung zu Geräten geht über die MAC-Adresse (sieht ntopng nur im selben Netzsegment), sonst über die IP.',
];
DRIVER_HELP.overlay = 'díktyo liest nur: Teilnehmer des VPN-Netzes mit Adressen, System, online, direkt oder über Relay, Ablauf des Schlüssels. Bekannte Rechner bekommen ihre VPN-Adresse dazu.';
DRIVER_STEPS.overlay = [
  '<b>Tailscale:</b> in der Admin-Konsole unter Settings → Keys einen <i>API access token</i> erzeugen und eintragen; Tailnet „-“ lassen. Adresse leer.',
  '<b>Headscale:</b> Adresse des Servers und einen API-Schlüssel (<span class="mono">headscale apikeys create</span>) eintragen.',
  '<b>tailscale status per SSH:</b> zeigt aus Sicht eines Rechners (z. B. des Proxmox-Hosts), ob ein Teilnehmer direkt oder über ein DERP-Relay verbunden ist – geht für Tailscale und Headscale. Benutzer braucht nur Leserechte.',
  '<b>ZeroTier:</b> auf my.zerotier.com unter Account → API Access Tokens ein Token erzeugen, als Passwort eintragen, dazu die Netz-ID. Für „direkt/Relay“ optional die lokale API eines Knotens: Adresse, Port 9993 und das Token aus <span class="mono">authtoken.secret</span> (der Knoten muss mit <span class="mono">allowManagementFrom</span> Zugriffe von díktyo erlauben).',
  'Teilnehmer, die díktyo schon kennt (gleicher Hostname), bekommen nur ihre VPN-Adresse dazu. Unbekannte (z. B. Handys unterwegs) erscheinen als eigene Geräte am VPN-Netz.',
];
DRIVER_HELP.radio = 'díktyo liest nur: Funkgeräte mit Hersteller, Modell, Rolle, Verbindungsqualität (LQI bzw. Signal in dBm) und Erreichbarkeit; sie hängen in der Topologie als eigene Gruppe am Koordinator, am Thread-Netz bzw. an ihrem Router.';
DRIVER_STEPS.radio = [
  '<b>Zigbee2MQTT:</b> Adresse des MQTT-Brokers (z. B. Mosquitto in Home Assistant – dann die IP von Home Assistant, Port 1883) und einen MQTT-Benutzer eintragen. Basisthema leer lassen, wenn es in Zigbee2MQTT „zigbee2mqtt“ heißt.',
  'Erreichbarkeit gibt es, wenn in Zigbee2MQTT unter Einstellungen → Verfügbarkeit („availability“) eingeschaltet ist. Die <b>Netzkarte</b> zeigt, welches Gerät an welchem Router hängt, und die LQI je Verbindung; sie belastet das Funknetz kurz und dauert bis zu einer Minute, daher höchstens alle 6 Stunden.',
  '<b>Z-Wave JS UI:</b> in Z-Wave JS UI unter Einstellungen → MQTT das Gateway einschalten; Präfix (Standard „zwave“) als Basisthema und den Namen des Gateways (Standard „zwave-js-ui“) eintragen.',
  '<b>Matter / Thread:</b> Adresse des Matter-Servers eintragen – in Home Assistant das Add-on „Matter Server“, also die IP von Home Assistant – und Port 5580. Kein Benutzer, kein Passwort; der Port muss im Netz erreichbar sein (beim Add-on unter Netzwerk freigeben).',
  'Thread-Geräte erscheinen als Funkgeräte am Knoten „Thread-Netz“ bzw. an ihrem Thread-Router, mit Signal in dBm. Matter-Geräte über WLAN oder LAN ordnet díktyo per MAC/IP den vorhandenen Geräten zu; ihre Verbindung kommt weiter vom Router.',
  'Funkgeräte haben keine IP-Adresse; díktyo erkennt sie an der IEEE-Adresse bzw. Knotennummer und legt sie beim ersten Abruf ohne Meldung an.',
];
DRIVER_HELP.nas = 'díktyo liest nur: Modell, Version, Auslastung, Volumes/Pools, Laufwerke mit Temperatur und Zustand, Dienste/Container und Warnungen. Probleme werden einmal gemeldet.';
DRIVER_STEPS.nas = [
  '<b>Synology:</b> unter Systemsteuerung → Benutzer einen eigenen Benutzer „diktyo“ anlegen, Mitglied der Gruppe <i>administrators</i> (sonst liefert DSM keine Speicherdaten), <b>ohne</b> Zwei-Faktor-Anmeldung; bei „Anwendungen“ alles verweigern. Port 5001 (HTTPS) bzw. 5000 (HTTP).',
  '<b>QNAP:</b> unter Systemsteuerung → Benutzer einen eigenen Benutzer „diktyo“ in der Gruppe <i>administrators</i> anlegen, <b>ohne</b> Zwei-Schritt-Bestätigung; bei den Freigabe- und Anwendungsrechten alles verweigern. HTTPS-Port meist 443 (HTTP 8080).',
  '<b>TrueNAS:</b> rechts oben Benutzer → <i>API Keys</i> → Schlüssel erzeugen und als Passwort eintragen. „Schnittstelle: automatisch“ nutzt ab TrueNAS 25.04 JSON-RPC (WebSocket) und sonst REST. Unbedingt <b>HTTPS</b> eingeschaltet lassen – TrueNAS widerruft einen API-Schlüssel, der ohne Verschlüsselung gesendet wird.',
  '<b>Unraid (ab 7.2):</b> Einstellungen → Management Access → API-Schlüssel erzeugen (Rolle <i>viewer</i> genügt) und als Passwort eintragen. Ältere Versionen brauchen das Plugin „Unraid Connect“.',
];
DRIVER_HELP.dhcpleases = 'díktyo liest nur die vergebenen Adressen des DHCP-Servers: neue Geräte landen im Posteingang, IPs und Hostnamen bekannter Geräte bleiben aktuell.';
DRIVER_STEPS.dhcpleases = [
  'Für Netze, in denen díktyo nicht selbst hängt (dort sieht die passive DHCP-Erkennung nichts), oder wenn der Router keine eigene Integration hat. Pi-hole v6 und AdGuard Home liefern ihre Leases schon über die Pi-hole/AdGuard-Integration.',
  '<b>SSH:</b> Benutzer, der die Lease-Datei lesen darf (OpenWrt: root; ISC/Kea: Mitglied der passenden Gruppe). Ohne Pfad probiert díktyo die üblichen Orte: <span class="mono">/tmp/dhcp.leases</span> (OpenWrt), <span class="mono">/etc/pihole/dhcp.leases</span> (Pi-hole v5), <span class="mono">/var/lib/dhcp/dhcpd.leases</span> (ISC), <span class="mono">/var/dhcpd/var/db/dhcpd.leases</span> (pfSense/OPNsense), <span class="mono">/var/lib/kea/kea-leases4.csv</span> (Kea). Statt Passwort geht auch der Schlüssel von díktyo.',
  '<b>Kea Control Agent:</b> REST-Schnittstelle (Standard-Port 8000), Befehl lease4-get-all; Benutzer/Passwort nur, wenn im Control Agent Basic-Auth eingerichtet ist.',
  'Ein Lease sagt nichts darüber, ob ein Gerät gerade online ist – das bleibt Sache von Ping, Scan und Router-Integrationen.',
];
DRIVER_HELP.mikrotik = 'díktyo liest Ports, Clients (DHCP, ARP, Bridge, WLAN), Nachbarn und WAN; schalten nur über „Aktionen“ mit Bestätigung.';
DRIVER_STEPS.mikrotik = [
  'Zugang <b>RouterOS-API</b> (Standard, RouterOS 6 und 7): unter IP → Services den Dienst <b>api</b> (Port 8728) einschalten und bei „Available From“ die Adresse von díktyo erlauben. Mit TLS: <b>api-ssl</b> (Port 8729, braucht ein Zertifikat).',
  'Eigenen Benutzer anlegen – nur lesen:<pre>/user group add name=diktyo-read policy=read,api,!local,!telnet,!ssh,!ftp,!winbox,!web,!rest-api\n/user add name=diktyo group=diktyo-read password=GEHEIM</pre>Für <b>Aktionen</b> (Port, PoE, WLAN, Neustart, Wake-on-LAN) stattdessen <span class="mono">policy=read,write,reboot,test,api</span>.',
  'Alternativ <b>REST</b> (nur RouterOS 7): Dienst www-ssl (HTTPS, Zertifikat nötig) oder ab 7.9 www (HTTP), Recht rest-api statt api.',
  'Zugang <b>SNMP</b> (nur lesen, keine Aktionen; ohne DHCP-Namen): <pre>/snmp set enabled=yes\n/snmp community add name=diktyo addresses=192.168.88.0/24 read-access=yes write-access=no</pre>Für <b>SNMPv3</b> zusätzlich <span class="mono">security=private authentication-protocol=SHA1 authentication-password=… encryption-protocol=AES encryption-password=…</span> – der Community-Name ist dann der SNMP-Benutzer.',
  'Ein Konfigurations-Backup macht díktyo bei MikroTik nicht – dafür hat RouterOS eigene Backups (System → Backup, auch in die MikroTik-Cloud).',
  '<b>Internetsperre</b> (Aktion je Gerät und Quarantäne; braucht Aktionsrechte): díktyo trägt das Gerät in die Adressliste ein. Die Regel dazu einmal anlegen – oder unten „díktyo legt sie an“ wählen:<pre>/ip firewall filter add chain=forward action=drop src-address-list=diktyo-blocked out-interface-list=WAN comment="díktyo: Internetsperre" place-before=0</pre>',
];
const EVENT = { watch_change: 'Wachliste: Änderung', device_offline: 'Gerät offline', device_online: 'Gerät wieder online', new_device: 'Neues Gerät', action_undo_failed: 'Zurückschalten fehlgeschlagen', quarantined: 'Neues Gerät in Quarantäne', schedule_failed: 'Zeitplan fehlgeschlagen', firmware_update: 'Firmware-Update verfügbar', vpn_link: 'VPN-Standort' };
const RANGES = [[7200, '2 h'], [86400, '24 h'], [172800, '2 Tage'], [604800, '7 Tage']];
const fmtBps = v => {
  if (v == null || isNaN(v)) return '–';
  const u = [[1e9, 'Gbit/s'], [1e6, 'Mbit/s'], [1e3, 'kbit/s']].find(([f]) => v >= f) || [1, 'bit/s'];
  return (v / u[0]).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: v / u[0] < 10 ? 1 : 0 }) + ' ' + u[1];
};
const fmtUptime = s => { if (!s) return '–'; const d = Math.floor(s / 86400), hh = Math.floor(s % 86400 / 3600); return d ? t('{d} Tage {h} h', { d, h: hh }) : t('{h} h', { h: hh }); };

/* Liniendiagramm. series = [{name, color, points: [[ts, v], ...]}]. Achsenbeschriftung als HTML (bleibt lesbar). */
function chartSvg(series, since, { height = 150, fmt = fmtBps } = {}) {
  const W = 1000, H = 100, now = Date.now() / 1000, t0 = now - since;
  const max = niceMax(Math.max(1, ...series.flatMap(s => s.points.map(p => p[1]))));
  const x = ts => (ts - t0) / since * W, y = v => H - v / max * (H - 1);
  const lines = series.map(s => {
    if (!s.points.length) return '';
    const d = s.points.map((p, i) => `${i ? 'L' : 'M'}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(2)}`).join('');
    const area = `${d}L${x(s.points[s.points.length - 1][0]).toFixed(1)},${H}L${x(s.points[0][0]).toFixed(1)},${H}Z`;
    return `<path d="${area}" fill="${s.color}" opacity=".12"/><path d="${d}" fill="none" stroke="${s.color}" stroke-width="1.8" vector-effect="non-scaling-stroke"/>`;
  }).join('');
  const empty = series.every(s => !s.points.length);
  return `<div class="hbc line" style="--h:${height}px">
      <div class="hb-y">${[[0, max], [50, max / 2], [100, 0]].map(([p, v]) => `<span style="top:${p}%">${h(v ? fmt(v) : '0')}</span>`).join('')}</div>
      <div class="hb-plot"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img">
        ${[0, 25, 50, 75].map(g => `<line x1="0" x2="${W}" y1="${g}" y2="${g}" class="hb-grid"/>`).join('')}<line x1="0" x2="${W}" y1="${H}" y2="${H}" class="hb-zero"/>${lines}</svg>
        ${empty ? `<div class="hb-empty">${t('Noch keine Messwerte – sie entstehen mit jeder Abfrage.')}</div>` : ''}</div>
      <div></div><div class="hb-x"><span>${h(timeLabel(t0, since))}</span><span>${h(timeLabel(t0 + since / 2, since))}</span><span>${h(timeLabel(now, since))}</span></div>
    </div>
    <div class="legend">${series.map(s => `<span><i style="background:${s.color}"></i>${h(s.name)}</span>`).join('')}</div>`;
}

async function drawChart(el, pid, keys, names, since, opts = {}) {
  const r = await api('GET', `/api/profiles/${pid}/metrics?keys=${keys.join(',')}&since=${since}`);
  const colors = chartColors().slice(0, 4);
  el.innerHTML = chartSvg(keys.map((k, i) => ({ name: names[i], color: colors[i % colors.length], points: r.series[k] || [] })), since, opts);
}
const fmtBpsShort = v => {
  if (v == null || isNaN(v)) return '–';
  const u = [[1e9, 'G'], [1e6, 'M'], [1e3, 'k']].find(([f]) => v >= f) || [1, ''];
  return (v / u[0]).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: v / u[0] < 10 ? 1 : 0 }) + u[1];
};
/* Geschwindigkeitsklasse eines Ports mit Link (Mbit/s): unter 1 Gbit/s langsam, ab 2,5 Gbit/s schnell */
const speedCls = mbps => !mbps ? '' : mbps < 1000 ? 'sp-slow' : mbps >= 2500 ? 'sp-fast' : '';
const fmtLink = mbps => !mbps ? '' : mbps >= 1000 ? (mbps / 1000).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE') + ' Gbit/s' : mbps + ' Mbit/s';
const fmtW = v => v == null || isNaN(v) ? '–' : Math.abs(v) >= 1000
  ? `${(v / 1000).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: 2 })} kW`
  : `${(+v).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: v < 10 ? 1 : 0 })} W`;
const fmtBytes = v => {
  if (v == null || isNaN(v)) return '–';
  const u = [[1e12, 'TB'], [1e9, 'GB'], [1e6, 'MB'], [1e3, 'kB']].find(([f]) => v >= f) || [1, 'B'];
  return (v / u[0]).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: v / u[0] < 10 ? 1 : 0 }) + ' ' + u[1];
};
const fmtMs = v => v == null || isNaN(v) ? '–' : `${(+v).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: v < 10 ? 1 : 0 })} ms`;
const fmtDur = s => !s ? '–' : s < 60 ? `${s} s` : s < 3600 ? `${Math.round(s / 60)} min` : s < 86400 ? `${(s / 3600).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: 1 })} h` : t('{d} Tage {h} h', { d: Math.floor(s / 86400), h: Math.floor(s % 86400 / 3600) });
const pctCls = p => p == null ? 'muted' : p >= 99.9 ? 'okc' : p >= 98 ? 'warnc' : 'errtxt';
const fmtPct = a => a ? `<span class="${pctCls(a.pct)}">${a.pct.toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: a.pct >= 99.9 ? 2 : 1 })} %</span>` : '<span class="muted">–</span>';
/* Weboberfläche eines Shelly/Tasmota (im lokalen Netz, ohne Cloud) */
const webLink = (ip, label) => ip ? `<a class="btn sm" href="http://${h(ip)}/" target="_blank" rel="noopener noreferrer">${h(label || t('Weboberfläche öffnen'))} ↗</a>` : '';
/* Von díktyo angestoßenes Firmware-Update, das nach 20 Minuten nicht angekommen ist */
const fwStuck = (fw, ip) => fw?.stuck ? `<div class="hint-box small warnc" style="margin:6px 0">${t('Firmware-Update angestoßen {d}, das Gerät meldet aber weiterhin {v}. Meist kommt das Gerät nicht ins Internet oder das Update braucht eine Bestätigung im Gerät.', { d: h(fmtDate(new Date(fw.stuck.since * 1000).toISOString())), v: h(fw.stuck.installed || fw.installed || '?') })}
  ${ip ? ' ' + webLink(ip, t('Im Gerät prüfen')) : ''}</div>` : '';
const fwBadge = fw => !fw ? '' : fw.update ? `<span class="badge fwup" title="${h(t('Update verfügbar'))}">⬆ ${h(fw.latest || t('Update'))}</span>` : '';

function rangeButtons(cur) {
  return `<span class="ranges">${RANGES.map(([s, n]) => `<button type="button" class="sm ${s === cur ? 'on' : ''}" data-range="${s}">${t(n)}</button>`).join('')}</span>`;
}

/* Integrationen mit Diagrammen oder Port-/Gerätelisten bekommen im Raster doppelte Breite */
const BIG_CARDS = ['fritzbox', 'snmp', 'devolo', 'asuswrt', 'netgear', 'speedport', 'vodafone', 'tplink', 'onvif', 'printer', 'nut', 'proxmox', 'esxi', 'xcpng', 'omada', 'unifi', 'mikrotik', 'opnsense', 'openwrt', 'pfsense', 'edgeos', 'srm', 'ntopng'];

/* Kacheln ohne Lücken: jede Kachel belegt so viele 4-px-Zeilen, wie sie hoch ist; neu berechnet, sobald sich ihre Höhe ändert
   (Diagramme, aufgeklappte Kanaltabellen …). Die Reihenfolge bleibt zeilenweise von links nach rechts. */
function masonry(grid) {
  if (!grid) return;
  masonry.ro?.disconnect();
  grid.classList.add('masonry');
  const fit = card => {
    const hgt = card.getBoundingClientRect().height + 16;
    card.style.gridRowEnd = `span ${Math.max(1, Math.ceil(hgt / 4))}`;
  };
  const cards = [...grid.children].filter(c => c.classList.contains('integ'));
  cards.forEach(fit);
  if (window.ResizeObserver) {
    masonry.ro = new ResizeObserver(es => es.forEach(e => fit(e.target)));
    cards.forEach(c => masonry.ro.observe(c));
  }
}

async function tabIntegrations(ctx) {
  await meta(ctx.pid);  // Auswahllisten für den Gerätedialog („Gerät öffnen“)
  const P = `/api/profiles/${ctx.pid}`;
  const r = await api('GET', `${P}/integrations`);
  const drv = Object.fromEntries(r.drivers.map(d => [d.key, d]));
  const st = i => i.last_error && !i.last_ok ? 'err' : i.last_error ? 'warn' : i.last_ok ? 'ok' : 'none';
  const since = tabIntegrations.since || 7200;
  ctx.el.innerHTML = `
    <div class="grid-out">
      <form class="panel" id="mon"><h3>${t('Online-Überwachung')}</h3>
        <p class="muted small" style="margin-top:0">${t('Pingt alle bestätigten Geräte mit IP-Adresse im eingestellten Intervall und führt den Online-Verlauf. Geräte, die Ping verwerfen, werden über einen bekannten offenen Port geprüft.')}</p>
        <label class="chk"><input type="checkbox" name="enabled" ${r.monitor.enabled ? 'checked' : ''} ${ctx.canEdit ? '' : 'disabled'}> ${t('eingeschaltet')}</label>
        <label>${t('Intervall')}</label><select name="interval_s" ${ctx.canEdit ? '' : 'disabled'}>${r.intervals.map(v => `<option value="${v}" ${v === r.monitor.interval_s ? 'selected' : ''}>${v < 60 ? v + ' s' : v / 60 + ' min'}</option>`).join('')}</select>
        <p class="muted small">${t('Messwerte werden {n} Tage aufbewahrt (Einstellungen → Erkennung).', { n: r.metrics_days })}</p></form>
      <div class="panel"><h3>${t('Integrationen')}</h3>
        <p class="muted small" style="margin-top:0">${t('Geräte, die díktyo direkt abfragt. Die FRITZ!Box liefert alle angeschlossenen Geräte mit MAC-Adresse (auch aus Netzen hinter einem Router) und den WAN-Traffic; ein Switch per SNMP liefert Port-Status, Traffic und welches Gerät an welchem Port hängt.')}</p>
        ${ctx.canEdit ? `<div class="row"><button class="pri" data-add="fritzbox">${t('+ FRITZ!Box')}</button><button class="pri" data-add="snmp">${t('+ Switch (SNMP)')}</button><button class="pri" data-add="snmp" data-variant="cisco">${t('+ Cisco Switch')}</button><button class="pri" data-add="snmp" data-variant="generic">${t('+ Generischer Switch')}</button>
          <button class="pri" data-add="asuswrt">${t('+ ASUS (AiMesh)')}</button><button class="pri" data-add="netgear">${t('+ Netgear / Orbi')}</button><button class="pri" data-add="speedport">${t('+ Telekom Speedport')}</button><button class="pri" data-add="vodafone">${t('+ Vodafone Station')}</button><button class="pri" data-add="tplink">${t('+ TP-Link Deco / Archer')}</button><button class="pri" data-add="srm">${t('+ Synology Router')}</button><button class="pri" data-add="proxmox">${t('+ Proxmox')}</button><button class="pri" data-add="esxi">${t('+ VMware ESXi')}</button><button class="pri" data-add="xcpng">${t('+ XCP-ng')}</button><button class="pri" data-add="homeassistant">${t('+ Home Assistant')}</button>
          <button class="pri" data-add="omada">${t('+ Omada')}</button><button class="pri" data-add="unifi">${t('+ UniFi')}</button>
          <button class="pri" data-add="mikrotik">${t('+ MikroTik')}</button><button class="pri" data-add="opnsense">${t('+ OPNsense')}</button><button class="pri" data-add="pfsense">${t('+ pfSense')}</button><button class="pri" data-add="openwrt">${t('+ OpenWrt')}</button><button class="pri" data-add="edgeos">${t('+ EdgeRouter')}</button>
          <button class="pri" data-add="docker">${t('+ Docker')}</button><button class="pri" data-add="shelly">${t('+ Shelly / Tasmota')}</button><button class="pri" data-add="onvif">${t('+ Kameras (ONVIF)')}</button><button class="pri" data-add="printer">${t('+ Drucker')}</button><button class="pri" data-add="nut">${t('+ USV (NUT)')}</button><button class="pri" data-add="dnsfilter">${t('+ Pi-hole / AdGuard')}</button><button class="pri" data-add="devolo">${t('+ devolo Powerline')}</button>
          <button class="pri" data-add="radio">${t('+ Zigbee / Z-Wave / Matter (Thread)')}</button><button class="pri" data-add="nas">${t('+ NAS')}</button><button class="pri" data-add="dhcpleases">${t('+ DHCP-Leases')}</button><button class="pri" data-add="overlay">${t('+ VPN-Netz')}</button><button class="pri" data-add="ntopng">${t('+ ntopng')}</button></div>` : ''}</div>
    </div>
    <div class="grid-out" style="margin-top:16px"><div id="speedbox"></div><div id="prombox"></div></div>
    <div id="netqbox" style="margin-top:16px"></div>
    <div id="wifibox" style="margin-top:16px"></div>
    <p class="muted small">${t('Benachrichtigungen und Quarantäne stehen jetzt unter')} <a href="#/einstellungen/${ctx.pid}">${t('Einstellungen → Profil-Einstellungen')}</a>, ${t('Zeitpläne und letzte Aktionen im Reiter')} <a href="#/p/${ctx.pid}/aktionen">${t('Aktionen')}</a>.</p>
    <div id="ints" class="ints-grid" style="margin-top:16px">${r.integrations.map(i => `<div class="panel integ ${BIG_CARDS.includes(i.driver) ? 'big' : ''}" data-id="${i.id}">
        <div class="row between int-h"><div class="row"><span class="dot ${st(i)}"></span><b>${h(i.name)}</b><span class="muted mono small">${h(i.host)}</span>
          ${i.name !== drv[i.driver]?.name ? `<span class="badge">${h(t(drv[i.driver]?.name || i.driver))}</span>` : ''}${i.enabled ? '' : `<span class="badge">${t('pausiert')}</span>`}</div>
          <div class="row">${ctx.canEdit ? `<button class="sm" data-poll>${t('Jetzt abfragen')}</button><button class="sm" data-edit>${t('Bearbeiten')}</button><button class="sm danger" data-del>${t('Löschen')}</button>` : ''}</div></div>
        <p class="muted small" style="margin:4px 0 0">${i.last_ok ? t('zuletzt erfolgreich {d}', { d: h(ago(i.last_ok)) }) : t('noch nicht abgefragt')} · ${t('alle {n}', { n: i.interval_s < 60 ? i.interval_s + ' s' : i.interval_s / 60 + ' min' })}
          ${pollState(i)}${i.summary?.device_id ? ` · <a href="#" data-dev="${i.summary.device_id}">${t('Gerät öffnen')}</a>` : ''}</p>
        ${i.last_error ? `<p class="${i.last_ok ? 'warnc' : 'errtxt'} small">${h(ts(i.last_error))}</p>` : ''}
        ${i.can_backup ? `<p class="small cfgline"><b>${t('Konfiguration')}:</b> ${i.cfg_ok ? t('zuletzt gesichert {d}', { d: h(ago(i.cfg_ok)) }) : t('noch nicht gesichert')}
          ${i.cfg_result?.status === 'error' ? ` · <span class="${i.cfg_result.second_factor ? 'warnc' : 'errtxt'}">${h(t(i.cfg_result.message))}</span>` : i.cfg_result?.status === 'unchanged' ? ` · <span class="muted">${t('unverändert')}</span>` : ''}
          ${ctx.canEdit ? `<button class="sm" data-cfg>${t('Konfiguration sichern')}</button>` : ''}</p>` : ''}
        ${i.driver === 'fritzbox' ? fritzCard(i) : i.driver === 'snmp' ? snmpCard(i) : i.driver === 'asuswrt' ? asusCard(i) : ['netgear', 'speedport', 'vodafone', 'tplink', 'srm'].includes(i.driver) ? netgearCard(i) : ['proxmox', 'esxi', 'xcpng'].includes(i.driver) ? pveCard(i) : ['omada', 'unifi'].includes(i.driver) ? ctrlCard(i) : ['mikrotik', 'opnsense', 'openwrt', 'pfsense', 'edgeos'].includes(i.driver) ? mtCard(i) : i.driver === 'docker' ? dockerCard(i) : i.driver === 'shelly' ? shellyCard(i) : i.driver === 'onvif' ? onvifCard(i) : i.driver === 'printer' ? printerCard(i) : i.driver === 'nut' ? nutCard(i) : i.driver === 'dnsfilter' ? dnsCard(i) : i.driver === 'devolo' ? devoloCard(i) : i.driver === 'dhcpleases' ? leaseCard(i) : i.driver === 'nas' ? nasCard(i) : i.driver === 'radio' ? radioCard(i) : i.driver === 'overlay' ? vpnCard(i) : i.driver === 'ntopng' ? ntopCard(i) : haCard(i)}
      </div>`).join('') || `<div class="panel empty-box">${t('Noch keine Integration. Füge deine FRITZ!Box hinzu – das geht auch ohne Passwort.')}</div>`}</div>
    <h2>${t('Letzte Ereignisse')}</h2><div id="events"></div>`;
  api('GET', `${P}/events?limit=15`).then(({ events }) => {
    const el = $('#events', ctx.el); if (!el) return;
    el.innerHTML = events.length ? `<div class="table-wrap"><table class="compact"><tbody>${events.map(e => `<tr><td class="mono small">${h(fmtDate(e.ts))}</td>
      <td><span class="badge ${e.kind === 'device_offline' ? 'warn' : e.kind === 'new_device' ? 'owner' : 'ok'}">${t(EVENT[e.kind] || e.kind)}</span></td>
      <td>${e.device_id ? `<a href="#" data-ev="${e.device_id}">${h(e.data.name || '')}</a>` : h(e.data.name || '')}</td><td class="mono small">${h(e.data.ip || '')}</td>
      <td class="small muted">${e.delivered ? t('an HA gemeldet') : ''}</td></tr>`).join('')}</tbody></table></div>`
      : `<p class="muted small">${t('Noch keine Ereignisse. Sie entstehen, wenn bestätigte Geräte offline oder wieder online gehen oder neue Geräte auftauchen.')}</p>`;
    $$('[data-ev]', el).forEach(a => a.onclick = ev => { ev.preventDefault(); deviceDialog(ctx, +a.dataset.ev); });
  }).catch(() => { });

  const mon = $('#mon', ctx.el);
  mon.onchange = async () => {
    const v = fd(mon);
    try { await api('PUT', `${P}/monitor`, { enabled: !!v.enabled, interval_s: +v.interval_s }); toast(t('gespeichert')); } catch (e) { toast(e.message, true); }
  };
  $$('[data-add]', ctx.el).forEach(b => b.onclick = () => integrationDialog(ctx, null, b.dataset.variant ? snmpVariant(drv[b.dataset.add], b.dataset.variant) : drv[b.dataset.add]));
  let want = null;  // aus der Hilfe-Suche: Dialog der gewählten Integration öffnen
  try { want = sessionStorage.getItem('dk_add'); sessionStorage.removeItem('dk_add'); } catch { }
  const wb = want && $(`[data-add="${CSS.escape(want)}"]:not([data-variant])`, ctx.el);
  if (wb) { wb.scrollIntoView({ block: 'center' }); wb.classList.add('hs-flash'); if (ctx.canEdit) setTimeout(() => wb.click(), 250); }
  const waits = [];  // Diagramme und Zusatzbereiche: erst fertig, dann zeigen (kein Flackern beim Aktualisieren)
  for (const card of $$('.integ', ctx.el)) {
    const i = r.integrations.find(x => x.id === +card.dataset.id);
    const pb = $('[data-poll]', card);
    if (pb) pb.onclick = async () => { pb.disabled = true; pb.textContent = t('fragt ab …'); try { await api('POST', `${P}/integrations/${i.id}/poll`); ctx.reload(); } catch (e) { toast(e.message, true); pb.disabled = false; pb.textContent = t('Jetzt abfragen'); } };
    const eb = $('[data-edit]', card); if (eb) eb.onclick = () => integrationDialog(ctx, i, drv[i.driver]);
    const cb = $('[data-cfg]', card);
    if (cb) cb.onclick = async () => {
      cb.disabled = true;
      try {
        let r = await api('POST', `${P}/integrations/${i.id}/config-backup`);
        if (r.status === 'second_factor') {
          if (!await secondFactor(P, i, r)) { cb.disabled = false; return; }
          r = totpResult || await api('POST', `${P}/integrations/${i.id}/config-backup`);
        }
        toast(r.status === 'new' ? t('Konfiguration gesichert ({n} KB)', { n: Math.max(1, Math.round(r.size / 1024)) }) : t('Konfiguration unverändert seit der letzten Sicherung'));
        ctx.reload();
      } catch (e) { toast(e.message, true); cb.disabled = false; }
    };
    const db_ = $('[data-del]', card);
    if (db_) db_.onclick = async () => {
      if (!await confirmDlg(t('Integration löschen'), t('„{n}“ löschen? Die Geräte bleiben erhalten, die Messwerte werden gelöscht.', { n: h(i.name) }), t('Löschen'))) return;
      await api('DELETE', `${P}/integrations/${i.id}`); ctx.reload();
    };
    $$('[data-dev]', card).forEach(dv => dv.onclick = ev => { ev.preventDefault(); deviceDialog(ctx, +dv.dataset.dev); });
    const ch = $('.chartbox', card);
    if (ch) {
      const wanChart = ['fritzbox', 'unifi', 'asuswrt'].includes(i.driver);
      const dnsChart = i.driver === 'dnsfilter';
      const keys = () => dnsChart ? [`i${i.id}:dns:qpm`, `i${i.id}:dns:bpm`] : wanChart ? [`i${i.id}:wan:rx`, `i${i.id}:wan:tx`]
        : [`i${i.id}:port:${card.dataset.port || ch.dataset.port}:rx`, `i${i.id}:port:${card.dataset.port || ch.dataset.port}:tx`];
      const names = dnsChart ? [t('Anfragen/min'), t('blockiert/min')] : wanChart ? [t('Download'), t('Upload')] : [t('empfangen'), t('gesendet')];
      const draw = () => drawChart(ch, ctx.pid, keys(), names, tabIntegrations.since || 7200, dnsChart ? { fmt: v => fmtInt(Math.round(v)) } : {}).catch(() => { });
      if (ctx.canEdit) {
        const pb = document.createElement('button');
        pb.type = 'button'; pb.className = 'sm pinbtn-dyn'; pb.innerHTML = PIN_ICON + ' ' + h(t('An die Übersicht anheften'));
        pb.onclick = () => {
          const port = card.dataset.port || ch.dataset.port;
          pinNow(ctx.pid, dnsChart ? { title: `DNS · ${i.name}`, keys: keys(), names: ['Anfragen/min', 'blockiert/min'], unit: 'count', style: 'bars', mirror: false }
            : wanChart ? { title: `WAN · ${i.name}`, keys: keys(), names: ['Download', 'Upload'], unit: 'bps', style: 'bars', mirror: true }
            : { title: `${i.name} · ${t('Port')} ${port}`, keys: [`i${i.id}:port:${port}:tx`, `i${i.id}:port:${port}:rx`], names: ['gesendet', 'empfangen'], unit: 'bps', style: 'bars', mirror: true });
        };
        ch.after(pb);
      }
      $$('[data-range]', card).forEach(b => b.onclick = () => { tabIntegrations.since = +b.dataset.range; $$('[data-range]', card).forEach(x => x.classList.toggle('on', x === b)); draw(); });
      $$('[data-port]', card).forEach(b => b.onclick = () => { card.dataset.port = b.dataset.port; $$('.pstrip [data-port]', card).forEach(x => x.classList.toggle('sel', x === b)); $('.pname', card).textContent = b.title; draw(); });
      waits.push(draw());
    }
    const lc = $('.linechart', card), L = i.result?.line;
    if (lc && L) {
      const keys = L.kind === 'dsl' ? [`i${i.id}:line:snr_down`, `i${i.id}:line:snr_up`] : [`i${i.id}:line:snr_min`];
      const names = L.kind === 'dsl' ? ['Störabstand ↓', 'Störabstand ↑'] : ['schwächster Kanal'];
      waits.push(drawChart(lc, ctx.pid, keys, names.map(n => t(n)), 86400, { fmt: v => fmtDb(v), height: 110 }).catch(() => { }));
      if (ctx.canEdit) {
        const pb = document.createElement('button');
        pb.type = 'button'; pb.className = 'sm pinbtn-dyn'; pb.innerHTML = PIN_ICON + ' ' + h(t('An die Übersicht anheften'));
        pb.onclick = () => pinNow(ctx.pid, { title: `Leitung · ${i.name}`, keys, names, unit: 'dB', style: 'line', mirror: false });
        lc.after(pb);
      }
    }
  }
  masonry($('#ints', ctx.el));
  // Ansicht aktuell halten, solange der Reiter offen ist
  { const hb = document.createElement('div'); hb.style.marginTop = '16px'; ctx.el.appendChild(hb); waits.push(healthPanel(ctx, hb)); }
  { const cb = document.createElement('div'); cb.style.marginTop = '16px'; ctx.el.appendChild(cb); waits.push(checksPanel(ctx, cb)); }
  clearTimeout(tabIntegrations.timer);
  waits.push(speedSettings(ctx, $('#speedbox', ctx.el)), promPanel(ctx, $('#prombox', ctx.el)), netqPanel(ctx, $('#netqbox', ctx.el)), wifiPanel(ctx, $('#wifibox', ctx.el)));
  await Promise.allSettled(waits);
  // jede Minute aktualisieren: neue Ansicht unsichtbar fertig bauen und dann in einem Schritt tauschen
  tabIntegrations.timer = setTimeout(async () => {
    if (!document.body.contains(ctx.el) || !location.hash.endsWith('/integrationen') || $('#dlg').open) return;
    const fresh = document.createElement('div');
    fresh.id = ctx.el.id;
    try { await tabIntegrations({ ...ctx, el: fresh }); } catch { return; }
    if (document.body.contains(ctx.el) && location.hash.endsWith('/integrationen') && !$('#dlg').open) ctx.el.replaceWith(fresh);
  }, 60000);
  void since;
}

function fritzCard(i) {
  const res = i.result || {}, w = res.wan || {}, info = res.info || {};
  return `<div class="kv">${info.model ? `<span>${t('Modell')}: <b>${h(info.model)}</b></span>` : ''}${info.firmware ? `<span>FRITZ!OS: <b>${h(info.firmware)}</b></span>` : ''}
      ${w.connected != null ? `<span>${t('Internet')}: <b class="${w.connected ? 'okc' : 'offc'}">${w.connected ? t('verbunden') : t('getrennt')}</b></span>` : ''}
      ${w.max_down ? `<span>${t('Leitung')}: <b class="mono">↓ ${fmtBps(w.max_down)} · ↑ ${fmtBps(w.max_up)}</b></span>` : ''}
      ${w.uptime ? `<span>${t('online seit')}: <b>${fmtUptime(w.uptime)}</b></span>` : ''}
      ${res.hosts != null ? `<span>${t('Geräte')}: <b>${res.active} ${t('aktiv')} / ${res.hosts}</b></span>` : ''}
      <span>${t('Mesh-Topologie')}: <b>${res.auth ? t('ja') : t('nein (ohne Anmeldung)')}</b></span></div>
    ${w.rx_bps != null ? `<div class="wan-now"><span>↓ <b class="mono">${fmtBps(w.rx_bps)}</b></span><span>↑ <b class="mono">${fmtBps(w.tx_bps)}</b></span><small class="muted">${t('aktuell')}</small></div>` : ''}
    ${res.wlan?.length ? `<div class="kv">${res.wlan.map(x => `<span>WLAN: <b>${h(x.ssid)}</b> ${x.channel ? `(${t('Kanal')} ${h(x.channel)})` : ''}${x.enabled ? '' : ' – ' + t('aus')}</span>`).join('')}</div>` : ''}
    ${lineBlock(i)}
    <div class="row between" style="margin-top:8px"><b class="small">${t('WAN-Traffic')}</b>${rangeButtons(tabIntegrations.since || 7200)}</div>
    <div class="chartbox"></div>
    ${i.summary ? `<p class="muted small">${t('Letzte Abfrage: {n} aktive Geräte, {m} neu im Posteingang, {l} Verbindungen gesetzt.', { n: i.summary.hosts, m: i.summary.new, l: i.summary.links })}</p>` : ''}`;
}

/* Leitungswerte der FRITZ!Box: DSL (TR-064) oder Kabel (DOCSIS-Kanäle). Richtwerte wie im Treiber (fritzbox.py). */
const LINE_DS_PWR = [-8, 15], LINE_US_PWR = [35, 51];
const fmtDb = (v, u = 'dB') => v == null ? '–' : `${nf(v, 1)} ${u}`;
const outside = (v, [lo, hi]) => v != null && (v < lo || v > hi);
function lineBlock(i) {
  const L = i.result?.line;
  if (!L) return '';
  const hints = (L.hints || []).map(x => `<li class="${x.level === 'bad' ? 'errtxt' : 'warnc'}">${h(LANG === 'en' ? x.en : x.de)}</li>`).join('');
  const head = `<div class="row between" style="margin-top:10px"><b class="small">${L.kind === 'dsl' ? t('DSL-Leitung') : t('Kabelanschluss (DOCSIS)')}</b>
    ${L.ts ? `<small class="muted">${t('Stand {d}', { d: h(fmtDate(new Date(L.ts * 1000).toISOString())) })}</small>` : ''}</div>`;
  if (L.error) return `${head}<p class="small warnc">${h(t(L.error))}</p>`;
  let body;
  if (L.kind === 'dsl') {
    body = `<div class="kv">${L.status ? `<span>${t('Status')}: <b class="${L.status === 'Up' ? 'okc' : 'offc'}">${h(L.status)}</b></span>` : ''}
      <span>${t('Synchronisiert')}: <b class="mono">↓ ${fmtBps(L.rate_down)} · ↑ ${fmtBps(L.rate_up)}</b></span>
      ${L.max_down ? `<span>${t('möglich')}: <b class="mono">↓ ${fmtBps(L.max_down)} · ↑ ${fmtBps(L.max_up)}</b></span>` : ''}
      <span>${t('Störabstand')}: <b class="mono">↓ ${fmtDb(L.snr_down)} · ↑ ${fmtDb(L.snr_up)}</b></span>
      <span>${t('Dämpfung')}: <b class="mono">↓ ${fmtDb(L.att_down)} · ↑ ${fmtDb(L.att_up)}</b></span>
      ${L.crc != null ? `<span>${t('CRC-Fehler')}: <b class="mono">${fmtInt(L.crc)}</b></span>` : ''}${L.fec != null ? `<span>FEC: <b class="mono">${fmtInt(L.fec)}</b></span>` : ''}
      ${L.retrain != null ? `<span>${t('Neusynchronisierungen')}: <b class="mono">${fmtInt(L.retrain)}</b></span>` : ''}</div>`;
  } else {
    const rng = (a, b) => a == null ? '–' : a === b ? fmtDb(a, 'dBmV') : `${nf(a, 1)} … ${fmtDb(b, 'dBmV')}`;
    const ds = (L.ds || []).map(c => `<tr><td>${h(c.id ?? '')}</td><td>${h(c.docsis)}</td><td class="mono">${c.freq != null ? nf(c.freq, 1) : ''}</td><td>${h(c.mod || '')}</td>
      <td class="mono ${outside(c.power, LINE_DS_PWR) ? 'warnc' : ''}">${fmtDb(c.power, 'dBmV')}</td><td class="mono">${fmtDb(c.snr)}</td>
      <td class="mono">${fmtInt(c.corr || 0)}</td><td class="mono ${c.uncorr ? 'warnc' : ''}">${fmtInt(c.uncorr || 0)}</td></tr>`).join('');
    const us = (L.us || []).map(c => `<tr><td>${h(c.id ?? '')}</td><td>${h(c.docsis)}</td><td class="mono">${c.freq != null ? nf(c.freq, 1) : ''}</td><td>${h(c.mod || '')}</td>
      <td>${h(c.multiplex || '')}</td><td class="mono ${outside(c.power, LINE_US_PWR) ? 'warnc' : ''}">${fmtDb(c.power, 'dBmV')}</td></tr>`).join('');
    body = `<div class="kv"><span>${t('Kanäle')}: <b class="mono">↓ ${L.ds_30 || 0} × 3.0${L.ds_31 ? ` + ${L.ds_31} × 3.1` : ''} · ↑ ${L.us_30 || 0} × 3.0${L.us_31 ? ` + ${L.us_31} × 3.1` : ''}</b></span>
      <span>${t('Pegel')} ↓: <b class="mono">${rng(L.ds_pwr_min, L.ds_pwr_max)}</b></span><span>${t('Pegel')} ↑: <b class="mono">${rng(L.us_pwr_min, L.us_pwr_max)}</b></span>
      <span>${t('schwächster Kanal (MSE/MER)')}: <b class="mono">${fmtDb(L.snr_min)}</b></span>
      <span>${t('Fehler korrigierbar / nicht korrigierbar')}: <b class="mono">${fmtInt(L.corr || 0)} / ${fmtInt(L.uncorr || 0)}</b></span></div>
      <details class="small"><summary>${t('Alle Kanäle')}</summary>
        <div class="table-wrap line-chans"><table class="compact"><thead><tr><th>↓ ${t('Kanal')}</th><th>DOCSIS</th><th>MHz</th><th>${t('Modulation')}</th><th>${t('Pegel')}</th><th>MSE/MER</th><th>${t('korr.')}</th><th>${t('nicht korr.')}</th></tr></thead><tbody>${ds}</tbody></table></div>
        ${us ? `<div class="table-wrap"><table class="compact"><thead><tr><th>↑ ${t('Kanal')}</th><th>DOCSIS</th><th>MHz</th><th>${t('Modulation')}</th><th>${t('Verfahren')}</th><th>${t('Pegel')}</th></tr></thead><tbody>${us}</tbody></table></div>` : ''}
        <p class="muted">${t('Richtwerte: Pegel ↓ {a} bis {b} dBmV, ↑ {c} bis {d} dBmV; MSE bei 256QAM ab 32 dB, MER bei DOCSIS 3.1 ab 35 dB. Die Grenzen deines Netzbetreibers können abweichen.', { a: LINE_DS_PWR[0], b: LINE_DS_PWR[1], c: LINE_US_PWR[0], d: LINE_US_PWR[1] })}</p>
      </details>`;
  }
  return `${head}${body}${hints ? `<ul class="small line-hints">${hints}</ul>` : ''}
    <div class="row between" style="margin-top:6px"><b class="small">${t('Störabstand')} · 24 h</b></div><div class="linechart"></div>`;
}

function snmpCard(i) {
  const res = i.result || {}, info = res.info || {}, ports = res.ports || [];
  const first = (ports.find(p => p.oper === 'up') || ports[0] || {}).port_no || 1;
  return `<div class="kv">${info.name ? `<span>${t('Name')}: <b>${h(info.name)}</b></span>` : ''}${info.descr ? `<span>${h(info.descr.slice(0, 80))}</span>` : ''}
      ${info.vendor || info.model ? `<span>${t('Modell')}: <b>${h([info.vendor, info.model].filter(Boolean).join(' '))}</b></span>` : ''}
      ${info.serial ? `<span>${t('Seriennummer')}: <b class="mono">${h(info.serial)}</b></span>` : ''}${info.firmware ? `<span>Firmware: <b>${h(info.firmware)}</b></span>` : ''}
      ${info.temperature != null ? `<span>${t('Temperatur')}: <b>${info.temperature} °C</b></span>` : ''}${info.cpu != null ? `<span>CPU: <b>${info.cpu} %</b></span>` : ''}
      ${info.uptime ? `<span>${t('läuft seit')}: <b>${fmtUptime(info.uptime)}</b></span>` : ''}
      ${ports.length ? `<span>${t('Ports')}: <b>${ports.filter(p => p.oper === 'up').length} ${t('aktiv')} / ${ports.length}</b></span>` : ''}
      ${res.fdb_size != null ? `<span>${t('gelernte MAC-Adressen')}: <b>${res.fdb_size}</b></span>` : ''}</div>
    ${ports.length ? `<div class="pstrip">${ports.map(p => `<button type="button" class="pp ${p.oper} ${p.oper === 'up' ? speedCls(p.speed) : ''}${p.port_no === first ? ' sel' : ''}" data-port="${p.port_no}"
        title="${t('Port')} ${p.port_no}${p.alias ? ' · ' + h(p.alias) : ''} · ${p.oper === 'up' ? (p.speed >= 1000 ? p.speed / 1000 + ' Gbit/s' : p.speed + ' Mbit/s') : t('kein Link')}${p.macs.length ? ' · ' + t('{n} MAC-Adressen', { n: p.macs.length }) : ''}${p.lldp ? ' · LLDP: ' + h(p.lldp.name) : ''}">${p.port_no}</button>`).join('')}</div>
      ${ports.some(p => p.oper === 'up' && speedCls(p.speed)) ? `<div class="legend topo-legend small" style="margin-top:6px"><span><i class="lg up"></i>1 Gbit/s</span>${ports.some(p => p.oper === 'up' && speedCls(p.speed) === 'sp-slow') ? `<span><i class="lg sp-slow"></i>${t('10/100 Mbit/s')}</span>` : ''}${ports.some(p => p.oper === 'up' && speedCls(p.speed) === 'sp-fast') ? `<span><i class="lg sp-fast"></i>${t('ab 2,5 Gbit/s')}</span>` : ''}</div>` : ''}
      <div class="row between" style="margin-top:8px"><b class="small">${t('Traffic')} · <span class="pname">${t('Port')} ${first}</span></b>${rangeButtons(tabIntegrations.since || 7200)}</div>
      <div class="chartbox" data-port="${first}"></div>` : ''}`;
}

function devoloCard(i) {
  const r = i.result || {}, ad = r.adapters || [], name = Object.fromEntries(ad.map(a => [a.mac, a.name]));
  const mbit = v => v == null ? '–' : `${fmtInt(Math.round(v))} Mbit/s`;
  const seen = new Set(), rates = (r.rates || []).filter(x => { const k = [x.src, x.dst].sort().join(); if (seen.has(k) || !name[x.src] || !name[x.dst]) return false; seen.add(k); return true; });
  return `${r.info?.technology ? `<div class="kv"><span>${t('Technik')}: <b>${h(r.info.technology)}</b></span>${r.info.network ? `<span>${t('Netzname')}: <b>${h(r.info.network)}</b></span>` : ''}</div>` : ''}
    <div class="table-wrap"><table class="compact"><thead><tr><th>${t('Adapter')}</th><th>${t('Modell')}</th><th>IP</th><th>Firmware</th><th>${t('Geräte')}</th></tr></thead><tbody>
    ${ad.map(a => `<tr><td><b>${h(a.name)}</b>${a.router ? ` <span class="badge ok">${t('am Router')}</span>` : ''}</td><td>${h(a.product)}</td><td class="mono small">${h(a.ip || '')}</td>
      <td class="small">${h(a.firmware || '')}${a.update ? ` <span class="badge warn" title="${h(a.latest || '')}">${t('Update')}</span>` : ''}</td>
      <td class="small">${a.bridged ? t('{n} an LAN', { n: a.bridged }) : ''}${a.bridged && a.clients ? ' · ' : ''}${a.clients ? t('{n} per WLAN', { n: a.clients }) : ''}</td></tr>`).join('')}</tbody></table></div>
    ${rates.length ? `<b class="small" style="display:block;margin-top:10px">${t('Datenraten zwischen den Adaptern')}</b><div class="table-wrap"><table class="compact"><tbody>
      ${rates.map(x => `<tr><td>${h(name[x.src])} → ${h(name[x.dst])}</td><td class="mono small">${mbit(x.tx)}</td><td class="muted small">${t('zurück')}</td><td class="mono small">${mbit(x.rx)}</td></tr>`).join('')}</tbody></table></div>` : ''}`;
}

function netgearCard(i) {
  const r = i.result || {}, info = r.info || {}, s = i.summary || {};
  return `<div class="kv">${info.model ? `<span>${t('Modell')}: <b>${h(info.model)}</b></span>` : ''}${info.firmware ? `<span>Firmware: <b>${h(info.firmware)}</b></span>` : ''}
      ${info.mode ? `<span>${t('Betriebsart')}: <b>${h(info.mode)}</b></span>` : ''}
      ${r.clients != null ? `<span>${t('Clients')}: <b>${r.online} ${t('online')}</b> (${t('{n} per WLAN', { n: r.wlan })})</span>` : ''}
      ${Object.entries(r.bands || {}).map(([b, n]) => `<span class="muted small">${h(b)}: <b>${n}</b></span>`).join('')}
      ${r.blocked ? `<span class="muted small">${t('gesperrt')}: <b>${r.blocked}</b></span>` : ''}${r.guests ? `<span class="muted small">${t('Gastnetz')}: <b>${r.guests}</b></span>` : ''}
      ${info.variant ? `<span class="muted small">${t('Firmware-Variante')}: <b>${h(info.variant)}</b></span>` : ''}</div>
    ${r.wan && (r.wan.connected != null || r.wan.max_down || r.wan.ip) ? `<div class="kv">${r.wan.connected != null ? `<span><span class="dot ${r.wan.connected ? 'on' : 'off'}"></span> ${t('Internet')}: <b>${r.wan.connected ? t('verbunden') : t('getrennt')}</b></span>` : ''}
      ${r.wan.max_down ? `<span>${t('Leitung')}: <b class="mono">${fmtBps(r.wan.max_down)} / ${fmtBps(r.wan.max_up || 0)}</b></span>` : ''}${r.wan.ip ? `<span>${t('WAN-Adresse')}: <b class="mono">${h(r.wan.ip)}</b></span>` : ''}</div>` : ''}
    ${r.login_note ? `<p class="small" style="color:var(--warn)">${h(t(r.login_note))}</p>` : ''}
    ${r.nodes?.length ? `<div class="kv">${r.nodes.map(n => `<span><span class="dot ${n.online ? 'on' : 'off'}"></span> <b>${h(n.name)}</b> <span class="mono small">${h(n.ip)}</span>
      <small class="muted">${n.wired_backhaul ? t('LAN-Backhaul') : t('Funk-Backhaul')}${n.firmware ? ` · ${h(n.firmware)}` : ''}</small></span>`).join('')}</div>` : ''}
    ${s.links != null ? `<p class="muted small">${t('Letzte Abfrage: {n} neu im Posteingang, {l} Verbindungen gesetzt.', { n: s.new, l: s.links })}</p>` : ''}`;
}

function asusCard(i) {
  const r = i.result || {}, info = r.info || {}, s = i.summary || {}, tr = r.traffic || {}, ta = r.analyzer;
  const names = Object.fromEntries((i.devices_by_mac || []).map(x => [x.mac, x.name]));
  const trafficHtml = Object.keys(tr).length ? `<div class="tmon">${Object.entries(tr).filter(([k]) => k !== 'bridge').map(([k, x]) => `<div class="tm"><span class="muted small">${h(t(x.name))}</span>
      <b class="mono">↓ ${fmtBps(k === 'wan' ? x.rx_bps : x.tx_bps)}</b><b class="mono">↑ ${fmtBps(k === 'wan' ? x.tx_bps : x.rx_bps)}</b>
      <small class="muted">${t('gesamt')} ↓ ${fmtBytes(k === 'wan' ? x.rx_total : x.tx_total)} · ↑ ${fmtBytes(k === 'wan' ? x.tx_total : x.rx_total)}</small></div>`).join('')}</div>` : '';
  const topHtml = ta?.clients?.length ? `<div style="margin-top:8px"><b class="small">${t('Letzte 24 Stunden (Traffic Analyzer)')}</b>
      <div class="table-wrap"><table class="compact"><tbody>${ta.clients.slice(0, 8).map(x => `<tr><td>${h(names[x.mac] || x.mac)}</td>
        <td class="mono small">↓ ${fmtBytes(x.rx)}</td><td class="mono small">↑ ${fmtBytes(x.tx)}</td><td class="mono small"><b>${fmtBytes(x.rx + x.tx)}</b></td></tr>`).join('')}</tbody></table></div></div>` : '';
  return `<div class="kv">${info.model ? `<span>${t('Modell')}: <b>${h(info.model)}</b></span>` : ''}${info.firmware ? `<span>Firmware: <b>${h(info.firmware)}</b></span>` : ''}
      ${r.clients != null ? `<span>${t('Clients')}: <b>${r.online} ${t('online')} / ${r.clients}</b> (${t('{n} per WLAN', { n: r.wlan })})</span>` : ''}</div>
    ${r.nodes?.length ? `<div class="kv">${r.nodes.map(n => `<span><span class="dot ${n.online ? 'on' : 'off'}"></span> <b>${h(n.name)}</b> <span class="mono small">${h(n.ip)}</span> <small class="muted">${n.wired_backhaul ? t('LAN-Backhaul') : n.ip === info.ip ? t('Hauptrouter') : t('Mesh')}</small></span>`).join('')}</div>` : ''}
    ${r.guest?.length ? `<div class="kv">${r.guest.map(g => `<span><span class="dot ${g.enabled ? 'on' : 'off'}"></span> ${t('Gastnetz')} <b>${h(g.ssid)}</b> <small class="muted">${h(g.band)}</small></span>`).join('')}</div>` : ''}
    ${r.lacp != null ? `<div class="kv"><span><span class="dot ${r.lacp ? 'on' : 'off'}"></span> ${t('Link Aggregation (LACP)')}: <b>${r.lacp ? t('an') : t('aus')}</b></span></div>` : ''}
    ${r.sdn ? `<p class="muted small">${t('Gastnetze laufen über „Gastnetz Pro“ (SDN) – Schalten aus díktyo wird dafür noch nicht unterstützt.')}</p>` : ''}
    ${trafficHtml}
    ${tr.wan ? `<div class="row between" style="margin-top:8px"><b class="small">${t('WAN-Traffic')}</b>${rangeButtons(tabIntegrations.since || 7200)}</div><div class="chartbox"></div>` : ''}
    ${topHtml}
    ${s.links != null ? `<p class="muted small">${t('Letzte Abfrage: {n} neu im Posteingang, {l} Verbindungen gesetzt.', { n: s.new, l: s.links })}</p>` : ''}`;
}

/* Zweiter Faktor: Hinweis anzeigen, Status abfragen, bis bestätigt oder abgebrochen. -> true bei Erfolg */
let totpResult = null;
async function secondFactor(P, i, r, { totp = true } = {}) {
  let timer = null;
  totpResult = null;
  const html = `<p>${t('Die FRITZ!Box schützt den Export ihrer Einstellungen mit einem zweiten Faktor. Bitte jetzt bestätigen:')}</p>
    <ol class="steps">${r.button ? `<li>${t('eine <b>beliebige Taste an der FRITZ!Box</b> drücken (z. B. Connect/WPS oder DECT)')}</li>` : ''}
      ${r.dtmf ? `<li>${t('oder an einem angeschlossenen Telefon <b class="mono">{c}</b> wählen', { c: h(r.dtmf) })}</li>` : ''}
      ${totp ? `<li>${t('oder den <b>Code aus der Authenticator-App</b> eingeben (wenn in der FRITZ!Box eingerichtet):')}
        <div class="row" style="margin-top:6px"><input name="totp" inputmode="numeric" autocomplete="one-time-code" maxlength="8" placeholder="123456" style="max-width:140px">
        <button type="button" class="sm pri" data-totp>${t('Code senden')}</button></div></li>` : ''}</ol>
    <p class="muted small" id="sfst">${t('Warte auf Bestätigung …')}</p>`;
  const ok = await dialog(t('Bestätigung an der FRITZ!Box'), html, {
    ok: null,
    onOpen: (f, close) => {
      const started = Date.now();
      const send = async () => {
        const code = $('[name=totp]', f).value.replace(/\s/g, '');
        if (!/^\d{6,8}$/.test(code)) { $('.dlg-err', f).textContent = t('Der Code aus der App hat 6 Ziffern'); return; }
        clearInterval(timer); $('[data-totp]', f).disabled = true; $('#sfst', f).textContent = t('Sende Code und exportiere …');
        await api('DELETE', `${P}/integrations/${i.id}/second-factor`).catch(() => { });
        try { totpResult = await api('POST', `${P}/integrations/${i.id}/config-backup`, { totp: code }); close(true); }
        catch (e) { $('.dlg-err', f).textContent = e.message; $('[data-totp]', f).disabled = false; $('#sfst', f).textContent = ''; }
      };
      if ($('[data-totp]', f)) {
        $('[data-totp]', f).onclick = send;
        $('[name=totp]', f).addEventListener('keydown', ev => { if (ev.key === 'Enter') { ev.preventDefault(); send(); } });
      }
      const err = msg => { clearInterval(timer); const e = $('.dlg-err', f); e.textContent = msg; $('#sfst', f).hidden = true; };
      timer = setInterval(async () => {
        if (!document.body.contains(f) || !$('#dlg').open) return clearInterval(timer);
        try {
          const s = await api('GET', `${P}/integrations/${i.id}/second-factor`);
          if (s.state === 'authenticated') { clearInterval(timer); return close(true); }
          if (s.state !== 'waitingforauth' || Date.now() - started > 180000) {
            err({ blocked: t('Gesperrt – zu viele Versuche. Bis zu 60 Minuten warten.'), anotherauthprocess: t('Eine andere Bestätigung läuft gerade.'),
              disabled: t('Zweiter Faktor ist an der FRITZ!Box ausgeschaltet.'), failure: t('Interner Fehler der FRITZ!Box.') }[s.state] || t('Zeit abgelaufen oder abgebrochen.'));
          }
        } catch (e) { err(e.message); }
      }, 2000);
    },
  });
  clearInterval(timer);
  if (ok !== true) api('DELETE', `${P}/integrations/${i.id}/second-factor`).catch(() => { });
  return ok === true;
}

/* ---------------------------------------------------------------- Schaltaktionen */
const UNDO = [['', 'nicht automatisch'], ['15', 'nach 15 Minuten'], ['60', 'nach 1 Stunde'], ['120', 'nach 2 Stunden'], ['morning', 'morgen um 6:00']];

async function actionsBox(ctx, did, el, port = 0) {
  if (!ctx.isOwner) { el.innerHTML = ''; return; }
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/devices/${did}/actions${port ? `?port=${port}` : ''}`); } catch { el.innerHTML = ''; return; }
  if (r.ports?.length && !port) {  // Switch: Port wählen, dann seine Aktionen
    el.innerHTML = `<h4>${t('Aktionen')}</h4><div class="row"><label style="margin:0">${t('Switch-Port')}</label>
      <select data-psel style="width:auto"><option value="">${t('– Port wählen –')}</option>${r.ports.map(p => `<option value="${p.port_no}">${p.port_no}${p.name && p.name !== String(p.port_no) ? ' · ' + h(p.name) : ''} – ${p.admin === 'down' ? t('abgeschaltet') : p.oper === 'up' ? t('Link') : t('kein Link')}${p.poe ? ' · PoE' : ''}</option>`).join('')}</select></div><div data-pact></div>`;
    $('[data-psel]', el).onchange = ev => { const sub = $('[data-pact]', el); if (ev.target.value) actionsBox(ctx, did, sub, +ev.target.value); else sub.innerHTML = ''; };
    return;
  }
  if (!r.actions.length) { el.innerHTML = port ? `<p class="muted small">${t('Für diesen Port gibt es keine Aktionen.')}</p>` : ''; return; }
  el.innerHTML = `${port ? '' : `<h4>${t('Aktionen')}</h4>`}<div class="act-list">${r.actions.map((a, n) => `<button type="button" class="sm ${a.danger ? 'warn-btn' : ''}" data-act="${n}"
      ${a.blocked ? `disabled title="${h(t(a.blocked))}"` : `title="${h(t(a.detail))}"`}>${h(t(a.label))}</button>`).join('')}</div>
    ${r.actions.some(a => a.blocked) ? `<p class="muted small">${r.actions.filter(a => a.blocked).map(a => `${h(t(a.label))}: ${h(t(a.blocked))}`).join('<br>')}</p>` : ''}`;
  $$('[data-act]', el).forEach(b => b.onclick = async () => { if (await runAction(ctx, did, r.actions[+b.dataset.act], port)) actionsBox(ctx, did, el, port); });
  if (!port) {
    const box = document.createElement('div'); el.appendChild(box);
    scheduleList(ctx, box, did);
    const rbox = document.createElement('div'); el.appendChild(rbox);
    ruleList(ctx, rbox, did);
  }
}

const DAY_NAMES = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];
const daysText = ds => ds.length === 7 ? t('täglich') : ds.join() === '0,1,2,3,4' ? t('Mo–Fr') : ds.join() === '5,6' ? t('Sa, So') : ds.map(i => t(DAY_NAMES[i])).join(', ');

async function scheduleList(ctx, el, did = 0) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/schedules${did ? `?device_id=${did}` : ''}`); } catch { return; }
  if (!r.schedules.length) { el.innerHTML = did ? '' : `<p class="muted small">${t('Noch keine Zeitpläne. Anlegen über die Aktionen eines Geräts → „Zeitplan anlegen“.')}</p>`; return; }
  el.innerHTML = `${did ? `<h4>${t('Zeitpläne')}</h4>` : ''}<div class="table-wrap"><table class="compact"><tbody>
    ${r.schedules.map(s => `<tr class="${s.enabled ? '' : 'off-row'}"><td>${h(t(s.label))}${!did && s.device ? ` · <b>${h(s.device)}</b>` : ''}</td>
      <td class="small mono">${h(daysText(s.days))} ${h(s.start)}${s.end ? '–' + h(s.end) : ''}</td>
      <td class="small muted">${s.enabled && s.next_run ? t('nächster Lauf {d}', { d: h(fmtDate(s.next_run)) }) : !s.enabled ? t('pausiert') : ''}
        ${s.last_result ? `<br><span class="${s.last_result.includes(': done') ? '' : 'errtxt'}">${t('zuletzt')}: ${h(s.last_result)}</span>` : ''}</td>
      <td class="act">${ctx.isOwner ? `<button class="sm" data-st="${s.id}" data-en="${s.enabled ? 0 : 1}">${s.enabled ? t('pausieren') : t('fortsetzen')}</button>
        <button class="sm danger" data-sd="${s.id}">${t('Löschen')}</button>` : ''}</td></tr>`).join('')}</tbody></table></div>`;
  $$('[data-st]', el).forEach(b => b.onclick = async () => { await api('PUT', `/api/profiles/${ctx.pid}/schedules/${b.dataset.st}`, { enabled: !!+b.dataset.en }); scheduleList(ctx, el, did); });
  $$('[data-sd]', el).forEach(b => b.onclick = async () => {
    if (!await confirmDlg(t('Zeitplan löschen'), t('Diesen Zeitplan löschen?'), t('Löschen'))) return;
    await api('DELETE', `/api/profiles/${ctx.pid}/schedules/${b.dataset.sd}`); scheduleList(ctx, el, did);
  });
}

async function ruleList(ctx, el, did = 0) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/rules${did ? `?device_id=${did}` : ''}`); } catch { return; }
  if (!r.rules.length) { el.innerHTML = did ? '' : `<p class="muted small">${t('Noch keine Regeln. Anlegen über die Aktionen eines Geräts → „Regel anlegen“, z. B. bei einer Kamera „PoE an Port 5 neu starten“, wenn sie offline ist.')}</p>`; return; }
  const cls = s => s === 'fired' ? 'okc' : s === 'failed' ? 'errtxt' : s === 'skipped' ? 'warnc' : 'muted';
  el.innerHTML = `${did ? `<h4>${t('Regeln')}</h4>` : ''}<div class="table-wrap"><table class="compact"><tbody>
    ${r.rules.map(x => `<tr class="${x.enabled ? '' : 'off-row'}"><td>${x.trigger === 'offline' ? t('Wenn {d} {m} min offline', { d: `<b>${h(x.trigger_device)}</b>`, m: x.delay_min })
        : t('Wenn „{c}“ an {d} {m} min gestört', { c: h(x.check || '?'), d: `<b>${h(x.trigger_device)}</b>`, m: x.delay_min })}
        → ${h(t(x.label))}${x.restores ? ` <span class="muted small">(${t('nach 1 min zurück')})</span>` : ''}</td>
      <td class="small muted">${t('Pause {c} min, höchstens {n}× am Tag', { c: x.cooldown_min, n: x.max_per_day })}${!x.enabled ? ' · ' + t('pausiert') : ''}
        ${x.last_result ? `<br><span class="${cls(x.state)}">${t('zuletzt')}: ${h(ts(x.last_result))}</span>` : ''}</td>
      <td class="act">${ctx.isOwner ? `<button class="sm" data-rt="${x.id}" data-en="${x.enabled ? 0 : 1}">${x.enabled ? t('pausieren') : t('fortsetzen')}</button>
        <button class="sm danger" data-rd="${x.id}">${t('Löschen')}</button>` : ''}</td></tr>`).join('')}</tbody></table></div>`;
  $$('[data-rt]', el).forEach(b => b.onclick = async () => { await api('PUT', `/api/profiles/${ctx.pid}/rules/${b.dataset.rt}`, { enabled: !!+b.dataset.en }); ruleList(ctx, el, did); });
  $$('[data-rd]', el).forEach(b => b.onclick = async () => {
    const ok = await confirmDlg(t('Regel löschen'), t('Diese Regel löschen?'), t('Löschen'));
    if (ok) await api('DELETE', `/api/profiles/${ctx.pid}/rules/${b.dataset.rd}`);
    if (did) deviceDialog(ctx, did); else ruleList(ctx, el, did);
  });
}

async function healthPanel(ctx, el) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/health`); } catch { return; }
  if (!r.devices.length) { el.innerHTML = ''; return; }
  const ups = r.devices.filter(d => d.firmware?.update);
  const show = r.devices.slice(0, tabIntegrations.healthAll ? 500 : 15);
  el.innerHTML = `<div class="panel"><div class="row between"><h3 style="margin:0">${t('Erreichbarkeit & Firmware')}</h3>
      <span class="row" style="gap:6px;flex-wrap:nowrap;align-items:center"><select class="sm" style="width:auto;margin:0" data-rmonth title="${t('Verfügbarkeitsbericht')}"></select>
        <a class="btn sm" data-rpdf href="#">${t('Bericht (PDF)')}</a></span></div>
    <div class="muted small" style="text-align:right;margin:4px 0">${ups.length ? `<span class="warnc">${ups.length === 1 ? t('1 Firmware-Update verfügbar') : t('{n} Firmware-Updates verfügbar', { n: ups.length })}</span>` : t('Firmware aktuell, soweit bekannt')}</div>
    <div class="table-wrap"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>24 h</th><th>7 ${t('Tage')}</th><th>${t('Ausfälle')}</th><th>${t('Ø Antwortzeit')}</th><th>${t('Firmware')}</th></tr></thead><tbody>
      ${show.map(d => `<tr><td><span class="dot ${d.online === 1 ? 'on' : d.online === 0 ? 'off' : ''}"></span> <a href="#" data-hdev="${d.id}">${h(d.name)}</a></td>
        <td class="mono small">${fmtPct(d.a24)}</td><td class="mono small">${fmtPct(d.a7)}</td>
        <td class="mono small">${d.a24 ? d.a24.outages : '–'}${d.a7 && d.a7.outages ? ` <span class="muted">(${t('7 T')}: ${d.a7.outages})</span>` : ''}</td>
        <td class="mono small">${fmtMs(d.rtt)}</td><td class="small">${d.firmware ? `<span class="mono">${h(d.firmware.installed || '')}</span> ${fwBadge(d.firmware)}` : ''}</td></tr>`).join('')}
    </tbody></table></div>
    ${r.devices.length > 15 ? `<button class="sm link" data-hall>${tabIntegrations.healthAll ? t('weniger anzeigen') : t('alle {n} anzeigen', { n: r.devices.length })}</button>` : ''}
    <p class="muted small">${t('Verfügbarkeit aus der Online-Überwachung (nur der überwachte Zeitraum zählt), Antwortzeit als Mittel der letzten 24 Stunden. Firmware-Angaben liefern FRITZ!Box, ASUS, MikroTik, UniFi, Omada und Proxmox.')}</p></div>`;
  $$('[data-hdev]', el).forEach(a => a.onclick = ev => { ev.preventDefault(); deviceDialog(ctx, +a.dataset.hdev); });
  const all = $('[data-hall]', el); if (all) all.onclick = () => { tabIntegrations.healthAll = !tabIntegrations.healthAll; healthPanel(ctx, el); };
  reportPicker(ctx, $('[data-rmonth]', el), $('[data-rpdf]', el));
}

// Verfügbarkeitsbericht je Monat als PDF (Verfügbarkeit, Ausfälle, Antwortzeiten der Infrastruktur, Speedtests)
async function reportPicker(ctx, sel, a) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/report/months?lang=${LANG}`); } catch { sel.remove(); a.remove(); return; }
  sel.innerHTML = r.months.map((m, i) => `<option value="${m.key}">${h(m.label)}${i === 0 ? ' · ' + t('bisher') : ''}</option>`).join('');
  const upd = () => { a.href = `/api/profiles/${ctx.pid}/report/availability.pdf?month=${sel.value}&lang=${LANG}`; };
  sel.onchange = upd; upd();
}

async function deviceHealth(ctx, did, el) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/devices/${did}/health`); } catch { el.innerHTML = ''; return; }
  const a = r.availability, fw = r.firmware;
  if (!a['24'] && !a['168'] && !fw && r.rtt_24h == null && !r.today && !r.live && !r.vpn) { el.innerHTML = ''; return; }
  const cell = (x, label) => `<div class="hcell"><span class="muted small">${t(label)}</span><b class="mono">${fmtPct(x)}</b>${x ? `<span class="small muted">${x.outages === 1 ? t('1 Ausfall') : t('{n} Ausfälle', { n: x.outages })}${x.longest_s ? ' · ' + t('längster {d}', { d: fmtDur(x.longest_s) }) : ''}</span>` : ''}</div>`;
  el.innerHTML = `<h4>${t('Erreichbarkeit')}</h4>
    ${fw?.installed ? `<p class="small">${t('Firmware')}: <b class="mono">${h(fw.installed)}</b> <span class="muted">· ${t('Quelle')}: ${h(fw.source)}</span></p>` : ''}
    ${r.live ? `<p class="small">${t('Gerade')}: <b class="mono">↓ ${fmtBps(r.live.down)} · ↑ ${fmtBps(r.live.up)}</b> <span class="muted">· ${h(r.live.source)}</span></p>` : ''}
    ${r.today ? `<p class="small">${t('Letzte 24 Stunden')}: <b class="mono">↓ ${fmtBytes(r.today.rx)} · ↑ ${fmtBytes(r.today.tx)}</b> <span class="muted">· ${h(r.today.source)}</span></p>` : ''}
    ${a['24'] || a['168'] ? `<div class="hcells">${cell(a['24'], '24 Stunden')}${cell(a['168'], '7 Tage')}${cell(a['720'], '30 Tage')}
      <div class="hcell"><span class="muted small">${t('Ø Antwortzeit (24 h)')}</span><b class="mono">${fmtMs(r.rtt_24h)}</b></div></div>` : ''}
    ${r.rtt_24h != null ? `<div class="row between" style="margin-top:8px"><b class="small">${t('Antwortzeit')}</b><span class="row">${ctx.canEdit ? pinBtn({ title: `${r.name || ''} · ${t('Antwortzeit')}`.replace(/^ · /, ''), keys: [`d${did}:rtt`], names: ['Antwortzeit'], unit: 'ms', style: 'line' }) : ''}${rangeButtons(deviceHealth.since || 86400)}</span></div><div class="chartbox"></div>` : ''}`;
  if (r.vpn) el.insertAdjacentHTML('beforeend', vpnHealth(r.vpn, did, ctx));
  const vr = $('[data-vpnrtt]', el), vt = $('[data-vpntr]', el);
  if (vr) drawChart(vr, ctx.pid, [`d${did}:vpn_rtt`], [t('Laufzeit durch den Tunnel')], 86400, { fmt: fmtMs, height: 110 }).catch(() => { });
  if (vt) drawChart(vt, ctx.pid, [`d${did}:vpn_rx`, `d${did}:vpn_tx`], [t('empfangen'), t('gesendet')], 86400, { fmt: fmtBpsShort, height: 110 }).catch(() => { });
  const ch = $('.chartbox:not([data-vpnrtt]):not([data-vpntr])', el);
  if (ch) {
    const draw = () => drawChart(ch, ctx.pid, [`d${did}:rtt`], [t('Antwortzeit')], deviceHealth.since || 86400, { fmt: fmtMs, height: 120 }).catch(() => { });
    $$('[data-range]', el).forEach(b => b.onclick = () => { deviceHealth.since = +b.dataset.range; $$('[data-range]', el).forEach(x => x.classList.toggle('on', x === b)); draw(); });
    draw();
  }
}

async function quarantinePanel(ctx, el) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/quarantine`); } catch { return; }
  const act = r.devices.filter(x => x.status === 'active' || x.status === 'error' || x.status === 'release_failed');
  el.innerHTML = `<div class="panel"><div class="row between"><h3 style="margin:0">${t('Quarantäne für neue Geräte')}</h3>
      ${r.owner ? `<label class="chk" style="margin:0"><input type="checkbox" data-qen ${r.settings.enabled ? 'checked' : ''} ${r.available ? '' : 'disabled'}> ${t('eingeschaltet')}</label>` : ''}</div>
    <p class="muted small">${r.available ? t('Neue Geräte, die nach dem Einschalten auftauchen, bekommen keinen Internetzugang, bis du sie im Posteingang übernimmst. Das Heimnetz bleibt erreichbar. Ausgenommen sind Infrastruktur, díktyo selbst und Netze, die keine der Integrationen sperren kann (z. B. das Gastnetz).')
        + ` ${t('Sperre über')}: ${r.gateways.map(g => h(g.name)).join(', ')}.`
      : t('Dafür wird eine Integration gebraucht, die den Internetzugang sperren kann: FRITZ!Box mit Benutzer, OPNsense mit Alias oder MikroTik über RouterOS-API/REST.')}</p>
    ${r.owner && r.available ? `<label class="chk small"><input type="checkbox" data-qrand ${r.settings.random ? 'checked' : ''}> ${t('auch Geräte mit zufälliger (privater) MAC-Adresse')}</label>` : ''}
    ${act.length ? `<div class="table-wrap"><table class="compact"><tbody>${act.map(x => `<tr><td><b>${h(x.device)}</b> <span class="mono small">${h(x.ip)}</span></td>
        <td class="small">${x.status === 'active' ? `<span class="warnc">${t('gesperrt seit {d}', { d: h(fmtDate(x.since)) })}</span>${x.via ? ` <span class="muted">· ${h(x.via)}</span>` : ''}` : `<span class="errtxt">${h(ts(x.message || x.status))}</span>`}</td>
        <td class="act">${x.device_id ? `<button class="sm" data-qopen="${x.device_id}">${t('Gerät öffnen')}</button>` : ''}${r.owner ? `<button class="sm" data-qrel="${x.id}">${t('Freigeben')}</button>` : ''}</td></tr>`).join('')}
      </tbody></table></div>` : r.settings.enabled ? `<p class="muted small">${t('Zurzeit ist kein Gerät in Quarantäne.')}</p>` : ''}</div>`;
  const save = async () => {
    try { await api('PUT', `/api/profiles/${ctx.pid}/quarantine`, { enabled: $('[data-qen]', el).checked, random: $('[data-qrand]', el) ? $('[data-qrand]', el).checked : true }); toast(t('gespeichert')); quarantinePanel(ctx, el); }
    catch (e) { toast(e.message, true); quarantinePanel(ctx, el); }
  };
  const en = $('[data-qen]', el); if (en) en.onchange = save;
  const rd = $('[data-qrand]', el); if (rd) rd.onchange = save;
  $$('[data-qopen]', el).forEach(b => b.onclick = () => deviceDialog(ctx, +b.dataset.qopen));
  $$('[data-qrel]', el).forEach(b => b.onclick = async () => {
    const P = `/api/profiles/${ctx.pid}`;
    try {
      let x = await api('POST', `${P}/quarantine/${b.dataset.qrel}/release`);
      if (x.status === 'second_factor') {
        const q = r.devices.find(y => y.id === +b.dataset.qrel);
        if (!await secondFactor(P, { id: q.integration_id || 0 }, x, { totp: false })) return;
        x = await api('POST', `${P}/quarantine/${b.dataset.qrel}/release`);
      }
      toast(t('Freigegeben')); quarantinePanel(ctx, el);
    } catch (e) { toast(e.message, true); }
  });
}

const RULE_KINDS = ['poe_cycle', 'port', 'reboot', 'relay', 'vm', 'container', 'wol', 'poe'];
async function runAction(ctx, did, a, port = 0) {
  const P = `/api/profiles/${ctx.pid}`;
  const ruleOk = RULE_KINDS.includes(a.kind) && ctx.isOwner;
  const cks = ruleOk ? ((await api('GET', `${P}/devices/${did}/checks`).catch(() => ({ checks: [] }))).checks || []) : [];
  const off = (a.kind === 'port' && a.params?.up === false) || (['relay', 'poe'].includes(a.kind) && a.params?.on === false);
  const v = await dialog(t(a.label), `<p>${h(t(a.detail)) || t('Aktion ausführen?')}</p>
    <div class="row mode-sw"><label class="chk"><input type="radio" name="mode" value="now" checked> ${t('Jetzt ausführen')}</label>
      <label class="chk"><input type="radio" name="mode" value="plan"> ${t('Zeitplan anlegen')}</label>
      ${ruleOk ? `<label class="chk"><input type="radio" name="mode" value="rule"> ${t('Regel anlegen')}</label>` : ''}</div>
    ${ruleOk ? `<div data-rule hidden><label>${t('Auslösen, wenn')}</label><select name="trigger">
        <option value="offline">${t('dieses Gerät offline ist')}</option>${cks.map(x => `<option value="check:${x.id}">${t('Dienst-Prüfung „{c}“ gestört ist', { c: h(x.label) })}</option>`).join('')}</select>
      <div class="grid3"><div><label>${t('seit (Minuten)')}</label><input name="delay_min" type="number" min="1" max="1440" value="3"></div>
        <div><label>${t('Pause danach (Minuten)')}</label><input name="cooldown_min" type="number" min="5" max="1440" value="30"></div>
        <div><label>${t('höchstens je Tag')}</label><input name="max_per_day" type="number" min="1" max="24" value="3"></div></div>
      <p class="muted small">${off ? t('Abschalten wird nach 1 Minute automatisch zurückgenommen – das ist der Neustart.') + ' ' : ''}${t('Einmal je Ausfall; nicht, wenn das übergeordnete Gerät ebenfalls offline ist oder gerade viele Geräte gleichzeitig ausfallen. Jede Auslösung wird protokolliert und gemeldet (Benachrichtigung „Regel ausgelöst“).')}</p></div>` : ''}
    <div data-now>${a.undo ? `<label>${t('Automatisch zurückschalten')}</label><select name="undo">${UNDO.map(([k, n]) => `<option value="${k}">${t(n)}</option>`).join('')}</select>` : ''}
      <p class="muted small">${t('Vorher sichert díktyo die Konfiguration, falls die letzte Sicherung älter als eine Stunde ist. Die Aktion wird protokolliert.')}</p></div>
    <div data-plan hidden><label>${t('Wochentage')}</label><div class="row days">${DAY_NAMES.map((n, i) => `<label class="chk"><input type="checkbox" name="d${i}" ${i < 5 ? 'checked' : ''}> ${t(n)}</label>`).join('')}</div>
      <div class="grid2"><div><label>${a.undo ? t('Von') : t('Um')}</label><input name="start" type="time" value="${a.kind === 'internet' ? '22:00' : '03:00'}"></div>
        ${a.undo ? `<div><label>${t('Bis (dann zurück)')}</label><input name="end" type="time" value="${a.kind === 'internet' ? '06:30' : '07:00'}"></div>` : ''}</div>
      <p class="muted small">${a.undo ? t('Zu Beginn schaltet díktyo, am Ende zurück – nur an diesen Zeitpunkten; Änderungen von Hand dazwischen bleiben bestehen.') : t('Läuft an den gewählten Tagen einmal zur angegebenen Uhrzeit.')}
        ${a.kind === 'internet' || a.kind === 'wlan' ? ' ' + t('Verlangt die FRITZ!Box für diese Aktion eine Bestätigung, kann der Zeitplan nicht automatisch schalten – díktyo meldet das dann.') : ''}</p></div>`,
    { ok: t('Ausführen'), danger: a.danger, onOk: f => fd(f), onOpen: f => {
      $$('[name=mode]', f).forEach(r => r.onchange = () => {
        const m = $('[name=mode]:checked', f).value;
        $('[data-plan]', f).hidden = m !== 'plan'; $('[data-now]', f).hidden = m !== 'now';
        const rb = $('[data-rule]', f); if (rb) rb.hidden = m !== 'rule';
        $('button[type=submit]', f).textContent = m === 'plan' ? t('Zeitplan speichern') : m === 'rule' ? t('Regel speichern') : t('Ausführen');
      });
    } });
  if (!v) return false;
  if (v.mode === 'rule') {
    const [trig, cid] = v.trigger.split(':');
    try {
      await api('POST', `${P}/devices/${did}/rules`, { key: a.key, trigger: trig === 'check' ? 'check_down' : 'offline', check_id: cid ? +cid : null,
        delay_min: +v.delay_min, cooldown_min: +v.cooldown_min, max_per_day: +v.max_per_day, port });
      toast(t('Regel gespeichert'));
      return true;
    } catch (e) { toast(e.message, true); return false; }
  }
  if (v.mode === 'plan') {
    const days = DAY_NAMES.map((_, i) => v[`d${i}`] ? i : null).filter(x => x !== null);
    try {
      await api('POST', `${P}/devices/${did}/schedules`, { key: a.key, days, start: v.start, end: v.end || null, port });
      toast(t('Zeitplan gespeichert'));
      return true;
    } catch (e) { toast(e.message, true); return false; }
  }
  const body = { key: a.key, undo: v.undo || null, port };
  try {
    let r = await api('POST', `${P}/devices/${did}/actions`, body);
    if (r.status === 'second_factor') {
      if (!await secondFactor(P, { id: a.integration_id }, r, { totp: false })) return false;
      r = await api('POST', `${P}/devices/${did}/actions`, body);
    }
    toast([r.message, r.backup, r.undo_at ? t('Zurück um {d}', { d: fmtDate(r.undo_at) }) : ''].filter(Boolean).join(' · '));
    return true;
  } catch (e) { toast(e.message, true); return false; }
}

async function recentActions(ctx, el) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/actions`); } catch { return; }
  if (!r.actions.length) { el.innerHTML = `<div class="panel"><h3>${t('Letzte Aktionen')}</h3><p class="muted small">${t('Noch keine Aktionen. Schalten geht im Gerätedialog unter „Aktionen“.')}</p></div>`; return; }
  el.innerHTML = `<div class="panel"><h3>${t('Letzte Aktionen')}</h3><div class="table-wrap"><table class="compact"><tbody>
    ${r.actions.map(x => `<tr><td class="mono small">${h(fmtDate(x.created))}</td><td>${h(t(x.label))}${x.device ? ` · <b>${h(x.device)}</b>` : ''}</td>
      <td class="small ${x.status === 'done' ? 'okc' : 'errtxt'}">${h(x.status === 'done' ? (x.message || t('erledigt')) : x.message)}</td>
      <td class="small muted">${h(x.user)}</td>
      <td class="small">${x.undo_at && !x.undone ? `${t('zurück um {d}', { d: h(fmtDate(x.undo_at)) })} ${ctx.isOwner ? `<button class="sm link" data-cu="${x.id}">${t('abbrechen')}</button>` : ''}`
        : x.undone ? `<span class="${(x.undo_result || '').startsWith('done') ? 'muted' : 'errtxt'}">${t('zurückgeschaltet')}${(x.undo_result || '').startsWith('done') ? '' : ': ' + h(x.undo_result)}</span>` : ''}</td></tr>`).join('')}
  </tbody></table></div></div>`;
  $$('[data-cu]', el).forEach(b => b.onclick = async () => { await api('DELETE', `/api/profiles/${ctx.pid}/actions/${b.dataset.cu}/undo`); recentActions(ctx, el); });
}

/* Reiter „Aktionen“: Zeitpläne und letzte Aktionen (früher unten im Reiter Integrationen) */
async function tabActions(ctx) {
  ctx.el.innerHTML = `<div class="stack"><div class="panel"><h3>${t('Regeln')}</h3><div id="rulebox"></div></div><div class="panel"><h3>${t('Zeitpläne')}</h3><div id="schedbox"></div></div><div id="recentact"></div></div>`;
  await Promise.allSettled([ruleList(ctx, $('#rulebox', ctx.el)), scheduleList(ctx, $('#schedbox', ctx.el)), recentActions(ctx, $('#recentact', ctx.el))]);
}
window.INV.aktionen = tabActions;

const fmtInt = v => v == null ? '–' : (+v).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE');

function dnsCard(i) {
  const r = i.result || {}, s = r.summary || {}, inf = r.info || {}, cl = r.clients || [];
  const byMac = Object.fromEntries((i.devices_by_mac || []).map(x => [x.ip || x.mac, x]));
  return `<div class="kv"><span>${h(inf.kind === 'adguard' ? 'AdGuard Home' : 'Pi-hole')} <b>${h(inf.version || '')}</b></span>
      <span>${inf.kind === 'adguard' ? t('Schutz') : t('Werbeblocker')}: <b class="${inf.blocking ? 'okc' : 'offc'}">${inf.blocking ? t('an') : t('aus')}</b></span>
      <span>${t('Anfragen')}: <b class="mono">${fmtInt(s.queries)}</b></span><span>${t('blockiert')}: <b class="mono">${fmtInt(s.blocked)} (${(s.pct ?? 0).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE')} %)</b></span>
      ${s.listed ? `<span>${t('Sperrliste')}: <b class="mono">${fmtInt(s.listed)}</b> ${t('Domains')}</span>` : ''}</div>
    <div class="row between" style="margin-top:8px"><b class="small">${t('Anfragen je Minute')}</b>${rangeButtons(tabIntegrations.since || 7200)}</div><div class="chartbox"></div>
    ${cl.length ? `<div class="table-wrap"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>${t('Anfragen')}</th><th>${t('blockiert')}</th><th>%</th></tr></thead><tbody>
      ${cl.slice(0, 15).map(x => { const dv = byMac[x.ip]; return `<tr><td>${dv ? `<a href="#" data-dev="${dv.id}">${h(dv.name)}</a>` : h(x.name || x.ip)} <span class="mono muted small">${h(x.ip)}</span></td>
        <td class="mono small">${fmtInt(x.queries)}</td><td class="mono small">${fmtInt(x.blocked)}</td><td class="mono small">${x.pct != null ? x.pct.toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE') : '–'}</td></tr>`; }).join('')}</tbody></table></div>
      <p class="muted small">${t('Zeitraum: {w}', { w: h(t(inf.window || '24 h')) })}${r.top_domains?.length ? ` · ${t('Meistblockiert')}: ${r.top_domains.slice(0, 5).map(d => h(d.domain)).join(', ')}` : ''}</p>` : ''}`;
}

function nutCard(i) {
  const r = i.result || {}, us = r.ups || [];
  const mins = s => s == null ? '–' : s >= 3600 ? `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min` : `${Math.round(s / 60)} min`;
  return us.map(u => {
    const bad = u.on_battery || u.low_battery, cls = u.low_battery ? 'risk' : u.on_battery ? 'warn' : 'ok';
    const label = u.low_battery ? t('Akku schwach') : u.on_battery ? t('auf Akku') : (u.flags || []).includes('OL') ? t('am Netz') : (u.state ? t(u.state) : '–');
    return `<div class="prn"><div class="kv"><span><span class="dot ${bad ? 'off' : 'on'}"></span> <b>${h(u.desc || u.name)}</b> <span class="mono muted small">${h(u.name)}</span></span>
      <span class="badge ${cls}">${h(label)}</span>${u.replace_battery ? `<span class="badge risk">${t('Akku tauschen')}</span>` : ''}
      ${u.model ? `<span class="small">${h(u.mfr || '')} ${h(u.model)}</span>` : ''}</div>
      <div class="kv">${u.charge != null ? `<span class="supply" style="grid-template-columns:auto 90px 46px"><span class="small">${t('Ladung')}</span><div class="sbar"><i style="width:${u.charge}%;background:${u.charge <= 30 ? 'var(--warn)' : 'var(--ok, #2ecc71)'}"></i></div><b class="mono small">${u.charge} %</b></span>` : ''}
        <span class="small">${t('Restlaufzeit')}: <b class="mono">${mins(u.runtime_s)}</b></span>
        ${u.load != null ? `<span class="small">${t('Last')}: <b class="mono">${u.load} %</b>${u.power_w != null ? ` <span class="muted">(${fmtW(u.power_w)})</span>` : ''}</span>` : ''}
        ${u.input_v != null ? `<span class="small">${t('Eingang')}: <b class="mono">${u.input_v} V</b></span>` : ''}
        ${u.temperature != null ? `<span class="small">${t('Temperatur')}: <b class="mono">${u.temperature} °C</b></span>` : ''}
        ${u.battery_date ? `<span class="small muted">${t('Akku von')} ${h(u.battery_date)}</span>` : ''}</div></div>`;
  }).join('') || `<p class="muted small">${t('Noch keine USV gelesen.')}</p>`;
}

const SUPPLY_COL = { schwarz: '#8b929c', cyan: '#00AEEF', magenta: '#EC008C', gelb: '#FFD400', foto: '#555', grau: '#888' };
function printerCard(i) {
  const r = i.result || {}, ps = r.printers || [], errs = r.errors || [];
  const byIp = Object.fromEntries((i.devices_by_mac || []).map(x => [x.ip, x]));
  const bar = s => {
    const pct = s.percent, low = pct != null && pct <= 10;
    return `<div class="supply" title="${h(s.name)}"><span class="small">${h(s.name)}</span>
      <div class="sbar"><i style="width:${pct ?? 0}%;background:${SUPPLY_COL[s.color] || 'var(--accent)'}"></i></div>
      <span class="mono small" style="${low ? 'color:var(--warn);font-weight:600' : ''}">${pct != null ? pct + ' %' + (s.waste ? ' ' + t('frei') : '') : h(t(s.note === 'vorhanden' ? 'vorhanden' : 'unbekannt'))}</span></div>`;
  };
  return `<div class="kv"><span>${t('Drucker')}: <b>${ps.length}</b></span>${errs.length ? `<span style="color:var(--warn)">${t('ohne Antwort')}: <b>${errs.length}</b></span>` : ''}</div>
    ${ps.map(p => { const dv = byIp[p.ip]; const bad = p.device_state === 'gestört' || p.device_state === 'Warnung';
      return `<div class="prn"><div class="kv"><span><span class="dot ${bad ? 'off' : 'on'}"></span> <b>${dv ? `<a href="#" data-dev="${dv.id}">${h(dv.name)}</a>` : h(p.name || p.ip)}</b> <span class="mono muted small">${h(p.ip)}</span></span>
        <span class="small">${h(p.model || '')}</span>${p.state ? `<span class="small">${t('Zustand')}: <b>${h(t(p.state))}</b></span>` : ''}
        ${p.pages != null ? `<span class="small">${t('Seiten')}: <b class="mono">${p.pages.toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE')}</b></span>` : ''}
        <a href="http://${h(p.ip)}/" target="_blank" rel="noopener noreferrer" title="${h(t('Weboberfläche öffnen'))}">↗</a></div>
        ${(p.supplies || []).length ? `<div class="supplies">${p.supplies.map(bar).join('')}</div>` : ''}
        ${(p.alerts || []).length ? `<p class="small" style="color:var(--warn);margin:4px 0 0">${p.alerts.map(a => h(a)).join(' · ')}</p>` : ''}</div>`; }).join('')}
    ${errs.length ? `<p class="small" style="color:var(--warn)">${errs.map(e => `${h(e.ip)}: ${h(t(e.error))}`).join('<br>')}</p>` : ''}`;
}

function onvifCard(i) {
  const r = i.result || {}, devs = r.devices || [], errs = r.errors || [];
  const byIp = Object.fromEntries((i.devices_by_mac || []).map(x => [x.ip, x]));
  return `<div class="kv"><span>${t('Kameras')}: <b>${devs.length}</b></span>${errs.length ? `<span style="color:var(--warn)">${t('ohne Antwort')}: <b>${errs.length}</b></span>` : ''}</div>
    ${devs.length ? `<div class="table-wrap"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>${t('Modell')}</th><th>${t('Kanäle')}</th><th>${t('Uhr')}</th><th>${t('Firmware')}</th><th></th></tr></thead><tbody>
      ${devs.map(d => { const dv = byIp[d.ip]; const drift = d.drift_s != null && Math.abs(d.drift_s) >= 120;
        return `<tr><td>${dv ? `<a href="#" data-dev="${dv.id}">${h(dv.name)}</a>` : h(d.hostname || d.ip)} <span class="mono muted small">${h(d.ip)}${d.port && d.port !== 80 ? ':' + d.port : ''}</span></td>
        <td class="small">${h(d.vendor || '')} ${h(d.model || '')}${d.serial ? `<div class="muted small mono">${h(d.serial)}</div>` : ''}</td>
        <td class="mono small">${d.channels ?? '–'}</td>
        <td class="small">${d.drift_s == null ? '–' : drift ? `<span class="badge warn" title="${h(t('Die Uhr der Kamera weicht ab – Aufnahmen tragen eine falsche Zeit. NTP an der Kamera einschalten.'))}">${d.drift_s > 0 ? '+' : ''}${Math.round(d.drift_s / 60)} min</span>` : `<span class="badge ok">${t('stimmt')}</span>`}</td>
        <td class="small"><span class="mono">${h(d.firmware?.installed || '')}</span> ${fwBadge(d.firmware)}</td>
        <td><a href="http://${h(d.ip)}/" target="_blank" rel="noopener noreferrer" title="${h(t('Weboberfläche öffnen'))}">↗</a></td></tr>`; }).join('')}</tbody></table></div>` : ''}
    ${errs.length ? `<p class="small" style="color:var(--warn)">${errs.map(e => `${h(e.ip)}: ${h(t(e.error))}`).join('<br>')}</p>` : ''}`;
}

function shellyCard(i) {
  const r = i.result || {}, devs = r.devices || [];
  const total = devs.reduce((a, d) => a + (d.power_w || 0), 0);
  const byIp = Object.fromEntries((i.devices_by_mac || []).map(x => [x.ip, x]));
  return `<div class="kv"><span>${t('Geräte')}: <b>${devs.length}</b></span><span>${t('Leistung zusammen')}: <b class="mono">${fmtW(total)}</b></span></div>
    ${devs.length ? `<div class="table-wrap"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>${t('Modell')}</th><th>${t('Ausgänge')}</th><th>${t('Leistung')}</th><th>${t('Energie')}</th><th>${t('WLAN')}</th><th>${t('Firmware')}</th><th></th></tr></thead><tbody>
      ${devs.map(d => { const dv = byIp[d.ip]; return `<tr><td>${dv ? `<a href="#" data-dev="${dv.id}">${h(dv.name)}</a>` : h(d.name || d.ip)} <span class="mono muted small">${h(d.ip)}</span>
        ${dv && d.name && d.name !== dv.name ? `<div class="muted small">${t('im Gerät')}: ${h(d.name)}</div>` : ''}</td>
        <td class="small">${h(d.kind === 'tasmota' ? 'Tasmota' : `Shelly Gen${d.gen || 1}`)} · ${h(d.model || '')}</td>
        <td>${(d.channels || []).map(c => `<span class="badge ${c.on ? 'ok' : ''}" title="${h(c.name)}">${c.on ? t('an') : t('aus')}</span>`).join(' ') || '<span class="muted">–</span>'}</td>
        <td class="mono small">${fmtW(d.power_w)}</td><td class="mono small">${d.energy_kwh != null ? `${d.energy_kwh.toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: 1 })} kWh` : '–'}</td>
        <td class="mono small">${d.rssi != null ? (d.kind === 'tasmota' ? `${d.rssi} %` : `${d.rssi} dBm`) : '–'}</td>
        <td class="small"><span class="mono">${h(d.firmware?.installed || '')}</span> ${fwBadge(d.firmware)}</td>
        <td><a href="http://${h(d.ip)}/" target="_blank" rel="noopener noreferrer" title="${h(t('Weboberfläche öffnen'))}">↗</a></td></tr>`; }).join('')}</tbody></table></div>`
    : `<p class="muted small">${t('Noch kein Gerät gefunden. Mit „auto“ zuerst einen Netzscan laufen lassen oder IPs eintragen.')}</p>`}`;
}

/* Gerätedialog: Leistung eines Shelly/Tasmota mit Verlauf */
function smartBox(ctx, d, el) {
  const s = d.smart;
  if (!s) { el.innerHTML = ''; return; }
  el.innerHTML = `<div class="row between" style="margin-top:22px"><h4 style="margin:0;border:0;padding:0">${t('Leistung')} <small class="muted">· ${h(s.kind === 'tasmota' ? 'Tasmota' : `Shelly Gen${s.gen || 1}`)}${s.device_name ? ' · ' + t('im Gerät') + ': ' + h(s.device_name) : ''}</small></h4>
      ${webLink(s.ip)}</div>${fwStuck(d.firmware_info || null, s.ip)}
    <div class="speed-now"><span>${t('Jetzt')} <b class="mono">${fmtW(s.power_w)}</b></span>
      ${s.energy_kwh != null ? `<span>${t('Energie gesamt')} <b class="mono">${s.energy_kwh.toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: 2 })} kWh</b></span>` : ''}
      ${s.voltage ? `<span>${t('Spannung')} <b class="mono">${(+s.voltage).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: 1 })} V</b></span>` : ''}
      ${(s.channels || []).map(c => `<span>${h(t(c.name))} <b class="${c.on ? 'okc' : 'offc'}">${c.on ? t('an') : t('aus')}</b></span>`).join('')}</div>
    <div class="row between" style="margin-top:6px"><span class="muted small">${t('Stand {d}', { d: h(fmtDate(s.ts)) })}</span><span class="row">${ctx.canEdit ? pinBtn({ title: `${d.name} · ${t('Leistung')}`, keys: [`d${d.id}:power`], names: ['Leistung'], unit: 'W', style: 'line' }) : ''}${rangeButtons(smartBox.since || 86400)}</span></div>
    <div class="chartbox" data-power></div>`;
  const draw = () => drawChart($('[data-power]', el), ctx.pid, [`d${d.id}:power`], [t('Leistung')], smartBox.since || 86400, { fmt: fmtW, height: 110 }).catch(() => { });
  $$('[data-range]', el).forEach(b => b.onclick = () => { smartBox.since = +b.dataset.range; $$('[data-range]', el).forEach(x => x.classList.toggle('on', x === b)); draw(); });
  draw();
}

function dockerCard(i) {
  const r = i.result || {}, info = r.info || {}, cts = r.containers || [];
  return `<div class="kv">${info.version ? `<span>Docker: <b>${h(info.version)}</b></span>` : ''}${info.os ? `<span>${h(info.os)}</span>` : ''}
      <span>${t('Container')}: <b>${cts.filter(x => x.state === 'running').length} ${t('laufen')} / ${cts.length}</b></span></div>
    ${cts.length ? `<div class="kv">${cts.slice(0, 40).map(x => `<span title="${h(x.image)} · ${h(x.status)}${x.ports.length ? ' · ' + h(x.ports.join(', ')) : ''}"><span class="dot ${x.state === 'running' ? 'on' : 'off'}"></span> ${h(x.name)}</span>`).join('')}</div>` : ''}`;
}

function mtCard(i) {
  const r = i.result || {}, info = r.info || {}, w = r.wan || {};
  return `<div class="kv">${info.model ? `<span>${t('Modell')}: <b>${h(info.model)}</b></span>` : ''}${info.version ? `<span>${{ opnsense: 'Version', openwrt: 'OpenWrt', pfsense: 'pfSense', edgeos: 'EdgeOS' }[i.driver] || 'RouterOS'}: <b>${h(info.version)}</b></span>` : ''}
      ${info.uptime ? `<span>${t('läuft seit')}: <b>${typeof info.uptime === 'number' ? fmtUptime(info.uptime) : h(info.uptime)}</b></span>` : ''}${info.cpu != null ? `<span>CPU: <b>${h(info.cpu)} %</b></span>` : ''}
      ${r.clients != null ? `<span>${t('Clients')}: <b>${r.online} ${t('online')} / ${r.clients}</b>${r.wifi?.length ? ` (${t('{n} per WLAN', { n: r.wlan })})` : ''}</span>` : ''}</div>
    ${r.wifi?.length ? `<div class="kv">${r.wifi.map(x => `<span><span class="dot ${x.enabled ? 'on' : 'off'}"></span> WLAN <b>${h(x.ssid || x.iface)}</b> ${x.band ? `<small class="muted">${h(x.band)}</small>` : ''}</span>`).join('')}</div>` : ''}
    ${w.rx_bps != null ? `<div class="wan-now"><span>↓ <b class="mono">${fmtBps(w.rx_bps)}</b></span><span>↑ <b class="mono">${fmtBps(w.tx_bps)}</b></span><small class="muted">WAN (${h(w.iface)})</small></div>` : ''}
    ${r.gateways?.length ? `<div class="kv">${r.gateways.map(g => `<span><span class="dot ${g.ok ? 'on' : 'off'}"></span> Gateway <b>${h(g.name)}</b>
      <small class="muted">${g.delay != null ? `${g.delay.toFixed(1)} ms` : ''}${g.loss ? ` · ${g.loss} % ${t('Verlust')}` : ''}${g.ok ? '' : ` · ${h(g.status)}`}</small></span>`).join('')}</div>` : ''}
    ${i.driver === 'edgeos' ? `${(r.ports || []).length ? `<div class="kv">${r.ports.map(p => `<span><b class="mono">${h(p.iface)}</b>${p.name && p.name !== p.iface ? ` ${h(p.name)}` : ''}${p.address ? ` <span class="mono small muted">${h(p.address)}</span>` : ''}${p.disabled ? ` <small class="muted">(${t('aus')})</small>` : ''}</span>`).join('')}</div>` : ''}
      ${r.firmware?.latest ? `<p class="small">${t('Firmware')}: <span class="mono">${h(r.firmware.installed || '')}</span> ${fwBadge(r.firmware)}</p>` : ''}`
      : snmpCard({ ...i, result: { ...r, info: {} } })}`;
}

function ctrlCard(i) {
  const r = i.result || {}, s = i.summary || {}, w = r.wan || {};
  const label = { router: t('Gateway'), switch: t('Switch'), ap: t('Access Point') };
  return `<div class="kv">${r.info?.sites?.length ? `<span>${t('Sites')}: <b>${h(r.info.sites.join(', '))}</b></span>` : ''}
      ${r.clients != null ? `<span>${t('Clients')}: <b>${r.clients}</b> (${t('{n} per WLAN', { n: r.wlan })})</span>` : ''}</div>
    ${r.devices?.length ? `<div class="kv">${r.devices.map(d => `<span><span class="dot ${d.online ? 'on' : 'off'}"></span> <b>${h(d.name)}</b> <span class="mono small">${h(d.ip)}</span>
      <small class="muted">${h(label[d.type] || d.model)}${d.clients ? ' · ' + t('{n} Clients', { n: d.clients }) : ''}</small></span>`).join('')}</div>` : ''}
    ${w.rx_bps != null ? `<div class="wan-now"><span>↓ <b class="mono">${fmtBps(w.rx_bps)}</b></span><span>↑ <b class="mono">${fmtBps(w.tx_bps)}</b></span><small class="muted">${t('WAN aktuell')}</small></div>
      <div class="row between" style="margin-top:8px"><b class="small">${t('WAN-Traffic')}</b>${rangeButtons(tabIntegrations.since || 7200)}</div><div class="chartbox"></div>` : ''}
    ${s.links != null ? `<p class="muted small">${t('Letzte Abfrage: {n} neu im Posteingang, {l} Verbindungen gesetzt.', { n: s.new, l: s.links })}</p>` : ''}`;
}

function pveCard(i) {
  const r = i.result || {}, s = i.summary || {};
  const prod = { esxi: r.info?.product === 'vCenter' ? 'vCenter' : 'ESXi', xcpng: r.info?.product || 'XCP-ng' }[i.driver] || 'Proxmox VE';
  return `<div class="kv">${r.info?.version ? `<span>${h(prod)}: <b>${h(r.info.version)}</b></span>` : ''}
      ${r.guests != null ? `<span>${t(i.driver === 'proxmox' ? 'VMs und Container' : 'VMs')}: <b>${r.running} ${t('laufen')} / ${r.guests}</b></span>` : ''}
      ${(r.nodes || []).map(n => `<span><span class="dot ${n.online ? 'on' : 'off'}"></span> <b>${h(n.name)}</b> <span class="mono small">${h(n.ip)}</span></span>`).join('')}</div>
    ${s.links != null ? `<p class="muted small">${t('Letzte Abfrage: {n} neu im Posteingang, {l} Verbindungen gesetzt.', { n: s.new, l: s.links })}</p>` : ''}`;
}

/* ntopng-Warnungen: Stufen und bekannte Arten auf Deutsch (der Originalname steht klein daneben) */
const NTOP_SEV = { 2: ['Info', ''], 3: ['Hinweis', ''], 4: ['Warnung', 'warn'], 5: ['Fehler', 'risk'], 6: ['Kritisch', 'risk'], 7: ['Alarm', 'risk'], 8: ['Notfall', 'risk'] };
const NTOP_DE = {
  'Susp. DNS Traffic': 'Auffälliger DNS-Verkehr', 'Blacklisted Flow': 'Verbindung zu einer gesperrten Adresse', 'Blacklisted Country': 'Verbindung in ein gesperrtes Land',
  'TLS Certificate Expired': 'TLS-Zertifikat abgelaufen', 'TLS Self-signed Certificate': 'Selbst signiertes TLS-Zertifikat', 'TLS Certificate Mismatch': 'TLS-Zertifikat passt nicht zum Namen',
  'Clear-Text Credentials': 'Zugangsdaten im Klartext', 'Remote to Local Insecure Proto': 'Unsicheres Protokoll von außen ins Heimnetz',
  'Known Proto on Non Std Port': 'Bekanntes Protokoll auf unüblichem Port', 'Unexpected DNS Server': 'Unerwarteter DNS-Server', 'Unexpected NTP Server': 'Unerwarteter Zeitserver (NTP)',
  'Unexpected DHCP Server': 'Unerwarteter DHCP-Server', 'Unexpected SMTP Server': 'Unerwarteter Mailserver', 'Binary Application Transfer': 'Übertragung eines Programms',
  'Possible Exploit': 'Möglicher Angriff (Exploit)', 'Malicious JA3 Fingerprint': 'Bekannt bösartiger TLS-Fingerabdruck', 'Scan Detected': 'Port-Scan erkannt',
  'TCP Connection Issues': 'Probleme mit TCP-Verbindungen', 'Obsolete TLS Version': 'Veraltete TLS-Version', 'Weak TLS Cipher': 'Schwache TLS-Verschlüsselung',
  'TLS Susp. Extension': 'Auffällige TLS-Erweiterung', 'Low Goodput Ratio': 'Wenig Nutzdaten (viel Overhead)', 'Susp. Entropy': 'Auffällige Datenmuster',
  'TLS (probably) Not Carrying HTTPS': 'TLS ohne HTTPS (anderer Dienst)', 'Minor Issues': 'Kleinere Auffälligkeiten', 'HTTP/TLS/QUIC Numeric Hostname/SNI': 'Verbindung per IP-Adresse statt Name',
  'Domain Generation Algorithm (DGA) Domain': 'Zufällig erzeugter Domainname (Hinweis auf Schadsoftware)', 'Suspicious Entropy': 'Auffällige Datenmuster', 'Unidirectional Traffic': 'Verkehr nur in eine Richtung', 'Periodic Flow': 'Regelmäßig wiederkehrende Verbindung',
};
const ntopName = n => (LANG === 'de' && NTOP_DE[n]) ? `${h(NTOP_DE[n])} <small class="muted">${h(n)}</small>` : h(n || '?');
const ntopSev = v => { const s = NTOP_SEV[v] || [String(v), '']; return `<span class="badge ${s[1]}">${h(t(s[0]))}</span>`; };

// Profilnummer aus der Adresse – nur als Zahl verwenden (nie den Text aus der Adresszeile in HTML übernehmen)
const ntopPid = () => { const n = parseInt((location.hash.match(/^#\/p\/(\d+)/) || [])[1], 10); return Number.isFinite(n) ? n : ''; };

function ntopCard(i) {
  const r = i.result || {}, inf = r.info || {}, hs = r.hosts || [], s = i.summary || {}, rates = r.rates || {};
  const al = r.alerts || [], ai = r.alert_info || {}, fc = r.iface || null, apps = r.apps || [];
  const sevs = Object.entries(al.reduce((m, a) => (m[a.sev] = (m[a.sev] || 0) + 1, m), {})).sort((a, b) => b[0] - a[0]);
  const ep = (ip, name, dev, cc) => `${dev ? `<b>${h(dev)}</b> ` : name ? `${h(name)} ` : ''}<span class="mono muted small">${h(ip || '')}</span>${cc ? ` ${wmFlag(cc)}` : ''}`;
  return `<div class="kv"><span>${t('Schnittstellen')}: <b>${h((inf.interfaces || []).join(', ') || '–')}</b></span>
      <span>${t('aktive Hosts')}: <b>${inf.hosts ?? 0}</b> (${inf.local ?? 0} ${t('lokal')})</span>${s.matched != null ? `<span>${t('zugeordnet')}: <b>${s.matched}</b></span>` : ''}
      ${inf.alerts ? `<span class="warnc">${t('Alarme')}: <b>${inf.alerts}</b></span>` : ''}
      ${ai.ts ? `<span>${t('Warnungen (24 h)')}: <b>${al.length}</b> ${sevs.map(([v, n]) => `${ntopSev(+v)} ${n}`).join(' ')}</span>` : ''}
      ${fc ? `<span>${t('Flows mit Warnung / Fehler')}: <b>${fc.alerted_warning} / ${fc.alerted_error}</b> ${t('von')} ${fc.flows}</span>` : ''}
      ${fc && (fc.anomalies_local || fc.anomalies_remote) ? `<span>${t('Auffällige Hosts')}: <b>${fc.anomalies_local}</b> ${t('lokal')} · <b>${fc.anomalies_remote}</b> ${t('extern')}</span>` : ''}</div>
    ${ai.error ? `<p class="warnc small">${t('Warnungen nicht lesbar')}: ${h(tm(ai.error))}</p>` : ''}
    ${al.length ? `<details><summary class="small">${t('Warnungen der letzten 24 Stunden')} · ${al.length} <a href="#/p/${ntopPid()}/sicherheit" class="small">${t('nach Art zusammengefasst unter Sicherheit')}</a></summary>
      <div class="table-wrap"><table class="compact"><thead><tr><th>${t('Zeit')}</th><th>${t('Stufe')}</th><th>${t('Art')}</th><th>${t('Von')}</th><th>${t('Nach')}</th><th>${t('Anwendung / Info')}</th></tr></thead><tbody>
      ${[...al].sort((x, y) => (y.sev >= 4) - (x.sev >= 4) || y.ts - x.ts).slice(0, 15).map(a => `<tr><td class="mono small">${h(fmtDate(new Date(a.ts * 1000).toISOString()))}</td><td>${ntopSev(a.sev)}${a.family === 'live' ? ` <span class="badge" title="${h(t('Verbindungen, die gerade laufen'))}">${t('aktiv')}</span>` : ''}</td><td>${ntopName(a.name)}${a.descr ? `<div class="muted small">${h(a.descr)}</div>` : ''}</td>
        <td>${ep(a.cli, a.cli_name, '', a.cli_cc)}</td><td>${ep(a.srv, a.srv_name, '', a.srv_cc)}</td><td class="small">${h(a.app || '')}${a.info ? `<div class="muted mono small ellip" title="${h(a.info)}">${h(a.info)}</div>` : ''}</td></tr>`).join('')}
      </tbody></table></div></details>` : ''}
    ${apps.length ? `<details><summary class="small">${t('Anwendungen mit der größten Datenmenge (seit Start von ntopng)')}</summary><div class="ntop-apps">
      ${apps.map(x => `<div><span>${h(x.name)}</span><i style="width:${Math.max(2, 100 * x.bytes / apps[0].bytes).toFixed(1)}%"></i><b class="mono small">${fmtBytes(x.bytes)}</b></div>`).join('')}</div></details>` : ''}
    ${hs.length ? `<details><summary class="small">${t('Top-Talker (Datenmenge seit Start von ntopng)')}</summary><div class="table-wrap"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>↓</th><th>↑</th><th>${t('jetzt')}</th><th>Flows</th><th>${t('Alarme')}</th></tr></thead><tbody>
      ${hs.slice(0, 15).map(x => { const rt = rates[(x.mac || '').toUpperCase()]; return `<tr><td>${h(x.device || x.name || x.ip)} <span class="mono muted small">${h(x.ip)}</span></td>
        <td class="mono small">${fmtBytes(x.rcvd)}</td><td class="mono small">${fmtBytes(x.sent)}</td><td class="mono small">${rt ? '↓' + fmtBps(rt[0]) + ' ↑' + fmtBps(rt[1]) : '–'}</td>
        <td class="mono small">${x.flows || 0}</td><td class="mono small ${x.alerts ? 'warnc' : ''}">${x.alerts || 0}</td></tr>`; }).join('')}</tbody></table></div></details>` : ''}`;
}

// Zugang ins Heimnetz: Subnetz-Router und Exit-Nodes, dazu angebotene, aber noch nicht freigegebene Routen
function vpnRoutes(ns) {
  const sr = ns.filter(x => (x.routes || []).length || (x.routes_pending || []).length || x.exit_node || x.exit_pending);
  if (!sr.length) return ns.length ? `<p class="muted small">${t('Kein Subnetz-Router: Über das VPN sind nur die Teilnehmer selbst erreichbar, nicht die übrigen Geräte im Heimnetz.')}</p>` : '';
  return `<div class="kv" style="flex-direction:column;align-items:flex-start;gap:4px">${sr.map(x => `<span class="small"><span class="dot ${x.online ? 'on' : x.online === false ? 'off' : ''}"></span>
      <b>${h(x.hostname || x.name)}</b>${(x.routes || []).length ? ` ${t('Subnetz-Router für')} <b class="mono">${h(x.routes.join(', '))}</b>` : ''}${x.exit_node ? ` · ${t('Exit-Node')}` : ''}
      ${(x.routes_pending || []).length || x.exit_pending ? ` <span class="warnc">${t('wartet auf Freigabe in der Admin-Konsole')}: ${h([...(x.routes_pending || []), ...(x.exit_pending ? [t('Exit-Node')] : [])].join(', '))}</span>` : ''}
      ${x.online === false ? ` <span class="errtxt">${t('offline – Zugang ins Netz unterbrochen')}</span>` : ''}</span>`).join('')}</div>`;
}

/* Gerätedialog: VPN-Weg und Diagramme (Laufzeit durch den Tunnel, Datenmenge) */
function vpnHealth(v, did, ctx) {
  const path = v.online === false ? `<span class="errtxt">${t('offline')}</span>` : v.direct === true ? `<span class="okc">${t('direkt')}</span>${v.endpoint ? ` <span class="mono small muted">${h(v.endpoint)}</span>` : ''}`
    : v.direct === false ? `<span class="warnc">${t('über Relay')}${v.relay ? ' ' + h(v.relay) : ''}</span>` : `<span class="muted">${t('unbekannt')}</span>`;
  const pin = (title, keys, names, unit) => ctx.canEdit ? pinBtn({ title, keys, names, unit, style: 'line' }) : '';
  return `<h4 style="margin-top:12px">${t('VPN-Verbindung')}${v.site ? ` <span class="badge">${t('Standort')} ${h(v.site)}</span>` : ''}</h4>
    <p class="small">${t('Weg')}: ${path}${v.rx_bps != null ? ` · ${t('gerade')} <b class="mono">↓ ${fmtBpsShort(v.rx_bps)}bit/s · ↑ ${fmtBpsShort(v.tx_bps)}bit/s</b>` : ''}</p>
    ${v.rtt ? `<div class="row between"><b class="small">${t('Laufzeit durch den Tunnel')}</b>${pin(`${v.site || 'VPN'} · ${t('Laufzeit')}`, [`d${did}:vpn_rtt`], ['Laufzeit durch den Tunnel'], 'ms')}</div><div class="chartbox" data-vpnrtt></div>` : ''}
    ${v.traffic ? `<div class="row between"><b class="small">${t('Datenmenge durch den Tunnel')}</b>${pin(`${v.site || 'VPN'} · ${t('Datenmenge')}`, [`d${did}:vpn_rx`, `d${did}:vpn_tx`], ['empfangen', 'gesendet'], 'bps')}</div><div class="chartbox" data-vpntr></div>` : ''}`;
}

/* VPN-Karte: überwachte Standorte mit Zustand, Laufzeit und Datenmenge */
function vpnSites(i) {
  const sites = (i.result?.info || {}).sites || [];
  if (!sites.length) return (i.result?.nodes || []).some(n => (n.routes || []).length) ? `<p class="muted small">${t('Tipp: Unter „Bearbeiten → Standort-Verbindungen überwachen“ z. B. den Subnetz-Router im Ferienhaus eintragen – dann meldet díktyo Abbrüche und lange Relay-Phasen und misst die Laufzeit.')}</p>` : '';
  const st = { direct: ['okc', 'direkt'], online: ['okc', 'verbunden'], relay: ['warnc', 'über Relay'], offline: ['errtxt', 'getrennt'], unknown: ['muted', 'unbekannt'] };
  return `<div class="table-wrap"><table class="compact"><thead><tr><th>${t('Standort')}</th><th>${t('Verbindung')}</th><th>${t('Laufzeit')}</th><th>${t('Datenmenge')} <span class="muted">(bit/s)</span></th></tr></thead><tbody>
    ${sites.map(x => `<tr><td><span class="dot ${x.status === 'offline' ? 'off' : x.status === 'unknown' ? '' : 'on'}"></span> ${x.device_id ? `<a href="#" data-dev="${x.device_id}">${h(x.label)}</a>` : h(x.label)}${x.found ? '' : ` <span class="errtxt small">${t('nicht im VPN gefunden')}</span>`}</td>
      <td class="small"><span class="${(st[x.status] || st.unknown)[0]}">${t((st[x.status] || st.unknown)[1])}${x.status === 'relay' && x.relay ? ' ' + h(x.relay) : ''}</span>${x.since ? ` <span class="muted">· ${t('seit {d}', { d: fmtDur(Math.max(1, Math.round(Date.now() / 1000 - x.since))) })}</span>` : ''}</td>
      <td class="mono small">${x.rtt != null ? fmtMs(x.rtt) : x.pinged ? `<span class="errtxt">${t('keine Antwort')}</span>` : '–'}${x.loss ? ` <span class="warnc">${x.loss} %</span>` : ''}</td>
      <td class="mono small">${x.rx_bps != null ? `↓ ${fmtBpsShort(x.rx_bps)} · ↑ ${fmtBpsShort(x.tx_bps)}` : '–'}</td></tr>`).join('')}</tbody></table></div>`;
}

function vpnCard(i) {
  const r = i.result || {}, inf = r.info || {}, ns = r.nodes || [], s = i.summary || {};
  const name = { tailscale: 'Tailscale', tailscale_ssh: 'Tailscale', headscale: 'Headscale', zerotier: 'ZeroTier' }[inf.kind] || 'VPN';
  const now = Date.now() / 1000;
  const exp = x => x.key_expiry ? Math.floor((x.key_expiry - now) / 86400) : null;
  const path = x => x.direct === true ? `<span class="okc">${t('direkt')}</span>` : x.direct === false ? `<span class="warnc">${t('über Relay')}${x.relay ? ' ' + h(x.relay) : ''}</span>` : '';
  return `<div class="kv"><span>${h(name)}${inf.network && inf.network !== '-' ? ` <b class="mono">${h(inf.network)}</b>` : ''}</span>
      <span>${t('Teilnehmer')}: <b>${inf.members ?? ns.length}</b> (${inf.online ?? 0} ${t('online')})</span>
      ${inf.direct || inf.relayed ? `<span>${t('direkt')}: <b>${inf.direct}</b> · ${t('über Relay')}: <b>${inf.relayed}</b></span>` : ''}
      ${inf.rx_bps != null ? `<span>${t('Datenmenge')}: <b class="mono">↓ ${fmtBpsShort(inf.rx_bps)}bit/s · ↑ ${fmtBpsShort(inf.tx_bps)}bit/s</b></span>` : ''}
      ${s.matched ? `<span class="muted">${t('{n} bekannten Geräten zugeordnet', { n: s.matched })}</span>` : ''}</div>
    ${vpnSites(i)}
    ${vpnRoutes(ns)}
    ${ns.length ? `<details><summary class="small">${t('Teilnehmer anzeigen')} (${ns.length})</summary><div class="table-wrap"><table class="compact"><thead><tr><th>${t('Name')}</th><th>${t('VPN-Adresse')}</th><th>${t('System')}</th><th>${t('Verbindung')}</th><th>${t('Schlüssel')}</th></tr></thead><tbody>
      ${ns.slice().sort((a, b) => (b.online === true) - (a.online === true) || a.name.localeCompare(b.name)).map(x => `<tr><td><span class="dot ${x.online ? 'on' : x.online === false ? 'off' : ''}"></span> ${h(x.hostname || x.name)}${x.update ? ` <span class="badge">${t('Update')}</span>` : ''}</td>
        <td class="mono small">${h((x.ips || []).filter(a => !a.includes(':'))[0] || (x.ips || [])[0] || '')}</td><td class="small">${h([x.os, x.version].filter(Boolean).join(' '))}</td>
        <td class="small">${path(x)}</td><td class="small">${exp(x) == null ? '' : exp(x) < 0 ? `<span class="errtxt">${t('abgelaufen')}</span>` : `<span class="${exp(x) <= 14 ? 'warnc' : 'muted'}">${t('noch {n} Tage', { n: exp(x) })}</span>`}</td></tr>`).join('')}
      </tbody></table></div></details>` : ''}`;
}

function matterCard(i, ns) {
  const inf = (i.result || {}).info || {}, s = i.summary || {};
  const th = ns.filter(n => n.role !== 'ip' && n.role !== 'bridged'), off = ns.filter(n => n.online === false);
  const role = { leader: t('Leader'), router: t('Router'), reed: t('Router-fähig'), end: t('Endgerät'), sleepy: t('Endgerät (schlafend)') };
  const sig = th.filter(n => n.rssi != null).sort((a, b) => a.rssi - b.rssi);
  return `<div class="kv"><span>Matter-Server <b>${h(inf.version || '')}</b></span>
      ${inf.thread ? `<span>Thread${inf.network ? ` „${h(inf.network)}“` : ''}${inf.channel ? `, ${t('Kanal')} ${h(inf.channel)}` : ''}: <b>${inf.thread}</b> (${th.filter(n => n.role === 'router').length} ${t('Router')})</span>` : ''}
      ${inf.ip ? `<span>${t('Matter über WLAN/LAN')}: <b>${inf.ip}</b></span>` : ''}
      ${inf.bridged ? `<span>${t('Hinter Bridges')}: <b>${inf.bridged}</b></span>` : ''}
      ${off.length ? `<span class="warnc">${t('{n} nicht erreichbar', { n: off.length })}</span>` : ''}</div>
    ${sig.length ? `<details><summary class="small">${t('Thread-Signal (schwächstes zuerst)')}</summary><div class="table-wrap"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>${t('Rolle')}</th><th>${t('Signal')}</th><th></th></tr></thead><tbody>
      ${sig.slice(0, 40).map(n => `<tr><td>${h(n.name)}</td><td class="small">${role[n.thread_role] || ''}</td>
        <td class="mono small ${n.rssi < -80 ? 'errtxt' : n.rssi < -70 ? 'warnc' : ''}">${n.rssi} dBm</td><td class="small">${n.online === false ? `<span class="errtxt">${t('offline')}</span>` : ''}</td></tr>`).join('')}</tbody></table></div>
      <p class="muted small">${t('Signal zum Elternknoten: über −70 dBm gut, unter −80 dBm schwach. Hilft oft: ein Thread-Router (Steckdose, Lampe mit Dauerstrom) in der Nähe.')}</p></details>` : ''}
    ${s.new ? `<p class="small muted">${t('{n} neue Funkgeräte beim letzten Abruf', { n: s.new })}</p>` : ''}`;
}
function radioCard(i) {
  const r = i.result || {}, inf = r.info || {}, ns = (r.nodes || []).filter(n => n.role !== 'coordinator'), s = i.summary || {};
  const role = { router: t('Router'), end: t('Endgerät') };
  const weak = ns.filter(n => n.lqi != null).sort((a, b) => a.lqi - b.lqi);
  const off = ns.filter(n => n.online === false);
  if (inf.kind === 'matter') return matterCard(i, ns);
  return `<div class="kv"><span>${inf.kind === 'zwavejs' ? 'Z-Wave JS UI' : 'Zigbee2MQTT'} <b>${h(inf.version || '')}</b></span>${inf.coordinator ? `<span>${t('Koordinator')}: <b>${h(inf.coordinator)}</b></span>` : ''}
      <span>${t('Geräte')}: <b>${ns.length}</b> (${ns.filter(n => n.role === 'router').length} ${t('Router')})</span>
      ${off.length ? `<span class="warnc">${t('{n} nicht erreichbar', { n: off.length })}</span>` : ''}
      <span class="muted small">${inf.mapped ? t('mit Netzkarte') : t('ohne Netzkarte (alle am Koordinator)')}</span></div>
    ${weak.length ? `<details><summary class="small">${t('Verbindungsqualität (schwächste zuerst)')}</summary><div class="table-wrap"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>${t('Rolle')}</th><th>LQI</th><th></th></tr></thead><tbody>
      ${weak.slice(0, 40).map(n => `<tr><td>${h(n.name)}</td><td class="small">${role[n.role] || ''}${n.power && /batt/i.test(n.power) ? ' · 🔋' : ''}</td>
        <td class="mono small ${n.lqi < 50 ? 'errtxt' : n.lqi < 100 ? 'warnc' : ''}">${n.lqi}</td><td class="small">${n.online === false ? `<span class="errtxt">${t('offline')}</span>` : ''}</td></tr>`).join('')}</tbody></table></div>
      <p class="muted small">${t('LQI 0–255: unter 50 schwach, unter 100 mäßig. Hilft oft: ein Router (Steckdose, Lampe mit Dauerstrom) in der Nähe.')}</p></details>` : ''}
    ${s.new ? `<p class="small muted">${t('{n} neue Funkgeräte beim letzten Abruf', { n: s.new })}</p>` : ''}`;
}

/* Laufende Abfrage, Dauer der letzten, Hänger (Integrationen laufen parallel im Hintergrunddienst) */
function pollState(i) {
  const secs = v => v < 60 ? `${v} s` : `${Math.floor(v / 60)} min ${v % 60} s`;
  if (i.hung) return ` · <span class="errtxt">${t('Abfrage hängt seit {d}', { d: secs(i.polling || 0) })}</span>`;
  if (i.polling != null && i.polling >= 3) return ` · <span class="${i.polling > i.hang_limit / 2 ? 'warnc' : 'okc'}">${t('fragt gerade ab (seit {d})', { d: secs(i.polling) })}</span>`;
  if (i.poll_ms != null) return ` · <span class="${i.poll_ms > 30000 ? 'warnc' : ''}" title="${t('Dauer der letzten Abfrage')}">${t('dauerte {d}', { d: i.poll_ms < 1000 ? i.poll_ms + ' ms' : (i.poll_ms / 1000).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: 1 }) + ' s' })}</span>`;
  return '';
}

function nasCard(i) {
  const r = i.result || {}, inf = r.info || {}, vols = r.volumes || [], disks = r.disks || [], svc = r.services || [], pr = r.problems || [];
  const name = { synology: 'Synology', qnap: 'QNAP', truenas: 'TrueNAS', unraid: 'Unraid' }[inf.kind] || 'NAS';
  const pct = v => v.total ? Math.round(v.used / v.total * 100) : null;
  return `<div class="kv"><span>${h(name)} <b>${h(inf.version || '')}</b>${inf.api ? ` <small class="muted">${inf.api === 'jsonrpc' ? 'JSON-RPC' : 'REST'}</small>` : ''}</span>${inf.model ? `<span>${t('Modell')}: <b>${h(inf.model)}</b></span>` : ''}
      ${inf.uptime ? `<span>${t('läuft seit')}: <b>${fmtUptime(inf.uptime)}</b></span>` : ''}${inf.cpu != null ? `<span>CPU: <b>${Math.round(inf.cpu)} %</b></span>` : ''}
      ${inf.mem != null ? `<span>RAM: <b>${Math.round(inf.mem)} %</b></span>` : ''}${inf.temp != null ? `<span>${t('Temperatur')}: <b>${Math.round(inf.temp)} °C</b></span>` : ''}</div>
    ${pr.length ? `<ul class="small" style="margin:6px 0">${pr.map(x => `<li class="${x.level === 'warning' ? 'warnc' : 'errtxt'}">${h(ts(x.text))}</li>`).join('')}</ul>` : `<p class="okc small" style="margin:6px 0">${t('Keine Probleme gemeldet.')}</p>`}
    ${vols.map(v => `<div class="small" style="margin:4px 0"><span class="dot ${v.healthy ? 'on' : 'off'}"></span> <b>${h(v.name)}</b> <span class="muted">${h(v.status || '')}</span>
      ${pct(v) != null ? `<div class="meter" style="margin-top:2px"><i style="width:${pct(v)}%"></i></div><span class="muted">${fmtBytes(v.used)} / ${fmtBytes(v.total)} (${pct(v)} %)</span>` : ''}</div>`).join('')}
    ${disks.length ? `<details><summary class="small">${t('Laufwerke')} (${disks.length})</summary><div class="table-wrap"><table class="compact"><thead><tr><th>${t('Name')}</th><th>${t('Modell')}</th><th>${t('Größe')}</th><th>°C</th><th>${t('Zustand')}</th></tr></thead><tbody>
      ${disks.map(d => `<tr><td class="mono small">${h(d.name)}</td><td class="small">${h(d.model || '')}</td><td class="mono small">${d.size ? fmtBytes(d.size) : '–'}</td>
        <td class="mono small ${d.temp >= 55 ? 'warnc' : ''}">${d.temp != null ? Math.round(d.temp) : '–'}</td><td class="small ${d.healthy ? '' : 'errtxt'}">${h(d.status || (d.healthy ? t('in Ordnung') : ''))}</td></tr>`).join('')}</tbody></table></div></details>` : ''}
    ${svc.length ? `<details><summary class="small">${t('Dienste und Container')} (${svc.filter(x => x.running).length}/${svc.length})</summary><div class="kv">${svc.slice(0, 60).map(x => `<span><span class="dot ${x.running ? 'on' : 'off'}"></span> ${h(x.name)}</span>`).join('')}</div></details>` : ''}`;
}

function leaseCard(i) {
  const r = i.result || {}, inf = r.info || {}, s = i.summary || {}, ls = r.leases || [];
  const fmtName = { dnsmasq: 'dnsmasq', isc: 'ISC dhcpd', kea: 'Kea (CSV)', 'kea-api': 'Kea API' };
  return `<div class="kv">${inf.format ? `<span>${t('Format')}: <b>${h(fmtName[inf.format] || inf.format)}</b></span>` : ''}${inf.path ? `<span class="mono small">${h(inf.path)}</span>` : ''}
      <span>${t('Leases')}: <b>${inf.leases ?? ls.length}</b></span>${inf.named != null ? `<span>${t('mit Namen')}: <b>${inf.named}</b></span>` : ''}
      ${s.new ? `<span>${t('neu im Posteingang')}: <b>${s.new}</b></span>` : ''}</div>
    ${ls.length ? `<details><summary class="small">${t('Leases anzeigen')} (${ls.length})</summary><div class="table-wrap"><table class="compact"><thead><tr><th>${t('IP')}</th><th>${t('MAC')}</th><th>${t('Hostname')}</th><th>${t('läuft ab')}</th></tr></thead><tbody>
      ${ls.slice().sort((a, b) => ipNum(a.ip) - ipNum(b.ip)).map(x => `<tr><td class="mono small">${h(x.ip)}</td><td class="mono small">${h(x.mac)}</td><td class="small">${h(x.hostname || '')}</td>
        <td class="mono small">${x.expires ? h(fmtDate(new Date(x.expires * 1000).toISOString())) : t('unbegrenzt')}</td></tr>`).join('')}</tbody></table></div></details>` : ''}`;
}

function haCard(i) {
  const s = i.summary || {}, r = i.result || {};
  return `<div class="kv">${r.info?.devices != null ? `<span>${t('HA-Geräte mit MAC')}: <b>${r.info.devices}</b></span>` : ''}
      ${s.matched != null ? `<span>${t('zugeordnet')}: <b>${s.matched}</b></span><span>${t('Namen übernommen')}: <b>${s.renamed}</b></span><span>${t('Standorte gesetzt')}: <b>${s.located}</b></span>` : ''}
      ${s.messages != null ? `<span>MQTT: <b>${t('{n} Geräte gemeldet', { n: s.published })}, ${t('{n} Ereignisse', { n: s.events })}</b></span>` : ''}</div>`;
}

// Voreinstellungen des SNMP-Treibers: Cisco bzw. generischer (namenloser) managed Switch – derselbe Treiber, anderes Profil und eigene Anleitung
const SNMP_VARIANTS = { cisco: 'Cisco Switch (SNMP)', generic: 'Generischer Switch (SNMP)' };
function snmpVariant(d, v) {
  return { ...d, name: SNMP_VARIANTS[v], variant: v, fields: d.fields.map(f => f.key === 'profile' ? { ...f, default: v } : f) };
}

async function integrationDialog(ctx, i, drv) {
  const P = `/api/profiles/${ctx.pid}`;
  const { devices } = await api('GET', `${P}/devices`);
  i = i || { driver: drv.key, interval_s: drv.interval, enabled: true, port: drv.fields.find(f => f.key === 'port')?.default };
  const val = f => f.secret ? (i.secrets?.[f.key] || (i.id ? '' : f.default ?? '')) : (i[f.key] ?? i.options?.[f.key] ?? (i.id && f.type !== 'select' ? '' : f.default ?? ''));
  const show = f => f.show ? `data-show="${h(JSON.stringify(f.show))}"` : '';
  const steps = DRIVER_STEPS[drv.variant ? `snmp_${drv.variant}` : drv.key];
  const fields = drv.fields.map(f => `<div ${show(f)} ${f.wide ? 'style="grid-column:1/-1"' : ''}><label>${t(f.label)}</label>${f.type === 'select'
    ? `<select name="${f.key}">${f.options.map(([k, n]) => `<option value="${h(k)}" ${k === val(f) ? 'selected' : ''}>${h(t(n))}</option>`).join('')}</select>`
    : f.type === 'textarea' ? `<textarea name="${f.key}" rows="5" class="mono small" autocomplete="off" spellcheck="false" ${f.placeholder ? `placeholder="${h(t(f.placeholder))}"` : ''}>${h(val(f))}</textarea>`
    : f.type === 'sshpub' ? `<div class="sshpub" data-sshpub><p class="muted small">${t('wird erzeugt …')}</p></div>`
    : `<input name="${f.key}" type="${f.type === 'password' ? 'password' : f.type === 'number' ? 'number' : 'text'}" ${f.type === 'password' ? 'data-bwignore data-1p-ignore data-lpignore="true"' : ''} autocomplete="off" value="${h(val(f))}" ${f.placeholder ? `placeholder="${h(t(f.placeholder))}"` : ''} ${f.required ? 'required' : ''}>`}</div>`).join('');
  const res = await dialog(i.id ? i.name : t(drv.name), `
    ${steps ? `<ol class="steps">${steps.map(x => `<li>${t(x)}</li>`).join('')}</ol>` : ''}
    ${DRIVER_HELP[drv.key] ? `<p class="muted small" style="margin-top:0">${t(DRIVER_HELP[drv.key])}</p>` : ''}
    <div class="grid2"><div><label>${t('Name')}</label><input name="name" value="${h(i.name || t(drv.name))}"></div>${fields}
      <div><label>${t('Abfrage alle')}</label><select name="interval_s">${[30, 60, 300, 900].map(v => `<option value="${v}" ${v === i.interval_s ? 'selected' : ''}>${v < 60 ? v + ' s' : v / 60 + ' min'}</option>`).join('')}</select></div>
      <div><label>${t('Gerät in díktyo')}</label><select name="device_id"><option value="">${t('– automatisch zuordnen –')}</option>${devices.filter(d => d.status !== 'ignored').sort((a, b) => cmp(a.name, b.name)).map(d => `<option value="${d.id}" ${d.id === i.device_id ? 'selected' : ''}>${h(d.name)}</option>`).join('')}</select></div>
      <div><label>&nbsp;</label><label class="chk"><input type="checkbox" name="enabled" ${i.enabled ? 'checked' : ''}> ${t('aktiv')}</label></div></div>
    <div class="row" style="margin-top:12px"><button type="button" class="sm" data-test>${t('Verbindung testen')}</button>
      ${drv.diagnose ? `<button type="button" class="sm" data-diag title="${h(t('Prüft Schritt für Schritt, was das Gerät liefert'))}">${t('Diagnose')}</button>` : ''}<span class="small" id="testres"></span></div>
    <div id="diagres"></div>`, {
    wide: true,
    onOpen: f => {
      // sichtbar, wenn alle Bedingungen passen; eine Bedingung darf mehrere erlaubte Werte haben
      const vis = () => $$('[data-show]', f).forEach(el => {
        const ok = Object.entries(JSON.parse(el.dataset.show)).every(([k, v]) => { const sel = $(`[name=${k}]`, f); return !sel || [].concat(v).includes(sel.value); });
        el.style.display = ok ? '' : 'none';
      });
      $$('select', f).forEach(sel => sel.addEventListener('change', vis));
      vis();
      // Funknetze: Standard-Port passend zur Art (MQTT 1883, Matter-Server 5580), solange er nicht von Hand geändert wurde
      const kindSel = drv.key === 'radio' && $('[name=kind]', f), portIn = $('[name=port]', f);
      if (kindSel && portIn) kindSel.addEventListener('change', () => {
        if (['', '1883', '5580'].includes(portIn.value)) portIn.value = kindSel.value === 'matter' ? '5580' : '1883';
      });
      // díktyos öffentlicher SSH-Schlüssel zum Hochladen auf das Gerät
      const pubBox = $('[data-sshpub]', f);
      const loadPub = async () => {
        if (!pubBox || pubBox.dataset.done) return;
        pubBox.dataset.done = '1';
        try {
          const k = await api('GET', '/api/ssh-key');
          pubBox.innerHTML = `<textarea readonly rows="3" class="mono small" spellcheck="false">${h(k.public)}</textarea>
            <div class="row" style="margin-top:6px"><button type="button" class="sm" data-copy>${t('Kopieren')}</button>
              <a class="btn sm" download="diktyo.pub" href="data:text/plain;charset=utf-8,${encodeURIComponent(k.public + '\n')}">${t('Als Datei (diktyo.pub)')}</a></div>
            <p class="muted small">${t('Am Gerät als „authorized key“ hinterlegen (Zyxel: Maintenance → SSH Authorized Keys → Import, danach Save). Benutzer wie oben, meist admin. Der private Schlüssel bleibt verschlüsselt in díktyo.')}</p>`;
          $('[data-copy]', pubBox).onclick = () => { navigator.clipboard?.writeText(k.public).then(() => toast(t('kopiert')), () => { $('textarea', pubBox).select(); }); };
        } catch (e) { pubBox.innerHTML = `<p class="errtxt small">${h(e.message)}</p>`; delete pubBox.dataset.done; }
      };
      const authSel = $('[name=ssh_auth]', f);
      if (authSel) { authSel.addEventListener('change', () => authSel.value === 'key_diktyo' && loadPub()); if (authSel.value === 'key_diktyo') loadPub(); }
      // MQTT-Broker aus der HA-Adresse vorschlagen
      const hostIn = $('[name=host]', f), mq = $('[name=mqtt_host]', f);
      if (hostIn && mq) hostIn.addEventListener('change', () => {
        try { const u = new URL(hostIn.value.includes('://') ? hostIn.value : 'http://' + hostIn.value); if (!mq.value || mq.value === 'core-mosquitto') mq.value = u.hostname; } catch { }
      });
      $('[data-test]', f).onclick = async ev => {
        ev.target.disabled = true; $('#testres', f).textContent = t('prüfe …'); $('#testres', f).className = 'small muted';
        try {
          const r = await api('POST', `${P}/integrations/test`, { ...fd(f), driver: drv.key, id: i.id });
          const x = r.result;
          $('#testres', f).textContent = '✓ ' + (drv.key === 'fritzbox' ? `${x.model} · FRITZ!OS ${x.firmware} · ${t('{n} Geräte', { n: x.hosts })} · ${x.auth ? t('Anmeldung ok, Mesh-Topologie verfügbar') : t('ohne Anmeldung (Mesh-Topologie nicht verfügbar)')}`
            : drv.key === 'snmp' ? `${x.name} · ${x.descr}` : drv.key === 'devolo' ? `${x.name} · ${x.product} · ${t('{n} Adapter im Powerline-Netz', { n: x.adapters })}` : drv.key === 'nut' ? `${x.model} · ${t('{n} USV', { n: x.ups })} · ${t(x.status || '')}${x.charge != null ? ` · ${x.charge} %` : ''}`
      : drv.key === 'printer' ? `${x.model} · ${t('{n} Drucker', { n: x.printers })}${x.pages != null ? ` · ${t('{n} Seiten', { n: x.pages })}` : ''} · ${t('{n} Verbrauchsmaterialien', { n: x.supplies })}`
      : drv.key === 'onvif' ? `${x.model} · Firmware ${x.firmware} · ${t('{n} Kameras', { n: x.cameras })} · ${t('{n} Kanäle', { n: x.channels })}${x.errors ? ` · ${t('{n} ohne Antwort', { n: x.errors })}` : ''}`
      : drv.key === 'edgeos' ? `${x.model} · ${x.name} · ${t('{n} Ports', { n: x.ports })} · ${t('{n} Clients', { n: x.clients })}`
            : ['netgear', 'speedport', 'vodafone', 'tplink', 'srm'].includes(drv.key) ? `${x.model} · Firmware ${x.firmware} · ${t('{n} Clients', { n: x.clients })}${x.nodes ? ` · ${t(drv.key === 'tplink' ? '{n} Mesh-Knoten' : '{n} Satelliten', { n: x.nodes })}` : ''}`
            : drv.key === 'asuswrt' ? `${x.model} · Firmware ${x.firmware} · ${t('{n} Clients', { n: x.clients })} · ${t('{n} Mesh-Knoten', { n: x.nodes })}`
            : drv.key === 'proxmox' ? `Proxmox VE ${x.version} · ${t('{n} VMs und Container', { n: x.guests })}`
            : ['esxi', 'xcpng'].includes(drv.key) ? `${x.product} ${x.version} · ${t('{n} Hosts', { n: x.nodes })} · ${t('{n} VMs', { n: x.guests })}`
            : drv.key === 'openwrt' ? `${x.name || 'OpenWrt'} · ${h(x.model || '')} · OpenWrt ${h(x.version || '')} · ${t('{n} Ports', { n: x.ports })} · ${t('{n} Clients', { n: x.clients })}${x.wifi ? ' · ' + t('{n} WLAN', { n: x.wifi }) : ''}`
            : drv.key === 'pfsense' ? `${x.name} · pfSense ${x.version} · ${t('{n} Schnittstellen', { n: x.ports })} · ${t('{n} Clients', { n: x.clients })}`
            : drv.key === 'opnsense' ? `${x.name || 'OPNsense'} · OPNsense ${x.version} · ${t('{n} Schnittstellen', { n: x.ports })} · ${t('{n} Clients', { n: x.clients })}`
            : drv.key === 'dnsfilter' ? `${x.kind === 'adguard' ? 'AdGuard Home' : 'Pi-hole'} ${h(x.version || '')} · ${t('{q} Anfragen, {b} blockiert', { q: fmtInt(x.queries), b: fmtInt(x.blocked) })} · ${t('{n} Geräte, {m} mit Namen', { n: x.clients, m: x.names })}`
            : drv.key === 'shelly' ? t('{n} Geräte ({s} Shelly, {t} Tasmota) · zusammen {w}', { n: x.devices, s: x.shelly, t: x.tasmota, w: fmtW(x.power_w) })
            : drv.key === 'docker' ? `Docker ${x.version} · ${h(x.os)} · ${t('{n} von {m} Containern laufen', { n: x.running, m: x.containers })}`
            : drv.key === 'mikrotik' ? `${x.model} · RouterOS ${x.version} · ${t('{n} Ports', { n: x.ports })} · ${t('{n} Clients', { n: x.clients })}${x.wifi ? ' · ' + t('{n} WLAN', { n: x.wifi }) : ''}`
            : ['omada', 'unifi'].includes(drv.key) ? [x.version ? `UniFi Network ${x.version}` : '', `${t('Sites')}: ${x.sites}`, t('{n} Geräte', { n: x.devices }), t('{n} Clients', { n: x.clients })].filter(Boolean).join(' · ')
            : [x.devices != null ? t('{n} HA-Geräte mit MAC, {m} Bereiche', { n: x.devices, m: x.areas }) : '', x.mqtt ? t('MQTT-Anmeldung ok') : ''].filter(Boolean).join(' · '));
          $('#testres', f).className = 'small okc';
        } catch (e) { $('#testres', f).textContent = '✗ ' + e.message; $('#testres', f).className = 'small errtxt'; }
        ev.target.disabled = false;
      };
      const db = $('[data-diag]', f);
      if (db) db.onclick = async () => {
        db.disabled = true; const out = $('#diagres', f); out.innerHTML = `<p class="muted small">${t('Diagnose läuft (bis zu 15 s) …')}</p>`;
        try {
          const r = await api('POST', `${P}/integrations/diagnose`, { ...fd(f), driver: drv.key, id: i.id });
          out.innerHTML = `<ul class="diag">${r.steps.map(s => `<li class="${s.ok === true ? 'ok' : s.ok === false ? 'bad' : 'info'}"><b>${h(t(s.title))}</b><div class="small">${h(ts(s.detail))}</div></li>`).join('')}</ul>
            <p class="diag-sum"><b>${t('Ergebnis')}:</b> ${h(ts(r.summary))}</p>`;
        } catch (e) { out.innerHTML = `<p class="errtxt small">${h(e.message)}</p>`; }
        db.disabled = false;
      };
    },
    onOk: f => {
      const v = fd(f);
      const body = { ...v, driver: drv.key, enabled: !!v.enabled, interval_s: +v.interval_s, device_id: v.device_id ? +v.device_id : null };
      return i.id ? api('PUT', `${P}/integrations/${i.id}`, body) : api('POST', `${P}/integrations`, body);
    },
  });
  if (res) {
    toast(t('gespeichert'));
    try { await api('POST', `${P}/integrations/${res.id}/poll`); } catch { }
    ctx.reload();
  }
}

window.INV.integrationen = tabIntegrations;

/* ---------------------------------------------------------------- Dienst-Prüfungen (HTTP, HTTPS, TCP) */
const CK_IV = { 30: '30 s', 60: '1 min', 300: '5 min', 900: '15 min' };
function ckStatus(x) {
  if (!x.enabled) return `<span class="muted">${t('pausiert')}</span>`;
  if (x.status === 'up') return `<span class="okc">● ${t('in Ordnung')}</span>`;
  if (x.status === 'down') return `<span class="errtxt">● ${t('gestört')}</span>`;
  return x.last_error ? `<span class="warnc">● ${h(ts(x.last_error))}</span>` : `<span class="muted">${t('noch nicht geprüft')}</span>`;
}
function ckCert(x) {
  if (x.cert_days == null) return '';
  const cls = x.cert_days < 0 ? 'errtxt' : x.cert_days <= 14 ? 'warnc' : 'muted';
  return `<span class="${cls}" title="${h(x.cert_subject || '')} · ${h(fmtDate(x.cert_expires))}">🔒 ${x.cert_days < 0 ? t('abgelaufen') : t('{n} Tage', { n: x.cert_days })}</span>`;
}
function ckRow(x, canEdit, withDevice) {
  return `<tr data-ck="${x.id}">${withDevice ? `<td><a href="#" data-ckdev="${x.device_id}">${h(x.device)}</a></td>` : ''}
    <td><b>${h(x.label)}</b><div class="mono small muted">${h(x.target || t('keine Adresse'))}</div></td>
    <td class="small">${ckStatus(x)}${x.status === 'down' && x.last_error ? `<div class="small muted">${h(ts(x.last_error))}</div>` : ''}</td>
    <td class="mono small">${x.last_ms != null ? fmtMs(x.last_ms) : '–'}${x.last_code ? ` · ${x.last_code}` : ''}</td>
    <td class="mono small">${fmtPct(x.a24 != null ? { pct: x.a24 } : null)}</td><td class="small">${ckCert(x)}</td>
    <td class="act"><button type="button" class="sm" data-ckrun="${x.id}">${t('Prüfen')}</button>${canEdit ? `<button type="button" class="sm" data-ckedit="${x.id}">${t('Bearbeiten')}</button><button type="button" class="sm danger" data-ckdel="${x.id}">${t('Löschen')}</button>` : ''}</td></tr>`;
}
function ckForm(x, intervals) {
  x = x || {};
  const iv = intervals || [30, 60, 300, 900];
  return `<div class="grid3">
      <div><label>${t('Art')}</label><select name="kind">${[['https', 'HTTPS'], ['http', 'HTTP'], ['tcp', t('TCP-Port')]].map(([k, l]) => `<option value="${k}"${(x.kind || 'https') === k ? ' selected' : ''}>${l}</option>`).join('')}</select></div>
      <div><label>${t('Port')}</label><input name="port" type="number" min="1" max="65535" value="${h(x.port || '')}" placeholder="443"></div>
      <div><label>${t('Intervall')}</label><select name="interval_s">${iv.map(v => `<option value="${v}"${(x.interval_s || 60) === v ? ' selected' : ''}>${CK_IV[v] || v + ' s'}</option>`).join('')}</select></div>
      <div data-http><label>${t('Pfad')}</label><input name="path" value="${h(x.path || '/')}"></div>
      <div data-http><label>${t('Erwarteter Status')}</label><input name="expect" value="${h(x.expect || '')}" placeholder="200-399"></div>
      <div data-http><label>${t('Suchwort in der Antwort (optional)')}</label><input name="keyword" value="${h(x.keyword || '')}"></div>
      <div><label>${t('Name (optional)')}</label><input name="name" value="${h(x.name || '')}" placeholder="${t('z. B. Weboberfläche')}"></div>
      <div><label>${t('Hostname statt IP (optional)')}</label><input name="host" value="${h(x.host || '')}" placeholder="nas.example.org"></div>
      <div style="align-self:end"><label class="chk" data-https><input type="checkbox" name="verify_tls" ${x.verify_tls ? 'checked' : ''}> ${t('Zertifikat streng prüfen')}</label>
        ${x.id ? `<label class="chk"><input type="checkbox" name="enabled" ${x.enabled !== false ? 'checked' : ''}> ${t('aktiv')}</label>` : ''}</div></div>
    <p class="muted small">${t('Ohne Hostname prüft díktyo die aktuelle IP des Geräts. HTTPS: Ablaufdatum des Zertifikats wird immer gelesen; „streng prüfen“ verlangt zusätzlich eine gültige Zertifikatskette (bei selbst signierten Zertifikaten aus lassen).')}</p>`;
}
function ckBindForm(f) {
  const sync = () => {
    const k = $('[name=kind]', f).value;
    $$('[data-http]', f).forEach(e => e.hidden = k === 'tcp');
    $$('[data-https]', f).forEach(e => e.hidden = k !== 'https');
    const p = $('[name=port]', f);
    p.placeholder = k === 'http' ? '80' : k === 'https' ? '443' : '22';
  };
  $('[name=kind]', f).onchange = sync; sync();
}
function ckRead(f) {
  const g = n => $(`[name=${n}]`, f);
  return { kind: g('kind').value, port: +g('port').value || null, interval_s: +g('interval_s').value, path: g('path').value, expect: g('expect').value,
    keyword: g('keyword').value, name: g('name').value, host: g('host').value, verify_tls: g('verify_tls').checked,
    ...(g('enabled') ? { enabled: g('enabled').checked } : {}) };
}
async function ckEdit(ctx, x, did, intervals, done) {
  const v = await dialog(x ? t('Prüfung bearbeiten') : t('Prüfung anlegen'), `<div data-ckf>${ckForm(x, intervals)}</div>`,
    { ok: t('Speichern'), wide: true, onOpen: f => ckBindForm(f), onOk: f => ckRead(f) });
  if (!v) return done();
  try {
    const r = x ? await api('PUT', `/api/profiles/${ctx.pid}/checks/${x.id}`, v) : await api('POST', `/api/profiles/${ctx.pid}/devices/${did}/checks`, v);
    toast(r.status === 'up' ? t('Prüfung in Ordnung') : r.last_error ? t('Gespeichert – erste Prüfung: {e}', { e: ts(r.last_error) }) : t('gespeichert'), r.status !== 'up' && !!r.last_error);
    done();
  } catch (e) { toast(e.message, true); }
}
function ckBindRows(ctx, el, list, intervals, reload, back = reload) {
  $$('[data-ckrun]', el).forEach(b => b.onclick = async () => {
    b.disabled = true;
    try { const r = await api('POST', `/api/profiles/${ctx.pid}/checks/${b.dataset.ckrun}/run`); toast(r.status === 'up' ? t('Prüfung in Ordnung') : ts(r.last_error || t('gestört')), r.status !== 'up'); }
    catch (e) { toast(e.message, true); }
    reload();
  });
  $$('[data-ckedit]', el).forEach(b => b.onclick = () => { const x = list.find(y => y.id === +b.dataset.ckedit); ckEdit(ctx, x, x.device_id, intervals, back); });
  $$('[data-ckdel]', el).forEach(b => b.onclick = async () => {
    if (await confirmDlg(t('Prüfung löschen'), t('Diese Prüfung und ihren Verlauf löschen?'), t('Löschen'))) {
      try { await api('DELETE', `/api/profiles/${ctx.pid}/checks/${b.dataset.ckdel}`); } catch (e) { toast(e.message, true); }
    }
    back();
  });
  $$('[data-ckdev]', el).forEach(a => a.onclick = ev => { ev.preventDefault(); deviceDialog(ctx, +a.dataset.ckdev); });
}
// Gerätedialog
async function deviceChecks(ctx, did, el) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/devices/${did}/checks`); } catch { el.innerHTML = ''; return; }
  const reload = () => deviceChecks(ctx, did, el);
  const back = () => deviceDialog(ctx, did);  // Unterdialog hat den Gerätedialog ersetzt
  const sug = r.suggest.filter(s => !r.checks.some(x => x.kind === s.kind && x.port === s.port));
  el.innerHTML = `<h4>${t('Dienst-Prüfungen')}</h4>
    ${r.checks.length ? `<div class="table-wrap"><table class="compact"><thead><tr><th>${t('Prüfung')}</th><th>${t('Status')}</th><th>${t('Antwort')}</th><th>24 h</th><th>${t('Zertifikat')}</th><th></th></tr></thead>
      <tbody>${r.checks.map(x => ckRow(x, ctx.canEdit, false)).join('')}</tbody></table></div>`
      : `<p class="muted small">${t('Prüft regelmäßig, ob ein Dienst antwortet – Weboberfläche (HTTP/HTTPS mit Statuscode und Zertifikat) oder ein beliebiger TCP-Port. Meldet sich, wenn das Gerät zwar auf Ping antwortet, der Dienst aber nicht.')}</p>`}
    ${ctx.canEdit ? `<div class="row" style="gap:6px;flex-wrap:wrap"><button type="button" class="sm" data-ckadd>${t('Prüfung anlegen …')}</button>
      ${sug.map((s, i) => `<button type="button" class="sm link" data-cksug="${i}">+ ${s.kind.toUpperCase()} ${s.port}</button>`).join('')}</div>` : ''}`;
  ckBindRows(ctx, el, r.checks, r.intervals, reload, back);
  const add = $('[data-ckadd]', el); if (add) add.onclick = () => ckEdit(ctx, null, did, r.intervals, back);
  $$('[data-cksug]', el).forEach(b => b.onclick = async () => {
    try { await api('POST', `/api/profiles/${ctx.pid}/devices/${did}/checks`, sug[+b.dataset.cksug]); reload(); } catch (e) { toast(e.message, true); }
  });
}
// Integrationen: alle Prüfungen des Profils
async function checksPanel(ctx, el) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/checks`); } catch { return; }
  const down = r.checks.filter(x => x.status === 'down').length;
  el.innerHTML = `<div class="panel"><div class="row between"><h3 style="margin:0">${t('Dienst-Prüfungen')}</h3>
      <span class="muted small">${r.checks.length ? (down ? `<span class="errtxt">${t('{n} gestört', { n: down })}</span>` : t('alle in Ordnung')) : ''}</span></div>
    ${r.checks.length ? `<div class="table-wrap"><table class="compact"><thead><tr><th>${t('Gerät')}</th><th>${t('Prüfung')}</th><th>${t('Status')}</th><th>${t('Antwort')}</th><th>24 h</th><th>${t('Zertifikat')}</th><th></th></tr></thead>
      <tbody>${r.checks.map(x => ckRow(x, ctx.canEdit, true)).join('')}</tbody></table></div>`
      : `<p class="muted small">${t('Noch keine Prüfungen. Im Gerätedialog unter „Dienst-Prüfungen“ anlegen – z. B. HTTPS für NAS, Proxmox oder Home Assistant, TCP für SSH oder eine Datenbank.')}</p>`}</div>`;
  ckBindRows(ctx, el, r.checks, null, () => checksPanel(ctx, el));
}

/* ---------------------------------------------------------------- Verbindungsqualität: Latenz, Jitter, Verlust; Traceroute */
const nqColors = () => ['--c1', '--c2', '--c4', '--c6', '--c5', '--mute', '--c3', '--c7'].map(n => cssv(n));
const fmtLoss = v => v == null ? '–' : `${(+v).toLocaleString(LANG === 'en' ? 'en-GB' : 'de-DE', { maximumFractionDigits: 1 })} %`;
async function netqPanel(ctx, el, hours) {
  hours = hours || netqPanel.hours || 24; netqPanel.hours = hours;
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/netq?hours=${hours}`); } catch { el.innerHTML = ''; return; }
  const s = r.settings, ch = r.chart.series;
  const NQ_COLORS = nqColors();
  const series = what => r.targets.map((x, i) => ({ name: x.label, color: NQ_COLORS[i % NQ_COLORS.length], points: ch[`q:${x.host}:${what}`] || [] }));
  el.innerHTML = `<div class="panel"><div class="row between"><h3 style="margin:0">${t('Verbindungsqualität')}</h3>
      <span class="row" style="gap:6px;flex-wrap:nowrap"><select class="sm" data-nqh style="width:auto;margin:0">${[[6, '6 h'], [24, '24 h'], [48, '48 h'], [168, t('7 Tage')]].map(([v, l]) => `<option value="${v}"${v === hours ? ' selected' : ''}>${l}</option>`).join('')}</select>
      ${ctx.canEdit ? `<button class="sm" data-nqrun>${t('Jetzt messen')}</button><button class="sm" data-nqedit>${t('Ziele …')}</button>` : ''}</span></div>
    <p class="muted small" style="margin-top:4px">${s.enabled ? t('Misst alle {i} Antwortzeit, Jitter und Paketverlust vom díktyo-Rechner zu festen Zielen (je 10 Pings). Steigt der Verlust oder die Antwortzeit deutlich, meldet díktyo das.', { i: s.interval_s >= 60 ? `${s.interval_s / 60} min` : `${s.interval_s} s` }) : t('Dauermessung ist ausgeschaltet.')}</p>
    <div class="table-wrap"><table class="compact"><thead><tr><th>${t('Ziel')}</th><th>${t('jetzt')}</th><th>${t('Jitter')}</th><th>${t('Verlust')}</th><th>Ø / p95 / max</th><th>${t('Ø Verlust')}</th><th></th></tr></thead><tbody>
      ${r.targets.map((x, i) => `<tr><td><span class="dot" style="background:${NQ_COLORS[i % NQ_COLORS.length]}"></span> <b>${h(x.label)}</b> <span class="mono small muted">${h(x.host)}</span>${x.degraded ? ` <span class="warnc small">${t('verschlechtert')}</span>` : ''}</td>
        <td class="mono small">${fmtMs(x.rtt)}</td><td class="mono small">${fmtMs(x.jitter)}</td><td class="mono small ${x.loss > 0 ? 'warnc' : ''}">${fmtLoss(x.loss)}</td>
        <td class="mono small">${x.rtt_avg != null ? `${fmtMs(x.rtt_avg)} / ${fmtMs(x.rtt_p95)} / ${fmtMs(x.rtt_max)}` : '–'}</td><td class="mono small">${fmtLoss(x.loss_avg)}</td>
        <td class="act"><button class="sm" data-nqtr="${h(x.host)}">${t('Traceroute')}</button></td></tr>`).join('')}
    </tbody></table></div>
    ${r.targets.some(x => (ch[`q:${x.host}:rtt`] || []).length > 1) ? `<div class="grid2"><div><p class="muted small" style="margin:6px 0 0">${t('Antwortzeit')}</p><div class="chartbox">${chartSvg(series('rtt'), hours * 3600, { height: 120, fmt: v => fmtMs(v) })}</div></div>
      <div><p class="muted small" style="margin:6px 0 0">${t('Paketverlust')}</p><div class="chartbox">${chartSvg(series('loss'), hours * 3600, { height: 120, fmt: v => fmtLoss(v) })}</div></div></div>` : ''}
    <div class="row" style="gap:6px;margin-top:8px"><input data-nqhost placeholder="${t('Traceroute zu … (IP oder Hostname)')}" style="max-width:260px;margin:0"><button class="sm" data-nqtrfree>${t('Traceroute')}</button></div></div>`;
  $('[data-nqh]', el).onchange = ev => netqPanel(ctx, el, +ev.target.value);
  const run = $('[data-nqrun]', el);
  if (run) run.onclick = async () => { run.disabled = true; try { await api('POST', `/api/profiles/${ctx.pid}/netq/run`); } catch (e) { toast(e.message, true); } netqPanel(ctx, el); };
  const ed = $('[data-nqedit]', el);
  if (ed) ed.onclick = () => netqEdit(ctx, r, () => netqPanel(ctx, el));
  $$('[data-nqtr]', el).forEach(b => b.onclick = () => traceDialog(ctx, b.dataset.nqtr));
  $('[data-nqtrfree]', el).onclick = () => { const v = $('[data-nqhost]', el).value.trim(); if (v) traceDialog(ctx, v); };
  $('[data-nqhost]', el).onkeydown = ev => { if (ev.key === 'Enter') { ev.preventDefault(); $('[data-nqtrfree]', el).click(); } };
}
async function netqEdit(ctx, r, done) {
  const s = r.settings;
  const lines = s.targets.map(x => `${x.label} = ${x.host}`).join('\n');
  const v = await dialog(t('Ziele der Verbindungsqualität'), `<label class="chk"><input type="checkbox" name="enabled" ${s.enabled ? 'checked' : ''}> ${t('Dauermessung eingeschaltet')}</label>
    <label>${t('Intervall')}</label><select name="interval_s">${r.intervals.map(i => `<option value="${i}"${i === s.interval_s ? ' selected' : ''}>${i >= 60 ? i / 60 + ' min' : i + ' s'}</option>`).join('')}</select>
    <label>${t('Ziele (eine Zeile je Ziel: Name = IP oder Hostname, höchstens 8)')}</label><textarea name="targets" rows="6" class="mono">${h(lines)}</textarea>
    <p class="muted small">${t('Leer lassen für die Vorgabe: {d}.', { d: r.defaults.map(x => `${x.label} = ${x.host}`).join(', ') })}</p>`,
    { onOk: f => ({ enabled: $('[name=enabled]', f).checked, interval_s: +$('[name=interval_s]', f).value,
      targets: $('[name=targets]', f).value.split('\n').map(l => l.trim()).filter(Boolean).map(l => { const [a, b] = l.includes('=') ? l.split('=') : [l, l]; return { label: a.trim(), host: (b || a).trim() }; }) }) });
  if (!v) return;
  try { await api('PUT', `/api/profiles/${ctx.pid}/netq`, v); toast(t('gespeichert')); done(); } catch (e) { toast(e.message, true); }
}
async function traceDialog(ctx, host) {
  const p = dialog(t('Traceroute zu {h}', { h: host }), `<div data-trout><p class="muted">${t('läuft … (bis zu einer halben Minute)')}</p></div>`, { ok: null });
  try {
    const r = await api('POST', `/api/profiles/${ctx.pid}/netq/traceroute`, { host });
    const box = $('[data-trout]');
    if (box) box.innerHTML = `<div class="table-wrap"><table class="compact"><thead><tr><th>#</th><th>${t('Station')}</th><th>${t('Antwortzeit')}</th></tr></thead><tbody>
      ${r.hops.map(x => `<tr><td class="mono small">${x.hop}</td><td>${x.ip ? `<span class="mono">${h(x.ip)}</span>${x.device ? ` <b>${h(x.device)}</b>` : ''}` : '<span class="muted">*</span>'}</td>
        <td class="mono small">${x.ms != null ? (x.approx ? '≈ ' : '') + fmtMs(x.ms) : '–'}</td></tr>`).join('')}</tbody></table></div>
      <p class="muted small">${t('Werkzeug: {w}. „*“ = Station antwortet nicht (üblich bei Routern beim Provider).', { w: h(r.tool) })}${r.tool === 'ping' ? ' ' + t('Zeiten sind Näherungen (ohne tracepath gemessen).') : ''}</p>`;
  } catch (e) {
    const box = $('[data-trout]');
    if (box) box.innerHTML = `<p class="errtxt">${h(e.message)}</p>`;
  }
  return p;
}

/* ---------------------------------------------------------------- WLAN-Kanäle und Nachbarnetze */
const BAND_NAME = new Proxy({}, { get: (_, b) => b === '2.4' ? t('2,4 GHz') : (b === '5' || b === '6') ? `${b} GHz` : undefined });
function wifiWarnText(w) {
  const b = BAND_NAME[w.band] || w.band;
  if (w.kind === 'own_same') return t('{a} und {b} funken beide auf Kanal {c} ({band}) und teilen sich die Sendezeit', { a: h(w.a), b: h(w.b), c: w.channel_a, band: b });
  if (w.kind === 'own_overlap') return t('{a} (Kanal {c}) und {b} (Kanal {d}) überlappen sich ({band}) und stören sich gegenseitig', { a: h(w.a), b: h(w.b), c: w.channel_a, d: w.channel_b, band: b });
  if (w.kind === 'odd_channel') return t('{a} nutzt 2,4-GHz-Kanal {c} – überlappungsfrei sind 1, 6, 11 (und 13)', { a: h(w.a), c: w.channel_a });
  if (w.kind === 'neighbor_overlap') return t(w.count === 1 ? '{a} (Kanal {c}): ein kräftiges Nachbarnetz auf überlappendem Kanal ({s})' : '{a} (Kanal {c}): {n} kräftige Nachbarnetze auf überlappenden Kanälen ({s})', { a: h(w.a), c: w.channel_a, n: w.count, s: h((w.ssids || []).join(', ')) });
  if (w.kind === 'crowded') return t('{a} (Kanal {c}, 5 GHz): {n} Nachbarnetze im selben 80-MHz-Block', { a: h(w.a), c: w.channel_a, n: w.count });
  return h(w.kind);
}
// Spektrum wie in WLAN-Analyse-Apps: jedes Funknetz als „Hügel“ über seiner Kanalbreite, Höhe = Signalstärke.
// Eigene Funknetze farbig und beschriftet, eigene Netze anderer Geräte (z. B. Mesh, vom Router gesehen) gestrichelt,
// fremde grau. Ohne Signalangabe: flacher, gestrichelter Hügel.
const WIFI_CH5 = [36, 40, 44, 48, 52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 132, 136, 140, 144, 149, 153, 157, 161, 165];
function wifiSpectrum(band, radios, neighbors) {
  const is24 = band === '2.4';
  const chs = is24 ? [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13] : WIFI_CH5;
  const pos = ch => is24 ? ch : (() => { const i = WIFI_CH5.indexOf(ch); if (i >= 0) return i; let k = 0; while (k < WIFI_CH5.length - 1 && WIFI_CH5[k + 1] <= ch) k++; return k + (ch - WIFI_CH5[k]) / 4; })();
  const lo = is24 ? -1.5 : -1, hi = is24 ? 15.5 : WIFI_CH5.length;
  const W = 900, H = 230, L = 46, R = 52, T = 14, B = 34, pw = W - L - R, ph = H - T - B;
  const X = p => L + (p - lo) / (hi - lo) * pw, Y = d => T + ph - Math.max(0, Math.min(1, (d + 95) / 65)) * ph;
  // halbe Breite in Achsen-Einheiten: 2,4 GHz 20 MHz = ±2 Kanäle; 5 GHz 20 MHz = ±0,5 Schritt (ein Schritt = 20 MHz)
  const half = (w, ch) => is24 ? (w >= 40 ? 4 : 2) : (w || 20) / 40;
  const center = (ch, w) => {
    if (is24 || !w || w <= 20) return pos(ch);
    const blk = w >= 160 ? [[36, 64], [100, 128], [149, 177]] : w >= 80 ? [[36, 48], [52, 64], [100, 112], [116, 128], [132, 144], [149, 161]] : [[36, 40], [44, 48], [52, 56], [60, 64], [100, 104], [108, 112], [116, 120], [124, 128], [132, 136], [140, 144], [149, 153], [157, 161]];
    const b = blk.find(([a, z]) => a <= ch && ch <= z);
    return b ? (pos(b[0]) + pos(Math.min(b[1], 165))) / 2 : pos(ch);
  };
  const hill = (ch, w, dBm, cls, col, dashed) => {
    const c = center(ch, w), hw = half(w, ch), y = Y(dBm ?? -82), base = Y(-95);
    const x0 = X(c - hw), x1 = X(c - hw * 0.55), x2 = X(c + hw * 0.55), x3 = X(c + hw);
    return `<path d="M${x0},${base} C${x0 + (x1 - x0) * 0.6},${base} ${x0 + (x1 - x0) * 0.4},${y} ${x1},${y} L${x2},${y} C${x2 + (x3 - x2) * 0.6},${y} ${x2 + (x3 - x2) * 0.4},${base} ${x3},${base}"
      class="${cls}" style="stroke:${col};fill:${col}" ${dashed ? 'stroke-dasharray="4 3"' : ''}/>`;
  };
  const devs = [...new Set(radios.map(r => r.device))];
  const devCol = d => cssv(`--c${(devs.indexOf(d) % 6) + 1}`) || '#4aa3ff';
  const foreign = neighbors.filter(n => !n.own), ownSeen = neighbors.filter(n => n.own);
  const ownSig = r => { const s = ownSeen.filter(n => n.ssid === r.ssid && n.channel === r.channel).map(n => n.signal).filter(v => v != null); return s.length ? Math.max(...s) : -40; };
  const grid = [-90, -80, -70, -60, -50, -40].map(d => `<line x1="${L}" x2="${W - R}" y1="${Y(d)}" y2="${Y(d)}" class="ws-grid"/><text x="${L - 6}" y="${Y(d) + 3}" text-anchor="end" class="ws-ax">${d}</text>`).join('');
  const zones = `<text x="${W - R + 6}" y="${Y(-45) + 3}" class="ws-zone">${t('stark')}</text><text x="${W - R + 6}" y="${Y(-68) + 3}" class="ws-zone">${t('mittel')}</text><text x="${W - R + 6}" y="${Y(-86) + 3}" class="ws-zone">${t('schwach')}</text>`;
  const xax = chs.map(c => `<text x="${X(pos(c))}" y="${H - B + 16}" text-anchor="middle" class="ws-ax${radios.some(r => r.channel === c) ? ' own' : ''}">${c}</text>`).join('')
    + (is24 ? '' : [[7.5], [19.5]].map(([p]) => `<line x1="${X(p)}" x2="${X(p)}" y1="${T}" y2="${H - B}" class="ws-gap"/>`).join(''));
  const fh = foreign.map(n => hill(n.channel, n.width || 20, n.signal, 'ws-hill fg', cssv('--mute') || '#888', n.signal == null)).join('');
  const oh = ownSeen.filter(n => !radios.some(r => r.ssid === n.ssid && r.channel === n.channel)).map(n => hill(n.channel, n.width || 20, n.signal, 'ws-hill ow', cssv('--c4') || '#c8f', true)).join('');
  const rh = radios.map(r => hill(r.channel, r.width || (is24 ? 20 : 20), ownSig(r), 'ws-hill me', devCol(r.device), false)).join('');
  // Beschriftung: eigene Netze immer, fremde nur die 6 stärksten (gegen Gedränge)
  const labs = [...radios.map(r => ({ ch: r.channel, w: r.width, d: ownSig(r), s: `${r.ssid} · ${r.device}`, col: devCol(r.device), own: true })),
    ...foreign.filter(n => n.signal != null).sort((a, b) => b.signal - a.signal).slice(0, 6).map(n => ({ ch: n.channel, w: n.width, d: n.signal, s: n.ssid || t('(versteckt)'), col: cssv('--mute'), own: false }))];
  const used = [];
  const lab = labs.map(l => {
    const x = X(center(l.ch, l.w)); let y = Y(l.d) - 5;
    while (used.some(u => Math.abs(u.x - x) < 70 && Math.abs(u.y - y) < 11)) y -= 11;
    used.push({ x, y });
    return `<text x="${x}" y="${Math.max(T + 8, y)}" text-anchor="middle" class="ws-lab${l.own ? ' own' : ''}" style="fill:${l.col}">${h(l.s.length > 28 ? l.s.slice(0, 27) + '…' : l.s)}</text>`;
  }).join('');
  return `${!neighbors.length ? `<p class="warnc small" style="margin:2px 0">${t('Keine Nachbarnetze bekannt – nur deine eigenen Funknetze sind eingezeichnet')}</p>` : ''}<div class="ws-wrap"><svg viewBox="0 0 ${W} ${H}" class="ws-svg" role="img" aria-label="${h(t('WLAN-Spektrum {b}', { b: BAND_NAME[band] }))}">${grid}${zones}${fh}${oh}${rh}${lab}
    <line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" class="ws-base"/>${xax}
    <text x="${L}" y="${H - 3}" class="ws-ax">${t('Kanal')}</text><text x="12" y="${T + ph / 2}" class="ws-ax" transform="rotate(-90 12 ${T + ph / 2})" text-anchor="middle">dBm</text></svg></div>`;
}
const WIFI_VERDICT = { good: ['ok', 'frei'], ok: ['ok', 'kaum belegt'], busy: ['warn', 'belegt'], bad: ['err', 'stark belegt'], unknown: ['mute', 'unbekannt'] };
function wifiVerdictText(x) {
  if (x.verdict === 'unknown') return t('Ohne Nachbarnetze kann díktyo nicht beurteilen, ob dieser Kanal frei ist.');
  if (x.verdict === 'good') return t('Kein fremdes Netz auf diesem oder einem überlappenden Kanal.');
  const parts = [];
  if (x.same) parts.push(t(x.same === 1 ? '1 fremdes Netz auf demselben Kanal' : '{n} fremde Netze auf demselben Kanal', { n: x.same }));
  if (x.overlap) parts.push(t(x.overlap === 1 ? '1 Netz auf einem überlappenden Kanal' : '{n} Netze auf überlappenden Kanälen', { n: x.overlap }));
  return '· ' + parts.join(', ') + (x.strongest != null ? ` – ${t('das stärkste mit {d} dBm', { d: x.strongest })}` : '') + '.';
}
function wifiPanelHtml(r) {
  const bands = ['2.4', '5', '6'].filter(b => r.radios.some(x => x.band === b) || r.neighbors.some(n => n.band === b));
  const missing = r.sources.filter(s => !s.neighbors);
  const cards = r.radios.map(x => {
    const [cls, word] = WIFI_VERDICT[x.verdict] || WIFI_VERDICT.unknown;
    return `<div class="wv ${cls}"><div class="wv-ch"><small>${BAND_NAME[x.band]}</small><b>${x.channel}</b>${x.width ? `<small>${x.width} MHz</small>` : ''}</div>
      <div class="wv-txt"><b>${h(x.ssid)}</b> <span class="muted small">${h(x.device)}</span><br><span class="wv-word">${t(word)}</span> <span class="small">${wifiVerdictText(x)}</span>
      ${x.suggest ? `<br><span class="small">${t('Besser: Kanal {c}', { c: x.suggest.channel })}${x.suggest.dfs ? ` <span class="muted">(DFS – ${t('kann kurz unterbrechen, wenn Radar erkannt wird')})</span>` : ''}</span>` : ''}</div></div>`;
  }).join('');
  return `<div class="panel"><div class="row between"><h3 style="margin:0">${t('WLAN-Kanäle')}</h3>
      <span class="muted small">${r.sources.map(s => `${h(s.name)}: ${s.scan_off ? t('Nachbarsuche aus') : t('{n} Nachbarnetze', { n: s.neighbors })}${s.scan_ts && !s.scan_off ? ' · ' + h(ago(new Date(s.scan_ts * 1000).toISOString())) : ''}`).join(' · ')}</span></div>
    ${missing.length ? `<div class="wv-info small">${missing.map(s => s.scan_off
      ? `<p>${t('{n}: Die Nachbarsuche ist ausgeschaltet. Einschalten unter Integrationen → {n} → Bearbeiten → „Nachbarnetze suchen“.', { n: h(s.name) })}</p>`
      : `<p>${t('{n}: liefert noch keine Nachbarnetze.', { n: h(s.name) })}${s.hint ? ` <span class="muted">${h(ts(s.hint))}</span>` : ''}</p>`).join('')}</div>` : ''}
    ${r.warnings.length ? `<ul class="small" style="margin:6px 0">${r.warnings.map(w => `<li class="${w.level === 'bad' ? 'errtxt' : 'warnc'}">${wifiWarnText(w)}</li>`).join('')}</ul>` : ''}
    <div class="wv-grid">${cards}</div>
    ${bands.map(b => `<h4 style="margin:14px 0 2px">${BAND_NAME[b]}</h4>${wifiSpectrum(b, r.radios.filter(x => x.band === b), r.neighbors.filter(n => n.band === b))}`).join('')}
    <p class="muted small">${t('So liest du das Diagramm: Jeder Hügel ist ein Funknetz, so breit wie der Kanal, den es belegt, und so hoch, wie stark es bei deinem Router ankommt. Farbig = deine Funknetze, gestrichelt = deine anderen Geräte (z. B. Mesh), grau = Nachbarn. Wo sich dein Hügel mit hohen grauen Hügeln überdeckt, teilst du dir die Funkzeit.')}</p>
    ${r.neighbors.filter(n => !n.own).length ? `<details><summary class="small">${t('Nachbarnetze')} (${r.neighbors.filter(n => !n.own).length})</summary><div class="table-wrap"><table class="compact"><thead><tr><th>SSID</th><th>${t('Kanal')}</th><th>${t('Signal')}</th><th>${t('gesehen von')}</th></tr></thead><tbody>
      ${r.neighbors.filter(n => !n.own).slice(0, 150).map(n => `<tr><td>${h(n.ssid || t('(versteckt)'))}</td><td class="mono small">${n.channel} <span class="muted">${BAND_NAME[n.band] || ''}</span></td>
        <td class="mono small">${n.signal != null ? n.signal + ' dBm' : '–'}</td><td class="small">${h(n.seen_by || '')}</td></tr>`).join('')}</tbody></table></div></details>` : ''}
    ${r.sources.filter(s => s.hint && s.neighbors).map(s => `<p class="muted small">${h(s.name)}: ${h(ts(s.hint))}</p>`).join('')}
    <p class="muted small">${t('Kanalwechsel nimmst du am Router vor (FRITZ!Box: WLAN → Funkkanal; ASUS: Drahtlos → Allgemein). Steht der Kanal auf „Auto“, wählt der Router selbst – die Warnung zeigt dann den aktuellen Stand.')}</p></div>`;
}
async function wifiPanel(ctx, el) {
  let r;
  try { r = await api('GET', `/api/profiles/${ctx.pid}/wifi`); } catch { el.innerHTML = ''; return; }
  if (!r.sources.length) { el.innerHTML = ''; return; }
  el.innerHTML = wifiPanelHtml(r);
}
