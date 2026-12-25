# Auditoría v2: revisión independiente del plan v2 (T-D3)

- Fecha: 2026-12-25. Rama `mejoras-fable`, HEAD `1ac851b`. Diff revisado: `7a552a9..HEAD` (15 commits, 24 archivos).
- Método: lectura del código y del diff, suite completa, base real y copias en `mode=ro`, y recálculo desde `resultados/`. No se modificó nada del repo ni de la base.

## Resumen

- **Sin hallazgos de gravedad alta.** No hay fuga de datos en la selección por temporada, ni predicciones perdidas o alteradas en la base.
- Las cifras de las filas 18, 19, 20, 22 y 23, los sesgos de T-C3 y el contrafactual se reproducen.
- **Dos criterios que se daban por cumplidos hoy no se cumplen:**
  - **§8.3 y T-B1:** desde D-05, el CSV de `evaluar --csv` ya no lo lee el importador sin avisos (H-1).
  - **T-D2:** el README tiene cifras sin fuente, y una de ellas es incorrecta (H-3).
- Hallazgos: 0 altos, 4 medios (H-1 a H-4) y 7 bajos (H-5 a H-11).

## 1. Criterios de terminado

### Por tarea

| tarea | ¿cumple? | evidencia |
|---|---|---|
| T-00 | sí | `7a552a9` contiene solo los tres documentos. La copia del 2026-12-05 está íntegra: `('ok',)`, 98 predicciones. |
| T-A1 | sí | Existen las 10 pruebas de la ficha. `leer_hoja` sobre la hoja real da 68 v1 + 30 v2, separador detectado y 0 avisos. |
| T-A2 | sí | Las 98 filas de la copia del 05-dic siguen iguales en la base (ids 1–98; solo cambia la etiqueta v1). Auditoría repetida: 30 comparaciones, máximo 0,05 puntos, 0 diferencias. La autorización solo consta en `PROGRESS.md`. |
| T-A3 | sí | Pruebas presentes. Recalculado desde `resultados/contrafactual_2026.csv`: 20 partidos 0.2398/0.2462, 88 partidos 0.2084/0.2099, 130 partidos 0.2055/0.2077, con los mismos IC. Desde D-05 el informe de coincidencia da falsos avisos (H-5). |
| T-A4 | sí | Fila 17 y su sección. Las tres reglas se aplican literalmente. |
| T-B1 | **no (regresión)** | Existen las 5 pruebas y se cumplía al cerrar la tarea. Hoy el CSV real da 10 conflictos (H-1). |
| T-B2 | sí | Existen las 5 pruebas. D-02 aprobada. |
| T-B3 | sí | Existen las 4 pruebas. Las secciones están en `cmd_evaluar`. |
| T-C0 | sí | Existen las 4 pruebas. Fila 18 reproducida: 0.20151 (reajuste 7) y 0.20210 (28). Tiempos anotados. |
| T-C1 | sí | Fila 19 reproducida: +0.00003 [−0.00001, +0.00007]. Código y 4 pruebas en `rechazado/exp19-dos-escalas`; nada en `mejoras-fable`. |
| T-C2 | sí | Fila 20 reproducida: −0.00056 [−0.00096, −0.00018] (7) y −0.00029 [−0.00060, +0.00001] (28). ECE 1X2 0.0091. Existen las 4 pruebas. |
| T-C3 | sí (no ejecutada por condición) | Sesgos reproducidos: 3 de 7 positivos; agrupado +0.0077 [−0.0086, +0.0235]. |
| T-C4 | sí | Fila 22 reproducida: `actual` en las 8 temporadas con los dos reajustes. Código y pruebas en `rechazado/exp22-descanso`; `futbol/descanso.py` no existe en la rama. |
| T-C5 | sí | Fila 23 reproducida: −0.00051 [−0.00090, −0.00014] (7) y −0.00022 [−0.00054, +0.00010] (28). Para 2026/27 elige xi 0.0018 y fuerza 0.5. |
| T-D1 | sí, con reservas | Existen las 2 pruebas de la ficha y 5 más. D-05 aprobada. Las 10 filas de la candidata se registraron a las 11:38:21, 10 s después del commit `c190788` y sin `+sucio`. Reservas: H-1, H-2, H-4 y H-5. |
| T-D2 | **no** | El criterio pide 0 cifras sin fuente y hay tres: 24,5%, 61% y 62% (H-3). |
| T-D3 | pendiente | Falta dar estado a cada hallazgo de este informe. |

