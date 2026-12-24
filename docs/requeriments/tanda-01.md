# Tanda 01 · AI News Agent adopta el estándar (perfil tool)

**Estado:** AN-01 a AN-03 fusionadas (`ff5c736`). AN-04 aprobada e implementada: la tanda se cierra al fusionar su PR.

**Objetivo de la tanda:** al cerrarla, el repo tiene el `ci.yml` corto que llama a `python.yml@v1` con `profile: tool`, pasa los gates y publica
un `portfolio-metrics.json` válido. Con eso la ficha del portafolio cambia sus datos de ejemplo (pipeline y duraciones) por datos reales. **El
agente no cambia de comportamiento:** mismos prompts, mismo modelo, mismas salidas.

Orden obligatorio: AN-01 → AN-02 → AN-03 → AN-04.

## Línea base

Medida el 2026-12-23 sobre una copia de la carpeta, en Linux con Python 3.12.16 y las versiones de `requirements.txt`.

| Gate | Hoy | Qué falta |
|---|---|---|
| Repo | la carpeta no es un repo git (viene de un zip) | crearlo (D1) |
| `hygiene` | el README no tiene ninguna de las 5 secciones; 0 archivos > 5 MB | README; gitleaks **sin medir** |
| `format` | 1 archivo de 83: `scripts/verify_setup.py` | formatearlo |
| `lint` | 1 error (`I001`, el mismo archivo); 1 aviso: `run_complete_pipeline` tiene 63 líneas | ordenar imports |
| `types` | pyright básico en `src/`: **17 errores** en 4 archivos (estricto: 270) | corregir los 17 |
| `test` | 232 pasan en ~25 s sin red ni LLM; 98,1 % de líneas | separar las 8 pruebas en vivo (D3) |
| `regression` | no existe | crearla (D4) |
| `build`, `scan` | no hay Dockerfile; **sin medir** | crearlo |
| Entorno | `requirements.txt`, sin lockfile | `uv.lock`; ya se probó: resuelve 70 paquetes y pasan los 232 tests |

Los 17 errores de pyright: 13 en `src/agents/base_agent.py`, 2 en `src/skills/search_skill.py`, 1 en `src/main.py` y 1 en
`src/tools/calculator.py`.

## Decisiones

- **D1 · Repo nuevo y sin historial (confirmada).** `jdcarranzas/ai-news-agent`. Se creó privado; es **público desde el 2026-12-23**.
- **D2 · El material del curso no entra al repo (confirmada).** `docs/curriculum/`, `docs/milestones/` y `docs/architecture/overview.md` son de
  Blend. Se quedan en la carpeta local, ignorados por `.git/info/exclude`. El crédito a BLEND360 se mantiene en el README.
- **D3 · Las pruebas en vivo no corren en CI.** Hay 4 marcadas `network` y 4 `llm`. Las `network` se saltan solas cuando no hay red, pero en
  GitHub Actions sí la hay: llamarían a Hacker News y GitHub en cada PR, y una caída ajena pondría el CI en rojo. Por eso el contrato dirá
  **232** tests, no los "~240" del README y de la ficha.
- **D4 · La regresión recalcula, no vuelve a llamar al modelo.** Toma los 30 juicios guardados en `evaluation_report.json` (gpt-4.1-nano,
  2026-10-20) y recalcula las métricas. Atrapa un cambio en las métricas o en el golden set. **No** detecta que un prompt o un modelo nuevo
  empeore el filtro; eso exige una corrida con LLM, que el estándar deja fuera de CI.
- **D5 · Sin secretos en CI.** Ningún gate necesita una clave de proveedor. No se crea ninguna en GitHub.
- **D6 · Sí se lanzan runs para medir la duración (pedido de Juan, 2026-12-23).** Reemplaza el criterio de AN-03 que lo prohibía. Los runs repetidos
  corren sobre el mismo commit: miden cuánto varía el runner de GitHub, no cómo evolucionó el proyecto, y la ficha lo dice.

---

## AN-01 · Repo propio, higiene y README

**Como** dueño del portafolio, **quiero** un repo mío, limpio y con entorno reproducible, **para** poder ponerle CI.

**Criterios de aceptación**
- [x] `git status --ignored` muestra como ignorado el material de D2 y cualquier `.env` **antes** del primer commit.
- [x] Repo **privado** creado con `gh`, con el nombre de D1. El primer commit es el estado actual, sin cambios, más `docs/requeriments/`.
- [x] `.gitattributes` con `* text=auto eol=lf`.
- [x] `CLAUDE.md` corto: qué es, perfil **tool**, comandos y la regla "ningún test llama a un LLM real".
- [x] `pyproject.toml` con `[project]`, `requires-python = ">=3.12"`, las mismas versiones de `requirements.txt` y pytest, ruff y pyright en el grupo
      `dev`; `uv.lock` versionado. Se borra `requirements.txt` y se actualizan los que lo citan: README, `docs/deployment.md`,
      `scripts/verify_setup.py`, `db_manager.py` y `docs/mcp-pipeline-design.md`.
