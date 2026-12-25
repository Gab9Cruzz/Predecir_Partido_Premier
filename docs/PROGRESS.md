# Progreso del plan v2

Plan: [PLAN_v2.md](PLAN_v2.md). Decisiones: [DECISIONS.md](DECISIONS.md).
Experimentos: [experimentos.md](experimentos.md).

## Estado actual

- **2026-12-25**: plan v2 **terminado** y en `main` (GitHub incluido) desde
  `c38f452`. 198 pruebas pasan. La base tiene 123 predicciones, 103 con
  resultado; las 20 pendientes son las de la actual y la candidata para el 26 y
  27 de diciembre.
- Modelo por defecto: sin cambios. Candidata en paralelo: ponderación temporal
  mixta (`datos/configuraciones.json`).
- **2026-12-05**: plan v2 redactado y **aprobado por el usuario**. El usuario
  entregó la hoja revisada; su análisis está en `PLAN_v2.md` §1.3 bis.
- Decisiones: D-01, D-02, D-03 y D-04 aprobadas; D-05 aprobada el
  2026-12-25. Coventry–Hull resuelto (0-1, la base)
  el 2026-12-05.
- Rama `mejoras-fable`. T-00 hecha: documentos de planificación commiteados.
- Suite inicial: `python -m pytest -q` → **130 passed in 32.78s** (ejecutado el
  2026-12-05).

## Siguiente paso

Plan v2 terminado. En cada jornada: `actualizar_resultados.py`, `--all` antes del
primer partido y `evaluar` después. La candidata no se decide con menos de 100
partidos comunes (D-01).

## Bloqueos

Paso 0 (actualizado el 2026-12-05; el usuario pidió "Completa todo"):

| paso | estado |
|---|---|
| `docs/Manual_de_ingenieria.pdf` | copiado desde `Downloads/Manual de ingeniería para Claude Opus.pdf` (sin rastrear en git; no se pudo leer: no hay lector de PDF instalado) |
| `datos/seguimiento_predicciones.csv` con la hoja nueva | se copia y se commitea en T-A1 (ruta de origen en `PLAN_v2.md` §1.3 bis) |
| `BD_SQLITE/futbol_predicciones.backup-2026-12-05.db` | hecho (API `backup` de sqlite3), íntegro |
| `python BD_SQLITE/actualizar_resultados.py` | corrido por el usuario el 2026-12-06 (E0 hasta 2026-12-03; los 7 partidos del 05-dic aún no están en football-data) |
| `CLAUDE.md` en la raíz | creado (está en `.gitignore`: es local) |

## Tareas

| tarea | estado | notas |
|---|---|---|
| T-00 precondiciones y commit del plan | validado | `actualizar_resultados.py` sin correr (la ficha lo excluye; bloquea T-A2) |
| T-A1 importador de la hoja | validado | 12 pruebas nuevas; hoja real: 68 v1 + 30 v2, 0 avisos |
| T-A2 importación a la base real | validado | `evaluar` repetido con la base hasta 2026-12-03 |
| T-A3 contrafactual 2026/27 | validado | bloque nuevo: 20 de 27 con resultado en la base (los 7 del 05-dic, en sensibilidad) |
| T-A4 veredicto H1 | validado | fila 17 de `experimentos.md` |
| T-B1 `evaluar --csv --desde` | validado | D-04 aprobada y migrada |
| T-B2 aviso en `--all` | validado | D-02 aprobada e implementada |
| T-B3 `evaluar` por bloque y configuración | validado | |
| T-C0 origen móvil + línea base | validado | fila 18 |
| T-C1 dos escalas de tiempo | validado (rechazado por D-01) | fila 19; código en `rechazado/exp19-dos-escalas` |
| T-C2 ponderación mixta | validado (aceptado por D-01) | fila 20; opción inactiva por defecto |
| T-C3 empate reciente | no ejecutada por condición | fila 21: sesgo positivo en 3 de 7, IC agrupado cruza el 0 |
| T-C4 descanso | validado (rechazado por D-01) | fila 22; código en `rechazado/exp22-descanso` |
| T-C5 reajuste de xi y regularización | validado (sin cambios) | fila 23: no mejora a T-C2 |
| T-D1 congelar y registrar en paralelo | validado | D-05 aprobada; candidata registrada desde el 26-dic |
| T-D2 README §6–§7 | validado | |
| T-D3 auditoría final | validado | 11 hallazgos: 8 corregidos, 3 aceptados como limitación |

## Registro

### 2026-12-05 — planificación

- Leídos: `futbol/modelo/dixon_coles.py`, `futbol/backtest.py`,
  `futbol/evaluacion.py`, `futbol/registro.py`,
  `scripts/importar_seguimiento.py`, `predecir.py`, `docs/experimentos.md`,
  `docs/plan.md` (cabecera), `git log`.
- Consultas de solo lectura a la base (`mode=ro`): 98 predicciones (68
  `hoja-manual`, 10 `5a937c3`, 20 `5a937c3+sucio`); resultados hasta
  2026-11-29; cuotas 1x2 pre-partido en 130/130 partidos de E0 2026/27.
- Hoja del repo contra base: 0 diferencias en 68 filas (goles y probabilidad
  local).
- Métricas recalculadas: ver `PLAN_v2.md` §1.3.

### 2026-12-05 — hoja revisada

- Leída en solo lectura: 68 filas v1 + separador (línea 70, 4.ª columna) + 30
  filas v2; 0 duplicados; 10 filas con `1`/`2`; 30 marcadores con espacios;
  4 filas de leyenda al final.
- Única diferencia de resultado con la base: Coventry–Hull 28-ago (hoja 1-0,
  base 0-1). Explica la diferencia entre las cifras del prompt y las de la base.
- v2 contra el registro automático: 0 diferencias de más de 1 punto (máx. 0,05).
- En los 27 partidos jugados de v2, el mercado pre-partido tiene RPS 0.2437:
  peor que el modelo (0.2407) y que el azar (0.2222).
