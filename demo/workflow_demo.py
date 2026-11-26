#!/usr/bin/env python3
"""
Clark-Wilson workflow demo -- ZERO dependencies (Python standard library only).

How the data travels (and comes back):

    A  receive_description   the user's text about their system
    B  extract_model         LLM: text  ->  model (users, CDIs, UDIs, TPs, IVPs, triples...)
    C  verify                deterministic rules  ->  list of violations
    D  repair                LLM: explain + fix the violations  --------+
       back to C  <-------------------------------------------------------+   (loop, max 3 rounds)
    E  present               tables in the console + an HTML report with diagrams

The SYSTEM_PROMPT never changes: it is the "original prompt" every LLM call starts from.
The LLM here is an offline fake with the SAME interface as the real one
(complete(system, user) -> JSON text), so the demo runs anywhere with no key and no internet.
In the real app the same loop lives in backend/src/cw_tool/application/llm/analyze.py.

Run:   python workflow_demo.py             (writes workflow_report.html and opens it)
       python workflow_demo.py --no-open
Test:  python -m unittest test_workflow_demo.py -v
"""

from __future__ import annotations

import argparse
import copy
import html
import json
import sys
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

Model = dict[str, Any]
Violation = dict[str, str]

MAX_ROUNDS = 3
MODEL_KEYS = (
    "users", "certifiers", "cdis", "udis", "tps",
    "ivps", "triples", "separation_of_duties", "audit_log",
)

# The original prompt: identical for every call (extraction and every repair round).
SYSTEM_PROMPT = (
    "You are a security engineer specialised in the Clark-Wilson integrity model. "
    "users = roles or devices; certifiers = auditors (never execute); CDIs = protected data; "
    "UDIs = untrusted input; TPs = the only procedures allowed to change CDIs; "
    "IVPs = procedures that check CDIs; triples = (user, TP, CDIs); "
    "separation_of_duties = pairs of TPs one person must never hold together; "
    "audit_log = the append-only CDI. Answer ONLY with JSON."
)

DEMO_DESCRIPTION = (
    "A smart clinic keeps patient records, prescriptions and an audit log. "
    "Receptionists register patients from paper admission forms after checking them. "
    "A heart-rate sensor sends readings that are stored directly in the patient record. "
    "Doctors update diagnoses and, at the moment, doctors also approve prescriptions, "
    "although whoever writes a diagnosis should never approve the prescription for it. "
    "Every change is written to the audit log. An auditor certifies the procedures and "
    "checks the patient records and the audit log."
)


# ----------------------------------------------------------------------------- trace
@dataclass
class Trace:
    """Records every step so we can SEE the path the data took."""

    steps: list[tuple[str, str, str]] = field(default_factory=list)
    quiet: bool = False

    def log(self, step: str, name: str, detail: str) -> None:
        self.steps.append((step, name, detail))
        if not self.quiet:
            print(f"  [{step}] {name:<20} {detail}")

    @property
    def path(self) -> str:
        return " -> ".join(step for step, _, _ in self.steps)


# ----------------------------------------------------------------------------- LLM port
class Llm(Protocol):
    name: str

    def complete(self, system: str, user: str) -> str: ...


