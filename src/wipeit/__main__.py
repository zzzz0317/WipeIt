"""Allow invoking via `python -m wipeit`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