- Cambios al plan: T-A1 (separador en cualquier columna, leyenda, aviso de
  resultado distinto, `--bloques`), T-A2 (pregunta por Coventry–Hull; D-03
  recomienda no importar v2), T-00 (copiar la hoja), S1 confirmada, S7 nueva.

### 2026-12-05 — T-00 (puerta): detenida por precondiciones

- No existe `CLAUDE.md`: los documentos se leyeron en el orden pedido sin él.
- `ls docs/Manual_de_ingenieria.pdf CLAUDE.md BD_SQLITE/futbol_predicciones.backup-2026-12-05.db`
  → `No such file or directory` en los tres.
- Copia de seguridad: no existe, así que la comprobación de integridad no se
  pudo ejecutar sobre ella ("no ejecutada"). Base real en solo lectura:
  `('ok',) (98,)`.
- `grep -c "Nuevo Metodo" datos/seguimiento_predicciones.csv` → `0` (69 líneas:
  sigue la hoja vieja). La hoja nueva está en la ruta de §1.3 bis (27249 bytes);
  **no se copió** porque T-00 se detuvo antes.
- Resultados en la base (solo lectura): E0 hasta `2026-11-23`, E1 hasta
  `2026-11-29`; `actualizar_resultados.py` sigue sin correrse.
- `python -m pytest -q` → `130 passed in 25.09s`.
- Sin commit. Se espera a que el usuario complete el Paso 0.

### 2026-12-05 — T-00: Paso 0 completado y plan commiteado

- El usuario respondió "Completa todo". Hecho por la sesión:
  - `docs/Manual_de_ingenieria.pdf` copiado de
    `Downloads/Manual de ingeniería para Claude Opus.pdf`.
  - `CLAUDE.md` creado (comandos y reglas; ignorado por git).
  - Copia de seguridad con `sqlite3.Connection.backup` desde la base abierta
    en solo lectura.
  - `python BD_SQLITE/actualizar_resultados.py`: **denegado** por el
    clasificador de permisos. No se intentó por otra vía.
- Validación:
  - `ls docs/Manual_de_ingenieria.pdf CLAUDE.md BD_SQLITE/futbol_predicciones.backup-2026-12-05.db`
    → lista los tres.
  - Integridad de la copia → `('ok',) (98,)`; base real `(98,)`; partidos
    24578 en las dos.
  - Hoja nueva copiada: `grep -c "Nuevo Metodo"` → `1` (495 líneas según
    `wc -l`; la última no termina en salto de línea).
  - `python -m pytest -q` con la hoja nueva → `1 failed, 129 passed`:
    `test_la_hoja_manual_se_importa_una_sola_vez` espera `sin_partido == 66`
    (68 filas de la hoja vieja − 2) y obtiene 96 (98 − 2). La prueba lee la
    hoja real; T-A1 la adapta junto con el importador.
  - Por eso el commit de T-00 lleva solo los documentos. Con la hoja del repo
    restaurada (`git checkout -- datos/seguimiento_predicciones.csv`):
    `python -m pytest -q` → `130 passed in 24.17s`.
  - `git log -1 --stat` → solo `docs/DECISIONS.md`, `docs/PLAN_v2.md`,
    `docs/PROGRESS.md`.

### 2026-12-05 — T-A1: importador de la hoja

- Hoja nueva copiada a `datos/seguimiento_predicciones.csv` desde la ruta de
  `PLAN_v2.md` §1.3 bis. Diferencias con la hoja vieja en el bloque v1:
  Coventry–Hull (línea 3) pasa de `0,1,0-1,Visitante` a `1,0,1-0,Local`, y
  Man City–Coventry (línea 14) gana el valor `Sí` en la celda calculada
  `Acierto Ambos Marcan`, que estaba vacía. Es decir, la hoja vieja coincidía con la base (0-1) y el
  usuario cambió el resultado en la hoja nueva.
- `scripts/importar_seguimiento.py`: `leer_hoja(ruta)` (pura, sin base) e
  `importar(ruta, conn, bloques=("v1", "v2"))`; constantes `VERSION_V1`,
  `VERSION_V2`; `--bloques` en la línea de comandos del script; separador
  "Nuevo Metodo" en cualquier celda, sin tildes ni mayúsculas, buscado antes
  de descartar filas vacías; duplicados exactos y no exactos; `1/X/2`;
  marcadores con espacios; aviso `resultado_distinto` contra la base (sin
  modificarla). Cambio de comportamiento: una fila con equipos y sin
  probabilidad local antes se ignoraba en silencio; ahora es aviso de formato.
- `tests/datos/hoja_ejemplo.csv` (14 filas, 29 columnas) y
  `tests/test_importar_seguimiento.py` (12 pruebas: las 10 de la ficha más
  `test_el_separador_se_reconoce_sin_tildes_ni_mayusculas`,
  `test_marcador_real_distinto_de_los_goles_es_error_de_formato` y
  `test_probabilidad_vacia_es_none`).
- `tests/test_registro.py::test_la_hoja_manual_se_importa_una_sola_vez`:
  versión esperada `hoja-manual` → `imp.VERSION_V1` y `sin_partido` 66 → 96.
  La prueba lee la hoja real, que ahora tiene 98 partidos (68 + 30), y la base
  en memoria tiene 2. No pierde rigor: sigue comprobando igualdades exactas.
- Validación:
  - `python -m pytest -q tests/test_importar_seguimiento.py tests/test_registro.py`
    → `21 passed in 4.62s`.
  - `python -m compileall -q predecir.py futbol BD_SQLITE scripts tests` → código 0.
  - `python -m pytest -q` → `143 passed in 23.92s`.
  - `leer_hoja` sobre la hoja real (solo lectura) → 68 v1, 30 v2,
    `{'separador': True, 'duplicados': 0, 'conflictos': [], 'formato': [], '1x2_incoherente': []}`;
    3 filas sin resultado; probabilidad vacía solo en Man City–Coventry
    (`p_ambos_marcan`).
  - `python scripts/importar_seguimiento.py --bloques v3` →
    `error: --bloques acepta v1, v2 separados por comas` (sale antes de abrir la base).