- [x] README en inglés con **What it is · Why · How to run · How it's tested · Project status**; pasa `check_readme.py`. Conserva el
      crédito a BLEND360 y dice 232 tests más 8 en vivo opcionales.
- [x] Sin enlaces al material de D2 ni la mención al Slack del curso (`scripts/verify_setup.py`). Enlaces relativos: 0 rotos.
- [x] `scripts/verify_setup.py` pasa `ruff format --check .` y `ruff check .`.
- [x] gitleaks sin hallazgos.

**Fuera de alcance:** reescribir los documentos de diseño, los de `docs/pr/` o subir versiones de dependencias. **Depende de:** D1 y D2.

---

## AN-02 · `just check`: tipos, pruebas sin red, regresión e imagen

**Como** desarrollador, **quiero** un comando que corra lo mismo que el CI, **para** saber antes del push si algo se rompe.

**Criterios de aceptación**
- [x] `justfile` con `check` = `hygiene format lint types test regression`; corre igual en Windows y Linux.
- [x] pyright básico sobre `src/`: 0 errores. Se corrigen los 17 sin cambiar comportamiento; cada `# type: ignore` lleva su motivo.
- [x] `addopts = "-m 'not network and not llm'"` en `pyproject.toml`: `pytest` recoge 232 de 240 (236 de 244 con los 4 de la regresión). `pytest -m llm` y `pytest -m network` siguen
      recogiendo 4 cada uno, y el README lo explica.
- [x] `test` exige cobertura ≥ 90 % (hoy 98,1 %).
- [x] `regression` (D4), sin red ni claves:
  - cada juicio guardado coincide con el golden set en título, etiqueta y puntaje esperado (hoy, 30 de 30);
  - las métricas recalculadas con `FilterEvaluator.calculate_metrics` son iguales a las guardadas (hoy lo son);
  - termina con error si algo difiere, y un test lo demuestra con un reporte alterado.
- [x] `regression` escribe `metrics.extra.json` (ignorado por git), con los valores tomados del reporte y no escritos a mano:

      | Clave | Contenido | Hoy |
      |---|---|---|
      | `evals` | `filter_f1`, `filter_precision`, `filter_recall`, `filter_accuracy` | 0.9677 · 1.0 · 0.9375 · 0.9667 |
      | `evals` | `filter_score_mae`, con `higher_is_better: false` | 0.6 |
      | `extra.recorded_eval` | modelo, fecha, casos y umbral | gpt-4.1-nano · 2026-10-20 · 30 · 6 |

      El `dataset` de cada eval dice que es una corrida grabada, con su fecha y su modelo.
- [x] `Dockerfile` multi-stage, base `python:3.12-slim` y uv por **digest**, usuario no root, `.dockerignore` sin `.env` ni `data/*.db`. El
      contenedor corre `python -m src.complete_pipeline --help`, puede escribir en `data/` y arranca el servidor MCP.
- [x] El ejemplo de Docker en `docs/deployment.md` usa ese `Dockerfile`.
- [x] Trivy local: el PR lista las críticas corregibles. En perfil tool solo son aviso; `litellm` 1.55.0 y `mcp` 1.1.2 son versiones viejas, así que
      puede haberlas.

**Fuera de alcance:** pyright estricto, partir `run_complete_pipeline`, actualizar dependencias. **Depende de:** AN-01.

---

## AN-03 · CI con `ci-standard@v1` y datos para la ficha

**Como** dueño del portafolio, **quiero** el mismo pipeline que los otros repos, **para** que la ficha muestre datos reales y no de ejemplo.

**Criterios de aceptación**
- [x] `.github/workflows/ci.yml` es exactamente este:

      ```yaml
      # Gates de ci-standard (STANDARD.md §3), perfil tool. En local: `just check`.
      name: ci
      on:
        push: { branches: [main] }
        pull_request:
        workflow_dispatch:
      permissions:
        contents: read
      jobs:
        ci:
          uses: jdcarranzas/ci-standard/.github/workflows/python.yml@v1
          with:
            profile: tool
            python-version: "3.12"
            coverage-min: 90
          secrets: inherit
      ```

- [x] El run del PR pasa los gates 1–8 (`scan` puede quedar en aviso) y `metrics`; `publish` sale omitido, como en todo repo tool.
- [x] El artefacto `portfolio-metrics` es válido y trae `quality.tests` = 232 (son 236 con los 4 de la regresión), `quality.coverage` ≈ 0.98, `image`, las 5 `evals` y
      `extra.recorded_eval`. Un número distinto se explica en el PR.
- [x] El gate frena de verdad: en una rama desechable, cambiar una etiqueta del golden set hace fallar el CI y `build` no corre. Se
      enlaza el run y la rama se borra.
