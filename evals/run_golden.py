"""Run the extractor over data/golden and save the scores.

uv run python evals/run_golden.py --model claude-haiku-5-5 --effort low --tag baseline
"""

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import get_args

from anthropic import AsyncAnthropic

from soroka_insights.evals import load_cases, run_cases, summarize
from soroka_insights.extraction import ClaudeReceiptExtractor, Effort

ROOT = Path(__file__).resolve().parent.parent


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--effort", default="low", choices=get_args(Effort))
    parser.add_argument("--tag", required=True, help="what changed, used in the file name")
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        default=date(2026, 12, 28),
        help="the date the model is told; fixed so that results do not drift with the calendar",
    )
    args = parser.parse_args()

    out = ROOT / "evals" / "results" / f"{args.tag}-{args.model}-{args.effort}.json"
    if out.exists():
        sys.exit(f"{out.relative_to(ROOT)} exists: pick another --tag")

    extractor = ClaudeReceiptExtractor(
        AsyncAnthropic(), model=args.model, effort=args.effort, today=lambda: args.today
    )
    cases = load_cases(ROOT / "data" / "golden")
    scores = await run_cases(extractor, cases)
    summary = summarize(scores)

    labels = {case.name: case.label for case in cases}
    for s in scores:
        misses = [
            f"{name} {s.answer.get(name)!r} (want {labels[s.name][name]!r})"
            for name, ok in s.fields.items()
            if not ok
        ]
        items = f"{s.items_matched}/{s.items_expected} of {s.items_returned}"
        print(f"{s.name:32} {items:12} {s.error or '; '.join(misses) or 'ok'}")
    print()
    for name, tally in summary["fields"].items():
        print(f"{name:10} {tally['correct']}/{tally['scored']}")
    items = summary["items"]
    print(
        f"items      {items['matched']}/{items['expected']} matched, {items['returned']} returned"
    )
    print(f"errors     {summary['errors']}")

    out.parent.mkdir(exist_ok=True)
    config = {
        "model": args.model,
        "effort": args.effort,
        "tag": args.tag,
        "today": args.today.isoformat(),
    }
    record = {"config": config, "summary": summary, "cases": [asdict(s) for s in scores]}
    out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nsaved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
