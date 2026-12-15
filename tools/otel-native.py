#!/usr/bin/env python3
"""Consume a copy of one fresh native CLI JSONL turn without logging its content."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugins/aegisops-harness/scripts'))
from aidlc_lib.native import observe


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime', choices=('claude', 'codex'))
    observe(parser.parse_args().runtime, sys.stdin.buffer)
