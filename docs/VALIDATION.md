# Validation report

This report documents how the five sample tasks in [`tasks/`](../tasks) were produced and
validated, including the failure cases met along the way and every manual intervention.
The machine-generated table with the final numbers is [`evidence/SUMMARY.md`](../evidence/SUMMARY.md).

## 1. Evidence files

| File | Content |
|---|---|
| `evidence/SUMMARY.md` | Per-task table: test counts, Harbor rewards, mutation scores, repair rounds |
| `evidence/harbor_results.json` | Every official `harbor run` (command, exit code, reward, duration) |
| `evidence/harbor_runs/<task>__<agent>/` | Raw Harbor job directories: `result.json`, verifier logs, `reward.txt`, `grading_report.json`, pytest output |
| `evidence/mutation_results.json` | Every mutant: file, line, operator, original and mutated line, killed or survived |
| `evidence/hardening_results.json` | Mutation-guided hardening outcome per task |
| `evidence/baseline_results.json`, `evidence/baseline_patches/` | Single-shot model attempts at every task, with their patches and graded rewards |
| `evidence/generation_log.jsonl` | One record per generation attempt: status, LLM calls, LLM time, wall time, model |

Full prompts and model responses for every run are kept locally under `work/runs/`; they are not
committed because of their size.

## 2. Validation matrix

Each task was checked with the commands specified by the organisers:

```bash
harbor run -p tasks/<task> -a nop    -k 1 -o <out> --no-delete -y   # expected reward 0.0
harbor run -p tasks/<task> -a oracle -k 1 -o <out> --no-delete -y   # expected reward 1.0
```

Final results (Harbor 0.25.0, from `evidence/harbor_results.json`):

| Task | Focus area | Feature tests | Regression tests | nop | oracle | Mutants killed |
|---|---|---|---|---|---|---|
| `command-prefix-matching` | command dispatch | 15 | 2,434 | 0.0 | 1.0 | 17/20 |
| `duration-param-type` | parameter types | 52 | 2,434 | 0.0 | 1.0 | 19/20 |
| `option-help-sections` | help formatting | 15 | 2,435 | 0.0 | 1.0 | 7/7 |
| `option-mutually-exclusive` | option constraints | 15 | 2,434 | 0.0 | 1.0 | 18/20 |
| `value-source-order` | value sources | 23 | 2,434 | 0.0 | 1.0 | 20/20 |

**10/10 Harbor checks pass; 81 of 87 mutants (93%) are killed.** `option-help-sections` has
2,435 regression tests because one of its generated feature tests already passes on the base
commit; the validator moved it from `fail_to_pass` to `pass_to_pass` automatically.

Before any task reaches Harbor, the generator has already run the same `tests/test.sh` in the same
image twice (base and patched), so the Harbor run is a confirmation, not the first check.

## 3. Test-suite integrity

* **Base commit health.** At `cf19179` (click 8.5.1) the upstream suite gives 2,434 passed,
  24 skipped, 1 xfailed and 0 failed inside the task image.
* **Regression coverage.** Every task's `pass_to_pass.json` contains all 2,434 upstream tests that
  pass on the base commit. A reward above 0 is impossible if any of them breaks.
* **Feature coverage.** `fail_to_pass.json` lists only tests observed to fail on the base commit
  *and* pass with the reference patch.
* **Tamper resistance.** `test.sh` restores `tests/` to the base commit before grading, so
  an agent cannot pass by editing or deleting upstream tests, and the hidden feature tests are
  copied in fresh at grading time.
* **Offline grading.** All dependencies are installed when the image is built; local validation
  runs use `docker run --network none`.

## 4. Mutation testing

Mutation testing answers a different question from `nop`/`oracle`: would the tests notice an
implementation that is *almost* right? For each task, up to 20 mutants are derived from the lines
the reference patch adds (comparison flips, `and`/`or` swaps, dropped `not`, `None` checks,
boolean swaps, membership flips, statement deletion). Docstring and multi-line string lines are
excluded with an AST pass, because changing prose cannot be detected by behaviour tests.

### Mutation-guided hardening
Surviving mutants are fed back to the model, which classifies each one as behaviour-changing or
equivalent and writes extra tests for the behaviour-changing ones. The extended test module is kept
only if the complete validation passes again (fails on base, passes with the patch, no
regressions). Otherwise it is discarded and the original tests stay.

