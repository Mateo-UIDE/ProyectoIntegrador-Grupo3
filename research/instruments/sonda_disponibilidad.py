"""Sonda de disponibilidad (RNF-02): consulta cada segundo los dos servicios y registra
si respondieron correctamente y en cuánto tiempo.

Uso (en la defensa, desde un PC de la Sucursal):
    python3 sonda_disponibilidad.py --chat https://10.10.0.194:9443 --auth https://10.10.0.195:8443 \
        --ca ../../certs/ca.crt --minutos 10 --escenario sucursal-a-matriz
"""
import argparse
import csv
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import sys

# La consola de Windows usa cp1252 por defecto: sin esto, imprimir ✔, ✘ o → produce UnicodeEncodeError.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")


ap = argparse.ArgumentParser()
ap.add_argument("--chat", default="https://localhost:9443")
ap.add_argument("--auth", default="https://localhost:8443")
ap.add_argument("--ca", default=str(Path(__file__).resolve().parents[2] / "certs/ca.crt"))
ap.add_argument("--minutos", type=float, default=3)
ap.add_argument("--escenario", default="local-laboratorio")
ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "data/disponibilidad.csv"))
a = ap.parse_args()

nuevo = not Path(a.out).exists()
with open(a.out, "a", newline="") as f, httpx.Client(verify=a.ca, timeout=3) as c:
    w = csv.writer(f)
    if nuevo:
        w.writerow(["timestamp", "escenario", "servicio", "disponible", "estado", "latencia_ms"])
    fin = time.time() + a.minutos * 60
    while time.time() < fin:
        ciclo = time.time()
        for nombre, url in (("chat-go", a.chat + "/health"), ("auth-fastapi", a.auth + "/health")):
            t0 = time.perf_counter()
            try:
                r = c.get(url)
                ok, st = int(r.status_code == 200), r.status_code
            except httpx.HTTPError:
                ok, st = 0, 0
            w.writerow([datetime.now(timezone.utc).isoformat(), a.escenario, nombre, ok, st,
                        f"{(time.perf_counter() - t0) * 1000:.3f}"])
        f.flush()
        time.sleep(max(0, 1 - (time.time() - ciclo)))
print("Sonda finalizada →", a.out)
