"""Compatibility entry point for the current CSV-fixture evaluation."""

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from eval.run_eval import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