| Task | Before hardening | After hardening | Outcome |
|---|---|---|---|
| `value-source-order` | 16/20 | 20/20 | 4 tests added, re-validated |
| `duration-param-type` | 18/20 | 19/20 | 1 test added, re-validated |
| `command-prefix-matching` | 17/20 | 17/20 | tests added and re-validated, remaining survivors judged equivalent |
| `option-mutually-exclusive` | 18/20 | 18/20 | proposed tests failed re-validation, original tests kept |
| `option-help-sections` | 7/7 | 7/7 | nothing to harden |

Raw data: `evidence/hardening_results.json`. Survivors that remain are listed individually in
`evidence/mutation_results.json`. Most are equivalent mutants, for example deleting a redundant
assignment, or a boundary change on a branch that a preceding check makes unreachable.

## 5. Variation analysis

The criterion is that tasks differ in behaviour, rules or interactions, not just wording or names.
The five click tasks extend five different public classes and act at five different stages of a
click program's life:

| Task | Stage of a CLI run | Public surface extended | Kind of rule the agent must implement | Files changed |
|---|---|---|---|---|
| `command-prefix-matching` | resolving a subcommand name | `Group` (new keyword) | lookup with ambiguity detection; an exact match always wins; hidden and chained commands handled | `core.py` |
| `duration-param-type` | converting a raw value | new `ParamType` subclass `click.Duration` | a small parsing grammar (units, combinations), bounds, typed errors | `types.py`, `__init__.py` |
| `value-source-order` | choosing where a default comes from | `Context` (new keyword) | precedence between environment, `default_map` and defaults; inheritance by subcontexts | `core.py` |
| `option-mutually-exclusive` | validating after parsing | `Option` (new keyword) and a new `UsageError` subclass | relation across several parameters; symmetric declarations; error type and message | `core.py`, `exceptions.py`, `__init__.py` |
| `option-help-sections` | rendering `--help` | `Parameter` (new keyword) | output grouping and ordering; `to_info_dict()` and ungrouped help unchanged | `core.py` |

No two tasks share a stage or a public class, and the kinds of logic differ: lookup, parsing,
precedence, cross-parameter validation and output formatting. The itsdangerous tasks add three more
kinds: key rotation reporting, a resource limit enforced during decompression, and widening a numeric
parameter to accept `timedelta`.

This comes from the design, not from luck. Each worker is bound to one focus area, it is told what
the other workers are building, and a concept filter rejects ideas that repeat an existing task
(section 6, case 6).

## 6. Failure cases met during generation

These are real failures from the runs that produced the sample tasks. The pipeline handled all of
them automatically unless stated otherwise.

| # | Stage | What happened | How it was handled |
|---|---|---|---|
| 1 | Environment | On the unmodified commit, 24 upstream pager tests failed in `python:3.12-slim` because `less` is missing | Added `less` to the task image; base suite is now fully green. Fixed once in the template |
| 2 | Novelty | Ideas such as `command-aliases`, `option-requires`, `path-allowed-extensions`, `command-examples-section` and `choice-aliases` were rejected because their identifiers appear in upstream `main` docs or source | Automatic; the next candidate in the same focus area was used |
| 3 | Validation | First solution for `option-help-sections` changed `to_info_dict()` output and broke 3 upstream `test_info_dict` tests | Repair loop fixed the solution in round 1 |
| 4 | Validation | `command-prefix-matching` and `option-mutually-exclusive` each had tests that contradicted their own instruction (exact error text) | Repair loop corrected the tests in round 1 |
| 5 | Repair bug | During the `choice-prefix-matching` run, repaired edits written with a `<path>` tag instead of `<file>` were silently ignored, so the same failure repeated for three rounds before a correctly tagged repair succeeded in round 4 | Bug fixed in the pipeline: both tags are accepted, the repair prompt now shows the exact edit format, and unparseable repairs are logged instead of ignored |
| 6 | Variation | The first batch contained `command-prefix-matching` and `choice-prefix-matching`: different code, but the same idea (unambiguous prefix matching) | **Manual intervention**, see below |
| 7 | Hardening | For `option-mutually-exclusive`, the extra tests proposed by the model failed against the reference solution | Rejected automatically by re-validation; original tests kept |

### Manual interventions

There was exactly one, and it was turned into pipeline logic afterwards:

