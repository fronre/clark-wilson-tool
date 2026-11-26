# %% [markdown]
# # CW-Guard — an LLM-Modulo workflow for Clark–Wilson integrity analysis
#
# **Project:** Development of an Intelligent Interactive Tool for Clark–Wilson Security Modeling (IoT & Cybersecurity, topic 05)
#
# This notebook is a complete, reproducible research workflow. It takes the natural-language description of a
# system, turns it into a Clark–Wilson model with a Large Language Model, **verifies it with deterministic rules**,
# explains and repairs the violations in a feedback loop, shows the result as tables and diagrams, and finally
# **evaluates the whole pipeline on 260 labelled systems** with standard metrics.
#
# ```
#  A  description ──►  B  LLM extraction (zero-shot / few-shot / RAG) ──►  C  deterministic verifier
#                                                                              │ violations
#                         E  tables + diagrams + report  ◄── no violations ────┤
#                                                                              ▼
#                                                            D  LLM explanation + repair (back-prompting)
#                                                                              │
#                                                                              └──► back to C  (≤ 3 rounds)
# ```
#
# ### Where each part comes from
#
# | Stage | Design decision | Grounded in |
# |---|---|---|
# | Model & rules | CDI / UDI / TP / IVP, certification rules C1–C5, enforcement rules E1–E4 | Clark & Wilson, IEEE S&P 1987 [1] |
# | Verifier | Integrity checked by **automated tools**, input filtering at the boundary (C5) | Shankar, Jaeger & Sailer, NDSS 2006 (CW-Lite) [3]; Ge, Polack & Laleau, CAiSE 2004 [2] |
# | NL → policy | Extract security policies from natural-language documents | Xiao et al., FSE 2012 (Text2Policy) [4]; Narouei et al., SACMAT 2017 [5] |
# | LLM extraction | Prompt-engineered LLM translation of NL specifications into formal policies | Lawal et al., IEEE TPS-ISA 2024 [6]; Vatsa, Patel & Eiers, 2025 [8] |
# | RAG examples | Retrieve similar solved examples before generating the policy | Jayasundara et al., RAGent 2024 [7]; Cheng et al., LACE (IoT) 2025 [9] |
# | Repair loop | The LLM proposes, an **external verifier decides** and back-prompts with the errors | Kambhampati et al., LLM-Modulo, ICML 2024 [11]; Madaan et al., Self-Refine, NeurIPS 2023 [10] |
# | Evaluation | Precision / recall / F1 against labelled policies | as in [4], [5], [7] |
#
# Full references are in the last section.
#
# > **ملخص بالعربية:** هذا الـ notebook يطبّق المشروع كاملاً بطريقة بحثية: من الوصف النصي، إلى نموذج Clark–Wilson بواسطة الـ LLM،
# > إلى التحقق بقواعد ثابتة، إلى الإصلاح في حلقة، إلى الجداول والمخططات، ثم **التقييم على 260 نظاماً** بمقاييس Precision / Recall / F1.
# > كل مرحلة مبنية على مقال علمي حقيقي (انظر الجدول أعلاه والمراجع في الأخير).
# > يشتغل مباشرة **بدون مفتاح** (MODE = "offline")، وللنتائج الحقيقية غيّر إلى `MODE = "claude"`.

# %% [markdown]
# ## 0 · Configuration
#
# * `MODE = "offline"` runs everything with a **simulated LLM** (no key, no cost). It exists to test the pipeline —
#   **its numbers are NOT research results.**
# * `MODE = "claude"` uses Claude through the official Anthropic SDK. Put your key in Colab → 🔑 *Secrets* as
#   `ANTHROPIC_API_KEY` (enable *Notebook access*).

# %%
MODE = "offline"                    # "offline" | "claude"
CLAUDE_MODEL = "claude-opus-5-5"
EFFORT = "medium"                   # low | medium | high | xhigh | max
MAX_ROUNDS = 3                      # repair loop: D -> C at most 3 times
MAX_FORMAT_RETRIES = 2              # re-ask when the JSON answer is malformed
K_EXAMPLES = 2                      # examples shown in few-shot / RAG prompts
SEED = 42
DATA_URL = "https://raw.githubusercontent.com/fronre/clark-wilson-tool/main/demo/colab_systems.json"
OUT_DIR = "cw_guard_outputs"

# %%
import copy
import difflib
import json
import os
import random
import re
import shutil
import time
import urllib.request
import zlib
from collections import Counter
from dataclasses import dataclass, field

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from IPython.display import Markdown, display
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

pd.set_option("display.max_colwidth", 120)
os.makedirs(OUT_DIR, exist_ok=True)
random.seed(SEED)
np.random.seed(SEED)
if MODE == "claude":
    print("Installing the Anthropic SDK…")
    os.system("pip install -q anthropic")
print("ready · mode =", MODE)

# %% [markdown]
# ## 1 · Dataset — 260 labelled systems
#
# 20 hand-written, **compliant** systems from 15 domains (finance, healthcare, IoT, government…), each passed through
# 12 *mutation operators* that inject a known Clark–Wilson flaw (9 single flaws + 3 combinations).
# Every label was cross-checked by the verifier when the dataset was built. Each record has the natural-language
# `description` (the LLM input), the gold `model`, and `expected_rules` (the ground truth).

# %%
def load_systems(url=DATA_URL, local="colab_systems.json"):
    if not os.path.exists(local):
        with urllib.request.urlopen(url, timeout=60) as response:
            open(local, "wb").write(response.read())
    with open(local, encoding="utf-8") as f:
        return json.load(f)


SYSTEMS = load_systems()


def scenario_of(system):
    return system["id"].split("__")[0]


dataset = pd.DataFrame({
    "id": [s["id"] for s in SYSTEMS],
    "scenario": [scenario_of(s) for s in SYSTEMS],
    "domain": [s["domain"] for s in SYSTEMS],
    "mutation": [s["mutation"] or "compliant" for s in SYSTEMS],
    "expected": [" ".join(s["expected_rules"]) or "—" for s in SYSTEMS],
    "words": [len(s["description"].split()) for s in SYSTEMS],
})
print(f"{len(dataset)} systems · {dataset.scenario.nunique()} scenarios · {dataset.domain.nunique()} domains · "
      f"{dataset.words.mean():.0f} words per description on average")

