#!/usr/bin/env python
"""Importa la hoja de seguimiento manual a la tabla `predicciones`.

    python scripts/importar_seguimiento.py
    python scripts/importar_seguimiento.py otra/ruta.csv
    python scripts/importar_seguimiento.py --bloques v1
    python scripts/importar_seguimiento.py --auditar      (solo lectura)

La hoja tiene dos bloques separados por una fila sin Local ni Visitante que
dice "Nuevo Metodo" en alguna celda: lo anterior se importa con la version
'hoja-manual-v1' y lo posterior con 'hoja-manual-v2' (sin separador, todo es
v1). Cada fila pasa a ser una prediccion con origen 'hoja_manual', ligada a su
partido de la base (por temporada, local y visitante). Se puede correr varias
veces: lo ya importado no se duplica ni se pisa.

Antes de importar se revisa la hoja (`leer_hoja`, que no toca la base):
  * duplicados exactos: se conserva la primera aparicion y se avisa;
  * dos filas distintas del mismo partido: no se importa ninguna (no se elige
    a ciegas) y se avisa;
  * "Prediccion 1X2" acepta Local/Empate/Visitante o 1/X/2 y se contrasta con
    la probabilidad mas alta (si no coincide, es un error de transcripcion);
  * marcadores "2 - 0", "2-0" o " 2 -0 " se normalizan a "2-0";
  * filas con un formato desconocido se omiten con aviso.
Si la hoja trae un resultado distinto del de la base, se avisa: en la
evaluacion manda la base, y este script no la modifica.

`--auditar` no importa nada: compara las filas del bloque v2 con las
predicciones automaticas del mismo partido (`auditar_transcripcion`) y lista
las probabilidades que difieren en mas de 1 punto o los marcadores distintos.

Lo que la hoja NO tenia y por lo tanto queda vacio (no se inventa):
  * las cuotas del mercado en el momento de predecir;
  * la fecha real del partido (la hoja guarda cuando se anoto la fila; la
    fecha del partido sale de la base);
  * la version exacta del modelo.
`predecir.py evaluar` compara esas filas con las cuotas 1x2 pre-partido de la
base y lo avisa.
"""

from __future__ import annotations

import argparse
import csv
import re
import sqlite3
import sys
import unicodedata
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "BD_SQLITE"))

from ingesta import DB_PATH, temporada_en_curso  # noqa: E402

from futbol import registro  # noqa: E402

RUTA_POR_DEFECTO = RAIZ / "datos" / "seguimiento_predicciones.csv"
VERSION_V1 = "hoja-manual-v1"
VERSION_V2 = "hoja-manual-v2"
BLOQUES = {"v1": VERSION_V1, "v2": VERSION_V2}
SEPARADOR = "nuevo metodo"

# Columna de la hoja -> campo de la tabla `predicciones` (en tanto por uno).
PROBABILIDADES = {
    "Prob. Local %": "p_local",
    "Prob. Empate %": "p_empate",
    "Prob. Visitante %": "p_visitante",
    "Prob. +1.5 goles %": "p_mas_15",
    "Prob. +2.5 goles %": "p_mas_25",
    "Prob. +3.5 goles %": "p_mas_35",
    "Prob. Ambos Marcan %": "p_ambos_marcan",
    "Prob. Local -1.5 %": "p_local_menos_15",
    "Prob. marcador top %": "p_marcador_top",
}
# Columnas NOT NULL de la tabla `predicciones`.
OBLIGATORIAS = ("lambda_local", "lambda_visitante", "p_local", "p_empate", "p_visitante")
PREDICCION_1X2 = {"local": "Local", "1": "Local", "empate": "Empate", "x": "Empate",
                  "visitante": "Visitante", "2": "Visitante"}
MARCADOR = re.compile(r"^\s*(\d+)\s*-\s*(\d+)\s*$")
# Campos que se comparan en la auditoria de transcripcion y su tolerancia.
CAMPOS_AUDITADOS = ("p_local", "p_empate", "p_visitante", "p_mas_15", "p_mas_25", "p_mas_35",
                    "p_ambos_marcan", "p_local_menos_15")
TOLERANCIA_AUDITORIA = 0.01


class ErrorFormato(ValueError):
    """Una celda de la hoja tiene un formato que no se sabe leer."""


def _normalizar_texto(texto: str | None) -> str:
    """Sin tildes, en minusculas y sin espacios sobrantes."""
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.lower().split())


def _porcentaje(texto: str, columna: str) -> float | None:
    texto = (texto or "").strip().replace(",", ".")
    if not texto:
        return None
    try:
        return float(texto) / 100
    except ValueError:
        raise ErrorFormato(f"'{columna}' no es un numero: {texto!r}") from None


