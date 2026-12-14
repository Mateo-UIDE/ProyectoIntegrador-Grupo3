"""Seudonimiza las métricas del servidor antes de publicarlas o adjuntarlas al informe.

El servidor registra usuario, sede e IP de cada petición (necesario para operar y auditar).
Para el análisis estadístico basta con la sede: el usuario se reemplaza por "usuario_01",
"usuario_02"… y la IP por su red (/24), siguiendo el principio de minimización de la LOPDP.

Uso:  python3 research/instruments/seudonimizar.py app-go/data/metricas_servidor.csv research/data/metricas_servidor.csv
"""
import csv
import ipaddress
import sys

# La consola de Windows usa cp1252 por defecto: sin esto, imprimir ✔, ✘ o → produce UnicodeEncodeError.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")


origen, destino = sys.argv[1], sys.argv[2]
with open(origen, newline="", encoding="utf-8") as f:
    filas = list(csv.DictReader(f))
seudonimos: dict[str, str] = {}
for fila in filas:
    u = fila.get("usuario", "")
    if u:
        seudonimos.setdefault(u, f"usuario_{len(seudonimos) + 1:02d}")
        fila["usuario"] = seudonimos[u]
    try:
        fila["ip_cliente"] = str(ipaddress.ip_network(fila["ip_cliente"] + "/24", strict=False))
    except ValueError:
        fila["ip_cliente"] = "desconocida"
with open(destino, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
    w.writeheader()
    w.writerows(filas)
print(f"{len(filas)} filas, {len(seudonimos)} usuarios seudonimizados → {destino}")