### Criterios de §8

| # | ¿cumple? | evidencia |
|---|---|---|
| 1 | sí | `python -m pytest -q` en dos mitades: 117 + 75 = **192 passed**, ninguna omitida. No se borró ninguna prueba ni hay skip/xfail nuevos. Las dos líneas cambiadas en `test_registro.py` son las que preveía la ficha de T-A1. |
| 2 | sí | Fila 17 de `experimentos.md`. |
| 3 | **no** | H-1. |
| 4 | sí | `seleccion_origen_movil` y `tests/test_origen_movil.py`. |
| 5 | sí | Filas 19–23 con decisión. Ramas de archivo para los rechazados 19 y 22. |
| 6 | sí | `datos/configuraciones.json` y registro doble. Falta que se use en una jornada desde la CLI: la primera vez se hizo con un script temporal. |
| 7 | **no todavía** | Depende de cerrar los hallazgos. |

## 2. Fuga de datos

- **Selección por temporada: sin fuga.** El filtro `primera ≤ temporada < S` es correcto (`futbol/backtest.py`). La comprobación con `raise` repite la condición del filtro, así que nunca puede saltar. Lo que protege de verdad son el filtro y las pruebas.
- **Walk-forward: sin fuga.** `_ajustar_hasta` corta con `bisect_left`. En los detalles usados para las filas 18, 19, 20 y 22 hay 0 filas con `datos_hasta ≥ fecha`.
- **Contrafactual: corte correcto.** Es `min(primera predicción + 1 día, fecha del partido)`. Incluye lo jugado el mismo día de la predicción, y eso está declarado.
- **Corrección de ascenso.** Saber quién subió es un dato de calendario. La constante sí se estimó con datos posteriores (H-9).
- **T-C5.** La limitación declarada es correcta: `peso_corto` y `xi_corto` se fijaron con todo hasta 2025/26. No afecta a ninguna decisión, porque el resultado fue "sin cambios". La tabla de §6 del README muestra esa fila sin la advertencia.
- **2026/27** no se puntúa en ningún backtest.

## 3. Escrituras en la base

- Integridad `('ok',)` en la base y en las tres copias (98, 98 y 113 predicciones; la base tiene 123).
- **Ninguna fila de las copias se perdió ni cambió** en las 11 columnas comparadas (fechas, λ, 1X2, marcador y cuota local).
- No hay ningún `DELETE` en el código de producción. `INSERT OR REPLACE` solo se usa en estadísticas y cuotas, nunca en `partidos`, así que el `ON DELETE CASCADE` de `predicciones` no se dispara.
- 0 predicciones automáticas hechas después de la fecha de su partido.
- El salto de ids de 98 a 167 no es un borrado. Son los 68 `INSERT OR IGNORE` de T-A2, que consumen el contador; lo comprobé en una base en memoria, y `sqlite_sequence` valía 166 en la copia del 06-dic.
- Las 10 parejas actual/candidata del 26 y 27-dic **se regeneran con diferencia 0** desde los datos de hoy. Las dos usaron los mismos datos, aunque se registraron con 66 minutos de diferencia.
- Si falla la candidata, lo de la actual ya está confirmado y la conexión se cierra (`finally`).

## 4. Rendimiento

Segundos medios por candidato, según los `.json` de `resultados/origen_movil`:

| experimento | reajuste 7 | contra la base | reajuste 28 | contra la base |
|---|---|---|---|---|
| línea base (T-C0) | 202,0 | — | 89,3 | — |
| T-C1 dos escalas (9) | 199,5 | −1% | 77,8 | −13% |
| T-C2 mixta (9) | 182,1 | −10% | 73,8 | −17% |
| T-C4 descanso (3) | 205,1 | +2% | 80,2 | −10% |
| T-C5 reajuste (8) | 178,1 | −12% | 73,9 | −17% |

Ninguna variante es más lenta de forma apreciable. Las sumas cuadran con los minutos documentados. En producción, D-05 añade un ajuste por ejecución.

## 5. Cifras del README (§6 y §7)

