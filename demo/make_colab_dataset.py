"""Exports the labeled dataset (dataset/build/examples.jsonl) as ONE small file for Colab.

Each system keeps: id, domain, description (the LLM input), expected_rules (the truth)
and the gold model in the same JSON shape Claude answers with in the Colab cells.

    python make_colab_dataset.py        ->  demo/colab_systems.json
(If examples.jsonl is missing: cd backend && .venv\\Scripts\\python -m cw_tool.presentation.cli build)
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE.parent / "dataset" / "build" / "examples.jsonl"
OUT = HERE / "colab_systems.json"


def to_colab_model(m: dict) -> dict:
    """Backend model shape -> the shape used by the Colab cells (MODEL_SCHEMA)."""
    return {
        "users": m["users"], "certifiers": m["certifiers"],
        "cdis": m["cdis"], "udis": m["udis"], "audit_log": m["audit_log"],
        "tps": [{"name": t["name"], "reads": t["reads"], "writes": t["writes"],
                 "validates": t["validates_input"]} for t in m["tps"]],
        "ivps": m["ivps"],
        "triples": m["triples"],
        "sod": [{"first": s["first_tp"], "second": s["second_tp"]} for s in m["separation_of_duties"]],
    }


def main() -> None:
    systems = []
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        systems.append({
            "id": row["id"],
            "domain": row["domain"],
            "mutation": row["mutation"],
            "description": row["description"],
            "expected_rules": row["expected_rules"],
            "model": to_colab_model(row["model"]),
        })
    OUT.write_text(json.dumps(systems, ensure_ascii=False), encoding="utf-8")
    print(f"{len(systems)} systems -> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
