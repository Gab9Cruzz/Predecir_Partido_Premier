#!/usr/bin/env python
"""Contrafactual walk-forward de la temporada en vivo 2026/27 (solo lectura).

    python scripts/contrafactual_2026.py
    python scripts/contrafactual_2026.py --procesos 4

Para separar el efecto del cambio de modelo del de la muestra, rehace cada
prediccion de Premier League 2026/27 con dos configuraciones -- la base
(`CONFIG_BASE`, la del metodo anterior) y la final (`DixonColes()`) -- como
las habria hecho `predecir.py` en vivo:

  * datos: los partidos jugados ESTRICTAMENTE antes del corte. Si el partido
    tiene una prediccion registrada (de cualquier version), el corte es el
    dia siguiente a la primera prediccion (datos jugados hasta ese dia
    inclusive), sin pasar nunca de la fecha del partido; si no, el corte es
    la fecha del partido;
  * referencia del decaimiento temporal = ultimo partido de los datos (como
    en vivo, no como el backtest);
  * correccion de recien ascendido (`CORRECCION_ASCENSO`). Quien ascendio es
    un hecho de calendario, conocido antes de empezar la temporada.

Imprime, para los partidos jugados del bloque nuevo (registro automatico),
los de la hoja (bloque v1 + bloque nuevo) y todos los de 2026/27: RPS de las
dos configuraciones y del mercado (pre-partido y de cierre) en los mismos
partidos, con IC bootstrap pareado de las diferencias. Despues compara lo
regenerado con lo que quedo registrado en la base. El detalle por partido va
a resultados/contrafactual_2026.csv (ignorado por git).
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "BD_SQLITE"))

from futbol import evaluacion, registro  # noqa: E402
from futbol.backtest import _fila_detalle  # noqa: E402
from futbol.fuentes import bd_local  # noqa: E402
from futbol.fuentes.base import Partido  # noqa: E402
from futbol.modelo.ascenso import mapa_ascendidos  # noqa: E402
from futbol.modelo.dixon_coles import CONFIG_BASE, DixonColes  # noqa: E402
from futbol.modelo.mercado import probabilidades_implicitas  # noqa: E402

TEMPORADA = "2026/2027"
LIGA = "E0"
LIGA_INFERIOR = "E1"
# La misma que predecir.py (no se importa de alli para no cargar la CLI).
CORRECCION_ASCENSO = (-0.043, -0.063)
CONFIGURACIONES = {"base": dict(CONFIG_BASE), "final": {}}
VERSION_V1 = "hoja-manual-v1"
CAMPOS = ("p_local", "p_empate", "p_visitante", "p_mas_15", "p_mas_25", "p_mas_35",
          "p_ambos_marcan", "p_local_menos_15")
TOLERANCIA = 0.01
RUTA_DETALLE = RAIZ / "resultados" / "contrafactual_2026.csv"

Clave = tuple[str, str, str]


def clave(fecha: date | str, local: str, visitante: str) -> Clave:
    return (str(fecha), local, visitante)


def calcular_corte(fecha_partido: date, fechas_prediccion: list[str]) -> date:
    """Primer dia cuyos partidos NO entran en el ajuste.

    Con prediccion registrada: el dia siguiente al de la primera prediccion
    (en vivo se ajusta con todo lo jugado hasta ese dia), sin pasar de la
    fecha del partido. Sin prediccion: la fecha del partido."""
    if not fechas_prediccion:
        return fecha_partido
    primera = min(date.fromisoformat(f[:10]) for f in fechas_prediccion)
    return min(primera + timedelta(days=1), fecha_partido)


def _predecir_grupo(jugados: list[Partido], corte: date, objetivos: list[Partido],
                    configuraciones: dict[str, dict], ascendidos: dict[str, set[str]],
                    correccion: tuple[float, float]) -> tuple[dict[str, list[dict]], list[str]]:
    """Ajusta cada configuracion con los partidos anteriores a `corte` y
    predice `objetivos`. Devuelve las filas por configuracion y los avisos."""
    historico = [p for p in jugados if p.jugado and p.fecha < corte]
    filas: dict[str, list[dict]] = {nombre: [] for nombre in configuraciones}
    avisos: list[str] = []
    for nombre, config in configuraciones.items():
        modelo = DixonColes(**config).ajustar(historico)
        for partido in objetivos:
            subieron = ascendidos.get(partido.temporada, set())
            ajuste_local = correccion if partido.local in subieron else (0.0, 0.0)
            ajuste_visitante = correccion if partido.visitante in subieron else (0.0, 0.0)
            try:
                pred = modelo.predecir(partido.local, partido.visitante, liga=LIGA,
                                       ajuste_local=ajuste_local,
                                       ajuste_visitante=ajuste_visitante)
            except KeyError:
                avisos.append(f"{nombre}: sin historico para {partido.local} - {partido.visitante}")
                continue
            fila = _fila_detalle(partido, pred, modelo)
            if partido.tiene_cuotas:
                fila["m_local"], fila["m_empate"], fila["m_visitante"] = map(
                    float, probabilidades_implicitas(
                        (partido.cuota_local, partido.cuota_empate, partido.cuota_visitante),
                        metodo="potencia"))
            fila["corte"] = str(corte)
            filas[nombre].append(fila)
    return filas, avisos


def contrafactual(jugados: list[Partido], objetivos: list[Partido], cortes: dict[Clave, date],
                  configuraciones: dict[str, dict], ascendidos: dict[str, set[str]],
                  correccion: tuple[float, float] = CORRECCION_ASCENSO,
                  procesos: int = 1) -> tuple[dict[str, list[dict]], list[str]]:
    """Predicciones de `objetivos` con cada configuracion, ajustando una vez
    por corte (los partidos con el mismo corte comparten modelo)."""
    grupos: dict[date, list[Partido]] = {}
    for partido in objetivos:
        corte = cortes[clave(partido.fecha, partido.local, partido.visitante)]
        if corte > partido.fecha:
            raise ValueError(f"Corte {corte} posterior al partido {partido}")
        grupos.setdefault(corte, []).append(partido)

    tareas = [(jugados, corte, grupos[corte], configuraciones, ascendidos, correccion)
              for corte in sorted(grupos)]
    if procesos > 1:
        with ProcessPoolExecutor(max_workers=procesos) as ejecutor:
            resultados = list(ejecutor.map(_predecir_grupo, *zip(*tareas)))
    else:
        resultados = [_predecir_grupo(*tarea) for tarea in tareas]

    salida: dict[str, list[dict]] = {nombre: [] for nombre in configuraciones}
    avisos: list[str] = []
    for filas, avisos_grupo in resultados:
        for nombre, lista in filas.items():
            salida[nombre].extend(lista)
        avisos.extend(avisos_grupo)
    for lista in salida.values():
        lista.sort(key=lambda f: (str(f["fecha"]), f["local"]))
    return salida, avisos


# ------------------------------------------------------------------ informe

def _registradas(conn: sqlite3.Connection) -> list[dict]:
    """Predicciones registradas de 2026/27 (con el partido al que apuntan)."""
    filas = conn.execute(
        f"""SELECT r.version_modelo, r.origen, r.fecha_prediccion, p.fecha,
                   el.nombre, ev.nombre, {", ".join("r." + c for c in CAMPOS)}
            FROM predicciones r
            JOIN partidos p ON p.id = r.partido_id
            JOIN equipos el ON el.id = p.equipo_local_id
            JOIN equipos ev ON ev.id = p.equipo_visitante_id
            WHERE p.temporada = ? AND p.liga = ?""", (TEMPORADA, LIGA)).fetchall()
    return [{"version": v, "origen": o, "fecha_prediccion": fp,
             "clave": clave(f, local, visitante), **dict(zip(CAMPOS, probs))}
            for v, o, fp, f, local, visitante, *probs in filas]


def _rps(filas: list[dict], prefijo: str = "p") -> np.ndarray:
    return evaluacion.rps_por_partido(evaluacion._trio(filas, prefijo), evaluacion._reales(filas))


def _texto_ic(trio: tuple[float, float, float]) -> str:
    return f"{trio[0]:+.4f} [{trio[1]:+.4f}, {trio[2]:+.4f}]"


def _informe_conjunto(nombre: str, claves: set[Clave], detalle: dict[str, list[dict]]) -> None:
    base = [f for f in detalle["base"] if clave(f["fecha"], f["local"], f["visitante"]) in claves
            and f["goles_local"] is not None]
    por_clave = {clave(f["fecha"], f["local"], f["visitante"]): f for f in detalle["final"]}
    pares = [(b, por_clave[clave(b["fecha"], b["local"], b["visitante"])]) for b in base
             if clave(b["fecha"], b["local"], b["visitante"]) in por_clave]
    base = [b for b, _ in pares]
    final = [f for _, f in pares]
    n = len(pares)
    print(f"\n=== {nombre}: {n} partidos jugados ===")
    if not n:
        print("  (sin partidos)")
        return
    rps_base, rps_final = _rps(base), _rps(final)
    print(f"  RPS base   {rps_base.mean():.4f}")
    print(f"  RPS final  {rps_final.mean():.4f}")
    print(f"  final - base            {_texto_ic(evaluacion.ic_bootstrap(rps_final - rps_base))}")
    for etiqueta, prefijo in (("pre-partido", "m"), ("cierre", "c")):
        M = evaluacion._trio(final, prefijo)
        con = ~np.isnan(M).any(axis=1)
        if not con.any():
            print(f"  mercado {etiqueta}: sin cuotas")
            continue
        rps_mercado = evaluacion.rps_por_partido(M[con], evaluacion._reales(final)[con])
        print(f"  mercado {etiqueta} ({int(con.sum())} partidos): RPS {rps_mercado.mean():.4f}")
        print(f"    final - mercado        {_texto_ic(evaluacion.ic_bootstrap(rps_final[con] - rps_mercado))}")
        print(f"    base - mercado         {_texto_ic(evaluacion.ic_bootstrap(rps_base[con] - rps_mercado))}")
    P_base, P_final = evaluacion._trio(base, "p"), evaluacion._trio(final, "p")
    print(f"  diferencia media absoluta 1X2 base/final: "
          f"{np.abs(P_final - P_base).mean() * 100:.2f} puntos "
          f"(maxima {np.abs(P_final - P_base).max() * 100:.2f})")
    real = evaluacion._reales(final).mean(axis=0)
    for etiqueta, P, filas in (("base", P_base, base), ("final", P_final, final)):
        goles = (evaluacion._columna(filas, "xg_local") + evaluacion._columna(filas, "xg_visitante")).mean()
        l, e, v = P.mean(axis=0) * 100
        print(f"  L/E/V predicho {etiqueta:<5} {l:.1f} / {e:.1f} / {v:.1f}%   goles esperados {goles:.2f}")
    goles_reales = (evaluacion._columna(final, "goles_local") + evaluacion._columna(final, "goles_visitante")).mean()
    print(f"  L/E/V real          {real[0] * 100:.1f} / {real[1] * 100:.1f} / {real[2] * 100:.1f}%"
          f"   goles reales {goles_reales:.2f}")


def _peores(claves: set[Clave], detalle: dict[str, list[dict]], k: int = 7) -> None:
    final = [f for f in detalle["final"] if clave(f["fecha"], f["local"], f["visitante"]) in claves
             and f["goles_local"] is not None]
    if not final:
        return
    rps = _rps(final)
    orden = np.argsort(-rps)[:k]
    peores = [final[i] for i in orden]
    print(f"\n=== Los {len(peores)} partidos con peor RPS del modelo final (bloque nuevo) ===")
    M = evaluacion._trio(peores, "m")
    rps_mercado = evaluacion.rps_por_partido(M, evaluacion._reales(peores))
    for fila, r, rm in zip(peores, rps[orden], rps_mercado):
        print(f"  {fila['fecha']}  {fila['local']} {fila['goles_local']}-{fila['goles_visitante']} "
              f"{fila['visitante']:<18} L/E/V {fila['p_local']:.0%}/{fila['p_empate']:.0%}/"
              f"{fila['p_visitante']:.0%}  RPS modelo {r:.3f}  mercado {rm:.3f}")
    print(f"  media en esos {len(peores)}: modelo {rps[orden].mean():.4f}, "
          f"mercado {np.nanmean(rps_mercado):.4f}")


def _coincidencia(registradas: list[dict], detalle: dict[str, list[dict]]) -> None:
    """Diferencia maxima entre lo regenerado y lo registrado: las filas
    automaticas contra la configuracion final; las de la hoja v1 contra la base."""
    print("\n=== Coincidencia con lo registrado (tolerancia 1 punto) ===")
    for etiqueta, condicion, config in (
            ("automaticas vs final", lambda r: r["origen"] == "automatico"
             and not registro.es_candidata(r["version"]), "final"),
            (f"{VERSION_V1} vs base", lambda r: r["version"] == VERSION_V1, "base")):
        regeneradas = {clave(f["fecha"], f["local"], f["visitante"]): f for f in detalle[config]}
        filas = [r for r in registradas if condicion(r)]
        maximas = []
        fuera = []
        for r in filas:
            g = regeneradas.get(r["clave"])
            if g is None:
                fuera.append(f"{r['clave']}: no regenerada")
                continue
            difs = {c: abs(r[c] - g[c]) for c in CAMPOS if r[c] is not None}
            peor = max(difs, key=difs.get)
            maximas.append(difs[peor])
            if difs[peor] > TOLERANCIA:
                fuera.append(f"{r['clave'][0]} {r['clave'][1]} - {r['clave'][2]}: {peor} "
                             f"registrada {r[peor]:.1%}, regenerada {g[peor]:.1%} "
                             f"(prediccion {r['fecha_prediccion'][:10]}, corte {g['corte']})")
        if maximas:
            print(f"  {etiqueta}: {len(filas)} filas, diferencia maxima {max(maximas) * 100:.2f} "
                  f"puntos, mediana {np.median(maximas) * 100:.2f}; {len(fuera)} fuera de tolerancia")
        else:
            print(f"  {etiqueta}: {len(filas)} filas, ninguna regenerada")
        for linea in fuera:
            print(f"    [!] {linea}")


def _guardar(detalle: dict[str, list[dict]], conjuntos: dict[str, set[Clave]]) -> None:
    RUTA_DETALLE.parent.mkdir(parents=True, exist_ok=True)
    filas = []
    for config, lista in detalle.items():
        for f in lista:
            k = clave(f["fecha"], f["local"], f["visitante"])
            filas.append({"configuracion": config, **f,
                          **{f"en_{n}": int(k in c) for n, c in conjuntos.items()}})
    with RUTA_DETALLE.open("w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=list(filas[0]))
        escritor.writeheader()
        escritor.writerows(filas)
    print(f"\nDetalle por partido en {RUTA_DETALLE.relative_to(RAIZ)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Contrafactual walk-forward de 2026/27.")
    parser.add_argument("--procesos", type=int, default=1)
    args = parser.parse_args()

    jugados = bd_local.cargar_para_ajuste()
    proximos = bd_local.cargar_proximos()
    conn = sqlite3.connect(f"{bd_local.DB_PATH.as_uri()}?mode=ro", uri=True)
    registradas = _registradas(conn)
    conn.close()

    fechas_por_partido: dict[Clave, list[str]] = {}
    for r in registradas:
        fechas_por_partido.setdefault(r["clave"], []).append(r["fecha_prediccion"])
    de_temporada = [p for p in jugados + proximos if p.liga == LIGA and p.temporada == TEMPORADA]
    objetivos = [p for p in de_temporada
                 if p.jugado or clave(p.fecha, p.local, p.visitante) in fechas_por_partido]
    cortes = {clave(p.fecha, p.local, p.visitante):
              calcular_corte(p.fecha, fechas_por_partido.get(clave(p.fecha, p.local, p.visitante), []))
              for p in objetivos}
    ascendidos = mapa_ascendidos(jugados + proximos, liga=LIGA, liga_inferior=LIGA_INFERIOR)
    print(f"{len(objetivos)} partidos de {TEMPORADA} a regenerar "
          f"({sum(p.jugado for p in objetivos)} jugados), {len(set(cortes.values()))} cortes distintos; "
          f"ascendidos: {', '.join(sorted(ascendidos.get(TEMPORADA, set())))}")

    detalle, avisos = contrafactual(jugados, objetivos, cortes, CONFIGURACIONES, ascendidos,
                                    procesos=args.procesos)
    for aviso in avisos:
        print(f"[!] {aviso}")

    automaticas = {r["clave"] for r in registradas if r["origen"] == "automatico"}
    hoja_v1 = {r["clave"] for r in registradas if r["version"] == VERSION_V1}
    conjuntos = {"bloque_nuevo": automaticas, "hoja": automaticas | hoja_v1,
                 "temporada": {clave(p.fecha, p.local, p.visitante) for p in objetivos}}
    _informe_conjunto("Bloque nuevo (registro automatico)", conjuntos["bloque_nuevo"], detalle)
    _informe_conjunto("Hoja: bloque v1 + bloque nuevo", conjuntos["hoja"], detalle)
    _informe_conjunto(f"Toda la temporada {TEMPORADA}", conjuntos["temporada"], detalle)
    _peores(conjuntos["bloque_nuevo"], detalle)
    _coincidencia(registradas, detalle)
    _guardar(detalle, conjuntos)


if __name__ == "__main__":
    main()
