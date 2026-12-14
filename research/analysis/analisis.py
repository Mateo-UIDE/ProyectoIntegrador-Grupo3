"""Análisis estadístico de ChatCorp (Probabilidad y Estadística).

Entradas (research/data/):
  mediciones_rendimiento.csv  – generado por app-go/cmd/client en modo -bench
  disponibilidad.csv          – generado por research/instruments/sonda_disponibilidad.py
  encuesta_sus.csv            – (opcional) respuestas reales de la encuesta SUS + privacidad

Salidas (research/analysis/resultados/): tablas CSV y Markdown, figuras PNG y resumen.json.

Uso:  python3 research/analysis/analisis.py
"""
import json
import math
from pathlib import Path

import matplotlib
import sys

# La consola de Windows usa cp1252 por defecto: sin esto, imprimir ✔, ✘ o → produce UnicodeEncodeError.
for _flujo in (sys.stdout, sys.stderr):
    if hasattr(_flujo, "reconfigure"):
        _flujo.reconfigure(encoding="utf-8", errors="replace")

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

BASE = Path(__file__).resolve().parents[1]
DATOS = BASE / "data"
OUT = BASE / "analysis" / "resultados"
OUT.mkdir(parents=True, exist_ok=True)

UMBRAL_MENSAJERIA_MS = 300   # RNF-01: p95 de enviar/leer por debajo de 300 ms
UMBRAL_LOGIN_MS = 1000       # RNF-01: p95 del login por debajo de 1 s
UMBRAL_DISPONIBILIDAD = 0.99 # RNF-02
RNG = np.random.default_rng(2026)

# Paleta categórica validada (orden fijo, nunca cíclico) y tintas de texto.
COLOR = {"health": "#257de0", "enviar": "#f47230", "leer": "#00b894", "login": "#f2a600"}
NOMBRE = {"health": "Health (red)", "enviar": "Enviar mensaje", "leer": "Leer mensajes", "login": "Login (Argon2id)"}
TINTA, TINTA2 = "#191919", "#666666"
plt.rcParams.update({
    "figure.dpi": 150, "font.size": 9, "axes.edgecolor": "#c8c8c8", "axes.labelcolor": TINTA2,
    "xtick.color": TINTA2, "ytick.color": TINTA2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#ececec", "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.titlesize": 10, "axes.titlecolor": TINTA, "legend.frameon": False,
})
ORDEN_OPS = ["health", "enviar", "leer", "login"]
resumen: dict = {}


def p95(x):
    return float(np.percentile(x, 95))


def ic_media(x, conf=0.95):
    x = np.asarray(x)
    m, se = x.mean(), stats.sem(x)
    h = se * stats.t.ppf((1 + conf) / 2, len(x) - 1)
    return float(m - h), float(m + h)


def ic_bootstrap_p95(x, b=5000):
    x = np.asarray(x)
    muestras = RNG.choice(x, size=(b, len(x)), replace=True)
    est = np.percentile(muestras, 95, axis=1)
    return float(np.percentile(est, 2.5)), float(np.percentile(est, 97.5))


