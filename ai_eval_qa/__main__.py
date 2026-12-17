"""Allow ``python -m ai_eval_qa``."""

from __future__ import annotations

import sys

from ai_eval_qa.cli import main

if __name__ == "__main__":
    sys.exit(main())
