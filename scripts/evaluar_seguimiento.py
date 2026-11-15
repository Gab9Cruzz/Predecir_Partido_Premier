#!/usr/bin/env python
"""Metricas en vivo a partir de la hoja de seguimiento manual.

    python scripts/evaluar_seguimiento.py
    python scripts/evaluar_seguimiento.py otra/ruta.csv

Lee datos/seguimiento_predicciones.csv -- las predicciones anotadas a mano
antes de cada partido de 2026/27, con el resultado real -- y recalcula todas
las metricas desde las probabilidades y los goles. Las columnas "Acierto ..."
de la hoja NO se usan: se recalculan aca, para no arrastrar errores de
formula o de transcripcion.

Ojo con el tamano de la muestra: con unas decenas de partidos casi cualquier
patron cabe dentro del ruido (por eso cada cifra clave va con su intervalo).
Lo que se vea aca es una hipotesis para contrastar en el backtest historico,
no una conclusion.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from futbol.evaluacion import (  # noqa: E402
    brier_por_partido,
    ic_bootstrap,
    logloss_por_partido,
    rps_por_partido,
)

RUTA_POR_DEFECTO = RAIZ / "datos" / "seguimiento_predicciones.csv"


def _numero(texto: str) -> float:
    texto = (texto or "").strip().replace(",", ".")
    return float(texto) if texto else float("nan")


def leer(ruta: Path) -> list[dict]:
    """Filas con prediccion y resultado real. Las vacias y la leyenda del
    final de la hoja se saltan."""
    with ruta.open(newline="", encoding="utf-8-sig") as f:
        filas = list(csv.DictReader(f))
    return [
        fila for fila in filas
        if (fila.get("Visitante") or "").strip()
        and (fila.get("Goles reales Local") or "").strip() != ""
        and (fila.get("Prob. Local %") or "").strip() != ""
    ]


def _binario(nombre: str, predicho: np.ndarray, ocurrio: np.ndarray) -> str:
    """Linea de un mercado si/no: media predicha, frecuencia real y Brier
    contra el de predecir siempre la frecuencia real (la "constante")."""
    con_dato = ~np.isnan(predicho)
    p, y = predicho[con_dato], ocurrio[con_dato].astype(float)
    brier = float(((p - y) ** 2).mean())
    constante = float(((y.mean() - y) ** 2).mean())
    juicio = "peor que una constante" if brier > constante else "mejor que una constante"
    falta = f"  [{(~con_dato).sum()} sin dato]" if (~con_dato).any() else ""
    return (f"  {nombre:<14} predicho {p.mean():>6.1%}   real {y.mean():>6.1%}   "
            f"Brier {brier:.3f} (constante {constante:.3f}: {juicio}){falta}")


def informe(filas: list[dict]) -> str:
    n = len(filas)
    col = lambda nombre: np.array([_numero(f[nombre]) for f in filas])  # noqa: E731

    P = np.column_stack([col("Prob. Local %"), col("Prob. Empate %"),
                         col("Prob. Visitante %")]) / 100
    P = P / P.sum(axis=1, keepdims=True)       # la hoja redondea a un decimal
    gl, gv = col("Goles reales Local"), col("Goles reales Visitante")
    clase = np.where(gl > gv, 0, np.where(gl == gv, 1, 2))
    R = np.eye(3)[clase]
    azar = np.full_like(P, 1 / 3)

    rps = rps_por_partido(P, R)
    _, rps_lo, rps_hi = ic_bootstrap(rps)
    frecuencia = R.mean(axis=0)
    error_empate = 1.96 * np.sqrt(frecuencia[1] * (1 - frecuencia[1]) / n)
    parejos = np.abs(P[:, 0] - P[:, 2]) < 0.10
    xg_l, xg_v = col("xG Local"), col("xG Visitante")
    top = [f["Marcador top (predicho)"].strip() for f in filas]
    real = [f"{int(a)}-{int(b)}" for a, b in zip(gl, gv)]

    fechas = sorted(f["Fecha registro"] for f in filas)
    lineas = [
        f"Seguimiento en vivo: {n} partidos ({fechas[0]} -> {fechas[-1]})",
        "",
        "1X2",
        f"  RPS            {rps.mean():.4f}   IC95 [{rps_lo:.4f}, {rps_hi:.4f}]"
        f"   (azar {rps_por_partido(azar, R).mean():.4f})",
        f"  LogLoss        {logloss_por_partido(P, R).mean():.3f}    "
        f"Brier {brier_por_partido(P, R).mean():.3f}",
        f"  Acierto        {(P.argmax(axis=1) == clase).mean():.1%}",
        "  Frecuencia real L/E/V       " + " / ".join(f"{x:.1%}" for x in frecuencia),
        "  Probabilidad media predicha " + " / ".join(f"{x:.1%}" for x in P.mean(axis=0)),
        f"  Empates: {int(R[:, 1].sum())} reales ({frecuencia[1]:.1%} ± {error_empate:.1%}); "
        f"el empate fue la opcion mas probable en {int((P.argmax(axis=1) == 1).sum())} de {n}",
        f"  Partidos parejos (|pL-pV| < 0.10): {int(parejos.sum())}, "
        + (f"de los cuales {R[parejos, 1].mean():.0%} termino en empate "
           f"(predicho {P[parejos, 1].mean():.1%})" if parejos.any() else "ninguno"),
        "",
        "Goles",
        f"  Reales por partido {np.mean(gl + gv):.2f}  /  esperados {np.mean(xg_l + xg_v):.2f}"
        f"   (local {xg_l.mean() - gl.mean():+.2f}, visitante {xg_v.mean() - gv.mean():+.2f})",
        _binario("+1.5 goles", col("Prob. +1.5 goles %") / 100, gl + gv > 1.5),
        _binario("+2.5 goles", col("Prob. +2.5 goles %") / 100, gl + gv > 2.5),
        _binario("+3.5 goles", col("Prob. +3.5 goles %") / 100, gl + gv > 3.5),
        _binario("Ambos marcan", col("Prob. Ambos Marcan %") / 100, (gl > 0) & (gv > 0)),
        _binario("Local -1.5", col("Prob. Local -1.5 %") / 100, gl - gv > 1.5),
        "",
        "Marcador exacto",
        f"  El marcador top fue \"1-1\" en {top.count('1-1')} de {n} partidos; "
        f"acierto de marcador exacto {np.mean([a == b for a, b in zip(top, real)]):.1%}",
        "",
        "Calibracion (las tres probabilidades 1X2 juntas)",
        f"  {'tramo':<10}{'n':>5}{'predicho':>11}{'observado':>11}",
    ]
    p, y = P.ravel(), R.ravel()
    for lo, hi in ((0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 1.0)):
        mask = (p >= lo) & ((p < hi) if hi < 1.0 else (p <= hi))
        if mask.any():
            lineas.append(f"  {f'{lo:.0%}-{hi:.0%}':<10}{int(mask.sum()):>5}"
                          f"{p[mask].mean():>10.1%}{y[mask].mean():>11.1%}")
    lineas += [
        "",
        f"Con {n} partidos, cada cifra de arriba es una hipotesis, no una conclusion:",
        "hay que contrastarla en el backtest historico (python predecir.py backtest --protocolo dev).",
    ]
    return "\n".join(lineas)


def main() -> None:
    ruta = Path(sys.argv[1]) if len(sys.argv) > 1 else RUTA_POR_DEFECTO
    if not ruta.exists():
        print(f"\nNo encuentro {ruta}.\n")
        sys.exit(1)
    filas = leer(ruta)
    if not filas:
        print(f"\n{ruta} no tiene ninguna fila con prediccion y resultado.\n")
        sys.exit(1)
    print()
    print(informe(filas))
    print()


if __name__ == "__main__":
    main()