### 2026-12-05 — T-A2: respuestas del usuario (sin escrituras todavía)

- Pregunta en la sesión con opciones y recomendación. Respuestas textuales:
  - Coventry–Hull 28-ago: **"0-1, la base (Recommended)"**. El 1-0 de la hoja
    nueva es un error de edición; no se escribe en `partidos`. Las cifras de
    v1 se dan con la base.
  - D-03: **"Renombrar, sin v2 (Recommended)"**. Vale como autorización
    explícita del `UPDATE predicciones SET version_modelo = 'hoja-manual-v1'
    WHERE version_modelo = 'hoja-manual'` (68 filas, en una transacción) y de
    `python scripts/importar_seguimiento.py --bloques v1`.
  - `actualizar_resultados.py`: **"Lo corro yo (Recommended)"**. T-A2 espera
    su aviso antes de escribir.

### 2026-12-06 — T-A2: importación a la base real

- El usuario pidió hacer "todo lo necesario para proceder". Se volvió a intentar
  `python BD_SQLITE/actualizar_resultados.py`: **denegado otra vez** por el
  clasificador de permisos. No se buscó otra vía. Desviación de la ficha: se
  escribió sin los resultados nuevos, porque el renombrado y la importación
  de v1 no dependen de ellos; solo la evaluación queda incompleta.
- Código: `auditar_transcripcion(filas, conn)` y `--auditar` (abre la base en
  `mode=ro`) en `scripts/importar_seguimiento.py`; `_buscar_partido` extraído.
  Revisión del diff: `lambda_local`/`lambda_visitante` son NOT NULL en la tabla,
  así que el xG vacío pasa a ser error de formato (antes rompía el INSERT).
  Pruebas nuevas: `test_auditoria_de_transcripcion`, `test_xg_vacio_es_error_de_formato`.
- `python scripts/importar_seguimiento.py --auditar` →
  `30 comparaciones, diferencia maxima 0.05 puntos.` /
  `0 diferencias de mas de 1 punto o de marcador.`
- Escritura autorizada (D-03), en una transacción con comprobación de 68 filas:
  - ANTES: `5a937c3+sucio…` 20 (ids 79–98), `5a937c3…` 10 (ids 69–78),
    `hoja-manual` 68 (ids 1–68).
  - `UPDATE predicciones SET version_modelo = 'hoja-manual-v1' WHERE version_modelo = 'hoja-manual'`
  - DESPUÉS: iguales, con `hoja-manual-v1` 68 (ids 1–68). Ids de las 30
    automáticas idénticos antes y después.
- `python scripts/importar_seguimiento.py --bloques v1` →
  `[!] Resultado distinto, manda la base: Coventry - Hull (2026-08-29): la hoja dice 1-0 y la base 0-1`;
  `Importadas 0 predicciones (68 ya estaban, 0 sin partido en la base).`
  `pragma integrity_check` → `('ok',)`.
- `python predecir.py evaluar` → `98 predicciones registradas; 78 con resultado, en 2 version(es)`:
  - `hoja-manual-v1` (68): RPS 0.1996 [0.1722, 0.2291]; mercado 0.2010;
    modelo − mercado −0.0014 [−0.0113, +0.0084].
  - `5a937c3|…` (10, 21–23 nov): RPS 0.2383 [0.1639, 0.3279]; mercado 0.2447;
    modelo − mercado −0.0064 [−0.0209, +0.0078].
  - `5a937c3+sucio|…`: sin partidos con resultado en la base todavía.
  - Reproduce exactamente la tabla de `PLAN_v2.md` §1.3. La diferencia con las
    cifras del prompt (v1: 0.1941 con la hoja) es entera Coventry–Hull: la hoja
    nueva dice 1-0 y la base 0-1; el usuario confirmó 0-1.
- `python -m pytest -q` → `145 passed in 31.95s`; compileall → código 0.
- Pendiente para cerrar T-A2: `evaluar` con los resultados de E0 posteriores
  al 2026-11-23 (necesita `actualizar_resultados.py`).

### 2026-12-06 — T-A3: contrafactual walk-forward de 2026/27

- `scripts/contrafactual_2026.py` (solo lectura: `bd_local` hace SELECT y las
  predicciones se leen con `mode=ro`). Funciones puras `calcular_corte` y
  `contrafactual`; reutiliza `backtest._fila_detalle`. Ascendidos: mapa sobre
  jugados + próximos (pertenecer a la liga es un hecho de calendario), con la
  temporada del partido. Regenera también los partidos registrados sin
  resultado, para la comparación con lo registrado.
- `tests/test_contrafactual.py`: `test_calcular_corte`,
  `test_el_corte_excluye_el_dia_del_partido_y_posteriores`,
  `test_un_corte_posterior_al_partido_falla`, `test_misma_entrada_misma_salida`
  → `4 passed in 7.71s`.
- `python -m pytest -q` → `149 passed in 22.40s`; compileall → código 0.
- `python scripts/contrafactual_2026.py --procesos 4` → 50 s de pared;
  `130 partidos de 2026/2027 a regenerar (110 jugados), 37 cortes distintos; ascendidos: Coventry, Hull, Ipswich`.
  Salida completa en el scratchpad de la sesión; resumen:

