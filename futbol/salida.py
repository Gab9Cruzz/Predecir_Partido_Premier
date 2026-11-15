"""Lo que se muestra de una prediccion, mas alla de las tres probabilidades.

El marcador mas probable casi siempre es "1-1" o "1-0" y aporta poco: aqui
se calculan cosas mas utiles (los tres marcadores mas probables con su
probabilidad acumulada, la distribucion de goles totales) y los avisos
cuando el modelo y el mercado discrepan mucho.
"""

from __future__ import annotations

import numpy as np

# Cuanto tienen que discrepar modelo y mercado (en puntos de probabilidad, en
# la salida donde mas difieren) para avisar. Salen del backtest de desarrollo
# (7.980 partidos con cuota, modelo base):
#   * discrepan >= 10 puntos en el 13% de los partidos; en ellos el mercado
#     tuvo mejor RPS en el 64% de los casos (0.1785 contra 0.1900);
#   * discrepan >= 15 puntos en el 2,8%; ahi el mercado gano el 66% de las
#     veces (0.1695 contra 0.1934), y la frecuencia real quedo mas cerca de la
#     probabilidad del mercado (63,3%) que de la del modelo (50,4%).
# Se recalculan en la evaluacion final (docs/experimentos.md).
UMBRAL_DISCREPANCIA = 0.10
UMBRAL_DISCREPANCIA_FUERTE = 0.15


def top_marcadores(matriz: np.ndarray, k: int = 3) -> tuple[list[tuple[str, float]], float]:
    """Los `k` marcadores mas probables y su probabilidad acumulada."""
    n = matriz.shape[0]
    plano = [(f"{i}-{j}", float(matriz[i, j])) for i in range(n) for j in range(matriz.shape[1])]
    plano.sort(key=lambda x: -x[1])
    elegidos = plano[:k]
    return elegidos, float(sum(p for _, p in elegidos))


def distribucion_goles_totales(matriz: np.ndarray, hasta: int = 5) -> list[tuple[str, float]]:
    """P(total de goles = 0, 1, ..., hasta-1, 'hasta o mas')."""
    n = matriz.shape[0]
    totales = np.add.outer(np.arange(n), np.arange(matriz.shape[1]))
    filas = [(str(g), float(matriz[totales == g].sum())) for g in range(hasta)]
    filas.append((f"{hasta}+", float(matriz[totales >= hasta].sum())))
    return filas


def discrepancia(p_modelo, p_mercado) -> tuple[int, float]:
    """(indice del resultado donde mas difieren, diferencia modelo - mercado)."""
    diferencias = np.asarray(p_modelo, dtype=float) - np.asarray(p_mercado, dtype=float)
    k = int(np.argmax(np.abs(diferencias)))
    return k, float(diferencias[k])


def aviso_discrepancia(p_modelo, p_mercado, etiquetas: tuple[str, str, str]) -> str | None:
    """Texto de aviso si modelo y mercado discrepan mucho; None si no."""
    k, dif = discrepancia(p_modelo, p_mercado)
    if abs(dif) < UMBRAL_DISCREPANCIA:
        return None
    fuerte = abs(dif) >= UMBRAL_DISCREPANCIA_FUERTE
    return (
        f"{'DISCREPANCIA FUERTE' if fuerte else 'Discrepancia'}: en '{etiquetas[k]}' el modelo "
        f"da {p_modelo[k]:.0%} y el mercado {p_mercado[k]:.0%} ({dif * 100:+.0f} puntos). "
        + ("En el backtest, con diferencias de 15 puntos o mas, el mercado acerto mas el 66% de "
           "las veces: es mucho mas probable que se equivoque el modelo (una lesion, una rotacion "
           "o una baja que el modelo no ve)."
           if fuerte else
           "En el backtest, con diferencias de 10 puntos o mas, el mercado acerto mas el 64% de "
           "las veces.")
    )
