"""pytest plugin that records the outcome of every test by node id.

Loaded by tests/test.sh with ``-p clickforge_grader``. Results are written to
the path in the ``CLICKFORGE_RESULTS`` environment variable.
"""

import json
import os

_outcomes: dict[str, str] = {}
_collection_errors: list[str] = []


def pytest_runtest_logreport(report):
    if report.when == "call":
        outcome = report.outcome
        if hasattr(report, "wasxfail"):
            outcome = "xfail" if report.skipped else "xpass"
        _outcomes[report.nodeid] = outcome
    elif report.failed:
        # setup or teardown error counts as a failure
        _outcomes[report.nodeid] = "failed"
    elif report.when == "setup" and report.skipped:
        _outcomes[report.nodeid] = "skipped"


def pytest_collectreport(report):
    if report.failed:
        _collection_errors.append(report.nodeid)


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("CLICKFORGE_RESULTS", "test_results.json")
    with open(path, "w") as fh:
        json.dump(
            {"outcomes": _outcomes, "collection_errors": _collection_errors},
            fh,
            indent=1,
            sort_keys=True,
        )
