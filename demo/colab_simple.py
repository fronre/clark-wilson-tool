# ============================================================
#  Clark-Wilson workflow -- SIMPLE version, ALL 8 RULES (one Colab cell)
#  A -> B -> C -> D -> back to C ... -> E
# ============================================================
import copy

path = []        # remembers every step the data went through
MAX_ROUNDS = 5   # the loop D -> C stops after 5 rounds at most

# The original prompt: never changes
SYSTEM_PROMPT = "You are a Clark-Wilson security expert. Return the model as JSON."


# ---------- A: receive the description ----------
def step_A(description):
    path.append("A")
    print("A  received the description")
    return description


# ---------- B: the LLM turns the text into a model ----------
def fake_llm_extract(system_prompt, description):
    # a real LLM (Claude) would read the text; here the answer is ready-made
    return {
        "users": ["receptionist", "heart_sensor", "doctor", "auditor"],
        "certifiers": ["auditor"],                       # they certify, they must NOT execute
        "cdis": ["patient_record", "prescription", "audit_log"],   # protected data
        "udis": ["admission_form", "heart_rate_reading"],          # untrusted input
        "audit_log": "audit_log",
        "tps": {                                          # procedures: what they read / write
            "register_patient": {"reads": ["admission_form"], "writes": ["patient_record", "audit_log"], "validates": True},
            "store_vitals": {"reads": ["heart_rate_reading"], "writes": ["patient_record", "audit_log"], "validates": False},
            "update_diagnosis": {"reads": ["patient_record"], "writes": ["patient_record", "audit_log"], "validates": False},
            "approve_prescription": {"reads": ["patient_record"], "writes": ["prescription"], "validates": False},
        },
        "ivps": {"check_records": ["patient_record", "audit_log"]},   # who checks which data
        "triples": [                                      # (user, TP, data it may touch)
            ("receptionist", "register_patient", ["patient_record", "audit_log"]),
            ("heart_sensor", "store_vitals", ["patient_record", "audit_log"]),
            ("doctor", "update_diagnosis", ["patient_record", "audit_log"]),
            ("doctor", "approve_prescription", ["prescription"]),
        ],
        "sod": [("update_diagnosis", "approve_prescription")],      # never the same person
    }


def step_B(description):
    path.append("B")
    model = fake_llm_extract(SYSTEM_PROMPT, description)
    print(f"B  LLM extracted: {len(model['users'])} users, {len(model['cdis'])} CDIs, "
          f"{len(model['udis'])} UDIs, {len(model['tps'])} TPs")
    return model


# ---------- C: the verifier -- 8 rules, each one a small function ----------
def tps_of(model, user):
    return {tp for u, tp, _ in model["triples"] if u == user}


def writers(model):
    return [name for name, tp in model["tps"].items() if set(tp["writes"]) & set(model["cdis"])]


def rule_REF(model):   # every name used must be declared
    known = set(model["cdis"]) | set(model["udis"])
    errors = [("REF", item, f"TP '{name}' uses undeclared data '{item}'")
              for name, tp in model["tps"].items() for item in tp["reads"] + tp["writes"] if item not in known]
    for user, tp, _ in model["triples"]:
        if user not in model["users"]:
            errors.append(("REF", user, f"unknown user '{user}' in a triple"))
        if tp not in model["tps"]:
            errors.append(("REF", tp, f"unknown TP '{tp}' in a triple"))
    return errors


def rule_C1(model):    # every CDI is checked by an IVP
    checked = {c for cdis in model["ivps"].values() for c in cdis}
    return [("C1", cdi, "nobody checks this data") for cdi in model["cdis"] if cdi not in checked]


def rule_C2(model):    # a triple only gives the data its TP really uses
    errors = []
    for user, tp, cdis in model["triples"]:
        if tp in model["tps"]:
            used = model["tps"][tp]["reads"] + model["tps"][tp]["writes"]
            errors += [("C2", tp, f"{user} gets '{c}' through {tp}, which never uses it") for c in cdis if c not in used]
    return errors


def rule_C3(model):    # separation of duty
    return [("C3", user, f"can do {tp1} AND {tp2} alone")
            for tp1, tp2 in model["sod"] for user in model["users"]
            if {tp1, tp2} <= tps_of(model, user)]


def rule_C4(model):    # every change goes to the audit log
    log = model["audit_log"]
    if not log:
        return [("C4", "audit_log", "data changes but there is no audit log")] if writers(model) else []
    return [("C4", name, "changes data without writing to the audit log")
            for name in writers(model) if log not in model["tps"][name]["writes"]]


def rule_C5(model):    # untrusted input must be validated
    return [("C5", name, "accepts untrusted input without checking it")
            for name, tp in model["tps"].items()
            if set(tp["reads"]) & set(model["udis"]) and not tp["validates"]]


def rule_E1(model):    # a TP that writes data must be allowed to someone
    granted = {tp for _, tp, _ in model["triples"]}
    return [("E1", name, "nobody is allowed to run it") for name in writers(model) if name not in granted]


def rule_E4(model):    # certifiers never execute
    return [("E4", user, "certifies procedures but can also run them")
            for user in model["certifiers"] if tps_of(model, user)]


RULES = [rule_REF, rule_C1, rule_C2, rule_C3, rule_C4, rule_C5, rule_E1, rule_E4]


def check(model):
    return [error for rule in RULES for error in rule(model)]


