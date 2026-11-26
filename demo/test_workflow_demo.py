"""Light tests for the workflow demo -- standard library only.

    python -m unittest test_workflow_demo.py -v
"""

import copy
import json
import tempfile
import unittest
from pathlib import Path

import workflow_demo as wf


def quiet_trace() -> wf.Trace:
    return wf.Trace(quiet=True)


class StepA(unittest.TestCase):
    def test_trims_and_accepts_text(self):
        trace = quiet_trace()
        self.assertEqual(wf.receive_description("  " + wf.DEMO_DESCRIPTION + " ", trace), wf.DEMO_DESCRIPTION)
        self.assertEqual(trace.path, "A")

    def test_rejects_too_short_text(self):
        with self.assertRaises(ValueError):
            wf.receive_description("tiny", quiet_trace())


class StepB(unittest.TestCase):
    def test_sends_the_original_system_prompt_and_gets_a_model(self):
        llm = wf.FakeLlm()
        model = wf.extract_model(wf.DEMO_DESCRIPTION, llm, quiet_trace())
        self.assertEqual(set(model), set(wf.MODEL_KEYS))
        self.assertIn("<description>", llm.calls[0])
        self.assertIn("heart_rate_reading", model["udis"])

    def test_rejects_an_incomplete_llm_answer(self):
        with self.assertRaises(ValueError):
            wf.parse_model('{"users": []}')


class StepC(unittest.TestCase):
    def test_finds_the_three_flaws_of_the_demo(self):
        violations = wf.verify(wf.DEMO_EXTRACTED, quiet_trace())
        self.assertEqual(wf.rule_ids(violations), ["C1", "C3", "C5"])

    def test_a_clean_model_has_no_violation(self):
        clean = copy.deepcopy(wf.DEMO_EXTRACTED)
        for violation in wf.check_rules(clean):  # fix everything with the fake repairer
            clean = wf.fake_fix_first(clean, [violation])["model"]
        self.assertEqual(wf.check_rules(clean), [])

    def test_each_rule_can_fire(self):
        m = copy.deepcopy(wf.DEMO_EXTRACTED)
        m["audit_log"] = None
        m["triples"].append({"user": "auditor", "tp": "register_patient", "cdis": ["prescription"]})
        m["tps"][0]["writes"].append("ghost")
        m["triples"].append({"user": "nobody", "tp": "missing_tp", "cdis": []})
        m["tps"].append({"name": "orphan", "reads": [], "writes": ["prescription"], "validates_input": False})
        self.assertEqual(wf.rule_ids(wf.check_rules(m)), ["C1", "C2", "C3", "C4", "C5", "E1", "E4", "REF"])


class StepD(unittest.TestCase):
    def test_repair_fixes_the_first_violation_and_explains_it(self):
        violations = wf.check_rules(wf.DEMO_EXTRACTED)
        fixed, explanations = wf.repair(wf.DEMO_DESCRIPTION, wf.DEMO_EXTRACTED, violations,
                                        wf.FakeLlm(), quiet_trace(), 1)
        self.assertEqual(explanations[0]["rule"], "C1")
        self.assertEqual(wf.rule_ids(wf.check_rules(fixed)), ["C3", "C5"])

    def test_repair_prompt_carries_model_and_violations(self):
        prompt = wf.build_repair_prompt("d", {"x": 1}, [{"rule": "C1"}])
        self.assertEqual(json.loads(wf._between(prompt, "<model>", "</model>")), {"x": 1})


class TheLoop(unittest.TestCase):
    def test_data_goes_a_b_c_then_loops_d_c_until_compliant(self):
        result = wf.run_workflow(wf.DEMO_DESCRIPTION, wf.FakeLlm(), quiet=True)
        self.assertEqual(result.trace.path, "A -> B -> C -> D -> C -> D -> C -> D -> C")
        self.assertTrue(result.compliant)
        self.assertEqual([r["after"] for r in result.rounds], [["C3", "C5"], ["C5"], []])
        self.assertEqual([e["rule"] for e in result.explanations], ["C1", "C3", "C5"])

    def test_loop_stops_after_max_rounds(self):
        class StubbornLlm(wf.FakeLlm):
            def complete(self, system, user):
                if "<violations>" in user:
                    model = json.loads(wf._between(user, "<model>", "</model>"))
                    return json.dumps({"explanations": [{"rule": "C1", "explanation": "-", "fix": "-"}],
                                       "model": model})
                return super().complete(system, user)

        result = wf.run_workflow(wf.DEMO_DESCRIPTION, StubbornLlm(), max_rounds=2, quiet=True)
        self.assertEqual(len(result.rounds), 2)
        self.assertFalse(result.compliant)

    def test_compliant_input_skips_the_loop(self):
        class CleanLlm(wf.FakeLlm):
            def complete(self, system, user):
                clean = copy.deepcopy(wf.DEMO_EXTRACTED)
                for v in wf.check_rules(clean):
                    clean = wf.fake_fix_first(clean, [v])["model"]
                return json.dumps(clean)

        result = wf.run_workflow(wf.DEMO_DESCRIPTION, CleanLlm(), quiet=True)
        self.assertEqual(result.trace.path, "A -> B -> C")


class StepE(unittest.TestCase):
    def test_writes_an_html_report_with_tables_and_two_diagrams(self):
        result = wf.run_workflow(wf.DEMO_DESCRIPTION, wf.FakeLlm(), quiet=True)
        with tempfile.TemporaryDirectory() as tmp:
            out = wf.present(result, Path(tmp) / "report.html", console=False)
            page = out.read_text(encoding="utf-8")
        self.assertTrue(result.trace.path.endswith("-> E"))
        self.assertEqual(page.count("<svg"), 2)
        self.assertIn("<table>", page)
        self.assertIn("COMPLIANT", page)
        self.assertIn("pharmacist", page)

    def test_text_table_aligns_columns(self):
        table = wf.text_table(["A", "Bee"], [["long value", "x"]])
        widths = {len(line) for line in table.splitlines()}
        self.assertEqual(len(widths), 1)


if __name__ == "__main__":
    unittest.main()
