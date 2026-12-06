"""Runs the official validation matrix with the Harbor CLI (nop and oracle agents)."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

from .docker_env import docker_bin

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def harbor_bin() -> str:
    exe = shutil.which("harbor") or str(Path.home() / ".local/bin/harbor")
    if not Path(exe).exists():
        raise RuntimeError('harbor not found; install with: uv tool install "harbor==0.25.*"')
    return exe


def _find_rewards(obj) -> list[float]:
    """Collect every value stored under a 'reward' key in Harbor's result files."""
    found: list[float] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "reward" and isinstance(value, (int, float)):
                found.append(float(value))
            else:
                found.extend(_find_rewards(value))
    elif isinstance(obj, list):
        for value in obj:
            found.extend(_find_rewards(value))
    return found


def trial_reward(out_dir: Path) -> float | None:
    """Reward of the single trial in a job directory (from the trial's result.json)."""
    results = sorted(out_dir.rglob("result.json"), key=lambda p: len(p.parts), reverse=True)
    for path in results:  # deepest first: trial-level result before job-level summary
        try:
            rewards = _find_rewards(json.loads(path.read_text()))
        except (json.JSONDecodeError, OSError):
            continue
        if rewards:
            return rewards[0]
    return None


def run_agent(task_dir: Path, agent: str, out_root: Path) -> dict:
    docker_bin()  # make sure docker is on PATH for harbor
    out_dir = out_root / f"{task_dir.name}__{agent}"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    cmd = [harbor_bin(), "run", "-p", str(task_dir), "-a", agent, "-k", "1",
           "-o", str(out_dir), "--no-delete", "-y"]
    start = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    seconds = round(time.time() - start, 1)
    (out_dir / "harbor_stdout.log").write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr)
    reward = trial_reward(out_dir)
    return {
        "task": task_dir.name,
        "agent": agent,
        "command": " ".join(cmd),
        "exit_code": proc.returncode,
        "reward": reward,
        "expected": EXPECTED[agent],
        "ok": reward is not None and abs(reward - EXPECTED[agent]) < 1e-9,
        "seconds": seconds,
    }


def check_task(task_dir: Path, out_root: Path) -> list[dict]:
    return [run_agent(task_dir, agent, out_root) for agent in ("nop", "oracle")]
