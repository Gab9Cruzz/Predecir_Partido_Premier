#!/usr/bin/env python
"""Predictor de partidos de Premier League.

Uso rapido:
    python predecir.py equipos
    python predecir.py partido --local Arsenal --visitante Chelsea
    python predecir.py proximos
    python predecir.py --all                    # toda la proxima fecha (jornada); la registra
    python predecir.py ratings
    python predecir.py backtest
    python predecir.py proximos --registrar     # guarda las predicciones
    python predecir.py evaluar                  # las cruza con los resultados
    python predecir.py evaluar --csv hoja.csv --desde 2026-11-21   # y exporta la hoja

Todos los datos -- historico y proximos partidos -- salen de la base local
en BD_SQLITE/futbol_predicciones.db. Nada en este archivo descarga CSV en
vivo: eso es trabajo de BD_SQLITE/cargar_datos.py y
BD_SQLITE/actualizar_resultados.py, que se corren aparte.
"""

from __future__ import annotations

import argparse
import ast
import dataclasses
import json
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

import numpy as np

# equipos_premier.py vive en BD_SQLITE/, fuera del paquete futbol/ (es el
# catalogo que usan los scripts de ingesta). Se importa por path en vez de
# mover el archivo, para no tocar los imports de cargar_datos.py /
# actualizar_resultados.py, que ya funcionan.
sys.path.insert(0, str(Path(__file__).resolve().parent / "BD_SQLITE"))
import equipos_premier  # noqa: E402

from futbol import evaluacion, registro, salida
from futbol.backtest import ejecutar as ejecutar_backtest, optimizar_xi
from futbol.fuentes import bd_local
from futbol.fuentes.base import equipos_de
from futbol.modelo.ascenso import es_ascendido, mapa_ascendidos
from futbol.modelo.dixon_coles import (
    CONFIG_BASE,
    REGULARIZACION_ESTILO_POR_DEFECTO,
    REGULARIZACION_POR_DEFECTO,
    XI_POR_DEFECTO,
    DixonColes,
    Prediccion,
)
from futbol.modelo.mercado import (
    kelly,
    margen_casa,
    probabilidades_implicitas,
    valor_esperado,
)

BARRA = "=" * 68

# Liga que efectivamente se predice. Championship (E1) se carga junto con
# esta solo para darle conectividad al grafo de partidos -- ver bd_local.py.
LIGA_PREDICCION = "E0"
LIGA_INFERIOR = "E1"

# Correccion empirica de recien ascendidos: (delta_ataque, delta_defensa) en
# escala log, medido sobre 75 equipo-temporadas de ascendidos reales
# (2001-2026, ver futbol/modelo/ascenso.py) validado por backtest
# walk-forward. El rating implicito por la historia en Championship
# sobreestima tanto el ataque como (mas) la defensa de un equipo en su
# primera temporada de vuelta en Premier League.
CORRECCION_ASCENSO = (-0.043, -0.063)


# --------------------------------------------------------------------- helpers

def _config_modelo(args) -> dict:
    """Argumentos de DixonColes que piden los flags de la linea de comandos."""
    config = {"xi": args.xi, "regularizacion": args.regularizacion,
              "regularizacion_estilo": args.regularizacion_estilo, "poisson_bivariado": True}
    if args.modelo_base:
        config.update({k: v for k, v in CONFIG_BASE.items() if k != "xi"})
    return config


def _cargar_modelo(args) -> tuple[DixonColes, list, dict[str, set[str]]]:
    partidos = bd_local.cargar_para_ajuste()
    if not partidos:
        print("No hay datos en la base local. Corre 'python BD_SQLITE/init_db.py' "
              "y 'python BD_SQLITE/cargar_datos.py' primero.")
        sys.exit(1)

    modelo = DixonColes(**_config_modelo(args))
    modelo.ajustar(partidos)
    ascendidos = mapa_ascendidos(partidos, liga=LIGA_PREDICCION, liga_inferior=LIGA_INFERIOR)
    return modelo, partidos, ascendidos


def _temporada_actual(partidos: list) -> str | None:
    """La temporada mas reciente con partidos jugados de Premier League --
    para saber a que temporada pertenecen los equipos al aplicar la
    correccion de recien ascendido en predicciones en vivo."""
    temporadas = {p.temporada for p in partidos if p.liga == LIGA_PREDICCION}
    return max(temporadas) if temporadas else None


def _ajuste_ascenso(equipo: str, temporada: str | None,
                    ascendidos: dict[str, set[str]]) -> tuple[float, float]:
    if temporada is None or not es_ascendido(equipo, temporada, ascendidos):
        return (0.0, 0.0)
    return CORRECCION_ASCENSO


def _texto_incertidumbre(inc) -> list[str]:
    """Lineas que explican cuanto puede moverse la prediccion por la
    incertidumbre de los parametros (ver DixonColes.incertidumbre)."""
    pct = f"{inc.nivel:.0%}"
    return [
        f"Incertidumbre de los parametros (intervalo del {pct}; orientativa)",
        f"  goles esperados local     {inc.lambda_local[0]:.2f} - {inc.lambda_local[1]:.2f}",
        f"  goles esperados visitante {inc.lambda_visitante[0]:.2f} - {inc.lambda_visitante[1]:.2f}",
        f"  P(gana local)     {inc.prob_local[0]:.0%} - {inc.prob_local[1]:.0%}",
        f"  P(empate)         {inc.prob_empate[0]:.0%} - {inc.prob_empate[1]:.0%}",
        f"  P(gana visitante) {inc.prob_visitante[0]:.0%} - {inc.prob_visitante[1]:.0%}",
        "  Es la incertidumbre sobre la fuerza de los equipos, no sobre el azar del partido",
        "  (eso ya esta en las probabilidades). Un recien ascendido o un equipo con pocos",
        "  partidos tiene intervalos mas anchos.",
    ]


