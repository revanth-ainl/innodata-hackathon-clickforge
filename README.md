# ClickForge

**An automated coding-task factory for [pallets/click](https://github.com/pallets/click), built for the Innodata AI Hackathon (Track 1: Coding Task Factory).**

ClickForge reads a local clone of the click repository at a pinned release commit and produces
self-contained, [Harbor](https://pypi.org/project/harbor/)-compatible task packages. Each package
describes a realistic **new feature** for click, together with a reference implementation and a
hidden test suite that grades whether an AI coding agent implemented the feature correctly.

The goal is not to hand-write tasks, but to build a repeatable pipeline that can keep producing
distinct, validated tasks from the same repository.

## Target repository

| | |
|---|---|
| Repository | `pallets/click` |
| Release | `8.5.1` |
| Base commit | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` |
| Language / test runner | Python / pytest |

Every generated task starts from this unmodified commit, where the full upstream test suite passes.

## How it works

```
click @ base commit
      │
      ▼
 1. Analyze      map the public API, modules and existing tests
 2. Propose      generate feature ideas, one per click subsystem
 3. Novelty      reject ideas that already exist upstream
 4. Specify      write instruction.md (the only file the agent sees)
 5. Implement    write the reference solution as a patch
 6. Test         write hidden feature tests (fail_to_pass)
 7. Validate     in Docker: tests fail on base, pass with the patch,
                 and every existing test keeps passing (pass_to_pass)
 8. Mutate       confirm the tests reject deliberately broken patches
 9. Package      emit a Harbor task folder and run the nop / oracle checks
```

Failed validations are fed back to the generator for automatic repair, so the pipeline only
emits tasks that pass the validation matrix.

## Task package layout

```
tasks/<task-id>/
├── instruction.md          # feature requirements (visible to the agent)
├── task.toml               # metadata: repo, base_commit, license, limits
├── environment/Dockerfile  # click at the base commit, dependencies installed
├── solution/               # reference implementation (patch + solve.sh)
└── tests/                  # test.sh, feature tests, fail_to_pass.json, pass_to_pass.json
```

## Validation matrix

| Check | Command | Expected reward |
|---|---|---|
| Baseline | `harbor run -p <task> -a nop -k 1 -o <out> --no-delete -y` | `0.0` |
| Oracle | `harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y` | `1.0` |

Reward is `0.0` if any regression test fails, `1.0` if all feature tests pass, and otherwise the
fraction of passing feature tests.

## Requirements

- Docker (running)
- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Harbor `0.25.x` (`uv tool install "harbor==0.25.*"`)
- Git
- An LLM provider (see below)

## Model configuration

The pipeline is model-agnostic. The provider is selected with environment variables:

| `LLM_PROVIDER` | Notes |
|---|---|
| `anthropic` (default) | Claude via the Anthropic API, requires `ANTHROPIC_API_KEY` |
| `openai` | Any OpenAI-compatible endpoint (`OPENAI_API_KEY`, optional `OPENAI_BASE_URL`) |
| `claude-cli` | Uses a locally authenticated Claude Code CLI (`claude -p`) |

`LLM_MODEL` overrides the default model for the chosen provider.

## Status

Work in progress. Setup and usage instructions will be finalised as the pipeline lands.

## License

MIT for ClickForge itself. Generated tasks reference click, which is distributed under the
BSD-3-Clause license.
