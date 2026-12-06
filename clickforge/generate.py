"""The task factory: propose -> specify -> implement + test -> validate/repair."""

from __future__ import annotations

import json
import re
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import prompts, repo
from .config import settings
from .docker_env import RunResult, run_task_tests, stage_solution_dir, stage_tests_dir
from .llm import LLM


# --------------------------------------------------------------------------- parsing

def tag(text: str, name: str) -> str | None:
    m = re.search(rf"<{name}>\n?(.*?)\n?</{name}>", text, re.S)
    return m.group(1) if m else None


def tags(text: str, name: str) -> list[str]:
    return re.findall(rf"<{name}>\n?(.*?)\n?</{name}>", text, re.S)


def strip_fences(code: str) -> str:
    code = code.strip("\n")
    m = re.fullmatch(r"```[a-zA-Z]*\n(.*?)\n```", code.strip(), re.S)
    return (m.group(1) if m else code) + "\n"


def parse_edits(text: str) -> list[dict]:
    edits = []
    for block in tags(text, "edit"):
        file = tag(block, "file") or tag(block, "path")  # models occasionally use <path>
        m = re.search(r"<search>(.*?)</search>\s*<replace>(.*?)</replace>", block, re.S)
        if not file or not m:
            continue
        search, replace = m.group(1), m.group(2)
        # the model puts code on its own lines between tags: drop exactly that framing newline
        search = search[1:] if search.startswith("\n") else search
        replace = replace[1:] if replace.startswith("\n") else replace
        edits.append({"file": file.strip(), "search": search, "replace": replace})
    return edits


# --------------------------------------------------------------------------- data

@dataclass
class Feature:
    id: str
    title: str
    summary: str
    subsystem: str
    api_names: list[str]
    files: list[str]
    difficulty: str = "medium"


@dataclass
class Candidate:
    feature: Feature
    instruction: str = ""
    edits: list[dict] = field(default_factory=list)
    tests: str = ""
    patch: str = ""
    fail_to_pass: list[str] = field(default_factory=list)
    pass_to_pass: list[str] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)

    @property
    def feature_file(self) -> str:
        return f"test_feature_{self.feature.id.replace('-', '_')}.py"


class Recorder:
    """Keeps every prompt/response and timing for a task, for auditability."""

    def __init__(self, run_dir: Path):
        self.run_dir = run_dir
        run_dir.mkdir(parents=True, exist_ok=True)
        self.calls = 0
        self.llm_seconds = 0.0
        self._lock = threading.Lock()

    def ask(self, llm: LLM, name: str, prompt: str) -> str:
        with self._lock:
            self.calls += 1
            stem = f"{self.calls:02d}_{name}"
        resp = llm.complete(prompts.render(prompts.SYSTEM), prompt)
        with self._lock:
            self.llm_seconds += resp.seconds
        (self.run_dir / f"{stem}.prompt.md").write_text(prompt)
        (self.run_dir / f"{stem}.response.md").write_text(resp.text)
        return resp.text

    def note(self, message: str) -> None:
        with open(self.run_dir / "log.txt", "a") as fh:
            fh.write(f"[{time.strftime('%H:%M:%S')}] {message}\n")
        print(f"  [{self.run_dir.name}] {message}", flush=True)


# --------------------------------------------------------------------------- helpers

def sources_block(click_dir: Path, files: list[str]) -> str:
    parts = []
    for rel in dict.fromkeys(files):
        path = click_dir / rel
        if path.exists():
            parts.append(f'<file path="{rel}">\n{path.read_text()}\n</file>')
    return "\n".join(parts)


def test_style_example(click_dir: Path) -> str:
    lines = (click_dir / settings.target.style_example).read_text().splitlines()
    return "\n".join(lines[:70])


# --------------------------------------------------------------------------- stages

def propose(llm: LLM, rec: Recorder, click_dir: Path, subsystem: str, taken: list[str], n: int = 3) -> list[Feature]:
    info = prompts.SUBSYSTEMS[subsystem]
    files = [f for f in info["files"] if f not in settings.target.omit_from_proposals]
    text = rec.ask(llm, "propose", prompts.render(prompts.PROPOSE, 
        release=settings.base_release, commit=settings.base_commit, subsystem=subsystem,
        description=info["description"], api=repo.api_summary(click_dir),
        sources=sources_block(click_dir, files) or "(see API outline; core.py omitted for brevity)",
        taken="\n".join(f"- {t}" for t in taken) or "- none yet", n=n,
    ))
    features = []
    for block in tags(text, "feature"):
        fid = re.sub(r"[^a-z0-9-]", "-", (tag(block, "id") or "").strip().lower()).strip("-")
        if not fid:
            continue
        features.append(Feature(
            id=fid,
            title=(tag(block, "title") or fid).strip(),
            summary=(tag(block, "summary") or "").strip(),
            subsystem=subsystem,
            api_names=[a.strip() for a in (tag(block, "api_names") or "").split(",") if a.strip()],
            files=[f.strip() for f in (tag(block, "files") or "").split(",") if f.strip().startswith(settings.target.source_dir + "/")]
            or info["files"],
            difficulty=(tag(block, "difficulty") or "medium").strip(),
        ))
    return features


