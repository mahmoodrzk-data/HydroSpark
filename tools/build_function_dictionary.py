"""
build_function_dictionary.py - Generate docs/FUNCTION_DICTIONARY.md from the code.

Reads every function's name, parameters, return type and the first line of its
docstring using Python's ``ast`` module, so the dictionary never goes out of
date. Run from the project root:

    python tools/build_function_dictionary.py
"""

import ast
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parent.parent
SOURCES: list[str] = ["src/config.py", "src/validators.py", "src/database.py", "src/analytics.py",
                      "src/reports.py", "src/seed_data.py", "cli_app.py", "streamlit_app.py"]


def describe_function(node: ast.FunctionDef) -> dict[str, str]:
    """
    Extract the signature details and summary of one function.

    Args:
        node: The function's AST node.

    Returns:
        Dictionary with name, params, returns and summary.
    """
    params = ", ".join(
        f"{arg.arg}: {ast.unparse(arg.annotation)}" if arg.annotation else arg.arg for arg in node.args.args)
    returns = ast.unparse(node.returns) if node.returns else "None"
    doc = ast.get_docstring(node) or ""
    summary = doc.strip().splitlines()[0] if doc.strip() else ""
    return {"name": node.name, "params": params, "returns": returns, "summary": summary}


def build_markdown() -> str:
    """
    Build the Markdown document for all source files.

    Returns:
        The Markdown text.
    """
    lines = ["# HydroSight Function Dictionary", "",
             "Generated automatically from the source code by `tools/build_function_dictionary.py`.", ""]
    total = 0
    for relative in SOURCES:
        tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
        functions = [describe_function(node) for node in tree.body if isinstance(node, ast.FunctionDef)]
        if not functions:
            continue
        lines += [f"## `{relative}`", "", "| Function | Parameters | Returns | Purpose |", "|---|---|---|---|"]
        for item in functions:
            params = item["params"].replace("|", "\\|")
            returns = item["returns"].replace("|", "\\|")
            lines.append(f"| `{item['name']}` | `{params}` | `{returns}` | {item['summary']} |")
            total += 1
        lines.append("")
    lines.append(f"_Total: {total} top-level functions._")
    return "\n".join(lines) + "\n"


def main() -> int:
    """
    Write docs/FUNCTION_DICTIONARY.md.

    Returns:
        Process exit code (0 = success).
    """
    target = ROOT / "docs" / "FUNCTION_DICTIONARY.md"
    target.parent.mkdir(exist_ok=True)
    target.write_text(build_markdown(), encoding="utf-8")
    print(f"Wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
