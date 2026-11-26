# ============================================================
#  STEP 3 -- test on MANY systems and measure the results
#  Needs: the simple workflow cell (8 rules) above it in the same notebook.
#  Part 1 is FREE (no key).  Part 2 uses Claude (run the step-1 Claude cell first).
# ============================================================
import csv
import json
import os
import random
from collections import Counter

# ---------- load the 260 systems (upload colab_systems.json when asked) ----------
FILE = "colab_systems.json"
if not os.path.exists(FILE):
    from google.colab import files
    files.upload()  # pick colab_systems.json from D:\clark-wilson-tool\demo
with open(FILE, encoding="utf-8") as f:
    systems = json.load(f)
print(f"{len(systems)} systems loaded "
      f"({sum(1 for s in systems if not s['expected_rules'])} compliant, "
      f"{sum(1 for s in systems if s['expected_rules'])} with known flaws)")


def from_json(m):
    """JSON model (like Claude's answer) -> the format our verifier uses."""
    return {
        "users": m["users"], "certifiers": m["certifiers"], "cdis": m["cdis"], "udis": m["udis"],
        "audit_log": m["audit_log"],
        "tps": {t["name"]: {"reads": t["reads"], "writes": t["writes"], "validates": t["validates"]}
                for t in m["tps"]},
        "ivps": {i["name"]: i["checks"] for i in m["ivps"]},
        "triples": [(t["user"], t["tp"], t["cdis"]) for t in m["triples"]],
        "sod": [(s["first"], s["second"]) for s in m["sod"]],
    }


def rules_found(model):
    return sorted({e[0] for e in check(model)})


# =====================================================================
#  PART 1 (free): does OUR verifier give the right diagnosis on every system?
# =====================================================================
wrong = [(s["id"], s["expected_rules"], rules_found(from_json(s["model"])))
         for s in systems if rules_found(from_json(s["model"])) != s["expected_rules"]]
print(f"\nPART 1 - verifier agrees with the labels on {len(systems) - len(wrong)}/{len(systems)} systems")
for item in wrong[:10]:
    print("   mismatch:", item)


# =====================================================================
#  PART 2: from the TEXT alone, does the LLM lead to the right problems?
# =====================================================================
RULE_IDS = ["REF", "C1", "C2", "C3", "C4", "C5", "E1", "E4"]


def evaluate(sample, extractor):
    rows, tp, fp, fn = [], Counter(), Counter(), Counter()
    for s in sample:
        expected = set(s["expected_rules"])
        try:
            found, error = set(rules_found(extractor(SYSTEM_PROMPT, s["description"]))), ""
        except Exception as exc:  # one bad answer must not stop the whole test
            found, error = set(), f"{type(exc).__name__}: {str(exc)[:80]}"
        for r in RULE_IDS:
            tp[r] += r in found and r in expected
            fp[r] += r in found and r not in expected
            fn[r] += r not in found and r in expected
        rows.append({"id": s["id"], "domain": s["domain"], "expected": " ".join(sorted(expected)),
                     "found": " ".join(sorted(found)), "match": found == expected, "error": error})
        mark = "OK  " if found == expected else ("ERR " if error else "MISS")
        print(f"{mark} {s['id']:<48} expected {sorted(expected)!s:<14} got {sorted(found)}")
    return rows, tp, fp, fn


def summary(rows, tp, fp, fn):
    n = len(rows)
    exact = sum(r["match"] for r in rows)
    print(f"\nExact match (same problems found): {exact}/{n} = {100 * exact / n:.0f}%")
    print(f"Errors (no usable answer): {sum(1 for r in rows if r['error'])}")
    print(f"\n{'rule':<6}{'precision':>10}{'recall':>9}{'F1':>7}{'support':>9}")
    for r in RULE_IDS:
        support = tp[r] + fn[r]
        if support == 0 and fp[r] == 0:
            continue
        p = tp[r] / (tp[r] + fp[r]) if tp[r] + fp[r] else 0.0
        rc = tp[r] / support if support else 0.0
        f1 = 2 * p * rc / (p + rc) if p + rc else 0.0
        print(f"{r:<6}{p:>10.2f}{rc:>9.2f}{f1:>7.2f}{support:>9}")
    t, f_p, f_n = sum(tp.values()), sum(fp.values()), sum(fn.values())
    p = t / (t + f_p) if t + f_p else 0.0
    rc = t / (t + f_n) if t + f_n else 0.0
    print(f"{'ALL':<6}{p:>10.2f}{rc:>9.2f}{(2 * p * rc / (p + rc) if p + rc else 0):>7.2f}{t + f_n:>9}")


def save_csv(rows, name="results.csv"):
    with open(name, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nsaved {name}")
    try:
        from google.colab import files
        files.download(name)
    except ImportError:
        pass


# ---------- run Part 2 ----------
N = 10  # start small: each system = 1 call to Claude. Then try 30, 50, 100...
sample = random.Random(42).sample(systems, N)  # same random sample every time (fair comparison)

if "real_llm_extract" in globals():
    print(f"\nPART 2 - Claude on {N} systems")
    results = evaluate(sample, real_llm_extract)
    summary(*results)
    save_csv(results[0])
else:
    print("\nPART 2 skipped: run the step-1 Claude cell first, then run this cell again.")
