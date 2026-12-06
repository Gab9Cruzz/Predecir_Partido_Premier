#!/usr/bin/env python
"""Protocolo de origen movil (D-01 de docs/DECISIONS.md) para los experimentos.

    python scripts/origen_movil.py --experimento linea-base --candidato actual: --refit 28 --procesos 4
    python scripts/origen_movil.py --experimento dos-escalas --candidato actual: \\
        --candidato "a:xi_nivel=0.008,regularizacion_nivel=10" --refit 28 --procesos 4

Cada candidato es "nombre:clave=valor,clave=valor" (argumentos de DixonColes;
"actual:" es la configuracion por defecto). El primero debe ser la
configuracion actual: gana los empates.

Para cada candidato corre un backtest walk-forward de Premier League (entrena
con Premier + Championship, correccion de ascenso) que puntua 2002/03 a
2025/26, y guarda el detalle en resultados/origen_movil/ (si ya existe para
la misma configuracion, reajuste y datos, no se recalcula). Despues elige,
para cada temporada S de 2018/19 a 2025/26, el candidato con mejor RPS en
las temporadas anteriores a S y puntua S con el (detalle "cosido").

Imprime: tabla por temporada, agregado con IC del procedimiento contra la
configuracion actual y contra el mercado, ECE, subtotales 2018/19-2022/23 y
2023/24-2025/26, y la configuracion que el procedimiento elegiria para
2026/27. 2026/27 nunca se puntua.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "BD_SQLITE"))

from futbol import evaluacion  # noqa: E402
from futbol.backtest import ejecutar, seleccion_origen_movil  # noqa: E402
from futbol.fuentes import bd_local  # noqa: E402
from futbol.modelo.dixon_coles import REGULARIZACION_POR_DEFECTO, XI_POR_DEFECTO  # noqa: E402

LIGA = "E0"
# La misma que predecir.py (no se importa de alli para no cargar la CLI).
CORRECCION_ASCENSO = (-0.043, -0.063)
CARPETA = RAIZ / "resultados" / "origen_movil"
SUBTOTALES = (("2018/19-2022/23", "2018/2019", "2022/2023"),
              ("2023/24-2025/26", "2023/2024", "2025/2026"))
TEMPORADA_EN_CURSO = "2026/2027"


def _valor(texto: str):
    """'0.5' -> 0.5, '10' -> 10, 'None'/'True'/'False' -> objeto, otro -> texto."""
    especiales = {"None": None, "True": True, "False": False}
    if texto in especiales:
        return especiales[texto]
    for tipo in (int, float):
        try:
            return tipo(texto)
        except ValueError:
            pass
    return texto


def parsear_candidato(texto: str) -> tuple[str, dict]:
    """'nombre:a=1,b=0.5' -> ('nombre', {'a': 1, 'b': 0.5})."""
    nombre, separador, resto = texto.partition(":")
    if not separador or not nombre:
        raise ValueError(f"Candidato mal escrito: {texto!r} (usa 'nombre:clave=valor,...')")
    config = {}
    for par in filter(None, (p.strip() for p in resto.split(","))):
        clave, igual, valor = par.partition("=")
        if not igual:
            raise ValueError(f"Opcion mal escrita en {texto!r}: {par!r}")
        config[clave.strip()] = _valor(valor.strip())
    return nombre, config


def huella(config: dict, refit: int, dias_minimos: int, jugados: list) -> str:
    """Identifica una corrida: configuracion, reajuste y los datos usados."""
    datos = {"n": len(jugados), "ultima": str(max(p.fecha for p in jugados)),
             "goles": int(sum(p.goles_local + p.goles_visitante for p in jugados))}
    texto = json.dumps({"config": config, "refit": refit, "dias_minimos": dias_minimos,
                        "correccion": CORRECCION_ASCENSO, "datos": datos}, sort_keys=True)
    return hashlib.sha1(texto.encode()).hexdigest()[:16]


def detalle_candidato(nombre: str, config: dict, partidos: list, refit: int,
                      dias_minimos: int, procesos: int) -> list[dict]:
    """Detalle walk-forward del candidato (de la cache si ya existe)."""
    jugados = [p for p in partidos if p.jugado]
    ruta = CARPETA / f"{huella(config, refit, dias_minimos, jugados)}.csv"
    if ruta.exists():
        print(f"  {nombre}: cache {ruta.relative_to(RAIZ)}")
        return evaluacion.cargar_detalle(ruta)
    temporadas = evaluacion.temporadas_del_protocolo(
        "origen-movil", {p.temporada for p in partidos})
    opciones = dict(config)
    xi = opciones.pop("xi", XI_POR_DEFECTO)
    regularizacion = opciones.pop("regularizacion", REGULARIZACION_POR_DEFECTO)
    inicio = time.perf_counter()
    resultado = ejecutar(partidos, xi=xi, regularizacion=regularizacion,
                         dias_minimos=dias_minimos, refit_cada_dias=refit, verboso=False,
                         evaluar_ligas={LIGA}, correccion_ascenso=CORRECCION_ASCENSO,
                         evaluar_temporadas=temporadas, opciones=opciones, procesos=procesos)
    segundos = time.perf_counter() - inicio
    evaluacion.guardar_detalle(resultado.detalle, ruta)
    with ruta.with_suffix(".json").open("w", encoding="utf-8") as f:
        json.dump({"candidato": nombre, "config": config, "refit": refit,
                   "dias_minimos": dias_minimos, "segundos": round(segundos, 1),
                   "partidos": len(resultado.detalle)}, f, indent=2)
    print(f"  {nombre}: {len(resultado.detalle)} partidos en {segundos / 60:.1f} min "
          f"-> {ruta.relative_to(RAIZ)}")
    # Se recarga desde el CSV para que las corridas nuevas y las de la cache
    # tengan exactamente los mismos tipos.
    return evaluacion.cargar_detalle(ruta)


# ------------------------------------------------------------------- informe

def _rps(filas: list[dict], prefijo: str = "p") -> np.ndarray:
    return evaluacion.rps_por_partido(evaluacion._trio(filas, prefijo), evaluacion._reales(filas))


def _pares(cosido: list[dict], actual: list[dict]) -> tuple[list[dict], list[dict]]:
    por_clave = {evaluacion._clave(f): f for f in actual}
    pares = [(f, por_clave[evaluacion._clave(f)]) for f in cosido
             if evaluacion._clave(f) in por_clave]
    return [a for a, _ in pares], [b for _, b in pares]


def _contra_mercado(filas: list[dict], prefijo: str) -> tuple[int, tuple | None, float | None]:
    M = evaluacion._trio(filas, prefijo)
    con = ~np.isnan(M).any(axis=1)
    if not con.any():
        return 0, None, None
    R = evaluacion._reales(filas)[con]
    rps_mercado = evaluacion.rps_por_partido(M[con], R)
    return int(con.sum()), evaluacion.ic_bootstrap(_rps(filas)[con] - rps_mercado), \
        float(rps_mercado.mean())


def _ece(filas: list[dict]) -> tuple[float, float, float]:
    goles = evaluacion._columna(filas, "goles_local") + evaluacion._columna(filas, "goles_visitante")
    ambos = ((evaluacion._columna(filas, "goles_local") > 0)
             & (evaluacion._columna(filas, "goles_visitante") > 0)).astype(float)
    return (evaluacion.ece(evaluacion._trio(filas, "p"), evaluacion._reales(filas)),
            evaluacion.ece(evaluacion._columna(filas, "p_mas_25"), (goles > 2.5).astype(float)),
            evaluacion.ece(evaluacion._columna(filas, "p_ambos_marcan"), ambos))


def informe(detalles: dict[str, list[dict]], configs: dict[str, dict], nombre_actual: str) -> None:
    objetivo = list(evaluacion.TEMPORADAS_ORIGEN_MOVIL)
    cosido, elegidos = seleccion_origen_movil(
        detalles, objetivo, evaluacion.PRIMERA_TEMPORADA_SELECCION)
    proc, actual = _pares(cosido, detalles[nombre_actual])

    print(f"\n{'temporada':<11}{'n':>5}{'RPS proc.':>11}{'RPS actual':>12}{'RPS mercado':>13}"
          f"{'RPS cierre':>12}   elegido")
    for temporada in objetivo:
        p = [f for f in proc if f["temporada"] == temporada]
        a = [f for f in actual if f["temporada"] == temporada]
        _, _, mercado = _contra_mercado(p, "m")
        _, _, cierre = _contra_mercado(p, "c")
        texto_m = f"{mercado:>13.4f}" if mercado is not None else f"{'-':>13}"
        texto_c = f"{cierre:>12.4f}" if cierre is not None else f"{'-':>12}"
        print(f"{temporada:<11}{len(p):>5}{_rps(p).mean():>11.4f}{_rps(a).mean():>12.4f}"
              f"{texto_m}{texto_c}   {elegidos[temporada]}")

    print(f"\nAgregado 2018/19-2025/26: {len(proc)} partidos")
    print(f"  RPS procedimiento {_rps(proc).mean():.4f}, actual {_rps(actual).mean():.4f}")
    dif = evaluacion.ic_bootstrap(_rps(proc) - _rps(actual))
    print(f"  procedimiento - actual : {evaluacion._ic(dif)}")
    for etiqueta, prefijo in (("pre-partido", "m"), ("cierre", "c")):
        n, ic, mercado = _contra_mercado(proc, prefijo)
        if ic is not None:
            print(f"  procedimiento - mercado {etiqueta} ({n} partidos, mercado {mercado:.4f}): "
                  f"{evaluacion._ic(ic)}")
    for etiqueta, filas in (("procedimiento", proc), ("actual", actual)):
        e1, e25, eam = _ece(filas)
        print(f"  ECE {etiqueta:<14} 1X2 {e1:.4f}   +2.5 {e25:.4f}   ambos marcan {eam:.4f}")
    for etiqueta, desde, hasta in SUBTOTALES:
        p = [f for f in proc if desde <= f["temporada"] <= hasta]
        a = [f for f in actual if desde <= f["temporada"] <= hasta]
        print(f"  subtotal {etiqueta} ({len(p)} partidos): procedimiento - actual "
              f"{evaluacion._ic(evaluacion.ic_bootstrap(_rps(p) - _rps(a)))}")
    print(f"  Veredicto por RPS: {evaluacion._veredicto(dif)}")

    # Lo que se adoptaria en produccion: lo elegido con todo hasta 2025/26.
    _, para_2026 = seleccion_origen_movil(
        detalles, [TEMPORADA_EN_CURSO], evaluacion.PRIMERA_TEMPORADA_SELECCION)
    elegido = para_2026[TEMPORADA_EN_CURSO]
    print(f"\nConfiguracion que el procedimiento elegiria para {TEMPORADA_EN_CURSO}: "
          f"{elegido} {configs[elegido] or '(por defecto)'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Protocolo de origen movil (D-01).")
    parser.add_argument("--experimento", required=True)
    parser.add_argument("--candidato", action="append", required=True,
                        help="nombre:clave=valor,... (el primero, la configuracion actual)")
    parser.add_argument("--refit", type=int, default=28)
    parser.add_argument("--dias-minimos", type=int, default=400, dest="dias_minimos")
    parser.add_argument("--procesos", type=int, default=1)
    args = parser.parse_args()

    candidatos = [parsear_candidato(c) for c in args.candidato]
    nombres = [n for n, _ in candidatos]
    if len(set(nombres)) != len(nombres):
        parser.error("Hay candidatos con el mismo nombre.")
    configs = dict(candidatos)

    partidos = bd_local.cargar_para_ajuste()
    print(f"Experimento {args.experimento}: {len(candidatos)} candidato(s), reajuste cada "
          f"{args.refit} dias, {len(partidos)} partidos cargados "
          f"({partidos[0].fecha} -> {partidos[-1].fecha})")
    inicio = time.perf_counter()
    detalles = {nombre: detalle_candidato(nombre, config, partidos, args.refit,
                                          args.dias_minimos, args.procesos)
                for nombre, config in candidatos}
    informe(detalles, configs, nombres[0])
    print(f"\nTiempo de pared total: {(time.perf_counter() - inicio) / 60:.1f} min")


if __name__ == "__main__":
    main()
