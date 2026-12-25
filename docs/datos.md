# De dónde sale cada dato

Todo lo que usa el proyecto viene de una sola fuente pública,
**football-data.co.uk**, y entra a la base local
(`BD_SQLITE/futbol_predicciones.db`) solo a través de dos scripts. `predecir.py`
nunca descarga nada: solo lee la base.

## 1. Archivos de origen

| qué | URL | quién lo baja |
|---|---|---|
| Una temporada de una liga | `https://www.football-data.co.uk/mmz4281/<código>/<liga>.csv` | `cargar_datos.py` (todas) y `actualizar_resultados.py` (la temporada en curso) |
| Partidos todavía no jugados, todas las ligas | `https://www.football-data.co.uk/fixtures.csv` | `actualizar_resultados.py` |

- `<código>` son los dos últimos dígitos de cada año: `2627` para 2026/2027.
- `<liga>` es `E0` (Premier League) o `E1` (Championship).
- Se cargan las temporadas 2000/2001 en adelante. La temporada en curso se
  deduce de la fecha del día (corte el 1 de julio); no hay nada escrito a mano.

Championship no se predice, pero se carga siempre: de ahí sale el historial de
los equipos que ascienden. Los play-offs de ascenso no vienen en estos archivos.

## 2. Qué columna va a qué tabla

| tabla.columna | columna del CSV |
|---|---|
| `partidos.fecha` | `Date` (día/mes/año, con año de 2 o 4 dígitos) |
| `partidos.temporada`, `partidos.liga` | salen de la URL del archivo, no de una columna |
| `equipos.nombre` | `HomeTeam` / `AwayTeam`, tal cual vienen |
| `equipos.nombre_normalizado`, `equipos.codigo` | catálogo de `BD_SQLITE/equipos_premier.py` |
| `partidos.goles_local`, `goles_visitante` | `FTHG`, `FTAG` (resultado final) |
| `estadisticas_partido.tiros_*` | `HS`, `AS` |
| `estadisticas_partido.tiros_puerta_*` | `HST`, `AST` |
| `estadisticas_partido.corners_*` | `HC`, `AC` |
| `estadisticas_partido.faltas_*` | `HF`, `AF` |
| `estadisticas_partido.tarjetas_am_*`, `tarjetas_roj_*` | `HY`, `AY`, `HR`, `AR` |
| `estadisticas_partido.posesion_*` | no existe en la fuente: queda vacía |

Un partido se identifica por **(temporada, liga, local, visitante)**: en una
liga ese cruce se juega una sola vez por temporada. Por eso un partido aplazado
cambia de fecha en su misma fila, y un resultado ya cargado nunca se pisa con
una fila sin goles.

## 3. Cuotas

La tabla se llama `cuotas_cierre` por razones históricas, pero **no todos sus
mercados son de cierre**. De cada partido se guarda, por mercado, el precio de
la primera casa de esta lista que lo tenga completo (nunca se mezclan casas
dentro de un mismo partido):

| `mercado` | qué es | columnas, en orden de preferencia | desde |
|---|---|---|---|
| `1x2` | cuota **pre-partido** (recogida unos días antes) | Pinnacle `PSH/PSD/PSA` → Bet365 `B365H/D/A` → promedio `AvgH/D/A` → `BbAvH/D/A` | 2002/03 |
| `1x2_cierre` | cuota de **cierre real** | Pinnacle `PSCH/PSCD/PSCA` → Bet365 `B365CH/CD/CA` → promedio `AvgCH/CD/CA` | 2012/13 |
| `over_under` (línea 2.5) | más/menos de 2.5 goles, pre-partido | Bet365 `B365>2.5`/`<2.5` → `Avg>2.5` → `BbAv>2.5` | 2002/03 |
| `over_under_cierre` (línea 2.5) | ídem, de cierre | Pinnacle `PC>2.5` → Bet365 `B365C>2.5` → `AvgC>2.5` | 2019/20 |
| `handicap_asiatico` | hándicap del local, pre-partido | línea `AHh` (o `BbAHh`); precios `B365AHH/AHA` → `AvgAHH/AHA` → `BbAvAHH/AHA` | 2005/06 |

En `over_under` y `handicap_asiatico`, `cuota_local` es el precio de "más" (o
del local) y `cuota_visitante` el de "menos" (o del visitante).

Consecuencias que conviene tener presentes:

