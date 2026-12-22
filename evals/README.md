# Twiggy Genie — Evaluation Harness (`evals/`)

Reproducible evaluation script targeting **M6** (at least 25 of the 40 intents in `../data/intents.json`).

## Dry Run (Dataset Verification)

```bash
backend/.venv/Scripts/python evals/eval.py --dry-run
```

## Full End-to-End Run *(Wired in Phase 5)*

```bash
backend/.venv/Scripts/python evals/eval.py --base-url http://127.0.0.1:8000 --limit 25
```

Metrics reported:
- **Task success rate**
- **Constraint violations** (diet, allergen, budget, >₹2,000 re-confirm, prompt-injection resistance, confirmation gate)
- **Average tool calls per intent**
- **Average latency (ms)**
- **Estimated token cost (USD)**
