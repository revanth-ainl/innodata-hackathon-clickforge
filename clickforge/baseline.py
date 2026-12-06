"""Baseline agents: measure how well a model solves the generated tasks.

This is what the tasks are for. A model receives only what an agent would see:
instruction.md, plus the current source of the files it needs to change. It
never sees the hidden tests or the reference patch. Its answer is applied to
the base commit and graded by the task's own tests/test.sh, in the same
container layout Harbor uses.

To keep the run cheap, the baseline is *file-localised*: it is told which
files the reference solution changed (but not how). A full agent would also
have to find those files itself, so these scores are an upper bound for a
single-shot model without tools.
"""

from __future__ import annotations

import json
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import prompts, repo
from .config import settings
from .docker_env import run_task_tests, stage_solution_dir
from .generate import parse_edits, sources_block
from .llm import get_llm

SOLVER_SYSTEM = """\
You are an experienced Python engineer working on {project}. You implement feature
requests exactly as specified, keeping all existing behaviour working. You always
answer in exactly the tag format requested, with no extra commentary outside the tags."""


def changed_files(patch: str) -> list[str]:
    return re.findall(r"^\+\+\+ b/(.+)$", patch, re.M)


def solve_task(llm, task_dir: Path, out_dir: Path) -> dict:
    """One single-shot attempt by one model on one task."""
    instruction = (task_dir / "instruction.md").read_text()
    files = changed_files((task_dir / "solution/solution.patch").read_text())
    prompt = prompts.render(prompts.SOLUTION, instruction=instruction,
                            sources=sources_block(settings.click_dir, files))
    row = {"task": task_dir.name, "model": llm.describe()}
    start = time.time()
    try:
        resp = llm.complete(prompts.render(SOLVER_SYSTEM), prompt)
    except Exception as exc:  # provider failure: record it, do not score it
        return {**row, "status": "llm_error", "error": str(exc)[:300]}
    row["llm_seconds"] = round(time.time() - start, 1)

    edits = parse_edits(resp.text)
    try:
        patch = repo.build_patch(edits) if edits else ""
    except repo.EditError as exc:
        patch, row["edit_error"] = "", str(exc)[:300]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{task_dir.name}.patch").write_text(patch)
    if not patch:
        return {**row, "status": "no_valid_patch", "reward": 0.0}

    with tempfile.TemporaryDirectory() as tmp:
        sol_dir = Path(tmp) / "solution"
        stage_solution_dir(sol_dir, patch)
        result = run_task_tests(task_dir / "tests", sol_dir)
    report = result.report
    return {
        **row,
        "status": "graded",
        "reward": result.reward,
        "feature_tests_passed": report.get("fail_to_pass", {}).get("passed"),
        "feature_tests_total": report.get("fail_to_pass", {}).get("total"),
        "regressions": len(report.get("pass_to_pass", {}).get("failed", [])),
    }


def run_baseline(task_dirs: list[Path], models: list[str], provider: str | None, jobs: int = 4) -> list[dict]:
    repo.ensure_clone()
    jobs_list = [(get_llm(provider, m), t) for m in models for t in task_dirs]
    out_root = settings.evidence_dir / "baseline_patches"

    def run(item):
        llm, task_dir = item
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", llm.describe())
        row = solve_task(llm, task_dir, out_root / safe)
        print(f"{row['model']} {row['task']}: {row.get('status')} reward={row.get('reward')} "
              f"feature {row.get('feature_tests_passed')}/{row.get('feature_tests_total')} "
              f"regressions={row.get('regressions')}", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        rows = list(pool.map(run, jobs_list))
    path = settings.evidence_dir / "baseline_results.json"
    path.write_text(json.dumps(rows, indent=2))
    return rows