- [x] Tras fusionar, el run de `main` queda en verde (run 51507855760).
- [x] El PR deja lo que la ficha necesita:

      | Mosaico de la ficha | Hoy | Sale de |
      |---|---|---|
      | F1 | 0.968 | `evals.filter_f1` |
      | Tests | ~240 | `quality.tests` |
      | Cobertura | 98 % | `quality.coverage` |
      | Gates de calidad | — | `quality.lint`, `types`, `regression`, `scan` |
      | Pipeline | datos de ejemplo | API de Actions: jobs del último run de `main` |
      | Distribución de duraciones | datos de ejemplo (30 runs) | API de Actions: todos los runs en verde, con su número real |

- [x] La distribución usa los runs que haya, aunque sean pocos. No se lanzan runs solo para llenarla. (Reemplazado por D6 y AN-04.)
- [x] Si hizo falta cambiar `ci-standard`, **se para y se propone**: ese cambio va en otra sesión y otro repo.

**Fuera de alcance:** el cron de la página que lee el contrato (va en el repo de la página), editar la ficha en el lienzo y correr la
evaluación con un LLM real. **Depende de:** AN-02.

---

## AN-04 · Doce runs para la distribución de duraciones

**Como** dueño del portafolio, **quiero** unos 12 runs en verde, **para** que la ficha muestre una distribución y no tres barras.

**De dónde salen los 12**

| Runs | Cantidad | Acumulado |
|---|---|---|
| En verde hoy: dos del PR #3 y uno de `main` (5:08, 4:29 y 4:41) | 3 | 3 |
| Lanzados a mano sobre `main` (`ff5c736`) | 7 | 10 |
| El PR de esta historia y su fusión | 2 | 12 |

**Criterios de aceptación**
- [x] La rama `an-04-duraciones` sale de `origin/main` actualizado y conserva este borrador, que está sin commit en la carpeta. **No se sube
      nada** hasta terminar los 7 runs, para que `main` no cambie entre uno y otro.
- [x] Se lanzan 7 runs con `gh workflow run ci.yml --ref main`, **uno a la vez**: el siguiente empieza cuando termina el anterior. Son unos 35
      minutos en total. No se usa `gh run rerun`, porque reemplaza los tiempos del run original en lugar de crear uno nuevo.
- [x] Los 7 corren sobre `ff5c736`; se comprueba en `headSha`.
- [x] Un run que falle no se borra ni se repite en silencio: se anota con su causa. Si falla un gate de código (de `format` a `regression`), **se
      para y se reporta**, porque el mismo commit ya había pasado. Si la causa es ajena (red o runner), se lanza otro para completar.
- [x] Ningún run se descarta por lento o por rápido.
- [x] `docs/portfolio/ci-runs.json`, generado desde la API de Actions y no escrito a mano: un registro por run terminado, también los fallidos, con
      `id`, `event`, `head_sha`, `conclusion`, `started_at`, `duration_s` y los segundos de cada job. `duration_s` es `updated_at` menos
      `run_started_at`, igual que en las cifras actuales de la ficha: 308, 269 y 281 s.
- [x] El PR trae la tabla de runs, la mediana, el mínimo y el máximo. Sin intervalo del 90 %: con 12 datos, sus extremos serían casi el mínimo y
      el máximo.
- [x] El mismo PR cierra los pendientes de la tanda: marca la casilla de `main` en verde de AN-03 (run 51507855760), corrige en D1 que el repo
      es público desde el 2026-12-23 y actualiza el estado aquí y en el `README.md` de esta carpeta.
- [ ] Todo va en un solo push, y el PR se fusiona cuando su run esté en verde. Un push extra suma un run: se cuenta igual, y el total puede
      pasar de 12.
- [ ] Al terminar hay al menos 12 runs en verde. El JSON llega hasta el run 10, porque los dos últimos ocurren después de escribirlo; la ficha
      toma esos dos de la API.

Las dos casillas abiertas solo se pueden comprobar después de fusionar.

**Para la ficha:** 12 barras en orden, mediana y rango, y una nota en inglés: `7 of these are repeats of the same commit, to measure the runner`.
El run que falló a propósito (AN-03) sigue contado aparte.

**Fuera de alcance:** cambiar `ci.yml`, un `schedule` que acumule runs, el cron de la página y editar la ficha en el lienzo. **Depende de:**
AN-03 fusionada.

---

## Al cerrar la tanda

- Resumen en el PR de AN-03: gates, tiempo por job, contrato publicado y hallazgos.
- Con ese resumen se actualiza la ficha en el lienzo y se quita `sample data`.
- El repo ya es público: sus runs se leen de la API sin credenciales. Descargar el artefacto del contrato sigue exigiendo un token.
- No se escribe la tanda 02 sin hablarlo. Candidatas: evaluación con LLM real en un workflow manual (`workflow_dispatch`, con la clave como
  secreto), actualizar `litellm` y `mcp`, y pyright estricto.
