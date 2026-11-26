# ============================================================
#  STEP 4 -- compare 3 ways of prompting the LLM, on the SAME test
#     zero_shot : instructions only
#     few_shot  : instructions + 2 FIXED solved examples
#     rag       : instructions + the 2 MOST SIMILAR solved examples (retrieved automatically)
#  Needs, above in the same notebook: cell 1 (workflow, 8 rules), the Claude cell (step 1)
#  and the step-3 cell (systems, evaluate).
# ============================================================
import csv
import json
import math
import random
import re
from collections import Counter


def scenario_of(item):
    return item["id"].split("__")[0]  # "bank_branch__drop_audit_log" -> "bank_branch"


by_description = {s["description"]: s for s in systems}
examples_pool = [s for s in systems if not s["expected_rules"]]  # the 20 compliant scenarios

# ---------- RAG retriever: TF-IDF + cosine similarity, no library ----------
STOP = set("a an and are as at be by can every for from has in into is it its may must never no not "
           "of on or the their them they this to who with which but also each only".split())


def words(text):
    return [w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2 and w not in STOP]


df = Counter(w for s in examples_pool for w in set(words(s["description"])))
idf = {w: math.log((1 + len(examples_pool)) / (1 + c)) + 1 for w, c in df.items()}


def vector(text):
    v = {w: n * idf.get(w, 0.0) for w, n in Counter(words(text)).items()}
    norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {w: x / norm for w, x in v.items()}


pool_vectors = [vector(s["description"]) for s in examples_pool]


def similar(description, k, exclude):
    q = vector(description)
    ranked = sorted(range(len(examples_pool)),
                    key=lambda i: -sum(q.get(w, 0.0) * x for w, x in pool_vectors[i].items()))
    # never show the model the SAME system it is tested on (that would be cheating = data leakage)
    return [examples_pool[i] for i in ranked if scenario_of(examples_pool[i]) != exclude][:k]


FIXED = ["bank_branch", "smart_meter_billing", "hospital_ehr"]


def fixed_examples(k, exclude):
    return [e for name in FIXED if name != exclude
            for e in examples_pool if scenario_of(e) == name][:k]


def render(examples):
    return "".join(
        f"\n<example>\n<description>{e['description']}</description>\n"
        f"<model>{json.dumps(e['model'])}</model>\n</example>" for e in examples)


INSTRUCTION = ("Translate this system into a Clark-Wilson model EXACTLY as written. "
               "Keep its weaknesses, do not add any control the text does not mention.\n")
prompt_chars, prompt_calls = Counter(), Counter()


def build_prompt(method, description, k=2):
    exclude = scenario_of(by_description[description])
    if method == "zero_shot":
        shots = []
    elif method == "few_shot":
        shots = fixed_examples(k, exclude)
    elif method == "rag":
        shots = similar(description, k, exclude)
    else:
        raise ValueError(method)
    examples = f"\nSolved examples:{render(shots)}" if shots else ""
    return f"{INSTRUCTION}{VOCABULARY}{examples}\n\nSystem:\n{description}", shots


def make_extractor(method):
    def extractor(system_prompt, description):
        user, _ = build_prompt(method, description)
        prompt_chars[method] += len(user)
        prompt_calls[method] += 1
        return to_simple(ask_claude(user, MODEL_SCHEMA))
    return extractor


def scores(rows, tp, fp, fn):
    t, f_p, f_n = sum(tp.values()), sum(fp.values()), sum(fn.values())
    p = t / (t + f_p) if t + f_p else 0.0
    r = t / (t + f_n) if t + f_n else 0.0
    return {"exact_match": sum(x["match"] for x in rows) / len(rows), "precision": p, "recall": r,
            "f1": 2 * p * r / (p + r) if p + r else 0.0, "errors": sum(1 for x in rows if x["error"])}


def compare(sample, methods=("zero_shot", "few_shot", "rag")):
    table = {}
    for method in methods:
        print(f"\n================ {method} ================")
        table[method] = scores(*evaluate(sample, make_extractor(method)))
    print(f"\n{'method':<11}{'exact':>7}{'precision':>11}{'recall':>8}{'F1':>7}{'errors':>8}{'avg prompt':>12}")
    for method, s in table.items():
        avg = prompt_chars[method] // max(prompt_calls[method], 1)
        print(f"{method:<11}{s['exact_match']:>7.0%}{s['precision']:>11.2f}{s['recall']:>8.2f}"
              f"{s['f1']:>7.2f}{s['errors']:>8}{avg:>9} ch")
    with open("comparison.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["method", "exact_match", "precision", "recall", "f1", "errors", "avg_prompt_chars"])
        for method, s in table.items():
            writer.writerow([method, round(s["exact_match"], 3), round(s["precision"], 3), round(s["recall"], 3),
                             round(s["f1"], 3), s["errors"], prompt_chars[method] // max(prompt_calls[method], 1)])
    try:
        from google.colab import files
        files.download("comparison.csv")
    except ImportError:
        print("saved comparison.csv")
    return table


# ---------- see what the RAG retriever picks for one system (free) ----------
probe = by_description[systems[110]["description"]]
_, shots = build_prompt("rag", probe["description"])
print(f"For '{probe['id']}' the retriever picks: {[scenario_of(e) for e in shots]}")

# ---------- run the comparison (costs: N systems x 3 methods calls) ----------
N = 10
sample = random.Random(42).sample(systems, N)  # SAME sample as step 3 -> fair comparison
if "ask_claude" in globals():
    results_table = compare(sample)
else:
    print("Comparison skipped: run the step-1 Claude cell first.")
