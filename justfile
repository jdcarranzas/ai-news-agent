# Same gates as CI (ci-standard, tool profile), stages 1-6. Needs uv, git and Docker (for gitleaks).
set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

standard := "https://github.com/jdcarranzas/ci-standard"
gitleaks := "zricethezav/gitleaks:v8.30.1"

check: hygiene format lint types test regression

# Same scripts and ref (v1) that CI downloads
[private]
_standard:
    git init -q .ci-standard
    git -C .ci-standard fetch -q --depth 1 {{ standard }} v1
    git -C .ci-standard checkout -q FETCH_HEAD

hygiene: _standard
    docker run --rm -v "{{ justfile_directory() }}:/repo:ro" {{ gitleaks }} git --redact --no-banner /repo
    uv run python .ci-standard/scripts/check_large_files.py .
    uv run python .ci-standard/scripts/check_readme.py .
    git ls-files --error-unmatch .gitignore

format:
    uv run ruff format --check .

lint: _standard
    uv run ruff check .
    uv run python .ci-standard/scripts/check_module_size.py . --max-lines 400

types:
    uv run pyright

test:
    uv run pytest --cov --cov-fail-under=90

# Recomputes the metrics of the recorded evaluation and writes metrics.extra.json
regression:
    uv run python -m src.evaluation.regression