1. **Removed `choice-prefix-matching` from the sample set** after reviewing the first batch, because
   it duplicated the concept of `command-prefix-matching`. To make this automatic, the novelty
   filter gained a concept-overlap check against existing tasks (`generate.too_similar`), and
   existing task titles are now passed to the proposer as features to avoid. The `param-types`
   focus area was then regenerated by the pipeline with no further edits. It produced
   `duration-param-type`, which passed validation on the first round.

No generated file (instruction, solution, tests, lists, Dockerfile, `task.toml`) was edited by hand.

## 7. Second repository: pallets/itsdangerous

To check that the factory is reusable and not tuned to click, the unchanged pipeline was run on a
second repository by adding one target profile ([`clickforge/targets/itsdangerous.toml`](../clickforge/targets/itsdangerous.toml)).
No code was changed and nothing was edited by hand. The tasks were not passed through mutation-guided
hardening; the scores below are first-pass scores.

| Task | Focus area | Feature tests | Regression tests | nop | oracle | Mutants killed | Repair rounds |
|---|---|---|---|---|---|---|---|
| `max-payload-size-guard` | serialization | 25 | 297 | 0.0 | 1.0 | 16/20 | 0 |
| `signer-key-rotation-introspection` | signing | 14 | 297 | 0.0 | 1.0 | 13/20 | 0 |
| `timedelta-max-age` | timestamps | 17 | 297 | 0.0 | 1.0 | 19/19 | 0 |

**6/6 Harbor checks pass; 48 of 59 mutants (81%) are killed.** The run took 12 LLM calls and about
two minutes of wall time with the three focus areas in parallel. The novelty filter rejected two
proposals that already exist upstream (`expiry-metadata` and `urlsafe-compression-control`).
Tasks and evidence are in [`examples/itsdangerous/`](../examples/itsdangerous).

## 8. Baseline: do the tasks measure something?

The tasks exist to evaluate AI coding systems, so we checked what happens when models other than
the generator attempt them. `clickforge baseline` gives a model only what an agent would see: the
instruction and the current source of the files it needs to change. It never sees the hidden tests
or the reference patch. The model's edits are applied to the base commit and graded by the task's
own `tests/test.sh` in the Harbor container layout. One attempt per model and task, no retries.

| Task | Claude Haiku 5.5 | Claude Sonnet 5.5 |
|---|---|---|
| `command-prefix-matching` | **0.67** (10/15 feature tests) | 1.0 |
| `duration-param-type` | 1.0 | 1.0 |
| `option-help-sections` | 1.0 | 1.0 |
| `option-mutually-exclusive` | 1.0 | 1.0 |
| `value-source-order` | 1.0 | **0.0** (edits did not apply) |
| **Mean reward** | **0.93** | **0.80** |

What this shows:

* **The tasks are solvable from the instruction alone.** Models that never saw the tests reach full
  marks on most tasks, so the instructions specify the behaviour the tests check.
* **Partial credit works.** Haiku's implementation of prefix matching broke no upstream tests but
  missed 5 of 15 specified rules, so it earned 0.67 instead of a pass/fail verdict.
* **Failures are visible and explainable.** Sonnet's `value-source-order` answer quoted a code block
  that does not exist verbatim in `core.py`, so no patch could be built. Its patch files and
  rewards are kept in `evidence/baseline_patches/`.
* **Honest caveat: these tasks are moderate for frontier models.** This baseline tells the model
  which files to change and is a single shot without tools. A real agent must find the files
  itself, but strong models will still solve many of these tasks. Harder tasks (larger features,
  several interacting rules, behaviour changes rather than additions) are the next step; see
  `docs/TECHNICAL.md`, Limitations.

Harbor's own `claude-code` agent was not run, because no Anthropic API key was available in the
build environment. With a key it runs against the same task folders unchanged.

## 9. Reproducing

```bash
make prepare
make generate COUNT=5     # new tasks; LLM output differs per run, validation guarantees hold
make harbor               # nop / oracle for every task in tasks/
make mutate
make report
make baseline             # optional: single-shot model baseline -> evidence/baseline_results.json

# second repository
export CLICKFORGE_TARGET=itsdangerous CLICKFORGE_WORK_DIR=work-itsdangerous \
       CLICKFORGE_TASKS_DIR=examples/itsdangerous/tasks CLICKFORGE_EVIDENCE_DIR=examples/itsdangerous/evidence
make prepare generate COUNT=3 harbor mutate report
```
