# Architecture and roadmap

This document records the design decisions for díktyo. The project follows the structure of PanelAtlas
(`app/`, `install/`, `tools/`, `docs/`): one Python service, one SQLite file, no front-end build step.

## Processes

| Process | Runs as | Task |
|---|---|---|
| `diktyo` (web) | user `diktyo`, no special rights | API and web interface (FastAPI/Uvicorn) |
| `diktyo-worker` (from M2) | raw-socket capability only | schedule, network scan, drivers, metrics |

Both share the SQLite database (WAL mode) and a job table. Live status reaches the browser through Server-Sent
Events.

## Data model

| Area | Tables |
|---|---|
| Accounts | `users`, `sessions`, `password_resets` |
| Profiles | `profiles` (network/site), `profile_members` (owner/edit/view), `locations` (house → floor → room) |
| Catalog | `device_models` (manufacturer, model, type, ports, graphic template, detection fingerprints, driver, verified, custom) |
| Inventory | `devices` (confirmed/discovered/ignored), `interfaces` (port no., kind, MAC, speed, PoE), `links` (medium LAN/WLAN/mesh backhaul/virtual, source manual/LLDP/FDB/API) |
| IPAM | `vlans`, `subnets`, `ip_addresses`, `port_vlans` |
| Discovery | `scans`, `observations` (raw facts per source), `identifications` (guess, confidence, reasons) |
| Integrations | `integrations` (driver, host, encrypted credentials, options, interval), `config_backups` |
| Monitoring | `status_events` (state changes only), `series`, `metrics` (retention 2 days by default, up to 14) |
| Other | `settings`, `audit_log`, `media` |

Rule: scans and APIs only write `observations`. A merge step matches them to `devices` by MAC address.
**Manual entries always win** and are never overwritten by a scan. Between sources: API before SNMP before scan.

Migrations are plain SQL in `app/db.py`, applied in order and tracked with `PRAGMA user_version`.

## Drivers

One file per driver in `app/drivers/`. Each driver declares its capabilities (hosts, topology, interfaces,
traffic, live status, config read, config backup, write actions), a credential schema (the UI builds the form
from it), a connection test and a poll function that returns normalised observations and metrics. Write actions
(from phase 2) are named actions with parameters, a preview, a confirmation and an automatic config backup
before they run.

Planned for the MVP: `scanner` (ARP, ICMP, mDNS, SSDP, NetBIOS, reverse DNS, nmap), `fritzbox_tr064`, `snmp`
(profile for Zyxel XGS1935), `asuswrt` (EBM68/AiMesh), `proxmox`, `homeassistant`, plus `oui` and `fingerbank`
as identification helpers. Detection rules live as data in the catalog and are extensible by CSV.

## Secrets and backups

- Secrets are encrypted with Fernet; the key is `secret.key` in the data directory and is never backed up.
- Backups follow PanelAtlas (`backup.py`): a ZIP with `export.json`, media and documents (PDF/CSV per profile),
  sent to a folder/NAS, WebDAV or rclone, optionally daily when something changed. Credentials go into the
  backup re-encrypted with a backup passphrase, so a restore on a new machine works.

## Licensing of data

The IEEE OUI list and other third-party fingerprint data are downloaded at runtime and cached locally, not
shipped in the repository. `nmap` is installed from the distribution packages.

## Milestones

| # | Content | Status |
|---|---|---|
| M0 | repository, installers (incl. VLAN interfaces), Docker, accounts, profiles and sharing, DE/EN, HUD theme | done |
| M1 | inventory, IPAM, catalog seed + CSV, table view, PDF with selectable content, backup + restore | done |
| M2 | worker, scanner, identification with reasons, inbox, scheduled scans, OUI and Fingerbank | done |
| M3 | FRITZ!Box TR-064, SNMP/Zyxel, metrics, status history, configurable interval | done |
| M4 | topology: overall tree + detail view with switch front panel, clickable ports, collapsible WLAN, quick ping, live status | done |
| M5 | ASUS AiMesh, Proxmox, Home Assistant (MQTT discovery, blueprint, areas) | done |
| M6 | config backups for FRITZ!Box, Zyxel and ASUS; polish, documentation | done |

Phase 2:

