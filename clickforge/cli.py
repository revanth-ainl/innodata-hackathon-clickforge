"""ClickForge command line.

    python -m clickforge prepare                 # clone click, build the Docker image
    python -m clickforge generate --count 5      # produce validated tasks into tasks/
    python -m clickforge validate tasks/<id>     # re-check a task locally in Docker
    python -m clickforge harden                  # add tests that kill surviving mutants
    python -m clickforge mutate                  # mutation testing for every task
    python -m clickforge harbor                  # official nop/oracle runs with Harbor
    python -m clickforge report                  # write evidence/SUMMARY.md
    python -m clickforge all --count 5           # everything above, end to end
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import generate, harbor_check, mutate, package, prompts, repo
from .config import settings
from .docker_env import build_base_image, run_task_tests
from .llm import get_llm


def cmd_prepare(_args) -> None:
    path = repo.ensure_clone()
    print(f"{settings.target.repository} checked out at {settings.base_commit} ({settings.base_release}) in {path}")
    tag = build_base_image()
    print(f"docker image ready: {tag}")


def _existing_tasks() -> dict[str, str]:
    """id -> title of tasks already in the output directory."""
    import tomllib
    found = {}
    if settings.tasks_dir.exists():
        for toml in settings.tasks_dir.glob("*/task.toml"):
            meta = tomllib.loads(toml.read_text())
            found[toml.parent.name] = meta.get("task", {}).get("description", "")
    return found


def _generate_one(llm, subsystem: str, taken: list[str], run_root: Path, click_dir: Path) -> dict:
    rec = generate.Recorder(run_root / subsystem)
    start = time.time()
    record = {"subsystem": subsystem, "status": "failed", "task": None}
    try:
        candidates = generate.propose(llm, rec, click_dir, subsystem, taken)
        rec.note(f"proposed: {', '.join(c.id for c in candidates)}")
        candidates = generate.novelty_filter(click_dir, candidates, rec, list(_existing_tasks()))
        for feat in candidates[:2]:  # try the best novel idea, fall back to the next one
            rec.note(f"building '{feat.id}': {feat.title}")
            cand = generate.build(llm, rec, click_dir, feat)
            if cand is None:
                rec.note(f"'{feat.id}' could not be validated, trying next idea")
                continue
            generate.save_candidate(cand, rec)
            task_dir = package.write_task(cand, llm.describe())
            rec.note(f"task written to {task_dir}")
            record.update(
                status="ok", task=feat.id, title=feat.title,
                fail_to_pass=len(cand.fail_to_pass), pass_to_pass=len(cand.pass_to_pass),
                repair_rounds=len(cand.history) - 1,
            )
            break
    except Exception as exc:  # keep the factory running when one subsystem fails
        rec.note(f"error: {type(exc).__name__}: {exc}")
        record["error"] = f"{type(exc).__name__}: {exc}"
    record.update(llm_calls=rec.calls, llm_seconds=round(rec.llm_seconds, 1),
                  wall_seconds=round(time.time() - start, 1), model=llm.describe())
    return record


def cmd_generate(args) -> None:
    click_dir = repo.ensure_clone()
    build_base_image()
    llm = get_llm(args.provider, args.model)
    subsystems = args.subsystems.split(",") if args.subsystems else prompts.DEFAULT_SUBSYSTEMS[: args.count]
    unknown = [s for s in subsystems if s not in prompts.SUBSYSTEMS]
    if unknown:
        sys.exit(f"unknown subsystems: {unknown}; choose from {sorted(prompts.SUBSYSTEMS)}")
    run_root = settings.runs_dir / time.strftime("%Y%m%d-%H%M%S")
    print(f"generating {len(subsystems)} tasks with {llm.describe()} -> {settings.tasks_dir}")
    print(f"run log: {run_root}")

    # every subsystem works on a different part of click, so they run in parallel;
    # the other subsystems' focus areas are passed in to avoid overlapping features
    existing = [f"{tid}: {title}" for tid, title in _existing_tasks().items()]
    records = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {
            pool.submit(_generate_one, llm, s,
                        existing + [f"{o}: {prompts.SUBSYSTEMS[o]['description']}" for o in subsystems if o != s],
                        run_root, click_dir): s
            for s in subsystems
        }
        for fut in as_completed(futures):
            rec = fut.result()
            records.append(rec)
            print(f"[{rec['subsystem']}] {rec['status']} {rec.get('task') or rec.get('error', '')}")

    settings.evidence_dir.mkdir(exist_ok=True)
    with open(settings.evidence_dir / "generation_log.jsonl", "a") as fh:
        for rec in records:
            fh.write(json.dumps({"run": run_root.name, **rec}) + "\n")
    ok = sum(r["status"] == "ok" for r in records)
    print(f"{ok}/{len(records)} tasks generated and validated")


def _task_dirs(paths: list[str]) -> list[Path]:
    if paths:
        return [Path(p) for p in paths]
    return sorted(p.parent for p in settings.tasks_dir.glob("*/task.toml"))


def cmd_validate(args) -> None:
    rows = []
    for task_dir in _task_dirs(args.tasks):
        base = run_task_tests(task_dir / "tests")
        oracle = run_task_tests(task_dir / "tests", task_dir / "solution")
        rows.append({"task": task_dir.name, "nop_reward": base.reward, "oracle_reward": oracle.reward,
                     "ok": base.reward == 0.0 and oracle.reward == 1.0})
        print(f"{task_dir.name}: nop={base.reward} oracle={oracle.reward}")
    out = settings.evidence_dir / "local_validation.json"
    out.write_text(json.dumps(rows, indent=2))


def cmd_mutate(args) -> None:
    summary = {}
    for task_dir in _task_dirs(args.tasks):
        result = mutate.run_mutation(task_dir, limit=args.limit)
        summary[task_dir.name] = result
        print(f"{task_dir.name}: killed {result['killed']}/{result['total']} mutants (score {result['score']})")
    settings.evidence_dir.mkdir(exist_ok=True)
    (settings.evidence_dir / "mutation_results.json").write_text(json.dumps(summary, indent=2))


def cmd_harden(args) -> None:
    from .harden import harden_task
    llm = get_llm(args.provider, args.model)
    run_root = settings.runs_dir / (time.strftime("%Y%m%d-%H%M%S") + "-harden")
    tasks = _task_dirs(args.tasks)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(lambda t: harden_task(llm, t, run_root, args.limit), tasks))
    for r in results:
        print(f"{r['task']}: {r['status']} (killed {r['before']} -> {r['after']})")
    settings.evidence_dir.mkdir(exist_ok=True)
    (settings.evidence_dir / "hardening_results.json").write_text(json.dumps(results, indent=2))


def cmd_harbor(args) -> None:
    out_root = settings.evidence_dir / "harbor_runs"
    rows = []
    for task_dir in _task_dirs(args.tasks):
        for row in harbor_check.check_task(task_dir, out_root):
            rows.append(row)
            flag = "PASS" if row["ok"] else "FAIL"
            print(f"{flag} {row['task']} {row['agent']}: reward={row['reward']} "
                  f"(expected {row['expected']}, {row['seconds']}s)")
    # merge with earlier results so tasks can be checked incrementally
    path = settings.evidence_dir / "harbor_results.json"
    previous = json.loads(path.read_text()) if path.exists() else []
    fresh = {(r["task"], r["agent"]) for r in rows}
    current = {p.name for p in _task_dirs([])}
    merged = [r for r in previous if (r["task"], r["agent"]) not in fresh and r["task"] in current] + rows
    path.write_text(json.dumps(sorted(merged, key=lambda r: (r["task"], r["agent"])), indent=2))


def cmd_baseline(args) -> None:
    from .baseline import run_baseline
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    run_baseline(_task_dirs(args.tasks), models, args.provider, args.jobs)


def cmd_report(_args) -> None:
    from .report import write_summary
    path = write_summary()
    print(f"wrote {path}")


def cmd_all(args) -> None:
    cmd_prepare(args)
    cmd_generate(args)
    args.tasks = []
    cmd_harden(args)
    cmd_harbor(args)
    cmd_mutate(args)
    cmd_report(args)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="clickforge", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("prepare").set_defaults(func=cmd_prepare)

    def add_gen_args(p):
        p.add_argument("--count", type=int, default=5)
        p.add_argument("--subsystems", help="comma-separated focus areas (default: first --count of the built-in list)")
        p.add_argument("--provider", help="anthropic | openai | claude-cli (default: LLM_PROVIDER or auto)")
        p.add_argument("--model", help="model id (default: LLM_MODEL or provider default)")
        p.add_argument("--jobs", type=int, default=5, help="parallel subsystems")
        p.add_argument("--limit", type=int, default=20, help="max mutants per task")

    gen = sub.add_parser("generate")
    add_gen_args(gen)
    gen.set_defaults(func=cmd_generate)

    for name, func in (("validate", cmd_validate), ("harbor", cmd_harbor)):
        p = sub.add_parser(name)
        p.add_argument("tasks", nargs="*")
        p.set_defaults(func=func)

    mut = sub.add_parser("mutate")
    mut.add_argument("tasks", nargs="*")
    mut.add_argument("--limit", type=int, default=20)
    mut.set_defaults(func=cmd_mutate)

    hard = sub.add_parser("harden", help="mutation-guided test hardening")
    hard.add_argument("tasks", nargs="*")
    hard.add_argument("--limit", type=int, default=20)
    hard.add_argument("--provider")
    hard.add_argument("--model")
    hard.add_argument("--jobs", type=int, default=3)
    hard.set_defaults(func=cmd_harden)

    base = sub.add_parser("baseline", help="score single-shot models on the tasks")
    base.add_argument("tasks", nargs="*")
    base.add_argument("--models", default="claude-haiku-5-5,claude-sonnet-5-5")
    base.add_argument("--provider")
    base.add_argument("--jobs", type=int, default=4)
    base.set_defaults(func=cmd_baseline)

    sub.add_parser("report").set_defaults(func=cmd_report)

    all_p = sub.add_parser("all")
    add_gen_args(all_p)
    all_p.set_defaults(func=cmd_all)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