def _between(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


class FakeLlm:
    """Offline stand-in for Claude / Ollama. Same interface, deterministic answers.

    - extraction prompt  -> the model of the demo clinic (with its 3 flaws)
    - repair prompt      -> fixes ONLY the first violation, so the loop visibly
                            goes back to C several times
    """

    name = "fake-offline-llm"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append(user)
        if "<violations>" in user:
            model = json.loads(_between(user, "<model>", "</model>"))
            violations = json.loads(_between(user, "<violations>", "</violations>"))
            return json.dumps(fake_fix_first(model, violations))
        return json.dumps(DEMO_EXTRACTED)


DEMO_EXTRACTED: Model = {
    "users": ["receptionist", "heart_sensor", "doctor", "auditor"],
    "certifiers": ["auditor"],
    "cdis": ["patient_record", "prescription", "audit_log"],
    "udis": ["admission_form", "heart_rate_reading"],
    "tps": [
        {"name": "register_patient", "reads": ["admission_form"],
         "writes": ["patient_record", "audit_log"], "validates_input": True},
        {"name": "store_vitals", "reads": ["heart_rate_reading"],
         "writes": ["patient_record", "audit_log"], "validates_input": False},
        {"name": "update_diagnosis", "reads": ["patient_record"],
         "writes": ["patient_record", "audit_log"], "validates_input": False},
        {"name": "approve_prescription", "reads": ["patient_record"],
         "writes": ["prescription", "audit_log"], "validates_input": False},
    ],
    "ivps": [{"name": "check_patient_records", "checks": ["patient_record", "audit_log"]}],
    "triples": [
        {"user": "receptionist", "tp": "register_patient", "cdis": ["patient_record", "audit_log"]},
        {"user": "heart_sensor", "tp": "store_vitals", "cdis": ["patient_record", "audit_log"]},
        {"user": "doctor", "tp": "update_diagnosis", "cdis": ["patient_record", "audit_log"]},
        {"user": "doctor", "tp": "approve_prescription", "cdis": ["prescription", "audit_log"]},
    ],
    "separation_of_duties": [{"first_tp": "update_diagnosis", "second_tp": "approve_prescription"}],
    "audit_log": "audit_log",
}


def fake_fix_first(model: Model, violations: list[Violation]) -> dict[str, Any]:
    """What a real LLM would answer to the repair prompt, for the first violation."""
    m = copy.deepcopy(model)
    v = violations[0]
    rule, subject = v["rule"], v["subject"]
    explanation, fix = "No automatic fix known for this rule.", "Review manually."
    if rule == "C1":
        m["ivps"].append({"name": f"check_{subject}", "checks": [subject]})
        explanation = f"Nobody ever verifies '{subject}', so corrupted data would go unnoticed."
        fix = f"Add an IVP 'check_{subject}' that audits it regularly."
    elif rule == "C3":
        held = {t["tp"] for t in m["triples"] if t["user"] == subject}
        pair = next(s for s in m["separation_of_duties"]
                    if {s["first_tp"], s["second_tp"]} <= held)
        second = pair["second_tp"]
        new_user = "pharmacist" if "prescription" in second else "second_officer"
        if new_user not in m["users"]:
            m["users"].append(new_user)
        for t in m["triples"]:
            if t["user"] == subject and t["tp"] == second:
                t["user"] = new_user
        explanation = f"'{subject}' could create and approve the same operation alone (fraud or error)."
        fix = f"Give '{second}' to a different person: '{new_user}'."
    elif rule == "C5":
        for t in m["tps"]:
            if t["name"] == subject:
                t["validates_input"] = True
        explanation = "Untrusted input (e.g. a spoofed or broken sensor) goes straight into protected data."
        fix = f"Make '{subject}' validate range, signature and timestamp before storing."
    elif rule == "C4":
        log = m["audit_log"] or "audit_log"
        if log not in m["cdis"]:
            m["cdis"].append(log)
        m["audit_log"] = log
        for t in m["tps"]:
            if set(t["writes"]) & set(m["cdis"]) and log not in t["writes"]:
                t["writes"].append(log)
        explanation = "Changes cannot be reconstructed without an append-only log."
        fix = f"Make every writing TP append to '{log}'."
    elif rule == "E4":
        m["triples"] = [t for t in m["triples"] if t["user"] != subject]
        explanation = f"'{subject}' certifies procedures, so must not be able to run them."
        fix = f"Remove every execution right from '{subject}'."
    return {"explanations": [{"rule": rule, "explanation": explanation, "fix": fix}], "model": m}


# ----------------------------------------------------------------------------- step A
def receive_description(text: str, trace: Trace) -> str:
    text = text.strip()
    if len(text) < 20:
        raise ValueError("The description is too short (at least 20 characters).")
    trace.log("A", "receive_description", f"{len(text)} characters received")
    return text


# ----------------------------------------------------------------------------- step B
def build_extraction_prompt(description: str) -> str:
    return (
        "Translate this system into a Clark-Wilson model EXACTLY as written "
        "(keep its weaknesses, do not fix anything).\n"
        f"<description>{description}</description>"
    )


def parse_model(text: str) -> Model:
    data = json.loads(text)
    missing = [k for k in MODEL_KEYS if k not in data]
    if missing:
        raise ValueError(f"The LLM answer is missing keys: {missing}")
    return data


def extract_model(description: str, llm: Llm, trace: Trace) -> Model:
    answer = llm.complete(SYSTEM_PROMPT, build_extraction_prompt(description))
    model = parse_model(answer)
    trace.log(
        "B", "extract_model",
        f"LLM -> {len(model['users'])} users, {len(model['cdis'])} CDIs, "
        f"{len(model['udis'])} UDIs, {len(model['tps'])} TPs",
    )
    return model


# ----------------------------------------------------------------------------- step C
def check_rules(m: Model) -> list[Violation]:
    """The deterministic referee. The LLM never decides compliance -- this does."""
    cdis, udis, users = set(m["cdis"]), set(m["udis"]), set(m["users"])
    tps = {t["name"]: t for t in m["tps"]}
    out: list[Violation] = []

    def add(rule: str, subject: str, message: str, severity: str = "error") -> None:
        out.append({"rule": rule, "subject": subject, "severity": severity, "message": message})

    for t in m["tps"]:  # REF: every name must be declared
        for item in sorted((set(t["reads"]) | set(t["writes"])) - cdis - udis):
            add("REF", item, f"TP '{t['name']}' uses undeclared data '{item}'.")
    for tr in m["triples"]:
        if tr["user"] not in users:
            add("REF", tr["user"], f"A triple uses undeclared user '{tr['user']}'.")
        if tr["tp"] not in tps:
            add("REF", tr["tp"], f"A triple uses undeclared TP '{tr['tp']}'.")

    checked = {c for ivp in m["ivps"] for c in ivp["checks"]}  # C1
    for c in sorted(cdis - checked):
        add("C1", c, f"CDI '{c}' is not checked by any IVP.")

    for tr in m["triples"]:  # C2
        tp = tps.get(tr["tp"])
        if tp:
            for c in sorted(set(tr["cdis"]) - set(tp["reads"]) - set(tp["writes"])):
                add("C2", tr["tp"], f"Triple ({tr['user']}, {tr['tp']}) grants '{c}' the TP never uses.")

    allowed: dict[str, set[str]] = {}  # C3
    for tr in m["triples"]:
        allowed.setdefault(tr["user"], set()).add(tr["tp"])
    for user in sorted(allowed):
        for s in m["separation_of_duties"]:
            if {s["first_tp"], s["second_tp"]} <= allowed[user]:
                add("C3", user, f"User '{user}' can run both '{s['first_tp']}' and '{s['second_tp']}'.")

    writers = [t for t in m["tps"] if set(t["writes"]) & cdis]  # C4
    log = m["audit_log"]
    if writers and not log:
        add("C4", "audit_log", "The system changes CDIs but has no audit log.")
    elif log:
        for t in writers:
            if log not in t["writes"]:
                add("C4", t["name"], f"TP '{t['name']}' does not write to the audit log.")

    for t in m["tps"]:  # C5
        untrusted = sorted(set(t["reads"]) & udis)
        if untrusted and not t.get("validates_input"):
            add("C5", t["name"], f"TP '{t['name']}' reads untrusted {untrusted} without validating it.")

    granted = {tr["tp"] for tr in m["triples"]}  # E1
    for t in writers:
        if t["name"] not in granted:
            add("E1", t["name"], f"Nobody is allowed to run '{t['name']}'.", "warning")

    for user in sorted(set(m["certifiers"]) & set(allowed)):  # E4
        add("E4", user, f"Certifier '{user}' can also execute TPs.")
    return out


def rule_ids(violations: list[Violation]) -> list[str]:
    return sorted({v["rule"] for v in violations})


def verify(model: Model, trace: Trace) -> list[Violation]:
    violations = check_rules(model)
    found = ", ".join(rule_ids(violations)) or "none -- compliant"
    trace.log("C", "verify", f"{len(violations)} violation(s): {found}")
    return violations


# ----------------------------------------------------------------------------- step D
def build_repair_prompt(description: str, model: Model, violations: list[Violation]) -> str:
    return (
        "Explain each violation and return the smallest realistic fix as "
        '{"explanations": [...], "model": {...}}.\n'
        f"<description>{description}</description>\n"
        f"<model>{json.dumps(model)}</model>\n"
        f"<violations>{json.dumps(violations)}</violations>"
    )


def repair(
    description: str, model: Model, violations: list[Violation], llm: Llm, trace: Trace, round_no: int
) -> tuple[Model, list[dict[str, str]]]:
    answer = json.loads(llm.complete(SYSTEM_PROMPT, build_repair_prompt(description, model, violations)))
    fixed = parse_model(json.dumps(answer["model"]))
    explanations = answer["explanations"]
    trace.log("D", "repair", f"round {round_no}: LLM proposes a fix for {', '.join(e['rule'] for e in explanations)}")
    return fixed, explanations


# ----------------------------------------------------------------------------- the loop
@dataclass
class Result:
    description: str
    extracted: Model
    initial_violations: list[Violation]
    final_model: Model
    final_violations: list[Violation]
    rounds: list[dict[str, Any]]
    explanations: list[dict[str, str]]
    trace: Trace
    llm_name: str

    @property
    def compliant(self) -> bool:
        return not self.final_violations


def run_workflow(text: str, llm: Llm, max_rounds: int = MAX_ROUNDS, quiet: bool = False) -> Result:
    trace = Trace(quiet=quiet)
    description = receive_description(text, trace)          # A
    extracted = extract_model(description, llm, trace)       # B
    violations = verify(extracted, trace)                    # C
    initial = violations
    model, rounds, explanations = extracted, [], []
    while violations and len(rounds) < max_rounds:           # D -> back to C
        number = len(rounds) + 1
        before = rule_ids(violations)
        model, new_explanations = repair(description, model, violations, llm, trace, number)
        explanations.extend(new_explanations)
        violations = verify(model, trace)
        rounds.append({"round": number, "before": before, "after": rule_ids(violations)})
    return Result(description, extracted, initial, model, violations, rounds, explanations, trace, llm.name)


# ----------------------------------------------------------------------------- step E
def text_table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows, strict=False)]
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    fmt = lambda r: "| " + " | ".join(str(c).ljust(w) for c, w in zip(r, widths, strict=False)) + " |"  # noqa: E731
    return "\n".join([line, fmt(headers), line, *(fmt(r) for r in rows), line])


