"""Allow ``python -m AT``."""

import sys

from AT.cli import main

if __name__ == "__main__":
    sys.exit(main())
