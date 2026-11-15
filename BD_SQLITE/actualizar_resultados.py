"""Sincroniza la temporada en curso: resultados nuevos y proximos partidos.

    python BD_SQLITE/actualizar_resultados.py

Hace dos cosas cada vez que corre:

1. Baja el CSV de la temporada en curso de Premier League (E0) y de
   Championship (E1) y completa los resultados que falten. Championship
   tambien, porque de ahi salen los ascendidos de la temporada siguiente:
   si no se actualiza, llegan a la Premier sin su ultimo año de historia.
2. Baja fixtures.csv y deja en la base, con goles NULL, los partidos de
   Premier League todavia no jugados, con las cuotas del momento.

La temporada se deduce de la fecha de hoy (`temporada_en_curso`): no hay que
tocar el script cada agosto.

De donde sale cada dato: ver ingesta.py y docs/datos.md.
"""

from __future__ import annotations

from ingesta import (
    LIGAS,
    URL_PROXIMOS,
    cargar_dataframe,
    conectar,
    descargar_csv,
    refrescar_liga_actual,
    temporada_en_curso,
    url_temporada,
)

# Liga de la que se guardan los proximos partidos: la unica que se predice.
LIGA_PROXIMOS = "E0"


def sincronizar_jornada(temporada: str | None = None) -> None:
    """Trae los resultados de la temporada en curso (E0 y E1) y actualiza la base."""
    temporada = temporada or temporada_en_curso()
    conn = conectar()
    for liga, nombre in LIGAS.items():
        etiqueta = f"{nombre} {temporada}"
        print(f"Descargando última actualización de {etiqueta}...")
        df = descargar_csv(url_temporada(temporada, liga), etiqueta)
        if df is None:
            continue
        procesados, errores = cargar_dataframe(conn, df, temporada, liga, solo_jugados=True)
        conn.commit()
        msg = f"[OK] {etiqueta}: {procesados} partidos procesados/actualizados."
        if errores:
            msg += f" ({errores} filas con error, ver arriba)"
        print(msg)
    refrescar_liga_actual(conn)
    conn.commit()
    conn.close()


def sincronizar_proximos(temporada: str | None = None) -> None:
    """Trae los partidos de Premier League que todavia no se jugaron, con
    las cuotas actuales del mercado, y los deja en la base con goles NULL.
    Cuando el partido se juega, sincronizar_jornada() completa el resultado
    en la misma fila."""
    temporada = temporada or temporada_en_curso()
    print("Descargando proximos partidos...")
    df = descargar_csv(URL_PROXIMOS, "proximos partidos")
    if df is None:
        return

    if "Div" not in df.columns:
        print("[!] fixtures.csv no trae la columna 'Div': no se puede filtrar por liga.")
        return
    df = df[df["Div"] == LIGA_PROXIMOS]
    if df.empty:
        print("  No hay proximos partidos de Premier League publicados ahora mismo.")
        return

    conn = conectar()
    procesados, errores = cargar_dataframe(conn, df, temporada, LIGA_PROXIMOS)
    conn.commit()
    conn.close()
    msg = f"[OK] {procesados} proximos partidos sincronizados."
    if errores:
        msg += f" ({errores} filas con error, ver arriba)"
    print(msg)


if __name__ == "__main__":
    sincronizar_jornada()
    sincronizar_proximos()