| conjunto | n | RPS base | RPS final | final − base | mercado pre | final − mercado | base − mercado | cierre |
|---|---|---|---|---|---|---|---|---|
| bloque nuevo | 10 | 0.2276 | 0.2378 | +0.0103 [+0.0002, +0.0216] | 0.2447 | −0.0068 [−0.0213, +0.0077] | −0.0171 [−0.0364, +0.0023] | 0.2460 |
| hoja (v1 + nuevo) | 78 | 0.2028 | 0.2042 | +0.0014 [−0.0023, +0.0051] | 0.2066 | −0.0024 [−0.0110, +0.0061] | −0.0038 [−0.0130, +0.0051] | 0.2050 |
| temporada 2026/27 | 110 | 0.2078 | 0.2101 | +0.0023 [−0.0007, +0.0056] | 0.2094 | +0.0007 [−0.0069, +0.0082] | −0.0016 [−0.0095, +0.0063] | 0.2088 |

  - Diferencia media absoluta 1X2 base/final: 1.37 / 1.55 / 1.49 puntos
    (máximas 4.83 / 6.43 / 6.46).
  - L/E/V predicho (base | final) y real: bloque nuevo 46.2/24.0/29.8 |
    46.7/22.9/30.4 vs 60.0/30.0/10.0; hoja 45.3/24.3/30.4 | 46.2/22.8/31.1 vs
    42.3/30.8/26.9; temporada 43.6/24.5/31.9 | 44.2/23.0/32.7 vs 43.6/27.3/29.1.
  - Goles esperados (base | final) y reales: 2.82 | 2.84 vs 3.00; 2.86 | 2.88
    vs 2.81; 2.85 | 2.87 vs 2.75.
  - Peores 7 del bloque nuevo (modelo final): RPS medio modelo 0.2865,
    mercado 0.2923 (Hull 2-0 Brighton 0.561/0.584; Chelsea 1-4 Leeds
    0.397/0.432; …).
- Coincidencia con lo registrado:
  - Automáticas contra final: 30 filas, diferencia máxima **0.33 puntos**,
    0 fuera de tolerancia. Cumple el criterio.
  - `hoja-manual-v1` contra base: 68 filas, diferencia máxima 3.46 puntos,
    33 fuera de tolerancia (lista completa en la salida del script). Casi
    todas son de +2.5/+3.5: el +2.5 regenerado es siempre ≤ al registrado
    (media −1.11 puntos, mín. −3.46, máx. +0.00; +3.5: −1.08). En 1X2: media
    0.48 puntos, máx. 3.04, 4 filas > 1 punto. RPS 1X2 registrado 0.1996
    contra regenerado 0.1991: diferencia −0.0005 [−0.0012, +0.0002].
    Causa probable (S4/R9): v1 lo produjo el código de `main` (antes de esta
    rama; `futbol/modelo/dixon_coles.py` cambió en +367/−105 líneas) sobre la
    ingesta anterior (`43e50a9`); `CONFIG_BASE` reproduce su 1X2 pero no la
    cola de goles. No afecta a las conclusiones 1X2.
- Parcial: el bloque nuevo tiene 10 partidos jugados en la base, no 27. Hay
  que repetirlo tras `actualizar_resultados.py`.

### 2026-12-06 — cierre de T-A2 y T-A3 tras `actualizar_resultados.py`

- El usuario corrió `actualizar_resultados.py`. Base en solo lectura:
  `('ok',)`; E0 hasta `2026-12-03` (10010 partidos jugados), E1 hasta
  `2026-11-29`; predicciones sin cambios (`hoja-manual-v1` 68, ids 1–68;
  `5a937c3…` 10, ids 69–78; `5a937c3+sucio…` 20, ids 79–98); Coventry–Hull
  sigue `(0, 1)`. 20 automáticas con resultado: los 7 partidos del 05-dic
  todavía no están en football-data.
- `python predecir.py evaluar` → `98 predicciones registradas; 88 con resultado, en 3 version(es)`:
  `hoja-manual-v1` (68) RPS 0.1996, mercado 0.2010, −0.0014 [−0.0113, +0.0084];
  `5a937c3|…` (10, 21–23 nov) RPS 0.2383, mercado 0.2447, −0.0064 [−0.0209, +0.0078];
  `5a937c3+sucio|…` (10, 27–29 nov) RPS 0.2544 [0.1843, 0.3288], mercado 0.2506,
  +0.0037 [−0.0349, +0.0362]; L/E/V predicho 41.7/24.5/33.8, real 20/30/50;
  goles 2.775 esperados / 3.300 reales.
- `python scripts/contrafactual_2026.py --procesos 4` →
  `140 partidos de 2026/2027 a regenerar (130 jugados), 40 cortes distintos`:

| conjunto | n | RPS base | RPS final | final − base | mercado pre | final − mercado | base − mercado | cierre (final − cierre) |
|---|---|---|---|---|---|---|---|---|
| bloque nuevo | 20 | 0.2398 | 0.2462 | +0.0064 [−0.0002, +0.0140] | 0.2476 | −0.0014 [−0.0218, +0.0175] | −0.0079 [−0.0291, +0.0122] | 0.2445 (+0.0017 [−0.0166, +0.0192]) |
| hoja (v1 + nuevo) | 88 | 0.2084 | 0.2099 | +0.0015 [−0.0018, +0.0051] | 0.2116 | −0.0017 [−0.0106, +0.0067] | −0.0032 [−0.0123, +0.0056] | 0.2093 (+0.0006 [−0.0089, +0.0099]) |
| temporada | 130 | 0.2055 | 0.2077 | +0.0022 [−0.0005, +0.0050] | 0.2078 | −0.0001 [−0.0074, +0.0068] | −0.0023 [−0.0100, +0.0050] | 0.2062 (+0.0015 [−0.0062, +0.0089]) |

  - Dif. media absoluta 1X2 base/final: 1.24 / 1.50 / 1.43 puntos.
  - L/E/V predicho (base | final) y real: bloque nuevo 43.7/24.8/31.5 |
    44.2/23.7/32.1 vs 40.0/30.0/30.0, goles 2.79 | 2.81 vs 3.15; hoja
    44.8/24.4/30.7 | 45.7/23.0/31.4 vs 39.8/30.7/29.5, goles 2.84 | 2.87 vs
    2.86; temporada 43.7/24.6/31.7 | 44.3/23.2/32.5 vs 43.1/28.5/28.5, goles
    2.84 | 2.86 vs 2.75.
  - Peores 7 del bloque nuevo: modelo 0.3881, mercado 0.4037.
  - Coincidencia: automáticas contra final 30 filas, máx. 1.73 puntos,
    mediana 0.06, **4 fuera de tolerancia**, todas del 05/06-dic (Aston Villa–Crystal
    Palace +2.5; Man United–Coventry local −1.5; Brentford–Man City visitante;
    Newcastle–Sunderland local). `hoja-manual-v1` contra base: igual que antes
    (máx. 3.46, 33 fuera; explicado en T-A3).
