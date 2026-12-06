# Second repository: pallets/itsdangerous

These tasks were produced by the same ClickForge pipeline as the click tasks in [`tasks/`](../../tasks),
with one change: the target profile [`clickforge/targets/itsdangerous.toml`](../../clickforge/targets/itsdangerous.toml).
No pipeline code was changed and no generated file was edited.

| Task | Focus area | What the agent must build |
|---|---|---|
| [`signer-key-rotation-introspection`](tasks/signer-key-rotation-introspection) | signing | Report which secret key verified a signature, so stale values can be re-signed |
| [`timedelta-max-age`](tasks/timedelta-max-age) | timestamps | Accept `datetime.timedelta` for `max_age` in `TimestampSigner` and `TimedSerializer` |
| [`max-payload-size-guard`](tasks/max-payload-size-guard) | serialization | Limit decompressed or serialized payload size to prevent decompression bombs |

Results: 6/6 official Harbor checks pass (nop 0.0, oracle 1.0), 48 of 59 mutants are killed, and all
three tasks validated on the first round. Full table: [`evidence/SUMMARY.md`](evidence/SUMMARY.md).

Reproduce:

```bash
export CLICKFORGE_TARGET=itsdangerous CLICKFORGE_WORK_DIR=work-itsdangerous \
       CLICKFORGE_TASKS_DIR=examples/itsdangerous/tasks CLICKFORGE_EVIDENCE_DIR=examples/itsdangerous/evidence
make prepare generate COUNT=3 harbor mutate report
```
