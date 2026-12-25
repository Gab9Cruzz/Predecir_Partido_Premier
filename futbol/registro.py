"""Registro automatico de predicciones en la base local.

Reemplaza la hoja de calculo manual: cada vez que se predicen los proximos
partidos con `predecir.py proximos --registrar`, queda guardado en la tabla
`predicciones` lo que el modelo dijo, lo que decia el mercado en ese momento
y con que version del modelo. Cuando el partido se juega,
`predecir.py evaluar` cruza esas filas con el resultado real.

Reglas que hacen que el registro sea auditable
----------------------------------------------
* Una prediccion ya registrada NUNCA se sobrescribe: la clave es
  (partido, version del modelo) y un segundo intento se ignora. Asi no se
  puede "mejorar" a posteriori lo que se predijo antes del partido.
* Solo se registran partidos sin resultado y cuya fecha no es anterior a la
  de la prediccion.
* Se guardan SIEMPRE las probabilidades del modelo y las del mercado, no una
  sola "fuente": la comparacion modelo-mercado es lo que mas interesa medir.
* La version del modelo incluye el commit de git, si habia cambios sin
  commitear y todos los hiperparametros: dos filas con la misma version
  salieron del mismo modelo.
"""

from __future__ import annotations

import csv
import json
import sqlite3
import subprocess
from datetime import date, datetime
from pathlib import Path

from futbol.fuentes.base import Partido
from futbol.modelo.dixon_coles import DixonColes, Prediccion
from futbol.modelo.mercado import probabilidades_implicitas

RAIZ = Path(__file__).resolve().parents[1]

# Configuraciones congeladas que se registran en paralelo (D-05).
RUTA_CONFIGURACIONES = RAIZ / "datos" / "configuraciones.json"
# D-01: con menos partidos comunes no se comparan configuraciones para decidir.
MINIMO_PARTIDOS_COMPARACION = 100
# Las 10 predicciones de la candidata del 2026-12-25 se registraron 66 minutos
# despues que las de la actual, con los mismos datos (H-2 de
# docs/auditoria_v2.md: se regeneran con diferencia 0). Son la misma tanda.
MISMA_TANDA = {"2026-12-25T11:38:21": "2026-12-25T10:32:00"}

DDL_PREDICCIONES = """
CREATE TABLE IF NOT EXISTS predicciones (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha_prediccion  TEXT NOT NULL,      -- cuando se hizo (ISO, con hora si es automatica)
    partido_id        INTEGER NOT NULL REFERENCES partidos(id) ON DELETE CASCADE,
    version_modelo    TEXT NOT NULL,      -- commit + hiperparametros (ver version_modelo())
    origen            TEXT NOT NULL DEFAULT 'automatico',  -- 'automatico' | 'hoja_manual'
    fuente_mostrada   TEXT,               -- 'modelo' o 'mercado': lo que mostro `proximos`
    lambda_local      REAL NOT NULL,      -- goles esperados del local
    lambda_visitante  REAL NOT NULL,
    p_local           REAL NOT NULL,      -- 1X2 del MODELO
    p_empate          REAL NOT NULL,
    p_visitante       REAL NOT NULL,
    p_mas_15          REAL,
    p_mas_25          REAL,
    p_mas_35          REAL,
    p_ambos_marcan    REAL,
    p_local_menos_15  REAL,
    marcador_top      TEXT,
    p_marcador_top    REAL,               -- probabilidad del marcador top (desde D-04)
    cuota_local       REAL,               -- cuotas 1x2 del mercado EN ESE MOMENTO
    cuota_empate      REAL,
    cuota_visitante   REAL,
    m_local           REAL,               -- su probabilidad implicita (metodo potencia)
    m_empate          REAL,
    m_visitante       REAL,
    cuota_mas_25      REAL,
    cuota_menos_25    REAL,
    UNIQUE(partido_id, version_modelo)
);
CREATE INDEX IF NOT EXISTS idx_predicciones_partido ON predicciones(partido_id);
"""


# Columnas agregadas despues de crear la tabla: (nombre, tipo). Las filas
# anteriores quedan con NULL: no se inventa lo que no se guardo.
COLUMNAS_NUEVAS = (("p_marcador_top", "REAL"),)


