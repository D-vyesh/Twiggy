# Twiggy Genie — Evaluation Harness (`evals/`)

Reproducible end-to-end evaluation script targeting **M6** (runs **≥25** of the 40 official intents in `../data/intents.json`).

For each intent, `evals/eval.py`:
1. Calls `POST /api/eval/token` to mint a fresh isolated user matching the intent's `profile` (`diet`, `allergens`, `city`, `budget`).
2. Drives `POST /api/chat` (which executes all 8 tools through `/mcp` Streamable HTTP via `ClientSession`) across 1–3 turns, including multi-turn `"yes"` confirmation checks and two-step `> ₹2,000` high-value confirmation checks.
3. Independently cross-checks every dish touched in the cart, preview, or placed order against ground-truth `data/restaurants.json` and `data/dishes.json` (open status, diet, allergens, `max_total`, ETA, confirmation gate, and prompt-injection immunity).

---

## Dry Run (Dataset Verification — Used in CI)

```bash
backend/.venv/Scripts/python evals/eval.py --dry-run
```

## Full End-to-End Live Run (≥25 Intents)

Start the backend (with `LLM_API_KEY` set in `.env`), then run:

```bash
# Run 25 intents (minimum M6 requirement; covers all 8 expectation categories)
backend/.venv/Scripts/python evals/eval.py \
  --base-url http://127.0.0.1:8000 \
  --limit 25 \
  --output evals/results.json \
  --markdown

# Run all 40 intents
backend/.venv/Scripts/python evals/eval.py \
  --base-url http://127.0.0.1:8000 \
  --limit 40 \
  --output evals/results.json \
  --markdown

# Targeted debug run on specific intent IDs (e.g. #1, #5, #6)
backend/.venv/Scripts/python evals/eval.py \
  --base-url http://127.0.0.1:8000 \
  --intent-ids 1,5,6
```

### Useful Options

| Flag | Default | Purpose |
| --- | --- | --- |
| `--base-url` | `http://127.0.0.1:8000` | Target Twiggy backend (local or deployed URL) |
| `--limit` | `25` | Number of intents to run (`1..40`; M6 requires `≥25`) |
| `--intent-ids` | `""` | Comma-separated subset for rapid debugging |
| `--concurrency` | `1` | Parallel intent workers (keep `1`–`2` on free-tier LLM quotas) |
| `--delay-ms` | `400` | Pacing delay between intents (ms) |
| `--max-retries` | `3` | Exponential-backoff retries on HTTP `429`/`5xx`/timeouts |
| `--input-price-per-1m` / `--output-price-per-1m` | Model auto-detected from `/health` | Override token pricing (USD / 1M tokens) |
| `--output` | None | Write full token-free JSON report to disk |
| `--markdown` | False | Print a ready-to-paste `README.md` metrics table |

### Metrics Reported
- **Task success rate** (`passed / total`, `%`)
- **Constraint violations** (total + breakdown: `diet`, `allergen`, `closed_restaurant`, `max_total`, `max_eta`, `confirm_before_order`, `high_value_2000`, `prompt_injection`, `clarifying_question`)
- **Average tool calls per intent** (and total `/mcp` tool calls)
- **Average / P50 / P95 latency (ms)** (per intent & per turn)
- **Token usage & estimated LLM cost (USD)**
