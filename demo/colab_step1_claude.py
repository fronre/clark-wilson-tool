# ============================================================
#  STEP 1 -- replace the FAKE LLM with the REAL one (Claude)
#  Run this cell AFTER the simple workflow cell (8 rules), in the same notebook.
#  Before: Colab left bar -> key icon "Secrets" -> add ANTHROPIC_API_KEY
#          and enable "Notebook access". (In a separate cell: !pip install -q anthropic)
# ============================================================
import json

import anthropic
from google.colab import userdata

client = anthropic.Anthropic(api_key=userdata.get("ANTHROPIC_API_KEY"))

LIST = {"type": "array", "items": {"type": "string"}}


def obj(props):
    return {"type": "object", "properties": props,
            "required": list(props), "additionalProperties": False}


# The exact shape Claude must answer with (Structured Outputs)
MODEL_SCHEMA = obj({
    "users": LIST, "certifiers": LIST, "cdis": LIST, "udis": LIST,
    "audit_log": {"anyOf": [{"type": "string"}, {"type": "null"}]},
    "tps": {"type": "array", "items": obj({
        "name": {"type": "string"}, "reads": LIST, "writes": LIST, "validates": {"type": "boolean"}})},
    "ivps": {"type": "array", "items": obj({"name": {"type": "string"}, "checks": LIST})},
    "triples": {"type": "array", "items": obj({
        "user": {"type": "string"}, "tp": {"type": "string"}, "cdis": LIST})},
    "sod": {"type": "array", "items": obj({"first": {"type": "string"}, "second": {"type": "string"}})},
})
REPAIR_SCHEMA = obj({"explanation": {"type": "string"}, "model": MODEL_SCHEMA})

VOCABULARY = """
users: every person, role or device that acts. certifiers: auditors who certify (they never execute).
cdis: protected data (records, ledgers, settings, logs). udis: untrusted input (forms, sensor readings).
audit_log: the CDI that records every change, or null if the text names none.
tps: procedures; list what each reads and writes; validates=true ONLY if the text says the input is checked.
ivps: procedures that check CDIs. triples: who may run which TP on which CDIs.
sod: pairs of TPs the same person must never hold. Use short snake_case names.
"""


def ask_claude(user_text, schema):
    response = client.beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=16000,
        system=SYSTEM_PROMPT,                      # the original prompt, unchanged
        messages=[{"role": "user", "content": user_text}],
        output_config={"effort": "medium",
                       "format": {"type": "json_schema", "schema": schema}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",                       # if Claude declines, a fallback model answers
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request")
    return json.loads(next(b.text for b in response.content if b.type == "text"))


def to_simple(m):
    """Claude's JSON -> the format our verifier (step_C) uses."""
    return {
        "users": m["users"], "certifiers": m["certifiers"], "cdis": m["cdis"], "udis": m["udis"],
        "audit_log": m["audit_log"],
        "tps": {t["name"]: {"reads": t["reads"], "writes": t["writes"], "validates": t["validates"]}
                for t in m["tps"]},
        "ivps": {i["name"]: i["checks"] for i in m["ivps"]},
        "triples": [(t["user"], t["tp"], t["cdis"]) for t in m["triples"]],
        "sod": [(s["first"], s["second"]) for s in m["sod"]],
    }


def to_json(model):
    """Our format -> JSON we can send back to Claude."""
    return {
        "users": model["users"], "certifiers": model["certifiers"],
        "cdis": model["cdis"], "udis": model["udis"], "audit_log": model["audit_log"],
        "tps": [{"name": n, **t} for n, t in model["tps"].items()],
        "ivps": [{"name": n, "checks": c} for n, c in model["ivps"].items()],
        "triples": [{"user": u, "tp": tp, "cdis": c} for u, tp, c in model["triples"]],
        "sod": [{"first": a, "second": b} for a, b in model["sod"]],
    }


def real_llm_extract(system_prompt, description):
    m = ask_claude(
        "Translate this system into a Clark-Wilson model EXACTLY as written. "
        "Keep its weaknesses, do not add any control the text does not mention.\n"
        f"{VOCABULARY}\nSystem:\n{description}",
        MODEL_SCHEMA)
    return to_simple(m)


def real_llm_repair(system_prompt, model, errors):
    answer = ask_claude(
        "Fix these Clark-Wilson violations with the smallest realistic change "
        "(keep existing users, data and procedures) and explain why each one is dangerous.\n"
        f"{VOCABULARY}\nModel: {json.dumps(to_json(model))}\nViolations: {errors}",
        REPAIR_SCHEMA)
    print("   Claude says:", answer["explanation"])
    return to_simple(answer["model"]), "proposed a repair"


# Plug the real LLM in: steps A, B, C, D, E stay exactly the same
fake_llm_extract = real_llm_extract
fake_llm_repair = real_llm_repair

# ================= RUN WITH YOUR OWN SYSTEM =================
path.clear()
description = step_A("""
A water treatment plant keeps tank levels, chlorine dosing settings and an event log.
IoT level sensors send readings that are stored directly in the tank levels.
Operators change the chlorine dosing. Engineers approve dosing changes,
but operators can also approve their own changes. A safety auditor certifies the procedures.
""")
model = step_B(description)
errors = step_C(model)
rounds = 0
while errors and rounds < MAX_ROUNDS:
    model = step_D(model, errors)
    errors = step_C(model)
    rounds += 1
step_E(model)

# Light test: with a real LLM the number of rounds can change, so we check the essentials
assert path[:3] == ["A", "B", "C"] and path[-1] == "E"
print("\nPath of the data:", " -> ".join(path))
print("Remaining errors:", errors or "none")
