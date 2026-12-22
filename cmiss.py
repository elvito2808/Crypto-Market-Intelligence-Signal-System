"""Portable entry point. Run python3 -B /path/to/cmiss.py --help from any directory."""
from tools.analyze import main

if __name__ == '__main__':
    raise SystemExit(main())