- Explicación de las 4 (comprobada): regenerando con la base **tal como estaba
  al registrar** (E0 ≤ 2026-11-23, E1 ≤ 2026-11-29), las 10 predicciones del
  05-dic dan diferencia máxima **0.00 puntos**, y las 10 del 27-nov (E0 y E1
  ≤ 2026-11-23) **0.20 puntos**. Con corte simple el 30-nov las del 05-dic
  quedaban en 1.49. Es decir: en vivo se predijo sin dos jornadas de Premier
  porque la base no se había actualizado (S6). Criterio de T-A3 cumplido: cada
  excepción listada y explicada.
- Sensibilidad para T-A4 (solo lectura; los 7 resultados del 05-dic tomados de
  la hoja): n = 27; RPS registrado 0.2407, base 0.2346, final 0.2406, mercado
  0.2437; final − base +0.0060 [+0.00002, +0.0124]; registrado − mercado
  −0.0030 [−0.0191, +0.0114]; final − mercado −0.0031 [−0.0194, +0.0113];
  dif. media absoluta 1.22 puntos; empates reales 33.3%.

### 2026-12-06 — T-A4: veredicto sobre H1

- Sección "Seguimiento en vivo 2026/27: veredicto sobre H1" y fila 17 en
  `docs/experimentos.md`. Cada cifra sale de las salidas de arriba o del
  registro de T-A2/T-A3; 0.2464 es la media de 0.2383 y 0.2544 (10 + 10).
- Veredicto con las reglas fijadas: transcripción **no** (0 diferencias);
  muestra **sí, principal** (registrado +0.041, mercado +0.043 en los mismos
  partidos); modelo **al límite** (+0.006; IC por encima de cero por 0.00002
  en los 27, cruza el cero en los 20 de la base; diferencia media 1.2 < 3
  puntos).
- Propuesta anotada como pendiente, sin implementar: aviso de base
  desactualizada en `--all`.

### 2026-12-06 — Fase A aprobada; T-B1: `evaluar --csv --desde`

- El usuario respondió "Continúa" al resumen de la Fase A: conformidad.
- D-04: pregunta con opciones y recomendación; respuesta **"Migrar
  (Recommended)"** (autorización del `ALTER TABLE`).
- Copia de seguridad nueva antes de migrar:
  `BD_SQLITE/futbol_predicciones.backup-2026-12-06.db` → `('ok',) (98,) (24588,)`,
  25 columnas en `predicciones`, igual que la base real.
- `futbol/registro.py`: columna `p_marcador_top` en `DDL_PREDICCIONES`;
  `asegurar_tabla` la agrega si falta (idempotente, `COLUMNAS_NUEVAS`);
  `registrar` la rellena; `filas_hoja(conn, desde, version)` y
  `guardar_hoja(filas, ruta)` con `COLUMNAS_HOJA` (29, nombres exactos) +
  `COLUMNAS_EXTRA` (9). Acierto +2.5 y ambos marcan: se predice "sí" con
  probabilidad ≥ 50% (coincide con la hoja en las filas revisadas).
- `predecir.py`: `evaluar --desde AAAA-MM-DD --csv RUTA` (opcionales; `--desde`
  filtra también la evaluación impresa). Sin ellos, igual que antes.
- Pruebas nuevas: en `tests/test_registro.py` las 5 de la ficha
  (`test_la_hoja_exportada_tiene_las_columnas_de_la_manual`,
  `test_desde_filtra_por_fecha_del_partido`,
  `test_partido_sin_resultado_sale_con_resultado_vacio`,
  `test_el_formato_es_el_de_la_hoja`, `test_ida_y_vuelta_con_el_importador`)
  más `test_la_migracion_agrega_p_marcador_top_y_es_idempotente` y
  `test_registrar_guarda_la_probabilidad_del_marcador_top`; en
  `tests/test_cli.py`: `test_evaluar_acepta_csv_y_desde_opcionales`,
  `test_evaluar_csv_escribe_la_hoja`.
- Validación:
  - `python -m pytest -q tests/test_registro.py` → `15 passed`;
    `tests/test_cli.py` → `18 passed`.
  - compileall → código 0; `python -m pytest -q` → `158 passed in 21.25s`.
  - Ejecución real (aplica la migración autorizada):
    antes `('ok',) 25 False (98, 1, 98) (24588,)` (integridad, columnas,
    ¿existe p_marcador_top?, predicciones count/min id/max id, partidos);
    `python predecir.py evaluar --csv resultados/hoja.csv --desde 2026-11-21`
    → `Hoja escrita en resultados/hoja.csv: 30 predicciones.` /
    `98 predicciones registradas; 20 con resultado, en 2 version(es) del modelo.`;
    después `('ok',) 26 True (98, 1, 98) (24588,)`.
  - `leer_hoja('resultados/hoja.csv')` → 30 filas,
    `{'separador': False, 'duplicados': 0, 'conflictos': [], 'formato': [], '1x2_incoherente': []}`;
    38 columnas en todas las filas; 20 con resultado.

### 2026-12-06 — T-B2: aviso en `--all` y registro por defecto (D-02)

- D-02: pregunta con opciones y recomendación; respuesta **"Registrar, salvo
  sucio (Recommended)"**.
