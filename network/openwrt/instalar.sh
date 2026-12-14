#!/bin/sh
# Instala la configuración en una Raspberry Pi con OpenWrt recién instalado.
# Uso (desde un PC conectado al puerto eth0 de la Pi, IP inicial 192.168.1.1):
#   scp -r matriz root@192.168.1.1:/tmp/sede && scp instalar.sh root@192.168.1.1:/tmp/
#   ssh root@192.168.1.1 'sh /tmp/instalar.sh /tmp/sede'
# Requiere Internet en la Pi para opkg (puede conectarla temporalmente por Wi-Fi).
set -e
ORIGEN="${1:?Indique la carpeta de la sede (matriz o sucursal)}"

echo "[1/5] Paquetes: FRR (OSPF), driver USB-Ethernet y herramientas"
opkg update
opkg install frr frr-zebra frr-ospfd frr-vtysh frr-watchfrr \
  kmod-usb-net-rtl8152 kmod-usb-net-asix-ax88179 kmod-usb-net-cdc-ether \
  tcpdump-mini ip-full || true

echo "[2/5] Respaldo de la configuración actual en /root/respaldo-$(date +%Y%m%d%H%M)"
mkdir -p /root/respaldo
sysupgrade -b "/root/respaldo/config-$(date +%Y%m%d%H%M).tar.gz"

echo "[3/5] Copiando configuración"
cp "$ORIGEN/etc/config/network"  /etc/config/network
cp "$ORIGEN/etc/config/firewall" /etc/config/firewall
cp "$ORIGEN/etc/config/dhcp"     /etc/config/dhcp
[ -f "$ORIGEN/etc/config/wireless" ] && cp "$ORIGEN/etc/config/wireless" /etc/config/wireless
mkdir -p /etc/frr
cp "$ORIGEN/etc/frr/frr.conf" /etc/frr/frr.conf
sed -i 's/^ospfd=no/ospfd=yes/; s/^zebra=no/zebra=yes/' /etc/frr/daemons

echo "[4/5] Reenvío IP y servicios"
uci set system.@system[0].hostname="pi-$(basename "$ORIGEN")"
uci set system.@system[0].zonename='America/Guayaquil'
uci set system.@system[0].timezone='<-05>5'
uci set system.@system[0].log_ip='10.10.0.195'      # syslog hacia SRV-AUTH
uci set system.ntp.enabled='1'                      # hora por NTP (registros con fecha correcta)
uci commit system

# SSH y LuCI sin contraseña son el error más común al dejar un router en producción
if grep -q '^root::' /etc/shadow || grep -q '^root:\*:' /etc/shadow; then
  echo "ATENCIÓN: root no tiene contraseña. Defínala ahora:"; passwd root
fi
/etc/init.d/frr enable

echo "[5/5] Reiniciando (la IP 192.168.1.1 deja de existir; use la de la VLAN de gestión)"
sync
reboot
