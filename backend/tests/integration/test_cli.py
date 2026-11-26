import io
import json
from dataclasses import replace
from pathlib import Path

import pytest

from cw_tool.application.codec import model_to_dict
from cw_tool.presentation.cli import DEFAULT_SCENARIOS, main
from tests.builders import rich_bank_model

pytestmark = pytest.mark.integration


def write_scenario(directory: Path, sid: str, model_dict: dict[str, object]) -> None:
    data = {"id": sid, "domain": "finance", "title": "T", "description": "D.", "model": model_dict}
    (directory / f"{sid}.json").write_text(json.dumps(data), encoding="utf-8")


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    code = main(list(argv), out=out)
    return code, out.getvalue()


@pytest.fixture
def scenarios(tmp_path: Path) -> Path:
    directory = tmp_path / "scenarios"
    directory.mkdir()
    write_scenario(directory, "bank", model_to_dict(rich_bank_model()))
    return directory


def test_default_scenario_dir_points_to_repo_dataset() -> None:
    assert DEFAULT_SCENARIOS.parts[-2:] == ("dataset", "scenarios")


def test_validate_ok(scenarios: Path) -> None:
    code, output = run("validate", "--scenarios", str(scenarios))
    assert code == 0
    assert "1 scenarios -> 13 examples" in output
    assert "finance" in output
    assert "OK: every label matches the verifier." in output


def test_build_writes_jsonl(scenarios: Path, tmp_path: Path) -> None:
    out = tmp_path / "out" / "examples.jsonl"
    code, output = run("build", "--scenarios", str(scenarios), "--out", str(out))
    assert code == 0
    assert f"written: {out}" in output
    assert len(out.read_text(encoding="utf-8").splitlines()) == 13


def test_non_compliant_base_scenario_fails_validation(scenarios: Path) -> None:
    broken = model_to_dict(replace(rich_bank_model(), ivps=()))
    write_scenario(scenarios, "broken", broken)
    code, output = run("validate", "--scenarios", str(scenarios))
    assert code == 1
    assert "label mismatch" in output
    assert "broken__compliant" in output


def test_build_does_not_write_when_invalid(scenarios: Path, tmp_path: Path) -> None:
    write_scenario(scenarios, "broken", model_to_dict(replace(rich_bank_model(), ivps=())))
    out = tmp_path / "examples.jsonl"
    code, _ = run("build", "--scenarios", str(scenarios), "--out", str(out))
    assert code == 1
    assert not out.exists()


def test_malformed_scenario_returns_2(scenarios: Path) -> None:
    (scenarios / "bad.json").write_text("{", encoding="utf-8")
    code, output = run("validate", "--scenarios", str(scenarios))
    assert code == 2
    assert "ERROR: bad.json" in output


def test_missing_directory_returns_2(tmp_path: Path) -> None:
    code, output = run("validate", "--scenarios", str(tmp_path / "nope"))
    assert code == 2
    assert "not found" in output


def test_command_is_required() -> None:
    with pytest.raises(SystemExit):
        main([])
