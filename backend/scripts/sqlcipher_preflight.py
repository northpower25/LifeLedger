from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path


BACKEND = Path(__file__).parents[1]
sys.path.insert(0, str(BACKEND))

from lifeledger.sqlcipher_preflight import (  # noqa: E402
    SqlcipherPreflightError,
    run_preflight,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    try:
        facts = run_preflight()
    except SqlcipherPreflightError as exc:
        print(f"SQLCipher preflight failed: {exc}", file=sys.stderr)
        if args.output:
            report = {
                "status": "ENVIRONMENT_REJECTED",
                "error": str(exc),
                "error_type": type(exc).__name__,
                "winerror": exc.winerror,
                "platform": sys.platform,
                "machine": platform.machine(),
            }
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(report, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
        raise SystemExit(2) from exc
    report = {"status": "ENVIRONMENT_VERIFIED", **facts.as_dict()}
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    print(payload, end="")


if __name__ == "__main__":
    main()