def _numero(texto: str, columna: str) -> float | None:
    texto = (texto or "").strip().replace(",", ".")
    if not texto:
        return None
    try:
        return float(texto)
    except ValueError:
        raise ErrorFormato(f"'{columna}' no es un numero: {texto!r}") from None


def _goles(texto: str, columna: str) -> int | None:
    texto = (texto or "").strip()
    if not texto:
        return None
    if not texto.isdigit():
        raise ErrorFormato(f"'{columna}' no es un numero de goles: {texto!r}")
    return int(texto)


def _marcador(texto: str, columna: str) -> tuple[int, int]:
    encontrado = MARCADOR.match(texto or "")
    if encontrado is None:
        raise ErrorFormato(f"'{columna}' con formato desconocido: {texto!r}")
    return int(encontrado[1]), int(encontrado[2])


def _normalizar_fila(fila: dict[str, str], version: str, linea: int) -> dict:
    """Convierte una fila de la hoja en los campos de la tabla. Lanza
    ErrorFormato si alguna celda no se sabe leer."""
    local, visitante = fila.get("Local", ""), fila.get("Visitante", "")
    if not local or not visitante:
        raise ErrorFormato("falta el local o el visitante")
    try:
        registrada = date.fromisoformat(fila.get("Fecha registro", ""))
    except ValueError:
        raise ErrorFormato(f"'Fecha registro' no es una fecha: {fila.get('Fecha registro')!r}") from None

    salida = {"linea": linea, "version": version, "fecha_registro": registrada,
              "temporada": temporada_en_curso(registrada), "local": local, "visitante": visitante,
              "lambda_local": _numero(fila.get("xG Local", ""), "xG Local"),
              "lambda_visitante": _numero(fila.get("xG Visitante", ""), "xG Visitante")}
    for columna, campo in PROBABILIDADES.items():
        salida[campo] = _porcentaje(fila.get(columna, ""), columna)
    for campo in OBLIGATORIAS:
        if salida[campo] is None:
            raise ErrorFormato(f"falta '{campo}'")

    salida["marcador_top"] = "{}-{}".format(*_marcador(fila.get("Marcador top (predicho)", ""),
                                                      "Marcador top (predicho)"))
    prediccion = PREDICCION_1X2.get(_normalizar_texto(fila.get("Predicción 1X2", "")))
    if prediccion is None:
        raise ErrorFormato(f"'Predicción 1X2' desconocida: {fila.get('Predicción 1X2')!r}")
    salida["prediccion_1x2"] = prediccion

    goles_local = _goles(fila.get("Goles reales Local", ""), "Goles reales Local")
    goles_visitante = _goles(fila.get("Goles reales Visitante", ""), "Goles reales Visitante")
    real = fila.get("Marcador real", "")
    if (goles_local is None) != (goles_visitante is None):
        raise ErrorFormato("solo uno de los dos goles reales esta anotado")
    if goles_local is None and real:
        raise ErrorFormato(f"'Marcador real' {real!r} sin goles reales")
    if goles_local is not None and real and _marcador(real, "Marcador real") != (goles_local, goles_visitante):
        raise ErrorFormato(f"'Marcador real' {real!r} no coincide con los goles "
                           f"{goles_local}-{goles_visitante}")
    salida["goles_local"], salida["goles_visitante"] = goles_local, goles_visitante
    return salida


def _prediccion_coherente(fila: dict) -> bool:
    """La prediccion 1X2 anotada es la de mayor probabilidad (empates incluidos)."""
    probabilidades = {"Local": fila["p_local"], "Empate": fila["p_empate"],
                      "Visitante": fila["p_visitante"]}
    return probabilidades[fila["prediccion_1x2"]] == max(probabilidades.values())


