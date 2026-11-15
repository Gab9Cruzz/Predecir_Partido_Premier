#!/usr/bin/env python
"""Re-estima la correccion de recien ascendidos SOLO con desarrollo.

    python scripts/estimar_ascenso.py resultados/base_dev.csv

CORRECCION_ASCENSO = (-0.043, -0.063) se midio "sobre 75 casos historicos
(2001-2026)", es decir, con datos que incluyen las temporadas del hold-out
(2023/24 a 2025/26). Aca se vuelve a medir usando unicamente partidos de
desarrollo, a partir del detalle de un backtest hecho CON esa correccion: se
la deshace para recuperar las lambdas sin corregir y se ajusta, por Poisson,

    log lambda_equipo = log lambda_sin_corregir + da * [anota un ascendido]
                                                - dd * [recibe un ascendido]

con la misma convencion que `DixonColes.predecir` (da = ajuste del ataque, dd =
ajuste de la defensa). Imprime las estimaciones con su error estandar.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from futbol import evaluacion  # noqa: E402
from futbol.fuentes import bd_local  # noqa: E402
from futbol.modelo.ascenso import mapa_ascendidos  # noqa: E402

CORRECCION_APLICADA = (-0.043, -0.063)


def estimar(detalle: list[dict], ascendidos: dict[str, set[str]],
            aplicada: tuple[float, float] = CORRECCION_APLICADA):
    """((da, dd), (ee_da, ee_dd), n_observaciones) de un Poisson con offset."""
    da0, dd0 = aplicada
    y, offset, x1, x2 = [], [], [], []
    for f in detalle:
        asc = ascendidos.get(f["temporada"], set())
        local_asc, visita_asc = f["local"] in asc, f["visitante"] in asc
        if not (local_asc or visita_asc):
            continue
        # Se deshace lo que el backtest ya habia aplicado a cada lambda.
        lh = f["xg_local"] / np.exp(da0 * local_asc - dd0 * visita_asc)
        la = f["xg_visitante"] / np.exp(da0 * visita_asc - dd0 * local_asc)
        for goles, lam, anota, recibe in ((f["goles_local"], lh, local_asc, visita_asc),
                                          (f["goles_visitante"], la, visita_asc, local_asc)):
            y.append(goles)
            offset.append(np.log(lam))
            x1.append(float(anota))
            x2.append(-float(recibe))
    y, offset = np.array(y, float), np.array(offset)
    X = np.column_stack([x1, x2])
    theta = np.zeros(2)
    for _ in range(50):                               # Newton-Raphson
        mu = np.exp(offset + X @ theta)
        paso = np.linalg.solve(X.T @ (X * mu[:, None]), X.T @ (y - mu))
        theta += paso
        if np.abs(paso).max() < 1e-10:
            break
    cov = np.linalg.inv(X.T @ (X * np.exp(offset + X @ theta)[:, None]))
    return tuple(theta), tuple(np.sqrt(np.diag(cov))), len(y)


def main() -> None:
    ruta = sys.argv[1] if len(sys.argv) > 1 else "resultados/base_dev.csv"
    detalle = evaluacion.cargar_detalle(ruta)
    if any(f["temporada"] in evaluacion.TEMPORADAS_HOLDOUT for f in detalle):
        sys.exit("El detalle incluye temporadas del hold-out: este script es solo para desarrollo.")
    ascendidos = mapa_ascendidos(bd_local.cargar_para_ajuste())
    (da, dd), (ee_da, ee_dd), n = estimar(detalle, ascendidos)
    casos = sum(len(v) for t, v in ascendidos.items() if t in {f["temporada"] for f in detalle})
    print(f"\nRecien ascendidos en las temporadas del detalle: {casos} equipo-temporadas "
          f"({n} observaciones de goles)")
    print(f"  ataque  (da): {da:+.3f}  ± {1.96 * ee_da:.3f}   (la corrida ya aplicaba {CORRECCION_APLICADA[0]:+.3f})")
    print(f"  defensa (dd): {dd:+.3f}  ± {1.96 * ee_dd:.3f}   (la corrida ya aplicaba {CORRECCION_APLICADA[1]:+.3f})")
    print("  Estas son las estimaciones de la correccion TOTAL, no un residuo sobre la aplicada.\n")


if __name__ == "__main__":
    main()
