"""Piezas comunes de la ingesta desde football-data.co.uk.

Las usan `cargar_datos.py` (historico completo) y `actualizar_resultados.py`
(temporada en curso + proximos partidos). Antes cada script tenia su propia
copia de estas funciones y se habian ido separando: uno cargaba solo E0, el
otro tenia la temporada escrita a mano. Aca vive la unica version.

De donde sale cada dato (ver tambien docs/datos.md)
---------------------------------------------------
Un CSV por liga y temporada:

    https://www.football-data.co.uk/mmz4281/<codigo>/<liga>.csv
    codigo = '2627' para 2026/2027; liga = 'E0' (Premier) o 'E1' (Championship)

y un CSV unico con los partidos todavia no jugados de todas las ligas:

    https://www.football-data.co.uk/fixtures.csv

Columnas que se leen: Date, HomeTeam, AwayTeam, FTHG, FTAG (resultado);
HS/AS, HST/AST, HC/AC, HF/AF, HY/AY, HR/AR (estadisticas); y las cuotas que
detalla `extraer_cuotas`.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import requests

from equipos_premier import resolver_equipo

# Anclado al directorio del script (no al cwd): si se ejecuta como
# `python .\BD_SQLITE\actualizar_resultados.py` desde la raiz del repo,
# una ruta relativa aca abre/crea un .db vacio en la raiz en vez de usar
# BD_SQLITE\futbol_predicciones.db -- sqlite3.connect() lo crea en
# silencio, y el primer INSERT falla con "no such table: equipos".
DB_PATH = Path(__file__).resolve().parent / "futbol_predicciones.db"
TIMEOUT = 30  # segundos. Una descarga que se cuelgue no debe trabar todo.

URL_TEMPORADA = "https://www.football-data.co.uk/mmz4281/{codigo}/{liga}.csv"
URL_PROXIMOS = "https://www.football-data.co.uk/fixtures.csv"

# Premier League + Championship. E1 no es opcional: de ahi salen los
# ascendidos de cada temporada (ver futbol/fuentes/bd_local.py).
LIGAS: dict[str, str] = {
    "E0": "Premier League",
    "E1": "Championship",
}


# --------------------------------------------------------------- conversiones

def parsear_fecha(fecha_str) -> str | None:
    """'19/08/2000' o '19/08/00' -> '2000-08-19'. None si no se entiende."""
    if pd.isna(fecha_str):
        return None
    fecha_str = str(fecha_str).strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(fecha_str, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def safe_int(val) -> int | None:
    try:
        if pd.notna(val):
            return int(float(val))
    except (ValueError, TypeError):
        pass
    return None


def safe_float(val) -> float | None:
    try:
        if pd.notna(val):
            return float(val)
    except (ValueError, TypeError):
        pass
    return None


# ----------------------------------------------------------------- temporadas

def temporada_en_curso(hoy: date | None = None) -> str:
    """Temporada a la que pertenece `hoy` (por defecto, la fecha actual).

    El corte es el 1 de julio: en agosto 2026 devuelve '2026/2027'; en mayo
    2026, '2025/2026'.
    """
    hoy = hoy or date.today()
    inicio = hoy.year if hoy.month >= 7 else hoy.year - 1
    return f"{inicio}/{inicio + 1}"


def codigo_temporada(etiqueta: str) -> str:
    """'2026/2027' -> '2627', el codigo que usa football-data en la URL."""
    inicio, fin = etiqueta.split("/")
    return f"{inicio[-2:]}{fin[-2:]}"


def generar_temporadas(anio_inicio: int, anio_fin: int) -> list[str]:
    """Etiquetas de temporada desde anio_inicio/anio_inicio+1 hasta la que
    EMPIEZA en anio_fin, inclusive. generar_temporadas(2000, 2002) ->
    ['2000/2001', '2001/2002', '2002/2003']."""
    return [f"{y}/{y + 1}" for y in range(anio_inicio, anio_fin + 1)]


def url_temporada(etiqueta: str, liga: str) -> str:
    return URL_TEMPORADA.format(codigo=codigo_temporada(etiqueta), liga=liga)


# -------------------------------------------------------------------- lectura

def leer_csv(cuerpo: str) -> pd.DataFrame:
    """Interpreta un CSV de football-data.co.uk sin perder filas.

    Varias temporadas viejas traen filas con comas de sobra al final (mas
    campos que la cabecera; los sobrantes van vacios). `pd.read_csv` con
    on_bad_lines="skip" las descartaba EN SILENCIO: asi se perdian 282
    partidos (45 de Premier 2003/04, 45 de Premier 2004/05 y 192 de
    Championship 2002/03 y 2004/05). Aca cada fila se recorta o se rellena
    al ancho de la cabecera, asi que no se descarta ninguna.
    """
    filas = list(csv.reader(io.StringIO(cuerpo)))
    if not filas:
        return pd.DataFrame()

    cabecera = [c.strip() for c in filas[0]]
    # Algunas cabeceras traen columnas sin nombre al final: se descartan. Si
    # un nombre se repite, manda la primera aparicion.
    columnas, nombres = [], []
    for i, nombre in enumerate(cabecera):
        if nombre and nombre not in nombres:
            columnas.append(i)
            nombres.append(nombre)

    datos = []
    for fila in filas[1:]:
        if not any(campo.strip() for campo in fila):
            continue  # linea en blanco (suele haber alguna al final)
        fila = fila + [""] * (len(cabecera) - len(fila))
        datos.append([fila[i].strip() for i in columnas])

    df = pd.DataFrame(datos, columns=nombres)
    return df.replace("", pd.NA)


def descargar(url: str, etiqueta: str) -> str | None:
    """Descarga un CSV de football-data.co.uk y devuelve su texto.

    None si no esta disponible (temporada no publicada, red caida, etc.) --
    avisa por consola, nunca lanza.
    """
    try:
        resp = requests.get(url, timeout=TIMEOUT)
    except requests.RequestException as e:
        print(f"[!] No se pudo descargar {etiqueta}: {e}")
        return None

    # football-data.co.uk responde con una pagina HTML (a veces con status
    # 300 "Multiple Choices", que requests NO trata como error -- solo
    # levanta excepcion en 4xx/5xx) cuando el archivo todavia no esta
    # publicado. Detectarlo aca evita mandarle HTML al lector de CSV.
    # utf-8-sig, no latin1: football-data.co.uk manda el CSV con BOM al
    # principio, que con latin1 queda pegado al nombre de la primera columna
    # ("Div") y rompe sin avisar cualquier lookup contra ella.
    cuerpo = resp.content.decode("utf-8-sig", errors="replace")
    es_html = "<html" in cuerpo[:300].lower()
    if resp.status_code != 200 or len(resp.content) < 500 or es_html:
        print(f"[!] {etiqueta} aun no disponible en football-data.co.uk "
              f"(status {resp.status_code})")
        return None
    return cuerpo


def descargar_csv(url: str, etiqueta: str) -> pd.DataFrame | None:
    """`descargar` + `leer_csv`. None si el archivo no esta disponible."""
    cuerpo = descargar(url, etiqueta)
    return None if cuerpo is None else leer_csv(cuerpo)


# --------------------------------------------------------------------- cuotas

def _primera(row, columnas: tuple[str, ...]) -> float | None:
    """Primer valor valido (> 1.0, o sea una cuota decimal real) entre varias
    columnas candidatas, en orden de preferencia."""
    for columna in columnas:
        valor = safe_float(row.get(columna))
        if valor is not None and valor > 1.0:
            return valor
    return None


def _trio(row, casas: tuple[tuple[str, str, str], ...]) -> tuple | None:
    """Local/empate/visitante de UNA misma casa: la primera que tenga los
    tres precios. Mezclar casas dentro de un mismo partido daria un margen
    que no es el de ninguna."""
    for columnas in casas:
        valores = tuple(_primera(row, (c,)) for c in columnas)
        if None not in valores:
            return valores
    return None


def extraer_cuotas(row) -> list[tuple[str, float, float, float | None, float]]:
    """Cuotas de un partido como filas (mercado, linea, local, empate, visitante).

    La tabla se llama `cuotas_cierre` por razones historicas, pero NO todos
    sus mercados son de cierre:

    '1x2'               cuota pre-partido (la que football-data recoge unos
                        dias antes): Pinnacle (PS*) si esta; si no, Bet365
                        (B365*); si no, el promedio de casas (Avg*, BbAv*).
                        Es la referencia "mercado" de siempre del backtest.
    '1x2_cierre'        cuota de CIERRE real: Pinnacle (PSC*), Bet365
                        (B365C*) o promedio (AvgC*). Solo existe desde
                        2012/13. Es un rival mas duro que la pre-partido.
    'over_under'        mas/menos de 2.5 goles, pre-partido: Bet365, promedio.
                        cuota_local = mas de 2.5; cuota_visitante = menos.
    'over_under_cierre' idem, de cierre (desde 2019/20).
    'handicap_asiatico' linea y precios pre-partido del handicap del local.

    linea = 0.0 en los mercados sin linea (1x2): NULL en una columna UNIQUE
    nunca deduplica en SQLite (cada NULL cuenta como distinto), asi que 0.0
    es el centinela de "sin linea" para toda la tabla.
    """
    cuotas = []

    pre = _trio(row, (("PSH", "PSD", "PSA"), ("B365H", "B365D", "B365A"),
                      ("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA")))
    if pre:
        cuotas.append(("1x2", 0.0, *pre))

    cierre = _trio(row, (("PSCH", "PSCD", "PSCA"), ("B365CH", "B365CD", "B365CA"),
                         ("AvgCH", "AvgCD", "AvgCA")))
    if cierre:
        cuotas.append(("1x2_cierre", 0.0, *cierre))

    for mercado, casas in (
        ("over_under", (("B365>2.5", "B365<2.5"), ("Avg>2.5", "Avg<2.5"),
                        ("BbAv>2.5", "BbAv<2.5"))),
        ("over_under_cierre", (("PC>2.5", "PC<2.5"), ("B365C>2.5", "B365C<2.5"),
                               ("AvgC>2.5", "AvgC<2.5"))),
    ):
        for col_mas, col_menos in casas:
            mas, menos = _primera(row, (col_mas,)), _primera(row, (col_menos,))
            if mas and menos:
                cuotas.append((mercado, 2.5, mas, None, menos))
                break

    linea_ah = safe_float(row.get("AHh"))
    if linea_ah is None:
        linea_ah = safe_float(row.get("BbAHh"))
    ah_local = _primera(row, ("B365AHH", "AvgAHH", "BbAvAHH"))
    ah_visita = _primera(row, ("B365AHA", "AvgAHA", "BbAvAHA"))
    if linea_ah is not None and ah_local and ah_visita:
        cuotas.append(("handicap_asiatico", linea_ah, ah_local, None, ah_visita))

    return cuotas


# ------------------------------------------------------------------ escritura

def conectar(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _id_equipo(cursor, nombre_csv: str, liga: str) -> int:
    """Id del equipo, creandolo si hace falta.

    `nombre` guarda el string crudo del CSV: es la clave con la que se lo
    busca siempre, este o no en el catalogo. silencioso=True porque los
    clubes que solo jugaron Championship no estan catalogados y avisar en
    cada fila inundaria la consola; el resumen sale de `equipos_sin_codigo`.
    """
    codigo, nombre_corto = resolver_equipo(nombre_csv, silencioso=True)
    cursor.execute(
        "INSERT OR IGNORE INTO equipos (nombre, nombre_normalizado, codigo, liga_actual) "
        "VALUES (?, ?, ?, ?)",
        (nombre_csv, nombre_corto, codigo, liga))
    cursor.execute("SELECT id FROM equipos WHERE nombre = ?", (nombre_csv,))
    return cursor.fetchone()[0]


def guardar_partido(cursor, fecha: str, local_csv: str, visitante_csv: str,
                    temporada: str, liga: str, row) -> int:
    """Inserta o actualiza un partido -- jugado o pendiente -- con sus
    estadisticas y cuotas. Devuelve el id del partido.

    Sirve para las dos fuentes (CSV de temporada y fixtures.csv): la unica
    diferencia es si `row` trae FTHG/FTAG o no.

    El partido se identifica por (temporada, liga, local, visitante), no por
    la fecha: en una liga ese cruce se juega una sola vez por temporada. Asi
    un partido aplazado actualiza su fila en vez de dejar la vieja colgada
    como "proximo" para siempre. Y un resultado ya cargado nunca se pisa con
    una fila sin goles (fixtures.csv desactualizado).
    """
    local_id = _id_equipo(cursor, local_csv, liga)
    visitante_id = _id_equipo(cursor, visitante_csv, liga)
    goles_l = safe_int(row.get("FTHG"))
    goles_v = safe_int(row.get("FTAG"))
    trae_resultado = goles_l is not None and goles_v is not None

    cursor.execute(
        "SELECT id, goles_local FROM partidos "
        "WHERE temporada = ? AND liga = ? AND equipo_local_id = ? AND equipo_visitante_id = ?",
        (temporada, liga, local_id, visitante_id))
    existente = cursor.fetchone()

    if existente is None:
        cursor.execute(
            "INSERT INTO partidos (fecha, temporada, liga, equipo_local_id, "
            "equipo_visitante_id, goles_local, goles_visitante) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (fecha, temporada, liga, local_id, visitante_id,
             goles_l if trae_resultado else None, goles_v if trae_resultado else None))
        partido_id = cursor.lastrowid
    else:
        partido_id, goles_previos = existente
        if goles_previos is not None and not trae_resultado:
            return partido_id  # ya jugado: una fila sin resultado no aporta nada
        if trae_resultado:
            cursor.execute(
                "UPDATE partidos SET fecha = ?, goles_local = ?, goles_visitante = ? WHERE id = ?",
                (fecha, goles_l, goles_v, partido_id))
        else:
            cursor.execute("UPDATE partidos SET fecha = ? WHERE id = ?", (fecha, partido_id))

    if safe_int(row.get("HS")) is not None:
        cursor.execute("""
            INSERT OR REPLACE INTO estadisticas_partido (
                partido_id, tiros_local, tiros_visitante, tiros_puerta_local, tiros_puerta_visitante,
                corners_local, corners_visitante, faltas_local, faltas_visitante,
                tarjetas_am_local, tarjetas_am_visitante, tarjetas_roj_local, tarjetas_roj_visitante
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            partido_id,
            safe_int(row.get("HS")), safe_int(row.get("AS")),
            safe_int(row.get("HST")), safe_int(row.get("AST")),
            safe_int(row.get("HC")), safe_int(row.get("AC")),
            safe_int(row.get("HF")), safe_int(row.get("AF")),
            safe_int(row.get("HY")), safe_int(row.get("AY")),
            safe_int(row.get("HR")), safe_int(row.get("AR")),
        ))

    cuotas = extraer_cuotas(row)
    if cuotas:
        cursor.executemany("""
            INSERT OR REPLACE INTO cuotas_cierre
                (partido_id, mercado, linea, cuota_local, cuota_empate, cuota_visitante)
            VALUES (?, ?, ?, ?, ?, ?)
        """, [(partido_id, *c) for c in cuotas])

    return partido_id


