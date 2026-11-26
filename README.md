# Clark–Wilson Modeling Tool

An intelligent, interactive tool for modeling systems and checking them against the
Clark–Wilson integrity model.

## Architecture (Clean Architecture)

```
backend/src/cw_tool/
  domain/          pure business rules — no framework imports (enforced by tests)
    model.py         immutable value objects (CDI, UDI, TP, IVP, triples…)
    violation.py
    rules/           Strategy pattern — one class per rule (REF, C1–C5, E1, E4)
  application/     use cases (VerifyModelUseCase — rules injected)
  presentation/api FastAPI: DTOs (Pydantic), mappers, DI providers, routes
  main.py          app factory / composition root

frontend/src/
  domain/          TS types + samples
  application/     ports (VerificationGateway), zod validation
  infrastructure/  HttpVerificationGateway (adapter)
  presentation/    React: context DI, useVerification hook, components
  main.tsx         composition root
```

| Rule | Meaning |
|------|---------|
| REF | every referenced name is declared |
| C1  | every CDI is checked by an IVP |
| C2  | triples only grant CDIs the TP actually uses |
| C3  | separation of duty between conflicting TPs |
| C4  | TPs writing CDIs append to the audit log |
| C5  | TPs reading UDIs validate input |
| E1  | every CDI-writing TP is granted to someone (warning) |
| E4  | certifiers cannot execute TPs |

## Run

```bash
cd backend
python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"
.venv/Scripts/python -m uvicorn cw_tool.main:app --reload --app-dir src   # http://localhost:8000/docs
```

```bash
cd frontend
npm install
npm run dev                                                              # http://localhost:5173
```

## Test

```bash
cd backend && .venv/Scripts/python -m pytest && .venv/Scripts/python -m ruff check src tests && .venv/Scripts/python -m mypy
```

```bash
cd frontend && npm run coverage && npm run typecheck
```

## Dataset

`dataset/scenarios/*.json` holds 20 hand-written, **compliant** systems (finance, healthcare,
IoT, government, education…), each with a natural-language description and its Clark–Wilson model.

`dataset/build/examples.jsonl` is **generated**: every scenario is passed through 12 mutation
operators (9 single flaws + 3 combined), each injecting a known violation. Every label is
cross-checked by the deterministic verifier before anything is written.

```bash
cd backend
.venv/Scripts/python -m cw_tool.presentation.cli validate   # check scenarios + labels
.venv/Scripts/python -m cw_tool.presentation.cli build      # write dataset/build/examples.jsonl
```

To add a scenario: drop a new JSON file in `dataset/scenarios/` and run the tests —
`tests/integration/test_dataset_quality.py` rejects it unless it is compliant, rich enough,
and mutable by every operator.

## AI analysis (LLM)

Pipeline (neuro-symbolic — the LLM never decides compliance, the verifier does):

```
description ──LLM──► model ──verifier──► violations ──LLM──► explanations + repaired model
                                             ▲                              │
                                             └──────── verify again ◄───────┘  (≤ 3 rounds)
```

- Few-shot examples are picked from `dataset/scenarios` by a TF-IDF retriever.
- Output is constrained with a strict JSON schema; malformed answers are sent back with the error (≤ 2 retries).
- Providers: Claude via the official Anthropic SDK (default `claude-opus-5-5`, structured outputs,
  server-side refusal fallback enabled), or a local model through Ollama.

| Variable | Values |
|---|---|
| `CW_LLM_PROVIDER` | `anthropic`, `ollama`, `none` (default) |
| `CW_LLM_MODEL` | model id (Anthropic default `claude-opus-5-5`; required for Ollama) |
| `CW_LLM_EFFORT` | `low` … `max` (Anthropic, default `high`) |
| `CW_OLLAMA_URL` | default `http://localhost:11434` |

PowerShell example:

```powershell
$env:CW_LLM_PROVIDER = "anthropic"
$env:ANTHROPIC_API_KEY = "<your key>"
.venv\Scripts\python -m uvicorn cw_tool.main:app --app-dir src --port 8000
```

Endpoints: `GET /api/v1/llm/status`, `POST /api/v1/models/analyze {"description": "..."}`.
