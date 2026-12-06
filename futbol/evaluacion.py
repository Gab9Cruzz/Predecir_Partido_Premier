"""Protocolo de evaluacion: como se decide si un cambio mejora el modelo.

El backtest (futbol/backtest.py) produce una fila por partido evaluado -- el
"detalle" -- con lo que el modelo predijo, lo que dijo el mercado y lo que
paso. Este modulo convierte ese detalle en un veredicto:

* RPS, LogLoss y Brier del modelo, del mercado y del azar.
* Calibracion por tramos y ECE para 1X2, mas de 2.5 goles y ambos marcan.
* Intervalo de confianza bootstrap de la diferencia contra otra corrida
  (la linea base). Un cambio cuyo intervalo cruza el cero NO es una mejora.

Reparto de temporadas (fijo, no se toca)
----------------------------------------
desarrollo  todo hasta 2022/23 inclusive. Aca se prueba y se ajusta todo.
hold-out    2023/24, 2024/25 y 2025/26. Se evalua UNA sola vez, al final,
            con la configuracion ya elegida. Mirarlo antes lo contamina:
            dejaria de medir como rinde el modelo en datos que no vio.

La temporada en curso no pertenece a ninguno de los dos: es la evidencia en
vivo, que se sigue con `predecir.py evaluar`.

Plan v2 (D-01 de docs/DECISIONS.md): el hold-out ya se evaluo, asi que los
experimentos nuevos se deciden por origen movil (`scripts/origen_movil.py`):
cada temporada de 2018/19 a 2025/26 se puntua con lo elegido solo con las
anteriores. La temporada en curso sigue sin puntuarse en ningun backtest.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import numpy as np

ULTIMA_TEMPORADA_DESARROLLO = "2022/2023"
TEMPORADAS_HOLDOUT = ("2023/2024", "2024/2025", "2025/2026")

# Origen movil (D-01, plan v2): cada una de estas temporadas se puntua con la
# configuracion elegida solo con las anteriores (desde PRIMERA_TEMPORADA_SELECCION).
# La temporada en curso (2026/27 en adelante) nunca se puntua en un backtest:
# es la prueba limpia, en vivo.
TEMPORADAS_ORIGEN_MOVIL = ("2018/2019", "2019/2020", "2020/2021", "2021/2022", "2022/2023",
                           "2023/2024", "2024/2025", "2025/2026")
PRIMERA_TEMPORADA_SELECCION = "2002/2003"
ULTIMA_TEMPORADA_BACKTEST = "2025/2026"

N_REMUESTREOS = 10_000
SEMILLA_BOOTSTRAP = 20261115

# Columnas del detalle, en el orden en que se guardan a CSV.
COLUMNAS_DETALLE = (
    "fecha", "temporada", "local", "visitante", "goles_local", "goles_visitante",
    "datos_hasta", "xg_local", "xg_visitante",
    "p_local", "p_empate", "p_visitante",
    "p_mas_15", "p_mas_25", "p_mas_35", "p_ambos_marcan", "p_local_menos_15",
    "marcador_top",
    "m_local", "m_empate", "m_visitante",       # mercado 1x2 pre-partido
    "c_local", "c_empate", "c_visitante",       # mercado 1x2 de cierre
    "m_mas_25",                                 # mercado mas de 2.5 goles
)
_COLUMNAS_TEXTO = {"fecha", "temporada", "local", "visitante", "datos_hasta", "marcador_top"}
_COLUMNAS_ENTERAS = {"goles_local", "goles_visitante"}


def temporadas_del_protocolo(protocolo: str, disponibles: set[str]) -> set[str]:
    """Temporadas que se puntuan en cada parte del protocolo. En
    'origen-movil' son todas las que sirven para elegir o puntuar (2002/03 a
    2025/26); la seleccion por temporada la hace backtest.seleccion_origen_movil."""
    if protocolo == "dev":
        return {t for t in disponibles if t <= ULTIMA_TEMPORADA_DESARROLLO}
    if protocolo == "holdout":
        return set(TEMPORADAS_HOLDOUT) & disponibles
    if protocolo == "origen-movil":
        return {t for t in disponibles
                if PRIMERA_TEMPORADA_SELECCION <= t <= ULTIMA_TEMPORADA_BACKTEST}
    raise ValueError(f"Protocolo desconocido: {protocolo!r} "
                     "(usa 'dev', 'holdout' u 'origen-movil').")


# ---------------------------------------------------------- metricas por partido

def rps_por_partido(probs: np.ndarray, reales: np.ndarray) -> np.ndarray:
    """RPS de cada partido (el RPS habitual es la media de este vector)."""
    acum_p = np.cumsum(probs[:, :-1], axis=1)
    acum_r = np.cumsum(reales[:, :-1], axis=1)
    return ((acum_p - acum_r) ** 2).sum(axis=1) / (probs.shape[1] - 1)


def logloss_por_partido(probs: np.ndarray, reales: np.ndarray,
                        eps: float = 1e-15) -> np.ndarray:
    return -np.log(np.clip((probs * reales).sum(axis=1), eps, 1.0))


def brier_por_partido(probs: np.ndarray, reales: np.ndarray) -> np.ndarray:
    return ((probs - reales) ** 2).sum(axis=1)


METRICAS = {
    "RPS": rps_por_partido,
    "LogLoss": logloss_por_partido,
    "Brier": brier_por_partido,
}


# ------------------------------------------------------------------ calibracion

def tabla_calibracion(p: np.ndarray, y: np.ndarray, n_tramos: int = 10,
                      minimo: int = 20) -> list[dict]:
    """Agrupa las probabilidades predichas en tramos iguales de [0, 1] y
    compara cada tramo con la frecuencia real. Los tramos con menos de
    `minimo` casos se omiten: su frecuencia observada es puro ruido."""
    p = np.asarray(p, dtype=float).ravel()
    y = np.asarray(y, dtype=float).ravel()
    tramo = np.minimum((p * n_tramos).astype(int), n_tramos - 1)
    salida = []
    for i in range(n_tramos):
        mask = tramo == i
        if mask.sum() < minimo:
            continue
        salida.append({
            "rango": f"{i / n_tramos:.0%}-{(i + 1) / n_tramos:.0%}",
            "n": int(mask.sum()),
            "predicho": float(p[mask].mean()),
            "observado": float(y[mask].mean()),
        })
    return salida


def ece(p: np.ndarray, y: np.ndarray, n_tramos: int = 10) -> float:
    """Error de calibracion esperado: media, ponderada por el tamano de cada
    tramo, de |predicho - observado|. 0 = calibracion perfecta."""
    p = np.asarray(p, dtype=float).ravel()
    y = np.asarray(y, dtype=float).ravel()
    if p.size == 0:
        return float("nan")
    tramo = np.minimum((p * n_tramos).astype(int), n_tramos - 1)
    total = 0.0
    for i in range(n_tramos):
        mask = tramo == i
        if mask.any():
            total += mask.mean() * abs(p[mask].mean() - y[mask].mean())
    return float(total)


# -------------------------------------------------------------------- bootstrap

def ic_bootstrap(valores: np.ndarray, n_remuestreos: int = N_REMUESTREOS,
                 semilla: int = SEMILLA_BOOTSTRAP,
                 confianza: float = 0.95) -> tuple[float, float, float]:
    """(media, limite inferior, limite superior) de la media de `valores`.

    Bootstrap por percentiles, remuestreando partidos con reposicion. Para
    comparar dos modelos se le pasa la diferencia partido a partido (pareada):
    asi el ruido comun a los dos -- un partido dificil lo es para ambos -- se
    cancela y el intervalo mide solo la diferencia entre ellos.
    """
    valores = np.asarray(valores, dtype=float)
    n = valores.size
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(semilla)
    medias = np.empty(n_remuestreos)
    lote = max(1, min(n_remuestreos, 2_000_000 // n))  # acota la memoria
    for inicio in range(0, n_remuestreos, lote):
        k = min(lote, n_remuestreos - inicio)
        indices = rng.integers(0, n, size=(k, n))
        medias[inicio:inicio + k] = valores[indices].mean(axis=1)
    cola = (1.0 - confianza) / 2
    lo, hi = np.quantile(medias, [cola, 1.0 - cola])
    return float(valores.mean()), float(lo), float(hi)


# ---------------------------------------------------------------------- detalle

def guardar_detalle(detalle: list[dict], ruta: str | Path) -> None:
    """Guarda el detalle del backtest a CSV, una fila por partido evaluado."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUMNAS_DETALLE)
        escritor.writeheader()
        for fila in detalle:
            escritor.writerow({
                c: ("" if fila.get(c) is None else
                    repr(float(fila[c])) if isinstance(fila[c], float) else fila[c])
                for c in COLUMNAS_DETALLE
            })