def step_C(model):
    path.append("C")
    errors = check(model)
    print(f"C  verifier found {len(errors)} error(s): {[e[0] for e in errors]}")
    return errors


# ---------- D: the LLM fixes ONE error per round ----------
def fake_llm_repair(system_prompt, model, errors):
    m = copy.deepcopy(model)
    rule, subject, _ = errors[0]
    if rule == "REF":       # drop the unknown reference
        for tp in m["tps"].values():
            tp["reads"] = [x for x in tp["reads"] if x != subject]
            tp["writes"] = [x for x in tp["writes"] if x != subject]
        m["triples"] = [t for t in m["triples"] if subject not in (t[0], t[1])]
    elif rule == "C1":      # add a check for that data
        m["ivps"]["check_" + subject] = [subject]
    elif rule == "C2":      # keep only the data each TP really uses
        m["triples"] = [(u, tp, [c for c in cdis if c in m["tps"][tp]["reads"] + m["tps"][tp]["writes"]])
                        for u, tp, cdis in m["triples"]]
    elif rule == "C3":      # give the second procedure to another person
        tp2 = next(b for a, b in m["sod"] if {a, b} <= tps_of(m, subject))
        new_user = "pharmacist" if "prescription" in tp2 else tp2 + "_officer"
        m["users"].append(new_user)
        m["triples"] = [(new_user if (u, tp) == (subject, tp2) else u, tp, cdis) for u, tp, cdis in m["triples"]]
    elif rule == "C4":      # make the TP write to the log (create the log if missing)
        log = m["audit_log"] or "audit_log"
        if log not in m["cdis"]:
            m["cdis"].append(log)
        m["audit_log"] = log
        for name in writers(m):
            if log not in m["tps"][name]["writes"]:
                m["tps"][name]["writes"].append(log)
                m["triples"] = [(u, tp, cdis + [log] if tp == name else cdis) for u, tp, cdis in m["triples"]]
    elif rule == "C5":      # validate the input
        m["tps"][subject]["validates"] = True
    elif rule == "E1":      # allow an operator to run it
        m["users"].append("operator")
        m["triples"].append(("operator", subject, [c for c in m["tps"][subject]["writes"] if c in m["cdis"]]))
    elif rule == "E4":      # remove every execution right of the certifier
        m["triples"] = [t for t in m["triples"] if t[0] != subject]
    return m, f"fixed {rule} on '{subject}'"


def step_D(model, errors):
    path.append("D")
    model, what = fake_llm_repair(SYSTEM_PROMPT, model, errors)
    print(f"D  LLM {what}   -> back to C")
    return model


# ---------- E: show the result to the user ----------
def step_E(model):
    path.append("E")
    print("\nE  RESULT")
    print("-" * 60)
    print(f"{'Users':<12}| {', '.join(model['users'])}")
    print(f"{'Certifiers':<12}| {', '.join(model['certifiers'])}")
    print(f"{'CDIs':<12}| {', '.join(model['cdis'])}   (audit log: {model['audit_log']})")
    print(f"{'UDIs':<12}| {', '.join(model['udis'])}")
    print(f"{'IVPs':<12}| {', '.join(model['ivps'])}")
    print("-" * 60)
    print(f"{'TP':<22}{'reads':<22}{'writes':<30}validates")
    for name, tp in model["tps"].items():
        print(f"{name:<22}{', '.join(tp['reads']):<22}{', '.join(tp['writes']):<30}{tp['validates']}")
    print("-" * 60)
    print("Who can run what:")
    for user, tp, cdis in model["triples"]:
        print(f"   {user:<14} -> {tp:<22} on {', '.join(cdis)}")


# ================= THE WORKFLOW (with the loop) =================
description = step_A("A smart clinic: a heart sensor stores readings directly, doctors write "
                     "diagnoses and also approve prescriptions, which are not logged...")
model = step_B(description)
errors = step_C(model)

rounds = 0
while errors and rounds < MAX_ROUNDS:   # the loop: D -> C -> D -> C ...
    model = step_D(model, errors)
    errors = step_C(model)
    rounds += 1

step_E(model)

# ================= LIGHT TESTS =================
# 1) the data went through the expected path and ended clean
assert path == ["A", "B", "C"] + ["D", "C"] * 4 + ["E"], path
assert errors == []

# 2) every one of the 8 rules really fires on a model broken on purpose
clean = model


def broken(change):
    m = copy.deepcopy(clean)
    change(m)
    return {e[0] for e in check(m)}


assert check(clean) == []
assert "REF" in broken(lambda m: m["tps"]["store_vitals"]["writes"].append("ghost"))
assert "C1" in broken(lambda m: m["ivps"].clear())
assert "C2" in broken(lambda m: m["triples"][0][2].append("prescription"))
assert "C3" in broken(lambda m: m["triples"].append(("doctor", "approve_prescription", ["prescription"])))
assert "C4" in broken(lambda m: m.update(audit_log=None))
assert "C5" in broken(lambda m: m["tps"]["store_vitals"].update(validates=False))
assert "E1" in broken(lambda m: m.update(triples=[t for t in m["triples"] if t[1] != "store_vitals"]))
assert "E4" in broken(lambda m: m["triples"].append(("auditor", "store_vitals", ["patient_record"])))

print("\nPath of the data:", " -> ".join(path))
print("ALL TESTS PASSED (workflow + 8 rules)")
