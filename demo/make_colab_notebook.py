"""Builds Clark_Wilson_Workflow.ipynb (for Google Colab) from workflow_demo.py.

The notebook has one cell per step of the workflow, so you can run it step by step
and SEE the data after each step. Re-run this script whenever workflow_demo.py changes:

    python make_colab_notebook.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE / "workflow_demo.py"
OUT = HERE / "Clark_Wilson_Workflow.ipynb"

MARKER = re.compile(r"^# -{20,} (.+)$", re.M)


def sections() -> dict[str, str]:
    text = SOURCE.read_text(encoding="utf-8")
    parts = MARKER.split(text)
    found = {"header": parts[0]}
    for name, body in zip(parts[1::2], parts[2::2], strict=True):
        found[name.strip()] = body.strip("\n")
    return found


def md(text: str) -> dict:
    lines = f'<div dir="rtl">\n\n{text.strip()}\n\n</div>'.splitlines(keepends=True)
    return {"cell_type": "markdown", "metadata": {}, "source": lines}


def code(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": text.strip("\n").splitlines(keepends=True),
    }


def header_code(header: str) -> str:
    # keep imports and constants, drop the module docstring and the __future__ import
    body = header.split('"""', 2)[2]
    body = body.replace("from __future__ import annotations\n", "")
    return body.strip("\n")


CLAUDE_CELL = '''
# Real LLM: Claude through the official Anthropic SDK.
# The key is read from Colab "Secrets" (key icon on the left) -> name: ANTHROPIC_API_KEY
# It never appears in the notebook.
import anthropic
from google.colab import userdata

_NAMES = {"type": "array", "items": {"type": "string"}}


def _strict(properties: dict) -> dict:
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


MODEL_SCHEMA = _strict({
    "users": _NAMES, "certifiers": _NAMES, "cdis": _NAMES, "udis": _NAMES,
    "tps": {"type": "array", "items": _strict({
        "name": {"type": "string"}, "reads": _NAMES, "writes": _NAMES,
        "validates_input": {"type": "boolean"}})},
    "ivps": {"type": "array", "items": _strict({"name": {"type": "string"}, "checks": _NAMES})},
    "triples": {"type": "array", "items": _strict({
        "user": {"type": "string"}, "tp": {"type": "string"}, "cdis": _NAMES})},
    "separation_of_duties": {"type": "array", "items": _strict({
        "first_tp": {"type": "string"}, "second_tp": {"type": "string"}})},
    "audit_log": {"anyOf": [{"type": "string"}, {"type": "null"}]},
})
REPAIR_SCHEMA = _strict({
    "explanations": {"type": "array", "items": _strict({
        "rule": {"type": "string"}, "explanation": {"type": "string"}, "fix": {"type": "string"}})},
    "model": MODEL_SCHEMA,
})


class ClaudeLlm:
    """Same interface as FakeLlm: complete(system, user) -> JSON text."""

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "medium"):
        self.name = f"anthropic:{model}"
        self._model, self._effort = model, effort
        self._client = anthropic.Anthropic(api_key=userdata.get("ANTHROPIC_API_KEY"))

    def complete(self, system: str, user: str) -> str:
        schema = REPAIR_SCHEMA if "<violations>" in user else MODEL_SCHEMA
        response = self._client.beta.messages.create(
            model=self._model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": self._effort,
                           "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # if the model declines, the API retries on a fallback model
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("The model declined this request.")
        return next(b.text for b in response.content if b.type == "text")


claude = ClaudeLlm()
print("Claude ready:", claude.name)
'''