def _mostrar_prediccion(pred: Prediccion, cuotas: tuple | None = None,
                        umbral_ev: float = 0.03, incertidumbre=None) -> None:
    print()
    print(BARRA)
    print(f"  {pred.local}  vs  {pred.visitante}")
    print(BARRA)
    for pedido, resuelto, confianza in pred.emparejamientos:
        print(f"  nota: '{pedido}' se interpreto como '{resuelto}' "
              f"(confianza {confianza:.0%})")
    print(f"\nGoles esperados : {pred.goles_esperados_local:.2f} - "
          f"{pred.goles_esperados_visitante:.2f}")
    if incertidumbre is not None:
        print("\n" + "\n".join(_texto_incertidumbre(incertidumbre)) + "\n")
    print(f"Marcador top    : {pred.marcadores_probables[0][0]} "
          f"({pred.marcadores_probables[0][1]:.1%})")
    top3, acumulada = salida.top_marcadores(pred.matriz, 3)
    print("Top 3           : " + "   ".join(f"{m} {pr:.1%}" for m, pr in top3)
          + f"   (juntos {acumulada:.1%}: el resto del reparto es muy plano)")
    print("Goles totales   : " + "   ".join(
        f"{g}: {pr:.0%}" for g, pr in salida.distribucion_goles_totales(pred.matriz)))

    print("\nResultado                probabilidad   cuota justa")
    print("-" * 52)
    etiquetas = [
        (f"Gana {pred.local}", pred.prob_local),
        ("Empate", pred.prob_empate),
        (f"Gana {pred.visitante}", pred.prob_visitante),
    ]
    justas = pred.cuotas_justas
    for (texto, prob), justa in zip(etiquetas, justas):
        barra = "#" * int(round(prob * 34))
        print(f"{texto[:22]:<22} {prob:>7.1%}   {justa:>7.2f}  {barra}")

    print("\nOtros mercados")
    print("-" * 52)
    print(f"Doble oportunidad 1X   {pred.prob_local_o_empate:>7.1%}"
          f"     X2   {pred.prob_visitante_o_empate:>7.1%}")
    print(f"Mas de 1.5 goles       {pred.prob_mas_de(1.5):>7.1%}"
          f"     -1.5 {1 - pred.prob_mas_de(1.5):>7.1%}")
    print(f"Mas de 2.5 goles       {pred.prob_mas_de(2.5):>7.1%}"
          f"     -2.5 {1 - pred.prob_mas_de(2.5):>7.1%}")
    print(f"Mas de 3.5 goles       {pred.prob_mas_de(3.5):>7.1%}")
    print(f"Ambos marcan           {pred.prob_ambos_marcan:>7.1%}")
    print(f"Local -1.5 handicap    {pred.prob_handicap_asiatico(-1.5):>7.1%}")

    print("\nMarcadores mas probables")
    print("-" * 52)
    for i in range(0, 8, 2):
        izq = pred.marcadores_probables[i]
        der = pred.marcadores_probables[i + 1]
        print(f"  {izq[0]:<6} {izq[1]:>6.1%}        {der[0]:<6} {der[1]:>6.1%}")

    muestra_baja = min(pred.partidos_local, pred.partidos_visitante) < 10
    print(f"\nPartidos en la muestra: {pred.local} {pred.partidos_local}, "
          f"{pred.visitante} {pred.partidos_visitante}")
    if muestra_baja:
        print("  AVISO: uno de los dos equipos tiene muy pocos partidos en los datos.")
        print("  Su rating esta muy encogido hacia la media y la prediccion es floja.")

    if cuotas:
        _comparar_con_mercado(pred, cuotas, umbral_ev)


def _comparar_con_mercado(pred: Prediccion, cuotas: tuple,
                          umbral_ev: float = 0.03) -> None:
    p_mercado = probabilidades_implicitas(cuotas, metodo="potencia")
    print("\nComparacion con el mercado"
          f"   (margen de la casa: {margen_casa(cuotas):.1%})")
    print("-" * 52)
    print(f"{'':<10}{'modelo':>9}{'mercado':>10}{'cuota':>9}{'EV':>9}{'Kelly':>8}")
    hay_valor = False
    for k, nombre in enumerate(["Local", "Empate", "Visita"]):
        ev = valor_esperado(pred.probs[k], cuotas[k])
        f = kelly(pred.probs[k], cuotas[k], fraccion=0.25)
        marca = "  <-- valor" if ev >= umbral_ev else ""
        hay_valor = hay_valor or ev >= umbral_ev
        print(f"{nombre:<10}{pred.probs[k]:>8.1%}{p_mercado[k]:>10.1%}"
              f"{cuotas[k]:>9.2f}{ev:>+9.1%}{f:>8.1%}{marca}")
    if hay_valor:
        print("\n  'Valor' solo significa que el modelo discrepa del mercado.")
        print("  El mercado acierta mas que este modelo (mira `backtest`),")
        print("  asi que lo mas probable es que el equivocado sea el modelo.")
    aviso = salida.aviso_discrepancia(pred.probs, p_mercado,
                                      (f"Gana {pred.local}", "Empate", f"Gana {pred.visitante}"))
    if aviso:
        print(f"\n  AVISO -- {aviso}")