def leer_hoja(ruta: Path) -> tuple[list[dict], dict]:
    """Lee la hoja sin tocar la base: devuelve las filas normalizadas (con su
    version) y los avisos {"separador", "duplicados", "conflictos", "formato",
    "1x2_incoherente"}."""
    avisos: dict = {"separador": False, "duplicados": 0, "conflictos": [], "formato": [],
                    "1x2_incoherente": []}
    version = VERSION_V1
    vistas: set[tuple[str, ...]] = set()
    validas: list[dict] = []
    with ruta.open(newline="", encoding="utf-8-sig") as f:
        lector = csv.reader(f)
        cabecera = [c.strip() for c in next(lector, [])]
        for celdas in lector:
            celdas = [c.strip() for c in celdas]
            fila = dict(zip(cabecera, celdas))
            # El separador no tiene equipos: se busca antes de descartar las
            # filas que no son partidos (vacias o con la leyenda).
            if not fila.get("Local") and not fila.get("Visitante"):
                if any(_normalizar_texto(c) == SEPARADOR for c in celdas):
                    avisos["separador"] = True
                    version = VERSION_V2
                continue
            clave_exacta = tuple(celdas)
            if clave_exacta in vistas:
                avisos["duplicados"] += 1
                continue
            vistas.add(clave_exacta)
            try:
                validas.append(_normalizar_fila(fila, version, lector.line_num))
            except ErrorFormato as error:
                avisos["formato"].append(f"linea {lector.line_num}: {fila.get('Local', '')} - "
                                         f"{fila.get('Visitante', '')}: {error}")

    # Dos filas distintas del mismo partido: no se importa ninguna.
    por_partido: dict[tuple[str, str, str], list[dict]] = {}
    for fila in validas:
        por_partido.setdefault((fila["temporada"], fila["local"], fila["visitante"]), []).append(fila)
    filas = []
    for fila in validas:
        repetidas = por_partido[(fila["temporada"], fila["local"], fila["visitante"])]
        if len(repetidas) > 1:
            if fila is repetidas[0]:
                lineas = ", ".join(str(r["linea"]) for r in repetidas)
                avisos["conflictos"].append(f"{fila['local']} - {fila['visitante']} "
                                            f"({fila['temporada']}): lineas {lineas}")
            continue
        if not _prediccion_coherente(fila):
            avisos["1x2_incoherente"].append(
                f"linea {fila['linea']}: {fila['local']} - {fila['visitante']}: dice "
                f"{fila['prediccion_1x2']} pero las probabilidades son "
                f"{fila['p_local']:.1%}/{fila['p_empate']:.1%}/{fila['p_visitante']:.1%}")
        filas.append(fila)
    return filas, avisos


def _imprimir_avisos(avisos: dict) -> None:
    if avisos["duplicados"]:
        print(f"[!] {avisos['duplicados']} filas duplicadas ignoradas")
    for conflicto in avisos["conflictos"]:
        print(f"[!] Filas distintas del mismo partido, no se importa ninguna: {conflicto}")
    for error in avisos["formato"]:
        print(f"[!] Fila omitida por formato: {error}")
    for incoherente in avisos["1x2_incoherente"]:
        print(f"[!] Prediccion 1X2 que no es la mas probable: {incoherente}")


def _buscar_partido(conn: sqlite3.Connection, fila: dict) -> tuple | None:
    """(id, fecha, goles_local, goles_visitante) del partido de la fila en E0."""
    return conn.execute(
        """SELECT p.id, p.fecha, p.goles_local, p.goles_visitante FROM partidos p
           JOIN equipos el ON el.id = p.equipo_local_id
           JOIN equipos ev ON ev.id = p.equipo_visitante_id
           WHERE p.temporada = ? AND p.liga = 'E0' AND el.nombre = ? AND ev.nombre = ?""",
        (fila["temporada"], fila["local"], fila["visitante"])).fetchone()


def auditar_transcripcion(filas: list[dict], conn: sqlite3.Connection,
                          version: str = VERSION_V2) -> dict:
    """Compara (solo lectura) las filas de la hoja de `version` con las
    predicciones automaticas del mismo partido. Devuelve {"comparadas",
    "max_diferencia", "diferencias", "sin_automatica"}: una diferencia es una
    probabilidad que se aleja mas de 1 punto o un marcador top distinto."""
    columnas = ", ".join(CAMPOS_AUDITADOS)
    auditoria: dict = {"comparadas": 0, "max_diferencia": 0.0, "diferencias": [],
                       "sin_automatica": []}
    for fila in filas:
        if fila["version"] != version:
            continue
        nombre = f"{fila['local']} - {fila['visitante']}"
        encontrado = _buscar_partido(conn, fila)
        automaticas = [] if encontrado is None else conn.execute(
            f"""SELECT version_modelo, marcador_top, {columnas} FROM predicciones
                WHERE partido_id = ? AND origen = 'automatico'""", (encontrado[0],)).fetchall()
        automaticas = [a for a in automaticas if not registro.es_candidata(a[0])]
        if not automaticas:
            auditoria["sin_automatica"].append(nombre)
            continue
        for version_auto, marcador, *probabilidades in automaticas:
            auditoria["comparadas"] += 1
            for campo, automatica in zip(CAMPOS_AUDITADOS, probabilidades):
                if fila[campo] is None or automatica is None:
                    continue
                diferencia = abs(fila[campo] - automatica)
                auditoria["max_diferencia"] = max(auditoria["max_diferencia"], diferencia)
                if diferencia > TOLERANCIA_AUDITORIA:
                    auditoria["diferencias"].append(
                        f"{nombre} [{version_auto}]: {campo} hoja {fila[campo]:.1%} "
                        f"y registro {automatica:.1%}")
            if marcador != fila["marcador_top"]:
                auditoria["diferencias"].append(
                    f"{nombre} [{version_auto}]: marcador top hoja {fila['marcador_top']} "
                    f"y registro {marcador}")
    return auditoria


