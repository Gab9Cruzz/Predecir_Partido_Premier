#!/usr/bin/env python
"""Evaluacion final en el hold-out (2023/24, 2024/25 y 2025/26). UNA sola vez.

    python scripts/evaluacion_final.py

Compara, sobre las tres temporadas que nunca se usaron para decidir nada, el
modelo base original, el modelo final y el mercado (cuotas pre-partido y de
cierre), con intervalos bootstrap del 95%. Escribe el informe completo en
docs/holdout_final.md.

CANDADO: si docs/holdout_final.md ya existe, el script se niega a correr. El
hold-out solo mide algo mientras no se use para elegir: repetirlo despues de
mirarlo y retocar el modelo lo convierte en otro conjunto de desarrollo.
Los detalles por partido quedan en resultados/holdout_base.csv y
resultados/holdout_final.csv (no versionados).

Ademas, como control informativo (no para elegir nada), mide si mezclar el modelo
final con el mercado habria ayudado en estas temporadas, usando como pasado el
desarrollo (resultados/combinada.csv, que sale de `predecir.py backtest
--protocolo dev --guardar resultados/combinada.csv`).
"""

from __future__ import annotations

import sys
import time
from datetime import date
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

from analizar_postproceso import analizar  # noqa: E402

from futbol import evaluacion  # noqa: E402
from futbol.backtest import ejecutar  # noqa: E402
from futbol.fuentes import bd_local  # noqa: E402
from futbol.modelo.dixon_coles import CONFIG_BASE, REGULARIZACION_ESTILO_POR_DEFECTO  # noqa: E402
from futbol.modelo.dixon_coles import REGULARIZACION_POR_DEFECTO, XI_POR_DEFECTO  # noqa: E402

INFORME = RAIZ / "docs" / "holdout_final.md"
DETALLE_BASE = RAIZ / "resultados" / "holdout_base.csv"
DETALLE_FINAL = RAIZ / "resultados" / "holdout_final.csv"
DETALLE_DESARROLLO = RAIZ / "resultados" / "combinada.csv"
CORRECCION_ASCENSO = (-0.043, -0.063)       # igual que predecir.py
PROCESOS = 4


def correr(partidos, temporadas, **config) -> list[dict]:
    xi, regularizacion = config.pop("xi"), config.pop("regularizacion")
    return ejecutar(partidos, xi=xi, regularizacion=regularizacion, evaluar_ligas={"E0"},
                    evaluar_temporadas=temporadas, correccion_ascenso=CORRECCION_ASCENSO,
                    opciones=config, procesos=PROCESOS, verboso=False).detalle


def por_temporada(final: list[dict], base: list[dict]) -> list[str]:
    """RPS de cada temporada: base, final y mercado (sobre los partidos con cuota)."""
    lineas = [f"| temporada | partidos | RPS base | RPS final | final − base | RPS mercado (pre) | "
              f"final − mercado |", "|---|---|---|---|---|---|---|"]
    for t in sorted({f["temporada"] for f in final}):
        f_t = [f for f in final if f["temporada"] == t]
        b_t = [f for f in base if f["temporada"] == t]
        R = evaluacion._reales(f_t)
        rf = evaluacion.rps_por_partido(evaluacion._trio(f_t, "p"), R)
        rb = evaluacion.rps_por_partido(evaluacion._trio(b_t, "p"), R)
        M = evaluacion._trio(f_t, "m")
        con = ~np.isnan(M).any(axis=1)
        rm = evaluacion.rps_por_partido(M[con], R[con])
        lineas.append(f"| {t} | {len(f_t)} | {rb.mean():.4f} | {rf.mean():.4f} | "
                      f"{rf.mean() - rb.mean():+.4f} | {rm.mean():.4f} | {rf[con].mean() - rm.mean():+.4f} |")
    return lineas


def main() -> None:
    if INFORME.exists():
        print(f"\nEl hold-out ya se evaluo: {INFORME.relative_to(RAIZ)}.\n"
              "Repetirlo despues de mirarlo lo contamina. Si de verdad hace falta, borra ese\n"
              "archivo a mano y dejalo escrito en docs/experimentos.md.\n")
        sys.exit(2)
    if not DETALLE_DESARROLLO.exists():
        sys.exit(f"Falta {DETALLE_DESARROLLO.relative_to(RAIZ)}: corre antes\n"
                 "  python predecir.py backtest --protocolo dev --procesos 4 "
                 "--guardar resultados/combinada.csv")

    partidos = bd_local.cargar_para_ajuste()
    temporadas = evaluacion.temporadas_del_protocolo("holdout", {p.temporada for p in partidos})
    print(f"\nEvaluacion FINAL en el hold-out: {sorted(temporadas)}")
    inicio = time.time()

    print("  modelo base original ...", flush=True)
    base = correr(partidos, temporadas, **CONFIG_BASE)
    print("  modelo final ...", flush=True)
    final = correr(partidos, temporadas, xi=XI_POR_DEFECTO,
                   regularizacion=REGULARIZACION_POR_DEFECTO,
                   regularizacion_estilo=REGULARIZACION_ESTILO_POR_DEFECTO, poisson_bivariado=True)
    evaluacion.guardar_detalle(base, DETALLE_BASE)
    evaluacion.guardar_detalle(final, DETALLE_FINAL)

    partes = [
        "# Evaluación final en el hold-out",
        "",
        f"Generado el {date.today().isoformat()} por `scripts/evaluacion_final.py`, una sola vez, "
        f"con la configuración congelada en `docs/experimentos.md` (fila 13). Temporadas: "
        f"{', '.join(sorted(temporadas))}. Ningún hiperparámetro, opción ni umbral se eligió "
        "mirando estas temporadas.",
        "",
        "## Modelo final",
        "", "```", evaluacion.informe(final, base=base, titulo="Modelo final contra el modelo base"),
        "```", "",
        "## Modelo base original", "", "```", evaluacion.informe(base, titulo="Modelo base"), "```",
        "", "## Por temporada", "", *por_temporada(final, base), "",
        "## Control informativo: mezclar el modelo final con el mercado", "",
        "Pasado = desarrollo; las temporadas del hold-out se corrigen con lo aprendido antes de ellas.",
        "", "```",
        analizar(sorted(evaluacion.cargar_detalle(DETALLE_DESARROLLO) + final, key=lambda f: f["fecha"]),
                 evaluar={f["temporada"] for f in final}),
        "```", "",
    ]
    INFORME.write_text("\n".join(partes), encoding="utf-8")
    print(f"\nListo en {time.time() - inicio:.0f} s. Informe en {INFORME}\n")
    print("\n".join(partes[5:12]))


if __name__ == "__main__":
    main()
