# AI News Agent

Pipeline multiagente: trae noticias (Hacker News, RSS, GitHub Trending), un LLM filtra las de IA/ML, las resume y escribe un
newsletter. Perfil de calidad: **tool** (`ci-standard`).

## Comandos

| Comando | Qué hace |
|---|---|
| `uv sync` | Entorno desde `uv.lock` |
| `just check` | Lo mismo que CI, etapas 1–6 (necesita Docker abierto, por gitleaks) |
| `just test` | Los 236 tests sin red ni LLM, cobertura ≥ 90 % |
| `just regression` | Recalcula las métricas de la evaluación grabada; no llama al modelo |
| `uv run python -m src.complete_pipeline` | Pipeline completo (gasta tokens) |

## Reglas

- **Ningún test llama a un LLM real**, salvo los marcados `llm`, que se corren a mano. Los marcados `network` tampoco corren en CI.
- El material del curso de Blend (`docs/curriculum/`, `docs/milestones/`, `docs/architecture/overview.md`) no entra al repo: se
  ignora en `.git/info/exclude`, que no se clona.
- Las historias están en `docs/requeriments/`, no en `docs/historias/`.
