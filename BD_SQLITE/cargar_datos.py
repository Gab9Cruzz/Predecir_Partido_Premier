"""Carga el historico completo de Premier League (E0) y Championship (E1)
desde football-data.co.uk a la base local.

    python BD_SQLITE/cargar_datos.py                 # 2000/01 -> temporada en curso
    python BD_SQLITE/cargar_datos.py --desde 2024    # solo desde 2024/25
    python BD_SQLITE/cargar_datos.py --ligas E1      # solo Championship

Se puede correr las veces que haga falta: cada partido se identifica por
(temporada, liga, local, visitante) y se actualiza en su sitio, no se
duplica. Una temporada que falle al descargar se salta y se avisa; basta con
volver a correr el script.

De donde sale cada dato: ver ingesta.py y docs/datos.md.
"""

from __future__ import annotations

import argparse

from ingesta import (
    DB_PATH,
    LIGAS,
    cargar_dataframe,
    conectar,
    descargar_csv,
    equipos_sin_codigo,
    generar_temporadas,
    refrescar_liga_actual,
    temporada_en_curso,
    url_temporada,
)

PRIMERA_TEMPORADA = 2000  # 2000/2001: la mas vieja que se carga


def poblar_base_datos(desde: int = PRIMERA_TEMPORADA,
                      ligas: tuple[str, ...] = tuple(LIGAS),
                      db_path=DB_PATH) -> None:
    conn = conectar(db_path)
    ultima = int(temporada_en_curso().split("/")[0])
    temporadas = generar_temporadas(desde, ultima)

    print(f"Iniciando descarga e ingesta de {' + '.join(ligas)} "
          f"({temporadas[0]} -> {temporadas[-1]})...")

    for liga in ligas:
        for temporada in temporadas:
            etiqueta = f"{LIGAS.get(liga, liga)} {temporada}"
            df = descargar_csv(url_temporada(temporada, liga), etiqueta)
            if df is None:
                continue

            # solo_jugados: el CSV de temporada puede traer filas sin
            # resultado (partido suspendido); los pendientes los maneja
            # actualizar_resultados.py a partir de fixtures.csv.
            procesados, errores = cargar_dataframe(conn, df, temporada, liga,
                                                   solo_jugados=True)
            conn.commit()  # por temporada: lo ya cargado se conserva si algo falla despues
            msg = f"[OK] {etiqueta}: {procesados} partidos procesados."
            if errores:
                msg += f" ({errores} filas con error, ver arriba)"
            print(msg)

    refrescar_liga_actual(conn)
    conn.commit()

    sin_codigo = equipos_sin_codigo(conn)
    conn.close()
    if sin_codigo:
        print(f"\n{len(sin_codigo)} equipos sin codigo en el catalogo de equipos_premier.py "
              f"(normal para clubes que solo jugaron Championship):")
        print("  " + ", ".join(sin_codigo))
    print("\nProceso finalizado. Base de datos actualizada con éxito.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Carga el historico de football-data.co.uk a la base local.")
    parser.add_argument("--desde", type=int, default=PRIMERA_TEMPORADA,
                        help="año en que empieza la primera temporada a cargar "
                             f"(por defecto {PRIMERA_TEMPORADA})")
    parser.add_argument("--ligas", nargs="+", default=list(LIGAS), choices=list(LIGAS),
                        help="ligas a cargar (por defecto E0 y E1)")
    args = parser.parse_args()
    poblar_base_datos(desde=args.desde, ligas=tuple(args.ligas))


if __name__ == "__main__":
    main()
