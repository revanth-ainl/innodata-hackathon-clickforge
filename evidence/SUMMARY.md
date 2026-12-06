# Validation summary

Base repository: `pallets/click` 8.5.1 @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

| Task | Focus area | Feature tests (F2P) | Regression tests (P2P) | nop reward | oracle reward | Mutation score | Repair rounds |
|---|---|---|---|---|---|---|---|
| `command-prefix-matching` | command-dispatch | 15 | 2434 | 0.0 ✅ | 1.0 ✅ | 17/20 (85%) | 1 |
| `duration-param-type` | param-types | 52 | 2434 | 0.0 ✅ | 1.0 ✅ | 19/20 (95%) | 0 |
| `option-help-sections` | help-formatting | 15 | 2435 | 0.0 ✅ | 1.0 ✅ | 7/7 (100%) | 1 |
| `option-mutually-exclusive` | option-constraints | 15 | 2434 | 0.0 ✅ | 1.0 ✅ | 18/20 (90%) | 1 |
| `value-source-order` | value-sources | 23 | 2434 | 0.0 ✅ | 1.0 ✅ | 20/20 (100%) | 0 |

Harbor checks passing: **10/10** (expected nop = 0.0, oracle = 1.0).

## Generation runs

| Run | Focus area | Status | Task | LLM calls | LLM time (s) | Wall time (s) | Model |
|---|---|---|---|---|---|---|---|
| 20261206-171607 | value-sources | ok | value-source-order | 4 | 150.7 | 365.9 | claude-cli:claude-opus-5-5 |
| 20261206-171607 | command-dispatch | ok | command-prefix-matching | 5 | 159.1 | 432.2 | claude-cli:claude-opus-5-5 |
| 20261206-171607 | help-formatting | ok | option-help-sections | 5 | 174.5 | 438.7 | claude-cli:claude-opus-5-5 |
| 20261206-171607 | option-constraints | ok | option-mutually-exclusive | 5 | 220.7 | 472.6 | claude-cli:claude-opus-5-5 |
| 20261206-171607 | param-types | ok | choice-prefix-matching | 8 | 194.1 | 520.3 | claude-cli:claude-opus-5-5 |
| 20261206-172531 | param-types | ok | duration-param-type | 4 | 135.4 | 136.4 | claude-cli:claude-opus-5-5 |