def asegurar_tabla(conn: sqlite3.Connection) -> None:
    """Crea la tabla `predicciones` si todavia no existe y le agrega las
    columnas nuevas que le falten (idempotente)."""
    conn.executescript(DDL_PREDICCIONES)
    existentes = {fila[1] for fila in conn.execute("PRAGMA table_info(predicciones)")}
    for nombre, tipo in COLUMNAS_NUEVAS:
        if nombre not in existentes:
            conn.execute(f"ALTER TABLE predicciones ADD COLUMN {nombre} {tipo}")
    conn.commit()


# -------------------------------------------------------------------- version

def _git(*argumentos: str) -> str | None:
    try:
        salida = subprocess.run(["git", *argumentos], cwd=RAIZ, capture_output=True,
                                text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return salida.stdout.strip()


def arbol_sucio() -> bool:
    """True si el arbol de git tiene cambios sin commitear en archivos
    rastreados (la version del modelo llevaria '+sucio'). Si hay repositorio
    pero git no responde, tambien: no se puede asegurar que este limpio."""
    estado = _git("status", "--porcelain", "--untracked-files=no")
    if estado is None:
        return (RAIZ / ".git").exists()
    return bool(estado)


def version_modelo(modelo: DixonColes,
                   correccion_ascenso: tuple[float, float] | None = None) -> str:
    """Identifica con que modelo se hizo una prediccion: commit de git
    (con '+sucio' si habia cambios sin commitear) mas los hiperparametros."""
    commit = _git("rev-parse", "--short", "HEAD") or "sin-git"
    if commit != "sin-git" and arbol_sucio():
        commit += "+sucio"
    partes = [commit]
    partes += [f"{k}={v}" for k, v in modelo.hiperparametros().items()]
    if correccion_ascenso is not None:
        partes.append(f"ascenso={correccion_ascenso[0]}/{correccion_ascenso[1]}")
    return "|".join(partes)


def cargar_configuraciones(ruta: Path | None = None) -> dict[str, dict]:
    """Las configuraciones congeladas, nombre -> argumentos de DixonColes.
    Sin archivo no hay ninguna: solo se registra el modelo de la CLI."""
    ruta = ruta or RUTA_CONFIGURACIONES
    if not ruta.exists():
        return {}
    configuraciones = json.loads(ruta.read_text(encoding="utf-8"))
    if (not isinstance(configuraciones, dict) or "actual" not in configuraciones
            or not all(isinstance(c, dict) for c in configuraciones.values())):
        raise ValueError(f"{ruta} debe ser un objeto con la clave 'actual' y un objeto "
                         "de argumentos por configuracion.")
    return configuraciones


def es_candidata(version: str) -> bool:
    """True si la version es de una configuracion congelada distinta de la
    actual: se registra en paralelo, pero no es lo que muestra `proximos`."""
    candidatas = {"|".join(f"{k}={v}" for k, v in DixonColes(**config).hiperparametros().items())
                  for nombre, config in cargar_configuraciones().items() if nombre != "actual"}
    return configuracion(version).split("|ascenso=")[0] in candidatas


# ------------------------------------------------------------------- escritura

def id_partido(conn: sqlite3.Connection, partido: Partido) -> int | None:
    """Id del partido en la base (por temporada, liga y equipos)."""
    fila = conn.execute(
        """SELECT p.id FROM partidos p
           JOIN equipos el ON el.id = p.equipo_local_id
           JOIN equipos ev ON ev.id = p.equipo_visitante_id
           WHERE p.temporada = ? AND p.liga = ? AND el.nombre = ? AND ev.nombre = ?""",
        (partido.temporada, partido.liga, partido.local, partido.visitante)).fetchone()
    return None if fila is None else fila[0]


def registrar(conn: sqlite3.Connection, partido: Partido, pred: Prediccion,
              version: str, fuente_mostrada: str,
              ahora: datetime | None = None) -> str:
    """Guarda la prediccion de un partido pendiente.

    Devuelve 'registrada', 'ya_existia' (esa version ya habia predicho ese
    partido: no se toca), 'ya_jugado', 'fecha_pasada' o 'sin_partido'.
    """
    ahora = ahora or datetime.now().replace(microsecond=0)
    if partido.jugado:
        return "ya_jugado"
    if partido.fecha < ahora.date():
        return "fecha_pasada"   # sin resultado cargado, pero ya deberia haberse jugado
    partido_id = id_partido(conn, partido)
    if partido_id is None:
        return "sin_partido"

    m = (None, None, None)
    if partido.tiene_cuotas:
        m = tuple(float(x) for x in probabilidades_implicitas(
            (partido.cuota_local, partido.cuota_empate, partido.cuota_visitante),
            metodo="potencia"))
    cursor = conn.execute(
        """INSERT OR IGNORE INTO predicciones (
               fecha_prediccion, partido_id, version_modelo, origen, fuente_mostrada,
               lambda_local, lambda_visitante, p_local, p_empate, p_visitante,
               p_mas_15, p_mas_25, p_mas_35, p_ambos_marcan, p_local_menos_15, marcador_top,
               p_marcador_top,
               cuota_local, cuota_empate, cuota_visitante, m_local, m_empate, m_visitante,
               cuota_mas_25, cuota_menos_25)
           VALUES (?, ?, ?, 'automatico', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                   ?, ?, ?, ?, ?, ?, ?, ?)""",
        (ahora.isoformat(), partido_id, version, fuente_mostrada,
         pred.goles_esperados_local, pred.goles_esperados_visitante,
         pred.prob_local, pred.prob_empate, pred.prob_visitante,
         pred.prob_mas_de(1.5), pred.prob_mas_de(2.5), pred.prob_mas_de(3.5),
         pred.prob_ambos_marcan, pred.prob_handicap_asiatico(-1.5),
         pred.marcadores_probables[0][0], pred.marcadores_probables[0][1],
         partido.cuota_local, partido.cuota_empate, partido.cuota_visitante, *m,
         partido.cuota_mas_25, partido.cuota_menos_25))
    return "registrada" if cursor.rowcount else "ya_existia"


def decidir_registro(registrar: bool | None, jornada: bool,
                     sucio: bool) -> tuple[bool, str | None]:
    """Si `proximos` registra las predicciones, y el aviso que lo explica (D-02).

    `registrar` es True con --registrar, False con --no-registrar y None si no
    se pidio nada. Con --jornada (atajo --all) se registra por defecto, salvo
    que el arbol de git tenga cambios sin commitear: esa version ('+sucio') es
    de desarrollo, no de produccion. Sin --jornada no cambia nada: solo
    registra si se pide."""
    if registrar is not None:
        return registrar, None
    if not jornada:
        return False, None
    if sucio:
        return False, ("Hay cambios sin commitear (version '+sucio'): no se registra por "
                       "defecto. Usa --registrar para registrar igual.")
    return True, None


def sin_registrar(conn: sqlite3.Connection, partidos: list[Partido],
                  version: str) -> list[Partido]:
    """Los partidos que no tienen prediccion registrada con `version`
    (solo lectura)."""
    hay_tabla = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' "
                             "AND name = 'predicciones'").fetchone()
    faltan = []
    for partido in partidos:
        partido_id = id_partido(conn, partido)
        registrada = hay_tabla and partido_id is not None and conn.execute(
            "SELECT 1 FROM predicciones WHERE partido_id = ? AND version_modelo = ?",
            (partido_id, version)).fetchone()
        if not registrada:
            faltan.append(partido)
    return faltan