**Sin fuente en `experimentos.md`, `holdout_final.md` ni `PROGRESS.md`:**

| cifra | dónde | situación |
|---|---|---|
| empate predicho **24,5%** en desarrollo | `README.md:338` | **Incorrecta**: el modelo final predice 24,2% (H-3) |
| el mercado acierta más el **61%** de las veces | `README.md:391` | Solo está en un comentario de `futbol/salida.py`. Recalculada: 60,6%, correcta |
| **62%** desde 15 puntos | `README.md:391` | Igual. Recalculada: 62,2%, correcta |

- **Redondeos con fuente, no son problema:** 0.1971 (0.19714), 0.237 (0.2370), +0.003 y +0.007.
- **Tabla en vivo:** recalculada desde la base, coincide (68 y 35 partidos, azar 0.2206).
- **"28 clubes":** está en `docs/datos.md`.

## 6. Hallazgos

### H-1 (media): el CSV exportado ya no se puede reimportar
- **Dónde:** `futbol/registro.py:338-417` (`filas_hoja`) y `scripts/importar_seguimiento.py:217-229`.
- **Fallo:** `filas_hoja` escribe una fila por predicción. Con D-05 cada partido tiene al menos dos, y `leer_hoja` las trata como filas en conflicto y descarta ambas.
- **Comprobado con la base real:**
  - exportación completa: 123 filas, 10 conflictos;
  - `--desde 2026-11-21`: 55 filas, 35 leídas, 10 conflictos;
  - `--desde 2026-12-26`: 20 filas, **0 leídas**.
- También ocurre sin candidata, si un partido se registra con dos commits. La prueba de ida y vuelta no lo detecta porque usa una sola versión.
- **Arreglo:** exportar por defecto solo la configuración `actual` (una fila por partido, la primera) y dejar el resto para `--version`. Otra opción es que `leer_hoja` incluya la columna `Versión` en la clave. Añadir una prueba con dos configuraciones y dos commits.

### H-2 (media): la comparación en vivo puede emparejar predicciones hechas con datos distintos
- **Dónde:** `futbol/registro.py:293-305` (`detalle_por_configuracion`) y `predecir.py:557-578` (`_comparar_congeladas`).
- **Fallo:** cada configuración toma su primera predicción por separado, y nada exige que las dos sean del mismo momento.
- **Escenario:** el sábado 2 se registra la actual y falla el ajuste de la candidata, caso que el código admite. El 9, ya con otro commit y una jornada más de datos, se registran las dos. Se compara la actual del día 2 con la candidata del día 9, que parte con ventaja. Simulado: con probabilidades idénticas el día 9, sale una diferencia de RPS de −0.065.
- **Además:** `datos_hasta` solo guarda el día. Con dos commits el mismo día gana el orden en que SQLite devuelve las filas, no la primera predicción.
- **Hoy no afecta:** las 10 parejas existentes usaron los mismos datos.
- **Arreglo:** emparejar por partido y `fecha_prediccion` completa (las dos configuraciones comparten `ahora` en cada ejecución) y tomar la primera ejecución que tenga ambas. Las 10 parejas ya registradas difieren en 66 minutos y necesitan una excepción documentada. Avisar de los partidos descartados.

### H-3 (media): cifra incorrecta y cifras sin fuente en el README
- **Dónde:** `README.md:338` y `README.md:391`.
- **Fallo:** el README dice que en desarrollo el modelo final predice 24,5% de empates. Son **24,2%** (0.2424) contra 24,7% real. Lo recalculé de dos formas: con `resultados/combinada.csv` (8.318 partidos) y con el detalle de la línea base más 2001/02 reajustada. El 24,9% de `experimentos.md` es del modelo base.
- El error es anterior al plan v2, pero T-D2 debía detectarlo.
- **Arreglo:** corregir a 24,2% y anotar en `experimentos.md` esa cifra y las de 61% y 62%.

