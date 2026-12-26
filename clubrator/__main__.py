"""Lets the command line tool run as `python -m clubrator`."""

import sys

from clubrator.cli.main import main

if __name__ == "__main__":
    sys.exit(main())
