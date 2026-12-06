"""Prompt templates. Every model response uses simple XML-style tags so that
source code containing quotes or braces never needs escaping."""

from .config import settings

SYSTEM = """\
You are a senior maintainer of {project_description}.
You design and implement realistic new features for {project}, the kind a real user
would request in an issue and a maintainer would merge. You write precise
specifications, clean idiomatic code that matches {project}'s style, and focused
tests. You always answer in exactly the tag format requested, with no
extra commentary outside the tags."""

# Focus areas come from the target profile (clickforge/targets/<name>.toml).
SUBSYSTEMS: dict[str, dict] = settings.target.focus
DEFAULT_SUBSYSTEMS: list[str] = settings.target.default_focus


def render(template: str, **fields: str) -> str:
    """Fill a prompt template with the target's project fields plus stage fields."""
    return template.format(**{**settings.target.prompt_fields(), **fields})


PROPOSE = """\
We are generating feature-development tasks for {project} {release} (commit {commit}).

Focus area: **{subsystem}** - {description}

Public API outline of {project} at this commit:
<api>
{api}
</api>

Relevant source files:
{sources}

Features already chosen for other tasks (do not overlap with these):
{taken}

Propose {n} candidate NEW features for this focus area. Each must:
- be genuine new behaviour or a change to existing behaviour, not a bug fix;
- not exist in {project} today (check the source above carefully);
- be realistic: something {project} users have plausibly asked for;
- be implementable in roughly 30-150 lines inside {source_dir} without new dependencies;
- be fully testable offline with {testing_tools};
- keep every existing behaviour working when the feature is not used (backwards compatible);
- have several distinct, checkable rules or edge cases (so tests can give partial credit).

Answer with exactly {n} blocks:
<feature>
<id>short-kebab-case-id</id>
<title>One-line title</title>
<summary>3-6 sentences describing the behaviour, the public API and the main rules.</summary>
<api_names>comma-separated NEW identifiers (parameter names, classes, functions) that do not exist yet</api_names>
<files>comma-separated {source_dir} files that will change</files>
<difficulty>easy|medium|hard</difficulty>
</feature>
"""

SPEC = """\
Write the task description (instruction.md) for this new {project} feature.

Feature: {title}
Summary: {summary}

{project} version: {release}. Relevant current source:
{sources}

The instruction is the ONLY thing the implementing engineer will see. It must:
- start with a level-1 heading naming the feature, then a short motivation paragraph;
- specify the exact public API (names, parameters, defaults, types, where it is exported);
- state every behavioural rule as a numbered list, including edge cases and precedence;
- give exact error messages (verbatim strings) for every error case, and say which
  {error_types};
- include one or two short usage examples with the expected output;
- state that existing behaviour must not change when the feature is not used;
- NOT mention tests, test files, grading, or the hidden test suite;
- NOT include an implementation or code diff.

Answer with:
<instruction>
...markdown...
</instruction>
"""

SOLUTION = """\
Implement the following feature in {project} {release}.

<instruction>
{instruction}
</instruction>

Current source of the files you may change (exact contents):
{sources}

Rules:
- Change only files under {source_dir}. Do not add or change tests.
- Match {project}'s code style, typing and docstring conventions.
- Keep all existing behaviour working.

Express the change as search/replace edits. Each <search> block must be copied
VERBATIM from the current file (same indentation) and must match exactly once;
keep blocks short (3-20 lines) but unique. Put the code on its own lines between
the tags. Use an empty <search></search> only to create a brand-new file.

<edit>
<file>{example_file}</file>
<search>
...exact existing lines...
</search>
<replace>
...new lines...
</replace>
</edit>

Return one or more <edit> blocks and nothing else.
"""

TESTS = """\
Write a hidden pytest test module that checks whether an engineer implemented
this {project} feature correctly, using ONLY the specification below.

<instruction>
{instruction}
</instruction>

Public API outline of {project} (before the feature):
<api>
{api}
</api>

Example of {project}'s own test style:
<example>
{example}
</example>

Requirements:
- File name will be tests/{feature_file}; {test_fixtures}.
- Write between 8 and 14 independent test functions; each checks one rule from
  the specification, including edge cases and exact error messages.
- Every test must FAIL on {project} without the feature and PASS with a correct implementation.
  Do not write tests that only check pre-existing behaviour.
- Only use the public API described in the specification; do not depend on private
  helpers or on implementation details that the specification leaves open.
- Import new names inside the test functions (not at module level) so that one missing
  name does not prevent the other tests from running.
- Tests must be deterministic and must not use the network or real credentials.
- Assert on exit codes and on the substring of the output that the specification
  makes exact; avoid asserting on full help pages or incidental whitespace.

Answer with:
<test_file>
...python source...
</test_file>
"""

REPAIR = """\
A generated {project} feature task failed validation. Fix it.

<instruction>
{instruction}
</instruction>

Current reference solution (diff against {project} {release}):
<patch>
{patch}
</patch>

Current hidden test module tests/{feature_file}:
<test_file_current>
{tests}
</test_file_current>

Current source of the files the solution may change (BEFORE the solution is applied):
{sources}

Validation problems:
<problems>
{problems}
</problems>

Relevant pytest output:
<log>
{log}
</log>

The instruction is the source of truth. Decide what is wrong:
- If the solution does not follow the instruction, return corrected <edit> blocks
  (search blocks must match the ORIGINAL files shown above, i.e. they replace the whole
  previous solution; include every edit needed for the complete feature).
- If tests contradict the instruction, test pre-existing behaviour, or are flaky,
  return a complete corrected <test_file>.
- If the instruction itself is ambiguous, you may also return a complete corrected
  <instruction>; keep the same feature.

Edit format (same as before; <search> must be copied verbatim from the ORIGINAL file):
<edit>
<file>{example_file}</file>
<search>
...exact existing lines...
</search>
<replace>
...new lines...
</replace>
</edit>

Return any combination of: one or more <edit> blocks (complete solution),
one <test_file>, one <instruction>. Start with a one-line <diagnosis>...</diagnosis>.
"""

HARDEN = """\
Mutation testing found deliberately broken versions of the reference solution that the
hidden tests do NOT detect. Strengthen the tests.

<instruction>
{instruction}
</instruction>

Reference solution (diff against {project} {release}):
<patch>
{patch}
</patch>

Current hidden test module tests/{feature_file}:
<test_file_current>
{tests}
</test_file_current>

Surviving mutants (each is the reference solution with exactly ONE line changed):
<mutants>
{mutants}
</mutants>

For each mutant, decide whether it changes behaviour that the instruction specifies.
- If it does, write a NEW test function that passes on the reference solution and would
  fail on that mutant. Test only behaviour the instruction states; use only the public API.
- If the mutant is equivalent (no observable difference) or only affects behaviour the
  instruction leaves open, do not write a test for it; list it as equivalent.
- Follow the same conventions as the existing module (import new names inside the test).
- Do not modify or remove existing tests; do not reuse existing test names.

Answer with:
<analysis>one line per mutant: index, "test" or "equivalent", reason</analysis>
<new_tests>
...only the new test functions (and any imports they need)...
</new_tests>
"""