fig, axes = plt.subplots(1, 2, figsize=(13, 3.6))
dataset.domain.value_counts().plot.barh(ax=axes[0], color="#2b59c3", title="Systems per domain")
rule_counts = Counter(r for s in SYSTEMS for r in s["expected_rules"])
pd.Series(rule_counts).sort_index().plot.bar(ax=axes[1], color="#d92d20", title="Systems per violated rule (ground truth)")
axes[0].invert_yaxis()
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/dataset_overview.png", dpi=160)
plt.show()
display(dataset.sample(5, random_state=SEED))

# %% [markdown]
# ## 2 · The Clark–Wilson model and the verifier (stage C)
#
# Clark & Wilson [1] protect **integrity** with two principles — *well-formed transactions* and *separation of duty* —
# expressed as certification rules (C1–C5, checked when the system is designed) and enforcement rules (E1–E4, applied
# at run time). Following the CW-Lite line of work [3], our verifier checks the design **automatically**; the LLM never
# decides whether a system is compliant (LLM-Modulo principle [11]).
#
# | id | rule checked by the code | Clark–Wilson rule [1] |
# |---|---|---|
# | REF | every user / TP / data item used is declared | structural pre-condition |
# | C1 | every CDI is checked by at least one IVP | C1 — IVPs ensure CDIs are valid |
# | C2 | a triple only grants CDIs its TP actually reads or writes | C2 — TPs certified for specific CDIs |
# | C3 | no user holds two TPs declared in separation of duty | C3 — relations certified for separation of duty |
# | C4 | every CDI-writing TP appends to the audit log | C4 — TPs write to an append-only CDI |
# | C5 | every TP reading a UDI validates it | C5 — TPs accepting UDIs must validate them |
# | E1 | every CDI-writing TP is granted to someone (warning) | E1/E2 — only TPs, through triples, change CDIs |
# | E4 | certifiers never execute TPs | E4 — certifier cannot execute what it certifies |
#
# *E3 (user authentication) is a run-time property and is out of scope for design-time verification.*

# %%
MODEL_KEYS = ["users", "certifiers", "cdis", "udis", "audit_log", "tps", "ivps", "triples", "sod"]
RULE_IDS = ["REF", "C1", "C2", "C3", "C4", "C5", "E1", "E4"]


@dataclass(frozen=True)
class Violation:
    rule: str
    subject: str
    message: str
    severity: str = "error"


class ModelFormatError(ValueError):
    """The LLM answer does not have the shape of a Clark–Wilson model."""


def _names(value, where):
    if not isinstance(value, list) or not all(isinstance(x, str) and x for x in value):
        raise ModelFormatError(f"{where} must be a list of non-empty strings")


def validate_model(m):
    if not isinstance(m, dict):
        raise ModelFormatError("the model must be a JSON object")
    missing = [k for k in MODEL_KEYS if k not in m]
    if missing:
        raise ModelFormatError(f"missing keys {missing}")
    for key in ("users", "certifiers", "cdis", "udis"):
        _names(m[key], key)
    if m["audit_log"] is not None and not isinstance(m["audit_log"], str):
        raise ModelFormatError("audit_log must be a string or null")
    for i, t in enumerate(m["tps"]):
        if not isinstance(t, dict) or not isinstance(t.get("name"), str) or not isinstance(t.get("validates"), bool):
            raise ModelFormatError(f"tps[{i}] needs name (string) and validates (boolean)")
        _names(t.get("reads"), f"tps[{i}].reads")
        _names(t.get("writes"), f"tps[{i}].writes")
    for i, v in enumerate(m["ivps"]):
        if not isinstance(v, dict) or not isinstance(v.get("name"), str):
            raise ModelFormatError(f"ivps[{i}] needs a name")
        _names(v.get("checks"), f"ivps[{i}].checks")
    for i, t in enumerate(m["triples"]):
        if not isinstance(t, dict) or not isinstance(t.get("user"), str) or not isinstance(t.get("tp"), str):
            raise ModelFormatError(f"triples[{i}] needs user and tp")
        _names(t.get("cdis"), f"triples[{i}].cdis")
    for i, s in enumerate(m["sod"]):
        if not isinstance(s, dict) or not isinstance(s.get("first"), str) or not isinstance(s.get("second"), str):
            raise ModelFormatError(f"sod[{i}] needs first and second")
    return m


def _tps(m):
    return {t["name"]: t for t in m["tps"]}


def _runs(m, user):
    return {t["tp"] for t in m["triples"] if t["user"] == user}


def _writers(m):
    cdis = set(m["cdis"])
    return [t["name"] for t in m["tps"] if set(t["writes"]) & cdis]


def rule_REF(m):
    known, tps = set(m["cdis"]) | set(m["udis"]), _tps(m)
    out = [Violation("REF", x, f"TP '{t['name']}' uses undeclared data '{x}'")
           for t in m["tps"] for x in t["reads"] + t["writes"] if x not in known]
    for t in m["triples"]:
        if t["user"] not in m["users"]:
            out.append(Violation("REF", t["user"], f"triple uses undeclared user '{t['user']}'"))
        if t["tp"] not in tps:
            out.append(Violation("REF", t["tp"], f"triple uses undeclared TP '{t['tp']}'"))
    return out


def rule_C1(m):
    checked = {c for v in m["ivps"] for c in v["checks"]}
    return [Violation("C1", c, f"CDI '{c}' is not checked by any IVP") for c in m["cdis"] if c not in checked]


def rule_C2(m):
    tps, out = _tps(m), []
    for t in m["triples"]:
        if t["tp"] in tps:
            used = set(tps[t["tp"]]["reads"]) | set(tps[t["tp"]]["writes"])
            out += [Violation("C2", t["tp"], f"({t['user']}, {t['tp']}) grants '{c}', never used by the TP")
                    for c in t["cdis"] if c not in used]
    return out


def rule_C3(m):
    return [Violation("C3", u, f"'{u}' can run both '{s['first']}' and '{s['second']}'")
            for s in m["sod"] for u in m["users"] if {s["first"], s["second"]} <= _runs(m, u)]


def rule_C4(m):
    log = m["audit_log"]
    if not log:
        return [Violation("C4", "audit_log", "CDIs change but there is no audit log")] if _writers(m) else []
    return [Violation("C4", n, f"TP '{n}' changes CDIs without writing the audit log")
            for n in _writers(m) if log not in _tps(m)[n]["writes"]]


def rule_C5(m):
    udis = set(m["udis"])
    return [Violation("C5", t["name"], f"TP '{t['name']}' reads untrusted {sorted(set(t['reads']) & udis)} without validation")
            for t in m["tps"] if set(t["reads"]) & udis and not t["validates"]]


