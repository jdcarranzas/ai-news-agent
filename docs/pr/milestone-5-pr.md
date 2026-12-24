# Milestone 5: Evaluation & Documentation

## Summary

Golden-dataset evaluation for the filter agent and final project documentation.
This completes all milestones of the AI Upskill project.

## What I Added

**Golden dataset** — `data/evaluation/golden_dataset.json` (v2.0)
- 30 hand-labelled cases (16 relevant / 14 not), each with expected score, reason, difficulty and origin
- The curriculum's 10 + 10 real titles fetched by this pipeline (mostly title-only, like HN) + 10 borderline cases and traps ("AI" buzzword, "AI" = artificial insemination, AI regulation/hardware)
- Labels follow the agent's own rule (relevant ⇔ score ≥ 6); a test enforces it

**Evaluation framework** — `src/evaluation/`
- `metrics.py`: confusion matrix, accuracy, precision, recall, F1, score MAE (pure functions, hand-checked tests)
- `evaluator.py`: runs the agent's real decision path concurrently; report with confusion matrix, accuracy by difficulty and every misclassified case with the model's reasoning
- CLI: `python -m src.evaluation.evaluator [--model M] [--threshold N]` to compare configurations

**Documentation**
- `README.md` rewritten for this project (setup with OpenAI, every command, outputs, structure)
- `docs/architecture.md` — data flow, SOLID/patterns, components, cost, limitations
- `docs/deployment.md` — configuration, Windows Task Scheduler / cron, Docker, troubleshooting

## Evaluation Results

| Metric | gpt-4.1-nano (threshold 6) |
|--------|----------------------------|
| Accuracy | **96.7 %** (29/30) |
| Precision | **100 %** (0 false positives) |
| Recall | **93.8 %** (15/16) |
| F1 | **0.968** |
| Accuracy easy / medium / hard | 100 % / 100 % / 75 % |
| Cost | 30 LLM calls, ~14.7k tokens in / 1.2k out |

The only miss is the hardest real case, **#13 "Publish fake stats, get cited in LLMs"**
(title only): expected 6, the model gave 2 — it read it as a misinformation story
rather than one about LLM behaviour. Both keyword traps ("AI" buzzword, "AI" =
artificial insemination) and every applied-AI borderline case were classified correctly.
The curriculum's target was 80 %+ accuracy.

Full report: `data/evaluation/evaluation_report.md`

## Testing

- **232 unit tests passing, 98 % coverage**, ruff clean; 8 live tests (network / LLM) opt-in
- Evaluator tested end-to-end with a fake LLM (TP/TN/FP/FN, LLM errors, thresholds, report, CLI)

## Project totals

- 3 sources, 4 agents (+ tool-using variant), 1 MCP server with 3 tools, 1 skill, evaluation framework
- ~3.2k lines of production code, ~2.9k lines of tests
- One command from news to newsletter: `python -m src.complete_pipeline`

## Review notes

No peer reviewers were available for this cohort checkpoint (logistics); self-reviewed
before merging into my fork's `main`.
