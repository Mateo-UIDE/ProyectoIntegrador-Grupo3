# Guía de construcción – topología final en Packet Tracer

Punto de partida: `PROYECTO2_fase2_original.pkt` (Fase 2). Tiene 2 routers 2911, 2 switches 2960,
4 PC, 1 laptop y 1 impresora, con un enlace serial entre las sedes, rutas estáticas y todo en la VLAN 1.
Esta guía lo lleva a la versión final (VLAN, Router-on-a-Stick, OSPF, EtherChannel, RSTP, NAT, ACL).
Tiempo estimado: entre 60 y 90 minutos.

> Guarde una copia con otro nombre (`PROYECTO_FINAL.pkt`) antes de empezar.

## 1. Equipos que se agregan

| Equipo nuevo | Modelo PT | Sede | Para qué |
|---|---|---|---|
| SW-MATRIZ-ACC2 | 2960-24TT | Matriz | EtherChannel, RSTP, servidores, gestión |
| SW-SUCURSAL-ACC2 | 2960-24TT | Sucursal | EtherChannel, RSTP |
| ISP | 2911 | — | Internet simulado para las dos sedes |
| SW-INTERNET | 2960 o Switch-PT | — | Conecta el servidor de "Internet" |
| WEB-INTERNET | Server-PT | — | 198.51.100.10 (DNS + HTTP) |
| SRV-CHAT | Server-PT | Matriz | 10.10.0.194 – servidor Go (ChatCorp) |
| SRV-AUTH | Server-PT | Matriz | 10.10.0.195 – FastAPI |
| PC-DEV1 | PC-PT | Matriz | VLAN 20, por DHCP |
| PC-GESTION | PC-PT | Matriz | VLAN 99, estática 10.10.0.230/28, gw 10.10.0.225 |
| PC-S3 | PC-PT | Sucursal | VLAN 40, por DHCP |

En los routers R-MATRIZ y R-SUCURSAL ya existen S0/3/1 (HWIC-2T) y G0/1 libres, así que no hace falta agregar módulos.

## 2. Cableado

| Desde | Puerto | Hacia | Puerto | Cable |
|---|---|---|---|---|
| R-MATRIZ | S0/3/1 | R-SUCURSAL | S0/3/1 | Serial **DCE** (empezar en R-MATRIZ) |
| R-MATRIZ | G0/1 | ISP | G0/0 | Cobre directo |
| R-SUCURSAL | G0/1 | ISP | G0/1 | Cobre directo |
| ISP | G0/2 | SW-INTERNET | G0/1 o Fa0/1 | Cobre directo |
| SW-INTERNET | Fa0/2 | WEB-INTERNET | Fa0 | Cobre directo |
| SW-MATRIZ-ACC1 | Fa0/23 | SW-MATRIZ-ACC2 | Fa0/23 | Cruzado |
| SW-MATRIZ-ACC1 | Fa0/24 | SW-MATRIZ-ACC2 | Fa0/24 | Cruzado |
| SW-MATRIZ-ACC1 | G0/2 | SW-MATRIZ-ACC2 | G0/2 | Cruzado |
| SW-MATRIZ-ACC1 | Fa0/4 | PC-DEV1 | Fa0 | Directo |
| SW-MATRIZ-ACC2 | Fa0/1 | SRV-CHAT | Fa0 | Directo |
| SW-MATRIZ-ACC2 | Fa0/2 | SRV-AUTH | Fa0 | Directo |
| SW-MATRIZ-ACC2 | Fa0/3 | PC-GESTION | Fa0 | Directo |
| SW-SUCURSAL-ACC1 | Fa0/23, Fa0/24, G0/2 | SW-SUCURSAL-ACC2 | Fa0/23, Fa0/24, G0/2 | Cruzado |
| SW-SUCURSAL-ACC2 | Fa0/1 | PC-S3 | Fa0 | Directo |

Los cables existentes no se tocan. LAPTOP-S1 (en Fa0/3 de SW-SUCURSAL-ACC1) pasa a la VLAN 50
de invitados: cámbiele el nombre a **LAPTOP-INVITADO**.

## 3. Orden para pegar las configuraciones

1. `07_…` y `05_…` (switches nuevos), después `04_…` y `06_…` (switches existentes).
2. `03_ISP.txt`
3. `01_R-MATRIZ.txt` y `02_R-SUCURSAL.txt`
4. Equipos finales:
   - SRV-CHAT: 10.10.0.194 / 255.255.255.224, gw 10.10.0.193, DNS 198.51.100.10. Services → HTTP y HTTPS en ON; en `index.html` escriba "ChatCorp – servidor Go (simulado)".
   - SRV-AUTH: 10.10.0.195 / 255.255.255.224, gw 10.10.0.193. Services → SYSLOG en ON: recibe los registros de routers y switches.
   - PC-GESTION: 10.10.0.230 / 255.255.255.240, gw 10.10.0.225.
   - El resto de PC y la laptop: IP Configuration → **DHCP**.
   - WEB-INTERNET: 198.51.100.10 /24, gw 198.51.100.1, DNS ON (A: `www.internet.ec` → 198.51.100.10).

En los routers la consola pide usuario y clave (`login local`); use las credenciales que ya tenían en la Fase 2.
Los switches nuevos reciben esas mismas credenciales ya cifradas (`secret 5`), así que en el repositorio no
hay ninguna contraseña en texto plano. **Antes de pegar `01_` y `02_`, cambie `CambiarOspf26`** (clave de
autenticación OSPF) por una propia; debe ser igual en los dos routers.
Si un comando da error de "% Invalid input", revise que esté en el modo correcto.