def cargar_dataframe(conn: sqlite3.Connection, df: pd.DataFrame, temporada: str,
                     liga: str, solo_jugados: bool = False) -> tuple[int, int]:
    """Vuelca a la base todas las filas de `df`. Devuelve (procesados, errores).

    Una fila mala no tira el archivo entero: se avisa y se sigue con la
    siguiente. El commit queda a cargo del llamador.
    """
    cursor = conn.cursor()
    procesados = errores = 0
    for _, row in df.iterrows():
        fecha = parsear_fecha(row.get("Date"))
        local_csv, visitante_csv = row.get("HomeTeam"), row.get("AwayTeam")
        if not fecha or pd.isna(local_csv) or pd.isna(visitante_csv):
            continue
        if solo_jugados and (safe_int(row.get("FTHG")) is None
                             or safe_int(row.get("FTAG")) is None):
            continue
        local_csv, visitante_csv = str(local_csv).strip(), str(visitante_csv).strip()
        try:
            guardar_partido(cursor, fecha, local_csv, visitante_csv, temporada, liga, row)
            procesados += 1
        except Exception as e:
            errores += 1
            print(f"[!] Fila con error ({fecha} {local_csv} vs {visitante_csv}): {e}")
    return procesados, errores


def refrescar_liga_actual(conn: sqlite3.Connection) -> None:
    """Deja en equipos.liga_actual la liga del partido mas reciente de cada
    equipo. Antes quedaba fijada para siempre la liga del primer partido que
    se habia cargado de ese equipo."""
    conn.execute("""
        UPDATE equipos SET liga_actual = (
            SELECT p.liga FROM partidos p
            WHERE p.equipo_local_id = equipos.id OR p.equipo_visitante_id = equipos.id
            ORDER BY p.fecha DESC LIMIT 1
        )
        WHERE EXISTS (
            SELECT 1 FROM partidos p
            WHERE p.equipo_local_id = equipos.id OR p.equipo_visitante_id = equipos.id
        )
    """)


def equipos_sin_codigo(conn: sqlite3.Connection) -> list[str]:
    """Equipos que no estan en el catalogo de equipos_premier.py."""
    return [f[0] for f in conn.execute(
        "SELECT nombre FROM equipos WHERE codigo IS NULL ORDER BY nombre")]
