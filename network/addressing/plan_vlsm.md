# Plan de direccionamiento VLSM final – bloque 10.10.0.0/16

Diseño jerárquico: un /23 por sede (10.10.0.0/23 Matriz y 10.10.2.0/23 Sucursal). Así cada sede puede
resumirse en una sola ruta si en el futuro se usa OSPF multiárea (`area range`). Los enlaces punto a punto
usan 10.10.255.0/24.

| Sede | VLAN | Nombre | Red | Máscara | Gateway | Rango útil | Hosts | Asignación |
|---|---|---|---|---|---|---|---|---|
| Matriz | 10 | ADMINISTRACION | 10.10.0.0/25 | 255.255.255.128 | 10.10.0.1 | .2 – .126 | 126 | DHCP (.11–.126); .2–.10 reservadas (IMP-M1 = .5) |
| Matriz | 20 | DESARROLLO | 10.10.0.128/26 | 255.255.255.192 | 10.10.0.129 | .130 – .190 | 62 | DHCP (.139–.190) |
| Matriz | 30 | SERVIDORES | 10.10.0.192/27 | 255.255.255.224 | 10.10.0.193 | .194 – .222 | 30 | Estática: Go .194, FastAPI .195 |
| Matriz | 99 | GESTION | 10.10.0.224/28 | 255.255.255.240 | 10.10.0.225 | .226 – .238 | 14 | Estática: ACC1 .226, ACC2 .227, PC-GESTION .230 |
| Matriz | — | Reserva | 10.10.0.240/28, 10.10.1.0/24 | | | | | Crecimiento (RNF-06) |
| Sucursal | 40 | OPERACIONES | 10.10.2.0/25 | 255.255.255.128 | 10.10.2.1 | .2 – .126 | 126 | DHCP (.11–.126) |
| Sucursal | 50 | INVITADOS | 10.10.2.128/26 | 255.255.255.192 | 10.10.2.129 | .130 – .190 | 62 | DHCP (.139–.190), solo Internet |
| Sucursal | 99 | GESTION | 10.10.2.192/28 | 255.255.255.240 | 10.10.2.193 | .194 – .206 | 14 | Estática: ACC1 .194, ACC2 .195 |
| Sucursal | — | Reserva | 10.10.2.208/28, 10.10.3.0/24 | | | | | Crecimiento |
| WAN | — | Principal (S0/3/0) | 10.10.255.0/30 | 255.255.255.252 | — | .1 Matriz / .2 Sucursal | 2 | Costo OSPF 10 |
| WAN | — | Respaldo (S0/3/1) | 10.10.255.4/30 | 255.255.255.252 | — | .5 Matriz / .6 Sucursal | 2 | Costo OSPF 100 |
| Internet | — | ISP–Matriz | 203.0.113.0/30 | 255.255.255.252 | 203.0.113.1 | .2 Matriz | 2 | NAT (PAT) |
| Internet | — | ISP–Sucursal | 203.0.113.4/30 | 255.255.255.252 | 203.0.113.5 | .6 Sucursal | 2 | NAT (PAT) |
| Internet | — | "Internet" simulado | 198.51.100.0/24 | | 198.51.100.1 | WEB-INTERNET .10 | | Solo simulación |

VLAN 999 (NATIVA-SIN-USO): VLAN nativa de todos los trunks, sin puertos de acceso (evita el VLAN hopping).
VLAN 1: sin IP y apagada.

## Matriz de conectividad y políticas (firewall)

| Origen \ Destino | Admin V10 | Desarrollo V20 | Servidores V30 | Gestión V99 | Operaciones V40 | Invitados V50 | Internet |
|---|---|---|---|---|---|---|---|
| **Admin V10** | ✔ | ✔ | Solo 9443/9080 (+ICMP) | SSH + ICMP | ✔ | ✘ (aislada) | ✔ NAT |
| **Desarrollo V20** | ✔ | ✔ | Solo 9443/9080 (+ICMP) | ✘ | ✔ | ✘ (aislada) | ✔ NAT |
| **Servidores V30** | respuestas | respuestas | ✔ (Go→FastAPI 8443, firewall del host) | respuestas | respuestas | ✘ (aislada) | ✔ NAT |
| **Gestión V99** | ✔ | ✔ | SSH 22 + ICMP | ✔ | ✔ | ✘ (aislada) | ✔ NAT |
| **Operaciones V40** | ✔ | ✔ | Solo 9443/9080 (+ICMP) | ✘ | ✔ | ✘ (aislada) | ✔ NAT |
| **Invitados V50** | ✘ | ✘ | ✘ | ✘ | ✘ | ✔ | ✔ NAT |

La VLAN de invitados queda aislada en los dos sentidos: la ACL INVITADOS-ENTRADA descarta todo lo que sale de ella hacia 10.10.0.0/16, incluidas las respuestas.