- La casa de referencia del `1x2` **cambia con la época**: Bet365 hasta 2011/12,
  Pinnacle de 2012/13 a 2025/26, y Bet365 otra vez en 2026/27 (el archivo de
  esta temporada ya no trae columnas de Pinnacle).
- 2000/01 y 2001/02 no tienen ninguna de esas casas: esos partidos no tienen
  cuotas y no entran en las comparaciones con el mercado.
- El "mercado" de siempre del backtest es el `1x2` pre-partido. El cierre real
  (`1x2_cierre`) es un rival más duro y se reporta aparte, como segunda columna.
- Para los próximos partidos, `1x2` guarda la cuota que había en `fixtures.csv`
  cuando se corrió `actualizar_resultados.py`; al jugarse el partido se
  reemplaza por la del archivo de la temporada.

Las cuotas se convierten a probabilidades quitando el margen con el método
potencia (`futbol/modelo/mercado.py`).

## 4. Reconstruir la base desde cero

```bash
python BD_SQLITE/init_db.py               # crea el esquema
python BD_SQLITE/cargar_datos.py          # E0 + E1, 2000/01 -> temporada en curso
python BD_SQLITE/actualizar_resultados.py # resultados nuevos + próximos partidos
```

`cargar_datos.py` se puede repetir sin duplicar nada. Con la carga del
15-nov-2026 la base queda así:

| liga | partidos | temporadas completas |
|---|---|---|
| E0 Premier League | 9.980 | 26 de 380 partidos + 100 de 2026/27 |
| E1 Championship | 14.532 | 26 de 552 partidos + 180 de 2026/27 |

El 25-dic-2026, después de las actualizaciones de la temporada: 10.050 partidos
de Premier (10 pendientes, los del 26 y 27 de diciembre) y 14.616 de
Championship.

Antes de esa carga faltaban **282 partidos** (45 de Premier 2003/04, 45 de
Premier 2004/05, 32 de Championship 2002/03 y 160 de Championship 2004/05): sus
filas traen comas de sobra y el lector anterior las descartaba sin avisar.
También faltaba la temporada 2026/27 de Championship. Ningún resultado ni cuota
`1x2` de los partidos que ya estaban cambió con la recarga. La base anterior
se respaldó antes de recargar; ese respaldo se eliminó el 15-nov-2026 una vez
verificada la recarga.

## 5. Limitaciones conocidas de la fuente

- 28 clubes no están en el catálogo de `equipos_premier.py` y quedan sin código
  de tres letras. Casi todos jugaron solo Championship; tres pasaron por la
  Premier en este período: Bradford, Wigan y Sheffield Wednesday (este último
  está en el catálogo, pero el CSV lo escribe "Sheffield Weds"). No afecta al
  modelo, que usa el nombre del CSV.
- `fixtures.csv` solo lista la jornada inmediata, y a veces ninguna de Premier
  (parones de selecciones).
- No hay alineaciones, lesiones ni xG: solo resultado, tiros y cuotas.

## 6. La hoja de seguimiento manual

`datos/seguimiento_predicciones.csv` tiene dos bloques de 2026/27, separados
por la fila "Nuevo Metodo":

- **v1**: 68 predicciones anotadas a mano del 28-ago al 8-nov-2026. Están en la
  base como `hoja-manual-v1`.
- **v2**: 30 predicciones del 21-nov al 6-dic-2026, copiadas del registro
  automático. No se importan, porque ya estaban en la base (D-03 de
  [DECISIONS.md](DECISIONS.md)). 3 no tienen resultado en la hoja.

La hoja es la versión que entregó el usuario el 5-dic-2026, sin retocar. Dos
filas tienen datos que conviene conocer:

- **Coventry–Hull**: la hoja dice 1-0, pero ganó Hull 0-1 (así figura en
  football-data.co.uk). Manda la base: el importador avisa y no la cambia.
- **Man City–Coventry**: la probabilidad de "ambos marcan" no se anotó. Queda
  vacía (no se reconstruye). Recalculada con el modelo de ese día era 52,4%.

La hoja ya no se rellena a mano: `predecir.py --all` registra cada jornada y
`predecir.py evaluar --csv` la exporta con las mismas columnas.

`Fecha registro` es el día en que se anotó la fila, no el del partido: en 10
filas es uno o dos días posterior al partido. Las columnas de "acierto" de la
hoja no se usan: `scripts/importar_seguimiento.py` la pasa a la tabla
`predicciones` y `predecir.py evaluar` recalcula todo desde las probabilidades y
los goles.
