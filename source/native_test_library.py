"""Resolve host test libraries without changing the original comparison logic."""
import ctypes
import os
from pathlib import Path


def load(name):
    directory = os.environ.get('BS2_TEST_LIB_DIR')
    if not directory:
        directory = Path(__file__).resolve().parents[1] / 'build' if os.name == 'nt' else Path('/tmp')
    suffix = '.dll' if os.name == 'nt' else '.so'
    return ctypes.CDLL(str(Path(directory).resolve() / (name + suffix)))
