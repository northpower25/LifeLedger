import json
from pathlib import Path

import yaml

from lifeledger.app import create_app

contract = create_app(":memory:").openapi()
destination = Path(__file__).resolve().parents[2] / "docs" / "implementation" / "openapi.json"
destination.write_text(
    json.dumps(contract, indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8",
)
yaml_destination = destination.with_suffix(".yaml")
yaml_destination.write_text(
    yaml.safe_dump(contract, sort_keys=False, allow_unicode=True),
    encoding="utf-8",
)
