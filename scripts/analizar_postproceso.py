#!/usr/bin/env python
"""Fase 3: ¿ayuda calibrar el modelo, o mezclarlo con el mercado?

    python scripts/analizar_postproceso.py resultados/base_dev.csv

Lee el detalle por partido de un backtest (`predecir.py backtest --guardar`) y
prueba, siempre walk-forward por temporada (cada temporada se corrige solo
con las anteriores):

  1. calibracion 1X2 por temperatura;
  2. calibracion de mas de 2.5 goles y de ambos marcan (Platt e isotonica);
  3. combinacion modelo + mercado en 1X2 (cuota pre-partido y de cierre);
  4. combinacion modelo + mercado en mas de 2.5 goles.

Cada resultado se compara con el modelo sin corregir y con el mercado, con
intervalo bootstrap del 95%. Un efecto cuyo intervalo cruza el cero no cuenta.

Con --evaluar-holdout DETALLE_HOLDOUT se corrigen las temporadas de ese
archivo usando como pasado el detalle de desarrollo: asi se mide el
post-proceso en el hold-out sin que vea nada de el.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from futbol import calibracion, combinacion, evaluacion  # noqa: E402


def _fila(texto: str, trio: tuple[float, float, float]) -> str:
    media, lo, hi = trio
    veredicto = "MEJORA" if hi < 0 else "EMPEORA" if lo > 0 else "sin diferencia demostrable"
    return f"  {texto:<40}{media:+.5f}  IC95 [{lo:+.5f}, {hi:+.5f}]  {veredicto}"


def _alinear(filas: list[dict], base: list[dict]) -> list[dict]:
    """Las filas de `base` que corresponden a `filas`, en el mismo orden (las
    que no esten en `base` se omiten)."""
    por_clave = {(str(g["fecha"]), g["local"], g["visitante"]): g for g in base}
    return [por_clave[k] for k in ((str(f["fecha"]), f["local"], f["visitante"]) for f in filas)
            if k in por_clave]


def analizar(detalle: list[dict], evaluar: set[str] | None = None,
             minimo_temporadas: int = 3) -> str:
    lineas: list[str] = []
    base = [f for f in detalle if evaluar is None or f["temporada"] in evaluar]
    if evaluar is None:
        base = [f for f in detalle
                if f["temporada"] in sorted({g["temporada"] for g in detalle})[minimo_temporadas:]]
    lineas.append(f"Partidos del detalle: {len(detalle)}; corregidos/evaluados: {len(base)}")

    # ---- 1. temperatura 1X2
    lineas += ["", "1. Calibracion 1X2 por temperatura (p^b, b aprendido con temporadas previas)"]
    corregido = calibracion.por_temporada(detalle, "temperatura", evaluar=evaluar,
                                          minimo_temporadas=minimo_temporadas)
    c = evaluacion.comparar(corregido, base)
    for nombre in ("RPS", "LogLoss", "Brier"):
        lineas.append(_fila(f"corregido - original, {nombre}", c[nombre]))
    lineas.append(f"  ECE 1X2: original {evaluacion.resumir(base)['calibracion']['1X2']['ECE']:.4f}"
                  f" -> corregido {evaluacion.resumir(corregido)['calibracion']['1X2']['ECE']:.4f}")

    # ---- 2. mercados si/no
    for columna, nombre in (("p_mas_25", "+2.5 goles"), ("p_ambos_marcan", "ambos marcan")):
        lineas += ["", f"2. Calibracion de {nombre}"]
        for metodo in ("platt", "isotonica"):
            corregido = calibracion.por_temporada(detalle, metodo, columna, evaluar=evaluar,
                                                  minimo_temporadas=minimo_temporadas)
            c = evaluacion.comparar_binario(corregido, base, columna)
            lineas.append(_fila(f"{metodo}: Brier corregido - original", c["Brier"]))
            lineas.append(f"  {'':<40}ECE {c['ECE_base']:.4f} -> {c['ECE_nuevo']:.4f}")

    # ---- 3. combinacion 1X2
    for prefijo, etiqueta in (("m", "cuota pre-partido"), ("c", "cuota de cierre")):
        lineas += ["", f"3. Combinar modelo + mercado en 1X2 ({etiqueta})"]
        filas, pesos = combinacion.por_temporada(detalle, prefijo, evaluar=evaluar,
                                                 minimo_temporadas=minimo_temporadas)
        if not filas:
            lineas.append("  sin partidos con esa cuota")
            continue
        P_mezcla = evaluacion._trio(filas, "p")
        R = evaluacion._reales(filas)
        M = evaluacion._trio(filas, prefijo)
        rps_mezcla = evaluacion.rps_por_partido(P_mezcla, R)
        rps_mercado = evaluacion.rps_por_partido(M, R)
        lineas.append(f"  {len(filas)} partidos con cuota. RPS: mezcla {rps_mezcla.mean():.4f}, "
                      f"mercado {rps_mercado.mean():.4f}")
        lineas.append(_fila("mezcla - mercado, RPS", evaluacion.ic_bootstrap(rps_mezcla - rps_mercado)))
        solo_modelo = _alinear(filas, base)
        if len(solo_modelo) == len(filas):
            rps_modelo = evaluacion.rps_por_partido(evaluacion._trio(solo_modelo, "p"), R)
            lineas.append(f"  RPS modelo solo {rps_modelo.mean():.4f}")
            lineas.append(_fila("mezcla - modelo solo, RPS",
                                evaluacion.ic_bootstrap(rps_mezcla - rps_modelo)))
            lineas.append(_fila("modelo solo - mercado, RPS",
                                evaluacion.ic_bootstrap(rps_modelo - rps_mercado)))
        theta = np.array(list(pesos.values()))
        lineas.append(f"  peso del modelo (w_modelo) por temporada: media {theta[:, 0].mean():.3f}, "
                      f"min {theta[:, 0].min():.3f}, max {theta[:, 0].max():.3f}")
        lineas.append(f"  peso del mercado (w_mercado):             media {theta[:, 1].mean():.3f}, "
                      f"min {theta[:, 1].min():.3f}, max {theta[:, 1].max():.3f}")
        ultimas = list(pesos.items())[-3:]
        lineas.append("  ultimas temporadas (w_modelo, w_mercado): " + "; ".join(
            f"{t} ({v[0]:.2f}, {v[1]:.2f})" for t, v in ultimas))

    # ---- 4. combinacion +2.5
    lineas += ["", "4. Combinar modelo + mercado en mas de 2.5 goles (cuota pre-partido)"]
    filas, pesos = combinacion.por_temporada(detalle, mercado_binario=True, evaluar=evaluar,
                                             minimo_temporadas=minimo_temporadas)
    if filas:
        gl = evaluacion._columna(filas, "goles_local")
        gv = evaluacion._columna(filas, "goles_visitante")
        y = (gl + gv > 2.5).astype(float)
        q = evaluacion._columna(filas, "m_mas_25")
        p_mezcla = evaluacion._columna(filas, "p_mas_25")
        solo_modelo = _alinear(filas, base)
        p_modelo = np.array([g["p_mas_25"] for g in solo_modelo])
        lineas.append(f"  {len(filas)} partidos con cuota. Brier: mezcla {np.mean((p_mezcla - y) ** 2):.4f}, "
                      f"mercado {np.mean((q - y) ** 2):.4f}"
                      + (f", modelo solo {np.mean((p_modelo - y) ** 2):.4f}" if len(p_modelo) == len(y) else ""))
        lineas.append(_fila("mezcla - mercado, Brier",
                            evaluacion.ic_bootstrap((p_mezcla - y) ** 2 - (q - y) ** 2)))
        if len(p_modelo) == len(y):
            lineas.append(_fila("mezcla - modelo solo, Brier",
                                evaluacion.ic_bootstrap((p_mezcla - y) ** 2 - (p_modelo - y) ** 2)))
        theta = np.array(list(pesos.values()))
        lineas.append(f"  peso del modelo en logit: media {theta[:, 1].mean():.3f}; del mercado: {theta[:, 2].mean():.3f}")
    return "\n".join(lineas)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("detalle", help="CSV de `predecir.py backtest --guardar`")
    parser.add_argument("--evaluar-holdout", metavar="CSV",
                        help="detalle del hold-out: se corrige usando el de desarrollo como pasado")
    args = parser.parse_args()

    detalle = evaluacion.cargar_detalle(args.detalle)
    if args.evaluar_holdout:
        extra = evaluacion.cargar_detalle(args.evaluar_holdout)
        evaluar = {f["temporada"] for f in extra}
        detalle = sorted(detalle + extra, key=lambda f: f["fecha"])
        print(analizar(detalle, evaluar=evaluar))
    else:
        print(analizar(detalle))


if __name__ == "__main__":
    main()
