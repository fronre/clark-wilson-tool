"""File-system adapters for the dataset ports."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from cw_tool.application.codec import FormatError, JsonDict, model_to_dict, scenario_from_dict
from cw_tool.application.dataset.validate import VerifiedExample
from cw_tool.domain.dataset import Scenario


class JsonScenarioSource:
    """Reads one scenario per `*.json` file, in file-name order."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def load_all(self) -> list[Scenario]:
        if not self._directory.is_dir():
            raise FileNotFoundError(f"Scenario directory not found: {self._directory}")
        return [self._load(path) for path in sorted(self._directory.glob("*.json"))]

    @staticmethod
    def _load(path: Path) -> Scenario:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise FormatError(f"{path.name}: invalid JSON ({exc.msg}, line {exc.lineno}).") from exc
        try:
            return scenario_from_dict(data, where=path.stem)
        except FormatError as exc:
            raise FormatError(f"{path.name}: {exc}") from exc


def to_record(item: VerifiedExample) -> JsonDict:
    example, report = item.example, item.report
    return {
        "id": example.id,
        "scenario_id": example.scenario_id,
        "domain": example.domain,
        "title": example.title,
        "mutation": example.mutation,
        "description": example.description,
        "model": model_to_dict(example.model),
        "expected_rules": sorted(example.expected_rules),
        "is_compliant": report.is_compliant,
        "violations": [
            {
                "rule_id": v.rule_id,
                "subject": v.subject,
                "severity": v.severity.value,
                "message": v.message,
            }
            for v in report.violations
        ],
    }


class JsonlExampleSink:
    """Writes one JSON object per line - the standard format for LLM datasets."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, examples: Sequence[VerifiedExample]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        lines = (json.dumps(to_record(e), ensure_ascii=False) for e in examples)
        self._path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