# -------------------------------------------------------------------- comandos

def cmd_equipos(args) -> None:
    partidos = bd_local.cargar_para_ajuste()
    equipos = equipos_de(partidos)
    print(f"\n{len(equipos)} equipos en la base local "
          f"(Premier League + Championship, todo el historico):\n")
    for i in range(0, len(equipos), 3):
        print("   " + "".join(f"{e:<26}" for e in equipos[i:i + 3]))
    print("\nCualquiera de estos vale para --local/--visitante en 'partido' -- "
          "incluidos los que hoy juegan en Championship (util para equipos "
          "recien descendidos, o simple curiosidad).\n")


def _resolver_via_catalogo(nombre: str) -> str:
    """Si 'nombre' matchea el catalogo (oficial, corto, o codigo de 3 letras),
    devuelve el nombre exacto del dataset. Si no, devuelve 'nombre' tal cual
    -- el fuzzy-matching de base.py sigue siendo el fallback normal.

    Existe porque el nombre oficial completo (ej. "Manchester City") no
    siempre matchea el fuzzy-matcher generico contra el nombre corto del CSV
    (ej. "Man City") -- "Manchester" y "Man" no comparten token ni superan
    el umbral de similitud.
    """
    resuelto = equipos_premier.resolver_a_nombre_en_datos(nombre)
    return resuelto if resuelto else nombre


def cmd_partido(args) -> None:
    modelo, partidos, ascendidos = _cargar_modelo(args)
    cuotas = tuple(args.cuotas) if args.cuotas else None
    temporada_actual = _temporada_actual(partidos)

    # Se resuelve el nombre ANTES de predecir (no dentro de predecir(), con
    # estricto=False) para poder aplicar la correccion de ascenso al nombre
    # exacto del dataset. Las notas de "se interpreto como" se reconstruyen
    # a mano porque estricto=True no las genera.
    local_catalogo = _resolver_via_catalogo(args.local)
    visitante_catalogo = _resolver_via_catalogo(args.visitante)
    local, conf_l = modelo.resolver_equipo(local_catalogo)
    visitante, conf_v = modelo.resolver_equipo(visitante_catalogo)

    ajuste_local = _ajuste_ascenso(local, temporada_actual, ascendidos)
    ajuste_visitante = _ajuste_ascenso(visitante, temporada_actual, ascendidos)

    pred = modelo.predecir(
        local, visitante, liga=LIGA_PREDICCION,
        campo_neutral=args.neutral, estricto=True,
        ajuste_local=ajuste_local, ajuste_visitante=ajuste_visitante,
    )
    if local != local_catalogo:
        pred.emparejamientos.append((local_catalogo, local, conf_l))
    if visitante != visitante_catalogo:
        pred.emparejamientos.append((visitante_catalogo, visitante, conf_v))

    incertidumbre = None
    if args.detalle:
        incertidumbre = modelo.incertidumbre(
            local, visitante, liga=LIGA_PREDICCION,
            ajuste_local=ajuste_local, ajuste_visitante=ajuste_visitante)

    if args.json:
        print(json.dumps({
            "local": pred.local,
            "visitante": pred.visitante,
            "goles_esperados": [pred.goles_esperados_local,
                                pred.goles_esperados_visitante],
            "prob_local": pred.prob_local,
            "prob_empate": pred.prob_empate,
            "prob_visitante": pred.prob_visitante,
            "mas_de_1_5": pred.prob_mas_de(1.5),
            "mas_de_2_5": pred.prob_mas_de(2.5),
            "mas_de_3_5": pred.prob_mas_de(3.5),
            "ambos_marcan": pred.prob_ambos_marcan,
            "local_menos_1_5": pred.prob_handicap_asiatico(-1.5),
            "doble_oportunidad_1x": pred.prob_local_o_empate,
            "doble_oportunidad_x2": pred.prob_visitante_o_empate,
            "marcadores": pred.marcadores_probables[:5],
            **({"incertidumbre": dataclasses.asdict(incertidumbre)}
               if incertidumbre is not None else {}),
        }, indent=2, ensure_ascii=False))
        return
    print(f"\n{modelo.resumen()}")
    corregidos = [e for e, aj in ((local, ajuste_local), (visitante, ajuste_visitante))
                  if aj != (0.0, 0.0)]
    if corregidos:
        print(f"  correccion de recien ascendido aplicada a: {', '.join(corregidos)}")
    _mostrar_prediccion(pred, cuotas, incertidumbre=incertidumbre)
    print()


def cmd_ratings(args) -> None:
    modelo, _, _ = _cargar_modelo(args)
    print(f"\n{modelo.resumen()}\n")
    print(f"  {'#':>3} {'equipo':<24}{'ataque':>9}{'defensa':>9}"
          f"{'general':>9}{'pj':>6}")
    print("  " + "-" * 60)
    for fila in modelo.ratings():
        aviso = " *" if fila["partidos"] < 10 else ""
        print(f"  {fila['puesto']:>3} {fila['equipo']:<24}"
              f"{fila['ataque']:>+9.2f}{fila['defensa']:>+9.2f}"
              f"{fila['general']:>+9.2f}{fila['partidos']:>6}{aviso}")
    print("\n  ataque  = capacidad de marcar (log-goles sobre la media de la liga)")
    print("  defensa = capacidad de evitar goles; mas alto es mejor defensa")
    print("  general = ataque + defensa. Diferencia de +0.7 ~ el doble de goles")
    print("  * = pocos partidos, rating encogido hacia la media\n")


