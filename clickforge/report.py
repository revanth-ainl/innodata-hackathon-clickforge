"""Builds evidence/SUMMARY.md from the generation, Harbor and mutation results."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from .config import settings


def _load(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def write_summary() -> Path:
    ev = settings.evidence_dir
    harbor = _load(ev / "harbor_results.json", [])
    mutation = _load(ev / "mutation_results.json", {})
    generation = []
    log = ev / "generation_log.jsonl"
    if log.exists():
        generation = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
    latest_gen = {}
    for rec in generation:
        if rec.get("task"):
            latest_gen[rec["task"]] = rec

    tasks = sorted(settings.tasks_dir.glob("*/task.toml"))
    tasks = [p.parent for p in tasks]
    lines = [
        "# Validation summary",
        "",
        f"Base repository: `{settings.target.repository}` {settings.base_release} @ `{settings.base_commit}`",
        "",
        "| Task | Focus area | Feature tests (F2P) | Regression tests (P2P) | nop reward | oracle reward | Mutation score | Repair rounds |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for task in tasks:
        meta = tomllib.loads((task / "task.toml").read_text())
        f2p = json.loads((task / "tests/fail_to_pass.json").read_text())
        p2p = json.loads((task / "tests/pass_to_pass.json").read_text())
        rewards = {r["agent"]: r for r in harbor if r["task"] == task.name}
        mut = mutation.get(task.name, {})
        gen = latest_gen.get(task.name, {})

        def fmt(agent: str) -> str:
            row = rewards.get(agent)
            if not row:
                return "-"
            return f"{row['reward']} {'✅' if row['ok'] else '❌'}"

        score = f"{mut['killed']}/{mut['total']} ({mut['score']:.0%})" if mut.get("total") else "-"
        lines.append(
            f"| `{task.name}` | {meta['metadata'].get('category', '')} | {len(f2p)} | {len(p2p)} | "
            f"{fmt('nop')} | {fmt('oracle')} | {score} | {gen.get('repair_rounds', '-')} |"
        )

    passed = sum(1 for r in harbor if r["ok"])
    lines += [
        "",
        f"Harbor checks passing: **{passed}/{len(harbor)}** (expected nop = 0.0, oracle = 1.0).",
        "",
        "## Generation runs",
        "",
        "| Run | Focus area | Status | Task | LLM calls | LLM time (s) | Wall time (s) | Model |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for rec in generation:
        lines.append(
            f"| {rec.get('run')} | {rec['subsystem']} | {rec['status']} | {rec.get('task') or rec.get('error', '')[:60]} | "
            f"{rec.get('llm_calls')} | {rec.get('llm_seconds')} | {rec.get('wall_seconds')} | {rec.get('model')} |"
        )
    out = ev / "SUMMARY.md"
    out.write_text("\n".join(lines) + "\n")
    return out
