# Soroka Insights

AI lab for [Soroka](https://apps.apple.com/app/id6802032903), a shared-expenses app for families.
Soroka itself is a closed product; this repo rebuilds its AI parts in the open on synthetic data and
measures every choice: extraction, retrieval, agents, evals, observability and fine-tuning.

## Status

| Week | Topic | State |
| --- | --- | --- |
| 1 | Python service: receipt extraction with structured output | done |
| 2 | Data and retrieval: pgvector, hybrid search, recall@k, MRR | next |
| 3-5 | One expense agent in LangGraph, Claude Agent SDK, Microsoft Agent Framework | planned |
| 6-7 | Evals: dataset, code metrics, LLM-as-judge with human agreement | golden set and code metrics done |
| 8 | Observability with Langfuse | planned |
| 9-10 | QLoRA fine-tune vs base model vs Claude | planned |
| 11 | AWS deploy with Bedrock | planned |

## Run it

```sh
uv sync
uv run pytest
```

Sign in with the [ant CLI](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)
and run the API on your machine:

```sh
ant auth login
uv run uvicorn soroka_insights.main:app --factory
```

Then, in a second terminal, send it a synthetic receipt:

```sh
uv run python examples/extract_receipt.py --seed 3
```

Docker cannot see the `ant` sign-in. To run in Docker instead, put `ANTHROPIC_API_KEY=...` in
`.env` (never commit it) and run `docker compose up -d --build api`.

The example renders a receipt image from a known `Receipt`, posts it to `/extract` and compares the
answer with the truth.

## Evals

`data/golden` holds real receipts with hand-checked labels. The runner sends each image case
to the extractor, compares merchant, date, total and currency with the label, and matches
line items by amount:

```sh
uv run python evals/run_golden.py --model claude-haiku-5-5 --effort low --tag my-change
```

Each run is saved in `evals/results/`. The prompt was grown one rule at a time, each rule
aimed at the failures of the run before it (Haiku 5.5, effort `low`, 23 image cases). All rows
are scored with the current scorer:

| Step | Merchant | Date | Total | Items | Errors |
| --- | --- | --- | --- | --- | --- |
| Baseline: three-sentence prompt | 14/22 | 20/22 | 18/23 | 157/160 | 0 |
| 1. Shop name, not the owning company | 20/22 | 21/22 | 18/23 | 158/160 | 0 |
| 2. Vouchers and handwritten corrections lower the total | 19/22 | 20/22 | 21/23 | 152/160 | 1 |
| 3. Day-first dates; today's date for a missing year | 19/22 | 21/22 | 21/23 | 154/160 | 1 |
| 4. Marketplace orders; merchant may be null | 21/22 | 22/22 | 21/23 | 158/160 | 0 |
| 5. Total may be null when none is printed | 21/22 | 22/22 | 23/23 | 158/160 | 0 |

The same prompt can differ by a case between runs: a rerun of step 4 matched 156 items, not
158. So a one-case change is noise until a rerun repeats it, and steps 2 and 3 were kept
because they fixed the cases they aimed at, not because every column went up.

Examples in the prompt must not come from the eval set. The first version of step 2 used this
set's own numbers, so it was rewritten with made-up ones and rerun before it counted.

## Design notes

- `POST /extract` checks the file by its bytes (PNG, JPEG, WebP), not by the client's
  `Content-Type`. A middleware stops reading the request body once it passes
  `SOROKA_MAX_IMAGE_BYTES` plus multipart overhead, so a huge upload never reaches the parser.
- The model returns a Pydantic `Receipt` through structured output. A refusal or an incomplete
  answer maps to 422, an image the API rejects to 422, a busy or unreachable API to 503, other
  API errors to 502. Every failure is logged with its cause.
- `/extract` has no authentication yet and every call costs API tokens. Compose publishes it on
  127.0.0.1 only; auth and rate limits come with the AWS deploy in week 11.
- The default model is Claude Haiku 5.5 at effort `low`. On seeds 1-10, Haiku 5.5 at `low` and
  Opus 5.5 at `low` and `medium` all matched every total and item. Haiku 5.5 lists at $0.10 / $0.50
  per million input / output tokens, Opus 5.5 at $4 / $20. Set `SOROKA_MODEL` and `SOROKA_EFFORT` to compare on harder receipts.
- Haiku has no server-side refusal fallback, so fallbacks are off by default. Set
  `SOROKA_FALLBACKS=true` with a model that supports them (Opus 5.5, Sonnet 5.5).
- Synthetic data is seeded: the same seed gives the same expenses and receipts, so eval
  results stay comparable between runs.

## License

MIT