def element_rows(m: Model) -> dict[str, tuple[list[str], list[list[str]]]]:
    j = ", ".join
    return {
        "Users": (["User", "Role"], [[u, "certifier" if u in m["certifiers"] else "executes TPs"] for u in m["users"]]),
        "Data items": (["Item", "Type"], [[c, "CDI (audit log)" if c == m["audit_log"] else "CDI"] for c in m["cdis"]]
                       + [[u, "UDI (untrusted)"] for u in m["udis"]]),
        "TPs": (["TP", "Reads", "Writes", "Validates input"],
                [[t["name"], j(t["reads"]), j(t["writes"]), "yes" if t.get("validates_input") else "no"] for t in m["tps"]]),
        "IVPs": (["IVP", "Checks"], [[i["name"], j(i["checks"])] for i in m["ivps"]]),
        "Triples": (["User", "TP", "CDIs"], [[t["user"], t["tp"], j(t["cdis"])] for t in m["triples"]]),
        "Separation of duty": (["TP 1", "TP 2"], [[s["first_tp"], s["second_tp"]] for s in m["separation_of_duties"]]),
    }


def print_console_report(r: Result) -> None:
    print("\n=== Extracted model (what the LLM understood) ===")
    for title, (headers, rows) in element_rows(r.extracted).items():
        print(f"\n{title}\n{text_table(headers, rows)}")
    print("\n=== Violations found by the verifier ===")
    print(text_table(["Rule", "Subject", "Message"],
                     [[v["rule"], v["subject"], v["message"]] for v in r.initial_violations] or [["-", "-", "none"]]))
    if r.rounds:
        print("\n=== Repair loop (D -> C) ===")
        print(text_table(["Round", "Before", "After"],
                         [[str(x["round"]), ", ".join(x["before"]), ", ".join(x["after"]) or "no violations"] for x in r.rounds]))
        print(text_table(["Rule", "Why it matters", "Fix"], [[e["rule"], e["explanation"], e["fix"]] for e in r.explanations]))
    print(f"\nPath taken by the data: {r.trace.path}")
    print(f"Final result: {'COMPLIANT' if r.compliant else 'STILL HAS VIOLATIONS: ' + ', '.join(rule_ids(r.final_violations))}")


