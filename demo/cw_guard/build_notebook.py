"""Converts cw_guard_notebook.py (percent format: '# %%' cells) into CW_Guard.ipynb for Google Colab.

    python build_notebook.py
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE / "cw_guard_notebook.py"
OUT = HERE / "CW_Guard.ipynb"


def cells(text: str) -> list[dict]:
    result, kind, lines = [], None, []

    def flush() -> None:
        body = "\n".join(lines).strip("\n")
        if kind is None or not body:
            return
        source = body.splitlines(keepends=True)
        if kind == "markdown":
            result.append({"cell_type": "markdown", "metadata": {}, "source": source})
        else:
            result.append({"cell_type": "code", "execution_count": None, "metadata": {},
                           "outputs": [], "source": source})

    for line in text.splitlines():
        if line.startswith("# %%"):
            flush()
            kind, lines = ("markdown" if "[markdown]" in line else "code"), []
        elif kind == "markdown":
            lines.append(line[2:] if line.startswith("# ") else line.lstrip("#"))
        else:
            lines.append(line)
    flush()
    return result


def main() -> None:
    notebook = {
        "cells": cells(SOURCE.read_text(encoding="utf-8")),
        "metadata": {
            "colab": {"provenance": [], "toc_visible": True},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }
    OUT.write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8")
    code = sum(c["cell_type"] == "code" for c in notebook["cells"])
    print(f"written {OUT.name}: {len(notebook['cells'])} cells ({code} code)")


if __name__ == "__main__":
    main()