### H-4 (media): 100 partidos no bastan para decidir sobre la candidata
- **Dónde:** `futbol/registro.py:41`, `README.md:366-367` y D-01 punto 5.
- **Fallo:** en 2018/19–2025/26, la diferencia por partido entre la candidata y la actual tiene media −0.00065 y desviación 0.0119. Con 100 partidos el IC 95% mide unos ±0.0023, más de tres veces el efecto. Harían falta unos **1.280 partidos** para que el IC excluya el cero si el efecto es ese, y unos 2.600 para una potencia del 80%. Una temporada tiene 380.
- **Escenario:** al llegar a 100 desaparece el aviso, y un resultado que es casi todo ruido se lee como decisión.
- **Arreglo:** mantener 100 como mínimo para mirar, pero exigir además que el IC excluya el cero. Decir en el README y en el aviso que lo más probable es que 2026/27 no resuelva la comparación. Cambiar la regla de D-01 requiere conformidad del usuario.

### H-5 (baja): scripts que suponen que "automático" es la configuración actual
- **Dónde:** `scripts/contrafactual_2026.py:239` y `scripts/importar_seguimiento.py:274-276`.
- **Fallo:** los dos filtran por `origen = 'automatico'`, que ahora incluye la candidata. `_coincidencia` la compara con la configuración final. Comprobado con las 20 filas del 26 y 27-dic: 10 "fuera de tolerancia", hasta 5,86 puntos, todas de la candidata. `--auditar` fallaría igual si el bloque v2 de la hoja tuviera partidos registrados con las dos.
- **Arreglo:** filtrar también por `registro.configuracion(version)` igual a la actual.

### H-6 (baja): un fallo a mitad de `--all` pierde todo el registro
- **Dónde:** `predecir.py:393-483`.
- **Fallo:** la conexión se abre antes del bucle y el primer `commit` llega después de imprimir la tabla y los avisos. El `try/finally` solo cubre la parte de la candidata.
- **Escenario:** una excepción en ese tramo, como un error en `incertidumbre()` con `--detalle` o una tubería cerrada (`--all | head`). No se guarda ninguna predicción y la conexión no se cierra de forma explícita. No corrompe nada.
- **Arreglo:** calcular primero, registrar todo junto en una transacción corta con `try/finally`, y después imprimir.

### H-7 (baja): si git falla, el árbol se considera limpio
- **Dónde:** `futbol/registro.py:95-107`.
- **Fallo:** `_git` devuelve `None` ante un error o al pasar de 10 s, y `arbol_sucio()` lo convierte en `False` (comprobado).
- **Escenario:** `git status` agota el tiempo con cambios sin commitear. `--all` registra por defecto y guarda la versión sin `+sucio`, en contra de D-02.
- **Arreglo:** tratar `None` como sucio cuando hay repositorio, con un aviso.

### H-8 (baja): la configuración y la caché ignoran los cambios de código
- **Dónde:** `futbol/registro.py:286-290` y `scripts/origen_movil.py:81-87`.
- **Fallo:** `configuracion()` junta commits con los mismos hiperparámetros aunque haya cambiado `dixon_coles.py`. La huella de la caché incluye configuración, número de partidos, última fecha y goles, pero no el código ni las cuotas.
- **Escenario:** se corrige un error en el ajuste sin tocar hiperparámetros. `evaluar` mezcla predicciones de dos modelos, y `origen_movil.py` compara un candidato nuevo con una `actual` calculada con el código viejo.
- **Arreglo:** añadir una versión de algoritmo a `hiperparametros()` y a la huella, y cambiarla cuando cambien las predicciones. Eso cambia la cadena de versión, así que requiere una decisión.

### H-9 (baja): la constante de ascenso usa datos posteriores y la Fase C no lo declara
- **Dónde:** `scripts/origen_movil.py:47` y `docs/experimentos.md:578-587`.
- **Fallo:** `CORRECCION_ASCENSO` se estimó con 2001–2026 (lo dice el experimento 12) y se aplica a todas las temporadas del origen móvil. Incumple a la letra D-01 punto 6.
- **Impacto:** se aplica por igual a todos los candidatos, y quitarla entera mueve el RPS 0.00016. No cambia ninguna decisión.
- **Arreglo:** declararlo como limitación en la sección de la Fase C.