# ------------------------------------------------------------------ evaluacion

def detalle_por_version(conn: sqlite3.Connection,
                        version: str | None = None) -> dict[str, list[dict]]:
    """Predicciones con resultado ya conocido, en el formato de
    futbol/evaluacion.py: un diccionario version -> lista de filas por partido.

    Si una prediccion no guardo las cuotas del momento (la hoja manual no las
    tenia), se usan las 1x2 pre-partido de la base y la fila lo avisa con
    `cuotas_de_base=True`: no son necesariamente las que habia al predecir.
    """
    filtro, parametros = ("AND r.version_modelo = ?", (version,)) if version else ("", ())
    filas = conn.execute(
        f"""SELECT r.version_modelo, p.fecha, p.temporada, el.nombre, ev.nombre,
                   p.goles_local, p.goles_visitante, r.fecha_prediccion,
                   r.lambda_local, r.lambda_visitante,
                   r.p_local, r.p_empate, r.p_visitante,
                   r.p_mas_15, r.p_mas_25, r.p_mas_35, r.p_ambos_marcan, r.p_local_menos_15,
                   r.marcador_top, r.m_local, r.m_empate, r.m_visitante, r.cuota_mas_25,
                   r.cuota_menos_25, c.cuota_local, c.cuota_empate, c.cuota_visitante
            FROM predicciones r
            JOIN partidos p ON p.id = r.partido_id
            JOIN equipos el ON el.id = p.equipo_local_id
            JOIN equipos ev ON ev.id = p.equipo_visitante_id
            LEFT JOIN cuotas_cierre c ON c.partido_id = p.id AND c.mercado = '1x2'
            WHERE p.goles_local IS NOT NULL {filtro}
            ORDER BY p.fecha, p.id""", parametros).fetchall()

    salida: dict[str, list[dict]] = {}
    for (ver, fecha, temporada, local, visitante, gl, gv, fecha_pred, xl, xv, pl, pe, pv,
         o15, o25, o35, btts, ah, top, ml, me, mv, cmas, cmenos, bl, be, bv) in filas:
        de_base = ml is None and None not in (bl, be, bv)
        if de_base:
            ml, me, mv = (float(x) for x in probabilidades_implicitas((bl, be, bv),
                                                                      metodo="potencia"))
        m_mas = None
        if None not in (cmas, cmenos):
            m_mas = float(probabilidades_implicitas((cmas, cmenos), metodo="potencia")[0])
        fila = {
            "fecha": date.fromisoformat(fecha), "temporada": temporada,
            "local": local, "visitante": visitante,
            "goles_local": gl, "goles_visitante": gv,
            "datos_hasta": fecha_pred[:10], "registrada_en": fecha_pred, "xg_local": xl, "xg_visitante": xv,
            "p_local": pl, "p_empate": pe, "p_visitante": pv,
            "p_mas_15": o15, "p_mas_25": o25, "p_mas_35": o35,
            "p_ambos_marcan": btts, "p_local_menos_15": ah, "marcador_top": top,
            "m_local": ml, "m_empate": me, "m_visitante": mv,
            "c_local": None, "c_empate": None, "c_visitante": None,
            "m_mas_25": m_mas,
            "cuotas_de_base": de_base,
        }
        salida.setdefault(ver, []).append(fila)
    return salida