def rule_E1(m):
    granted = {t["tp"] for t in m["triples"]}
    return [Violation("E1", n, f"nobody is allowed to run '{n}'", "warning") for n in _writers(m) if n not in granted]


def rule_E4(m):
    return [Violation("E4", u, f"certifier '{u}' can also execute TPs") for u in m["certifiers"] if _runs(m, u)]


RULES = [rule_REF, rule_C1, rule_C2, rule_C3, rule_C4, rule_C5, rule_E1, rule_E4]


def verify(model):
    return [v for rule in RULES for v in rule(model)]


def rules_of(violations):
    return sorted({v.rule for v in violations})


# Sanity check (free): the verifier must reproduce the ground-truth label of every gold model.
agreement = sum(rules_of(verify(validate_model(s["model"]))) == s["expected_rules"] for s in SYSTEMS)
print(f"Verifier agrees with the ground truth on {agreement}/{len(SYSTEMS)} gold models")
assert agreement == len(SYSTEMS), "the verifier and the dataset disagree"

# %% [markdown]
# ## 3 · The LLM layer (stages B and D)
#
# The LLM is a *proposer* only. Two interchangeable implementations share one interface `complete(system, user, schema)`:
#
# * **`ClaudeLLM`** — Claude through the official Anthropic SDK with **structured outputs** (the answer must match a
#   JSON schema) and a server-side fallback when a request is declined.
# * **`SimulatedLLM`** — offline stand-in used to test the pipeline. It returns the gold model of a known dataset
#   system, deliberately corrupted with random noise (same noise for every strategy), and repairs violations with
#   simple rules. **Its scores are not results.**

# %%
LIST = {"type": "array", "items": {"type": "string"}}


