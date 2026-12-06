"""Writes a validated candidate as a Harbor 0.25 task directory."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .config import TEMPLATES_DIR, settings
from .docker_env import render_dockerfile, stage_solution_dir, stage_tests_dir
from .generate import Candidate


def _toml_str(value: str) -> str:
    return json.dumps(value)  # JSON string escaping is valid TOML basic-string escaping


def write_task(cand: Candidate, model: str, out_root: Path | None = None) -> Path:
    out_root = out_root or settings.tasks_dir
    task_dir = out_root / cand.feature.id
    if task_dir.exists():
        shutil.rmtree(task_dir)
    task_dir.mkdir(parents=True)

    (task_dir / "instruction.md").write_text(cand.instruction)

    toml = (TEMPLATES_DIR / "task.toml").read_text()
    replacements = {
        "{{TASK_ID}}": cand.feature.id,
        '"{{TITLE}}"': _toml_str(cand.feature.title),
        "{{KEYWORDS}}": json.dumps([settings.target.name, settings.target.language, "feature", cand.feature.subsystem]),
        "{{BASE_RELEASE}}": settings.base_release,
        "{{BASE_COMMIT}}": settings.base_commit,
        "{{REPO_URL}}": settings.target.repo_url.removesuffix(".git"),
        "{{REPOSITORY}}": settings.target.repository,
        "{{LICENSE}}": settings.target.license,
        "{{CATEGORY}}": cand.feature.subsystem,
        "{{DIFFICULTY}}": cand.feature.difficulty,
        "{{MODEL}}": model,
        "{{CREATED_AT}}": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    for key, value in replacements.items():
        toml = toml.replace(key, value)
    (task_dir / "task.toml").write_text(toml)

    env_dir = task_dir / "environment"
    env_dir.mkdir()
    (env_dir / "Dockerfile").write_text(render_dockerfile())

    stage_solution_dir(task_dir / "solution", cand.patch)
    stage_tests_dir(task_dir / "tests", cand.feature_file, cand.tests,
                    cand.fail_to_pass, cand.pass_to_pass)
    return task_dir