def build() -> dict:
    s = sections()
    cells = [
        md("""
# Clark–Wilson workflow — خطوة بخطوة على Google Colab

هذا الـ notebook يبيّن **كيفاش تنتقل الداتا** من أول خطوة حتى آخر خطوة، وكيفاش **ترجع** في الحلقة:

```
A  receive_description   الوصف تاع السيستم
B  extract_model         الـ LLM يخرّج: users, CDIs, UDIs, TPs, IVPs ...
C  verify                المحقق يلقى المخالفات
D  repair                الـ LLM يشرح ويصلّح  ──┐
   C  verify  ◄────────────────────────────────┘   حتى ما تبقى حتى مخالفة (3 دورات max)
E  present               جداول + مخططات للمستخدم
```

**كيفاش تخدمو:** شغّلو الخلايا بالترتيب (Shift + Enter)، أو من القائمة *Runtime → Run all*.
بشكل افتراضي يخدم بـ **LLM وهمي** (ما يحتاج حتى مفتاح). في الأخير كاين خلية اختيارية تخدم بـ **Claude الحقيقي**.
"""),
        md("## 0. الإعدادات: المكتبات، البرومبت الأصلية، والوصف التجريبي\n\n`SYSTEM_PROMPT` هي **البرومبت الأصلية**: ما تتبدلش، وكل طلب للـ LLM ينطلق منها."),
        code(header_code(s["header"])),
        md("## الـ Trace\n\nيسجّل كل خطوة باش نشوفو **المسار اللي مشات فيه الداتا**."),
        code(s["trace"]),
        md("""
## الـ LLM

`FakeLlm` عندو **نفس الواجهة** تاع الـ LLM الحقيقي: `complete(system, user) -> JSON`.
عمداً يصلّح مشكل واحد في كل دورة، باش تشوفو الداتا ترجع لـ C عدة مرات.
"""),
        code(s["LLM port"]),
        md("## الخطوة A: استقبال الوصف"),
        code(s["step A"]),
        md("## الخطوة B: الـ LLM يحوّل النص إلى نموذج Clark–Wilson"),
        code(s["step B"]),
        md("## الخطوة C: المحقق (الحَكَم)\n\nكود حتمي، **ماشي** الـ LLM هو اللي يقرر إذا السيستم آمن ولا لا."),
        code(s["step C"]),
        md("## الخطوة D: الـ LLM يشرح ويصلّح"),
        code(s["step D"]),
        md("## الحلقة: A → B → C → (D → C)* \n\nهنا يتجمع كلش: بعد كل إصلاح **ترجع الداتا لـ C**."),
        code(s["the loop"]),
        md("## الخطوة E: العرض (جداول + مخطط)"),
        code(s["step E"]),
        md("# ▶️ التشغيل\n\nشغّلو الخلية هاذي وشوفو المسار يتطبع خطوة بخطوة:"),
        code("llm = FakeLlm()\nresult = run_workflow(DEMO_DESCRIPTION, llm)\nprint()\nprint('Path:', result.trace.path)"),
        md("### الداتا بعد الخطوة B (واش فهم الـ LLM)"),
        code("print(json.dumps(result.extracted, indent=2))"),
        md("### الجداول في الكونسول"),
        code("print_console_report(result)"),
        md("### التقرير الكامل بالمخططات (قبل وبعد الإصلاح)"),
        code("from IPython.display import HTML, display\n\nresult.trace.log('E', 'present', 'report displayed in the notebook')\ndisplay(HTML(build_html(result)))"),
        md("### تحميل التقرير كملف HTML"),
        code(
            "Path('workflow_report.html').write_text(build_html(result), encoding='utf-8')\n"
            "try:\n    from google.colab import files\n    files.download('workflow_report.html')\n"
            "except ImportError:\n    print('Saved workflow_report.html (not running on Colab)')"
        ),
        md("## ✅ تست خفيف\n\nيتأكد أن الداتا مشات في المسار الصحيح وأن النتيجة النهائية سليمة."),
        code(
            "r = run_workflow(DEMO_DESCRIPTION, FakeLlm(), quiet=True)\n"
            "assert r.trace.path == 'A -> B -> C -> D -> C -> D -> C -> D -> C', r.trace.path\n"
            "assert rule_ids(r.initial_violations) == ['C1', 'C3', 'C5']\n"
            "assert r.compliant\n"
            "assert '<svg' in build_html(r)\n"
            "print('All checks passed ✅')"
        ),
        md("""
# (اختياري) بـ Claude الحقيقي

1. على اليسار، اضغطو على أيقونة **🔑 Secrets**.
2. زيدو secret باسم `ANTHROPIC_API_KEY` وحطو فيه المفتاح، وفعّلو **Notebook access**.
3. شغّلو الخلايا اللي تحت.

⚠️ كل تحليل يكلّف شوية دراهم (من 1 حتى 4 طلبات لـ Claude).
"""),
        code("!pip install -q anthropic"),
        code(CLAUDE_CELL),
        md("اكتبو الوصف تاع السيستم تاعكم هنا (بالإنجليزية أحسن):"),
        code(
            'my_description = """\n'
            "A water treatment plant keeps tank levels, chlorine dosing settings and an event log.\n"
            "IoT level sensors send readings that are stored in the tank levels.\n"
            "Operators change chlorine dosing. Engineers approve dosing changes, but operators can approve too.\n"
            "A safety auditor certifies the procedures.\n"
            '"""\n\n'
            "real = run_workflow(my_description, claude)\n"
            "display(HTML(build_html(real)))"
        ),
    ]
    return {
        "cells": cells,
        "metadata": {
            "colab": {"provenance": [], "toc_visible": True},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"written: {OUT}")
