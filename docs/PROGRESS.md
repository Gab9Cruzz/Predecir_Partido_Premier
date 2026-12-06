# Progreso del plan v2

Plan: [PLAN_v2.md](PLAN_v2.md). Decisiones: [DECISIONS.md](DECISIONS.md).
Experimentos: [experimentos.md](experimentos.md).

## Estado actual

- **2026-12-05**: plan v2 redactado y **aprobado por el usuario**. El usuario
  entregó la hoja revisada; su análisis está en `PLAN_v2.md` §1.3 bis.
- Decisiones abiertas, que se preguntan al llegar a su tarea (no antes): D-03 y
  el resultado de Coventry–Hull (T-A2), D-04 (T-B1), D-02 (T-B2).
- Rama `mejoras-fable`. T-00 hecha: documentos de planificación commiteados.
- Suite inicial: `python -m pytest -q` → **130 passed in 32.78s** (ejecutado el
  2026-12-05).

## Siguiente paso

T-A2: **detenida esperando al usuario**. Necesita: (1) el resultado correcto
de Coventry–Hull del 28-ago, (2) la opción de D-03, (3) autorización explícita
para escribir en la base y (4) que se corra `actualizar_resultados.py` (la
sesión no tiene permiso para ejecutarlo).

## Bloqueos

Paso 0 (actualizado el 2026-12-05; el usuario pidió "Completa todo"):

| paso | estado |
|---|---|
| `docs/Manual_de_ingenieria.pdf` | copiado desde `Downloads/Manual de ingeniería para Claude Opus.pdf` (sin rastrear en git; no se pudo leer: no hay lector de PDF instalado) |
| `datos/seguimiento_predicciones.csv` con la hoja nueva | se copia y se commitea en T-A1 (ruta de origen en `PLAN_v2.md` §1.3 bis) |
| `BD_SQLITE/futbol_predicciones.backup-2026-12-05.db` | hecho (API `backup` de sqlite3), íntegro |
| `python BD_SQLITE/actualizar_resultados.py` | **no ejecutado**: el clasificador de permisos de la sesión denegó la ejecución. Bloquea T-A2 (resultados E0 hasta 2026-11-23, E1 hasta 2026-11-29) |
| `CLAUDE.md` en la raíz | creado (está en `.gitignore`: es local) |

## Tareas

| tarea | estado | notas |
|---|---|---|
| T-00 precondiciones y commit del plan | validado | `actualizar_resultados.py` sin correr (la ficha lo excluye; bloquea T-A2) |
| T-A1 importador de la hoja | validado | 12 pruebas nuevas; hoja real: 68 v1 + 30 v2, 0 avisos |
| T-A2 importación a la base real | pendiente | esperando: Coventry–Hull, D-03, autorización, `actualizar_resultados.py` |
| T-A3 contrafactual 2026/27 | pendiente | |
| T-A4 veredicto H1 | pendiente | |
| T-B1 `evaluar --csv --desde` | pendiente | D-04 |
| T-B2 aviso en `--all` | pendiente | D-02 |
| T-B3 `evaluar` por bloque y configuración | pendiente | |
| T-C0 origen móvil + línea base | pendiente | |
| T-C1 dos escalas de tiempo | pendiente | |
| T-C2 ponderación mixta | pendiente | |
| T-C3 empate reciente | pendiente | condicional |
| T-C4 descanso | pendiente | |
| T-C5 reajuste de xi y regularización | pendiente | condicional |
| T-D1 congelar y registrar en paralelo | pendiente | D-05 |
| T-D2 README §6–§7 | pendiente | |
| T-D3 auditoría final | pendiente | |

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
