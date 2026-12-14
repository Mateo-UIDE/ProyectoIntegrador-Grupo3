# 4. Probabilidad y Estadística

**Qué se evalúa:** investigación cuantitativa sobre el rendimiento y la disponibilidad de ChatCorp.

## Dónde está cada cosa
| Parte | Ubicación |
|---|---|
| Problema, objetivos, hipótesis H1–H5, variables | `research/README.md` |
| Instrumento 1: mediciones automáticas (cliente Go `-bench`) | `app-go/cmd/client/main.go`, `research/instruments/sonda_disponibilidad.py` |
| Instrumento 2: encuesta SUS y privacidad | `research/instruments/encuesta_usabilidad_privacidad.md` |
| Datos (2 480 peticiones, 360 sondeos) | `research/data/` |
| Script de análisis (Shapiro-Wilk, Wilcoxon, Kruskal-Wallis, Mann-Whitney, bootstrap) | `research/analysis/analisis.py` |
| Tablas y figuras | `research/analysis/resultados/` |
| Seudonimización de datos | `research/instruments/seudonimizar.py` |

## Resultados principales
- Enviar y leer: p95 de 7,1 ms y 1,8 ms, muy por debajo del umbral de 300 ms (H1, se rechaza H0).
- La concurrencia sí afecta el tiempo de envío (Kruskal-Wallis p < 0,001; ε² ≈ 0,10).
- Login: p95 ≈ 1,8 s con 20 usuarios simultáneos; no cumple el umbral de 1 s (costo de Argon2id).

Regenerar todo: `python research/analysis/analisis.py`

## Pendientes
- [ ] Aplicar la encuesta SUS y guardar `research/data/encuesta_sus.csv` (H5).
- [ ] Repetir mediciones entre sedes (H4).
- [ ] Subir el informe final a `docs/informes/Estadistica_Informe_Final.pdf`.