### H-10 (baja, anterior al plan): sin corrección de ascenso en la primera jornada
- **Dónde:** `predecir.py:88-106`, reutilizado en `_registrar_congelada` (`predecir.py:335-355`).
- **Fallo:** la temporada y los ascendidos se deducen solo de partidos jugados.
- **Escenario:** en agosto de 2027, antes del primer partido, la temporada "actual" sería 2026/27. Los recién ascendidos no reciben la corrección, y sí la reciben Coventry, Hull e Ipswich si siguen en Premier. Quedaría registrado así en las dos configuraciones. Deducido del código, no ejecutado.
- **Arreglo:** usar `p.temporada` de cada partido y `mapa_ascendidos(jugados + próximos)`, como ya hace el contrafactual.

### H-11 (baja): documentos desactualizados
- **Dónde:** `docs/PLAN_v2.md:316, 390, 439, 483, 507, 550, 572, 597` y `docs/PROGRESS.md:10-11`.
- **Fallo:** T-00 y las siete tareas de las Fases A y B siguen como "pendiente" en el plan, aunque `PROGRESS.md` las da por validadas. `PROGRESS.md` aún dice que D-05 "se redacta en T-D1 si hay candidata".
- **Arreglo:** actualizar los estados.

## 7. No verificado

- Los backtests completos no se repitieron. Se recalculó desde la caché; solo se reajustó 2001/02 (338 partidos).
- `contrafactual_2026.py` no se volvió a ejecutar. Tampoco se recalculó la sensibilidad con 27 partidos ni la explicación de las 4 excepciones del 05-dic.
- Las pruebas de las ramas `rechazado/*` no se ejecutaron. Solo se comprobó que existen.
- La comparación de 85.259 filas entre bases que cita T-C5.
- Las autorizaciones del usuario constan solo en los documentos.
- Las cifras del hold-out se contrastaron con los documentos, sin recalcular (candado intacto).
- `docs/Manual_de_ingenieria.pdf` no se leyó. Sigue sin rastrear en git.
- El registro doble desde la CLI contra la base real, porque escribe. Solo está cubierto por pruebas con base temporal.
- Linter y tipos: no ejecutada (no configurados). `compileall` completo: no ejecutada; solo se compiló `predecir.py`, código 0.

## 8. Estado de los hallazgos (2026-12-25, posterior a la auditoría)

Esta sección la escribe quien implementó los arreglos, no el auditor. El texto
anterior es el informe original, sin cambios.

| hallazgo | estado | qué se hizo |
|---|---|---|
| H-1 | corregido | `filas_hoja` da una fila por partido: sin las candidatas y con la primera predicción. Prueba con dos configuraciones y dos commits. Base real (copia): 113 filas exportadas, 113 leídas, 0 avisos |
| H-2 | corregido | `registro.emparejar` solo junta predicciones de la misma tanda y avisa de los partidos descartados. Las 10 parejas del 25-dic son una excepción explícita (`MISMA_TANDA`) |
| H-3 | corregido | README: 24,2%. Las tres cifras, recalculadas, están en `experimentos.md` |
| H-4 | aceptado como limitación | La regla de D-01 no cambia. `evaluar` avisa si el intervalo cruza el cero también con 100 partidos o más, y el README dice que 2026/27 probablemente no resuelva la comparación |
| H-5 | corregido | Los dos scripts excluyen las candidatas (`registro.es_candidata`) |
| H-6 | corregido | Se registra antes de imprimir, en una transacción corta con `finally`. Prueba nueva |
| H-7 | corregido | Si hay repositorio y git no responde, el árbol cuenta como sucio. Prueba nueva |
| H-8 | aceptado como limitación | Cambiar la cadena de versión al empezar el seguimiento separaría las predicciones ya hechas. Regla mientras tanto: si cambia el ajuste en `dixon_coles.py`, borrar la caché de `resultados/origen_movil/` y no juntar las versiones anteriores y posteriores |
| H-9 | aceptado como limitación | Declarado en la sección de la Fase C de `experimentos.md` |
| H-10 | corregido en `proximos` | Usa la temporada de cada partido y el calendario pendiente. Prueba nueva. `partido` sigue deduciendo la temporada de lo ya jugado |
| H-11 | corregido | Estados al día en `PLAN_v2.md` y `PROGRESS.md` |

0 hallazgos sin estado. Suite después de los arreglos, en dos mitades: 78 + 120
= 198 pasan. Las predicciones del 26 y 27 de diciembre regeneradas con el código
corregido son idénticas a las registradas (diferencia 0 en las 20 filas).
