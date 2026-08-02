import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


def test_protocol_examples_match_schema() -> None:
    root = Path(__file__).parents[2]
    schema = json.loads((root / "protocol" / "agentdeck-v1.schema.json").read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())

    for example in (root / "protocol" / "examples").glob("*.json"):
        validator.validate(json.loads(example.read_text()))
