"""Calibracion post-hoc de las probabilidades del modelo.

Idea: si el modelo es sistematicamente sobreconfiado (o poco confiado), se
puede corregir DESPUES de predecir con una transformacion aprendida de sus
propias predicciones pasadas. Aca se prueban tres:

temperatura  1X2. Eleva cada probabilidad a un exponente b y renormaliza.
             b > 1 = mas confianza, b < 1 = menos. Un solo parametro.
platt        mercados si/no (mas de 2.5, ambos marcan). Regresion logistica
             sobre el logit de la probabilidad: logit(q) = a + b * logit(p).
isotonica    mercados si/no. Escalera creciente sin forma fija (PAVA).
             Mas flexible, tambien mas facil de sobreajustar.

Cero fuga de datos
------------------
`por_temporada` ajusta el calibrador de cada temporada SOLO con las
predicciones (ya fuera de muestra, las del backtest) y los resultados de las
temporadas anteriores. Nunca ve ni un partido de la temporada que corrige.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize, minimize_scalar

from futbol.evaluacion import EVENTOS

EPS = 1e-6

def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, EPS, 1.0 - EPS)
    return np.log(p / (1.0 - p))


def _sigmoide(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-z))


# ------------------------------------------------------------------ temperatura

def aplicar_exponente(P: np.ndarray, b: float) -> np.ndarray:
    """p_k -> p_k^b / sum_j p_j^b, fila por fila."""
    Q = np.clip(P, 1e-12, 1.0) ** b
    return Q / Q.sum(axis=1, keepdims=True)


def ajustar_exponente(P: np.ndarray, R: np.ndarray) -> float:
    """Exponente b que minimiza el log-loss de P^b (R es one-hot)."""
    def log_loss(b: float) -> float:
        return float(-np.log((aplicar_exponente(P, b) * R).sum(axis=1)).mean())
    return float(minimize_scalar(log_loss, bounds=(0.3, 3.0), method="bounded").x)


# ------------------------------------------------------------------------ platt

def ajustar_platt(p: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """(a, b) de logit(q) = a + b * logit(p), por maxima verosimilitud."""
    z = _logit(p)

    def objetivo(theta: np.ndarray) -> tuple[float, np.ndarray]:
        q = np.clip(_sigmoide(theta[0] + theta[1] * z), EPS, 1.0 - EPS)
        perdida = -np.mean(y * np.log(q) + (1 - y) * np.log(1 - q))
        residuo = q - y
        return float(perdida), np.array([residuo.mean(), (residuo * z).mean()])

    res = minimize(objetivo, x0=np.array([0.0, 1.0]), jac=True, method="BFGS")
    return float(res.x[0]), float(res.x[1])


def aplicar_platt(p: np.ndarray, a: float, b: float) -> np.ndarray:
    return _sigmoide(a + b * _logit(p))


# -------------------------------------------------------------------- isotonica

def ajustar_isotonica(p: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Escalera creciente que mejor aproxima y en funcion de p (PAVA).

    Devuelve los nudos (x, valor) para interpolar con `aplicar_isotonica`.
    """
    orden = np.argsort(p, kind="stable")
    x, v = np.asarray(p, dtype=float)[orden], np.asarray(y, dtype=float)[orden]
    # Bloques [suma, cantidad, x_medio]; se fusionan hacia atras mientras
    # dejen de ser crecientes.
    sumas: list[float] = []
    cuentas: list[int] = []
    xs: list[float] = []
    for xi, vi in zip(x, v):
        sumas.append(vi)
        cuentas.append(1)
        xs.append(xi)
        while len(sumas) > 1 and sumas[-2] / cuentas[-2] >= sumas[-1] / cuentas[-1]:
            s, c, xm = sumas.pop(), cuentas.pop(), xs.pop()
            xs[-1] = (xs[-1] * cuentas[-1] + xm * c) / (cuentas[-1] + c)
            sumas[-1] += s
            cuentas[-1] += c
    return np.array(xs), np.array(sumas) / np.array(cuentas)


def aplicar_isotonica(p: np.ndarray, nudos: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    return np.clip(np.interp(p, nudos[0], nudos[1]), EPS, 1.0 - EPS)


# --------------------------------------------------------------- walk-forward

def _temporadas(detalle: list[dict]) -> list[str]:
    return sorted({f["temporada"] for f in detalle})


def por_temporada(detalle: list[dict], metodo: str, columna: str | None = None,
                  evaluar: set[str] | None = None,
                  minimo_temporadas: int = 3) -> list[dict]:
    """Detalle con las probabilidades recalibradas, temporada a temporada.

    metodo   'temperatura' (1X2) | 'platt' | 'isotonica' (mercado si/no en
             `columna`, una clave de EVENTOS).
    evaluar  temporadas a corregir (por defecto, todas desde la
             `minimo_temporadas`-esima). Para cada una el calibrador usa las
             temporadas anteriores del `detalle`, aunque esas no se corrijan:
             asi el hold-out puede calibrarse con el desarrollo.
    Devuelve copias de las filas corregidas; las demas no se incluyen.
    """
    temporadas = _temporadas(detalle)
    objetivo = [t for i, t in enumerate(temporadas)
                if i >= minimo_temporadas and (evaluar is None or t in evaluar)]
    gl = np.array([f["goles_local"] for f in detalle], dtype=float)
    gv = np.array([f["goles_visitante"] for f in detalle], dtype=float)
    temporada = np.array([f["temporada"] for f in detalle])

    if metodo == "temperatura":
        P = np.array([[f["p_local"], f["p_empate"], f["p_visitante"]] for f in detalle])
        R = np.eye(3)[np.where(gl > gv, 0, np.where(gl == gv, 1, 2))]
    else:
        if columna not in EVENTOS:
            raise ValueError(f"columna desconocida: {columna!r}")
        p = np.array([np.nan if f[columna] is None else f[columna] for f in detalle])
        y = EVENTOS[columna](gl, gv).astype(float)

    salida: list[dict] = []
    for t in objetivo:
        pasado = np.array([x < t for x in temporada])
        ahora = temporada == t
        if metodo == "temperatura":
            b = ajustar_exponente(P[pasado], R[pasado])
            nuevo = aplicar_exponente(P[ahora], b)
        else:
            valido = pasado & ~np.isnan(p)
            if metodo == "platt":
                a, b = ajustar_platt(p[valido], y[valido])
                nuevo = aplicar_platt(p[ahora], a, b)
            elif metodo == "isotonica":
                nuevo = aplicar_isotonica(p[ahora], ajustar_isotonica(p[valido], y[valido]))
            else:
                raise ValueError(f"metodo desconocido: {metodo!r}")
        for fila, valores in zip((f for f, esta in zip(detalle, ahora) if esta), nuevo):
            copia = dict(fila)
            if metodo == "temperatura":
                copia["p_local"], copia["p_empate"], copia["p_visitante"] = map(float, valores)
            else:
                copia[columna] = float(valores)
            salida.append(copia)
    return salida
