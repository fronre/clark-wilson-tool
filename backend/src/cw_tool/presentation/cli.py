"""Command-line entry point (composition root for dataset tooling).

python -m cw_tool.presentation.cli validate
python -m cw_tool.presentation.cli build --out ../dataset/build/examples.jsonl
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from cw_tool.application.codec import FormatError
from cw_tool.application.dataset.build import BuildDatasetUseCase
from cw_tool.application.dataset.mutations import default_mutations
from cw_tool.application.dataset.validate import DatasetValidation, ValidateDatasetUseCase
from cw_tool.application.verify_model import VerifyModelUseCase
from cw_tool.domain.rules import default_rules
from cw_tool.infrastructure.files import JsonlExampleSink, JsonScenarioSource
from cw_tool.infrastructure.paths import DEFAULT_DATASET_OUT, DEFAULT_SCENARIOS

DEFAULT_OUT = DEFAULT_DATASET_OUT


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cw-tool", description="Clark-Wilson dataset tools")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("validate", "check every scenario and generated label against the verifier"),
        ("build", "validate, then write the labeled dataset as JSONL"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--scenarios", type=Path, default=DEFAULT_SCENARIOS)
        if name == "build":
            cmd.add_argument("--out", type=Path, default=DEFAULT_OUT)
    return parser


def _print_summary(result: DatasetValidation, out: TextIO) -> None:
    scenarios = {v.example.scenario_id for v in result.verified}
    print(f"{len(scenarios)} scenarios -> {len(result.verified)} examples", file=out)
    print("examples per domain:", file=out)
    for domain, count in sorted(result.domain_counts().items()):
        print(f"  {domain:<24}{count}", file=out)
    print("examples per violated rule:", file=out)
    for rule, count in sorted(result.rule_counts().items()):
        print(f"  {rule:<24}{count}", file=out)


def main(argv: Sequence[str] | None = None, out: TextIO = sys.stdout) -> int:
    args = _parser().parse_args(argv)
    try:
        examples = BuildDatasetUseCase(
            JsonScenarioSource(args.scenarios), default_mutations()
        ).execute()
    except (FormatError, FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=out)
        return 2

    result = ValidateDatasetUseCase(VerifyModelUseCase(default_rules())).execute(examples)
    if not result.is_valid:
        print(f"ERROR: {len(result.mismatches)} label mismatch(es):", file=out)
        for mismatch in result.mismatches:
            print(f"  {mismatch}", file=out)
        return 1

    _print_summary(result, out)
    if args.command == "build":
        JsonlExampleSink(args.out).write(result.verified)
        print(f"written: {args.out}", file=out)
    else:
        print("OK: every label matches the verifier.", file=out)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
