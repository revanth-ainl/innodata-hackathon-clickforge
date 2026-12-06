# Validation summary

Base repository: `pallets/itsdangerous` 2.2.0 @ `096c8d42545d3b68ea21a4f890fb2b2d8979c0bd`

| Task | Focus area | Feature tests (F2P) | Regression tests (P2P) | nop reward | oracle reward | Mutation score | Repair rounds |
|---|---|---|---|---|---|---|---|
| `max-payload-size-guard` | serialization | 25 | 297 | 0.0 ✅ | 1.0 ✅ | 16/20 (80%) | 0 |
| `signer-key-rotation-introspection` | signing | 14 | 297 | 0.0 ✅ | 1.0 ✅ | 13/20 (65%) | 0 |
| `timedelta-max-age` | timestamps | 17 | 297 | 0.0 ✅ | 1.0 ✅ | 19/19 (100%) | 0 |

Harbor checks passing: **6/6** (expected nop = 0.0, oracle = 1.0).

## Generation runs

| Run | Focus area | Status | Task | LLM calls | LLM time (s) | Wall time (s) | Model |
|---|---|---|---|---|---|---|---|
| 20261206-175618 | signing | ok | signer-key-rotation-introspection | 4 | 81.0 | 68.6 | claude-cli:claude-opus-5-5 |
| 20261206-175618 | timestamps | ok | timedelta-max-age | 4 | 108.3 | 88.4 | claude-cli:claude-opus-5-5 |
| 20261206-175618 | serialization | ok | max-payload-size-guard | 4 | 149.8 | 110.0 | claude-cli:claude-opus-5-5 |