GENERIC_WORDS = {"support", "add", "custom", "new", "value", "values", *settings.target.generic_words}


def _concept(text: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", text.lower()) if len(w) > 2 and w not in GENERIC_WORDS}


def too_similar(feat: Feature, existing: list[str], threshold: float = 0.5) -> str | None:
    """Return the existing task a candidate duplicates conceptually, if any.

    Tasks must differ in behaviour, so two features built on the same idea
    (e.g. "prefix matching" for commands and for choices) are not both kept.
    """
    words = _concept(feat.id)
    for other in existing:
        other_words = _concept(other)
        if words and other_words:
            overlap = len(words & other_words) / min(len(words), len(other_words))
            if overlap >= threshold:
                return other
    return None


def novelty_filter(click_dir: Path, features: list[Feature], rec: Recorder,
                   existing: list[str] | None = None) -> list[Feature]:
    accepted = []
    for feat in features:
        hits = repo.search_upstream(click_dir, feat.api_names)
        if hits:
            rec.note(f"rejected '{feat.id}': already upstream ({', '.join(hits)})")
            continue
        duplicate = too_similar(feat, existing or [])
        if duplicate:
            rec.note(f"rejected '{feat.id}': same concept as existing task '{duplicate}'")
            continue
        accepted.append(feat)
    return accepted


def write_spec(llm: LLM, rec: Recorder, click_dir: Path, feat: Feature) -> str:
    text = rec.ask(llm, "spec", prompts.render(prompts.SPEC, 
        title=feat.title, summary=feat.summary, release=settings.base_release,
        sources=sources_block(click_dir, feat.files),
    ))
    instruction = tag(text, "instruction")
    if not instruction:
        raise ValueError("model returned no <instruction>")
    return instruction.strip() + "\n"


def write_solution(llm: LLM, rec: Recorder, click_dir: Path, cand: Candidate) -> list[dict]:
    text = rec.ask(llm, "solution", prompts.render(prompts.SOLUTION, 
        release=settings.base_release, instruction=cand.instruction,
        sources=sources_block(click_dir, cand.feature.files),
    ))
    return parse_edits(text)


def write_tests(llm: LLM, rec: Recorder, click_dir: Path, cand: Candidate) -> str:
    text = rec.ask(llm, "tests", prompts.render(prompts.TESTS, 
        instruction=cand.instruction, api=repo.api_summary(click_dir),
        example=test_style_example(click_dir), feature_file=cand.feature_file,
    ))
    code = tag(text, "test_file")
    if not code:
        raise ValueError("model returned no <test_file>")
    return strip_fences(code)


# --------------------------------------------------------------------------- validation

@dataclass
class Verdict:
    ok: bool
    problems: list[str]
    log: str
    fail_to_pass: list[str] = field(default_factory=list)
    pass_to_pass: list[str] = field(default_factory=list)


def _tail(text: str, n: int = 120) -> str:
    return "\n".join(text.splitlines()[-n:])


def validate(cand: Candidate) -> Verdict:
    """Run the hidden tests on the base commit and with the reference patch."""
    prefix = f"tests/{cand.feature_file}::"
    with tempfile.TemporaryDirectory() as tmp:
        tests_dir, sol_dir = Path(tmp) / "tests", Path(tmp) / "solution"
        stage_tests_dir(tests_dir, cand.feature_file, cand.tests)
        stage_solution_dir(sol_dir, cand.patch)
        base: RunResult = run_task_tests(tests_dir)
        patched: RunResult = run_task_tests(tests_dir, sol_dir)

    problems: list[str] = []
    if "error: patch failed" in patched.log or "patch does not apply" in patched.log:
        problems.append("the reference patch did not apply inside the container")

    feature_ids = sorted(t for t in patched.outcomes if t.startswith(prefix))
    if any(e.startswith(f"tests/{cand.feature_file}") for e in patched.collection_errors):
        problems.append("the feature test module fails to import/collect even with the solution applied")
    failing = [t for t in feature_ids if patched.outcomes[t] != "passed"]
    if failing:
        problems.append("feature tests failing WITH the reference solution: " + ", ".join(failing))

    base_pass_feature = sorted(t for t in feature_ids if base.outcomes.get(t) == "passed")
    f2p = [t for t in feature_ids if t not in base_pass_feature and t not in failing]
    if len(f2p) < settings.min_feature_tests:
        problems.append(
            f"only {len(f2p)} feature tests fail before and pass after the change "
            f"(need at least {settings.min_feature_tests}); tests passing on the unmodified repository: "
            + (", ".join(base_pass_feature) or "none")
        )

    upstream_base = {t for t, o in base.outcomes.items() if o == "passed" and not t.startswith(prefix)}
    regressions = sorted(t for t in upstream_base if patched.outcomes.get(t) != "passed")
    if regressions:
        problems.append("existing upstream tests broken by the solution: " + ", ".join(regressions[:30]))
    if not upstream_base:
        problems.append("baseline run produced no passing upstream tests (environment problem)")

    # feature tests that also pass on base are kept as regression checks, not feature checks
    p2p = sorted((upstream_base & patched.passed()) | set(base_pass_feature))
    return Verdict(
        ok=not problems, problems=problems, log=_tail(patched.log),
        fail_to_pass=f2p, pass_to_pass=p2p,
    )


def repair(llm: LLM, rec: Recorder, click_dir: Path, cand: Candidate, problems: list[str], log: str) -> None:
    text = rec.ask(llm, "repair", prompts.render(prompts.REPAIR, 
        instruction=cand.instruction, release=settings.base_release, patch=cand.patch or "(none)",
        feature_file=cand.feature_file, tests=cand.tests,
        sources=sources_block(click_dir, cand.feature.files),
        problems="\n".join(f"- {p}" for p in problems), log=log,
    ))
    diagnosis = (tag(text, "diagnosis") or "").strip()
    rec.note(f"repair: {diagnosis[:200]}")
    new_edits = parse_edits(text)
    if new_edits:
        cand.edits = new_edits
    elif "<edit>" in text:
        # never silently keep the old solution when the model tried to replace it
        rec.note("repair contained <edit> blocks that could not be parsed")
        cand.history.append({"round": "repair", "ok": False,
                             "problems": ["repair edits were malformed and ignored"]})
    new_tests = tag(text, "test_file")
    if new_tests:
        cand.tests = strip_fences(new_tests)
    new_instruction = tag(text, "instruction")
    if new_instruction:
        cand.instruction = new_instruction.strip() + "\n"


def build(llm: LLM, rec: Recorder, click_dir: Path, feat: Feature) -> Candidate | None:
    cand = Candidate(feature=feat)
    cand.instruction = write_spec(llm, rec, click_dir, feat)
    rec.note("instruction written")
    with ThreadPoolExecutor(max_workers=2) as pool:
        sol_future = pool.submit(write_solution, llm, rec, click_dir, cand)
        test_future = pool.submit(write_tests, llm, rec, click_dir, cand)
        cand.edits, cand.tests = sol_future.result(), test_future.result()
    rec.note(f"solution ({len(cand.edits)} edits) and tests written")

    for round_no in range(settings.max_repair_rounds + 1):
        try:
            cand.patch = repo.build_patch(cand.edits)
        except repo.EditError as exc:
            verdict = Verdict(ok=False, problems=[f"solution edits could not be applied: {exc}"], log="")
        else:
            verdict = validate(cand)
        cand.history.append({"round": round_no, "ok": verdict.ok, "problems": verdict.problems})
        if verdict.ok:
            cand.fail_to_pass, cand.pass_to_pass = verdict.fail_to_pass, verdict.pass_to_pass
            rec.note(f"validated in round {round_no}: {len(cand.fail_to_pass)} fail_to_pass, "
                     f"{len(cand.pass_to_pass)} pass_to_pass")
            return cand
        rec.note(f"round {round_no} failed: {'; '.join(p[:160] for p in verdict.problems)}")
        if round_no < settings.max_repair_rounds:
            repair(llm, rec, click_dir, cand, verdict.problems, verdict.log)
    return None


def save_candidate(cand: Candidate, rec: Recorder) -> None:
    data = asdict(cand)
    data["llm_calls"] = rec.calls
    data["llm_seconds"] = round(rec.llm_seconds, 1)
    (rec.run_dir / "candidate.json").write_text(json.dumps(data, indent=2))
