# ClickForge

**An automated coding-task factory for [pallets/click](https://github.com/pallets/click), built by team AINexLayer for the Innodata AI Hackathon (Track 1: Coding Task Factory).**

ClickForge reads a local clone of the click repository at a pinned release commit and produces
self-contained, [Harbor](https://pypi.org/project/harbor/) 0.25 task packages. Each package
describes a realistic **new feature** for click, with a reference implementation and a hidden
test suite that grades whether an AI coding agent implemented the feature correctly.

The goal is not to hand-write tasks. ClickForge is a repeatable pipeline that keeps producing
distinct, validated tasks from the same repository, and it only emits a task once Docker has
shown that the task grades correctly. It is not tied to click: everything repository-specific
lives in a target profile, and the same pipeline also runs on
[`pallets/itsdangerous`](examples/itsdangerous) (see [Using another repository](#using-another-repository)).

## Target repository

| | |
|---|---|
| Repository | `pallets/click` |
| Release | `8.5.1` (latest release at the time of writing) |
| Base commit | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| Language / test runner | Python / pytest (2,434 upstream tests pass at this commit) |

## Sample output

| Task | Focus area | What the agent must build |
|---|---|---|
| [`command-prefix-matching`](tasks/command-prefix-matching) | command dispatch | Opt-in unambiguous prefix matching for subcommand names on `Group` |
| [`option-mutually-exclusive`](tasks/option-mutually-exclusive) | option constraints | Declarative mutually exclusive options with a dedicated `UsageError` subclass |
| [`value-source-order`](tasks/value-source-order) | value sources | Configurable precedence between environment variables and `default_map` |
| [`option-help-sections`](tasks/option-help-sections) | help formatting | Group options under custom headings in `--help` |
| [`duration-param-type`](tasks/duration-param-type) | parameter types | A `click.Duration` type parsing `1h30m`-style values into `timedelta`, with bounds |

Validation results for every task (Harbor `nop` / `oracle` rewards, test counts and mutation
scores) are in [`evidence/SUMMARY.md`](evidence/SUMMARY.md).

## How ClickForge meets the evaluation criteria

| Criterion | Evidence |
|---|---|
| **Working implementation and repeatability** (pipeline runs end to end on the supplied repository and generalises beyond one hand-prepared example) | `make all` runs every stage from a clean clone. No task was hand-written. The same pipeline, with one new profile and no code changes, produced validated tasks for a second repository ([`examples/itsdangerous`](examples/itsdangerous)) |
| **Validity and validation evidence** (tasks are solvable; reference implementations pass; feature tests detect missing or wrong behaviour; regression checks protect existing functionality) | Harbor `oracle` = 1.0 and `nop` = 0.0 on every task (16/16 checks over both repositories). Mutation testing shows the tests catch subtly *wrong* implementations (81/87 click mutants killed). Every task guards the full upstream suite (2,434 click tests). Models that never saw the tests solve the tasks from the instruction alone ([baseline](docs/VALIDATION.md#8-baseline-do-the-tasks-measure-something)) |
| **Meaningful variation** (tasks differ in behaviour, rules or interactions, not just wording) | One worker per focus area, plus a concept filter. The five click tasks extend five different public classes at five different stages of a CLI run ([variation analysis](docs/VALIDATION.md#5-variation-analysis)) |
| **Original approach and engineering judgement** (design choices, sensible scope, responsible use of resources, honest statement of limitations) | Tests written from the spec only, search/replace edits turned into patches by git, computed `pass_to_pass`, repair loop, mutation-guided hardening. [Resources](docs/TECHNICAL.md#7-responsible-use-of-resources) and [limitations](docs/TECHNICAL.md#8-limitations) are stated plainly |
| **Practical impact and communication** (value for evaluating AI coding systems; clarity of the demo) | Fresh tasks that do not exist upstream, so they cannot have leaked into training data. Partial-credit rewards. Harbor-native packages any agent harness can run. The baseline shows how models score. A demo video walks through a live run |

## How it works

```
click @ base commit
      │
      ▼
 1. Analyze      map the public API with Python's ast module
 2. Propose      feature ideas, one worker per focus area of click (run in parallel)
 3. Novelty      reject ideas found in upstream main, or duplicating an existing task
 4. Specify      write instruction.md (the only file the agent sees)
 5. Implement    reference solution as search/replace edits, turned into a git patch
 6. Test         hidden feature tests, written from the spec only (never sees the solution)
 7. Validate     in Docker: tests fail on base, pass with the patch, and all
                 upstream tests keep passing; problems go to an automatic repair loop
 8. Package      Harbor task folder with computed fail_to_pass / pass_to_pass lists
 9. Harden       mutation testing; surviving mutants drive extra tests (re-validated)
10. Verify       official harbor nop / oracle runs and an evidence report
```

Design decisions, assumptions, model choices and the variation strategy are explained in
[`docs/TECHNICAL.md`](docs/TECHNICAL.md). Validation evidence, failure cases and manual
interventions are documented in [`docs/VALIDATION.md`](docs/VALIDATION.md).

## Requirements

- Docker (running)
- Python 3.12+ (or [uv](https://docs.astral.sh/uv/), which provisions it automatically)
- Git
- Harbor `0.25.x`
- One LLM provider (see [Model configuration](#model-configuration))

The pipeline itself uses only the Python standard library.

## Quick start

```bash
git clone https://github.com/revanth-ainl/innodata-hackathon-clickforge.git
cd innodata-hackathon-clickforge

make setup                      # installs Harbor 0.25.x, checks Docker
export ANTHROPIC_API_KEY=...    # or another provider, see below

make all                        # prepare -> generate 5 -> harden -> harbor -> mutation -> report
```

Or step by step:

```bash
make prepare                    # clone click at the base commit, build the task image
make generate COUNT=5           # generate validated tasks into tasks/
make harden                     # mutation-guided test hardening
make harbor                     # official nop / oracle runs -> evidence/harbor_results.json
make mutate                     # mutation testing -> evidence/mutation_results.json
make report                     # evidence/SUMMARY.md
```

Without `make`, use the module directly: `python3.12 -m clickforge <command>`.

| Command | Description |
|---|---|
| `prepare` | Clone click, pin the base commit, build the Docker image used by every task |
| `generate --count N` | Generate N tasks; `--subsystems a,b` picks focus areas, `--jobs` sets parallelism |
| `validate [tasks...]` | Fast local nop / oracle check without Harbor |
| `harbor [tasks...]` | Official `harbor run -a nop` and `-a oracle` for each task |
| `harden [tasks...]` | Add tests that kill surviving mutants; kept only if validation still passes |
| `mutate [tasks...]` | Mutation testing of the hidden tests |
| `baseline [tasks...]` | Score single-shot models on the tasks (`--models`, default Haiku and Sonnet) |
| `report` | Write `evidence/SUMMARY.md` |
| `all` | Everything above, end to end |

Focus areas: `command-dispatch`, `option-constraints`, `value-sources`, `param-types`,
`help-formatting`, `testing-utilities`, `terminal-ui`.

## Using another repository

Repository details (URL, pinned commit, source layout, focus areas, image packages and prompt
hints) are kept in a target profile under [`clickforge/targets/`](clickforge/targets). Click is
the default; select another profile with `CLICKFORGE_TARGET`:

```bash
export CLICKFORGE_TARGET=itsdangerous CLICKFORGE_WORK_DIR=work-itsdangerous \
       CLICKFORGE_TASKS_DIR=examples/itsdangerous/tasks CLICKFORGE_EVIDENCE_DIR=examples/itsdangerous/evidence
make prepare generate COUNT=3 harbor mutate report
```

With one new profile and no code changes, the pipeline produced three itsdangerous tasks that pass
all 6 Harbor checks, each validated on the first round ([results](examples/itsdangerous/README.md)).

Any Python repository with a pytest suite needs only a new profile. Repositories in other
languages also need a runner adapter; [`docs/TECHNICAL.md`](docs/TECHNICAL.md#6-reusing-the-factory-on-another-repository)
explains what that involves.

## Running inside Docker

```bash
docker build -t clickforge .
docker run --rm -it \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$PWD:$PWD" -w "$PWD" \
  -e ANTHROPIC_API_KEY \
  clickforge all --count 5
```

The repository is mounted at the same path inside and outside the container so that the task
containers the pipeline starts can resolve their bind mounts on the host Docker daemon.

## Validating a task by hand

```bash
harbor run -p tasks/value-source-order -a nop    -k 1 -o /tmp/out-nop    --no-delete -y   # reward 0.0
harbor run -p tasks/value-source-order -a oracle -k 1 -o /tmp/out-oracle --no-delete -y   # reward 1.0
```

## Task package layout

```
tasks/<task-id>/
├── instruction.md            # feature requirements (the only file the agent sees)
├── task.toml                 # repository, base_commit, license, category, difficulty, limits
├── environment/Dockerfile    # click fetched at base_commit, dependencies installed
├── solution/
│   ├── solve.sh              # applies the reference patch
│   └── solution.patch
└── tests/
    ├── test.sh               # restores upstream tests, runs everything, writes the reward
    ├── clickforge_grader.py  # pytest plugin recording per-test outcomes
    ├── compute_reward.py     # reward rules
    ├── feature/test_feature_<id>.py
    ├── fail_to_pass.json     # feature tests
    └── pass_to_pass.json     # regression tests
```

Reward: `0.0` if any `pass_to_pass` test fails, otherwise the fraction of `fail_to_pass` tests
that pass (`1.0` when all do).

## Model configuration

The pipeline is model-agnostic. Choose a provider with environment variables (or a `.env` file,
which is git-ignored):

| `LLM_PROVIDER` | Requirements |
|---|---|
| `anthropic` | `ANTHROPIC_API_KEY`; Claude through the Messages API |
| `openai` | `OPENAI_API_KEY`, optional `OPENAI_BASE_URL` for any OpenAI-compatible server |
| `claude-cli` | A locally authenticated Claude Code CLI (`claude -p`, tools disabled) |
| `auto` (default) | `anthropic` if a key is set, else `claude-cli` if installed, else `openai` |

`LLM_MODEL` overrides the model (default `claude-opus-5-5` for the Claude providers). The sample
tasks were generated with `LLM_PROVIDER=claude-cli` and Claude Opus 5.5.

## Repository layout

```
clickforge/          pipeline source
  targets/           target profiles (click, itsdangerous)
  templates/         Dockerfile, test.sh, grader plugin, reward script, solve.sh, task.toml
tasks/               generated sample tasks
examples/            tasks generated for a second repository (itsdangerous)
evidence/            Harbor runs, mutation results, generation log, SUMMARY.md
docs/                technical explanation and validation report
```

## License

MIT for ClickForge itself. Generated tasks reference click, which is distributed under the
BSD-3-Clause license.