def svg_diagram(m: Model, violations: list[Violation]) -> str:
    """Layered diagram: Users | TPs | Data (CDIs + UDIs) | IVPs. Violating nodes in red."""
    bad = {v["subject"] for v in violations}
    w, h, gap = 178, 36, 58
    cols = {"user": 24, "tp": 262, "data": 500, "ivp": 738}
    columns = {
        "user": m["users"], "tp": [t["name"] for t in m["tps"]],
        "data": m["cdis"] + m["udis"], "ivp": [i["name"] for i in m["ivps"]],
    }
    height = max(len(v) for v in columns.values()) * gap + 70
    pos: dict[str, tuple[int, int]] = {}
    for kind, names in columns.items():
        top = 50 + (height - 50 - len(names) * gap) // 2
        for i, name in enumerate(names):
            pos[f"{kind}:{name}"] = (cols[kind], top + i * gap)

    def node(kind: str, name: str) -> str:
        x, y = pos[f"{kind}:{name}"]
        fill, stroke, color = {
            "user": ("#e8eefb", "#2b59c3", "#1d2433"), "tp": ("#2b59c3", "#2b59c3", "#ffffff"),
            "ivp": ("#ffffff", "#5b6475", "#1d2433"),
        }.get(kind, ("#e5f4ea", "#1f7a3f", "#1d2433"))
        if kind == "user" and name in m["certifiers"]:
            fill, stroke = "#f3ecfb", "#7a3fb4"  # purple: certifier (red is reserved for violations)
        if kind == "data" and name in m["udis"]:
            fill, stroke = "#fdf3e2", "#9a5b00"
        dash = ' stroke-dasharray="5 3"' if kind == "ivp" else ""
        width = 2.2
        if name in bad:
            stroke, width = "#d92d20", 3.2
        rx = 18 if kind == "user" else 7
        label = html.escape(name if len(name) <= 24 else name[:22] + "..")
        tag = {"user": "certifier" if name in m["certifiers"] else "user", "tp": "TP", "ivp": "IVP"}.get(
            kind, "UDI" if name in m["udis"] else ("audit log" if name == m["audit_log"] else "CDI"))
        return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" '
                f'stroke-width="{width}"{dash}/><text x="{x + w / 2}" y="{y + 16}" text-anchor="middle" '
                f'font-size="12.5" font-weight="600" fill="{color}">{label}</text>'
                f'<text x="{x + w / 2}" y="{y + 29}" text-anchor="middle" font-size="9.5" '
                f'fill="{"#dfe7fb" if kind == "tp" else "#5b6475"}">{tag}{" -- violation" if name in bad else ""}</text>')

    def edge(a: str, b: str, color: str, dashed: bool = False, reverse: bool = False) -> str:
        (x1, y1), (x2, y2) = pos[a], pos[b]
        if reverse:  # arrow from right column to the left one
            sx, sy, ex, ey = x1, y1 + h / 2, x2 + w, y2 + h / 2
        else:
            sx, sy, ex, ey = x1 + w, y1 + h / 2, x2, y2 + h / 2
        d = ' stroke-dasharray="5 4"' if dashed else ""
        mid = (sx + ex) / 2
        return (f'<path d="M{sx},{sy} C{mid},{sy} {mid},{ey} {ex},{ey}" fill="none" stroke="{color}" '
                f'stroke-width="1.6"{d} marker-end="url(#arrow-{color[1:]})"/>')

    parts: list[str] = []
    for t in m["triples"]:
        if f"user:{t['user']}" in pos and f"tp:{t['tp']}" in pos:
            parts.append(edge(f"user:{t['user']}", f"tp:{t['tp']}", "#2b59c3"))
    for t in m["tps"]:
        for c in t["writes"]:
            if f"data:{c}" in pos:
                parts.append(edge(f"tp:{t['name']}", f"data:{c}", "#1f7a3f"))
        for u in t["reads"]:
            if u in m["udis"]:
                parts.append(edge(f"data:{u}", f"tp:{t['name']}", "#c07a10", reverse=True))
    for ivp in m["ivps"]:
        for c in ivp["checks"]:
            if f"data:{c}" in pos:
                parts.append(edge(f"ivp:{ivp['name']}", f"data:{c}", "#5b6475", dashed=True, reverse=True))
    for s in m["separation_of_duties"]:
        a, b = pos.get(f"tp:{s['first_tp']}"), pos.get(f"tp:{s['second_tp']}")
        if a and b:
            x = a[0] + w / 2
            parts.append(f'<path d="M{x},{a[1] + h} C{x - 60},{(a[1] + b[1]) / 2 + h / 2} {x - 60},'
                         f'{(a[1] + b[1]) / 2 + h / 2} {x},{b[1]}" fill="none" stroke="#d92d20" '
                         f'stroke-width="1.8" stroke-dasharray="6 4"/>'
                         f'<text x="{x - 58}" y="{(a[1] + b[1]) / 2 + h / 2 + 4}" font-size="10" fill="#d92d20" '
                         f'text-anchor="middle">SoD</text>')
    for kind, names in columns.items():
        parts.extend(node(kind, n) for n in names)
    markers = "".join(
        f'<marker id="arrow-{c}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#{c}"/></marker>'
        for c in ("2b59c3", "1f7a3f", "c07a10", "5b6475"))
    headers = "".join(
        f'<text x="{cols[k] + w / 2}" y="26" text-anchor="middle" font-size="12" font-weight="700" '
        f'fill="#5b6475">{label}</text>'
        for k, label in (("user", "USERS"), ("tp", "PROCEDURES (TP)"), ("data", "DATA (CDI / UDI)"), ("ivp", "CHECKS (IVP)")))
    return (f'<svg viewBox="0 0 940 {height}" xmlns="http://www.w3.org/2000/svg" '
            f'font-family="Segoe UI, Arial, sans-serif"><defs>{markers}</defs>'
            f'<rect width="940" height="{height}" rx="12" fill="#fbfcfe"/>{headers}{"".join(parts)}</svg>')