def importar(ruta: Path, conn: sqlite3.Connection,
             bloques: tuple[str, ...] = ("v1", "v2")) -> dict:
    desconocidos = [b for b in bloques if b not in BLOQUES]
    if desconocidos:
        raise ValueError(f"Bloques desconocidos: {desconocidos} (validos: {list(BLOQUES)})")
    versiones = {BLOQUES[b] for b in bloques}
    registro.asegurar_tabla(conn)
    filas, avisos = leer_hoja(ruta)
    _imprimir_avisos(avisos)
    cuenta: dict = {"importadas": 0, "ya_estaban": 0, "sin_partido": 0,
                    "registro_posterior_al_partido": 0, "resultado_distinto": [],
                    "avisos": avisos}

    for fila in filas:
        if fila["version"] not in versiones:
            continue
        encontrado = _buscar_partido(conn, fila)
        if encontrado is None:
            cuenta["sin_partido"] += 1
            print(f"[!] No encuentro en la base: {fila['local']} - {fila['visitante']}")
            continue
        partido_id, fecha_partido, goles_local, goles_visitante = encontrado
        if fila["fecha_registro"] > date.fromisoformat(fecha_partido):
            cuenta["registro_posterior_al_partido"] += 1
        hoja = (fila["goles_local"], fila["goles_visitante"])
        base = (goles_local, goles_visitante)
        if None not in hoja and None not in base and hoja != base:
            aviso = (f"{fila['local']} - {fila['visitante']} ({fecha_partido}): la hoja dice "
                     f"{hoja[0]}-{hoja[1]} y la base {base[0]}-{base[1]}")
            cuenta["resultado_distinto"].append(aviso)
            print(f"[!] Resultado distinto, manda la base: {aviso}")

        insertadas = conn.execute(
            """INSERT OR IGNORE INTO predicciones (
                   fecha_prediccion, partido_id, version_modelo, origen,
                   lambda_local, lambda_visitante, p_local, p_empate, p_visitante,
                   p_mas_15, p_mas_25, p_mas_35, p_ambos_marcan, p_local_menos_15,
                   marcador_top)
               VALUES (?, ?, ?, 'hoja_manual', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (fila["fecha_registro"].isoformat(), partido_id, fila["version"],
             fila["lambda_local"], fila["lambda_visitante"],
             fila["p_local"], fila["p_empate"], fila["p_visitante"],
             fila["p_mas_15"], fila["p_mas_25"], fila["p_mas_35"],
             fila["p_ambos_marcan"], fila["p_local_menos_15"],
             fila["marcador_top"])).rowcount
        cuenta["importadas" if insertadas else "ya_estaban"] += 1
    conn.commit()
    return cuenta


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa la hoja de seguimiento manual.")
    parser.add_argument("ruta", nargs="?", type=Path, default=RUTA_POR_DEFECTO)
    parser.add_argument("--bloques", default="v1,v2",
                        help="bloques a importar, separados por comas (por defecto: v1,v2)")
    parser.add_argument("--auditar", action="store_true",
                        help="no importa: compara el bloque v2 con el registro automatico")
    args = parser.parse_args()
    bloques = tuple(b.strip() for b in args.bloques.split(",") if b.strip())
    if not bloques or any(b not in BLOQUES for b in bloques):
        parser.error(f"--bloques acepta {', '.join(BLOQUES)} separados por comas")
    if not args.ruta.exists():
        print(f"\nNo encuentro {args.ruta}.\n")
        sys.exit(1)
    if args.auditar:
        conn = sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)
        filas, avisos = leer_hoja(args.ruta)
        _imprimir_avisos(avisos)
        auditoria = auditar_transcripcion(filas, conn)
        conn.close()
        print(f"\nAuditoria de transcripcion ({VERSION_V2} contra el registro automatico): "
              f"{auditoria['comparadas']} comparaciones, diferencia maxima "
              f"{auditoria['max_diferencia'] * 100:.2f} puntos.")
        for diferencia in auditoria["diferencias"]:
            print(f"[!] {diferencia}")
        for nombre in auditoria["sin_automatica"]:
            print(f"[!] Sin prediccion automatica en la base: {nombre}")
        print(f"{len(auditoria['diferencias'])} diferencias de mas de 1 punto o de marcador.\n")
        return
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    cuenta = importar(args.ruta, conn, bloques)
    conn.close()
    print(f"\nImportadas {cuenta['importadas']} predicciones "
          f"({cuenta['ya_estaban']} ya estaban, {cuenta['sin_partido']} sin partido en la base).")
    if cuenta["registro_posterior_al_partido"]:
        print(f"{cuenta['registro_posterior_al_partido']} filas se anotaron uno o dos dias "
              "despues de la fecha del partido (ver docs/datos.md).")
    print("Mira el resultado con:  python predecir.py evaluar\n")


if __name__ == "__main__":
    main()
