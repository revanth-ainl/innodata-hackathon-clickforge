"""Mutation-guided test hardening.

Surviving mutants show behaviour the hidden tests do not pin down. The model is
asked to write additional tests that kill the behaviour-changing mutants; the
extended test module is kept only if the full validation still passes (tests
fail on the base commit, pass with the reference solution, no regressions).
"""

from __future__ import annotations

import json
from pathlib import Path

from . import generate, mutate, prompts
from .config import settings
from .docker_env import stage_tests_dir
from .generate import Candidate, Feature, Recorder, strip_fences, tag
from .llm import LLM


def load_candidate(task_dir: Path) -> Candidate:
    feature_file = next((task_dir / "tests/feature").glob("test_feature_*.py"))
    cand = Candidate(feature=Feature(id=task_dir.name, title="", summary="", subsystem="",
                                     api_names=[], files=[]))
    assert cand.feature_file == feature_file.name, (cand.feature_file, feature_file.name)
    cand.instruction = (task_dir / "instruction.md").read_text()
    cand.tests = feature_file.read_text()
    cand.patch = (task_dir / "solution/solution.patch").read_text()
    return cand


def harden_task(llm: LLM, task_dir: Path, run_root: Path, limit: int = 20) -> dict:
    rec = Recorder(run_root / task_dir.name)
    before = mutate.run_mutation(task_dir, limit=limit)
    survivors = [m for m in before["mutants"] if not m["killed"]]
    result = {"task": task_dir.name, "before": f"{before['killed']}/{before['total']}"}
    if not survivors:
        rec.note("no surviving mutants; nothing to harden")
        result.update(status="unchanged", after=result["before"])
        return result

    cand = load_candidate(task_dir)
    listing = "\n".join(
        f"{i}. {m['file']}:{m['line']} [{m['operator']}]\n   original: {m['original']}\n   mutated:  {m['mutated']}"
        for i, m in enumerate(survivors)
    )
    text = rec.ask(llm, "harden", prompts.render(prompts.HARDEN, 
        instruction=cand.instruction, release=settings.base_release, patch=cand.patch,
        feature_file=cand.feature_file, tests=cand.tests, mutants=listing,
    ))
    (rec.run_dir / "analysis.txt").write_text(tag(text, "analysis") or "")
    new_tests = tag(text, "new_tests")
    if not new_tests or "def test_" not in new_tests:
        rec.note("model judged all surviving mutants equivalent; tests unchanged")
        result.update(status="unchanged", after=result["before"])
        return result

    original_tests = cand.tests
    cand.tests = original_tests.rstrip("\n") + "\n\n\n" + strip_fences(new_tests)
    verdict = generate.validate(cand)
    if not verdict.ok:
        rec.note(f"hardened tests rejected: {'; '.join(p[:160] for p in verdict.problems)}")
        result.update(status="rejected", after=result["before"], problems=verdict.problems)
        return result

    stage_tests_dir(task_dir / "tests", cand.feature_file, cand.tests,
                    verdict.fail_to_pass, verdict.pass_to_pass)
    after = mutate.run_mutation(task_dir, limit=limit)
    rec.note(f"hardened: mutants killed {before['killed']}/{before['total']} -> "
             f"{after['killed']}/{after['total']}, fail_to_pass now {len(verdict.fail_to_pass)}")
    result.update(status="hardened", after=f"{after['killed']}/{after['total']}",
                  fail_to_pass=len(verdict.fail_to_pass))
    return result
