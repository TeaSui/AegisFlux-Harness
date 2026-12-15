#!/usr/bin/env python3
"""Explicit synthetic OTLP receiver diagnostic; never used as lifecycle proof."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] /
                       'plugins' / 'aegisops-harness' / 'scripts'))
from aidlc_lib import telemetry


def main():
    try:
        result = telemetry.probe()
    except Exception as error:
        # Do not print server-provided messages, endpoint URLs or environment values.
        print(json.dumps({'accepted': False, 'error_type': type(error).__name__}))
        return 1
    print(json.dumps({'accepted': True, **result}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
