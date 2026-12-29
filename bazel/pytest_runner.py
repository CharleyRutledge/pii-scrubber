"""Run pytest under Bazel, splitting the tests between shards when asked to."""

import os
import sys
from pathlib import Path

import pytest


class Shard:
    """Keep every nth test, so that shards running at once cover them all."""

    def __init__(self) -> None:
        self.index = int(os.environ.get("TEST_SHARD_INDEX", "0"))
        self.total = int(os.environ.get("TEST_TOTAL_SHARDS", "1"))
        if status := os.environ.get("TEST_SHARD_STATUS_FILE"):
            Path(status).touch()

    def pytest_collection_modifyitems(self, items: list) -> None:
        items[:] = items[self.index :: self.total]


if __name__ == "__main__":
    args = ["-p", "no:cacheprovider", "-q", *sys.argv[1:]]
    if xml := os.environ.get("XML_OUTPUT_FILE"):
        args.append(f"--junitxml={xml}")
    if only := os.environ.get("TESTBRIDGE_TEST_ONLY"):
        args.append(f"-k={only}")
    code = pytest.main(args, plugins=[Shard()])
    if code == pytest.ExitCode.NO_TESTS_COLLECTED and int(os.environ.get("TEST_TOTAL_SHARDS", "1")) > 1:
        code = 0
    sys.exit(code)
