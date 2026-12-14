# 2. Redes

**Qué se evalúa:** infraestructura de dos sedes (Matriz Quito y Sucursal Sangolquí) sobre la que funciona ChatCorp.

## Dónde está cada cosa
| Tema | Ubicación |
|---|---|
| Plan de direccionamiento VLSM (10.10.0.0/16) | `network/addressing/plan_vlsm.md` |
| Topología (diagrama) | `network/diagrams/topologia.png` (fuente `topologia.dot`) |
| Configuración de routers y switches (VLAN, Router-on-a-Stick, OSPF con MD5, EtherChannel, RSTP, DHCP, NAT, ACL) | `network/packet-tracer/01_…07_*.txt` |
| Guía paso a paso y pruebas de verificación (V1–V13, PR-01–PR-15) | `network/packet-tracer/00_GUIA_CONSTRUCCION.md` |
| Archivo Packet Tracer de partida (fase 2) | `network/packet-tracer/PROYECTO2_fase2_original.pkt` |
| Configuraciones originales (antes de los cambios) | `network/configs-originales/` |
| Implementación física en Raspberry Pi con OpenWrt + FRR | `network/openwrt/` |

## Pendientes
- [ ] Guardar la topología final terminada como `network/packet-tracer/PROYECTO_FINAL.pkt`.
- [ ] Subir el informe final a `docs/informes/Redes_Informe_Final.pdf`.
- [ ] Capturas de `show vlan brief`, `show etherchannel summary`, `show ip ospf neighbor` en `docs/evidencias/`.
