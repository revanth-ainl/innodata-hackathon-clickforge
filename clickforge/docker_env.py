"""Runs task tests inside the same Docker image Harbor builds for every task.

The container layout mirrors Harbor exactly: the task's tests/ directory is
mounted at /tests, solution/ at /solution and verifier logs go to
/logs/verifier, so a local validation run behaves like ``harbor run``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .config import TEMPLATES_DIR, settings

DOCKER_FALLBACK = "/Applications/Docker.app/Contents/Resources/bin"


def docker_bin() -> str:
    exe = shutil.which("docker")
    if exe:
        return exe
    candidate = Path(DOCKER_FALLBACK) / "docker"
    if candidate.exists():
        os.environ["PATH"] = f"{DOCKER_FALLBACK}:{os.environ.get('PATH', '')}"
        return str(candidate)
    raise RuntimeError("docker not found; install and start Docker")


def render_dockerfile() -> str:
    t = settings.target
    values = {
        "{{BASE_COMMIT}}": t.base_commit,
        "{{REPO_URL}}": t.repo_url,
        "{{APT_PACKAGES}}": " ".join(["git", "ca-certificates", *t.apt_packages]),
        "{{TEST_REQUIREMENTS}}": " ".join(f'"{r}"' for r in t.test_requirements),
    }
    text = (TEMPLATES_DIR / "Dockerfile").read_text()
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def build_base_image(force: bool = False) -> str:
    docker = docker_bin()
    tag = settings.image_tag
    if not force:
        probe = subprocess.run([docker, "image", "inspect", tag], capture_output=True)
        if probe.returncode == 0:
            return tag
    with tempfile.TemporaryDirectory() as ctx:
        (Path(ctx) / "Dockerfile").write_text(render_dockerfile())
        subprocess.run([docker, "build", "-q", "-t", tag, ctx], check=True, capture_output=True)
    return tag


@dataclass
class RunResult:
    outcomes: dict[str, str]
    collection_errors: list[str]
    reward: float | None
    log: str
    report: dict = field(default_factory=dict)

    def passed(self) -> set[str]:
        return {k for k, v in self.outcomes.items() if v == "passed"}


def stage_tests_dir(dest: Path, feature_file: str, feature_code: str,
                    f2p: list[str] | None = None, p2p: list[str] | None = None) -> None:
    """Write a Harbor tests/ directory."""
    (dest / "feature").mkdir(parents=True, exist_ok=True)
    for name in ("test.sh", "clickforge_grader.py", "compute_reward.py"):
        shutil.copy(TEMPLATES_DIR / name, dest / name)
    (dest / "test.sh").chmod(0o755)
    (dest / "feature" / feature_file).write_text(feature_code)
    (dest / "fail_to_pass.json").write_text(json.dumps(f2p or [], indent=2) + "\n")
    (dest / "pass_to_pass.json").write_text(json.dumps(p2p or [], indent=2) + "\n")


def stage_solution_dir(dest: Path, patch: str) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(TEMPLATES_DIR / "solve.sh", dest / "solve.sh")
    (dest / "solve.sh").chmod(0o755)
    (dest / "solution.patch").write_text(patch)


def run_task_tests(tests_dir: Path, solution_dir: Path | None = None, timeout: int = 900) -> RunResult:
    """Run tests/test.sh in a fresh container, optionally applying the solution first."""
    docker = docker_bin()
    image = build_base_image()
    with tempfile.TemporaryDirectory() as logs:
        cmd = [docker, "run", "--rm", "--network", "none",
               "-v", f"{tests_dir.resolve()}:/tests:ro",
               "-v", f"{logs}:/logs/verifier"]
        script = "bash /tests/test.sh"
        if solution_dir is not None:
            cmd += ["-v", f"{solution_dir.resolve()}:/solution:ro"]
            script = "bash /solution/solve.sh && " + script
        cmd += [image, "bash", "-lc", script]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        log = proc.stdout + proc.stderr
        results_path = Path(logs) / "test_results.json"
        results = json.loads(results_path.read_text()) if results_path.exists() else {}
        reward_path = Path(logs) / "reward.txt"
        reward = float(reward_path.read_text()) if reward_path.exists() else None
        report_path = Path(logs) / "grading_report.json"
        report = json.loads(report_path.read_text()) if report_path.exists() else {}
    return RunResult(
        outcomes=results.get("outcomes", {}),
        collection_errors=results.get("collection_errors", []),
        reward=reward,
        log=log,
        report=report,
    )


def run_python_in_container(script: str, mounts: dict[Path, str], timeout: int = 1800) -> str:
    """Run an arbitrary python driver inside the base image (used for mutation testing)."""
    docker = docker_bin()
    image = build_base_image()
    cmd = [docker, "run", "--rm", "--network", "none"]
    for host, container in mounts.items():
        cmd += ["-v", f"{host.resolve()}:{container}"]
    cmd += [image, "python", "-c", script]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.stdout + proc.stderr