def cargar_detalle(ruta: str | Path) -> list[dict]:
    """Inversa de `guardar_detalle`."""
    detalle = []
    with Path(ruta).open(newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            limpia: dict = {}
            for columna, valor in fila.items():
                if columna in _COLUMNAS_TEXTO:
                    limpia[columna] = valor
                elif valor == "":
                    limpia[columna] = None
                elif columna in _COLUMNAS_ENTERAS:
                    limpia[columna] = int(valor)
                else:
                    limpia[columna] = float(valor)
            limpia["fecha"] = date.fromisoformat(limpia["fecha"])
            detalle.append(limpia)
    return detalle


def _columna(detalle: list[dict], nombre: str) -> np.ndarray:
    return np.array([np.nan if f[nombre] is None else f[nombre] for f in detalle],
                    dtype=float)


def _trio(detalle: list[dict], prefijo: str) -> np.ndarray:
    return np.column_stack([_columna(detalle, f"{prefijo}_{k}")
                            for k in ("local", "empate", "visitante")])


def _reales(detalle: list[dict]) -> np.ndarray:
    """One-hot local/empate/visitante del resultado real."""
    gl = _columna(detalle, "goles_local")
    gv = _columna(detalle, "goles_visitante")
    clase = np.where(gl > gv, 0, np.where(gl == gv, 1, 2))
    return np.eye(3)[clase]


def _clave(fila: dict) -> tuple:
    return (str(fila["fecha"]), fila["local"], fila["visitante"])


# Que significa "ocurrio" para cada mercado si/no del detalle del backtest.
EVENTOS = {
    "p_mas_15": lambda gl, gv: gl + gv > 1.5,
    "p_mas_25": lambda gl, gv: gl + gv > 2.5,
    "p_mas_35": lambda gl, gv: gl + gv > 3.5,
    "p_ambos_marcan": lambda gl, gv: (gl > 0) & (gv > 0),
    "p_local_menos_15": lambda gl, gv: gl - gv > 1.5,
}


def comparar_binario(detalle: list[dict], base: list[dict], columna: str) -> dict:
    """Diferencia (detalle - base) de Brier y LogLoss en un mercado si/no, con
    IC bootstrap pareado, sobre los partidos comunes."""
    por_clave = {_clave(f): f for f in base}
    pares = [(f, por_clave[_clave(f)]) for f in detalle
             if _clave(f) in por_clave and f[columna] is not None
             and por_clave[_clave(f)][columna] is not None]
    if not pares:
        raise ValueError("Las dos corridas no tienen ningun partido en comun.")
    nuevos = [a for a, _ in pares]
    y = EVENTOS[columna](_columna(nuevos, "goles_local"),
                         _columna(nuevos, "goles_visitante")).astype(float)
    p_nuevo = np.array([a[columna] for a, _ in pares])
    p_base = np.array([b[columna] for _, b in pares])

    def log_loss(p):
        p = np.clip(p, 1e-12, 1 - 1e-12)
        return -(y * np.log(p) + (1 - y) * np.log(1 - p))

    return {"n": len(pares),
            "Brier": ic_bootstrap((p_nuevo - y) ** 2 - (p_base - y) ** 2),
            "LogLoss": ic_bootstrap(log_loss(p_nuevo) - log_loss(p_base)),
            "ECE_nuevo": ece(p_nuevo, y), "ECE_base": ece(p_base, y)}


# ---------------------------------------------------------------------- resumen

def resumir(detalle: list[dict]) -> dict:
    """Todas las metricas del protocolo para un detalle, como diccionario.

    Las comparaciones con el mercado se hacen SIEMPRE sobre los mismos
    partidos (los que tienen esa cuota): comparar el modelo en 8.000 partidos
    contra el mercado en 7.000 mezclaria dificultad con habilidad.
    """
    P = _trio(detalle, "p")
    R = _reales(detalle)
    n = len(detalle)
    goles = _columna(detalle, "goles_local") + _columna(detalle, "goles_visitante")
    ambos = (_columna(detalle, "goles_local") > 0) & (_columna(detalle, "goles_visitante") > 0)

    resumen: dict = {"n": n, "modelo": {}, "azar": {}, "mercados": {}}
    azar = np.full_like(P, 1 / 3)
    for nombre, funcion in METRICAS.items():
        resumen["modelo"][nombre] = float(funcion(P, R).mean())
        resumen["azar"][nombre] = float(funcion(azar, R).mean())
    resumen["modelo"]["acierto"] = float((P.argmax(axis=1) == R.argmax(axis=1)).mean())
    resumen["modelo"]["IC_RPS"] = ic_bootstrap(rps_por_partido(P, R))[1:]

    for etiqueta, prefijo in (("mercado", "m"), ("cierre", "c")):
        M = _trio(detalle, prefijo)
        con = ~np.isnan(M).any(axis=1)
        if not con.any():
            continue
        bloque: dict = {"n": int(con.sum()), "modelo": {}, "mercado": {}, "diferencia": {}}
        for nombre, funcion in METRICAS.items():
            del_modelo = funcion(P[con], R[con])
            del_mercado = funcion(M[con], R[con])
            bloque["modelo"][nombre] = float(del_modelo.mean())
            bloque["mercado"][nombre] = float(del_mercado.mean())
            bloque["diferencia"][nombre] = ic_bootstrap(del_modelo - del_mercado)
        bloque["modelo"]["acierto"] = float(
            (P[con].argmax(axis=1) == R[con].argmax(axis=1)).mean())
        bloque["mercado"]["acierto"] = float(
            (M[con].argmax(axis=1) == R[con].argmax(axis=1)).mean())
        bloque["ECE_modelo"] = ece(P[con], R[con])
        bloque["ECE_mercado"] = ece(M[con], R[con])
        resumen["mercados"][etiqueta] = bloque

    resumen["calibracion"] = {
        "1X2": {"ECE": ece(P, R), "tabla": tabla_calibracion(P, R),
                "predicho": P.mean(axis=0).tolist(), "observado": R.mean(axis=0).tolist()},
    }
    for etiqueta, columna, ocurrio in (("+2.5 goles", "p_mas_25", goles > 2.5),
                                       ("ambos marcan", "p_ambos_marcan", ambos)):
        p = _columna(detalle, columna)
        y = ocurrio.astype(float)
        valido = ~np.isnan(p)       # la hoja manual tiene alguna probabilidad sin anotar
        p, y = p[valido], y[valido]
        resumen["calibracion"][etiqueta] = {
            "ECE": ece(p, y), "tabla": tabla_calibracion(p, y),
            "predicho": float(p.mean()), "observado": float(y.mean()),
            "Brier": float(((p - y) ** 2).mean()),
        }

    q = _columna(detalle, "m_mas_25")
    con = ~np.isnan(q) & ~np.isnan(_columna(detalle, "p_mas_25"))
    if con.any():
        p = _columna(detalle, "p_mas_25")[con]
        y = (goles[con] > 2.5).astype(float)
        resumen["calibracion"]["+2.5 goles"]["mercado"] = {
            "n": int(con.sum()),
            "Brier_modelo": float(((p - y) ** 2).mean()),
            "Brier_mercado": float(((q[con] - y) ** 2).mean()),
            "diferencia": ic_bootstrap((p - y) ** 2 - (q[con] - y) ** 2),
            "ECE_mercado": ece(q[con], y),
        }

    resumen["goles"] = {
        "esperados": float((_columna(detalle, "xg_local") + _columna(detalle, "xg_visitante")).mean()),
        "reales": float(goles.mean()),
        "esperados_local": float(_columna(detalle, "xg_local").mean()),
        "reales_local": float(_columna(detalle, "goles_local").mean()),
        "esperados_visitante": float(_columna(detalle, "xg_visitante").mean()),
        "reales_visitante": float(_columna(detalle, "goles_visitante").mean()),
    }
    resumen["calibracion"]["empates"] = calibracion_empates(detalle)
    resumen["calibracion"]["goles totales"] = calibracion_goles(detalle)
    return resumen


def comparar(detalle: list[dict], base: list[dict]) -> dict:
    """Diferencia (detalle - base) de cada metrica 1X2, con su IC bootstrap
    pareado, sobre los partidos que estan en las dos corridas."""
    por_clave = {_clave(f): f for f in base}
    pares = [(f, por_clave[_clave(f)]) for f in detalle if _clave(f) in por_clave]
    if not pares:
        raise ValueError("Las dos corridas no tienen ningun partido en comun.")
    nuevos = [a for a, _ in pares]
    viejos = [b for _, b in pares]
    R = _reales(nuevos)
    P_nuevo, P_base = _trio(nuevos, "p"), _trio(viejos, "p")
    salida: dict = {"n": len(pares), "solo_en_nueva": len(detalle) - len(pares),
                    "solo_en_base": len(base) - len(pares)}
    for nombre, funcion in METRICAS.items():
        salida[nombre] = ic_bootstrap(funcion(P_nuevo, R) - funcion(P_base, R))
    return salida


def calibracion_empates(detalle: list[dict]) -> dict:
    """Empate predicho contra real: medias, diferencia real - predicho con IC
    bootstrap (por partido) y z aproximada = sum(y - p) / sqrt(sum p(1 - p))."""
    p = _columna(detalle, "p_empate")
    y = _reales(detalle)[:, 1]
    varianza = float((p * (1 - p)).sum())
    return {"n": len(detalle), "predicho": float(p.mean()), "real": float(y.mean()),
            "diferencia": ic_bootstrap(y - p),
            "z": float((y - p).sum() / np.sqrt(varianza)) if varianza > 0 else float("nan")}


def calibracion_goles(detalle: list[dict]) -> dict:
    """Goles totales esperados contra reales (diferencia real - esperado con
    IC bootstrap) y +1.5 / +2.5 / +3.5 predicho contra real."""
    goles = _columna(detalle, "goles_local") + _columna(detalle, "goles_visitante")
    esperados = _columna(detalle, "xg_local") + _columna(detalle, "xg_visitante")
    lineas = {}
    for linea, columna in ((1.5, "p_mas_15"), (2.5, "p_mas_25"), (3.5, "p_mas_35")):
        p = _columna(detalle, columna)
        valido = ~np.isnan(p)
        if valido.any():
            lineas[f"+{linea}"] = {"n": int(valido.sum()), "predicho": float(p[valido].mean()),
                                   "real": float((goles[valido] > linea).mean())}
    return {"n": len(detalle), "esperados": float(esperados.mean()), "reales": float(goles.mean()),
            "diferencia": ic_bootstrap(goles - esperados), "lineas": lineas}


def por_mes(detalle: list[dict]) -> list[dict]:
    """RPS del modelo y del mercado pre-partido por mes del partido; la
    diferencia (con IC) solo sobre los partidos con cuota."""
    meses: dict[str, list[dict]] = {}
    for fila in detalle:
        meses.setdefault(str(fila["fecha"])[:7], []).append(fila)
    salida = []
    for mes in sorted(meses):
        filas = meses[mes]
        P, M, R = _trio(filas, "p"), _trio(filas, "m"), _reales(filas)
        rps_modelo = rps_por_partido(P, R)
        con = ~np.isnan(M).any(axis=1)
        bloque = {"mes": mes, "n": len(filas), "RPS_modelo": float(rps_modelo.mean()),
                  "n_mercado": int(con.sum()), "RPS_mercado": None, "diferencia": None}
        if con.any():
            rps_mercado = rps_por_partido(M[con], R[con])
            bloque["RPS_mercado"] = float(rps_mercado.mean())
            bloque["diferencia"] = ic_bootstrap(rps_modelo[con] - rps_mercado)
        salida.append(bloque)
    return salida


def texto_por_mes(detalle: list[dict]) -> str:
    """Tabla compacta de `por_mes`, lista para imprimir."""
    lineas = [f"  {'mes':<9}{'n':>5}{'RPS modelo':>12}{'RPS mercado':>13}   modelo - mercado (IC95)"]
    for b in por_mes(detalle):
        mercado = f"{b['RPS_mercado']:>13.4f}" if b["RPS_mercado"] is not None else f"{'-':>13}"
        dif = _ic(b["diferencia"]) if b["diferencia"] is not None else "sin cuotas"
        if b["diferencia"] is not None and b["n_mercado"] < b["n"]:
            dif += f"  ({b['n_mercado']} con cuota)"
        lineas.append(f"  {b['mes']:<9}{b['n']:>5}{b['RPS_modelo']:>12.4f}{mercado}   {dif}")
    return "\n".join(lineas)


# ------------------------------------------------------------------------ texto

def _ic(trio: tuple[float, float, float]) -> str:
    media, lo, hi = trio
    return f"{media:+.4f}  IC95 [{lo:+.4f}, {hi:+.4f}]"


def _veredicto(trio: tuple[float, float, float]) -> str:
    _, lo, hi = trio
    if hi < 0:
        return "MEJORA (el intervalo queda entero por debajo de cero)"
    if lo > 0:
        return "EMPEORA (el intervalo queda entero por encima de cero)"
    return "sin diferencia demostrable (el intervalo cruza el cero)"


def _texto_tabla(tabla: list[dict]) -> list[str]:
    lineas = [f"    {'rango':<12}{'n':>7}{'predicho':>11}{'observado':>11}{'dif':>9}"]
    for t in tabla:
        lineas.append(f"    {t['rango']:<12}{t['n']:>7}{t['predicho']:>10.1%}"
                      f"{t['observado']:>11.1%}{t['observado'] - t['predicho']:>+9.1%}")
    return lineas


def informe(detalle: list[dict], base: list[dict] | None = None,
            titulo: str = "") -> str:
    """Informe completo del protocolo, listo para imprimir."""
    r = resumir(detalle)
    lineas = []
    if titulo:
        lineas += [titulo, "-" * len(titulo)]
    lineas += [
        f"Partidos evaluados: {r['n']}"
        f"  ({detalle[0]['fecha']} -> {detalle[-1]['fecha']})",
        "",
        f"1X2 sobre todos los partidos: RPS {r['modelo']['RPS']:.4f}"
        f" (IC95 {r['modelo']['IC_RPS'][0]:.4f}-{r['modelo']['IC_RPS'][1]:.4f})"
        f"  LogLoss {r['modelo']['LogLoss']:.4f}  Brier {r['modelo']['Brier']:.4f}"
        f"  acierto {r['modelo']['acierto']:.1%}",
        f"                        azar: RPS {r['azar']['RPS']:.4f}"
        f"  LogLoss {r['azar']['LogLoss']:.4f}  Brier {r['azar']['Brier']:.4f}",
    ]

    nombres = {"mercado": "cuotas pre-partido", "cierre": "cuotas de cierre"}
    for etiqueta, bloque in r["mercados"].items():
        lineas += [
            "",
            f"Contra el mercado ({nombres[etiqueta]}), {bloque['n']} partidos con cuota:",
            f"  {'':<10}{'RPS':>9}{'LogLoss':>10}{'Brier':>9}{'acierto':>10}{'ECE':>9}",
        ]
        for quien, ece_valor in (("modelo", bloque["ECE_modelo"]),
                                 ("mercado", bloque["ECE_mercado"])):
            m = bloque[quien]
            lineas.append(f"  {quien:<10}{m['RPS']:>9.4f}{m['LogLoss']:>10.4f}"
                          f"{m['Brier']:>9.4f}{m['acierto']:>10.1%}{ece_valor:>9.4f}")
        for nombre in METRICAS:
            lineas.append(f"  modelo - mercado, {nombre:<8}: {_ic(bloque['diferencia'][nombre])}")

    cal = r["calibracion"]
    lineas += ["", f"Calibracion 1X2 (las tres probabilidades juntas)   ECE {cal['1X2']['ECE']:.4f}"]
    lineas += _texto_tabla(cal["1X2"]["tabla"])
    lineas.append("    media predicha L/E/V  " + " / ".join(f"{x:.1%}" for x in cal["1X2"]["predicho"])
                  + "   real  " + " / ".join(f"{x:.1%}" for x in cal["1X2"]["observado"]))
    for etiqueta in ("+2.5 goles", "ambos marcan"):
        c = cal[etiqueta]
        lineas += ["", f"Calibracion {etiqueta}   ECE {c['ECE']:.4f}   Brier {c['Brier']:.4f}"
                       f"   predicho {c['predicho']:.1%}  real {c['observado']:.1%}"]
        lineas += _texto_tabla(c["tabla"])
        if "mercado" in c:
            m = c["mercado"]
            lineas.append(f"    contra el mercado ({m['n']} partidos): Brier modelo "
                          f"{m['Brier_modelo']:.4f}, mercado {m['Brier_mercado']:.4f}, "
                          f"ECE mercado {m['ECE_mercado']:.4f}")
            lineas.append(f"    modelo - mercado, Brier: {_ic(m['diferencia'])}")

    g = r["goles"]
    lineas += ["", f"Goles por partido: esperados {g['esperados']:.3f}, reales {g['reales']:.3f}"
                   f"   (local {g['esperados_local']:.3f} vs {g['reales_local']:.3f};"
                   f" visitante {g['esperados_visitante']:.3f} vs {g['reales_visitante']:.3f})"]

    e = cal["empates"]
    lineas += ["", f"Calibracion de empates: predicho {e['predicho']:.1%}, real {e['real']:.1%}"
                   f"   real - predicho {_ic(e['diferencia'])}   z {e['z']:+.2f}"]
    gt = cal["goles totales"]
    lineas.append(f"Goles totales: esperados {gt['esperados']:.3f}, reales {gt['reales']:.3f}"
                  f"   real - esperado {_ic(gt['diferencia'])}")
    for nombre, linea in gt["lineas"].items():
        lineas.append(f"    {nombre:<5} goles: predicho {linea['predicho']:.1%}, real {linea['real']:.1%}"
                      f"  ({linea['n']} partidos)")

    if base is not None:
        c = comparar(detalle, base)
        lineas += ["", f"Contra la corrida base ({c['n']} partidos en comun"
                       + (f"; {c['solo_en_nueva']} solo en esta, {c['solo_en_base']} solo en la base"
                          if c["solo_en_nueva"] or c["solo_en_base"] else "") + "):"]
        for nombre in METRICAS:
            lineas.append(f"  esta - base, {nombre:<8}: {_ic(c[nombre])}")
        lineas.append(f"  Veredicto por RPS: {_veredicto(c['RPS'])}")

    return "\n".join(lineas)