- `futbol/registro.py`: `arbol_sucio()` (ahora también la usa
  `version_modelo`), `decidir_registro(registrar, jornada, sucio)` y
  `sin_registrar(conn, partidos, version)` (solo lectura; sin tabla, todos
  faltan).
- `predecir.py`: `--registrar` / `--no-registrar` en un grupo excluyente con
  `registrar=None` por defecto. `--all` registra salvo `--no-registrar` o árbol
  sucio (aviso). Cuando `--jornada` no registra, imprime
  `AVISO: N de M partidos de esta fecha no estan registrados con la version actual. Usa --registrar.`
  (consulta con `mode=ro`). `proximos` sin `--jornada`: sin cambios.
- `README.md` §2: el comando de cada jornada pasa a `python predecir.py --all`
  y se explica el registro por defecto (el contrato cambió; T-D2 revisará
  §6–§7).
- Pruebas nuevas en `tests/test_jornada.py`: `test_decidir_registro`,
  `test_aviso_si_faltan_registros`, `test_sin_aviso_si_todo_registrado`,
  `test_all_registra_por_defecto`, `test_no_registrar_lo_desactiva`,
  `test_arbol_sucio_no_registra_por_defecto`,
  `test_proximos_sin_jornada_no_cambia` (base temporal y liga sintética).
  Primer intento: 6 errores por un fixture mal declarado en la propia prueba
  (`capsys_salida` sin pedir); corregido.
- Validación:
  - `python -m pytest -q tests/test_jornada.py` → `12 passed in 5.83s`.
  - compileall → código 0; `python -m pytest -q` → `165 passed in 23.76s`.
  - Real, solo lectura: `python predecir.py --all --resumen --no-registrar` →
    tabla de Everton–Fulham, Newcastle–Sunderland y Tottenham–Arsenal (06-dic) y
    `AVISO: 3 de 3 partidos de esta fecha no estan registrados con la version actual. Usa --registrar.`
    (están registrados con `5a937c3+sucio`; la versión actual es otra).
    Predicciones antes y después: `(98, 98)`.

### 2026-12-06 — T-B3: `evaluar` por configuración, por mes y calibración

- `futbol/evaluacion.py`: `calibracion_empates` (predicho, real, IC de
  real − predicho, z = Σ(y − p)/√Σp(1 − p)), `calibracion_goles` (esperados,
  reales, IC de real − esperado; +1.5/+2.5/+3.5 predicho contra real, sin
  contar probabilidades vacías), `por_mes` y `texto_por_mes`. `resumir` añade
  `calibracion["empates"]` y `calibracion["goles totales"]`; `informe` añade
  líneas al final, sin tocar las existentes.
- `futbol/registro.py`: `configuracion(version)` (lo que sigue al primer `|`)
  y `detalle_por_configuracion` (un partido repetido con dos commits de la misma
  configuración cuenta una vez: la primera predicción).
- `predecir.py evaluar`: tras las secciones por versión, una por configuración
  (informe completo si junta ≥ 2 versiones) con la tabla por mes.
- Pruebas nuevas: `test_calibracion_de_empates_con_ic`,
  `test_calibracion_de_goles_totales`, `test_bloques_por_mes` (en
  `tests/test_evaluacion.py`) y `test_configuracion_ignora_commit_y_sucio` (en
  `tests/test_registro.py`). Las de `informe` existentes, sin cambios.
- Validación:
  - `python -m pytest -q tests/test_evaluacion.py` (antes de las pruebas
    nuevas, con el código nuevo) → `12 passed`; con las nuevas, junto a
    `tests/test_registro.py` → `31 passed in 6.51s`.
  - compileall → código 0; `python -m pytest -q` → `169 passed in 27.14s`.
  - Real (`python predecir.py evaluar`, solo lectura):
    - `hoja-manual-v1`: `Calibracion de empates: predicho 24.0%, real 30.9%   real - predicho +0.0686  IC95 [-0.0367, +0.1779]   z +1.33`;
      `Goles totales: esperados 2.909, reales 2.779   real - esperado -0.1299  IC95 [-0.5752, +0.3291]`;
      +1.5 78.8/72.1, +2.5 55.3/47.1, +3.5 33.3/32.4 (68 partidos).
    - Configuración `xi=0.0018|reg=0.5|…` (junta `5a937c3` y `5a937c3+sucio`,
      20 partidos): empates 23.7% / 30.0%, +0.0629 [−0.1362, +0.2677], z +0.66;
      goles 2.807 / 3.150, +0.3427 [−0.2982, +0.9532]; +1.5 76.8/90.0,
      +2.5 53.1/60.0, +3.5 31.0/50.0. Por mes: 2026-11, n 20, modelo 0.2463,
      mercado 0.2476, −0.0013 [−0.0217, +0.0174].
    - `hoja-manual-v1` por mes: 2026-08 n 8 +0.0164 [−0.0127, +0.0438];
      2026-09 n 29 −0.0136 [−0.0282, −0.0006]; 2026-10 n 21 +0.0078
      [−0.0103, +0.0263]; (2026-11 en la salida completa).

### 2026-12-06 — Fase B aprobada; T-C0: origen móvil y línea base

- El usuario respondió "Dale comienza" al resumen de la Fase B: conformidad.
- `futbol/backtest.py`: `seleccion_origen_movil(detalles, temporadas_objetivo,
  primera_temporada_seleccion)`; solo partidos comunes a todos los candidatos;
  empate → el primero; comprobación de fuga con `raise AssertionError` (no
  `assert`, que `python -O` quitaría).
- `futbol/evaluacion.py`: `TEMPORADAS_ORIGEN_MOVIL`, `PRIMERA_TEMPORADA_SELECCION`,
  `ULTIMA_TEMPORADA_BACKTEST` y el protocolo `"origen-movil"` (2002/03–2025/26).
- `scripts/origen_movil.py` (no toca la CLI pública ni `cmd_backtest`): caché
  por huella de configuración + reajuste + datos (n, última fecha, goles).
