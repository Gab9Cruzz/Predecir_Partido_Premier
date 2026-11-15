"""Combinar el modelo con el mercado: ¿aporta el modelo algo que el mercado no sabe?

Se estima, con regresion logistica, cuanto peso merece cada fuente:

1X2     regresion logistica condicional (multinomial con una sola pareja de
        pesos compartida por los tres resultados):

            P(k)  ∝  exp( w_modelo * log p_modelo(k) + w_mercado * log p_mercado(k) + sesgo_k )

        Con (w_modelo, w_mercado) = (0, 1) el resultado es el mercado puro;
        con (1, 0), el modelo puro. `sesgo_k` corrige un posible sesgo del
        empate o del visitante (el del local queda fijo en 0).
Si/no   logit(q) = a + w_modelo * logit(p_modelo) + w_mercado * logit(p_mercado)
        (mas de 2.5 goles).

Si el peso del modelo sale cerca de 0 y el combinado no mejora al mercado de
forma demostrable, el modelo no aporta informacion que el mercado no tenga:
hay que decirlo asi.

Cero fuga de datos: los pesos de cada temporada se ajustan solo con las
temporadas anteriores (walk-forward), y solo con partidos que tienen cuota.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import minimize

EPS = 1e-12


def _log(p: np.ndarray) -> np.ndarray:
    return np.log(np.clip(p, EPS, 1.0))


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


# -------------------------------------------------------------------------- 1X2

def _puntaje_1x2(theta: np.ndarray, lm: np.ndarray, lk: np.ndarray) -> np.ndarray:
    """Logits de los tres resultados: pesos compartidos + sesgo de empate y visitante."""
    sesgo = np.array([0.0, theta[2], theta[3]])
    return theta[0] * lm + theta[1] * lk + sesgo


def ajustar_1x2(modelo: np.ndarray, mercado: np.ndarray, R: np.ndarray,
                penalizacion: float = 1e-3) -> np.ndarray:
    """theta = [w_modelo, w_mercado, sesgo_empate, sesgo_visitante].

    Una penalizacion minima (ridge sobre los sesgos) evita soluciones
    degeneradas cuando hay muy pocos partidos.
    """
    lm, lk = _log(modelo), _log(mercado)

    def objetivo(theta: np.ndarray) -> tuple[float, np.ndarray]:
        P = _softmax(_puntaje_1x2(theta, lm, lk))
        perdida = -np.log(np.clip((P * R).sum(axis=1), EPS, 1.0)).mean()
        residuo = P - R                                   # d perdida / d logit, por partido
        grad = np.array([(residuo * lm).sum(axis=1).mean(), (residuo * lk).sum(axis=1).mean(),
                         residuo[:, 1].mean(), residuo[:, 2].mean()])
        perdida += penalizacion * (theta[2] ** 2 + theta[3] ** 2)
        grad[2] += 2 * penalizacion * theta[2]
        grad[3] += 2 * penalizacion * theta[3]
        return float(perdida), grad

    res = minimize(objetivo, x0=np.array([0.0, 1.0, 0.0, 0.0]), jac=True, method="BFGS")
    return res.x


def predecir_1x2(theta: np.ndarray, modelo: np.ndarray, mercado: np.ndarray) -> np.ndarray:
    return _softmax(_puntaje_1x2(theta, _log(modelo), _log(mercado)))


# ---------------------------------------------------------------------- si / no

def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def ajustar_binario(modelo: np.ndarray, mercado: np.ndarray, y: np.ndarray) -> np.ndarray:
    """theta = [a, w_modelo, w_mercado] de logit(q) = a + w_m logit(p) + w_k logit(m)."""
    X = np.column_stack([np.ones_like(modelo), _logit(modelo), _logit(mercado)])

    def objetivo(theta: np.ndarray) -> tuple[float, np.ndarray]:
        q = np.clip(1 / (1 + np.exp(-(X @ theta))), 1e-12, 1 - 1e-12)
        perdida = -np.mean(y * np.log(q) + (1 - y) * np.log(1 - q))
        return float(perdida), X.T @ (q - y) / len(y)

    return minimize(objetivo, x0=np.array([0.0, 0.0, 1.0]), jac=True, method="BFGS").x


def predecir_binario(theta: np.ndarray, modelo: np.ndarray, mercado: np.ndarray) -> np.ndarray:
    X = np.column_stack([np.ones_like(modelo), _logit(modelo), _logit(mercado)])
    return 1 / (1 + np.exp(-(X @ theta)))


# --------------------------------------------------------------- walk-forward

def por_temporada(detalle: list[dict], prefijo_mercado: str = "m", mercado_binario: bool = False,
                  evaluar: set[str] | None = None, minimo_temporadas: int = 3):
    """Combina modelo y mercado temporada a temporada, sin ver el futuro.

    Devuelve (filas, pesos): las filas combinadas (solo partidos con cuota, de
    las temporadas evaluadas, con `p_local/p_empate/p_visitante` ya mezcladas
    -- o `p_mas_25` si `mercado_binario`) y el vector de pesos que se uso en
    cada temporada.

    prefijo_mercado  'm' (cuota pre-partido) o 'c' (cuota de cierre real).
    """
    cols_mercado = ["m_mas_25"] if mercado_binario else [f"{prefijo_mercado}_{k}"
                                                          for k in ("local", "empate", "visitante")]
    con = [f for f in detalle if all(f[c] is not None for c in cols_mercado)
           and (not mercado_binario or f["p_mas_25"] is not None)]
    temporadas = sorted({f["temporada"] for f in con})
    objetivo = [t for i, t in enumerate(temporadas)
                if i >= minimo_temporadas and (evaluar is None or t in evaluar)]
    temporada = np.array([f["temporada"] for f in con])
    gl = np.array([f["goles_local"] for f in con], dtype=float)
    gv = np.array([f["goles_visitante"] for f in con], dtype=float)
    mercado = np.array([[f[c] for c in cols_mercado] for f in con])

    if mercado_binario:
        modelo = np.array([f["p_mas_25"] for f in con])
        y = (gl + gv > 2.5).astype(float)
    else:
        modelo = np.array([[f["p_local"], f["p_empate"], f["p_visitante"]] for f in con])
        R = np.eye(3)[np.where(gl > gv, 0, np.where(gl == gv, 1, 2))]

    filas: list[dict] = []
    pesos: dict[str, np.ndarray] = {}
    for t in objetivo:
        pasado = np.array([x < t for x in temporada])
        ahora = temporada == t
        if mercado_binario:
            theta = ajustar_binario(modelo[pasado], mercado[pasado, 0], y[pasado])
            nuevo = predecir_binario(theta, modelo[ahora], mercado[ahora, 0])
        else:
            theta = ajustar_1x2(modelo[pasado], mercado[pasado], R[pasado])
            nuevo = predecir_1x2(theta, modelo[ahora], mercado[ahora])
        pesos[t] = theta
        for fila, valores in zip((f for f, esta in zip(con, ahora) if esta), nuevo):
            copia = dict(fila)
            if mercado_binario:
                copia["p_mas_25"] = float(valores)
            else:
                copia["p_local"], copia["p_empate"], copia["p_visitante"] = map(float, valores)
            filas.append(copia)
    return filas, pesos