| # | Content | Status |
|---|---|---|
| P2.1 | topology full screen, internet node with WAN status and live traffic | done (0.7.1) |
| P2.2 | integrations TP-Link Omada (Open API) and Ubiquiti UniFi (Network Integration API) | done (0.8.0), not yet tested on real hardware |
| P2.3 | write actions (named actions with preview, confirmation and automatic config backup first) | done (0.11.0): FRITZ!Box, SNMP switch, Proxmox |
| P2.4 | more integrations: Netgear, devolo, Docker API | done (Docker 0.16, Netgear/devolo 0.38) |
| P2.5 | nmap service detection on demand | done (0.9.0) |
| P2.6 | topology: move nodes, positions stored per profile | done (0.9.0) |
| P2.7 | FRITZ!Box second factor (TR-064 X_AVM-DE_Auth) for the config export; SNMP diagnosis | done (0.9.0) |
| P2.8 | passive DHCP fingerprinting | done (0.55.0), see P3.41 |
| P2.9 | FRITZ!Box authenticator code (web interface), free node placement, catalog entry from system info | done (0.9.1) |
| P2.10 | AI research for the catalog (Claude API with web search, optional, own key) | done (0.10.0) |
| P2.11 | MikroTik RouterOS 7 integration (REST API, SSH export, actions) | done (0.12.0), not yet tested on real hardware |
| P2.12 | schedules for actions, quarantine for new devices | done (0.13.0) |
| P3.1 | change history (device snapshots with source, timeline, summary, CSV) | done (0.14.0) |
| P2.13 | response time and availability per device, firmware hints | done (0.15.0) |
| P2.14 | OPNsense and Docker integrations | done (0.16.0), not yet tested on real hardware |
| P2.15 | overview page, throughput in the topology | done (0.17.0) |
| P2.15a | ASUS traffic monitor (netdev) and traffic analyzer per client, ASUS diagnose | done (0.17.1) |
| P3.3 | sign-in with TOTP second factor, recovery codes, session management | done (0.20.0) |
| P3.4 | notifications by e-mail and ntfy (bundled, per-profile event selection, new events) | done (0.21.0) |
| P3.5 | actions via UniFi/Omada (restart, PoE), Shelly/Tasmota integration (power, switching, firmware) | done (0.22.0), not yet tested on real hardware |
| P3.6 | Pi-hole / AdGuard Home integration (host names, per-device query stats, blocking toggle) | done (0.23.0) |
| P3.7 | overview redesign (HUD, full width): KPI tiles, WAN bar chart, speed gauges, ports with the device behind them, response-time sparklines, infrastructure cards; shared HUD components in `static/hud.js` with HTML axis labels; integrations in a grid | done (0.25.0) |
| P3.8 | customizable overview: per-profile layout in `profiles.settings.dashboard` (`dashlayout.py`: order, width, hidden, pinned charts validated against the profile's series), pin buttons on integration cards and in the device dialog | done (0.26.0) |
| P3.9 | watchlist (`watch.py`, table `watch`): alarm state per watched device from `changes` (ips, mac, name, uplink; not source `user`) and `status_events` after the acknowledged ids; `watch_change` event from `changes.sync` for notifications, offline of watched devices always notified | done (0.27.0) |
| P3.10 | QR labels (`labels.py`): PDF via SVG + CairoSVG, QR from segno as one path, sheet/roll formats, skip for partly used sheets; deep link `#/p/<pid>/geraete/<did>` opens the device dialog, kept across login | done (0.28.0) |
| P3.11 | cabling (`cabling.py`, tables `patch_panels`, `cable_runs`): runs switch port (device + port_no) → panel port → outlet → device with cable numbers a/b/c, one run per port, check against links on the switch port; tab, device dialog, PDF section, backup (also `watch`) | done (0.29.0) |
| P3.12 | VLAN plan (`vlanplan.py`): productive `port_vlans` (source snmp from Q-BRIDGE-MIB via `drivers/snmp.read_vlans`, or manual) and plan `port_vlans_plan` (full copy, plan meta in `profiles.settings.vlan_plan`), planned VLANs (`vlans.planned`), diff/change list, checks (address vs. subnet, uplink carries VLANs), adopt/finish/discard; never writes to switches | done (0.30.0) |
| P3.13 | network ports only: `catalog.is_network` (kind usb or labels like HDMI/Thunderbolt/MagSafe/card reader are not network), `expand_ports` numbers network ports only; one-off `network_ports_once` in `db.migrate` (under the lock) renumbers existing ports and cable runs | done (0.30.1) |
| P3.14 | Prometheus endpoint (`prometheus.py`, `routes_prometheus.py`): `/api/profiles/<id>/prometheus`, bearer token per profile (hash in `profiles.settings.prometheus`, failed attempts rate-limited), text format 0.0.4 with current values (latest metric per series within 15 min, device state, speed test, integrations, watchlist, VLAN plan), Grafana dashboard JSON | done (0.31.0) |
| P3.15 | OIDC sign-in (`oidc.py`, `routes_oidc.py`): authorization code + PKCE S256, single-use state hashed in `oidc_states` and bound to the browser (cookie `dk_oidc`), nonce, ID token verified via JWKS (RS/PS/ES/HS) with iss/aud/exp, userinfo fallback; accounts linked via `users.oidc_sub` (`issuer|sub`), by verified e-mail or from the user's settings; optional auto-create, required group, admin group; settings `oidc` (secret encrypted, in backups) | done (0.32.0) |
| P3.16 | network map export (`netplan.py`): topology layout incl. pinned positions (`export.topology_layout`, groups optionally expanded) as standalone SVG, PNG (CairoSVG ×2), draw.io mxGraph XML (UserObject with ip/mac/type/model/location), poster PDF A4–A0 with title block, auto orientation, optional A4 tiling with overlap and marks | done (0.33.0) |
| P3.17 | MikroTik over the RouterOS API (`drivers/routeros_api.py`: length-prefixed sentences, login incl. pre-6.43 challenge, same menu paths as REST via `request()`), REST optional, no SSH backup; server messages in English (`msg_en.py`: exact texts, patterns with recursively translated parts; used for error responses, notifications and via `/api/i18n/messages` in the UI's `t()`/`ts()`), test that every message in the code has an English version | done (0.33.1) |
| P3.18 | self-update (`selfupdate.py`, `install/self-update.sh`): version check against `app/version.py` on GitHub (worker, at most every 12 h) with version commits as notes; the web app writes `/var/lib/diktyo/update/request.json`, `diktyo-update.path` starts the fixed root script (DB backup via sqlite backup as diktyo, tarball from the branch in root-owned `/opt/diktyo/update.conf`, `setup.sh`), status written as user diktyo; MikroTik over SNMP (`drivers/mikrotik_snmp.py`: IF/IP/BRIDGE/IP-FORWARD/HOST-RESOURCES + MIKROTIK-MIB into the same raw shape as the API, read only) | done (0.34.0) |
| P3.19 | code-scanning fixes (CodeQL): SSH host-key policy in `sshcfg._policy` rejects a changed key before authentication (no `AutoAddPolicy`), linear regexes in `users.EMAIL_RE` and `sysinfo`, `ssl.TLSVersion.TLSv1_2` minimum for api-ssl, `configbackup.path` confined to the data dir, unexpected exceptions logged instead of returned; MD5 in the FRITZ!Box and pre-6.43 RouterOS challenges stays (protocol requirement) | done (0.34.1) |
| P3.20 | cable labels (`cablelabels.py`): every cable number of a cable run (`cable_a/b/c`) becomes a label with its two ends (station before → next present station, as in the run table); optional one label per end naming the far end; number shrinks to fit (never cut), arrow drawn as a path; shared sheet layout `labels.sheets`; formats incl. Avery 3666/L7651 and 12 mm tape; `GET /export/cable-labels[.pdf]` | done (0.35.0) |
| P3.21 | floor plans and racks (`locplan.py`, `routes_locplan.py`, `static/locplan.js`): `locations.kind` area/rack with `rack_units`, `location_images` (BLOB, type by magic bytes, no SVG, served with nosniff), `plan_items` (device/panel/room, relative 0…1 coordinates; a device without location takes the plan's location), `rack_items` (device/panel/other, lowest U + height, overlap check, one rack per device/panel, mounting sets the location); view at `#/p/<pid>/standorte/<lid>`; PDF section `plans` (rack elevation and plan with embedded image as SVG); backup exports images base64 | done (0.36.0) |
| P3.22 | topology groups (`topogroups.py`, routes `/topology/groups`, `/topology/settings`): `topo_groups` (name, colour) and `topo_group_members` (one group per device); `profiles.settings.topology` = group_by medium/custom/location/tag/vlan plus thresholds `min_wlan`, `min_virtual`, `min_group` (0 = never); `topology.build` groups leaf children per parent by the chosen key (`c<id>`, `l<id>`, `t<sha1>`, `v<vid>`), the rest falls back to Wi-Fi/virtual; group node id `g<parent>:<key>` (expand, saved position); VLAN of a device from the untagged port VLAN, Proxmox tag or subnet; exports use `export.group_label`; backup remaps group and location ids in node positions | done (0.37.0) |
| P3.23 | vendor profiles for SNMP (`drivers/snmpprofiles.py`: detection by sysObjectID enterprise number or description, option `profile`; ENTITY-MIB chassis model/serial/firmware/hardware for all vendors, Netgear agentInventoryGroup and boxServicesTempSensorTemperature under 4526.10/4526.11, hrProcessorLoad; hints for enabling SNMP and write access) and devolo Powerline (`drivers/devolo.py`: unicast mDNS query with QU bit for `_dvl-plcnetapi`/`_dvl-deviceapi`, HTTP digest user `devolo` with SHA-256 fallback, own protobuf decoder for GetNetworkOverview, WifiConnectedStationsGet, UpdateFirmwareCheck once a day); `apply_devolo` creates adapters as type powerline, links them with the new medium `powerline` to the adapter at the router, LAN-side and Wi-Fi devices to their adapter | done (0.38.0) |
| P3.24 | code scanning round 2: `backup.run` reports fixed texts via `failure_text` (exception text only in the service log, WebDAV status without raise, rclone result without raise), `cli` asks passwords with getpass and never prints them, `sysinfo._fields` splits at the first `:`/`=` and checks the key with a single-quantifier regex | done (0.38.1) |
| P3.25 | VLANs from more integrations: `controller.vid_list`/`vlan_result` build the SNMP-style result; `mikrotik.vlans` (interface/bridge, bridge/vlan, bridge/port, interface/vlan), `opnsense.vlans` (interfaces/vlan_settings/search_item), `unifi.port_vlans` (classic API rest/networkconf, rest/portconf, stat/device port_overrides; retried after a day if refused), `omada.vlans` (switches/{mac}/networks-detail); `vlanplan.apply_switch(..., source)` stores the driver as `port_vlans.source`, SNMP rows take precedence, `snmp_devices` returns {device: source} | done (0.39.0) |
| P3.26 | OpenWrt (`drivers/openwrt.py`): ubus JSON-RPC at `/ubus` (session login, re-login on -32002, HTTPS then HTTP), reads system board/info, network.device status (front ports lanN/wanN, ethN only without DSA), network.interface dump (WAN), luci-rpc getDHCPLeases/getHostHints, network.wireless status, iwinfo assoclist, uci get network (bridge-vlan → VLAN plan); result in the router format of MikroTik/OPNsense (`apply_mikrotik`, role router/ap/switch); actions wlan (uci set/commit + network reload, section name validated) and reboot; backup via /cgi-bin/cgi-backup, repacked deterministically (sorted, mtime 0) so unchanged configs are detected | done (0.40.0) |
| P3.27 | navigation cleanup: `#/konto[/pid]` (`viewAccount`: password, 2FA/sessions, OIDC link, profiles with `renderSharing`), `#/einstellungen[/pid]` (`profileSettings`: notify + quarantine of the chosen profile; admin system tiles, each `.panel` starts with `h3`), profile tab `aktionen` (`tabActions`: schedules, recent actions), old tab `freigabe` redirects to `#/konto/<pid>`; history: `DELETE /history` (owner, kinds change/status/action/quarantine, `older_than_days`; keeps the latest status event per device, pending undos, active quarantine; audited) and `history.csv` with kinds/q filter | done (0.41.0) |
| P3.28 | ASUS actions and readable config: `asuswrt.guests` (appGet nvram wlU.I_ssid/_bss_enabled, `sdn_rl` → SDN), `asuswrt.action` guest/reboot via `applyapp.cgi` (session reuse, one re-login on Main_Login redirect); `decode_cfg` (HDR1 plain, HDR2/N55U/AC55U: 3-byte length, random byte r, b → (0xFF + r − b) & 0xFF, bytes > 0xFC are separators), `config_text` (sorted, secrets masked with a 4-hex SHA-256 tag), `canonical` for de-duplication; `configbackup.readable/text_of` let drivers provide `config_text`, diff and `download?text=1` use it; kind `guest` is reversible and schedulable | done (0.42.0) |
| P3.29 | planned guest VLANs: `profiles.settings.vlan_plan.guests` = {device_id: vid or null} (only deviations); `vlanplan.set_guest_plan` (`PUT /vlanplan/plan/guests`, VLAN must exist, also planned), `state` adds `plan_vid`/`plan_vlan_id`/`changed` per guest and `guest_diff`; checks use planned tags in plan mode; `plan_finish` counts open guest changes; PDF change list includes guests; dropped with the plan | done (0.43.0) |
| P3.30 | FRITZ!Box line values: `fritzbox.poll_line` – DSL via TR-064 `WANDSLInterfaceConfig1` (GetInfo, GetStatisticsTotal; AVM reports 1/10 dB) on every poll; cable via web login + `data.lua?page=docInfo` every `LINE_WEB_S` (900 s), logout afterwards, `LINE_BLOCK_S` back-off after a rejected login; `parse_docinfo`, `line_hints` (guide values, de/en text), `line_metrics` (`line:snr_*`, `line:rate_*`, `line:us_pwr_max`, `line:err` = new errors since last measurement); state keeps `line_kind`/`line_last`/`line_hints`; `integrations.line_events` emits `line_degraded` once per new hint code; dashboard issues, pin unit `dB`, Prometheus `diktyo_line_*` | done (0.44.0) |
| P3.31 | port forwards / UPnP: drivers return `res["forwards"]` in the common format `controller.forward` (kind static/upnp/"", proto, ext, ip, port, desc, enabled, remote, lease); FRITZ!Box via TR-064 every `FORWARDS_S` (300 s, `forwards_cached` otherwise), ASUS `vts_rulelist` + `get_upnp_array()` (every 300 s), OpenWrt uci firewall redirects + `luci.upnp`, MikroTik `ip/firewall/nat` dst-nat, OPNsense `firewall/d_nat/search_rule`, UniFi `rest/portforward`; `_slim` keeps `forwards`; `portforwards.track` after each poll (baseline on first run, `port_forward_new` event, key includes target so re-pointing counts as new), state in `profiles.settings.portfw` (known/new/notes/base); API `GET /portforwards[.csv]`, `POST /portforwards/ack`, `PUT /portforwards/note`; device detail adds `forwards`; dashboard count `portfw_new`; tab `portfreigaben` (portfw.js) | done (0.45.0) |
| P3.31a | `.tabs` wraps (flex-wrap) instead of horizontal scroll; integration cards use a JS masonry (`masonry()` in integrations.js: 4 px grid rows, `grid-row-end: span n` from each card's height, ResizeObserver keeps it current); FRITZ!Box forwards: `_pf_services` (Layer3Forwarding default first), reading without `GetPortMappingNumberOfEntries` until 713, `poll_forwards` returns `(list, cached, error)` and caches failures for `FORWARDS_S`, `res["forwards_error"]` -> `portforwards.state()["problems"]` shown in the tab; `_call` no longer maps UPnP error 401 (Invalid Action) to PermissionError | done (0.45.1) |
| P3.31b | FRITZ!Box forwards from the web UI: `WebSession` (lazy login, one per poll, logout at the end) shared by `poll_forwards` and `poll_line`; `parse_portoverview` reads `data.devices[]` (`igdrules` TCP/UDP_ipv4 -> upnp, rule lists with port fields -> static (tolerant keys), `exposed_ipv4` -> exposed host; IPv6 skipped); web part every `LINE_WEB_S`, honours `line_block_until`; `merge_forwards` dedupes by proto/ext/ip; field `pf_web` | done (0.45.2) |
| P3.32 | REST API tokens: table `api_tokens` (sha256 hash, prefix, scope read/write, optional profile, expiry, last_used/ip; cascades with user/profile); `auth.current_user` prefers `Authorization: Bearer dk_…` (`apitokens.user_for`: 401 + rate limit on unknown tokens, 403 via `apitokens.allowed`: read scope = GET/HEAD, allow-list `/api/state`, `/api/profiles…`, `/api/jobs/…`, GET `/api/catalog…`, deny-list profile delete/members/prometheus token/config downloads, profile restriction); CSRF middleware skips bearer requests; routes `/api/tokens` (session only); Swagger `/api/docs` + OpenAPI with bearer scheme; `GET /api/profiles/{pid}/stats` | done (0.46.0) |
| P3.32a | settings page: `.page.settings.full`, update panel first, combined tile `.set-combo` (notify form + SMTP form as flat halves), `.set-grid.set-wide` columns (minmax 560px) with `.set-span` for accounts/backup | done (0.46.1) |
| P3.33 | MCP server: `POST /mcp` in main.py (Streamable HTTP, stateless, JSON responses only; GET/DELETE 405; Origin must match Host; bearer token required, cookie sessions rejected); `app/mcp.py` handles JSON-RPC (initialize with protocol negotiation, ping, tools/list, tools/call, empty resources/prompts, notifications -> 202, batches) and 8 read-only tools that call the existing route functions with the token's user (role and profile restriction apply; errors become `isError` results); `apitokens.allowed` lets `/mcp` through for read tokens | done (0.47.0) |
| P3.34 | security check: `app/seccheck.py` (7 checks forwards/services/firmware/vlan/guest/unknown/accounts, each returns findings or a skip reason; findings bilingual with stable keys; score = 100 − Σ min(30, Σ weights high 15/medium 7/low 3) over unacknowledged findings); acks and notified keys in `profiles.settings.security`; table `security_scores` (one row per profile and day); worker runs `seccheck.run_all` hourly (record + `security_finding` event for new high/medium findings, not on the first run); routes `GET /security`, `POST /security/ack|unack`, `GET /security.pdf` (routes_security.py); dashboard `counts.security` from the last stored row; `/stats` `security_score`; MCP tool `security_check`; ASUS guest list gains `lanaccess` (nvram `wlX.Y_lanaccess`); tab `sicherheit` (security.js) | done (0.48.0) |
| P3.35 | duplicate IP/MAC: table `ip_claims` (profile, ip, mac, source, device, first/last seen) filled by `runner.merge` for every scan/integration host; `addrconflict.live` = claims seen in the last 15 min whose intervals overlap (±120 s): `live_ip` (one IP, several MACs, proxy-type MACs excluded), `live_mac` (one MAC, several IPv4 in the same /24, multi-IP device types excluded); `ipam.conflicts` includes them (ackable like other hints); `addrconflict.current` adds doc `dup_ip`/`dup_mac` (hidden when the same IP/MAC is a live conflict); worker runs `process` every 60 s (events `ip_conflict`/`mac_conflict`, once per key, again after 24 h absence, baseline on first run) and prunes claims after 2 days; dashboard `addr`. Notifications: webhook channel (`webhook`, `webhook_url`, encrypted `webhook_secret`): JSON with profile, title, text, priority, events (kind, ts, device, message, data); headers `X-Diktyo-Event`, `X-Diktyo-Signature: sha256=HMAC` | done (0.49.0) |
| P3.36 | availability report: `app/report.py` – `build(c, pid, 'YYYY-MM')` for confirmed devices of infrastructure types plus watched devices: online/offline segments from `status_events` (only monitored time counts), outages (merged offline segments, `from_before`, `ongoing`), downtime per local day, response time from new table `rtt_daily` (device, day, avg, max, n; `rollup` hourly in the worker before `metrics.prune`, kept 400 days), internet speed tests; `months` (back to the first status event, max 12); `pdf_report` (pdf.Doc with bar chart and speed line chart); routes `GET /report/months`, `/report/availability`, `/report/availability.pdf` (routes_report.py); notify settings `monthly_report`/`monthly_from`, `send_monthly` mails the previous month once (`profiles.settings.report.sent`), `mailer.send(attachments=)`; MCP tool `availability_report`; month picker in the health panel (integrations.js) | done (0.50.0) |
| P3.37 | internet blocking gateways: `actions.GATEWAYS` (fritzbox, opnsense, mikrotik), `gateway_covers` (FRITZ!Box: same LAN; OPNsense: non-WAN `ports.addr4`; MikroTik: `info.networks` = `ip/address` with prefix outside the WAN list), `gateway_problem` (OPNsense without alias, MikroTik via SNMP), `internet_gateway(ip)` = first ready gateway covering the IP; quarantine uses it per device and stores `integration_id` (IP changes/releases use the same integration), `GET /quarantine` lists `gateways`, rows carry `via`. MikroTik `action('internet')`: address list (`block_list`, default `diktyo-blocked`) add/remove via `ip/firewall/address-list/add|remove`; requires an enabled forward drop/reject rule for the list – `block_rule=auto` creates it (`place-before` first rule, `out-interface-list=WAN` if that list exists), otherwise the block fails with the command | done (0.51.0) |
| P3.38 | topology filter: `topology.build(filt=(kind, value))`, kinds `infra`/`offline`/`location` (incl. sub-locations)/`vlan` (same resolution as grouping, `topogroups.keys(..., 'vlan')`)/`group`/`tag`; matched devices plus their uplink chain (`context=true`, dimmed) are laid out anew, stored positions are ignored; response carries `filter` (kind, value, matched, total) and `filters` (selectable values present on devices); group nodes carry `search` (names, hostnames, MACs, IPs of members). `GET /topology?filter=kind:value`; netplan export takes the same `filter` (passed via `export.LAYOUT_FILTER` context variable). UI: select *Show* + search box (highlight, Enter centres the next match), filter kept per profile in localStorage, dragging disabled while filtered | done (0.52.0) |
| P3.39 | service checks: `app/checks.py`, tables `service_checks` (definition + last state: status up/down, fails, last ms/code/error, cert expiry/subject/warned) and `check_events` (up/down changes for availability via `health.availability_of`); probe via httpx (no redirects, `verify_tls` optional) or asyncio TCP connect; cert read with an unverified TLS handshake + `cryptography`; down after `FAIL_AFTER`=2 failures, events `check_down` (suppressed while the device is offline) / `check_up` / `cert_expiring` (≤ 14 days, once per expiry); target = device's first IPv4 or `host`; worker `run_due` every loop, `prune` hourly; metric series `k<ID>:ms`; routes in `routes_checks.py`; dashboard `checks`; Prometheus `diktyo_check_up`, `diktyo_check_response_milliseconds`, `diktyo_cert_expiry_days`; backup export/import of definitions | done (0.53.0) |
| P3.40 | connection quality: `app/netquality.py` – targets in `profiles.settings.netq` (default router host from integrations or `/proc/net/route`, 1.1.1.1, first non-loopback nameserver), worker runs `run` per profile interval: `ping -q -c 10 -i 0.2` per target in parallel, series `q:<host>:rtt|jitter|loss`; `_assess` keeps `netq_state` (BAD_RUNS=3 with loss ≥ 10 % or rtt > max(50, 3 × 24 h median)) and raises `net_quality` once; traceroute via tracepath → traceroute → concurrent ping with TTL 1..20, hops named after profile devices; routes `routes_netq.py`; dashboard `netq`; Prometheus `diktyo_netq_*`. Speed test: `LoadedLatency` thread samples `/__down?bytes=0` every 250 ms during download and upload, `detail.latency_down/up`, `bloat_ms`, `bloat_grade` (A+ < 5, A < 30, B < 60, C < 200, D < 400 ms, else F). `iputils-tracepath` added to setup.sh/Dockerfile | done (0.54.0) |
| P3.41 | passive DHCP detection: `app/dhcpwatch.py` thread in the worker (`ensure` each loop, setting `dhcp_listen`, status in setting `dhcp_status`): AF_PACKET raw socket for IPv4 with classic BPF (`ip and udp dst port 67`, same program as `tcpdump -dd`), needs CAP_NET_RAW; `app/scan/dhcpfp.py` parses BOOTREQUESTs (53 type, 50 requested IP / ciaddr, 12/81 hostname, 55 PRL, 60 vendor class) and guesses OS/type from `SIGS`; `handle` de-duplicates for 60 s, upserts `dhcp_seen` (profile, MAC), known MAC → `devices.data.dhcp`, hostname if empty, online + `ip_claims` on REQUEST; unknown MAC with IP inside a profile's scan targets → `runner.merge(source='dhcp')` (inbox, `new_device` event); `ident.facts` gains `dhcp` (rules can match it), `identify` adds reason `dhcp` and uses the guess as fallback type, Fingerbank gets `dhcp_fingerprint`/`dhcp_vendor`; routes `GET /profiles/{pid}/dhcp`, `PUT /dhcp/settings` (admin); scan tab panel; device dialog shows `data.dhcp`. `deviceDialog` now loads META itself | done (0.55.0) |
| P3.42 | DHCP leases: driver `dhcpleases` (sources ssh: `for f in <paths>; do [ -r ] && cat` via `sshcfg.run(mode='exec')` with password/díktyo key/own key and pinned host key; kea: POST `lease4-get-all` to the Control Agent; http) with parsers `parse_dnsmasq`, `parse_isc` (last block per IP wins, `binding state active`, ends/epoch/never), `parse_kea` (memfile CSV, last row per address, state 0), `parse_kea_api`; `detect` picks the format. `integrations.apply_leases` merges leases via `runner.merge(online=False)` (new `online` flag: no online state, no ip_claims) and stores `devices.data.lease`; Pi-hole v6/AdGuard results carry `leases`, `apply_dnsfilter` applies them unless option `leases=no`. Fix in `runner.merge`: non-scan sources merge `data.seen` instead of replacing it and only replace `data.ident` with an equal or more confident one. Test `test_static_scripts` parses all UI scripts concatenated (duplicate top-level names) | done (0.56.0) |
| P3.43 | rules: `app/rules.py`, table `rules` (trigger `offline`/`check_down`, trigger device, check, delay; action device/integration/kind/params/label/port as in schedules; cooldown, max per day; state, fired_for, last_run/result, runs per day). Worker `run_due` after the schedules: condition = start of the current outage (first offline event after the last online event) or `service_checks.since` when down; fires once per outage (`fired_for`), honours cooldown, daily limit, mass outage (> 50 % of monitored devices, ≥ 4) and offline uplink, re-checks `actions.available` (blocked/lockout) like schedules; executes via `actions.execute(label='Regel: …')`, `port`/`relay`/`poe` off with `undo` after 1 min; event `rule_fired`. Routes `GET /rules`, `POST /devices/{did}/rules` (owner), `PUT/DELETE /rules/{id}`; action dialog mode „Regel anlegen“, lists in device dialog and Aktionen tab; backup export/import (checks return an id map) | done (0.57.0) |
| P3.44 | rules for new devices: `app/devrules.py`, table `device_rules` (position, cond JSON: vendor/hostname/os substrings with `|` alternatives, mac prefixes, cidr, type, random; act JSON: type, location_id, tags, group_id, status confirmed/ignored, quarantine never/always, watch; hits/last_hit). `devrules.apply` runs on device creation in `runner.merge` (scan, integrations via merge, DHCP, leases) and `integrations._new_device`, first matching enabled rule by position; stores `devices.data.devrule`; `new_device` event carries `rule` and is suppressed for `ignored`. `quarantine.process` skips `devrule.quarantine == 'never'` and ignores the random-MAC exemption for `always`. Routes `routes_devrules.py` (list/create/update/move/delete, `preview` against the inbox, `apply` to unsorted inbox devices); inbox panel and dialog in scan.js; backup export/import with location/group maps | done (0.58.0) |
| P3.2 | speed tests: internet (Cloudflare, scheduled, history, slow-line hint) and iperf3 to a device | done (0.19.0) |
| P2.16 | live traffic per client (Omada, UniFi stat/sta, MikroTik registrations/Kid Control, OPNsense top talkers, Proxmox guests) in topology, device dialog and overview; illustrated getting-started guide | done (0.18.0), client rates not yet tested on real hardware |
 Phase 3: change history between scans, cable and patch-panel documentation,
Prometheus endpoint, REST API with tokens.

## Planned setup of the data sources

### Proxmox VE 9 (read-only API token)

Run once on any cluster node:

```bash
pveum role add DiktyoRead -privs "VM.Audit,VM.GuestAgent.Audit,Sys.Audit,Datastore.Audit,SDN.Audit"
pveum user add diktyo@pve --comment "díktyo read-only"
pveum acl modify / --users diktyo@pve --roles DiktyoRead
pveum user token add diktyo@pve diktyo --privsep 1
pveum acl modify / --tokens 'diktyo@pve!diktyo' --roles DiktyoRead
```

The token secret is shown once. In díktyo: URL `https://<node>:8006` (second node as fallback), token ID
`diktyo@pve!diktyo`, secret, and confirm the certificate fingerprint. VM addresses need the QEMU guest agent in
the VM. Proxmox VE 8 uses `VM.Monitor` instead of `VM.GuestAgent.Audit`.

### Home Assistant

- díktyo → HA: MQTT with HA discovery via the Mosquitto add-on (own MQTT user `diktyo`). Connectivity sensors per
  selected device, WAN in/out, number of unknown devices, events for "device offline" and "new unknown device";
  a blueprint turns the events into push notifications.
- HA → díktyo: long-lived access token (HA → profile → security). Device and entity registry, device trackers and
  areas; HA names become suggestions, areas become díktyo locations.
