# Guion de la defensa y demostración (Fase 7) – unos 20 minutos

Reparto: cada integrante presenta su componente **y** responde preguntas de otro (participación equilibrada).

| Min | Quién | Qué mostrar |
|---|---|---|
| 0–2 | Anthony | Problema (WhatsApp, trazabilidad entre Quito y Sangolquí), solución y arquitectura (diagrama del README) |
| 2–6 | Anthony | Red: topología, `show vlan brief`, `show etherchannel summary`, `show spanning-tree`, `show ip ospf neighbor`, `show ip route`. Prueba PR-10: apagar S0/3/0 y ver cómo OSPF conmuta |
| 6–9 | Edison | OpenWrt en la Pi: `ip -br addr`, `vtysh -c "show ip ospf neighbor"`, NAT. DHCP: un PC de la Sucursal recibe IP |
| 9–13 | Mateo | Seguridad en vivo: login fallido genérico, registro con `"rol":"admin"` ignorado, usuario estándar → 403, logout → token inválido, XSS mostrado como texto, `SELECT` de hashes Argon2id, mensajes cifrados en `mensajes.jsonl` |
| 13–16 | Edison | App entre sedes: PC de la Sucursal (VLAN 40) chatea con PC de la Matriz; chat privado; el administrador NO puede leerlo; invitado (VLAN 50) no llega al servidor |
| 16–18 | Mateo | Estadística: Tabla 1, Figuras 2 y 3, hipótesis H1–H3 y el hallazgo del login con concurrencia |
| 18–20 | Todos | Impacto socio-tecnológico (LOPDP, privacidad por diseño, accesibilidad), limitaciones y trabajo futuro |

## Detalles para mostrar en 1 minuto (diferencian el proyecto)
1. En el registro, escribir `Ana@Empresa.com` → el sistema explica que use su usuario, no su correo.
2. Escribir `Password123` → "demasiado común"; ver cómo se marcan los requisitos mientras se escribe; activar Bloq Mayús → aviso.
3. Intentar abrir un chat privado con `fantasma.x` desde la consola → 404: nadie puede escribir a cuentas que todavía no existen.
4. Pegar un texto de 1 005 caracteres → contador en rojo y botón desactivado.
5. Como admin, intentar quitarse el propio rol → no se permite (siempre queda un administrador).

## Comandos preparados
```bash
# Pruebas automáticas en vivo (≈ 10 s)
python tests/pruebas_integracion.py --chat https://10.10.0.194:9443 --auth https://10.10.0.195:8443
# Mensajes cifrados en disco
head -2 app-go/data/mensajes.jsonl
# Hashes
sqlite3 auth-service/usuarios.db "SELECT username, substr(password_hash,1,40) FROM usuarios;"
# Caída controlada de FastAPI: detenerlo y recargar el chat → 503 con mensaje claro; volver a iniciarlo → se recupera
```

## Preguntas probables
- **¿Por qué el login tarda más que enviar un mensaje?** Argon2id (64 MiB, 3 iteraciones) es lento a propósito para frenar los ataques de fuerza bruta. Con 20 inicios de sesión simultáneos el p95 llegó a ~1,8 s en un servidor de 2 núcleos. Se resuelve con más núcleos o workers.
- **¿Por qué AES en los mensajes y hash en las contraseñas?** El mensaje hay que poder leerlo de nuevo (reversible). La contraseña nunca, solo compararla (irreversible).
- **¿Qué pasa si se cae FastAPI?** Go falla en modo cerrado: 503, nadie entra sin validar. Las sesiones ya validadas siguen hasta 10 s (caché).
- **¿Por qué el admin no puede leer chats privados?** Privacidad por diseño (Fase 2: "no puede suplantar ni acceder a chats privados") y LOPDP: el principio de minimización.
- **¿Por qué pruebas no paramétricas?** Los tiempos no son normales (Shapiro-Wilk p < 0,001, asimetría ≈ 6,6).
- **¿Por qué rapid-pvst y no PVST?** RSTP (802.1w) converge en segundos y no en 30–50 s.
- **¿Para qué la VLAN nativa 999?** Evita el VLAN hopping por doble etiqueta: la nativa no transporta usuarios.