def configuracion(version: str) -> str:
    """La version sin el commit ni el '+sucio': lo que sigue al primer '|'.
    Dos versiones con la misma configuracion son el mismo modelo con otro
    commit. Una version sin '|' (la hoja manual) es su propia configuracion."""
    return version.split("|", 1)[1] if "|" in version else version


def detalle_por_configuracion(por_version: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """Junta el detalle de las versiones con la misma configuracion. Si un
    partido quedo registrado con dos commits de la misma configuracion, se
    conserva la primera prediccion (la de datos mas antiguos)."""
    def momento(fila: dict) -> str:
        return fila.get("registrada_en", fila["datos_hasta"])

    salida: dict[str, dict[tuple, dict]] = {}
    for version, detalle in por_version.items():
        filas = salida.setdefault(configuracion(version), {})
        for fila in detalle:
            clave = (str(fila["fecha"]), fila["local"], fila["visitante"])
            if clave not in filas or momento(fila) < momento(filas[clave]):
                filas[clave] = fila
    return {config: sorted(filas.values(), key=lambda f: (str(f["fecha"]), f["local"]))
            for config, filas in salida.items()}


def emparejar(por_version: dict[str, list[dict]], config_a: str,
              config_b: str) -> tuple[list[dict], list[dict], int]:
    """Las predicciones de dos configuraciones hechas en la misma tanda (mismo
    momento, luego mismos datos), una pareja por partido: la primera tanda que
    tenga las dos. El tercer valor cuenta los partidos registrados con las dos
    pero nunca a la vez: compararlos daria ventaja a la mas tardia."""
    tandas: dict[str, dict[tuple, dict[str, dict]]] = {config_a: {}, config_b: {}}
    for version, detalle in por_version.items():
        config = configuracion(version)
        if config not in tandas:
            continue
        for fila in detalle:
            clave = (str(fila["fecha"]), fila["local"], fila["visitante"])
            momento = MISMA_TANDA.get(fila["registrada_en"], fila["registrada_en"])
            tandas[config].setdefault(clave, {}).setdefault(momento, fila)
    a, b, descartados = [], [], 0
    for clave in sorted(tandas[config_a].keys() & tandas[config_b].keys()):
        comunes = tandas[config_a][clave].keys() & tandas[config_b][clave].keys()
        if not comunes:
            descartados += 1
            continue
        a.append(tandas[config_a][clave][min(comunes)])
        b.append(tandas[config_b][clave][min(comunes)])
    return a, b, descartados


# ------------------------------------------------------------------- la hoja

# Las 29 columnas de la hoja manual (datos/seguimiento_predicciones.csv), con
# sus nombres exactos, y las que agrega la exportacion al final.
COLUMNAS_HOJA = (
    "Fecha registro", "Local", "Visitante", "xG Local", "xG Visitante",
    "Marcador top (predicho)", "Prob. marcador top %", "Prob. Local %", "Cuota justa Local",
    "Prob. Empate %", "Cuota justa Empate", "Prob. Visitante %", "Cuota justa Visitante",
    "Predicción 1X2", "Prob. +1.5 goles %", "Prob. +2.5 goles %", "Prob. +3.5 goles %",
    "Prob. Ambos Marcan %", "Prob. Local -1.5 %", "Prob. Doble Op. 1X %",
    "Prob. Doble Op. X2 %", "Goles reales Local", "Goles reales Visitante", "Marcador real",
    "Resultado real 1X2", "Acierto 1X2", "Acierto marcador exacto", "Acierto +2.5 goles",
    "Acierto Ambos Marcan",
)
COLUMNAS_EXTRA = (
    "Fecha partido", "Cuota Local", "Cuota Empate", "Cuota Visitante",
    "Prob. mercado Local %", "Prob. mercado Empate %", "Prob. mercado Visitante %",
    "Cuotas de la base", "Versión",
)
RESULTADOS_1X2 = ("Local", "Empate", "Visitante")


def _pct(p: float | None) -> str:
    return "" if p is None else f"{p * 100:.1f}"


def _si_no(valor: bool) -> str:
    return "Sí" if valor else "No"


def filas_hoja(conn: sqlite3.Connection, desde: date | None = None,
               version: str | None = None) -> list[dict[str, str]]:
    """Las predicciones registradas en el formato de la hoja manual, con o sin
    resultado (sin resultado, esas columnas quedan vacias). `desde` filtra por
    fecha del partido (>=) y `version` por la version exacta del modelo.

    Una fila por partido, que es lo que lee el importador: sin `version` no
    salen las candidatas (D-05) y, si un partido se registro con varios
    commits, sale la primera prediccion.

    Si la prediccion no guardo las cuotas del momento, se usan las 1x2
    pre-partido de la base y la columna 'Cuotas de la base' dice 'Sí'."""
    condiciones, parametros = [], []
    if desde is not None:
        condiciones.append("p.fecha >= ?")
        parametros.append(desde.isoformat())
    if version is not None:
        condiciones.append("r.version_modelo = ?")
        parametros.append(version)
    donde = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""
    consulta = conn.execute(
        f"""SELECT r.fecha_prediccion, p.fecha, el.nombre, ev.nombre, r.version_modelo,
                   r.lambda_local, r.lambda_visitante, r.marcador_top, r.p_marcador_top,
                   r.p_local, r.p_empate, r.p_visitante, r.p_mas_15, r.p_mas_25, r.p_mas_35,
                   r.p_ambos_marcan, r.p_local_menos_15, p.goles_local, p.goles_visitante,
                   r.cuota_local, r.cuota_empate, r.cuota_visitante,
                   r.m_local, r.m_empate, r.m_visitante,
                   c.cuota_local, c.cuota_empate, c.cuota_visitante
            FROM predicciones r
            JOIN partidos p ON p.id = r.partido_id
            JOIN equipos el ON el.id = p.equipo_local_id
            JOIN equipos ev ON ev.id = p.equipo_visitante_id
            LEFT JOIN cuotas_cierre c ON c.partido_id = p.id AND c.mercado = '1x2'
            {donde}
            ORDER BY p.fecha, p.id, r.fecha_prediccion, r.id""", parametros).fetchall()
    if version is None:
        candidatas = {v for v in {fila[4] for fila in consulta} if es_candidata(v)}
        primeras: dict[tuple, tuple] = {}
        for fila in consulta:
            if fila[4] not in candidatas:
                primeras.setdefault(fila[1:4], fila)
        consulta = list(primeras.values())

    salida = []
    for (fecha_pred, fecha, local, visitante, ver, xl, xv, top, p_top, pl, pe, pv,
         o15, o25, o35, btts, ah, gl, gv, cl, ce, cv, ml, me, mv, bl, be, bv) in consulta:
        de_base = ml is None and None not in (bl, be, bv)
        if de_base:
            cl, ce, cv = bl, be, bv
            ml, me, mv = (float(x) for x in probabilidades_implicitas((bl, be, bv),
                                                                      metodo="potencia"))
        probabilidades = (pl, pe, pv)
        prediccion = RESULTADOS_1X2[max(range(3), key=lambda i: probabilidades[i])]
        fila = {
            "Fecha registro": fecha_pred[:10], "Local": local, "Visitante": visitante,
            "xG Local": f"{xl:.2f}", "xG Visitante": f"{xv:.2f}",
            "Marcador top (predicho)": top or "", "Prob. marcador top %": _pct(p_top),
            "Prob. Local %": _pct(pl), "Cuota justa Local": f"{1 / pl:.2f}",
            "Prob. Empate %": _pct(pe), "Cuota justa Empate": f"{1 / pe:.2f}",
            "Prob. Visitante %": _pct(pv), "Cuota justa Visitante": f"{1 / pv:.2f}",
            "Predicción 1X2": prediccion,
            "Prob. +1.5 goles %": _pct(o15), "Prob. +2.5 goles %": _pct(o25),
            "Prob. +3.5 goles %": _pct(o35), "Prob. Ambos Marcan %": _pct(btts),
            "Prob. Local -1.5 %": _pct(ah),
            "Prob. Doble Op. 1X %": _pct(pl + pe), "Prob. Doble Op. X2 %": _pct(pe + pv),
            "Goles reales Local": "", "Goles reales Visitante": "", "Marcador real": "",
            "Resultado real 1X2": "", "Acierto 1X2": "", "Acierto marcador exacto": "",
            "Acierto +2.5 goles": "", "Acierto Ambos Marcan": "",
            "Fecha partido": fecha,
            "Cuota Local": "" if cl is None else f"{cl:.2f}",
            "Cuota Empate": "" if ce is None else f"{ce:.2f}",
            "Cuota Visitante": "" if cv is None else f"{cv:.2f}",
            "Prob. mercado Local %": _pct(ml), "Prob. mercado Empate %": _pct(me),
            "Prob. mercado Visitante %": _pct(mv),
            "Cuotas de la base": _si_no(de_base), "Versión": ver,
        }
        if gl is not None and gv is not None:
            real = RESULTADOS_1X2[0 if gl > gv else 1 if gl == gv else 2]
            fila.update({
                "Goles reales Local": str(gl), "Goles reales Visitante": str(gv),
                "Marcador real": f"{gl}-{gv}", "Resultado real 1X2": real,
                "Acierto 1X2": _si_no(prediccion == real),
                "Acierto marcador exacto": _si_no(top == f"{gl}-{gv}"),
                # Se "predice" el si cuando la probabilidad llega al 50%.
                "Acierto +2.5 goles": "" if o25 is None else _si_no((o25 >= 0.5) == (gl + gv > 2.5)),
                "Acierto Ambos Marcan": "" if btts is None else _si_no(
                    (btts >= 0.5) == (gl > 0 and gv > 0)),
            })
        salida.append(fila)
    return salida


def guardar_hoja(filas: list[dict[str, str]], ruta: str | Path) -> None:
    """Escribe las filas de `filas_hoja` en un CSV con las columnas de la hoja
    manual seguidas de las de la exportacion."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS_HOJA + COLUMNAS_EXTRA)
        escritor.writeheader()
        escritor.writerows(filas)