def _versiones_congeladas() -> dict[str, tuple[str, dict]]:
    """nombre -> (version, argumentos) de cada configuracion congelada (D-05)."""
    return {nombre: (registro.version_modelo(DixonColes(**config), CORRECCION_ASCENSO), config)
            for nombre, config in registro.cargar_configuraciones().items()}


def _registrar_congelada(conn: sqlite3.Connection, config: dict, version: str,
                         proximos: list, partidos: list, ascendidos: dict[str, set[str]],
                         ahora: datetime) -> dict[str, int]:
    """Ajusta una configuracion congelada y registra sus predicciones. No
    muestra nada: devuelve cuantos partidos quedaron en cada estado."""
    modelo = DixonColes(**config)
    modelo.ajustar(partidos)
    estados: dict[str, int] = {}
    for p in proximos:
        try:
            pred = modelo.predecir(p.local, p.visitante, liga=LIGA_PREDICCION,
                                   ajuste_local=_ajuste_ascenso(p.local, p.temporada, ascendidos),
                                   ajuste_visitante=_ajuste_ascenso(p.visitante, p.temporada,
                                                                    ascendidos))
        except KeyError:
            continue    # sin historico: la tabla de `proximos` ya lo avisa
        estado = registro.registrar(conn, p, pred, version,
                                    "mercado" if p.tiene_cuotas else "modelo", ahora=ahora)
        estados[estado] = estados.get(estado, 0) + 1
    return estados