## 4. Verificación (capturas para el informe)

| # | Comando / acción | Resultado esperado | Requisito |
|---|---|---|---|
| V1 | `show vlan brief` (los 4 switches) | VLAN 10/20/30/99 (Matriz), 40/50/99 (Sucursal), puertos asignados | RF-NET-02 |
| V2 | `show interfaces trunk` | G0/1, G0/2 y Po1 en trunk, nativa 999, VLAN permitidas | RF-NET-02 |
| V3 | `show etherchannel summary` | `Po1(SU)` con Fa0/23(P) y Fa0/24(P), protocolo LACP | RF-NET-04 |
| V4 | `show spanning-tree vlan 10` (ACC1 y ACC2) | ACC1 "This bridge is the root", modo **rstp**; en ACC2 uno de los dos enlaces queda Altn/BLK | RF-NET-04 |
| V5 | `show ip ospf neighbor` | Vecino 2.2.2.2 / 1.1.1.1 en **FULL** por S0/3/0 y S0/3/1 | RF-NET-03 |
| V6 | `show ip route ospf` | Rutas `O` hacia las redes de la otra sede y `O*E2 0.0.0.0/0` | RF-NET-03 |
| V7 | `show ip dhcp binding` | PCs de VLAN 10, 20, 40 y 50 con IP del pool correcto | DHCP |
| V8 | `show ip nat translations` (después de un ping a 198.51.100.10) | Traducciones 10.10.x.x → 203.0.113.2 / .6 | NAT |
| V9 | `show access-lists` | Contadores de coincidencias que suben con las pruebas | RF-SEC-03 |
| V10 | `show ip ospf interface s0/3/0` | "Message digest authentication enabled" | RF-NET-03, seguridad |
| V11 | `show ntp status` y `show clock` | "Clock is synchronized" y hora de Ecuador (ECT) | Trazabilidad |
| V12 | `show logging` (router) y Services → SYSLOG en SRV-AUTH | Mensajes con fecha y hora; llegan al servidor | Auditoría |
| V13 | `show ip dhcp snooping` (switches) | Snooping activo en las VLAN de usuarios; puertos hacia el router en *trusted* | Seguridad L2 |

## 5. Pruebas de conectividad y políticas

| ID | Origen | Destino | Acción | Esperado |
|---|---|---|---|---|
| PR-01 | PC-M1 (V10) | 10.10.0.1 | ping | Responde (gateway) |
| PR-02 | PC-M1 (V10) | PC-DEV1 (V20) | ping | Responde (inter-VLAN) |
| PR-03 | PC-M1 (Matriz) | PC-S1 (Sucursal) | ping + `tracert` | Responde; tracert pasa por 10.10.255.2 (OSPF) |
| PR-04 | PC-S1 (V40) | SRV-CHAT | navegador `https://10.10.0.194` | Página ChatCorp (permitido) |
| PR-05 | LAPTOP-INVITADO (V50) | SRV-CHAT | ping y navegador | **Bloqueado** (INVITADOS-ENTRADA) |
| PR-06 | LAPTOP-INVITADO (V50) | www.internet.ec | navegador | Responde (solo Internet) |
| PR-07 | PC-DEV1 (V20) | SW-MATRIZ-ACC1 10.10.0.226 | `ssh -l admin` | **Bloqueado** (GESTION-ENTRADA) |
| PR-08 | PC-M1 (V10, TI) | SW-MATRIZ-ACC1 10.10.0.226 | `ssh -l admin` | Permitido |
| PR-09 | PC-S1 | 198.51.100.10 | ping | Responde (NAT por la Sucursal) |
| PR-10 | — | R-MATRIZ `int s0/3/0` → `shutdown` | ping continuo `ping -t` PC-M1 → PC-S1 | Se pierden 1 o 2 paquetes; OSPF pasa a S0/3/1 (`show ip route`: vía 10.10.255.6) |
| PR-11 | — | SW-MATRIZ-ACC1 `int fa0/23` → `shutdown` | ping continuo a SRV-CHAT | Sin cortes: Po1 sigue con Fa0/24 |
| PR-12 | — | SW-MATRIZ-ACC2 `int po1` → `shutdown` | ping continuo a SRV-CHAT | RSTP pasa G0/2 a Forwarding en segundos |
| PR-13 | — | R-MATRIZ `int g0/1` → `shutdown` | PC-M1 ping 198.51.100.10 | Sigue funcionando: sale a Internet por la Sucursal (default OSPF) |
| PR-14 | Un PC con servicio DHCP propio conectado a Fa0/4 de SW-MATRIZ-ACC1 | — | PC-DEV1: `ipconfig /renew` | Recibe IP del router, nunca del PC intruso (DHCP snooping) |
| PR-15 | — | En R-SUCURSAL cambiar la clave OSPF de S0/3/0 | `show ip ospf neighbor` | La vecindad por ese enlace cae: sin la clave correcta no hay intercambio de rutas |

Al terminar cada prueba de falla, vuelva a activar la interfaz con `no shutdown`.

## 6. Limitaciones de Packet Tracer

- PT no ejecuta OpenWrt ni el código real. Los routers 2911 representan a las Raspberry Pi (ver `../openwrt/`)
  y los Server-PT representan a los servidores Go y FastAPI (puerto 443 en lugar de 9443 y 8443).
- La regla "solo el servidor Go puede hablar con FastAPI (8443)" no se puede aplicar en el router, porque
  ambos servidores están en la misma VLAN y ese tráfico no pasa por él. Se aplica en el firewall de
  cada servidor (ver `../openwrt/README.md`, sección "Firewall del host FastAPI").