def wilson(exitos, n, conf=0.95):
    z = stats.norm.ppf((1 + conf) / 2)
    p = exitos / n
    den = 1 + z ** 2 / n
    c = (p + z ** 2 / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / den
    return max(0.0, c - h), min(1.0, c + h)


def guardar_tabla(df: pd.DataFrame, nombre: str, titulo: str):
    df.to_csv(OUT / f"{nombre}.csv", index=False)
    with open(OUT / f"{nombre}.md", "w", encoding="utf-8") as f:
        f.write(f"**{titulo}**\n\n" + df.to_markdown(index=False, floatfmt=".2f") + "\n")


def descriptivos(g: pd.Series) -> dict:
    x = g.to_numpy()
    q1, q3 = np.percentile(x, [25, 75])
    return {"n": len(x), "media": x.mean(), "mediana": np.median(x), "desv_est": x.std(ddof=1),
            "cv_%": 100 * x.std(ddof=1) / x.mean(), "min": x.min(), "q1": q1, "q3": q3,
            "p95": p95(x), "max": x.max(), "asimetria": stats.skew(x)}


# =============================================================== 1. Rendimiento
df = pd.read_csv(DATOS / "mediciones_rendimiento.csv")
n_bruto = len(df)
df = df.dropna(subset=["latencia_ms"])
df = df[df["latencia_ms"] >= 0]
fallidas = df[df["exito"] == 0]
ok = df[df["exito"] == 1].copy()
resumen["depuracion"] = {"registros_brutos": n_bruto, "registros_validos": len(df),
                         "peticiones_fallidas": len(fallidas), "registros_analizados": len(ok),
                         "escenarios": sorted(df["escenario"].unique().tolist()),
                         "niveles_concurrencia": sorted(int(c) for c in df["concurrencia"].unique())}

# Tasa de error (proporción con IC de Wilson)
tasa = []
for op in ORDEN_OPS:
    sub = df[df["operacion"] == op]
    f = int((sub["exito"] == 0).sum())
    lo, hi = wilson(f, len(sub))
    tasa.append({"operacion": NOMBRE[op], "n": len(sub), "fallidas": f, "tasa_error_%": 100 * f / len(sub),
                 "IC95_inf_%": 100 * lo, "IC95_sup_%": 100 * hi})
guardar_tabla(pd.DataFrame(tasa), "tabla_tasa_error", "Tabla 4. Tasa de error por operación (IC 95 % de Wilson)")

# Tabla descriptiva por operación
filas = []
for op in ORDEN_OPS:
    d = descriptivos(ok.loc[ok["operacion"] == op, "latencia_ms"])
    lo, hi = ic_media(ok.loc[ok["operacion"] == op, "latencia_ms"])
    filas.append({"operacion": NOMBRE[op], **d, "IC95_media_inf": lo, "IC95_media_sup": hi})
t_ops = pd.DataFrame(filas)
guardar_tabla(t_ops, "tabla_descriptiva_operacion", "Tabla 1. Medidas descriptivas del tiempo de respuesta (ms) por operación")

# Tabla por operación y concurrencia
filas = []
for op in ORDEN_OPS:
    for c in sorted(ok["concurrencia"].unique()):
        x = ok.loc[(ok["operacion"] == op) & (ok["concurrencia"] == c), "latencia_ms"]
        if len(x):
            filas.append({"operacion": NOMBRE[op], "concurrencia": int(c), "n": len(x), "media": x.mean(),
                          "mediana": x.median(), "desv_est": x.std(ddof=1), "p95": p95(x)})
t_conc = pd.DataFrame(filas)
guardar_tabla(t_conc, "tabla_operacion_concurrencia", "Tabla 2. Tiempo de respuesta (ms) por operación y nivel de concurrencia")

# Tabla de frecuencias de 'enviar' (regla de Sturges)
env = ok.loc[ok["operacion"] == "enviar", "latencia_ms"].to_numpy()
k = int(math.ceil(1 + 3.322 * math.log10(len(env))))
cortes = np.linspace(env.min(), env.max(), k + 1)
fa, _ = np.histogram(env, bins=cortes)
frec = pd.DataFrame({
    "clase_ms": [f"[{cortes[i]:.1f} – {cortes[i+1]:.1f}{']' if i == k-1 else ')'}" for i in range(k)],
    "marca_clase": (cortes[:-1] + cortes[1:]) / 2, "f_absoluta": fa,
    "f_relativa_%": 100 * fa / fa.sum(), "F_acumulada": np.cumsum(fa), "F_rel_acum_%": 100 * np.cumsum(fa) / fa.sum()})
guardar_tabla(frec, "tabla_frecuencias_enviar", f"Tabla 3. Distribución de frecuencias del tiempo de 'Enviar mensaje' (k = {k} clases, Sturges)")

# ---------------------------------------------------------------- pruebas de hipótesis
hip = {}
# Normalidad (justifica el uso de pruebas no paramétricas)
sh = stats.shapiro(env[:5000])
hip["normalidad_enviar_shapiro"] = {"W": sh.statistic, "p": sh.pvalue,
                                    "conclusion": "No normal (p < 0.05): se usan pruebas no paramétricas" if sh.pvalue < 0.05 else "Compatible con normalidad"}

# H1: la mediana de 'enviar' es menor que el umbral (Wilcoxon de una muestra, unilateral)
for op in ("enviar", "leer"):
    x = ok.loc[ok["operacion"] == op, "latencia_ms"].to_numpy()
    w = stats.wilcoxon(x - UMBRAL_MENSAJERIA_MS, alternative="less")
    lo, hi = ic_bootstrap_p95(x)
    hip[f"H1_{op}_bajo_umbral"] = {
        "H0": f"mediana({op}) ≥ {UMBRAL_MENSAJERIA_MS} ms", "H1": f"mediana({op}) < {UMBRAL_MENSAJERIA_MS} ms",
        "prueba": "Wilcoxon de rangos con signo (una muestra, unilateral)", "estadistico": float(w.statistic),
        "p": float(w.pvalue), "p95": p95(x), "IC95_p95_bootstrap": [lo, hi],
        "decision": "Se rechaza H0" if w.pvalue < 0.05 else "No se rechaza H0",
        "cumple_RNF01_p95": hi < UMBRAL_MENSAJERIA_MS}
xl = ok.loc[ok["operacion"] == "login", "latencia_ms"].to_numpy()
lo, hi = ic_bootstrap_p95(xl)
hip["H1_login_p95"] = {"p95": p95(xl), "IC95_p95_bootstrap": [lo, hi], "umbral": UMBRAL_LOGIN_MS,
                       "cumple_RNF01_p95": hi < UMBRAL_LOGIN_MS}

# H2: la concurrencia afecta al tiempo de 'enviar' (Kruskal-Wallis + Spearman + tamaño del efecto)
grupos = [g["latencia_ms"].to_numpy() for _, g in ok[ok["operacion"] == "enviar"].groupby("concurrencia")]
kw = stats.kruskal(*grupos)
n_tot = sum(len(g) for g in grupos)
eps2 = (kw.statistic - len(grupos) + 1) / (n_tot - len(grupos))  # épsilon² (tamaño del efecto)
sub = ok[ok["operacion"] == "enviar"]
rho = stats.spearmanr(sub["concurrencia"], sub["latencia_ms"])
hip["H2_concurrencia_enviar"] = {
    "H0": "las distribuciones de 'enviar' son iguales en todos los niveles de concurrencia",
    "prueba": "Kruskal-Wallis", "H": float(kw.statistic), "gl": len(grupos) - 1, "p": float(kw.pvalue),
    "epsilon2": float(eps2), "spearman_rho": float(rho.statistic), "spearman_p": float(rho.pvalue),
    "decision": "Se rechaza H0" if kw.pvalue < 0.05 else "No se rechaza H0"}

# H3: el login es más lento que enviar (Mann-Whitney unilateral) + tamaño del efecto
mw = stats.mannwhitneyu(xl, env, alternative="greater")
r_rb = 2 * mw.statistic / (len(xl) * len(env)) - 1  # correlación biserial por rangos
hip["H3_login_vs_enviar"] = {"H1": "login > enviar", "prueba": "Mann-Whitney U (unilateral)", "U": float(mw.statistic),
                             "p": float(mw.pvalue), "r_biserial": float(r_rb),
                             "razon_medianas": float(np.median(xl) / np.median(env)),
                             "decision": "Se rechaza H0" if mw.pvalue < 0.05 else "No se rechaza H0"}

# H4 (solo si hay datos de más de un escenario, p. ej. matriz-a-matriz vs sucursal-a-matriz)
esc = sorted(ok["escenario"].unique())
if len(esc) >= 2:
    a = ok.loc[(ok["operacion"] == "enviar") & (ok["escenario"] == esc[0]), "latencia_ms"]
    b = ok.loc[(ok["operacion"] == "enviar") & (ok["escenario"] == esc[1]), "latencia_ms"]
    t = stats.mannwhitneyu(a, b, alternative="two-sided")
    hip["H4_escenarios"] = {"escenarios": esc[:2], "mediana_a": float(a.median()), "mediana_b": float(b.median()),
                            "U": float(t.statistic), "p": float(t.pvalue),
                            "decision": "Se rechaza H0" if t.pvalue < 0.05 else "No se rechaza H0"}
resumen["hipotesis"] = hip

# ---------------------------------------------------------------- figuras de rendimiento
# Figura 1: histograma de 'enviar' en escala logarítmica (la distribución es muy asimétrica)
fig, ax = plt.subplots(figsize=(6.4, 3.4))
bins_log = np.logspace(np.log10(env.min()), np.log10(env.max()), 30)
ax.hist(env, bins=bins_log, color=COLOR["enviar"], edgecolor="white", linewidth=1)
ax.set_xscale("log")
techo = ax.get_ylim()[1]
for v, txt, alto in ((np.median(env), "mediana", 0.95), (p95(env), "p95", 0.80)):
    ax.axvline(v, color=TINTA, linewidth=1, linestyle="--")
    ax.text(v * 1.08, techo * alto, f"{txt} = {v:.2f} ms", color=TINTA, fontsize=8, va="top")
ax.set_xlabel("Tiempo de respuesta (ms, escala logarítmica)")
ax.set_ylabel("Frecuencia")
ax.set_title(f"Figura 1. Distribución del tiempo para enviar un mensaje (n = {len(env)})", loc="left")
fig.tight_layout(); fig.savefig(OUT / "fig1_histograma_enviar.png"); plt.close(fig)

# Figura 2: diagramas de caja por operación (escala log, una sola escala)
fig, ax = plt.subplots(figsize=(6.4, 3.4))
datos = [ok.loc[ok["operacion"] == op, "latencia_ms"] for op in ORDEN_OPS]
bp = ax.boxplot(datos, orientation="horizontal", patch_artist=True, widths=0.5, showfliers=True,
                flierprops={"marker": "o", "markersize": 2.5, "alpha": 0.4, "markeredgewidth": 0},
                medianprops={"color": TINTA, "linewidth": 1.5})
for caja, op, fl in zip(bp["boxes"], ORDEN_OPS, bp["fliers"]):
    caja.set_facecolor(COLOR[op]); caja.set_edgecolor("white"); fl.set_markerfacecolor(COLOR[op])
ax.set_yticks(range(1, len(ORDEN_OPS) + 1), [NOMBRE[o] for o in ORDEN_OPS])
ax.set_xscale("log")
ax.axvline(UMBRAL_MENSAJERIA_MS, color=TINTA2, linewidth=1, linestyle=":")
ax.text(UMBRAL_MENSAJERIA_MS, 4.45, "umbral mensajería 300 ms ", color=TINTA2, fontsize=7.5, ha="right")
ax.axvline(UMBRAL_LOGIN_MS, color=TINTA2, linewidth=1, linestyle="--")
ax.text(UMBRAL_LOGIN_MS, 3.55, " umbral login 1 s", color=TINTA2, fontsize=7.5)
ax.set_xlabel("Tiempo de respuesta (ms, escala logarítmica)")
ax.set_title("Figura 2. Tiempo de respuesta por operación", loc="left")
fig.tight_layout(); fig.savefig(OUT / "fig2_cajas_operacion.png"); plt.close(fig)

# Figura 3: p95 por nivel de concurrencia (mensajería) – una sola escala
fig, ax = plt.subplots(figsize=(6.4, 3.4))
for op in ("health", "enviar", "leer"):
    s = t_conc[t_conc["operacion"] == NOMBRE[op]]
    ax.plot(s["concurrencia"], s["p95"], marker="o", markersize=5, linewidth=2, color=COLOR[op])
    ult = s.iloc[-1]
    ax.text(ult["concurrencia"] + 0.4, ult["p95"], NOMBRE[op], color=TINTA, fontsize=8, va="center")
ax.set_xticks(sorted(ok["concurrencia"].unique()))
ax.set_xlim(0, ok["concurrencia"].max() + 6)
ax.set_xlabel("Usuarios concurrentes")
ax.set_ylabel("Percentil 95 (ms)")
ax.set_title("Figura 3. Percentil 95 del tiempo de respuesta según la carga", loc="left")
fig.tight_layout(); fig.savefig(OUT / "fig3_p95_concurrencia.png"); plt.close(fig)

# =============================================================== 2. Disponibilidad
ruta_disp = DATOS / "disponibilidad.csv"
if ruta_disp.exists():
    dd = pd.read_csv(ruta_disp)
    filas = []
    for srv, g in dd.groupby("servicio"):
        n, e = len(g), int(g["disponible"].sum())
        lo, hi = wilson(e, n)
        filas.append({"servicio": srv, "sondeos": n, "exitosos": e, "disponibilidad_%": 100 * e / n,
                      "IC95_inf_%": 100 * lo, "IC95_sup_%": 100 * hi,
                      "latencia_media_ms": g.loc[g["disponible"] == 1, "latencia_ms"].mean(),
                      "duracion_min": (pd.to_datetime(g["timestamp"]).max() - pd.to_datetime(g["timestamp"]).min()).total_seconds() / 60})
    t_disp = pd.DataFrame(filas)
    guardar_tabla(t_disp, "tabla_disponibilidad", "Tabla 5. Disponibilidad medida por sondeo cada segundo (IC 95 % de Wilson)")
    resumen["disponibilidad"] = t_disp.to_dict(orient="records")

# =============================================================== 3. Encuesta SUS (si existe)
ruta_sus = DATOS / "encuesta_sus.csv"
if ruta_sus.exists():
    s = pd.read_csv(ruta_sus)
    items = [f"sus{i}" for i in range(1, 11)]
    s = s.dropna(subset=items)
    s = s[s[items].apply(lambda r: r.between(1, 5).all(), axis=1)]
    impares = s[[f"sus{i}" for i in (1, 3, 5, 7, 9)]] - 1
    pares = 5 - s[[f"sus{i}" for i in (2, 4, 6, 8, 10)]]
    s["puntaje_sus"] = (impares.sum(axis=1) + pares.sum(axis=1)) * 2.5
    x = s["puntaje_sus"]
    lo, hi = ic_media(x) if len(x) > 1 else (float("nan"), float("nan"))
    t1 = stats.ttest_1samp(x, 68, alternative="greater") if len(x) > 2 else None
    resumen["sus"] = {"n": int(len(x)), "media": float(x.mean()), "desv_est": float(x.std(ddof=1)),
                      "IC95": [lo, hi], "t_vs_68": float(t1.statistic) if t1 else None,
                      "p_vs_68": float(t1.pvalue) if t1 else None}
    cat = pd.cut(x, [0, 50.9, 68, 80.3, 100], labels=["< 51 (pobre)", "51–68 (aceptable bajo)", "68–80 (bueno)", "> 80 (excelente)"], include_lowest=True)
    guardar_tabla(cat.value_counts().sort_index().rename_axis("categoria").reset_index(name="frecuencia"),
                  "tabla_sus_categorias", "Tabla 6. Frecuencia de puntajes SUS por categoría")
    if "sede" in s.columns and s["sede"].nunique() == 2:
        g = [g["puntaje_sus"] for _, g in s.groupby("sede")]
        u = stats.mannwhitneyu(*g)
        resumen["sus"]["sede_mannwhitney_p"] = float(u.pvalue)
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    ax.hist(x, bins=np.arange(0, 105, 10), color="#257de0", edgecolor="white")
    ax.axvline(68, color=TINTA2, linestyle=":", linewidth=1)
    ax.text(68, ax.get_ylim()[1] * 0.95, " referencia 68", color=TINTA2, fontsize=8, va="top")
    ax.set_xlabel("Puntaje SUS (0–100)"); ax.set_ylabel("Participantes")
    ax.set_title(f"Figura 4. Distribución de puntajes SUS (n = {len(x)})", loc="left")
    fig.tight_layout(); fig.savefig(OUT / "fig4_sus.png"); plt.close(fig)
else:
    resumen["sus"] = "Pendiente: no existe research/data/encuesta_sus.csv (aplicar el instrumento a usuarios reales)."


def _serial(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    raise TypeError(type(o))


resumen["descriptivos_operacion"] = t_ops.to_dict(orient="records")
(OUT / "resumen.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False, default=_serial), encoding="utf-8")
print(json.dumps(resumen["hipotesis"], indent=1, ensure_ascii=False, default=_serial))
print("\nTablas y figuras en", OUT)
