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

import sqlite3
import subprocess
from datetime import date, datetime
from pathlib import Path

from futbol.fuentes.base import Partido
from futbol.modelo.dixon_coles import DixonColes, Prediccion
from futbol.modelo.mercado import probabilidades_implicitas

RAIZ = Path(__file__).resolve().parents[1]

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


def asegurar_tabla(conn: sqlite3.Connection) -> None:
    """Crea la tabla `predicciones` si todavia no existe (idempotente)."""
    conn.executescript(DDL_PREDICCIONES)


# -------------------------------------------------------------------- version

def _git(*argumentos: str) -> str | None:
    try:
        salida = subprocess.run(["git", *argumentos], cwd=RAIZ, capture_output=True,
                                text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return salida.stdout.strip()


def version_modelo(modelo: DixonColes,
                   correccion_ascenso: tuple[float, float] | None = None) -> str:
    """Identifica con que modelo se hizo una prediccion: commit de git
    (con '+sucio' si habia cambios sin commitear) mas los hiperparametros."""
    commit = _git("rev-parse", "--short", "HEAD") or "sin-git"
    if commit != "sin-git" and _git("status", "--porcelain", "--untracked-files=no"):
        commit += "+sucio"
    partes = [commit]
    partes += [f"{k}={v}" for k, v in modelo.hiperparametros().items()]
    if correccion_ascenso is not None:
        partes.append(f"ascenso={correccion_ascenso[0]}/{correccion_ascenso[1]}")
    return "|".join(partes)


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
               cuota_local, cuota_empate, cuota_visitante, m_local, m_empate, m_visitante,
               cuota_mas_25, cuota_menos_25)
           VALUES (?, ?, ?, 'automatico', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                   ?, ?, ?, ?, ?, ?, ?, ?)""",
        (ahora.isoformat(), partido_id, version, fuente_mostrada,
         pred.goles_esperados_local, pred.goles_esperados_visitante,
         pred.prob_local, pred.prob_empate, pred.prob_visitante,
         pred.prob_mas_de(1.5), pred.prob_mas_de(2.5), pred.prob_mas_de(3.5),
         pred.prob_ambos_marcan, pred.prob_handicap_asiatico(-1.5),
         pred.marcadores_probables[0][0],
         partido.cuota_local, partido.cuota_empate, partido.cuota_visitante, *m,
         partido.cuota_mas_25, partido.cuota_menos_25))
    return "registrada" if cursor.rowcount else "ya_existia"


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
            "datos_hasta": fecha_pred[:10], "xg_local": xl, "xg_visitante": xv,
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
