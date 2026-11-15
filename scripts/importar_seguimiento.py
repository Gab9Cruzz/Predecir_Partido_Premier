#!/usr/bin/env python
"""Importa la hoja de seguimiento manual a la tabla `predicciones`.

    python scripts/importar_seguimiento.py
    python scripts/importar_seguimiento.py otra/ruta.csv

Cada fila de datos/seguimiento_predicciones.csv pasa a ser una prediccion con
origen 'hoja_manual' y version 'hoja-manual', ligada a su partido de la base
(por temporada, local y visitante). Se puede correr varias veces: lo ya
importado no se duplica ni se pisa.

Lo que la hoja NO tenia y por lo tanto queda vacio (no se inventa):
  * las cuotas del mercado en el momento de predecir;
  * la fecha real del partido (la hoja guarda cuando se anoto la fila; la
    fecha del partido sale de la base);
  * la version exacta del modelo.
`predecir.py evaluar` compara esas filas con las cuotas 1x2 pre-partido de la
base y lo avisa.
"""

from __future__ import annotations

import csv
import sqlite3
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "BD_SQLITE"))

from ingesta import DB_PATH, temporada_en_curso  # noqa: E402

from futbol import registro  # noqa: E402

RUTA_POR_DEFECTO = RAIZ / "datos" / "seguimiento_predicciones.csv"
VERSION = "hoja-manual"


def _porcentaje(texto: str) -> float | None:
    texto = (texto or "").strip().replace(",", ".")
    return float(texto) / 100 if texto else None


def _numero(texto: str) -> float | None:
    texto = (texto or "").strip().replace(",", ".")
    return float(texto) if texto else None


def importar(ruta: Path, conn: sqlite3.Connection) -> dict[str, int]:
    registro.asegurar_tabla(conn)
    cuenta = {"importadas": 0, "ya_estaban": 0, "sin_partido": 0,
              "registro_posterior_al_partido": 0}
    with ruta.open(newline="", encoding="utf-8-sig") as f:
        filas = [r for r in csv.DictReader(f) if (r.get("Visitante") or "").strip()
                 and (r.get("Prob. Local %") or "").strip()]

    for fila in filas:
        registrada = date.fromisoformat(fila["Fecha registro"])
        encontrado = conn.execute(
            """SELECT p.id, p.fecha FROM partidos p
               JOIN equipos el ON el.id = p.equipo_local_id
               JOIN equipos ev ON ev.id = p.equipo_visitante_id
               WHERE p.temporada = ? AND p.liga = 'E0' AND el.nombre = ? AND ev.nombre = ?""",
            (temporada_en_curso(registrada), fila["Local"].strip(),
             fila["Visitante"].strip())).fetchone()
        if encontrado is None:
            cuenta["sin_partido"] += 1
            print(f"[!] No encuentro en la base: {fila['Local']} - {fila['Visitante']}")
            continue
        partido_id, fecha_partido = encontrado
        if registrada > date.fromisoformat(fecha_partido):
            cuenta["registro_posterior_al_partido"] += 1

        p = {k: _porcentaje(fila[k]) for k in (
            "Prob. Local %", "Prob. Empate %", "Prob. Visitante %", "Prob. +1.5 goles %",
            "Prob. +2.5 goles %", "Prob. +3.5 goles %", "Prob. Ambos Marcan %",
            "Prob. Local -1.5 %")}
        insertadas = conn.execute(
            """INSERT OR IGNORE INTO predicciones (
                   fecha_prediccion, partido_id, version_modelo, origen,
                   lambda_local, lambda_visitante, p_local, p_empate, p_visitante,
                   p_mas_15, p_mas_25, p_mas_35, p_ambos_marcan, p_local_menos_15,
                   marcador_top)
               VALUES (?, ?, ?, 'hoja_manual', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (registrada.isoformat(), partido_id, VERSION,
             _numero(fila["xG Local"]), _numero(fila["xG Visitante"]),
             p["Prob. Local %"], p["Prob. Empate %"], p["Prob. Visitante %"],
             p["Prob. +1.5 goles %"], p["Prob. +2.5 goles %"], p["Prob. +3.5 goles %"],
             p["Prob. Ambos Marcan %"], p["Prob. Local -1.5 %"],
             fila["Marcador top (predicho)"].strip())).rowcount
        cuenta["importadas" if insertadas else "ya_estaban"] += 1
    conn.commit()
    return cuenta


def main() -> None:
    ruta = Path(sys.argv[1]) if len(sys.argv) > 1 else RUTA_POR_DEFECTO
    if not ruta.exists():
        print(f"\nNo encuentro {ruta}.\n")
        sys.exit(1)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    cuenta = importar(ruta, conn)
    conn.close()
    print(f"\nImportadas {cuenta['importadas']} predicciones "
          f"({cuenta['ya_estaban']} ya estaban, {cuenta['sin_partido']} sin partido en la base).")
    if cuenta["registro_posterior_al_partido"]:
        print(f"{cuenta['registro_posterior_al_partido']} filas se anotaron uno o dos dias "
              "despues de la fecha del partido (ver docs/datos.md).")
    print("Mira el resultado con:  python predecir.py evaluar\n")


if __name__ == "__main__":
    main()
