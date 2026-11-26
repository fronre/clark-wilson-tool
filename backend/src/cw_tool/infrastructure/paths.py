from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_SCENARIOS = REPO_ROOT / "dataset" / "scenarios"
DEFAULT_DATASET_OUT = REPO_ROOT / "dataset" / "build" / "examples.jsonl"
BACKEND_ENV_FILE = REPO_ROOT / "backend" / ".env"
