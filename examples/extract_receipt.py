"""Render a synthetic receipt, send it to the running API, compare with the truth.

uv run uvicorn soroka_insights.main:app --factory   (or: docker compose up -d api)
uv run python examples/extract_receipt.py --seed 3
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
import uuid
from decimal import Decimal

from soroka_insights.synthetic import generate_receipt, render_receipt


def post_image(url: str, png: bytes) -> dict:
    boundary = uuid.uuid4().hex
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="r.png"\r\n'
            "Content-Type: image/png\r\n\r\n"
        ).encode()
        + png
        + f"\r\n--{boundary}--\r\n".encode()
    )
    request = urllib.request.Request(  # noqa: S310 - local URL from the CLI
        url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=3)
    parser.add_argument("--url", default="http://localhost:8000/extract")
    args = parser.parse_args()

    truth = generate_receipt(args.seed)
    try:
        got = post_image(args.url, render_receipt(truth))
    except urllib.error.HTTPError as error:
        sys.exit(f"API returned {error.code}: {error.read().decode()}")
    except TimeoutError:
        sys.exit("API did not answer within 120 seconds.")
    except urllib.error.URLError as error:
        sys.exit(f"API not reachable at {args.url}: {error.reason}. Is the API running?")

    expected = {(i.description, i.total) for i in truth.items}
    returned = {(i["description"], Decimal(i["total"])) for i in got["items"]}

    print(json.dumps(got, indent=2))
    got_total = Decimal(got["total"]) if got["total"] is not None else None
    print("total matches:", got_total == truth.total)
    print("items matched:", len(expected & returned), "of", len(expected))


if __name__ == "__main__":
    main()
