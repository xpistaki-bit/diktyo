"""Treiber für Integrationen. Jeder Treiber hat NAME, FIELDS, DEFAULT_INTERVAL, test(conf) und poll(conf, state)."""
from .. import mqtt
from . import asuswrt, controller, edgeos, esxi, netgear, nut, onvif, printer, srm, xcpng, pfsense, speedport, tplink, vodafone, devolo, dhcpleases, dnsfilter, nas, ntopng, overlay, radio, docker, fritzbox, homeassistant, mikrotik, omada, openwrt, opnsense, proxmox, shelly, snmp, unifi

DRIVERS = {"fritzbox": fritzbox, "snmp": snmp, "asuswrt": asuswrt, "proxmox": proxmox, "homeassistant": homeassistant,
           "omada": omada, "unifi": unifi, "mikrotik": mikrotik, "opnsense": opnsense, "docker": docker, "shelly": shelly,
           "dnsfilter": dnsfilter, "devolo": devolo, "openwrt": openwrt, "dhcpleases": dhcpleases, "nas": nas, "radio": radio, "overlay": overlay, "ntopng": ntopng,
           "netgear": netgear, "pfsense": pfsense, "speedport": speedport, "vodafone": vodafone, "tplink": tplink, "onvif": onvif, "printer": printer, "edgeos": edgeos, "srm": srm, "esxi": esxi, "xcpng": xcpng, "nut": nut}
ERRORS = (fritzbox.DriverError, snmp.DriverError, asuswrt.DriverError, proxmox.DriverError, homeassistant.DriverError, controller.DriverError, devolo.DriverError, mqtt.MQTTError)


def schema():
    return [dict(key=k, name=m.NAME, fields=m.FIELDS, interval=m.DEFAULT_INTERVAL, diagnose=hasattr(m, "diagnose")) for k, m in DRIVERS.items()]