def cmd_proximos(args) -> None:
    proximos = bd_local.cargar_proximos()
    if getattr(args, "jornada", False):
        proximos = bd_local.siguiente_jornada(proximos)
        if not proximos:
            print("\nNo hay siguiente fecha cargada. Corre "
                  "'python BD_SQLITE/actualizar_resultados.py' para traer el calendario.\n")
            return
    if not proximos:
        print("\nNo hay proximos partidos en la base. Corre "
              "'python BD_SQLITE/actualizar_resultados.py' para traerlos "
              "(sincroniza resultados Y proximos partidos).\n")
        return

    modelo, partidos, _ = _cargar_modelo(args)
    # Con el calendario pendiente: en la primera jornada de una temporada los
    # recien ascendidos todavia no tienen partidos jugados en Premier.
    ascendidos = mapa_ascendidos(partidos + proximos, liga=LIGA_PREDICCION,
                                 liga_inferior=LIGA_INFERIOR)
    jornada = getattr(args, "jornada", False)
    pedido = getattr(args, "registrar", None)
    registrar, aviso_registro = registro.decidir_registro(
        pedido, jornada, registro.arbol_sucio() if pedido is None and jornada else False)

    if getattr(args, "jornada", False):
        print(f"\nProxima fecha de Premier League: {len(proximos)} partidos, "
              f"del {proximos[0].fecha} al {proximos[-1].fecha}\n")
    else:
        print(f"\n{len(proximos)} proximos partidos de Premier League\n")
    print(BARRA)
    print(f"  Premier League (Inglaterra)")
    print(BARRA)
    print(f"{'fecha':<12}{'partido':<40}{'1':>7}{'X':>7}{'2':>7}{'  xG':>10}  fuente")
    print("-" * 92)

    avisos: list[str] = []
    incertidumbres: list = []
    ahora = datetime.now().replace(microsecond=0)
    sin_historico: list[str] = []
    predicciones: list[tuple] = []
    for p in proximos:
        ajuste_local = _ajuste_ascenso(p.local, p.temporada, ascendidos)
        ajuste_visitante = _ajuste_ascenso(p.visitante, p.temporada, ascendidos)
        try:
            pred = modelo.predecir(p.local, p.visitante, liga=LIGA_PREDICCION,
                                   ajuste_local=ajuste_local, ajuste_visitante=ajuste_visitante)
        except KeyError:
            sin_historico.append(f"{p.local} vs {p.visitante}")
            continue
        predicciones.append((p, pred, ajuste_local, ajuste_visitante))

    # Se registra antes de mostrar nada: un fallo al imprimir o al ajustar una
    # configuracion congelada no pierde lo del modelo mostrado.
    version = None
    estados: dict[str, int] = {}
    if registrar:
        version = registro.version_modelo(modelo, CORRECCION_ASCENSO)
        conn = sqlite3.connect(bd_local.DB_PATH)
        try:
            registro.asegurar_tabla(conn)
            for p, pred, *_ in predicciones:
                estado = registro.registrar(conn, p, pred, version,
                                            "mercado" if p.tiene_cuotas else "modelo", ahora=ahora)
                estados[estado] = estados.get(estado, 0) + 1
            conn.commit()
        finally:
            conn.close()

    con_cuotas = 0
    # Con --jornada (atajo --all) se muestra, despues de la tabla, el mismo
    # detalle completo que `partido` para cada encuentro (salvo --resumen).
    detalle_completo = getattr(args, "jornada", False) and not getattr(args, "resumen", False)
    detalles: list[tuple] = []
    for p, pred, ajuste_local, ajuste_visitante in predicciones:
        # El backtest walk-forward mostro que la probabilidad implicita en
        # las cuotas de cierre predice mejor que el modelo en todo el rango
        # probado. Cuando hay cuotas, se muestran esas probabilidades
        # directamente; el modelo (con la correccion de ascenso) queda como
        # red de seguridad solo para partidos sin cuotas.
        if p.tiene_cuotas:
            probs = probabilidades_implicitas(
                (p.cuota_local, p.cuota_empate, p.cuota_visitante), metodo="potencia"
            )
            fuente = "mercado"
            con_cuotas += 1
            aviso = salida.aviso_discrepancia(
                pred.probs, probs, (f"Gana {pred.local}", "Empate", f"Gana {pred.visitante}"))
            if aviso:
                avisos.append(f"{pred.local} vs {pred.visitante}: {aviso}")
        else:
            probs = pred.probs
            fuente = "modelo"

        inc = None
        if args.detalle:
            inc = modelo.incertidumbre(pred.local, pred.visitante, liga=LIGA_PREDICCION,
                                       ajuste_local=ajuste_local,
                                       ajuste_visitante=ajuste_visitante)
            incertidumbres.append((f"{pred.local} vs {pred.visitante}", inc))
        if detalle_completo:
            cuotas = ((p.cuota_local, p.cuota_empate, p.cuota_visitante)
                      if p.tiene_cuotas else None)
            ascenso = [e for e, aj in ((pred.local, ajuste_local),
                                       (pred.visitante, ajuste_visitante))
                       if aj != (0.0, 0.0)]
            detalles.append((p.fecha, pred, cuotas, inc, ascenso))

        enfrentamiento = f"{pred.local} vs {pred.visitante}"
        # Un equipo con pocos partidos tiene el rating muy encogido: su
        # prediccion (cuando viene del modelo) es poco de fiar.
        poca_muestra = fuente == "modelo" and min(pred.partidos_local, pred.partidos_visitante) < 10
        marca = " *" if poca_muestra else ""
        print(f"{str(p.fecha):<12}{(enfrentamiento + marca)[:39]:<40}"
              f"{probs[0]:>7.1%}{probs[1]:>7.1%}{probs[2]:>7.1%}"
              f"{pred.goles_esperados_local:>6.2f}-"
              f"{pred.goles_esperados_visitante:.2f}  {fuente}")

    if sin_historico:
        print(f"\n  Sin historico suficiente: {', '.join(sin_historico)}")

    if incertidumbres:
        print("\n  Incertidumbre de los parametros del modelo (intervalo del 90%, orientativa):")
        for nombre, inc in incertidumbres:
            print(f"   {nombre:<38} xG {inc.lambda_local[0]:.2f}-{inc.lambda_local[1]:.2f} / "
                  f"{inc.lambda_visitante[0]:.2f}-{inc.lambda_visitante[1]:.2f}   "
                  f"P(1) {inc.prob_local[0]:.0%}-{inc.prob_local[1]:.0%}  "
                  f"P(X) {inc.prob_empate[0]:.0%}-{inc.prob_empate[1]:.0%}  "
                  f"P(2) {inc.prob_visitante[0]:.0%}-{inc.prob_visitante[1]:.0%}")

    if avisos:
        print("\n  Discrepancias entre el modelo y el mercado (la tabla muestra el mercado):")
        for aviso in avisos:
            print(f"   * {aviso}")

    if registrar:
        etiquetas = {"registrada": "registradas",
                     "ya_existia": "ya estaban registradas con esta version (no se tocan)",
                     "fecha_pasada": "con fecha pasada y sin resultado cargado (no se registran)",
                     "ya_jugado": "ya jugadas", "sin_partido": "sin fila en la base"}
        print("\n  Registro de predicciones, version " + version)
        for clave, cantidad in estados.items():
            print(f"    {cantidad} {etiquetas[clave]}")
        conn = sqlite3.connect(bd_local.DB_PATH)
        try:
            for nombre, (version_congelada, config) in _versiones_congeladas().items():
                if version_congelada == version:
                    continue
                estados = _registrar_congelada(conn, config, version_congelada, proximos,
                                               partidos, ascendidos, ahora)
                conn.commit()
                print(f"\n  En paralelo, configuracion '{nombre}', version {version_congelada}")
                for clave, cantidad in estados.items():
                    print(f"    {cantidad} {etiquetas[clave]}")
        finally:
            conn.close()

    if jornada and not registrar:
        # Solo lectura: avisa si faltan partidos por registrar con este modelo.
        if aviso_registro:
            print(f"\n  AVISO: {aviso_registro}")
        version_actual = registro.version_modelo(modelo, CORRECCION_ASCENSO)
        lectura = sqlite3.connect(f"{bd_local.DB_PATH.as_uri()}?mode=ro", uri=True)
        faltan = registro.sin_registrar(lectura, proximos, version_actual)
        faltan_congeladas = {
            nombre: len(registro.sin_registrar(lectura, proximos, version_congelada))
            for nombre, (version_congelada, _) in _versiones_congeladas().items()
            if version_congelada != version_actual}
        lectura.close()
        if faltan:
            print(f"\n  AVISO: {len(faltan)} de {len(proximos)} partidos de esta fecha no estan "
                  "registrados con la version actual. Usa --registrar.")
        for nombre, cantidad in faltan_congeladas.items():
            if cantidad:
                print(f"\n  AVISO: {cantidad} de {len(proximos)} partidos de esta fecha no "
                      f"estan registrados con la configuracion '{nombre}'. Usa --registrar.")

    print(f"\n  {con_cuotas} de {len(proximos)} partidos muestran la probabilidad de mercado")
    print("  directamente (fuente=mercado) -- el backtest mostro que predice mejor que")
    print("  el modelo. El resto (fuente=modelo) usa Dixon-Coles con la correccion de")
    print("  recien ascendido, por no tener cuotas disponibles.\n")

    if detalles:
        print(BARRA)
        print("  Detalle por partido (probabilidades del MODELO; con cuotas se")
        print("  compara contra el mercado al final de cada bloque)")
        print(BARRA)
        for fecha, pred, cuotas, inc, ascenso in detalles:
            print(f"\n  fecha: {fecha}")
            if ascenso:
                print(f"  correccion de recien ascendido aplicada a: {', '.join(ascenso)}")
            _mostrar_prediccion(pred, cuotas, incertidumbre=inc)
        print()


