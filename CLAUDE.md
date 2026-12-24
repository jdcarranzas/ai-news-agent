# AI News Agent

Pipeline multiagente: trae noticias (Hacker News, RSS, GitHub Trending), un LLM filtra las de IA/ML, las resume y escribe un
newsletter. Perfil de calidad: **tool** (`ci-standard`).

## Comandos

| Comando | Qué hace |
|---|---|
| `uv sync` | Entorno desde `uv.lock` |
| `uv run pytest -m "not network and not llm"` | Los 232 tests sin red ni LLM |
| `uv run ruff check . && uv run ruff format --check .` | Lint y formato |
| `uv run python -m src.complete_pipeline` | Pipeline completo (gasta tokens) |

## Reglas

- **Ningún test llama a un LLM real**, salvo los marcados `llm`, que se corren a mano. Los marcados `network` tampoco corren en CI.
- El material del curso de Blend (`docs/curriculum/`, `docs/milestones/`, `docs/architecture/overview.md`) no entra al repo: se
  ignora en `.git/info/exclude`, que no se clona.
- Las historias están en `docs/requeriments/`, no en `docs/historias/`.
