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
| 6-7 | Evals: dataset, code metrics, LLM-as-judge with human agreement | planned |
| 8 | Observability with Langfuse | planned |
| 9-10 | QLoRA fine-tune vs base model vs Claude | planned |
| 11 | AWS deploy with Bedrock | planned |

## Run it

```sh
uv sync
uv run pytest
```

Create `.env` with your key (never commit it):

```sh
ANTHROPIC_API_KEY=...
SOROKA_MODEL=claude-opus-5-5
SOROKA_EFFORT=low
```

Then start the API and send it a synthetic receipt:

```sh
docker compose up -d --build api
uv run python examples/extract_receipt.py --seed 3
```

The example renders a receipt image from a known `Receipt`, posts it to `/extract` and compares the
answer with the truth.

## Design notes

- `POST /extract` checks the file by its bytes (PNG, JPEG, WebP), not by the client's
  `Content-Type`. A middleware stops reading the request body once it passes
  `SOROKA_MAX_IMAGE_BYTES` plus multipart overhead, so a huge upload never reaches the parser.
- The model returns a Pydantic `Receipt` through structured output. A refusal or an incomplete
  answer maps to 422, an image the API rejects to 422, a busy or unreachable API to 503, other
  API errors to 502. Every failure is logged with its cause.
- `/extract` has no authentication yet and every call costs API tokens. Compose publishes it on
  127.0.0.1 only; auth and rate limits come with the AWS deploy in week 11.
- Server-side refusal fallbacks are on by default; set `SOROKA_FALLBACKS=false` for a model
  that does not support them.
- Synthetic data is seeded: the same seed gives the same expenses and receipts, so eval
  results stay comparable between runs.

## License

MIT
