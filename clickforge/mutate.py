"""Mutation testing: do the hidden tests reject deliberately broken solutions?

Mutants are produced from the lines the reference patch adds to the target's source files, using
classic operators (flip comparisons, swap boolean operators, negate conditions,
replace constants, drop statements). Each mutant is the full reference solution
with exactly one change. A mutant is *killed* when at least one fail_to_pass test
fails against it. All mutants for a task run inside one container.
"""

from __future__ import annotations

import ast
import json
import random
import re
import tempfile
from pathlib import Path

from . import repo
from .config import settings
from .docker_env import run_python_in_container

OPERATORS: list[tuple[str, str, str]] = [
    ("negate-eq", r" == ", " != "),
    ("negate-neq", r" != ", " == "),
    ("boundary-lt", r" < ", " <= "),
    ("boundary-gt", r" > ", " >= "),
    ("boundary-le", r" <= ", " < "),
    ("boundary-ge", r" >= ", " > "),
    ("and-to-or", r" and ", " or "),
    ("or-to-and", r" or ", " and "),
    ("drop-not", r"\bnot ", ""),
    ("is-to-is-not", r" is None", " is not None"),
    ("is-not-to-is", r" is not None", " is None"),
    ("true-to-false", r"\bTrue\b", "False"),
    ("false-to-true", r"\bFalse\b", "True"),
    ("in-to-not-in", r" in ", " not in "),
]

STATEMENT_START = re.compile(r"^\s*(return|raise|if|elif|while|for|[a-zA-Z_][\w.\[\]]*\s*(=|\+=|-=)|[a-zA-Z_][\w.]*\()")


def added_lines(patch: str) -> dict[str, list[str]]:
    """Map file -> lines added by the patch (excluding comments/docstrings/blank)."""
    result: dict[str, list[str]] = {}
    current = None
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            continue
        if current and current.startswith(settings.target.source_dir + "/") and line.startswith("+") and not line.startswith("+++"):
            body = line[1:]
            stripped = body.strip()
            if not stripped or stripped.startswith(("#", '"""', "'''")):
                continue
            result.setdefault(current, []).append(body)
    return result


def string_lines(source: str) -> set[int]:
    """1-based line numbers covered by string constants (docstrings, messages spanning lines)."""
    lines: set[int] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            lines.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
    return lines


def make_mutants(patched_files: dict[str, str], patch: str, limit: int, seed: int = 7) -> list[dict]:
    mutants: list[dict] = []
    for rel, lines in added_lines(patch).items():
        source = patched_files[rel]
        src_lines = source.splitlines(keepends=True)
        targets = set(lines)
        docstrings = string_lines(source)
        for idx, src_line in enumerate(src_lines):
            if src_line.rstrip("\n") not in targets or (idx + 1) in docstrings:
                continue
            for name, pattern, repl in OPERATORS:
                if re.search(pattern, src_line):
                    new_line = re.sub(pattern, repl, src_line, count=1)
                    mutants.append(_mutant(rel, src_lines, idx, new_line, name))
            if STATEMENT_START.match(src_line) and not src_line.rstrip().endswith((":", "(", "[", "{", ",")):
                indent = src_line[: len(src_line) - len(src_line.lstrip())]
                mutants.append(_mutant(rel, src_lines, idx, f"{indent}pass\n", "drop-statement"))
    random.Random(seed).shuffle(mutants)
    return mutants[:limit]


def _mutant(rel: str, src_lines: list[str], idx: int, new_line: str, operator: str) -> dict:
    lines = list(src_lines)
    original = lines[idx]
    lines[idx] = new_line
    return {
        "file": rel,
        "line": idx + 1,
        "operator": operator,
        "original": original.strip(),
        "mutated": new_line.strip(),
        "content": "".join(lines),
    }


DRIVER = r"""
import json, subprocess, pathlib, shutil
work = pathlib.Path('/mut')
spec = json.loads((work / 'mutants.json').read_text())
app = pathlib.Path('/app')
subprocess.run(['git', 'apply', '--whitespace=nowarn', str(work / 'solution.patch')], cwd=app, check=True)
shutil.copy(work / spec['feature_file'], app / 'tests' / spec['feature_file'])
target = 'tests/' + spec['feature_file']
results = []
for i, m in enumerate(spec['mutants']):
    path = app / m['file']
    original = path.read_text()
    path.write_text(m['content'])
    proc = subprocess.run(['python', '-m', 'pytest', '-x', '-q', '-p', 'no:cacheprovider', target],
                          cwd=app, capture_output=True, text=True, timeout=300)
    path.write_text(original)
    results.append({'index': i, 'killed': proc.returncode != 0})
# sanity: the unmutated solution must pass
proc = subprocess.run(['python', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', target],
                      cwd=app, capture_output=True, text=True)
print('CLICKFORGE_MUTATION_RESULT=' + json.dumps({'results': results, 'clean_pass': proc.returncode == 0}))
"""


def run_mutation(task_dir: Path, limit: int = 20) -> dict:
    patch = (task_dir / "solution/solution.patch").read_text()
    feature_file = next((task_dir / "tests/feature").glob("test_*.py"))
    with repo.worktree() as wt:
        repo.apply_patch_to(wt, patch)
        touched = added_lines(patch)
        patched_files = {rel: (wt / rel).read_text() for rel in touched}
    mutants = make_mutants(patched_files, patch, limit)
    if not mutants:
        return {"total": 0, "killed": 0, "score": None, "mutants": []}

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "solution.patch").write_text(patch)
        (work / feature_file.name).write_text(feature_file.read_text())
        (work / "mutants.json").write_text(json.dumps({"feature_file": feature_file.name, "mutants": mutants}))
        output = run_python_in_container(DRIVER, {work: "/mut"})

    marker = next((l for l in output.splitlines() if l.startswith("CLICKFORGE_MUTATION_RESULT=")), None)
    if marker is None:
        raise RuntimeError(f"mutation driver failed:\n{output[-2000:]}")
    data = json.loads(marker.split("=", 1)[1])
    rows = []
    for res in data["results"]:
        m = mutants[res["index"]]
        rows.append({k: m[k] for k in ("file", "line", "operator", "original", "mutated")} | {"killed": res["killed"]})
    killed = sum(r["killed"] for r in rows)
    return {
        "total": len(rows),
        "killed": killed,
        "score": round(killed / len(rows), 3),
        "clean_solution_passes": data["clean_pass"],
        "mutants": rows,
    }