def _obj(props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


MODEL_SCHEMA = _obj({
    "users": LIST, "certifiers": LIST, "cdis": LIST, "udis": LIST,
    "audit_log": {"anyOf": [{"type": "string"}, {"type": "null"}]},
    "tps": {"type": "array", "items": _obj({"name": {"type": "string"}, "reads": LIST, "writes": LIST,
                                             "validates": {"type": "boolean"}})},
    "ivps": {"type": "array", "items": _obj({"name": {"type": "string"}, "checks": LIST})},
    "triples": {"type": "array", "items": _obj({"user": {"type": "string"}, "tp": {"type": "string"}, "cdis": LIST})},
    "sod": {"type": "array", "items": _obj({"first": {"type": "string"}, "second": {"type": "string"}})},
})
REPAIR_SCHEMA = _obj({
    "explanations": {"type": "array", "items": _obj({"rule": {"type": "string"}, "explanation": {"type": "string"},
                                                     "fix": {"type": "string"}})},
    "model": MODEL_SCHEMA,
})

# The original prompt: constant for every call (it can be cached by the provider).
SYSTEM_PROMPT = """You are a security engineer specialised in the Clark-Wilson integrity model.
Vocabulary:
- users: every person, role, service or IoT device that acts on data.
- certifiers: auditors/officers who certify procedures; they must never execute TPs.
- cdis: constrained data items - protected data (records, ledgers, settings, logs).
- udis: unconstrained data items - untrusted input (forms, scans, sensor readings, submissions).
- audit_log: the append-only CDI that records changes, or null if the text names none.
- tps: transformation procedures with what they read and write; validates=true ONLY if the text says the
  input is validated/checked.
- ivps: integrity verification procedures and the CDIs they check.
- triples: (user, tp, cdis) - who may run which TP on which CDIs.
- sod: pairs of TPs that the same person must never hold.
Use short snake_case identifiers. Every name you use must be declared in the lists."""


def strip(text, tag):
    """Content of the LAST <tag>…</tag> (few-shot prompts contain example tags before the real one)."""
    return text.rsplit(f"<{tag}>", 1)[1].split(f"</{tag}>", 1)[0]


class LLMRefusal(RuntimeError):
    pass


class ClaudeLLM:
    def __init__(self, model=CLAUDE_MODEL, effort=EFFORT):
        import anthropic
        try:
            from google.colab import userdata
            key = userdata.get("ANTHROPIC_API_KEY")
        except ImportError:
            key = os.environ.get("ANTHROPIC_API_KEY")
        self.client = anthropic.Anthropic(api_key=key)
        self.model, self.effort, self.name = model, effort, f"anthropic:{model}"

    def complete(self, system, user, schema):
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise LLMRefusal("the model declined this request")
        text = next(b.text for b in response.content if b.type == "text")
        usage = {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}
        return json.loads(text), usage


def rule_based_fix(model, violation):
    """One plausible repair per rule (used by the simulated LLM)."""
    m, rule, subject = copy.deepcopy(model), violation["rule"], violation["subject"]
    tps = _tps(m)
    if rule == "REF":
        for t in m["tps"]:
            t["reads"] = [x for x in t["reads"] if x != subject]
            t["writes"] = [x for x in t["writes"] if x != subject]
        m["triples"] = [t for t in m["triples"] if subject not in (t["user"], t["tp"])]
    elif rule == "C1":
        m["ivps"].append({"name": f"check_{subject}", "checks": [subject]})
    elif rule == "C2":
        for t in m["triples"]:
            if t["tp"] in tps:
                t["cdis"] = [c for c in t["cdis"] if c in tps[t["tp"]]["reads"] + tps[t["tp"]]["writes"]]
    elif rule == "C3":
        second = next(s["second"] for s in m["sod"] if {s["first"], s["second"]} <= _runs(m, subject))
        new_user = f"{second}_officer"
        m["users"].append(new_user)
        for t in m["triples"]:
            if t["user"] == subject and t["tp"] == second:
                t["user"] = new_user
    elif rule == "C4":
        log = m["audit_log"] or "audit_log"
        if log not in m["cdis"]:
            m["cdis"].append(log)
            m["ivps"].append({"name": "review_audit_log", "checks": [log]})
        m["audit_log"] = log
        for name in _writers(m):
            if log not in _tps(m)[name]["writes"]:
                _tps(m)[name]["writes"].append(log)
                for t in m["triples"]:
                    if t["tp"] == name:
                        t["cdis"].append(log)
    elif rule == "C5":
        tps[subject]["validates"] = True
    elif rule == "E1":
        m["users"].append("operator")
        m["triples"].append({"user": "operator", "tp": subject,
                             "cdis": [c for c in tps[subject]["writes"] if c in m["cdis"]]})
    elif rule == "E4":
        m["triples"] = [t for t in m["triples"] if t["user"] != subject]
    return m


class SimulatedLLM:
    """Offline stand-in: gold answer + deterministic noise. For testing the pipeline only."""

    name = "simulated-llm (offline, NOT real results)"

    def __init__(self, systems, noise=0.15, seed=SEED):
        self.gold = {s["description"]: s["model"] for s in systems}
        self.noise, self.seed = noise, seed

    def complete(self, system, user, schema):
        usage = {"input_tokens": (len(system) + len(user)) // 4, "output_tokens": 0}
        if "<violations>" in user:  # repair: fix the first violation
            model = json.loads(strip(user, "model"))
            violations = json.loads(strip(user, "violations"))
            v = violations[0]
            answer = {"explanations": [{"rule": v["rule"], "explanation": f"Simulated: {v['message']}.",
                                        "fix": f"Simulated fix for {v['rule']} on '{v['subject']}'."}],
                      "model": rule_based_fix(model, v)}
        else:  # extraction
            description = strip(user, "system_description")
            if description not in self.gold:
                raise KeyError("offline mode only knows the 260 dataset systems — switch MODE to 'claude'")
            answer = copy.deepcopy(self.gold[description])
            rng = random.Random(zlib.crc32(description.encode()) + self.seed)
            for t in answer["tps"]:
                if rng.random() < self.noise:
                    t["validates"] = not t["validates"]
            if answer["ivps"] and rng.random() < self.noise:
                ivp = rng.choice(answer["ivps"])
                if len(ivp["checks"]) > 1:
                    ivp["checks"].pop()
        usage["output_tokens"] = len(json.dumps(answer)) // 4
        return answer, usage


LLM = ClaudeLLM() if MODE == "claude" else SimulatedLLM(SYSTEMS)
print("LLM:", LLM.name)

# %% [markdown]
# ## 4 · Prompting strategies (stage B)
#
# * **zero-shot** — instructions only (as in [8]).
# * **few-shot** — instructions + K fixed solved examples.
# * **RAG** — instructions + the K most similar solved examples, retrieved with TF-IDF cosine similarity (as in [7], [9]).
#
# To avoid **data leakage**, an example from the same scenario as the system under test is never shown.

# %%
EXAMPLE_POOL = [s for s in SYSTEMS if not s["expected_rules"]]   # the 20 compliant scenarios
FIXED_EXAMPLES = ["bank_branch", "smart_meter_billing", "hospital_ehr"]


class Retriever:
    def __init__(self, pool):
        self.pool = pool
        self.vectorizer = TfidfVectorizer(stop_words="english", sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform([p["description"] for p in pool])

    def similar(self, description, k, exclude):
        scores = cosine_similarity(self.vectorizer.transform([description]), self.matrix)[0]
        ranked = [self.pool[i] for i in np.argsort(-scores, kind="stable")]
        return [p for p in ranked if scenario_of(p) != exclude][:k]


RETRIEVER = Retriever(EXAMPLE_POOL)
EXTRACTION_INSTRUCTION = ("Translate the system below into a Clark-Wilson model EXACTLY as written. Keep its "
                          "weaknesses; never add a control (validation, IVP, logging, separation of duty) that the "
                          "text does not mention.")


def examples_for(description, strategy, k=K_EXAMPLES, exclude=None):
    if strategy == "zero_shot":
        return []
    if strategy == "few_shot":
        return [p for name in FIXED_EXAMPLES if name != exclude for p in EXAMPLE_POOL if scenario_of(p) == name][:k]
    if strategy == "rag":
        return RETRIEVER.similar(description, k, exclude)
    raise ValueError(strategy)


def extraction_prompt(description, examples):
    shots = "".join(f"\n<example>\n<system_description>{e['description']}</system_description>\n"
                    f"<model>{json.dumps(e['model'])}</model>\n</example>" for e in examples)
    shots = f"\nSolved examples:{shots}\n" if examples else ""
    return f"{EXTRACTION_INSTRUCTION}\n{shots}\nSystem to model:\n<system_description>{description}</system_description>"


def repair_prompt(description, model, violations):
    payload = [{"rule": v.rule, "subject": v.subject, "message": v.message} for v in violations]
    return ("The model below violates Clark-Wilson rules (found by a deterministic verifier). For each violation, "
            "explain in one sentence why it is dangerous for THIS system and how to fix it, then return the "
            "corrected model with the smallest realistic change (keep existing users, data and procedures).\n"
            f"<system_description>{description}</system_description>\n<model>{json.dumps(model)}</model>\n"
            f"<violations>{json.dumps(payload)}</violations>")


probe = SYSTEMS[110]
print(f"RAG examples for '{probe['id']}':",
      [scenario_of(e) for e in examples_for(probe["description"], "rag", exclude=scenario_of(probe))])

# %% [markdown]
# ## 5 · The pipeline: A → B → C → (D → C)* → E
#
# The verifier's errors are sent back to the LLM (*back-prompting*, [11]) — the LLM refines its own output with
# that feedback ([10]) until the verifier finds nothing or the round budget is spent. Malformed JSON answers are
# re-asked with the exact error.

# %%
@dataclass
class Analysis:
    description: str
    strategy: str
    examples: list
    extracted: dict | None = None
    initial: list = field(default_factory=list)
    final_model: dict | None = None
    final: list = field(default_factory=list)
    explanations: list = field(default_factory=list)
    rounds: list = field(default_factory=list)
    trace: list = field(default_factory=list)
    format_retries: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    error: str = ""

    @property
    def path(self):
        return " → ".join(step for step, _ in self.trace)


def _log(analysis, step, detail, quiet):
    analysis.trace.append((step, detail))
    if not quiet:
        print(f"  [{step}] {detail}")


def _ask(analysis, prompt, schema, check):
    request = prompt
    for attempt in range(MAX_FORMAT_RETRIES + 1):
        try:
            data, usage = LLM.complete(SYSTEM_PROMPT, request, schema)
            analysis.input_tokens += usage["input_tokens"]
            analysis.output_tokens += usage["output_tokens"]
            check(data)
            return data
        except (ModelFormatError, json.JSONDecodeError) as exc:
            analysis.format_retries += 1
            request = f"{prompt}\n\nYour previous answer was rejected: {exc}. Answer again with valid JSON."
    raise ModelFormatError(f"still invalid after {MAX_FORMAT_RETRIES} retries")


def _check_repair(data):
    if not isinstance(data, dict) or not isinstance(data.get("explanations"), list):
        raise ModelFormatError("repair answer needs an 'explanations' list")
    validate_model(data.get("model"))


def analyze(description, strategy="rag", exclude=None, repair=True, quiet=False):
    started = time.time()
    examples = examples_for(description, strategy, exclude=exclude)
    a = Analysis(description, strategy, [scenario_of(e) for e in examples])
    try:
        _log(a, "A", f"description received ({len(description.split())} words)", quiet)
        a.extracted = _ask(a, extraction_prompt(description, examples), MODEL_SCHEMA, validate_model)
        m = a.extracted
        _log(a, "B", f"{strategy}: {len(m['users'])} users · {len(m['cdis'])} CDIs · {len(m['udis'])} UDIs · "
                     f"{len(m['tps'])} TPs (examples: {a.examples or 'none'})", quiet)
        a.initial = verify(m)
        _log(a, "C", f"verifier: {rules_of(a.initial) or 'no violation'}", quiet)
        model, violations = m, a.initial
        while repair and violations and len(a.rounds) < MAX_ROUNDS:
            answer = _ask(a, repair_prompt(description, model, violations), REPAIR_SCHEMA, _check_repair)
            a.explanations += answer["explanations"]
            before, model = rules_of(violations), answer["model"]
            _log(a, "D", f"round {len(a.rounds) + 1}: repair proposed for {before}", quiet)
            violations = verify(model)
            a.rounds.append({"round": len(a.rounds) + 1, "before": before, "after": rules_of(violations)})
            _log(a, "C", f"verifier: {rules_of(violations) or 'no violation — compliant'}", quiet)
        a.final_model, a.final = model, violations
    except Exception as exc:  # one failed system must never stop an evaluation
        a.error = f"{type(exc).__name__}: {exc}"
        _log(a, "!", a.error, quiet)
    a.seconds = time.time() - started
    return a

# %% [markdown]
# ## 6 · Presentation (stage E): tables and diagrams

# %%
KIND_STYLE = {  # face colour, edge colour
    "user": ("#e8eefb", "#2b59c3"), "certifier": ("#f3ecfb", "#7a3fb4"), "tp": ("#2b59c3", "#2b59c3"),
    "cdi": ("#e5f4ea", "#1f7a3f"), "audit_log": ("#e5f4ea", "#1f7a3f"), "udi": ("#fdf3e2", "#9a5b00"),
    "ivp": ("#ffffff", "#5b6475"),
}
EDGE_STYLE = {"runs": ("#2b59c3", "solid"), "writes": ("#1f7a3f", "solid"), "input": ("#c07a10", "solid"),
              "checks": ("#5b6475", "dashed")}


def model_graph(m):
    g = nx.DiGraph()
    columns = [
        [(f"u:{u}", u, "certifier" if u in m["certifiers"] else "user") for u in m["users"]],
        [(f"t:{t['name']}", t["name"], "tp") for t in m["tps"]],
        [(f"d:{c}", c, "audit_log" if c == m["audit_log"] else "cdi") for c in m["cdis"]]
        + [(f"d:{u}", u, "udi") for u in m["udis"] if u not in m["cdis"]],
        [(f"i:{v['name']}", v["name"], "ivp") for v in m["ivps"]],
    ]
    rows = max(1, *(len(c) for c in columns))
    for x, column in enumerate(columns):
        top = (rows - len(column)) / 2
        for y, (node, name, kind) in enumerate(column):
            g.add_node(node, name=name, kind=kind, pos=(x * COLUMN_GAP, -(top + y)))
    for t in m["triples"]:
        if f"u:{t['user']}" in g and f"t:{t['tp']}" in g:
            g.add_edge(f"u:{t['user']}", f"t:{t['tp']}", kind="runs")
    for t in m["tps"]:
        for c in t["writes"]:
            if f"d:{c}" in g:
                g.add_edge(f"t:{t['name']}", f"d:{c}", kind="writes")
        for u in t["reads"]:
            if u in m["udis"] and f"d:{u}" in g:
                g.add_edge(f"d:{u}", f"t:{t['name']}", kind="input")
    for v in m["ivps"]:
        for c in v["checks"]:
            if f"d:{c}" in g:
                g.add_edge(f"i:{v['name']}", f"d:{c}", kind="checks")
    return g


COLUMN_GAP = 1.75   # horizontal distance between the 4 columns
HALF_BOX = 0.56     # half width of a node box, in data units


def draw_model(m, violations, title, ax):
    g, bad = model_graph(m), {v.subject: [] for v in violations}
    for v in violations:
        bad[v.subject].append(v.rule)
    pos = nx.get_node_attributes(g, "pos")
    for a, b, kind in g.edges(data="kind"):   # arrows go from box edge to box edge
        (xa, ya), (xb, yb) = pos[a], pos[b]
        start = (xa + HALF_BOX, ya) if xa < xb else (xa - HALF_BOX, ya)
        end = (xb - HALF_BOX, yb) if xa < xb else (xb + HALF_BOX, yb)
        color, style = EDGE_STYLE[kind]
        ax.annotate("", xy=end, xytext=start, zorder=1, arrowprops=dict(
            arrowstyle="-|>", color=color, lw=1.3, linestyle=style, shrinkA=0, shrinkB=0, mutation_scale=11,
            connectionstyle="arc3,rad=0.04"))
    for s in m["sod"]:
        a, b = f"t:{s['first']}", f"t:{s['second']}"
        if a in pos and b in pos:
            (xa, ya), (xb, yb) = pos[a], pos[b]
            ax.annotate("", xy=(xb - HALF_BOX, yb), xytext=(xa - HALF_BOX, ya), zorder=1, arrowprops=dict(
                arrowstyle="-", color="#d92d20", linestyle="--", lw=1.6, shrinkA=0, shrinkB=0,
                connectionstyle="arc3,rad=0.5"))
            ax.text(xa - HALF_BOX - 0.28, (ya + yb) / 2, "SoD", color="#d92d20", fontsize=7, fontweight="bold",
                    ha="center", va="center")
    for node, (x, y) in pos.items():
        name, kind = g.nodes[node]["name"], g.nodes[node]["kind"]
        face, edge = KIND_STYLE[kind]
        rules = bad.get(name, [])
        label = name if len(name) <= 22 else name[:20] + "…"
        if rules:
            label += f"\n⚠ {' '.join(sorted(set(rules)))}"
        ax.text(x, y, label, ha="center", va="center", fontsize=7.5, zorder=3,
                color="white" if kind == "tp" else "#1d2433", fontweight="bold" if rules else "normal",
                bbox=dict(boxstyle="round,pad=0.45", fc=face, ec="#d92d20" if rules else edge,
                          lw=2.6 if rules else 1.2, ls="--" if kind == "ivp" and not rules else "-"))
    top = max((y for _, y in pos.values()), default=0)
    for x, header in enumerate(["USERS", "PROCEDURES (TP)", "DATA (CDI / UDI)", "CHECKS (IVP)"]):
        ax.text(x * COLUMN_GAP, top + 0.75, header, ha="center", fontsize=8.5, fontweight="bold", color="#5b6475")
    ax.set_title(title, fontsize=11, fontweight="bold", pad=14)
    bottom = min((y for _, y in pos.values()), default=0)
    ax.set_xlim(-HALF_BOX - 0.7, 3 * COLUMN_GAP + HALF_BOX + 0.2)
    ax.set_ylim(bottom - 0.6, top + 1.05)
    ax.axis("off")


def show_before_after(a, file_name=None):
    height = 1.0 + 0.62 * max(len(a.extracted["users"]), len(a.extracted["tps"]),
                              len(a.extracted["cdis"]) + len(a.extracted["udis"]), 3)
    fig, axes = plt.subplots(1, 2, figsize=(17, height))
    draw_model(a.extracted, a.initial, f"Extracted model — violations: {rules_of(a.initial) or 'none'}", axes[0])
    draw_model(a.final_model, a.final, f"After repair — violations: {rules_of(a.final) or 'none'}", axes[1])
    legend = [plt.Line2D([0], [0], color=c, ls=s, label=k) for k, (c, s) in EDGE_STYLE.items()]
    legend.append(plt.Line2D([0], [0], color="#d92d20", ls="--", label="separation of duty"))
    fig.legend(handles=legend, loc="lower center", ncol=5, frameon=False)
    plt.tight_layout(rect=(0, 0.06, 1, 1))
    if file_name:
        plt.savefig(f"{OUT_DIR}/{file_name}", dpi=160)
    plt.show()


def model_tables(m, violations):
    rules = {}
    for v in violations:
        rules.setdefault(v.subject, set()).add(v.rule)
    status = lambda name: " ".join(sorted(rules.get(name, []))) or "ok"  # noqa: E731
    return {
        "Users": pd.DataFrame([(u, "certifier" if u in m["certifiers"] else "executes TPs", status(u)) for u in m["users"]],
                              columns=["user", "role", "status"]),
        "Data items": pd.DataFrame([(c, "CDI (audit log)" if c == m["audit_log"] else "CDI", status(c)) for c in m["cdis"]]
                                   + [(u, "UDI (untrusted)", status(u)) for u in m["udis"]],
                                   columns=["item", "type", "status"]),
        "Procedures (TP)": pd.DataFrame([(t["name"], ", ".join(t["reads"]), ", ".join(t["writes"]),
                                          "yes" if t["validates"] else "no", status(t["name"])) for t in m["tps"]],
                                        columns=["tp", "reads", "writes", "validates input", "status"]),
        "Checks (IVP)": pd.DataFrame([(v["name"], ", ".join(v["checks"])) for v in m["ivps"]], columns=["ivp", "checks"]),
        "Who may run what": pd.DataFrame([(t["user"], t["tp"], ", ".join(t["cdis"])) for t in m["triples"]],
                                         columns=["user", "tp", "on data"]),
    }


def show_tables(m, violations):
    highlight = lambda row: ["background-color:#fdecea" if row.get("status", "ok") != "ok" else "" for _ in row]  # noqa: E731
    for title, table in model_tables(m, violations).items():
        display(Markdown(f"**{title}**"))
        display(table.style.apply(highlight, axis=1) if "status" in table else table)

# %% [markdown]
# ## 7 · Demo on one system
#
# Change `DEMO_ID` to any id of the dataset (offline mode), or — with `MODE = "claude"` — set `MY_DESCRIPTION` to
# describe your own system in English.

# %%
DEMO_ID = "cold_chain__remove_ivp_coverage+violate_separation_of_duty"   # an IoT system with 2 flaws (C1 + C3)
MY_DESCRIPTION = None   # e.g. "A water treatment plant keeps tank levels ... " (claude mode)

demo_system = next(s for s in SYSTEMS if s["id"] == DEMO_ID)
description = MY_DESCRIPTION or demo_system["description"]
print(description, "\n")
demo = analyze(description, strategy="rag", exclude=None if MY_DESCRIPTION else scenario_of(demo_system))
print("\npath of the data:", demo.path)
if not MY_DESCRIPTION:
    print("ground truth:", demo_system["expected_rules"], "· found:", rules_of(demo.initial))

# %%
if demo.extracted:
    show_before_after(demo, "demo_before_after.png")
    display(Markdown("### Violations found by the verifier"))
    display(pd.DataFrame([vars(v) for v in demo.initial]) if demo.initial else Markdown("*none*"))
    display(Markdown("### Explanations and fixes proposed by the LLM"))
    display(pd.DataFrame(demo.explanations) if demo.explanations else Markdown("*none*"))
    display(Markdown("### Repaired model — tables"))
    show_tables(demo.final_model, demo.final)

# %% [markdown]
# ## 8 · Evaluation
#
# Two families of metrics, following the evaluation practice of [4], [5], [7]:
#
# * **Security diagnosis** — does the extracted model lead to the same Clark–Wilson violations as the ground truth?
#   Exact match, and micro precision / recall / F1 over rule labels (also per rule).
# * **Extraction quality** — fuzzy F1 between extracted and gold element names (users, CDIs, UDIs, TPs);
#   a name matches when its similarity ratio is ≥ 0.8 (names chosen by the LLM may differ slightly).
# * **Pipeline** — JSON validity without retry, repair success (no violation left), rounds, tokens, latency.
#
# The sample is **stratified by mutation type** (`PER_TYPE` systems of each of the 13 types) with a fixed seed, so every
# strategy is tested on exactly the same systems.

# %%
def _norm(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def fuzzy_f1(predicted, gold, threshold=0.8):
    predicted, gold = [_norm(x) for x in predicted], [_norm(x) for x in gold]
    if not predicted and not gold:
        return 1.0
    unmatched, hits = list(gold), 0
    for p in predicted:
        best = max(unmatched, key=lambda g: difflib.SequenceMatcher(None, p, g).ratio(), default=None)
        if best is not None and difflib.SequenceMatcher(None, p, best).ratio() >= threshold:
            hits += 1
            unmatched.remove(best)
    precision = hits / len(predicted) if predicted else 0.0
    recall = hits / len(gold) if gold else 0.0
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def element_f1(extracted, gold):
    parts = {
        "users": (extracted["users"], gold["users"]), "cdis": (extracted["cdis"], gold["cdis"]),
        "udis": (extracted["udis"], gold["udis"]),
        "tps": ([t["name"] for t in extracted["tps"]], [t["name"] for t in gold["tps"]]),
    }
    return {k: fuzzy_f1(p, g) for k, (p, g) in parts.items()}


def stratified_sample(per_type, seed=SEED):
    rng, by_type = random.Random(seed), {}
    for s in SYSTEMS:
        by_type.setdefault(s["mutation"] or "compliant", []).append(s)
    return [x for _, group in sorted(by_type.items()) for x in rng.sample(group, min(per_type, len(group)))]


def evaluate(sample, strategy, repair=True):
    rows = []
    for s in sample:
        a = analyze(s["description"], strategy, exclude=scenario_of(s), repair=repair, quiet=True)
        found, expected = set(rules_of(a.initial)), set(s["expected_rules"])
        elements = element_f1(a.extracted, s["model"]) if a.extracted else dict.fromkeys(["users", "cdis", "udis", "tps"], 0.0)
        rows.append({
            "id": s["id"], "mutation": s["mutation"] or "compliant", "strategy": strategy,
            "expected": " ".join(sorted(expected)), "found": " ".join(sorted(found)),
            "exact": a.extracted is not None and found == expected,
            "tp": len(found & expected), "fp": len(found - expected), "fn": len(expected - found),
            **{f"f1_{k}": v for k, v in elements.items()},
            "valid_first_try": a.extracted is not None and a.format_retries == 0,
            "repaired": a.final_model is not None and not a.final, "rounds": len(a.rounds),
            "input_tokens": a.input_tokens, "output_tokens": a.output_tokens, "seconds": round(a.seconds, 2),
            "error": a.error,
            **{f"exp_{r}": r in expected for r in RULE_IDS}, **{f"got_{r}": r in found for r in RULE_IDS},
        })
        print(f"{'✓' if rows[-1]['exact'] else '✗'} {strategy:<9} {s['id']:<58} expected {sorted(expected)} found {sorted(found)}")
    return pd.DataFrame(rows)


def summarize(df):
    tp, fp, fn = df.tp.sum(), df.fp.sum(), df.fn.sum()
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {
        "systems": len(df), "exact_match": df.exact.mean(), "precision": p, "recall": r,
        "f1": 2 * p * r / (p + r) if p + r else 0.0,
        "element_f1": df[["f1_users", "f1_cdis", "f1_udis", "f1_tps"]].mean(axis=1).mean(),
        "valid_json_first_try": df.valid_first_try.mean(), "repair_success": df.repaired.mean(),
        "avg_rounds": df.rounds.mean(), "avg_tokens": (df.input_tokens + df.output_tokens).mean(),
        "avg_seconds": df.seconds.mean(), "errors": (df.error != "").sum(),
    }


def per_rule(df):
    out = {}
    for rule in RULE_IDS:
        tp = (df[f"exp_{rule}"] & df[f"got_{rule}"]).sum()
        fp = (~df[f"exp_{rule}"] & df[f"got_{rule}"]).sum()
        fn = (df[f"exp_{rule}"] & ~df[f"got_{rule}"]).sum()
        p = tp / (tp + fp) if tp + fp else np.nan
        r = tp / (tp + fn) if tp + fn else np.nan
        out[rule] = {"precision": p, "recall": r,
                     "f1": 2 * p * r / (p + r) if p + r and not np.isnan(p + r) else (0.0 if tp + fp + fn else np.nan),
                     "support": tp + fn}
    return pd.DataFrame(out).T

# %% [markdown]
# ### 8.1 · Run the comparison
#
# Cost in `claude` mode ≈ `PER_TYPE × 13 systems × 3 strategies × (1 extraction + up to 3 repairs)` calls.
# Start with `PER_TYPE = 1` (≈ 39 extractions). Results are written to `cw_guard_outputs/`.

# %%
PER_TYPE = 1 if MODE == "claude" else 3
STRATEGIES = ["zero_shot", "few_shot", "rag"]
RUN_EVALUATION = True

sample = stratified_sample(PER_TYPE)
print(f"{len(sample)} systems × {len(STRATEGIES)} strategies = {len(sample) * len(STRATEGIES)} extractions")
if MODE != "claude":
    display(Markdown("> ⚠️ **Offline mode: the numbers below come from the simulated LLM. They test the pipeline and "
                     "the metrics — they are NOT research results.** Set `MODE = \"claude\"` for real results."))
results = pd.concat([evaluate(sample, s) for s in STRATEGIES]) if RUN_EVALUATION else pd.DataFrame()

# %%
if not results.empty:
    summary = pd.DataFrame({s: summarize(results[results.strategy == s]) for s in STRATEGIES}).T
    display(Markdown(f"### Summary — LLM: `{LLM.name}`"))
    display(summary.style.format({c: "{:.1%}" for c in ["exact_match", "precision", "recall", "f1", "element_f1",
                                                        "valid_json_first_try", "repair_success"]}
                                 | {"avg_rounds": "{:.2f}", "avg_tokens": "{:.0f}", "avg_seconds": "{:.2f}"}))
    rule_f1 = pd.DataFrame({s: per_rule(results[results.strategy == s])["f1"] for s in STRATEGIES}).T

    fig, axes = plt.subplots(1, 2, figsize=(15, 4.2))
    summary[["exact_match", "f1", "element_f1", "repair_success"]].plot.bar(ax=axes[0], rot=0, colormap="viridis")
    axes[0].set_ylim(0, 1.05)
    axes[0].set_title("Strategies compared" + (" (SIMULATED)" if MODE != "claude" else ""))
    axes[0].legend(loc="lower right", fontsize=8)
    im = axes[1].imshow(rule_f1.values.astype(float), cmap="RdYlGn", vmin=0, vmax=1, aspect="auto")
    axes[1].set_xticks(range(len(RULE_IDS)), RULE_IDS)
    axes[1].set_yticks(range(len(STRATEGIES)), STRATEGIES)
    for i in range(len(STRATEGIES)):
        for j in range(len(RULE_IDS)):
            value = rule_f1.values[i, j]
            axes[1].text(j, i, "—" if np.isnan(value) else f"{value:.2f}", ha="center", va="center", fontsize=8)
    axes[1].set_title("F1 per Clark–Wilson rule")
    fig.colorbar(im, ax=axes[1], fraction=0.03)
    plt.tight_layout()
    plt.savefig(f"{OUT_DIR}/strategy_comparison.png", dpi=160)
    plt.show()

# %% [markdown]
# ### 8.2 · Ablation: does the repair loop matter?
#
# Same systems, best strategy by F1, with and without stage D. Detection metrics are identical by construction
# (repair happens after detection); what changes is the share of systems that end **compliant**.

# %%
if not results.empty:
    best = summary.f1.astype(float).idxmax()
    no_repair = evaluate(sample, best, repair=False)
    ablation = pd.DataFrame({
        f"{best} + repair loop": summarize(results[results.strategy == best]),
        f"{best} without repair": summarize(no_repair),
    }).T[["systems", "f1", "repair_success", "avg_rounds", "avg_tokens"]]
    ablation = ablation.rename(columns={"repair_success": "ends_compliant"})
    display(ablation)

# %% [markdown]
# ### 8.3 · Error analysis — where does the pipeline fail?

# %%
if not results.empty:
    misses = results[~results.exact][["strategy", "id", "expected", "found", "error"]]
    display(Markdown(f"**{len(misses)} misses out of {len(results)} runs**"))
    display(misses.head(20))
    by_type = results.groupby(["mutation", "strategy"]).exact.mean().unstack()
    display(Markdown("**Exact match by mutation type**"))
    display(by_type.style.format("{:.0%}").background_gradient(cmap="RdYlGn", vmin=0, vmax=1))

# %% [markdown]
# ## 9 · Export

# %%
if not results.empty:
    results.to_csv(f"{OUT_DIR}/results_per_system.csv", index=False)
    summary.to_csv(f"{OUT_DIR}/summary_by_strategy.csv")
    rule_f1.to_csv(f"{OUT_DIR}/f1_per_rule.csv")
    ablation.to_csv(f"{OUT_DIR}/ablation_repair.csv")
    json.dump({"mode": MODE, "llm": LLM.name, "model": CLAUDE_MODEL if MODE == "claude" else None, "effort": EFFORT,
               "seed": SEED, "per_type": PER_TYPE, "k_examples": K_EXAMPLES, "max_rounds": MAX_ROUNDS,
               "systems": len(sample)}, open(f"{OUT_DIR}/run_config.json", "w"), indent=2)
archive = shutil.make_archive("cw_guard_outputs", "zip", OUT_DIR)
print("saved:", sorted(os.listdir(OUT_DIR)))
try:
    from google.colab import files
    files.download(archive)
except ImportError:
    print("archive:", archive)

# %% [markdown]
# ## 10 · Threats to validity
#
# * **Synthetic flaws.** Violations are injected by mutation operators; real documents contain subtler, ambiguous wording.
# * **English only, short texts** (≈ 80–120 words). Long requirement documents (as in [4], [5]) are not covered.
# * **REF is structural.** An undeclared name rarely survives an LLM that declares everything it reads, so REF is
#   expected to be under-detected from text alone.
# * **Name matching.** Element F1 uses fuzzy string matching (ratio ≥ 0.8); synonyms with different words are missed.
# * **Run-time rules.** E2/E3 are enforcement properties; this workflow verifies the *design*, not a running system (cf. [3]).
# * **Offline mode** uses a simulated LLM: its numbers validate the code, never the approach.
#
# ## 11 · References
#
# 1. D. D. Clark and D. R. Wilson, “A Comparison of Commercial and Military Computer Security Policies,” *IEEE Symposium on Security and Privacy*, 1987, pp. 184–194. doi:10.1109/SP.1987.10001
# 2. X. Ge, F. Polack and R. Laleau, “Secure Databases: An Analysis of Clark-Wilson Model in a Database Environment,” *CAiSE 2004*, LNCS 3084, Springer, pp. 234–247. doi:10.1007/978-3-540-25975-6_18
# 3. U. Shankar, T. Jaeger and R. Sailer, “Toward Automated Information-Flow Integrity Verification for Security-Critical Applications,” *NDSS 2006*, pp. 267–280.
# 4. X. Xiao, A. Paradkar, S. Thummalapenta and T. Xie, “Automated Extraction of Security Policies from Natural-Language Software Documents,” *ACM SIGSOFT FSE 2012*.
# 5. M. Narouei, H. Khanpour, H. Takabi, N. Parde and R. Nielsen, “Towards a Top-down Policy Engineering Framework for Attribute-based Access Control,” *ACM SACMAT 2017*. doi:10.1145/3078861.3078874
# 6. S. Lawal, X. Zhao, A. Rios, R. Krishnan and D. Ferraiolo, “Translating Natural Language Specifications into Access Control Policies by Leveraging Large Language Models,” *IEEE TPS-ISA 2024*.
# 7. S. H. Jayasundara, N. A. G. Arachchilage and G. Russello, “RAGent: Retrieval-based Access Control Policy Generation,” arXiv:2409.07489, 2024.
# 8. Vatsa, Patel and Eiers, “Synthesizing Access Control Policies using Large Language Models,” arXiv:2503.11573, 2025.
# 9. Y. Cheng, M. Xu, Y. Zhang, K. Li, H. Wu, Y. Zhang, S. Guo, W. Qiu, D. Yu and X. Cheng, “‘Say What You Mean’: Natural Language Access Control with Large Language Models for Internet of Things,” arXiv:2505.23835, 2025.
# 10. A. Madaan et al., “Self-Refine: Iterative Refinement with Self-Feedback,” *NeurIPS 2023*. arXiv:2303.17651
# 11. S. Kambhampati et al., “Position: LLMs Can't Plan, But Can Help Planning in LLM-Modulo Frameworks,” *ICML 2024*, PMLR 235. arXiv:2402.01817
#
# Background reading: NIST Special Publication 500-160 (1989), the workshop report that collected responses to the
# Clark–Wilson model and reproduces the original paper — https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication500-160.pdf