def model_changes(before: Model, after: Model) -> list[list[str]]:
    rows = []
    for key in MODEL_KEYS:
        if key in ("audit_log",):
            if before[key] != after[key]:
                rows.append([key, f"{before[key]} -> {after[key]}"])
            continue
        old = {json.dumps(x, sort_keys=True) for x in before[key]}
        new = {json.dumps(x, sort_keys=True) for x in after[key]}
        rows += [[key, "added " + _short(x)] for x in sorted(new - old)]
        rows += [[key, "removed " + _short(x)] for x in sorted(old - new)]
    return rows


def _short(item: str) -> str:
    data = json.loads(item)
    if isinstance(data, str):
        return data
    if "user" in data:
        return f"({data['user']}, {data['tp']})"
    if "first_tp" in data:
        return f"{data['first_tp']} / {data['second_tp']}"
    extra = " [validates input]" if data.get("validates_input") else ""
    return f"{data['name']}{extra}"


def html_table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def build_html(r: Result) -> str:
    steps = "".join(
        f'<li><span class="step">{s}</span><strong>{html.escape(n)}</strong><span>{html.escape(d)}</span></li>'
        for s, n, d in r.trace.steps)
    elements = "".join(
        f"<h3>{html.escape(t)}</h3>{html_table(hd, rows)}" for t, (hd, rows) in element_rows(r.extracted).items())
    violations = html_table(["Rule", "Subject", "Severity", "Message"],
                            [[v["rule"], v["subject"], v["severity"], v["message"]] for v in r.initial_violations]
                            or [["-", "-", "-", "No violation"]])
    rounds = html_table(["Round", "Violations before", "Violations after"],
                        [[x["round"], ", ".join(x["before"]), ", ".join(x["after"]) or "none"] for x in r.rounds]
                        or [["-", "-", "-"]])
    explanations = html_table(["Rule", "Why it matters", "Proposed fix"],
                              [[e["rule"], e["explanation"], e["fix"]] for e in r.explanations] or [["-", "-", "-"]])
    changes = html_table(["Part of the model", "Change"], model_changes(r.extracted, r.final_model) or [["-", "none"]])
    badge = ('<span class="badge ok">COMPLIANT</span>' if r.compliant
             else '<span class="badge ko">NOT COMPLIANT</span>')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Clark-Wilson workflow report</title>