- `tests/test_origen_movil.py`: las 4 de la ficha
  (`test_ninguna_temporada_se_elige_con_datos_propios_o_posteriores`,
  `test_cambiar_el_futuro_no_cambia_la_eleccion_del_pasado`,
  `test_con_un_solo_candidato_el_cosido_es_ese_candidato`,
  `test_la_temporada_en_curso_nunca_se_puntua`) más
  `test_empate_gana_el_primero_y_sin_pasado_falla`,
  `test_solo_cuentan_los_partidos_comunes`, `test_parsear_candidato` →
  `7 passed in 2.13s`.
- compileall → código 0; `python -m pytest -q` → `176 passed in 24.12s`.
- Línea base real:
  - `--refit 28 --procesos 4` → `actual: 9120 partidos en 1.5 min`; agregado
    2018/19–2025/26 (3040): RPS 0.2021; − mercado pre +0.0055 [+0.0036, +0.0075];
    − cierre +0.0067 [+0.0046, +0.0088]; ECE 1X2 0.0042, +2.5 0.0199, ambos 0.0192.
  - `--refit 7 --procesos 4` → `actual: 9120 partidos en 3.4 min`; RPS 0.2015;
    − mercado pre +0.0049 [+0.0031, +0.0068]; − cierre +0.0061 [+0.0041, +0.0082];
    ECE 1X2 0.0063, +2.5 0.0189, ambos 0.0206. Por temporada: ver fila 18 de
    `docs/experimentos.md`.
  - Configuración para 2026/27: `actual`.

### 2026-12-06 — T-C1: dos escalas de tiempo (rechazado)

- `futbol/modelo/dixon_coles.py` (en la rama de archivo): `xi_nivel`,
  `regularizacion_nivel`, `_Etapa1`, `_objetivo_y_gradiente_nivel` y
  `_derivadas_tau` (factorizada del objetivo principal); `hiperparametros()`
  solo lista las opciones si `xi_nivel` está activo.
- Pruebas nuevas: `test_gradiente_nivel_coincide_con_diferencias_finitas` (3
  casos, ρ ≠ 0, dos ligas), `test_sin_xi_nivel_el_modelo_no_cambia`,
  `test_con_regularizacion_nivel_enorme_es_la_etapa_1`,
  `test_xi_nivel_menor_que_xi_falla` → `tests/test_dixon_coles.py`:
  `32 passed in 4.65s`; compileall → código 0; suite → `182 passed in 23.78s`.
- Cribado `--refit 28 --procesos 4` (10 candidatos, 11.8 min): elegido `actual`
  en las 8 temporadas; procedimiento − actual +0.0000 [+0.0000, +0.0000].
- Confirmación `--refit 7 --procesos 4` (30.1 min): `actual` en 7 de 8
  (2024/25 → `xn0.004_r100`); RPS 0.2015 contra 0.2015; procedimiento − actual
  +0.0000 [−0.0000, +0.0001]; ECE 1X2 0.0064, +2.5 0.0217, ambos 0.0216.
  Veredicto del script: "sin diferencia demostrable (el intervalo cruza el cero)".
- Decisión (D-01): **rechazado**. Código commiteado en
  `rechazado/exp19-dos-escalas` (dc72d93); en `mejoras-fable` nunca entró, así
  que no hubo nada que revertir. Fila 19 y sección en `docs/experimentos.md`.
- Suite en `mejoras-fable` tras volver: `176 passed in 24.31s`.

### 2026-12-06 — T-C2: ponderación temporal mixta (aceptado)

- `futbol/modelo/dixon_coles.py`: `_pesos_temporales(dias, xi, peso_corto,
  xi_corto)`; parámetros `peso_corto = 0.0` y `xi_corto = None`; `ValueError`
  si `peso_corto` ∉ [0, 1] o si `peso_corto > 0` y `xi_corto` ≤ `xi` (o falta);
  `hiperparametros()` solo los lista si `peso_corto > 0`.
- Pruebas nuevas: `test_peso_mixto_con_w_cero_es_el_modelo_actual`,
  `test_peso_mixto_con_xi_iguales_es_el_modelo_actual` (sobre la función de
  pesos, 4 casos: el constructor no admite `xi_corto == xi` con `w > 0`),
  `test_gradiente_con_pesos_mixtos_coincide_con_diferencias_finitas` (3
  casos), `test_xi_corto_invalido_falla` → `tests/test_dixon_coles.py`:
  `35 passed in 4.97s`; compileall → código 0; suite → `185 passed in 23.64s`.
- Cribado `--refit 28 --procesos 4` (11.2 min): procedimiento − actual
  −0.0003 [−0.0006, +0.0000]; "sin diferencia demostrable".
- Confirmación `--refit 7 --procesos 4` (27.5 min): RPS 0.2009 contra 0.2015;
  procedimiento − actual −0.0006 [−0.0010, −0.0002]; subtotales −0.0005
  [−0.0009, −0.0000] y −0.0007 [−0.0014, −0.0000]; ECE 1X2 0.0091, +2.5
  0.0155, ambos 0.0183. Veredicto del script: "MEJORA (el intervalo queda
  entero por debajo de cero)". Para 2026/27: `peso_corto` 0.5, `xi_corto` 0.006.
- Decisión (D-01): **aceptado**. Código y fila 20 en el mismo commit. T-C5 pasa
  a ejecutarse (su condición es que T-C1 o T-C2 se acepten).

### 2026-12-06 — T-C3: condición comprobada, no se ejecuta

- Cálculo de solo lectura sobre los detalles de la línea base
  (`4822551fafb53e98.csv` con reajuste 7, `e1c0ec2e3852c3b0.csv` con 28) y
  `resultados/contrafactual_2026.csv`: sesgo de empates por temporada
  2019/20–2025/26 `+0.0090, −0.0161, −0.0006, −0.0002, −0.0079, +0.0274,
  +0.0420` (reajuste 7) → `positivos 3/7; agrupado +0.0077 IC95 [-0.0086,
  +0.0235] n=2660`; T-A3 hoja `n=88 real 0.3068 pred 0.2297 sesgo +0.0772`.
