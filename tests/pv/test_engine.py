"""The simulation runs in the browser; its tests run in node."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest

NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_engine() -> None:
    """Run the tests of the simulation."""
    result = subprocess.run(
        [NODE, "--test", str(Path(__file__).with_name("engine.test.mjs"))],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-6000:]