<style>
 body{{margin:0;background:#f4f6f9;color:#1d2433;font:14px/1.55 "Segoe UI",Arial,sans-serif}}
 main{{max-width:1000px;margin:0 auto;padding:28px 18px 60px}}
 h1{{margin:0 0 4px;font-size:24px}} h2{{margin:34px 0 10px;font-size:18px;border-bottom:2px solid #2b59c3;padding-bottom:6px}}
 h3{{margin:18px 0 6px;font-size:14px;color:#2b59c3}} .muted{{color:#5b6475}}
 .card{{background:#fff;border:1px solid #d9dde5;border-radius:10px;padding:16px;margin:10px 0}}
 table{{width:100%;border-collapse:collapse;background:#fff;font-size:13px}}
 th,td{{border:1px solid #d9dde5;padding:6px 9px;text-align:left;vertical-align:top}} th{{background:#e8eefb}}
 ol.flow{{list-style:none;padding:0;margin:0;display:grid;gap:6px}}
 ol.flow li{{display:grid;grid-template-columns:34px 170px 1fr;gap:10px;align-items:center;background:#fff;border:1px solid #d9dde5;border-radius:8px;padding:7px 10px}}
 .step{{display:inline-grid;place-items:center;width:28px;height:28px;border-radius:50%;background:#2b59c3;color:#fff;font-weight:700}}
 .badge{{display:inline-block;padding:3px 12px;border-radius:99px;font-weight:700;font-size:13px}}
 .ok{{background:#e5f4ea;color:#1f7a3f}} .ko{{background:#fdecea;color:#b42318}}
 .legend{{display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:#5b6475;margin-top:8px}}
 .legend i{{display:inline-block;width:22px;height:0;border-top:2px solid;vertical-align:middle;margin-right:5px}}
 svg{{width:100%;height:auto}} pre{{white-space:pre-wrap;background:#fff;border:1px solid #d9dde5;border-radius:8px;padding:10px}}
</style></head><body><main>
<h1>Clark-Wilson analysis report {badge}</h1>
<p class="muted">LLM: {html.escape(r.llm_name)} &middot; path of the data: <strong>{html.escape(r.trace.path)}</strong></p>
<h2>1. The system description (input)</h2><pre>{html.escape(r.description)}</pre>
<h2>2. Workflow: how the data travelled</h2><ol class="flow">{steps}</ol>
<h2>3. Diagram -- the model as the LLM extracted it</h2>
<div class="card">{svg_diagram(r.extracted, r.initial_violations)}
<div class="legend"><span><i style="border-color:#2b59c3"></i>may run (triple)</span><span><i style="border-color:#1f7a3f"></i>writes</span>
<span><i style="border-color:#c07a10"></i>untrusted input</span><span><i style="border-color:#5b6475;border-top-style:dashed"></i>checks</span>
<span><i style="border-color:#d92d20;border-top-style:dashed"></i>separation of duty</span><span style="color:#d92d20">red border = violation</span></div></div>
<h2>4. Extracted elements</h2>{elements}
<h2>5. Violations found by the verifier</h2>{violations}
<h2>6. Repair loop and explanations</h2>{rounds}<h3>Why it matters and how to fix it</h3>{explanations}
<h2>7. Diagram -- the repaired model</h2><div class="card">{svg_diagram(r.final_model, r.final_violations)}</div>
<h3>What changed</h3>{changes}
</main></body></html>"""


def present(r: Result, out_file: Path, console: bool = True) -> Path:
    if console:
        print_console_report(r)
    r.trace.log("E", "present", f"tables printed + report written to {out_file.name}")
    out_file.write_text(build_html(r), encoding="utf-8")
    return out_file


# ----------------------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Clark-Wilson workflow demo (no dependencies)")
    parser.add_argument("--no-open", action="store_true", help="do not open the HTML report")
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("workflow_report.html"))
    args = parser.parse_args(argv)

    print("Workflow: A receive -> B extract (LLM) -> C verify -> D repair (LLM) -> back to C ... -> E present\n")
    result = run_workflow(DEMO_DESCRIPTION, FakeLlm())
    report = present(result, args.out)
    print(f"\nHTML report: {report.resolve()}")
    if not args.no_open:
        webbrowser.open(report.resolve().as_uri())
    return 0 if result.compliant else 1


if __name__ == "__main__":
    sys.exit(main())
