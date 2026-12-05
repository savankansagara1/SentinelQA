"""Lets you run the package directly:  python -m qa_agent <url>"""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())