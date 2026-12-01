"""Test-only path compatibility for subprocesses launched by legacy tests."""
import os
from pathlib import Path

_brain = str(Path(__file__).resolve().parent / "BRAIN")
_paths = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
if _brain not in _paths:
    os.environ["PYTHONPATH"] = os.pathsep.join([_brain, *_paths])

