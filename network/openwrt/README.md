# Despliegue físico con Raspberry Pi + OpenWrt

Cada sede usa una Raspberry Pi 4 con OpenWrt como router de borde. Cumple el mismo papel que el 2911
de Packet Tracer: Router-on-a-Stick, OSPF, DHCP, NAT y firewall. Los switches del laboratorio
(Cisco 2960 o equivalentes) usan **las mismas configuraciones** de `../packet-tracer/04…07`.

```
            ┌──────────── Internet del laboratorio (Wi-Fi) ────────────┐
            │ wlan0 (wan, NAT)                                         │ wlan0 (wan, NAT)
      ┌─────┴──────┐  eth1 10.10.255.1/30   eth1 10.10.255.2/30 ┌──────┴──────┐
      │ pi-matriz  │────────────── OSPF área 0 ──────────────────│ pi-sucursal │
      └─────┬──────┘                                             └──────┬──────┘
       eth0 │ trunk 802.1Q (10,20,30,99)                 trunk (40,50,99) │ eth0
   SW-MATRIZ-ACC1 ══Po1 (LACP)══ SW-MATRIZ-ACC2        SW-SUCURSAL-ACC1 ══Po1══ ACC2
        │ (G0/2 redundante, RSTP)    │ VLAN 30                │                   │
     PCs V10/V20            SRV-CHAT .194 / SRV-AUTH .195   PCs V40, invitados V50
```

## Material

| Por sede | Para qué |
|---|---|
| Raspberry Pi 4 (2 GB o más) + microSD de 8 GB o más + fuente de 3 A | Router |
| Adaptador USB 3.0 a Gigabit Ethernet (chip RTL8153 o AX88179) | `eth1`, enlace entre sedes |
| 2 switches gestionables (o 1, si no hay EtherChannel físico) | Acceso |
| 1 PC/laptop o Raspberry como servidor (solo en la Matriz) | Go + FastAPI en la VLAN 30 |

## Pasos

1. **Instalar OpenWrt**: descargue la imagen `bcm27xx/bcm2711` (*factory, ext4*) desde
   firmware-selector.openwrt.org y grábela con Raspberry Pi Imager o balenaEtcher.
2. **Primer acceso**: conecte un PC al puerto eth0 de la Pi (IP inicial 192.168.1.1, `ssh root@192.168.1.1`)
   y defina una contraseña con `passwd`.
3. **Internet temporal** para `opkg`: configure `wireless` (SSID y clave del laboratorio) o use LuCI.
4. **Instalar la configuración**:
   ```sh
   scp -r matriz instalar.sh root@192.168.1.1:/tmp/
   ssh root@192.168.1.1 'sh /tmp/instalar.sh /tmp/matriz'
   ```
   En la Sucursal haga lo mismo con la carpeta `sucursal`.
5. **Cablear**: eth0 de la Pi → G0/1 del switch ACC1 (trunk). eth1 de la Pi Matriz → eth1 de la Pi
   Sucursal (directo; los adaptadores Gigabit hacen auto-MDIX).
6. Después del reinicio, administre la Pi desde un PC de la VLAN 10 (10.10.0.1) o de la VLAN 99 (10.10.0.225).
7. Cambie `CambiarOspf26` en `/etc/frr/frr.conf` de las dos Pi (y en los routers de PT) por la misma clave propia.

## Verificación (evidencias)

| Qué | Comando en la Pi | Esperado |
|---|---|---|
| Subinterfaces 802.1Q | `ip -d link show eth0.10` | `vlan protocol 802.1Q id 10` |
| Direcciones | `ip -br addr` | Una IP por VLAN, como en el plan VLSM |
| OSPF vecino | `vtysh -c "show ip ospf neighbor"` | 2.2.2.2 (o 1.1.1.1) en estado `Full` |
| Rutas OSPF | `vtysh -c "show ip route ospf"` | `O>*` hacia las redes de la otra sede y la ruta por defecto |
| DHCP | `cat /tmp/dhcp.leases` | Clientes de cada VLAN |
| NAT | `nft list chain inet fw4 srcnat` | Reglas `masquerade` en la zona wan |
| Firewall | `nft list ruleset \| less` y `logread -e fw4` | Reglas por zona; rechazos registrados |
| Conmutación | `ping -c 50 10.10.2.1` mientras desconecta y conecta eth1 | Pérdida mientras el enlace está caído y recuperación tras `dead-interval` (20 s) |
| Autenticación OSPF | `vtysh -c "show ip ospf interface eth1"` | "Message digest authentication enabled" |
| Hora | `date` y `logread \| head` | Hora de Ecuador; registros con fecha correcta |

Las pruebas PR-01 a PR-13 de `../packet-tracer/00_GUIA_CONSTRUCCION.md` se repiten igual. En lugar de
`https://10.10.0.194` (puerto 443 de PT), se usa la aplicación real en `https://10.10.0.194:9443`.

## Equivalencias Cisco → OpenWrt

| Cisco IOS (Packet Tracer) | OpenWrt |
|---|---|
| `interface g0/0.10` + `encapsulation dot1Q 10` | `config device` de tipo `8021q` (`eth0.10`) + `config interface` |
| `ip dhcp pool` / `excluded-address` | `config dhcp` (dnsmasq) con `start`/`limit`; `config host` para reservas |
| `router ospf 1` | FRRouting (`/etc/frr/frr.conf`), sintaxis casi idéntica |
| `ip nat inside source list 1 interface … overload` | `option masq '1'` en la zona `wan` |
| ACL extendidas por subinterfaz | Zonas de firewall4 (nftables) + `config rule` |
| `ip route 0.0.0.0 0.0.0.0` | Ruta por defecto aprendida por DHCP en `wan` |
| Enlace serial HDLC | Enlace Ethernet `eth1` (misma subred 10.10.255.0/30) |

## Firewall del host FastAPI (regla que el router no puede aplicar)

El servidor Go (10.10.0.194) y FastAPI (10.10.0.195) están en la misma VLAN, así que el tráfico
entre ellos no pasa por el router. En el host de FastAPI (Ubuntu o Raspberry Pi OS):

```sh
sudo ufw default deny incoming
sudo ufw allow from 10.10.0.194 to any port 8443 proto tcp   # solo el servidor Go
sudo ufw allow from 10.10.0.224/28 to any port 22 proto tcp  # SSH solo desde gestión
sudo ufw enable
```

En el host del servidor Go:

```sh
sudo ufw default deny incoming
sudo ufw allow 9443/tcp && sudo ufw allow 9080/tcp
sudo ufw allow from 10.10.0.224/28 to any port 22 proto tcp
sudo ufw enable
```

Si los dos servicios corren en **una sola máquina** (10.10.0.194), FastAPI escucha solo en
127.0.0.1 (`AUTH_HOST=127.0.0.1`) y no hace falta la regla de 8443.
