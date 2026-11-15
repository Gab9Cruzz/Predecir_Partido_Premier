#!/usr/bin/env python
"""Barrido de hiperparametros u opciones del modelo SOLO sobre desarrollo.

    python scripts/barrido.py "base" "regularizacion_estilo=4" "xi=0.003,regularizacion=1"

Cada argumento es una configuracion: pares clave=valor separados por comas
("base" = el modelo base, sin cambios). `xi` y `regularizacion` son los
hiperparametros de siempre; `sin_ascenso=True` o `ascenso_da=..,ascenso_dd=..`
cambian la correccion de recien ascendidos; cualquier otra clave se pasa tal
cual a DixonColes (las opciones experimentales de docs/experimentos.md).

La PRIMERA configuracion es la referencia: para cada una se imprime el RPS y
la diferencia contra ella con su error estandar. Es una herramienta para
ELEGIR valores (por eso reajusta cada 28 dias por defecto y no cada 7): la
comparacion de verdad, con intervalo bootstrap, se hace despues con
`predecir.py backtest --protocolo dev --comparar`.

Solo puntua temporadas de desarrollo; el hold-out no se puede pedir desde aca.
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from futbol import evaluacion  # noqa: E402
from futbol.backtest import ejecutar  # noqa: E402
from futbol.fuentes import bd_local  # noqa: E402
from futbol.modelo.dixon_coles import REGULARIZACION_POR_DEFECTO, XI_POR_DEFECTO  # noqa: E402

# Igual que predecir.py: ver el comentario de CORRECCION_ASCENSO alli.
CORRECCION_ASCENSO = (-0.043, -0.063)


def parsear(configuracion: str) -> dict:
    if configuracion.strip() in ("", "base"):
        return {}
    pares = {}
    for trozo in configuracion.split(","):
        clave, _, valor = trozo.partition("=")
        try:
            pares[clave.strip()] = ast.literal_eval(valor.strip())
        except (ValueError, SyntaxError):
            pares[clave.strip()] = valor.strip()
    return pares


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("configuraciones", nargs="+", metavar="CONFIG")
    parser.add_argument("--refit", type=int, default=28, help="dias entre reajustes")
    parser.add_argument("--procesos", type=int, default=4)
    parser.add_argument("--sin-ascenso", action="store_true",
                        help="no aplicar la correccion de recien ascendidos")
    args = parser.parse_args()

    partidos = bd_local.cargar_para_ajuste()
    temporadas = evaluacion.temporadas_del_protocolo("dev", {p.temporada for p in partidos})
    print(f"Barrido sobre desarrollo ({min(temporadas)} a {max(temporadas)}), "
          f"reajuste cada {args.refit} dias\n")
    print(f"{'configuracion':<46}{'RPS':>9}{'LogLoss':>9}{'dRPS':>10}{'(ee)':>9}")

    referencia = None
    for configuracion in args.configuraciones:
        opciones = parsear(configuracion)
        xi = opciones.pop("xi", XI_POR_DEFECTO)
        regularizacion = opciones.pop("regularizacion", REGULARIZACION_POR_DEFECTO)
        correccion = None if args.sin_ascenso else CORRECCION_ASCENSO
        if opciones.pop("sin_ascenso", False):
            correccion = None
        elif "ascenso_da" in opciones or "ascenso_dd" in opciones:
            correccion = (opciones.pop("ascenso_da", CORRECCION_ASCENSO[0]),
                          opciones.pop("ascenso_dd", CORRECCION_ASCENSO[1]))
        res = ejecutar(partidos, xi=xi, regularizacion=regularizacion, refit_cada_dias=args.refit,
                       evaluar_ligas={"E0"}, evaluar_temporadas=temporadas, verboso=False,
                       correccion_ascenso=correccion, opciones=opciones, procesos=args.procesos)
        P = np.array([[f["p_local"], f["p_empate"], f["p_visitante"]] for f in res.detalle])
        R = evaluacion._reales(res.detalle)
        rps = evaluacion.rps_por_partido(P, R)
        ll = evaluacion.logloss_por_partido(P, R)
        if referencia is None:
            referencia = rps
            dif = "(ref.)"
            ee = ""
        else:
            d = rps - referencia
            dif, ee = f"{d.mean():+.5f}", f"{d.std(ddof=1) / np.sqrt(d.size):.5f}"
        print(f"{configuracion:<46}{rps.mean():>9.5f}{ll.mean():>9.4f}{dif:>10}{ee:>9}", flush=True)


if __name__ == "__main__":
    main()