- La condición pide ≥ 6 de 7 y el IC por encima de 0: **no se cumple**. Sin
  código; fila 21 y sección en `docs/experimentos.md`.
- Desviación: la ficha habla de 95 partidos de la hoja; con la base hasta el
  03-dic hay 88 con resultado (los 7 del 05-dic no). No cambia el veredicto.

### 2026-12-06 — T-C4: descanso entre partidos de liga (rechazado)

- En la rama de archivo: `futbol/descanso.py` (`anotar_descanso`, solo fechas
  del calendario), campos `descanso_local`/`descanso_visitante` en `Partido`,
  `regularizacion_descanso` y `beta_descanso` en `DixonColes` (β al final de
  θ, también en `_ajustar_covarianza`; `predecir` exige el descanso si está
  activo), y el backtest anota el descanso y lo pasa a `predecir`.
- Pruebas: `tests/test_descanso.py` (`test_descanso_usa_solo_fechas_anteriores`,
  `test_inicio_de_temporada_es_diez`) y en `tests/test_dixon_coles.py`
  `test_gradiente_con_descanso_coincide_con_diferencias_finitas` (3 casos),
  `test_sin_descanso_el_modelo_no_cambia`,
  `test_con_descanso_se_ajusta_y_lo_exige_al_predecir`,
  `test_la_incertidumbre_ignora_el_descanso` → `43 passed in 5.28s`;
  compileall → código 0; suite → `193 passed in 26.21s`.
- `--refit 28` (4.1 min) y `--refit 7` (10.3 min): `actual` en las 8
  temporadas; procedimiento − actual +0.0000 [+0.0000, +0.0000] en los dos.
  β con todos los datos: −0.095 / −0.088 / −0.052 (ridge 1 / 10 / 100).
- Decisión (D-01): **rechazado**. Código en `rechazado/exp22-descanso`
  (cd45406); en `mejoras-fable` nunca entró. Suite al volver:
  `185 passed in 25.43s`.

### 2026-12-25 — T-C5: reajuste de `xi` y de la fuerza (sin cambios)

- Histórico hasta 2025/26 (partidos y cuotas) idéntico en la base actual y en la
  copia del 2026-12-06 (85.259 filas comparadas): se corrió sobre la copia para
  reutilizar la caché de T-C2. La base real no se tocó.
- `--refit 28` (6.3 min): procedimiento − actual −0.0002 [−0.0005, +0.0001].
  `--refit 7` (23.9 min): −0.0005 [−0.0009, −0.0001].
- Contra el procedimiento de T-C2 (reajuste 7): +0.00005 [−0.00011, +0.00020].
  Para 2026/27 elige `xi` 0.0018 y fuerza 0.5, los de T-C2.
- Decisión: sin cambios. Candidata de la Fase C: `peso_corto` 0.5, `xi_corto`
  0.006. Conformidad del usuario para seguir con la Fase D y con D-05: "Todo
  aprobado" (2026-12-25).

### 2026-12-25 — T-D1: configuraciones congeladas y registro en paralelo

- `datos/configuraciones.json` (`actual` y `candidata`), congelado en `c190788`.
  `registro.cargar_configuraciones`; en `predecir.py`, `_versiones_congeladas`,
  `_registrar_congelada` y `_comparar_congeladas`. La tabla de `proximos` sigue
  saliendo del modelo actual. Lo del modelo mostrado se confirma antes de
  ajustar la candidata: si esta falla, no se pierde.
- 7 pruebas nuevas en `tests/test_jornada.py`; su fixture se aísla del archivo
  real de configuraciones, sin cambiar ninguna aserción anterior. Suite en dos
  mitades: `78 passed` + `114 passed` = 192.
- Copia de seguridad `BD_SQLITE/futbol_predicciones.backup-2026-12-25.db`:
  `('ok',)`, 113 predicciones, 24666 partidos.
- Escritura autorizada: 10 filas de la candidata para el 26 y 27 de diciembre,
  versión `c190788|…|peso_corto=0.5|xi_corto=0.006|…`; 113 → 123, las 113
  anteriores idénticas, integridad `('ok',)`. Se usó un script temporal que
  llama a `_registrar_congelada` solo con la candidata: `--all` habría repetido
  también la actual, porque el commit cambió.

### 2026-12-25 — T-D2: README

- Actualizados §2 (registro doble, `--csv`, `hoja-manual-v1`), §4, §5, §6 y §7.
- `evaluar` sobre una copia de la base (123 − 10 = 113 predicciones, 103 con
  resultado hasta el 2026-12-21):
  - `hoja-manual-v1`, 68 partidos: RPS 0.1996, mercado 0.2010, diferencia
    −0.0014 [−0.0113, +0.0084].
  - Registro automático (configuración actual), 35 partidos: RPS 0.2314,
    mercado 0.2319, diferencia −0.0006 [−0.0137, +0.0113]; azar 0.2206;
    empates predichos 23.4%, reales 34.3%.

### 2026-12-25 — T-D3: auditoría final y cierre

- Un subagente sin contexto previo revisó `7a552a9..HEAD` en solo lectura:
  0 hallazgos altos, 4 medios y 7 bajos. Informe y estado de cada uno en
  [auditoria_v2.md](auditoria_v2.md).
- Corregidos H-1, H-2, H-3, H-5, H-6, H-7, H-10 y H-11; aceptados como
  limitación H-4, H-8 y H-9. 6 pruebas nuevas; suite `78 passed` + `120 passed`.
- Comprobado sobre una copia de la base: las 20 predicciones del 26 y 27 de
  diciembre se regeneran con diferencia 0, y `evaluar --csv` exporta 113 filas
  que el importador lee sin avisos.
- La base real no se escribió en esta tarea.