def _parsear_opciones(pares: list[str] | None) -> dict:
    """['clave=valor', ...] -> {clave: valor}. El valor se interpreta como
    numero, True/False/None si lo es, y como texto en cualquier otro caso."""
    opciones = {}
    for par in pares or []:
        clave, separador, valor = par.partition("=")
        if not separador or not clave:
            raise ValueError(f"--opcion espera clave=valor, no {par!r}")
        try:
            opciones[clave.strip()] = ast.literal_eval(valor.strip())
        except (ValueError, SyntaxError):
            opciones[clave.strip()] = valor.strip()
    return opciones


def _comparar_congeladas(por_version: dict[str, list[dict]]) -> None:
    """Compara cada configuracion congelada con la actual, solo en los
    partidos registrados con las dos en la misma tanda (D-01 y D-05)."""
    congeladas = {nombre: registro.configuracion(version)
                  for nombre, (version, _) in _versiones_congeladas().items()}
    actual = congeladas.pop("actual", "")
    for nombre, config in congeladas.items():
        print()
        print(BARRA)
        print(f"Comparacion en vivo: '{nombre}' contra 'actual'")
        nuevas, viejas, descartados = registro.emparejar(por_version, config, actual)
        if descartados:
            print(f"  AVISO: {descartados} partidos no cuentan: las dos predicciones no se "
                  "hicieron a la vez.")
        if not nuevas:
            print("  Todavia no hay partidos con resultado registrados con las dos.")
            continue
        c = evaluacion.comparar(nuevas, viejas)
        print(f"  {c['n']} partidos comunes; diferencia negativa = mejor '{nombre}'")
        for metrica in evaluacion.METRICAS:
            media, bajo, alto = c[metrica]
            print(f"    {metrica:<8} {media:+.4f}  IC 95% [{bajo:+.4f}, {alto:+.4f}]")
        if c["n"] < registro.MINIMO_PARTIDOS_COMPARACION:
            print(f"  AVISO: hacen falta {registro.MINIMO_PARTIDOS_COMPARACION} partidos comunes "
                  "para decidir (D-01). Con menos, no se elige configuracion.")
        elif c["RPS"][1] <= 0 <= c["RPS"][2]:
            print("  El intervalo del RPS cruza el cero: la diferencia no se distingue del ruido.")


def cmd_evaluar(args) -> None:
    """Cruza las predicciones registradas con los resultados reales."""
    desde = getattr(args, "desde", None)
    conn = sqlite3.connect(bd_local.DB_PATH)
    registro.asegurar_tabla(conn)
    por_version = registro.detalle_por_version(conn, args.version)
    if desde is not None:
        por_version = {v: filtradas for v, d in por_version.items()
                       if (filtradas := [f for f in d if f["fecha"] >= desde])}
    total = conn.execute("SELECT COUNT(*) FROM predicciones").fetchone()[0]
    if getattr(args, "csv", None):
        filas = registro.filas_hoja(conn, desde, args.version)
        registro.guardar_hoja(filas, args.csv)
        print(f"\nHoja escrita en {args.csv}: {len(filas)} predicciones.")
    conn.close()

    if not por_version:
        if total:
            print(f"\nHay {total} predicciones registradas, ninguna con resultado todavia.")
        else:
            print("\nNo hay predicciones registradas. Usa "
                  "'python predecir.py proximos --registrar' antes de cada jornada.")
        print()
        return

    print(f"\n{total} predicciones registradas; {sum(map(len, por_version.values()))} "
          f"con resultado, en {len(por_version)} version(es) del modelo.")
    for version, detalle in por_version.items():
        de_base = sum(1 for f in detalle if f["cuotas_de_base"])
        print()
        print(BARRA)
        print(evaluacion.informe(detalle, titulo=f"Version: {version}"))
        if de_base:
            print(f"\n  Nota: en {de_base} partidos no se guardaron las cuotas del momento; "
                  "se uso\n  la cuota 1x2 pre-partido de la base, que puede diferir de la que "
                  "habia al predecir.")
        if len(detalle) < 100:
            print(f"\n  Ojo: {len(detalle)} partidos es muy poco. Mira los intervalos de "
                  "confianza: casi\n  cualquier diferencia cabe dentro del ruido.")

    # Por configuracion: la version sin commit ni '+sucio' (mismo modelo).
    versiones_por_config: dict[str, list[str]] = {}
    for version in por_version:
        versiones_por_config.setdefault(registro.configuracion(version), []).append(version)
    por_config = registro.detalle_por_configuracion(por_version)
    for config, detalle in por_config.items():
        versiones = versiones_por_config[config]
        print()
        print(BARRA)
        titulo = f"Configuracion: {config}"
        if len(versiones) > 1:
            print(evaluacion.informe(detalle, titulo=titulo))
            print(f"\n  Junta {len(versiones)} versiones: {', '.join(versiones)}")
        else:
            print(titulo)
            print("-" * len(titulo))
            print(f"{len(detalle)} partidos; una sola version: el informe es el de arriba.")
        print("\n  Por mes del partido:")
        print(evaluacion.texto_por_mes(detalle))
    if args.version is None:
        _comparar_congeladas(por_version)
    print()


def cmd_backtest(args) -> None:
    if args.protocolo == "holdout" and not args.confirmar_holdout:
        print("\nEl hold-out (2023/24 a 2025/26) se evalua UNA sola vez, al final, con la")
        print("configuracion ya elegida en desarrollo. Mirarlo antes lo contamina.")
        print("Si de verdad toca, repite el comando agregando --confirmar-holdout.\n")
        sys.exit(2)

    partidos = bd_local.cargar_para_ajuste()
    temporadas = None
    if args.protocolo:
        temporadas = evaluacion.temporadas_del_protocolo(
            args.protocolo, {p.temporada for p in partidos})

    print(f"\nBacktest walk-forward sobre {len(partidos)} partidos cargados "
          f"({partidos[0].fecha} -> {partidos[-1].fecha})")
    print("Se entrena con Premier League + Championship (conectividad), pero "
          "solo se puntua Premier League -- es la unica liga que se predice.")
    print(f"reajuste cada {args.refit} dias  correccion de ascenso={CORRECCION_ASCENSO}")
    print(f"modelo: {_config_modelo(args)}")
    if args.opcion:
        print(f"opciones adicionales: {_parsear_opciones(args.opcion)}")
    if temporadas is not None:
        nombre = "desarrollo" if args.protocolo == "dev" else "HOLD-OUT"
        print(f"Protocolo: {nombre} -- se puntuan las temporadas "
              f"{min(temporadas)} a {max(temporadas)}")
    print()
    config = _config_modelo(args)
    resultado = ejecutar_backtest(
        partidos, xi=config.pop("xi"), regularizacion=config.pop("regularizacion"),
        dias_minimos=args.dias_minimos, refit_cada_dias=args.refit,
        umbral_ev=args.umbral_ev, evaluar_ligas={LIGA_PREDICCION},
        correccion_ascenso=CORRECCION_ASCENSO, evaluar_temporadas=temporadas,
        opciones={**config, **_parsear_opciones(args.opcion)}, procesos=args.procesos,
    )
    print()
    print(resultado.texto())
    print()

    if args.guardar:
        evaluacion.guardar_detalle(resultado.detalle, args.guardar)
        print(f"Detalle por partido guardado en {args.guardar}\n")

    if args.protocolo or args.comparar:
        base = evaluacion.cargar_detalle(args.comparar) if args.comparar else None
        print(BARRA)
        print(evaluacion.informe(resultado.detalle, base=base,
                                 titulo="Informe del protocolo de evaluacion"))
        print()


def cmd_optimizar(args) -> None:
    partidos = bd_local.cargar_para_ajuste()
    print("\nBuscando el mejor factor de olvido temporal para Premier League")
    print("(cada linea es un backtest completo; tarda un rato)\n")
    mejor, _ = optimizar_xi(partidos, dias_minimos=args.dias_minimos,
                            refit_cada_dias=max(args.refit, 14),
                            evaluar_ligas={LIGA_PREDICCION})
    semivida = np.log(2) / mejor if mejor > 0 else float("inf")
    if mejor > 0:
        print(f"\nMejor xi: {mejor}  (semivida {semivida:.0f} dias)")
    else:
        print(f"\nMejor xi: {mejor} (sin olvido temporal)")
    print(f"Usalo asi:  python predecir.py partido --xi {mejor} "
          f"--local ... --visitante ...\n")


# ----------------------------------------------------------------------- main

def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="predecir.py",
        description="Predice resultados de Premier League con un modelo "
                    "Dixon-Coles sobre la base de datos local.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = p.add_subparsers(dest="comando", required=True)

    def con_hiperparametros(sp):
        """Los subcomandos que ajustan el modelo comparten estos dos."""
        sp.add_argument("--xi", type=float, default=XI_POR_DEFECTO,
                        help=f"factor de olvido temporal (por defecto {XI_POR_DEFECTO})")
        sp.add_argument("--regularizacion", type=float,
                        default=REGULARIZACION_POR_DEFECTO,
                        help="fuerza del encogimiento hacia la media (sobre la fuerza "
                             f"del equipo; por defecto {REGULARIZACION_POR_DEFECTO})")
        sp.add_argument("--regularizacion-estilo", type=float, dest="regularizacion_estilo",
                        default=REGULARIZACION_ESTILO_POR_DEFECTO,
                        help="encogimiento del estilo del equipo (ataque - defensa; por "
                             f"defecto {REGULARIZACION_ESTILO_POR_DEFECTO})")
        sp.add_argument("--modelo-base", action="store_true", dest="modelo_base",
                        help="usa el modelo base original (L2 de 2.0 sobre ataque y defensa, "
                             "sin Poisson bivariado), la referencia de docs/experimentos.md")
        return sp

    sp = sub.add_parser("equipos", help="lista los equipos en la base local")
    sp.set_defaults(func=cmd_equipos)

    sp = con_hiperparametros(sub.add_parser("partido", help="predice un partido concreto"))
    sp.add_argument("--local", required=True, help="equipo local")
    sp.add_argument("--visitante", required=True, help="equipo visitante")
    sp.add_argument("--neutral", action="store_true",
                    help="campo neutral: reparte la ventaja de local")
    sp.add_argument("--cuotas", type=float, nargs=3, metavar=("1", "X", "2"),
                    help="cuotas decimales del mercado para comparar")
    sp.add_argument("--json", action="store_true", help="salida en JSON")
    sp.add_argument("--detalle", action="store_true",
                    help="agrega los intervalos de incertidumbre de los parametros")
    sp.set_defaults(func=cmd_partido)

    sp = con_hiperparametros(sub.add_parser("ratings", help="tabla de fuerza de los equipos"))
    sp.set_defaults(func=cmd_ratings)

    sp = con_hiperparametros(
        sub.add_parser("proximos", help="predice los proximos partidos de Premier League"))
    sp.add_argument("--detalle", action="store_true",
                    help="agrega los intervalos de incertidumbre de los parametros")
    registrar = sp.add_mutually_exclusive_group()
    registrar.add_argument("--registrar", action="store_true",
                           help="guarda las predicciones en la base (tabla `predicciones`) "
                                "para evaluarlas despues con el comando 'evaluar'. Con "
                                "--jornada/--all es lo que se hace por defecto, salvo con "
                                "cambios sin commitear")
    registrar.add_argument("--no-registrar", dest="registrar", action="store_false",
                           help="con --jornada/--all: no guarda las predicciones")
    # None = no se pidio nada: lo decide registro.decidir_registro (D-02).
    sp.set_defaults(registrar=None)
    sp.add_argument("--jornada", action="store_true",
                    help="solo la proxima fecha (jornada) completa, con el detalle de "
                         "cada partido; atajo: predecir.py --all")
    sp.add_argument("--resumen", action="store_true",
                    help="con --jornada/--all: solo la tabla, sin el detalle por partido")
    sp.set_defaults(func=cmd_proximos)

    sp = sub.add_parser("evaluar", help="evalua las predicciones registradas contra "
                                        "los resultados reales")
    sp.add_argument("--version", help="solo esta version del modelo (texto completo, "
                                      "tal como la muestra el comando)")
    sp.add_argument("--desde", type=date.fromisoformat, metavar="AAAA-MM-DD",
                    help="solo partidos de esta fecha en adelante")
    sp.add_argument("--csv", metavar="RUTA",
                    help="ademas, escribe las predicciones (con o sin resultado) en un CSV "
                         "con las columnas de la hoja de seguimiento, una fila por partido "
                         "(sin las candidatas, salvo con --version)")
    sp.set_defaults(func=cmd_evaluar)

    sp = con_hiperparametros(sub.add_parser("backtest", help="valida el modelo contra el historico"))
    sp.add_argument("--dias-minimos", type=int, default=400, dest="dias_minimos",
                    help="dias de historico reservados para entrenar")
    sp.add_argument("--refit", type=int, default=7,
                    help="cada cuantos dias se reajusta el modelo")
    sp.add_argument("--umbral-ev", type=float, default=0.05, dest="umbral_ev",
                    help="EV minimo para simular una apuesta")
    sp.add_argument("--protocolo", choices=("dev", "holdout"),
                    help="puntua solo una parte del historico: 'dev' (hasta "
                         "2022/23, para probar cambios) u 'holdout' (2023/24 a "
                         "2025/26, solo para la evaluacion final). Agrega el "
                         "informe con calibracion e intervalos de confianza")
    sp.add_argument("--confirmar-holdout", action="store_true", dest="confirmar_holdout",
                    help="obligatorio junto a --protocolo holdout")
    sp.add_argument("--guardar", metavar="CSV",
                    help="guarda el detalle por partido (para comparar corridas)")
    sp.add_argument("--procesos", type=int, default=1,
                    help="procesos en paralelo para los reajustes (no cambia el "
                         "resultado, solo lo acelera)")
    sp.add_argument("--opcion", action="append", metavar="CLAVE=VALOR",
                    help="opcion experimental del modelo, repetible (ver "
                         "docs/experimentos.md). Sin ellas se usa el modelo base")
    sp.add_argument("--comparar", metavar="CSV",
                    help="compara contra un detalle guardado antes: diferencia "
                         "de RPS/LogLoss/Brier con IC bootstrap del 95%%")
    sp.set_defaults(func=cmd_backtest)

    sp = con_hiperparametros(sub.add_parser("optimizar", help="busca el mejor xi"))
    sp.add_argument("--dias-minimos", type=int, default=400, dest="dias_minimos")
    sp.add_argument("--refit", type=int, default=14)
    sp.set_defaults(func=cmd_optimizar)

    return p


def traducir_atajos(argv: list[str]) -> list[str]:
    """`--all [opciones]` es un atajo de `proximos --jornada [opciones]`."""
    if argv and argv[0] == "--all":
        return ["proximos", "--jornada", *argv[1:]]
    return argv


def main() -> None:
    args = construir_parser().parse_args(traducir_atajos(sys.argv[1:]))
    try:
        args.func(args)
    except KeyError as exc:
        print(f"\n{exc.args[0]}\n")
        sys.exit(1)
    except (ValueError, RuntimeError) as exc:
        print(f"\nError: {exc}\n")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nCancelado.")
        sys.exit(130)


if __name__ == "__main__":
    main()
